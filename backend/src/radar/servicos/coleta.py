"""Uma coleta: obter o CSV, comparar com o banco, gravar e registrar a tentativa."""

import hashlib
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_nova_versao,
    imoveis_ativos,
    numeros_fora_da_lista,
    registrar_coleta,
    ufs_guardadas,
    ultima_tentativa_download,
    ultima_versao,
    ultimo_bloqueio,
)
from radar.adapters.csv_caixa import CsvInvalido, ler_csv_caixa
from radar.adapters.download_caixa import ErroDownload
from radar.core.coleta import (
    OrigemColeta,
    RegistroColeta,
    ResultadoColeta,
    VersaoCsv,
    data_geracao_anterior,
    foi_bloqueio,
    parece_cortada,
    proximo_download_liberado,
)
from radar.core.historico import comparar_listas
from radar.core.imovel import FonteImovel
from radar.core.municipios import Municipios


class ColetaAdiada(Exception):
    """O último download foi há pouco; nada foi acessado nem gravado."""

    def __init__(self, liberada_em: datetime, por_bloqueio: bool = False) -> None:
        super().__init__(f"Próximo download liberado em {liberada_em.isoformat()}")
        self.liberada_em = liberada_em
        self.por_bloqueio = por_bloqueio  # vale o bloqueio recente, não o intervalo do estado


@dataclass(frozen=True)
class RelatorioColeta:
    registro: RegistroColeta
    ignoradas: int
    duplicados: int
    cidades_sem_par: Mapping[str, int] = field(default_factory=dict)  # nome -> imóveis


def _erro_curto(erro: SQLAlchemyError) -> str:
    if isinstance(erro, DBAPIError):
        return f"{type(erro).__name__}: {erro.orig}"
    primeira = str(erro).splitlines()[0] if str(erro) else ""
    return f"{type(erro).__name__}: {primeira}"


def _gravar_copia(conteudo: bytes, destino: Path) -> None:
    temporario = destino.with_suffix(".csv.tmp")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario.write_bytes(conteudo)
        temporario.replace(destino)
    except OSError:
        temporario.unlink(missing_ok=True)
        raise


