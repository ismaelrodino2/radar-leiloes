"""Mede a localização de um endereço: acha o ponto no geocodificador e mede os sinais em volta.

O ponto vem do Nominatim (spec `2026-12-16-mapas-por-estado-design.md`), com cache no banco:
cada endereço é consultado uma vez. Só um processo consulta por vez (advisory lock do Postgres),
para nunca passar de 1 consulta por segundo no serviço público.
"""

import hashlib
import time
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Protocol

from sqlalchemy import Connection
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    chaves_geocodificadas,
    geocodificacao_guardada,
    gravar_medicao,
    guardar_geocodificacao,
    imoveis_ativos,
    ler_configuracao,
    medicoes_gravadas,
    status_matriculas,
)
from radar.adapters.banco.trava import trava
from radar.adapters.mapas.consultas import (
    cidades_com_mapa,
    medir,
    municipio_por_nome,
    ufs_com_mapa,
    versao_mapas,
)
from radar.adapters.nominatim import GeocoderFalhou
from radar.core.funil import aplicar_etapa1, perto_de_passar
from radar.core.geocodificacao import (
    EnderecoLido,
    ResultadoGeocoder,
    chave_cidade,
    chave_logradouro,
    ler_endereco,
    precisao_do_geocoder,
)
from radar.core.imovel import Imovel
from radar.core.localizacao import Medicao, Ponto, PrecisaoEndereco
from radar.core.municipios import UFS

NAO_ACHADO = Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)
# Número do advisory lock de quem consulta o geocodificador (um processo por vez).
TRAVA_GEOCODIFICADOR = 7_324_001
OUTRO_PROCESSO = "outro processo está consultando o Nominatim; o resto fica para a próxima rodada"


RESTO_DEPOIS = "o resto fica para a próxima rodada"


class Geocodificador(Protocol):
    def buscar(
        self, numero: int | None, logradouro: str, cidade: str, uf: str
    ) -> list[ResultadoGeocoder]: ...


class LimiteDeConsultas(GeocoderFalhou):
    """A rodada chegou ao número máximo de consultas; o resto fica para a próxima."""


class _ComLimite:
    def __init__(self, geocodificador: Geocodificador, limite: int) -> None:
        self.geocodificador, self.limite, self.feitas = geocodificador, limite, 0

    def buscar(
        self, numero: int | None, logradouro: str, cidade: str, uf: str
    ) -> list[ResultadoGeocoder]:
        if self.feitas >= self.limite:
            raise LimiteDeConsultas(
                f"chegou ao limite de {self.limite} consultas ao Nominatim nesta rodada"
            )
        self.feitas += 1
        return self.geocodificador.buscar(numero, logradouro, cidade, uf)


def chave_geocodificacao(uf: str, cidade: str, lido: EnderecoLido) -> str:
    """O endereço como o geocodificador o recebe: UF, cidade, rua e número."""
    partes = [uf.upper(), chave_cidade(cidade), lido.logradouro, str(lido.numero or "")]
    return hashlib.sha256("|".join(partes).encode("utf-8")).hexdigest()


def _geocodificar(
    conexao: Connection,
    uf: str,
    cidade: str,
    bairro: str,
    lido: EnderecoLido,
    geocodificador: Geocodificador | None,
    agora: datetime | None,
) -> tuple[PrecisaoEndereco, Ponto | None] | None:
    """Do cache, ou do geocodificador (e guarda); `None` se não há como saber agora."""
    chave = chave_geocodificacao(uf, cidade, lido)
    guardada = geocodificacao_guardada(conexao, chave)
    if guardada is not None:
        return guardada
    if geocodificador is None or agora is None:
        return None
    resultados = geocodificador.buscar(lido.numero, lido.logradouro, cidade, uf)
    precisao, ponto = precisao_do_geocoder(lido.numero, uf, cidade, bairro, resultados)
    guardar_geocodificacao(conexao, chave, precisao, ponto, agora)
    return precisao, ponto


def medir_endereco(
    conexao: Connection,
    uf: str,
    cidade: str,
    bairro: str,
    endereco: str,
    ponto: Ponto | None = None,
    geocodificador: Geocodificador | None = None,
    agora: datetime | None = None,
) -> Medicao | None:
    """Mede o endereço; `None` quando ele não está no cache e não há geocodificador.

    Com `ponto` dado, o endereço não é procurado (vale como achado pelo número). Cidade fora dos
    mapas carregados (inclusive de estado sem mapa) não é consultada: fica não achada.
    `GeocoderFalhou` sobe para quem chamou, sem nada guardado.
    """
    municipio = municipio_por_nome(conexao, uf, cidade)
    if ponto is not None:
        return Medicao(PrecisaoEndereco.NUMERO, ponto, medir(conexao, ponto, municipio or "", uf))
    lido = ler_endereco(endereco)
    if municipio is None or lido is None:
        return NAO_ACHADO
    achado = _geocodificar(conexao, uf, cidade, bairro, lido, geocodificador, agora)
    if achado is None:
        return None
    precisao, ponto_achado = achado
    if ponto_achado is None:
        return NAO_ACHADO
    return Medicao(precisao, ponto_achado, medir(conexao, ponto_achado, municipio, uf))


LOTE = 100