def executar_coleta(
    fabrica: sessionmaker[Session],
    obter_csv: Callable[[], bytes],
    origem: OrigemColeta,
    dados_dir: Path,
    agora: datetime,
    intervalo_minimo: timedelta,
    uf: str | None,
    municipios: Municipios,
) -> RelatorioColeta:
    """Coleta um estado. `uf` é obrigatória no download; com arquivo vale a UF do CSV.

    O intervalo mínimo protege a Caixa: não vale para arquivo nem para a cópia do GitHub.
    """
    if origem != OrigemColeta.ARQUIVO and uf is None:
        raise ValueError("o download precisa da UF do estado")
    if origem == OrigemColeta.DOWNLOAD:
        assert uf is not None
        with fabrica() as sessao:
            bloqueio = ultimo_bloqueio(sessao)
            liberada_em = proximo_download_liberado(
                ultima_tentativa_download(sessao, uf), bloqueio, agora, intervalo_minimo
            )
        if liberada_em is not None:
            por_bloqueio = bloqueio is not None and bloqueio + intervalo_minimo == liberada_em
            raise ColetaAdiada(liberada_em, por_bloqueio)

    uf_do_registro = uf

    def encerrar(
        resultado: ResultadoColeta,
        *,
        status_http: int | None = None,
        hash_csv: str | None = None,
        erro: str | None = None,
        ignoradas: int = 0,
        duplicados: int = 0,
    ) -> RelatorioColeta:
        registro = RegistroColeta(
            iniciada_em=agora,
            origem=origem,
            resultado=resultado,
            status_http=status_http,
            hash_csv=hash_csv,
            erro=erro,
            uf=uf_do_registro,
        )
        with fabrica.begin() as sessao:
            registrar_coleta(sessao, registro)
        return RelatorioColeta(registro, ignoradas, duplicados)

    status_ok = 200 if origem != OrigemColeta.ARQUIVO else None
    try:
        conteudo = obter_csv()
    except ErroDownload as erro:
        return encerrar(ResultadoColeta.FALHA, status_http=erro.status_http, erro=str(erro))
    except OSError as erro:
        return encerrar(ResultadoColeta.FALHA, erro=str(erro))

    hash_csv = hashlib.sha256(conteudo).hexdigest()
    try:
        leitura = ler_csv_caixa(conteudo)
    except CsvInvalido as erro:
        return encerrar(
            ResultadoColeta.FALHA, status_http=status_ok, hash_csv=hash_csv, erro=str(erro)
        )
    if not leitura.imoveis:
        return encerrar(
            ResultadoColeta.FALHA,
            status_http=status_ok,
            hash_csv=hash_csv,
            erro="nenhum imóvel no CSV; nada foi alterado",
            ignoradas=leitura.ignoradas,
        )
    if uf is not None and leitura.uf != uf:
        return encerrar(
            ResultadoColeta.FALHA,
            status_http=status_ok,
            hash_csv=hash_csv,
            erro=f"CSV de {leitura.uf}, esperado {uf}; nada foi alterado",
            ignoradas=leitura.ignoradas,
        )
    uf_do_registro = uf_csv = leitura.uf
    assert uf_csv is not None  # há imóveis, e todos têm a mesma UF

    with fabrica() as sessao:
        anterior = ultima_versao(sessao, uf_csv)
    if anterior is not None and anterior.hash == hash_csv:
        return encerrar(ResultadoColeta.SEM_MUDANCA, status_http=status_ok, hash_csv=hash_csv)

    velha = anterior is not None and data_geracao_anterior(
        leitura.data_geracao, anterior.data_geracao
    )
    if origem == OrigemColeta.GITHUB and anterior is not None:
        mesma = leitura.data_geracao is not None and leitura.data_geracao == anterior.data_geracao
        if velha or mesma:
            # O PC já pode ter trazido da Caixa uma lista igual ou mais nova que a da cópia.
            return encerrar(ResultadoColeta.SEM_MUDANCA, status_http=status_ok, hash_csv=hash_csv)
        with fabrica() as sessao:
            ativos = len(imoveis_ativos(sessao, uf_csv, FonteImovel.CAIXA))
        if parece_cortada(len(leitura.imoveis), ativos):
            return encerrar(
                ResultadoColeta.FALHA,
                status_http=status_ok,
                hash_csv=hash_csv,
                erro=(
                    f"a lista veio com {len(leitura.imoveis)} imóveis e a guardada tem {ativos}: "
                    "parece cortada; nada foi alterado"
                ),
                ignoradas=leitura.ignoradas,
            )

    if anterior is not None and velha:
        return encerrar(
            ResultadoColeta.FALHA,
            status_http=status_ok,
            hash_csv=hash_csv,
            erro=(
                f"CSV gerado em {leitura.data_geracao}, mais antigo que a última versão "
                f"({anterior.data_geracao}); nada foi alterado"
            ),
            ignoradas=leitura.ignoradas,
        )

    with fabrica() as sessao:
        guardadas = ufs_guardadas(sessao, (i.numero for i in leitura.imoveis))
    for imovel in leitura.imoveis:
        uf_antiga = guardadas.get(imovel.numero)
        if uf_antiga is not None and uf_antiga != uf_csv:
            return encerrar(
                ResultadoColeta.FALHA,
                status_http=status_ok,
                hash_csv=hash_csv,
                erro=f"imóvel {imovel.numero} já está guardado como {uf_antiga}; nada foi alterado",
                ignoradas=leitura.ignoradas,
            )

    arquivo = f"caixa/versoes/{hash_csv}.csv"
    try:
        _gravar_copia(conteudo, dados_dir / arquivo)
    except OSError as erro:
        return encerrar(
            ResultadoColeta.FALHA,
            status_http=status_ok,
            hash_csv=hash_csv,
            erro=str(erro),
            ignoradas=leitura.ignoradas,
        )

    versao = VersaoCsv(
        hash=hash_csv,
        data_geracao=leitura.data_geracao,
        arquivo=arquivo,
        criada_em=agora,
        uf=uf_csv,
    )
    try:
        with fabrica.begin() as sessao:
            diferencas = comparar_listas(
                imoveis_ativos(sessao, uf_csv, FonteImovel.CAIXA),
                numeros_fora_da_lista(sessao, uf_csv, FonteImovel.CAIXA),
                leitura.imoveis,
            )
            gravar_nova_versao(sessao, versao, diferencas)
            registro = RegistroColeta(
                iniciada_em=agora,
                origem=origem,
                resultado=ResultadoColeta.NOVA_VERSAO,
                status_http=status_ok,
                hash_csv=hash_csv,
                entraram=diferencas.entraram,
                sairam=len(diferencas.sairam),
                alterados=len(diferencas.alterados),
                uf=uf_csv,
            )
            registrar_coleta(sessao, registro)
    except SQLAlchemyError as erro:
        try:
            return encerrar(
                ResultadoColeta.FALHA,
                status_http=status_ok,
                hash_csv=hash_csv,
                erro=_erro_curto(erro),
                ignoradas=leitura.ignoradas,
            )
        except SQLAlchemyError:
            raise erro from None
    sem_par = Counter(
        i.cidade for i in leitura.imoveis if municipios.por_nome(i.uf, i.cidade) is None
    )
    return RelatorioColeta(registro, leitura.ignoradas, diferencas.duplicados, dict(sem_par))


PAUSA_ENTRE_ESTADOS = timedelta(seconds=60)


@dataclass(frozen=True)
class ResultadoEstado:
    uf: str
    relatorio: RelatorioColeta | None  # None: adiado ou pulado, nada foi baixado
    adiada_ate: datetime | None = None
    pulado_por_bloqueio: bool = False
    adiada_por_bloqueio: bool = False  # o adiamento vem de um bloqueio, não deste estado
    # O ciclo diário adiou porque outro estado baixou há pouco: um download por vez, com pausa.
    adiada_por_download_recente: bool = False


def coletar_estados(
    fabrica: sessionmaker[Session],
    baixar: Callable[[str], bytes],
    ufs: Sequence[str],
    municipios: Municipios,
    dados_dir: Path,
    relogio: Callable[[], datetime],
    intervalo_minimo: timedelta,
    esperar: Callable[[timedelta], None],
) -> list[ResultadoEstado]:
    """Coleta os estados em ordem alfabética, com pausa entre downloads; para no bloqueio."""
    resultados: list[ResultadoEstado] = []
    ja_baixou = False
    bloqueado = False

    for uf in sorted(ufs):
        if bloqueado:
            resultados.append(ResultadoEstado(uf, None, pulado_por_bloqueio=True))
            continue

        def obter(uf: str = uf) -> bytes:
            nonlocal ja_baixou
            if ja_baixou:
                esperar(PAUSA_ENTRE_ESTADOS)
            ja_baixou = True
            return baixar(uf)

        try:
            relatorio = executar_coleta(
                fabrica,
                obter,
                OrigemColeta.DOWNLOAD,
                dados_dir,
                relogio(),
                intervalo_minimo,
                uf,
                municipios,
            )
        except ColetaAdiada as adiada:
            resultados.append(
                ResultadoEstado(
                    uf,
                    None,
                    adiada_ate=adiada.liberada_em,
                    adiada_por_bloqueio=adiada.por_bloqueio,
                )
            )
            continue
        resultados.append(ResultadoEstado(uf, relatorio))
        bloqueado = foi_bloqueio(relatorio.registro)
    return resultados