def hash_endereco(imovel: Imovel) -> str:
    chave = "|".join(
        [
            imovel.uf.upper(),
            chave_cidade(imovel.cidade),
            chave_cidade(imovel.bairro),
            chave_logradouro(imovel.endereco),
        ]
    )
    return hashlib.sha256(chave.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ResumoLocalizacao:
    medidos: int
    ja_medidos: int
    por_precisao: Mapping[PrecisaoEndereco, int] = field(default_factory=dict)
    faltam_fontes: tuple[str, ...] = ()
    # Endereços que ficaram sem medição porque o geocodificador não pôde responder agora.
    pendentes: int = 0
    aviso: str | None = None
    # Longe do que o usuário procura e fora do cache: não gastam consulta no geocodificador.
    longe: int = 0


def numeros_perto(sessao: Session, imoveis: Mapping[str, Imovel]) -> frozenset[str] | None:
    """Quem está perto de passar na etapa 1 (`perto_de_passar`); `None` sem configuração (todos).

    A etapa 1 roda sem os dados de localização: as regras dela dependem do ponto que se procura.
    """
    configuracao = ler_configuracao(sessao)
    if configuracao is None:
        return None
    resultados = aplicar_etapa1(
        imoveis.values(),
        configuracao.preferencias,
        configuracao.custos,
        configuracao.regras,
        status_matriculas(sessao),
    )
    return frozenset(r.imovel.numero for r in resultados if perto_de_passar(r))


def localizar(
    fabrica: sessionmaker[Session],
    agora: datetime,
    todos: bool = False,
    geocodificador: Geocodificador | None = None,
    limite_consultas: int | None = None,
    prazo: timedelta | None = None,
    relogio: Callable[[], float] = time.monotonic,
) -> ResumoLocalizacao:
    """Mede os imóveis ativos cujo endereço ou versão dos mapas mudou (todos, com `todos`).

    Com `limite_consultas`, a rodada consulta no máximo tantos endereços novos no geocodificador
    (o ciclo diário não fica horas esperando); o resto fica pendente para a próxima.
    Com `prazo`, para de medir quando ele acaba: na nuvem, o e-mail vem depois e a rodada tem hora
    para terminar.
    """
    fim = None if prazo is None else relogio() + prazo.total_seconds()
    acabou = False
    if geocodificador is not None and limite_consultas is not None:
        geocodificador = _ComLimite(geocodificador, limite_consultas)
    with fabrica() as sessao:
        conexao = sessao.connection()
        versao = versao_mapas(conexao)
        if not ufs_com_mapa(conexao) or versao is None:
            return ResumoLocalizacao(0, 0, faltam_fontes=("municipios",))
        imoveis = imoveis_ativos(sessao)
        gravadas = medicoes_gravadas(sessao)
        perto = numeros_perto(sessao, imoveis)
        cidades = cidades_com_mapa(conexao)
        guardadas = chaves_geocodificadas(conexao)
    pendentes = [
        (imovel, hash_)
        for imovel in imoveis.values()
        for hash_ in [hash_endereco(imovel)]
        if todos or gravadas.get(imovel.numero) != (hash_, versao)
    ]
    contagem: Counter[PrecisaoEndereco] = Counter()
    sem_resposta = longe = 0
    aviso: str | None = None
    with trava(fabrica, TRAVA_GEOCODIFICADOR) as livre:
        if not livre and geocodificador is not None:
            geocodificador, aviso = None, OUTRO_PROCESSO
        for inicio in range(0, len(pendentes), LOTE):
            with fabrica.begin() as sessao:
                conexao = sessao.connection()
                for imovel, hash_ in pendentes[inicio : inicio + LOTE]:
                    argumentos = (imovel.uf, imovel.cidade, imovel.bairro, imovel.endereco, None)
                    procura = perto is None or imovel.numero in perto
                    if prazo is not None and fim is not None and not acabou and relogio() >= fim:
                        acabou = True
                        minutos = int(prazo.total_seconds() // 60)
                        aviso = f"chegou ao prazo de {minutos} minutos; {RESTO_DEPOIS}"
                    if acabou:
                        if procura:
                            sem_resposta += 1
                        else:
                            longe += 1
                        continue
                    lido = ler_endereco(imovel.endereco)
                    chave = (
                        None
                        if lido is None
                        else chave_geocodificacao(imovel.uf, imovel.cidade, lido)
                    )
                    # Sem resposta guardada e sem a quem perguntar: pula sem ir ao banco. São
                    # milhares por rodada, e com o banco longe cada consulta custa caro.
                    if (
                        chave is not None
                        and chave not in guardadas
                        and (geocodificador is None or not procura)
                        and (UFS.get(imovel.uf), chave_cidade(imovel.cidade)) in cidades
                    ):
                        if procura:
                            sem_resposta += 1
                        else:
                            longe += 1
                        continue
                    try:
                        medicao = medir_endereco(
                            conexao, *argumentos, geocodificador if procura else None, agora
                        )
                    except GeocoderFalhou as erro:
                        # Para de consultar nesta rodada: não insiste com o serviço.
                        geocodificador, aviso = None, str(erro)
                        medicao = medir_endereco(conexao, *argumentos)
                    if medicao is None:
                        if procura:
                            sem_resposta += 1
                        else:
                            longe += 1
                        continue
                    if chave is not None:
                        guardadas.add(chave)
                    gravar_medicao(sessao, imovel.numero, medicao, hash_, versao, agora)
                    contagem[medicao.precisao] += 1
    return ResumoLocalizacao(
        len(pendentes) - sem_resposta - longe,
        len(imoveis) - len(pendentes),
        dict(contagem),
        pendentes=sem_resposta,
        aviso=aviso,
        longe=longe,
    )
