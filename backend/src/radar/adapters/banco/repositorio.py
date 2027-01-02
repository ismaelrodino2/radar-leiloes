"""Consultas e gravações no banco. Nada aqui dá commit: quem chama controla a transação."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import ColumnElement, Connection, Select, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import InstrumentedAttribute, Session

from radar.adapters.banco.modelos import (
    AberturaRadarModelo,
    AnaliseModelo,
    AnotacaoModelo,
    ColetaModelo,
    ConfiguracaoModelo,
    DocumentoModelo,
    EnvioModelo,
    GeocodificacaoModelo,
    HistoricoImovelModelo,
    ImovelModelo,
    LugarEvitadoModelo,
    MedicaoLocalizacaoModelo,
    VersaoCsvModelo,
    VisitaModelo,
)
from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.analise import (
    AnaliseEdital,
    AnaliseMatricula,
    Onus,
    RegistroAnalise,
    TipoOnus,
    UsoModelo,
)
from radar.core.anotacoes import Anotacao, Ocupacao
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta, VersaoCsv
from radar.core.configuracao import Configuracao
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from radar.core.estado import StatusVisita, Verificacao
from radar.core.geocodificacao import chave_cidade
from radar.core.historico import Diferencas, EventoHistorico, QuedaPreco, RegistroHistorico
from radar.core.imovel import FonteImovel, Imovel, Modalidade
from radar.core.inicio import MarcasAbertura
from radar.core.localizacao import (
    PONTOS_PADRAO,
    Faixa,
    Medicao,
    ParametrosLocalizacao,
    Ponto,
    PrecisaoEndereco,
    SinaisCidade,
    SinaisLocalizacao,
)
from radar.core.lote import DadosLote
from radar.core.municipios import Municipio
from radar.core.notificacao import RegistroEnvio
from radar.core.pagina import LeituraPagina, Link
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras, Perfil, Regra
from radar.core.regras_localizacao import LugarEvitado

if TYPE_CHECKING:
    from radar.servicos.verificacao import VisitaRecebida

_CAMPOS_IMOVEL = (
    "uf",
    "cidade",
    "bairro",
    "endereco",
    "preco",
    "avaliacao",
    "desconto",
    "aceita_financiamento",
    "descricao",
    "link",
)


class ImovelDesconhecido(Exception):
    """O número citado não é de nenhum imóvel que o radar coletou."""


def _campos(imovel: Imovel) -> dict[str, Any]:
    campos: dict[str, Any] = {nome: getattr(imovel, nome) for nome in _CAMPOS_IMOVEL}
    campos["modalidade"] = imovel.modalidade.value
    campos["fonte"] = imovel.fonte.value
    campos["lote"] = imovel.lote.para_json() if imovel.lote is not None else None
    return campos


def _para_imovel(modelo: ImovelModelo | HistoricoImovelModelo) -> Imovel:
    return Imovel(
        numero=modelo.numero,
        modalidade=Modalidade(modelo.modalidade),
        fonte=FonteImovel(modelo.fonte),
        lote=DadosLote.de_json(modelo.lote) if modelo.lote is not None else None,
        **{nome: getattr(modelo, nome) for nome in _CAMPOS_IMOVEL},
    )


def ultima_versao(
    sessao: Session, uf: str | None = None, fonte: FonteImovel = FonteImovel.CAIXA
) -> VersaoCsv | None:
    """A versão mais recente da lista da fonte; com `uf`, a do estado (sem ela, a de qualquer
    estado)."""
    consulta = (
        select(VersaoCsvModelo)
        .where(VersaoCsvModelo.fonte == fonte.value)
        .order_by(VersaoCsvModelo.criada_em.desc(), VersaoCsvModelo.id.desc())
    )
    if uf is not None:
        consulta = consulta.where(VersaoCsvModelo.uf == uf)
    modelo = sessao.scalars(consulta).first()
    if modelo is None:
        return None
    return VersaoCsv(
        hash=modelo.hash,
        data_geracao=modelo.data_geracao,
        arquivo=modelo.arquivo,
        criada_em=modelo.criada_em,
        uf=modelo.uf,
        fonte=FonteImovel(modelo.fonte),
    )


def _so_de[*Ts](
    consulta: Select[*Ts], coluna: InstrumentedAttribute[str], numeros: Collection[str] | None
) -> Select[*Ts]:
    """Filtra pelos `numeros`; `None` é todos."""
    return consulta if numeros is None else consulta.where(coluna.in_(list(numeros)))


def imoveis_ativos(
    sessao: Session,
    uf: str | None = None,
    fonte: FonteImovel | None = None,
    numeros: Collection[str] | None = None,
) -> dict[str, Imovel]:
    """Os imóveis na lista, de todas as fontes ou só de `fonte`.

    Quem compara com uma lista nova precisa passar a fonte dela: senão os imóveis das outras
    fontes sairiam como "saiu da lista".
    """
    consulta = select(ImovelModelo).where(ImovelModelo.saiu_em.is_(None))
    if fonte is not None:
        consulta = consulta.where(ImovelModelo.fonte == fonte.value)
    if uf is not None:
        consulta = consulta.where(ImovelModelo.uf == uf)
    modelos = sessao.scalars(_so_de(consulta, ImovelModelo.numero, numeros))
    return {m.numero: _para_imovel(m) for m in modelos}


def imoveis_fora_da_lista(
    sessao: Session, numeros: Collection[str] | None = None
) -> dict[str, Imovel]:
    consulta = select(ImovelModelo).where(ImovelModelo.saiu_em.is_not(None))
    modelos = sessao.scalars(_so_de(consulta, ImovelModelo.numero, numeros))
    return {m.numero: _para_imovel(m) for m in modelos}


def numeros_fora_da_lista(
    sessao: Session, uf: str, fonte: FonteImovel = FonteImovel.CAIXA
) -> set[str]:
    return set(
        sessao.scalars(
            select(ImovelModelo.numero).where(
                ImovelModelo.saiu_em.is_not(None),
                ImovelModelo.uf == uf,
                ImovelModelo.fonte == fonte.value,
            )
        )
    )


def ufs_guardadas(sessao: Session, numeros: Iterable[str]) -> dict[str, str]:
    """A UF com que cada número de imóvel (dos que já existem) está guardado."""
    lista = list(numeros)
    guardadas: dict[str, str] = {}
    for inicio in range(0, len(lista), 5000):
        linhas = sessao.execute(
            select(ImovelModelo.numero, ImovelModelo.uf).where(
                ImovelModelo.numero.in_(lista[inicio : inicio + 5000])
            )
        )
        guardadas.update({numero: uf for numero, uf in linhas})
    return guardadas


def gravar_nova_versao(sessao: Session, versao: VersaoCsv, diferencas: Diferencas) -> None:
    quando = versao.criada_em
    modelo_versao = VersaoCsvModelo(
        hash=versao.hash,
        data_geracao=versao.data_geracao,
        arquivo=versao.arquivo,
        criada_em=quando,
        uf=versao.uf,
        fonte=versao.fonte.value,
    )
    sessao.add(modelo_versao)
    sessao.flush()

    def registrar(numero: str, campos: dict[str, Any], evento: EventoHistorico) -> None:
        sessao.add(
            HistoricoImovelModelo(
                numero=numero,
                versao_id=modelo_versao.id,
                registrado_em=quando,
                evento=evento.value,
                **campos,
            )
        )

    for imovel in diferencas.novos:
        campos = _campos(imovel)
        sessao.add(
            ImovelModelo(
                numero=imovel.numero,
                primeiro_visto_em=quando,
                atualizado_em=quando,
                saiu_em=None,
                **campos,
            )
        )
        sessao.flush()
        registrar(imovel.numero, campos, EventoHistorico.ENTROU)

    for imoveis, evento in (
        (diferencas.voltaram, EventoHistorico.VOLTOU),
        (diferencas.alterados, EventoHistorico.MUDOU),
    ):
        for imovel in imoveis:
            modelo = sessao.get(ImovelModelo, imovel.numero)
            assert modelo is not None
            campos = _campos(imovel)
            for nome, valor in campos.items():
                setattr(modelo, nome, valor)
            modelo.atualizado_em = quando
            modelo.saiu_em = None
            registrar(imovel.numero, campos, evento)

    for numero in diferencas.sairam:
        modelo = sessao.get(ImovelModelo, numero)
        assert modelo is not None
        modelo.saiu_em = quando
        modelo.atualizado_em = quando
        registrar(numero, _campos(_para_imovel(modelo)), EventoHistorico.SAIU)
    sessao.flush()


def registrar_coleta(sessao: Session, registro: RegistroColeta) -> None:
    sessao.add(
        ColetaModelo(
            iniciada_em=registro.iniciada_em,
            origem=registro.origem.value,
            resultado=registro.resultado.value,
            status_http=registro.status_http,
            hash_csv=registro.hash_csv,
            entraram=registro.entraram,
            sairam=registro.sairam,
            alterados=registro.alterados,
            erro=registro.erro,
            uf=registro.uf,
            fonte=registro.fonte.value,
        )
    )
    sessao.flush()


# Os intervalos e as pausas protegem a Caixa: só os downloads dela contam.
_DOWNLOAD_DA_CAIXA = (
    ColetaModelo.origem == OrigemColeta.DOWNLOAD.value,
    ColetaModelo.fonte == FonteImovel.CAIXA.value,
)


def ultima_tentativa_download(sessao: Session, uf: str) -> datetime | None:
    """Quando foi o último download (certo ou não) da Caixa no estado."""
    return sessao.scalars(
        select(ColetaModelo.iniciada_em)
        .where(*_DOWNLOAD_DA_CAIXA, ColetaModelo.uf == uf)
        .order_by(ColetaModelo.iniciada_em.desc())
    ).first()


def ultimo_download(sessao: Session) -> datetime | None:
    """Quando foi o último download (certo ou não) da Caixa, de qualquer estado."""
    return sessao.scalars(
        select(ColetaModelo.iniciada_em)
        .where(*_DOWNLOAD_DA_CAIXA)
        .order_by(ColetaModelo.iniciada_em.desc())
    ).first()


def ultimo_bloqueio(sessao: Session) -> datetime | None:
    """Quando a Caixa respondeu com redirecionamento (bloqueio) pela última vez, em qualquer UF."""
    return sessao.scalars(
        select(ColetaModelo.iniciada_em)
        .where(
            *_DOWNLOAD_DA_CAIXA,
            ColetaModelo.status_http >= 300,
            ColetaModelo.status_http < 400,
        )
        .order_by(ColetaModelo.iniciada_em.desc())
    ).first()


def _registro_coleta(m: ColetaModelo) -> RegistroColeta:
    return RegistroColeta(
        iniciada_em=m.iniciada_em,
        origem=OrigemColeta(m.origem),
        resultado=ResultadoColeta(m.resultado),
        status_http=m.status_http,
        hash_csv=m.hash_csv,
        entraram=m.entraram,
        sairam=m.sairam,
        alterados=m.alterados,
        erro=m.erro,
        uf=m.uf,
        fonte=FonteImovel(m.fonte),
    )


def ultimas_coletas(sessao: Session, limite: int = 20) -> list[RegistroColeta]:
    modelos = sessao.scalars(
        select(ColetaModelo)
        .order_by(ColetaModelo.iniciada_em.desc(), ColetaModelo.id.desc())
        .limit(limite)
    )
    return [_registro_coleta(m) for m in modelos]


def coletas_da_fonte(sessao: Session, fonte: FonteImovel, limite: int = 20) -> list[RegistroColeta]:
    """As coletas mais recentes de uma fonte, de todos os estados."""
    modelos = sessao.scalars(
        select(ColetaModelo)
        .where(ColetaModelo.fonte == fonte.value)
        .order_by(ColetaModelo.iniciada_em.desc(), ColetaModelo.id.desc())
        .limit(limite)
    )
    return [_registro_coleta(m) for m in modelos]


def ultima_coleta(
    sessao: Session, uf: str, fonte: FonteImovel = FonteImovel.CAIXA
) -> RegistroColeta | None:
    """A coleta mais recente do estado na fonte, falha ou não."""
    modelo = sessao.scalars(
        select(ColetaModelo)
        .where(ColetaModelo.uf == uf, ColetaModelo.fonte == fonte.value)
        .order_by(ColetaModelo.iniciada_em.desc(), ColetaModelo.id.desc())
        .limit(1)
    ).first()
    return _registro_coleta(modelo) if modelo is not None else None


def ultima_coleta_ok(
    sessao: Session, uf: str | None = None, fonte: FonteImovel = FonteImovel.CAIXA
) -> RegistroColeta | None:
    """A coleta mais recente da fonte que não falhou; com `uf`, só as daquele estado."""
    consulta = select(ColetaModelo).where(
        ColetaModelo.resultado != ResultadoColeta.FALHA.value,
        ColetaModelo.fonte == fonte.value,
    )
    if uf is not None:
        consulta = consulta.where(ColetaModelo.uf == uf)
    modelo = sessao.scalars(
        consulta.order_by(ColetaModelo.iniciada_em.desc(), ColetaModelo.id.desc()).limit(1)
    ).first()
    return _registro_coleta(modelo) if modelo is not None else None


def historico_do_imovel(sessao: Session, numero: str) -> list[RegistroHistorico]:
    modelos = sessao.scalars(
        select(HistoricoImovelModelo)
        .where(HistoricoImovelModelo.numero == numero)
        .order_by(HistoricoImovelModelo.registrado_em, HistoricoImovelModelo.id)
    )
    return [
        RegistroHistorico(
            registrado_em=m.registrado_em,
            evento=EventoHistorico(m.evento),
            imovel=_para_imovel(m),
        )
        for m in modelos
    ]


def contar_downloads(sessao: Session, desde: datetime) -> tuple[int, int]:
    """Devolve (downloads da Caixa tentados desde `desde`, quantos com status HTTP 3xx)."""
    bloqueado = func.count().filter(ColetaModelo.status_http.between(300, 399))
    linha = sessao.execute(
        select(func.count(), bloqueado).where(
            *_DOWNLOAD_DA_CAIXA,
            ColetaModelo.iniciada_em >= desde,
        )
    ).one()
    return linha[0], linha[1]


def ler_configuracao(sessao: Session) -> Configuracao | None:
    m = sessao.get(ConfiguracaoModelo, 1)
    if m is None:
        return None
    return Configuracao(
        preferencias=Preferencias(
            caixa_disponivel=m.caixa_disponivel,
            estados={
                uf: frozenset(Municipio(i["codigo"], i["nome"], uf) for i in itens)
                for uf, itens in m.estados.items()
            },
            preco_minimo=m.preco_minimo,
            preco_maximo=m.preco_maximo,
            desconto_minimo=m.desconto_minimo,
            financiar=m.financiar,
            percentual_financiado=m.percentual_financiado,
        ),
        custos=ParametrosCusto(
            itbi_percentual_padrao=m.itbi_percentual_padrao,
            itbi_por_municipio={
                Municipio(i["codigo"], i["nome"], i["uf"]): Decimal(i["percentual"])
                for i in m.itbi_por_municipio
            },
            registro_percentual=m.registro_percentual,
            comissao_leiloeiro_percentual=m.comissao_leiloeiro_percentual,
            manutencao_mensal=m.manutencao_mensal,
        ),
        regras=ConfiguracaoRegras(
            perfil=Perfil(m.perfil),
            ligadas=frozenset(Regra(r) for r in m.regras_ligadas),
            folga_caixa_percentual=m.folga_caixa_percentual,
            area_minima_m2=m.area_minima_m2,
        ),
        localizacao=ParametrosLocalizacao(
            limite=m.localizacao_limite,
            pontos=_pontos_localizacao(m.localizacao_pontos),
        ),
    )


def _pontos_localizacao(gravados: dict[str, int]) -> dict[Faixa, int]:
    """O padrão, com o que foi gravado por cima: faixa nova do código ganha o padrão, e chave
    que o código não conhece mais é ignorada."""
    conhecidas = {f.value for f in Faixa}
    return {
        **PONTOS_PADRAO,
        **{Faixa(chave): int(valor) for chave, valor in gravados.items() if chave in conhecidas},
    }


def gravar_configuracao(sessao: Session, configuracao: Configuracao, agora: datetime) -> None:
    pref, custos, regras = configuracao.preferencias, configuracao.custos, configuracao.regras
    modelo = sessao.get(ConfiguracaoModelo, 1)
    if modelo is None:
        modelo = ConfiguracaoModelo(id=1)
        sessao.add(modelo)
    modelo.caixa_disponivel = pref.caixa_disponivel
    modelo.estados = {
        uf: [{"codigo": m.codigo, "nome": m.nome} for m in sorted(escolhidos)]
        for uf, escolhidos in sorted(pref.estados.items())
    }
    modelo.preco_minimo = pref.preco_minimo
    modelo.preco_maximo = pref.preco_maximo
    modelo.desconto_minimo = pref.desconto_minimo
    modelo.financiar = pref.financiar
    modelo.percentual_financiado = pref.percentual_financiado
    modelo.itbi_percentual_padrao = custos.itbi_percentual_padrao
    modelo.itbi_por_municipio = [
        {"codigo": m.codigo, "nome": m.nome, "uf": m.uf, "percentual": str(v)}
        for m, v in sorted(custos.itbi_por_municipio.items())
    ]
    modelo.registro_percentual = custos.registro_percentual
    modelo.comissao_leiloeiro_percentual = custos.comissao_leiloeiro_percentual
    modelo.manutencao_mensal = custos.manutencao_mensal
    modelo.perfil = regras.perfil.value
    modelo.regras_ligadas = sorted(r.value for r in regras.ligadas)
    modelo.folga_caixa_percentual = regras.folga_caixa_percentual
    modelo.area_minima_m2 = regras.area_minima_m2
    modelo.localizacao_limite = configuracao.localizacao.limite
    # Só o que difere do padrão: faixa no padrão acompanha o padrão do código (calibração).
    modelo.localizacao_pontos = {
        f.value: p for f, p in configuracao.localizacao.pontos.items() if PONTOS_PADRAO.get(f) != p
    }
    modelo.atualizada_em = agora
    sessao.flush()


def _janela(
    desde: datetime | None, apos_id: int | None, ate_id: int | None
) -> list[ColumnElement[bool]]:
    """Filtro de `historico_imoveis`: desde um horário e/ou entre dois ids (marcos do e-mail).

    O id vale mais que o horário: a coleta carimba o horário do início e grava no fim.
    """
    h = HistoricoImovelModelo
    filtros: list[ColumnElement[bool]] = []
    if desde is not None:
        filtros.append(h.registrado_em >= desde)
    if apos_id is not None:
        filtros.append(h.id > apos_id)
    if ate_id is not None:
        filtros.append(h.id <= ate_id)
    return filtros


def quedas_de_preco(
    sessao: Session,
    desde: datetime | None = None,
    *,
    apos_id: int | None = None,
    ate_id: int | None = None,
) -> list[QuedaPreco]:
    """Mudanças e voltas na janela em que o preço ficou menor que o registro anterior."""
    h = HistoricoImovelModelo
    anterior = func.lag(h.preco).over(partition_by=h.numero, order_by=(h.registrado_em, h.id))
    sub = select(h.id.label("id"), anterior.label("preco_antes")).subquery()
    linhas = sessao.execute(
        select(h, sub.c.preco_antes)
        .join(sub, sub.c.id == h.id)
        .where(
            *_janela(desde, apos_id, ate_id),
            h.evento.in_([EventoHistorico.MUDOU.value, EventoHistorico.VOLTOU.value]),
            sub.c.preco_antes.is_not(None),
            h.preco < sub.c.preco_antes,
        )
        .order_by(h.registrado_em.desc(), h.id.desc())
    )
    return [
        QuedaPreco(imovel=_para_imovel(m), preco_antes=antes, quando=m.registrado_em)
        for m, antes in linhas
    ]


def sairam_desde(
    sessao: Session,
    desde: datetime | None = None,
    *,
    apos_id: int | None = None,
    ate_id: int | None = None,
) -> list[RegistroHistorico]:
    """Eventos `saiu` na janela de imóveis que continuam fora da lista."""
    h = HistoricoImovelModelo
    modelos = sessao.scalars(
        select(h)
        .join(ImovelModelo, ImovelModelo.numero == h.numero)
        .where(
            h.evento == EventoHistorico.SAIU.value,
            *_janela(desde, apos_id, ate_id),
            ImovelModelo.saiu_em.is_not(None),
        )
        .order_by(h.registrado_em.desc(), h.id.desc())
    )
    return [
        RegistroHistorico(
            registrado_em=m.registrado_em,
            evento=EventoHistorico(m.evento),
            imovel=_para_imovel(m),
        )
        for m in modelos
    ]


def imovel_existe(sessao: Session, numero: str) -> bool:
    return sessao.get(ImovelModelo, numero) is not None


def ultimas_visitas(sessao: Session, so_ok: bool = False) -> dict[str, datetime]:
    """Número -> horário da última visita. `so_ok` ignora `erro` e `desafio`."""
    consulta = select(VisitaModelo.numero, func.max(VisitaModelo.visitada_em)).group_by(
        VisitaModelo.numero
    )
    if so_ok:
        consulta = consulta.where(VisitaModelo.status == "ok")
    return {numero: quando for numero, quando in sessao.execute(consulta)}


def ultimas_mudancas(
    sessao: Session, numeros: Collection[str] | None = None
) -> dict[str, datetime]:
    """Número -> horário do último evento `entrou`, `mudou` ou `voltou`."""
    eventos = [
        EventoHistorico.ENTROU.value,
        EventoHistorico.MUDOU.value,
        EventoHistorico.VOLTOU.value,
    ]
    consulta = (
        select(HistoricoImovelModelo.numero, func.max(HistoricoImovelModelo.registrado_em))
        .where(HistoricoImovelModelo.evento.in_(eventos))
        .group_by(HistoricoImovelModelo.numero)
    )
    linhas = sessao.execute(_so_de(consulta, HistoricoImovelModelo.numero, numeros))
    return {numero: quando for numero, quando in linhas}


def pedidos_de_reverificacao(sessao: Session) -> dict[str, datetime]:
    linhas = sessao.execute(
        select(ImovelModelo.numero, ImovelModelo.reverificar_em).where(
            ImovelModelo.reverificar_em.is_not(None)
        )
    )
    return {numero: quando for numero, quando in linhas if quando is not None}


@dataclass(frozen=True)
class ResumoVisita:
    id: int
    numero: str
    visitada_em: datetime
    status: StatusVisita
    tamanho_texto: int


def listar_visitas(sessao: Session, limite: int = 20) -> list[ResumoVisita]:
    """As últimas visitas, da mais recente para a mais antiga, sem carregar o texto."""
    linhas = sessao.execute(
        select(
            VisitaModelo.id,
            VisitaModelo.numero,
            VisitaModelo.visitada_em,
            VisitaModelo.status,
            func.length(VisitaModelo.texto),
        )
        .order_by(VisitaModelo.visitada_em.desc(), VisitaModelo.id.desc())
        .limit(limite)
    )
    return [
        ResumoVisita(id_, numero, quando, StatusVisita(status), tamanho)
        for id_, numero, quando, status, tamanho in linhas
    ]


def texto_da_visita(sessao: Session, id_visita: int) -> str | None:
    return sessao.scalar(select(VisitaModelo.texto).where(VisitaModelo.id == id_visita))


def achados_para_json(achados: Iterable[Achado]) -> list[dict[str, Any]]:
    return [
        {
            "regra": a.regra.value,
            "resultado": a.resultado.value,
            "fonte": a.fonte.value,
            "nota": a.nota,
        }
        for a in achados
    ]


def _achados_do_json(dados: list[dict[str, Any]]) -> tuple[Achado, ...]:
    return tuple(
        Achado(Regra(d["regra"]), ResultadoRegra(d["resultado"]), Fonte(d["fonte"]), d.get("nota"))
        for d in dados
    )


# Visita gravada antes da migração 0004 não tem leitura: nunca conta como "verificado".
_NOTA_SEM_LEITURA = "a visita ainda não foi interpretada; rode `radar visitas reprocessar`"
_SEM_LEITURA = tuple(
    Achado(regra, ResultadoRegra.NAO_VERIFICADO, Fonte.PAGINA, _NOTA_SEM_LEITURA)
    for regra in (
        Regra.GRAVAME,
        Regra.CONDOMINIO_TRIBUTOS,
        Regra.FRACAO_IDEAL,
        Regra.MATRICULA_INDISPONIVEL,
    )
)


def ultimas_verificacoes(
    sessao: Session, numeros: Collection[str] | None = None
) -> dict[str, Verificacao]:
    """Por imóvel, a última visita `ok`; sem nenhuma `ok`, a última de qualquer status.

    Combina com a fila, em que só a visita `ok` tira o imóvel da fila.
    """
    consulta = select(
        VisitaModelo.numero, VisitaModelo.visitada_em, VisitaModelo.status, VisitaModelo.achados
    ).order_by(VisitaModelo.visitada_em, VisitaModelo.id)
    linhas = sessao.execute(_so_de(consulta, VisitaModelo.numero, numeros))
    resultado: dict[str, Verificacao] = {}
    for numero, visitada_em, status, achados in linhas:
        atual = resultado.get(numero)
        if atual is not None and atual.status is StatusVisita.OK and status != "ok":
            continue
        if status == "ok":
            lidos = _SEM_LEITURA if achados is None else _achados_do_json(achados)
        else:
            lidos = ()
        resultado[numero] = Verificacao(visitada_em, StatusVisita(status), lidos)
    return resultado


def gravar_visita(
    sessao: Session,
    visita: "VisitaRecebida",
    agora: datetime,
    leitura: LeituraPagina | None = None,
) -> int:
    modelo = VisitaModelo(
        numero=visita.numero,
        visitada_em=agora,
        status=visita.status.value,
        url_final=visita.url_final,
        texto=visita.texto,
        links=[_link_para_json(link) for link in visita.links],
        imagens=list(visita.imagens),
        erro=visita.erro,
    )
    if leitura is not None:
        _aplicar_leitura(modelo, leitura)
    sessao.add(modelo)
    sessao.flush()
    return modelo.id


def _link_para_json(link: Link) -> dict[str, str]:
    """O `onclick` só entra quando existe: as visitas antigas guardam só texto e href."""
    json = {"texto": link.texto, "href": link.href}
    if link.onclick:
        json["onclick"] = link.onclick
    return json


def _aplicar_leitura(modelo: VisitaModelo, leitura: LeituraPagina) -> None:
    modelo.achados = achados_para_json(leitura.achados)
    modelo.codigo_edital = leitura.codigo_edital
    modelo.tem_link_matricula = leitura.tem_link_matricula
    modelo.site_leiloeiro = leitura.site_leiloeiro
    modelo.fotos = list(leitura.fotos)


@dataclass(frozen=True)
class VisitaParaReprocessar:
    id: int
    texto: str
    links: tuple[Link, ...]
    imagens: tuple[str, ...]


def contar_visitas_ok(sessao: Session) -> int:
    return (
        sessao.scalar(
            select(func.count()).select_from(VisitaModelo).where(VisitaModelo.status == "ok")
        )
        or 0
    )


def visitas_para_reprocessar(sessao: Session) -> list[VisitaParaReprocessar]:
    modelos = sessao.scalars(
        select(VisitaModelo).where(VisitaModelo.status == "ok").order_by(VisitaModelo.id)
    )
    return [
        VisitaParaReprocessar(
            m.id,
            m.texto,
            tuple(Link(x["texto"], x["href"], x.get("onclick", "")) for x in m.links),
            tuple(m.imagens),
        )
        for m in modelos
    ]


def atualizar_leitura(
    sessao: Session, id_visita: int, leitura: LeituraPagina, agora: datetime
) -> bool:
    """Grava a leitura nova na visita; devolve se ela difere da que estava guardada."""
    modelo = sessao.get(VisitaModelo, id_visita)
    if modelo is None:
        return False
    antes = (
        modelo.achados,
        modelo.codigo_edital,
        modelo.tem_link_matricula,
        modelo.site_leiloeiro,
        modelo.fotos,
    )
    _aplicar_leitura(modelo, leitura)
    modelo.reprocessada_em = agora
    depois = (
        modelo.achados,
        modelo.codigo_edital,
        modelo.tem_link_matricula,
        modelo.site_leiloeiro,
        modelo.fotos,
    )
    return antes != depois


def gravar_documento(sessao: Session, documento: RegistroDocumento) -> int:
    modelo = DocumentoModelo(
        numero=documento.numero,
        tipo=documento.tipo.value,
        codigo=documento.codigo,
        url=documento.url,
        status=documento.status.value,
        arquivo=documento.arquivo,
        tamanho=documento.tamanho,
        tentado_em=documento.tentado_em,
        status_http=documento.status_http,
        erro=documento.erro,
        texto=documento.texto,
        dados=documento.dados,
    )
    sessao.add(modelo)
    sessao.flush()
    return modelo.id


def _registro(m: DocumentoModelo) -> RegistroDocumento:
    return RegistroDocumento(
        numero=m.numero,
        tipo=TipoDocumento(m.tipo),
        url=m.url,
        status=StatusDocumento(m.status),
        tentado_em=m.tentado_em,
        codigo=m.codigo,
        arquivo=m.arquivo,
        tamanho=m.tamanho,
        status_http=m.status_http,
        erro=m.erro,
        texto=m.texto,
        dados=m.dados,
    )


def ultimos_documentos(sessao: Session, tipo: TipoDocumento) -> dict[str, RegistroDocumento]:
    """O registro mais recente de cada imóvel, para o tipo pedido."""
    modelos = sessao.scalars(
        select(DocumentoModelo)
        .where(DocumentoModelo.tipo == tipo.value)
        .order_by(DocumentoModelo.tentado_em, DocumentoModelo.id)
    )
    return {m.numero: _registro(m) for m in modelos}


def ultimo_documento(
    sessao: Session, numero: str, tipo: TipoDocumento, so_baixado: bool = False
) -> RegistroDocumento | None:
    """A tentativa mais recente de um imóvel, para o tipo pedido (`so_baixado`: a última boa)."""
    filtros = [DocumentoModelo.numero == numero, DocumentoModelo.tipo == tipo.value]
    if so_baixado:
        filtros.append(DocumentoModelo.status == StatusDocumento.BAIXADO.value)
    modelo = sessao.scalars(
        select(DocumentoModelo)
        .where(*filtros)
        .order_by(DocumentoModelo.tentado_em.desc(), DocumentoModelo.id.desc())
        .limit(1)
    ).first()
    return _registro(modelo) if modelo is not None else None


def edital_baixado_do_codigo(sessao: Session, codigo: str) -> RegistroDocumento | None:
    """O download `baixado` mais recente desse código de edital, de qualquer imóvel."""
    modelo = sessao.scalars(
        select(DocumentoModelo)
        .where(
            DocumentoModelo.tipo == TipoDocumento.EDITAL.value,
            DocumentoModelo.codigo == codigo,
            DocumentoModelo.status == StatusDocumento.BAIXADO.value,
        )
        .order_by(DocumentoModelo.tentado_em.desc(), DocumentoModelo.id.desc())
        .limit(1)
    ).first()
    return _registro(modelo) if modelo is not None else None


def houve_redirecionamento_de_edital(sessao: Session, desde: datetime) -> bool:
    """Algum pedido de edital recebeu um redirecionamento (3xx) a partir de `desde`?"""
    achado = sessao.scalars(
        select(DocumentoModelo.id)
        .where(
            DocumentoModelo.tipo == TipoDocumento.EDITAL.value,
            DocumentoModelo.status_http >= 300,
            DocumentoModelo.status_http < 400,
            DocumentoModelo.tentado_em >= desde,
        )
        .limit(1)
    ).first()
    return achado is not None


def dados_dos_editais(
    sessao: Session, numeros: Collection[str] | None = None
) -> dict[str, dict[str, dict[str, Any]]]:
    """Os dados lidos de cada edital `baixado`: imóvel, depois código do edital.

    Para cada código vale o download mais recente; o último código de cada imóvel é o do edital
    baixado mais recentemente. Uma tentativa mais nova com `erro` ou `indisponivel` não apaga
    esses dados. Não traz o texto do edital, que é grande.
    """
    consulta = (
        select(DocumentoModelo.numero, DocumentoModelo.codigo, DocumentoModelo.dados)
        .where(
            DocumentoModelo.tipo == TipoDocumento.EDITAL.value,
            DocumentoModelo.status == StatusDocumento.BAIXADO.value,
            DocumentoModelo.dados.is_not(None),
            DocumentoModelo.codigo.is_not(None),
        )
        .order_by(DocumentoModelo.tentado_em, DocumentoModelo.id)
    )
    linhas = sessao.execute(_so_de(consulta, DocumentoModelo.numero, numeros))
    resultado: dict[str, dict[str, dict[str, Any]]] = {}
    for numero, codigo, dados in linhas:
        por_codigo = resultado.setdefault(numero, {})
        por_codigo.pop(codigo, None)  # reinserir põe o código no fim: o último é o mais novo
        por_codigo[codigo] = dados
    return resultado


def codigos_de_edital_visitados(
    sessao: Session, numeros: Collection[str] | None = None
) -> dict[str, str | None]:
    """Por imóvel com visita `ok`, o código do edital lido na última dessas visitas."""
    consulta = (
        select(VisitaModelo.numero, VisitaModelo.codigo_edital)
        .where(VisitaModelo.status == "ok")
        .order_by(VisitaModelo.visitada_em, VisitaModelo.id)
    )
    linhas = sessao.execute(_so_de(consulta, VisitaModelo.numero, numeros))
    return {numero: codigo for numero, codigo in linhas}


@dataclass(frozen=True)
class DocumentoParaAnalise:
    """O último download `baixado` de um documento, com o que a leitura por IA precisa."""

    id: int
    numero: str
    tipo: TipoDocumento
    codigo: str | None
    arquivo: str | None
    texto: str | None
    confianca_ocr: float | None


def _documentos_atuais(
    sessao: Session, numeros: Iterable[str] | None = None
) -> list[DocumentoModelo]:
    """Os downloads `baixados` que valem hoje: a última matrícula de cada imóvel e o último
    edital de cada código de cada imóvel (qual código vale é a regra do edital vigente)."""
    filtros = [DocumentoModelo.status == StatusDocumento.BAIXADO.value]
    if numeros is not None:
        filtros.append(DocumentoModelo.numero.in_(set(numeros)))
    modelos = sessao.scalars(
        select(DocumentoModelo)
        .where(*filtros)
        .order_by(DocumentoModelo.tentado_em, DocumentoModelo.id)
    )
    atuais: dict[tuple[str, str, str | None], DocumentoModelo] = {}
    for m in modelos:
        codigo = m.codigo if m.tipo == TipoDocumento.EDITAL.value else None
        atuais[(m.numero, m.tipo, codigo)] = m
    return list(atuais.values())


def documentos_para_analise(sessao: Session, numeros: Iterable[str]) -> list[DocumentoParaAnalise]:
    """De cada imóvel pedido, a última matrícula e o último edital de cada código, `baixados`."""
    pedidos = set(numeros)
    if not pedidos:
        return []
    ordem = list(TipoDocumento)
    documentos = [
        DocumentoParaAnalise(
            m.id, m.numero, TipoDocumento(m.tipo), m.codigo, m.arquivo, m.texto, m.confianca_ocr
        )
        for m in _documentos_atuais(sessao, pedidos)
    ]
    return sorted(documentos, key=lambda d: (d.numero, ordem.index(d.tipo), d.id))


def gravar_texto_ocr(
    sessao: Session, documento_id: int, texto: str, confianca: float | None
) -> None:
    """Guarda o texto do OCR no documento, para a próxima leitura não refazer o OCR."""
    modelo = sessao.get(DocumentoModelo, documento_id)
    if modelo is None:
        raise ValueError(f"documento {documento_id} não existe")
    modelo.texto = texto.replace("\x00", "")  # o Postgres não aceita NUL em texto
    modelo.confianca_ocr = confianca
    sessao.flush()


def _proveniencia(analise: AnaliseMatricula | AnaliseEdital) -> dict[str, Any]:
    # Chaves acrescentadas depois da migração 0009: análise antiga não as tem (vale o padrão).
    return {
        "anonimizado": analise.anonimizado,
        "versao_prompt": analise.versao_prompt,
        "tamanho_texto": analise.tamanho_texto,
    }


def _proveniencia_do_json(dados: dict[str, Any]) -> dict[str, Any]:
    return {
        "anonimizado": bool(dados.get("anonimizado", False)),
        "versao_prompt": dados.get("versao_prompt"),
        "tamanho_texto": dados.get("tamanho_texto"),
    }


def _analise_para_json(analise: AnaliseMatricula | AnaliseEdital | None) -> dict[str, Any] | None:
    if analise is None:
        return None
    if isinstance(analise, AnaliseEdital):
        ocupacao = analise.ocupacao.value if analise.ocupacao is not None else None
        return {"ocupacao": ocupacao, "trecho": analise.trecho, **_proveniencia(analise)}
    certidao = analise.data_certidao
    return {
        "onus": [
            {
                "tipo": o.tipo.value,
                "ato": o.ato,
                "cancelado": o.cancelado,
                "trecho": o.trecho,
                "trecho_cancelamento": o.trecho_cancelamento,
            }
            for o in analise.onus
        ],
        "fracao_ideal": analise.fracao_ideal,
        "trecho_fracao": analise.trecho_fracao,
        "data_certidao": certidao.isoformat() if certidao is not None else None,
        "usos": [
            {
                "modelo": u.modelo,
                "tokens_entrada": u.tokens_entrada,
                "tokens_saida": u.tokens_saida,
                "duracao_s": u.duracao_s,
            }
            for u in analise.usos
        ],
        "falhou_forte": analise.falhou_forte,
        **_proveniencia(analise),
    }


def _analise_do_json(
    tipo: TipoDocumento, dados: dict[str, Any] | None, modelo: str
) -> AnaliseMatricula | AnaliseEdital | None:
    if dados is None:
        return None
    if tipo is TipoDocumento.EDITAL:
        ocupacao = dados.get("ocupacao")
        return AnaliseEdital(
            Ocupacao(ocupacao) if ocupacao is not None else None,
            dados.get("trecho"),
            modelo,
            **_proveniencia_do_json(dados),
        )
    certidao = dados.get("data_certidao")
    return AnaliseMatricula(
        onus=tuple(
            Onus(
                TipoOnus(o["tipo"]),
                o.get("ato"),
                bool(o["cancelado"]),
                o["trecho"],
                o.get("trecho_cancelamento"),
            )
            for o in dados.get("onus", [])
        ),
        fracao_ideal=dados.get("fracao_ideal"),
        data_certidao=date.fromisoformat(certidao) if certidao is not None else None,
        modelo=modelo,
        trecho_fracao=dados.get("trecho_fracao"),
        # Análise anterior ao plano 10 não tem `usos`.
        usos=tuple(
            UsoModelo(
                u["modelo"], int(u["tokens_entrada"]), int(u["tokens_saida"]), float(u["duracao_s"])
            )
            for u in dados.get("usos", [])
        ),
        falhou_forte=bool(dados.get("falhou_forte", False)),
        **_proveniencia_do_json(dados),
    )


def gravar_analise(sessao: Session, registro: RegistroAnalise) -> int:
    modelo = AnaliseModelo(
        documento_id=registro.documento_id,
        numero=registro.numero,
        tipo=registro.tipo.value,
        modelo=registro.modelo[:80],
        criada_em=registro.criada_em,
        ok=registro.ok,
        resultado=_analise_para_json(registro.analise),
        erro=registro.erro,
        duracao_ms=registro.duracao_ms,
        confianca_ocr=registro.confianca_ocr,
    )
    if isinstance(registro.analise, AnaliseMatricula):
        modelo.confianca = registro.analise.confianca
        modelo.escalou = registro.analise.escalou
        modelo.motivos_confianca = list(registro.analise.motivos_confianca)
    sessao.add(modelo)
    sessao.flush()
    return modelo.id


def _registro_analise(
    m: AnaliseModelo, texto: str | None, codigo: str | None = None
) -> RegistroAnalise:
    tipo = TipoDocumento(m.tipo)
    analise = _analise_do_json(tipo, m.resultado, m.modelo)
    if isinstance(analise, AnaliseMatricula):
        analise = replace(
            analise,
            confianca=m.confianca,
            motivos_confianca=tuple(m.motivos_confianca or ()),
            escalou=bool(m.escalou),
        )
    return RegistroAnalise(
        documento_id=m.documento_id,
        numero=m.numero,
        tipo=tipo,
        modelo=m.modelo,
        criada_em=m.criada_em,
        ok=m.ok,
        analise=analise,
        texto=texto,
        erro=m.erro,
        duracao_ms=m.duracao_ms,
        confianca_ocr=m.confianca_ocr,
        codigo=codigo if tipo is TipoDocumento.EDITAL else None,
    )


def _com_texto(*filtros: ColumnElement[bool]) -> Select[AnaliseModelo, str | None, str | None]:
    return (
        select(AnaliseModelo, DocumentoModelo.texto, DocumentoModelo.codigo)
        .join(DocumentoModelo, DocumentoModelo.id == AnaliseModelo.documento_id)
        .where(*filtros)
    )


def ultimas_analises(
    sessao: Session, numeros: Iterable[str] | None = None
) -> dict[str, dict[TipoDocumento, RegistroAnalise]]:
    """Por imóvel e tipo, a última análise `ok` de um documento que ainda vale (a última
    matrícula baixada; no edital, o último download de cada código), com o texto e o código.

    Com editais de vários códigos, fica a análise mais recente; para escolher a do edital
    vigente, use `ultimas_analises_de_edital`. `numeros` restringe a esses imóveis.
    """
    resultado: dict[str, dict[TipoDocumento, RegistroAnalise]] = {}
    for registro in _analises_atuais(sessao, numeros):
        resultado.setdefault(registro.numero, {})[registro.tipo] = registro
    return resultado


def ultimas_analises_de_edital(
    sessao: Session, numeros: Iterable[str] | None = None
) -> dict[str, dict[str, RegistroAnalise]]:
    """Por imóvel e código de edital, a última análise `ok` do último download desse código."""
    resultado: dict[str, dict[str, RegistroAnalise]] = {}
    for registro in _analises_atuais(sessao, numeros):
        if registro.tipo is TipoDocumento.EDITAL and registro.codigo is not None:
            resultado.setdefault(registro.numero, {})[registro.codigo] = registro
    return resultado


def _analises_atuais(sessao: Session, numeros: Iterable[str] | None) -> list[RegistroAnalise]:
    pedidos = set(numeros) if numeros is not None else None
    atuais = [m.id for m in _documentos_atuais(sessao, pedidos)]
    if not atuais:
        return []
    filtros = [AnaliseModelo.ok.is_(True), AnaliseModelo.documento_id.in_(atuais)]
    linhas = sessao.execute(
        _com_texto(*filtros).order_by(AnaliseModelo.criada_em, AnaliseModelo.id)
    )
    return [_registro_analise(m, texto, codigo) for m, texto, codigo in linhas]


def analises_do_imovel(sessao: Session, numero: str) -> list[RegistroAnalise]:
    """Todas as tentativas de análise de um imóvel, da mais nova para a mais velha."""
    linhas = sessao.execute(
        _com_texto(AnaliseModelo.numero == numero).order_by(
            AnaliseModelo.criada_em.desc(), AnaliseModelo.id.desc()
        )
    )
    return [_registro_analise(m, texto, codigo) for m, texto, codigo in linhas]


@dataclass(frozen=True)
class TentativaDeAnalise:
    ok: bool
    erro: str | None
    # Da matrícula `ok`: a nota da análise (None nas anteriores ao plano 10) e se o modelo forte
    # já foi chamado para ela.
    confianca: Decimal | None
    escalou: bool
    # O modelo forte foi chamado para ela e falhou (fica no `resultado`; padrão False).
    falhou_forte: bool = False


def tentativas_de_analise(sessao: Session) -> dict[int, list[TentativaDeAnalise]]:
    """Por documento, cada tentativa de análise, da mais velha para a mais nova."""
    linhas = sessao.execute(
        select(
            AnaliseModelo.documento_id,
            AnaliseModelo.ok,
            AnaliseModelo.erro,
            AnaliseModelo.confianca,
            AnaliseModelo.escalou,
            AnaliseModelo.resultado,
        ).order_by(AnaliseModelo.criada_em, AnaliseModelo.id)
    )
    resultado: dict[int, list[TentativaDeAnalise]] = {}
    for documento_id, ok, erro, confianca, escalou, dados in linhas:
        falhou_forte = isinstance(dados, dict) and bool(dados.get("falhou_forte", False))
        resultado.setdefault(documento_id, []).append(
            TentativaDeAnalise(ok, erro, confianca, bool(escalou), falhou_forte)
        )
    return resultado


def status_matriculas(
    sessao: Session, numeros: Collection[str] | None = None
) -> dict[str, StatusDocumento]:
    """O status que vale para a regra da matrícula: o último conclusivo de cada imóvel.

    `baixado` e `indisponivel` são conclusivos; um `erro` mais novo não os apaga (um erro não
    prova nada). `erro` só aparece para quem nunca teve resposta conclusiva.
    """
    # Só as duas colunas: o texto lido da matrícula é grande.
    consulta = (
        select(DocumentoModelo.numero, DocumentoModelo.status)
        .where(DocumentoModelo.tipo == TipoDocumento.MATRICULA.value)
        .order_by(DocumentoModelo.tentado_em, DocumentoModelo.id)
    )
    resultado: dict[str, StatusDocumento] = {}
    for numero, lido in sessao.execute(_so_de(consulta, DocumentoModelo.numero, numeros)):
        status = StatusDocumento(lido)
        if status is StatusDocumento.ERRO and resultado.get(numero) not in (None, status):
            continue
        resultado[numero] = status
    return resultado


def _imovel_ou_erro(sessao: Session, numero: str) -> ImovelModelo:
    modelo = sessao.get(ImovelModelo, numero)
    if modelo is None:
        raise ImovelDesconhecido(numero)
    return modelo


def _anotacao(m: AnotacaoModelo) -> Anotacao:
    ocupacao = Ocupacao(m.ocupacao) if m.ocupacao is not None else None
    return Anotacao(m.id, m.data, m.texto, ocupacao, m.criada_em)


def anotacoes_do_imovel(sessao: Session, numero: str) -> list[Anotacao]:
    modelos = sessao.scalars(
        select(AnotacaoModelo)
        .where(AnotacaoModelo.numero == numero)
        .order_by(AnotacaoModelo.data, AnotacaoModelo.criada_em, AnotacaoModelo.id)
    )
    return [_anotacao(m) for m in modelos]


def anotacoes_de_todos(
    sessao: Session, numeros: Collection[str] | None = None
) -> dict[str, list[Anotacao]]:
    consulta = select(AnotacaoModelo).order_by(
        AnotacaoModelo.data, AnotacaoModelo.criada_em, AnotacaoModelo.id
    )
    modelos = sessao.scalars(_so_de(consulta, AnotacaoModelo.numero, numeros))
    por_numero: dict[str, list[Anotacao]] = {}
    for m in modelos:
        por_numero.setdefault(m.numero, []).append(_anotacao(m))
    return por_numero


def criar_anotacao(
    sessao: Session,
    numero: str,
    data: date,
    texto: str,
    ocupacao: Ocupacao | None,
    agora: datetime,
) -> Anotacao:
    _imovel_ou_erro(sessao, numero)
    modelo = AnotacaoModelo(
        numero=numero,
        data=data,
        texto=texto,
        ocupacao=ocupacao.value if ocupacao is not None else None,
        criada_em=agora,
    )
    sessao.add(modelo)
    sessao.flush()
    return _anotacao(modelo)


def marcar_acompanhado(sessao: Session, numero: str, acompanhado: bool) -> None:
    _imovel_ou_erro(sessao, numero).acompanhado = acompanhado


def gravar_valor_mercado(
    sessao: Session, numero: str, valor: Decimal | None, agora: datetime
) -> None:
    modelo = _imovel_ou_erro(sessao, numero)
    modelo.valor_mercado = valor
    modelo.valor_mercado_em = agora if valor is not None else None


def pedir_reverificacao(sessao: Session, numero: str, agora: datetime) -> None:
    _imovel_ou_erro(sessao, numero).reverificar_em = agora


def marcas_do_usuario(
    sessao: Session, numeros: Collection[str] | None = None
) -> dict[str, tuple[bool, Decimal | None]]:
    """Dos imóveis que o usuário marcou: se acompanha e o valor de mercado que ele anotou."""
    consulta = select(
        ImovelModelo.numero, ImovelModelo.acompanhado, ImovelModelo.valor_mercado
    ).where(or_(ImovelModelo.acompanhado, ImovelModelo.valor_mercado.is_not(None)))
    linhas = sessao.execute(_so_de(consulta, ImovelModelo.numero, numeros))
    return {numero: (bool(acompanhado), valor) for numero, acompanhado, valor in linhas}


def fotos_da_ultima_visita(sessao: Session, numero: str) -> tuple[str, ...]:
    """As fotos lidas na última visita `ok` que as leu; vazio se nenhuma."""
    fotos = sessao.scalars(
        select(VisitaModelo.fotos)
        .where(
            VisitaModelo.numero == numero,
            VisitaModelo.status == "ok",
            VisitaModelo.fotos.is_not(None),
        )
        .order_by(VisitaModelo.visitada_em.desc(), VisitaModelo.id.desc())
        .limit(1)
    ).first()
    return tuple(fotos or ())


def fotos_das_ultimas_visitas(sessao: Session) -> dict[str, tuple[str, ...]]:
    """Por número, as fotos da última visita `ok` que as leu (como `fotos_da_ultima_visita`)."""
    linhas = sessao.execute(
        select(VisitaModelo.numero, VisitaModelo.fotos)
        .where(VisitaModelo.status == "ok", VisitaModelo.fotos.is_not(None))
        .order_by(VisitaModelo.visitada_em, VisitaModelo.id)
    )
    # Do mais antigo ao mais novo: a última linha de cada número sobrescreve as anteriores.
    return {numero: tuple(fotos or ()) for numero, fotos in linhas}


# O que entra na avaliação dos imóveis, menos as marcas do usuário.
_PARTES_DA_AVALIACAO = """
        (SELECT max(id) FROM historico_imoveis),
        (SELECT max(id) FROM coletas),
        (SELECT max(id) FROM documentos),
        (SELECT max(id) FROM analises),
        (SELECT max(id) FROM anotacoes),
        (SELECT concat(max(id), '/', max(reprocessada_em)) FROM visitas),
        (SELECT concat(count(*), '/', max(medido_em)) FROM medicoes_localizacao),
        (SELECT md5(string_agg(c::text, '|' ORDER BY id)) FROM configuracao c),
        (SELECT md5(string_agg(l::text, '|' ORDER BY id)) FROM lugares_evitados l)
"""
_ASSINATURA_DA_AVALIACAO = text(f"SELECT jsonb_build_array({_PARTES_DA_AVALIACAO})::text")
_ASSINATURA = text(f"""
    SELECT jsonb_build_array(
        {_PARTES_DA_AVALIACAO},
        (SELECT md5(string_agg(a::text, '|' ORDER BY id)) FROM aberturas_radar a),
        (SELECT md5(string_agg(
            concat_ws('/', numero, acompanhado, coalesce(valor_mercado::text, '-'),
                      coalesce(reverificar_em::text, '-')), '|' ORDER BY numero))
         FROM imoveis
         WHERE acompanhado OR valor_mercado IS NOT NULL OR reverificar_em IS NOT NULL)
    )::text
""")


def assinatura_dos_dados(sessao: Session) -> str:
    """Muda quando muda qualquer dado que entra na avaliação dos imóveis; uma linha de tráfego."""
    return str(sessao.execute(_ASSINATURA).scalar_one())


def assinatura_da_avaliacao(sessao: Session) -> str:
    """Como `assinatura_dos_dados`, sem o que não muda a avaliação guardada: a abertura do Radar
    e as marcas do usuário, que são lidas a cada pedido."""
    return str(sessao.execute(_ASSINATURA_DA_AVALIACAO).scalar_one())


def ler_marcas_abertura(sessao: Session) -> MarcasAbertura | None:
    modelo = sessao.get(AberturaRadarModelo, 1)
    if modelo is None:
        return None
    return MarcasAbertura(
        modelo.ultima,
        modelo.marca,
        modelo.desde,
        modelo.ultima_id,
        modelo.marca_id,
        modelo.desde_id,
    )


def gravar_marcas_abertura(sessao: Session, marcas: MarcasAbertura) -> None:
    """Grava a linha 1 (cria ou troca os valores)."""
    modelo = sessao.get(AberturaRadarModelo, 1)
    if modelo is None:
        modelo = AberturaRadarModelo(id=1)
        sessao.add(modelo)
    modelo.ultima = marcas.ultima
    modelo.marca = marcas.marca
    modelo.desde = marcas.desde
    modelo.ultima_id = marcas.ultima_id
    modelo.marca_id = marcas.marca_id
    modelo.desde_id = marcas.desde_id
    sessao.flush()


def registrar_envio(sessao: Session, registro: RegistroEnvio) -> None:
    flags = (
        [[numero, regra.value] for numero, regra in sorted(registro.red_flags)]
        if registro.red_flags is not None
        else None
    )
    sessao.add(
        EnvioModelo(
            tipo=registro.tipo,
            enviado_em=registro.enviado_em,
            ok=registro.ok,
            assunto=registro.assunto,
            erro=registro.erro,
            canal=registro.canal,
            historico_ate=registro.historico_ate,
            red_flags=flags,
            lembretes=[list(par) for par in sorted(registro.lembretes)] or None,
        )
    )
    sessao.flush()


def _envio(m: EnvioModelo) -> RegistroEnvio:
    flags = (
        frozenset((numero, Regra(regra)) for numero, regra in m.red_flags)
        if m.red_flags is not None
        else None
    )
    return RegistroEnvio(
        m.tipo,
        m.enviado_em,
        m.ok,
        m.assunto,
        m.erro,
        m.canal,
        m.historico_ate,
        flags,
        frozenset((numero, quando) for numero, quando in m.lembretes or ()),
    )


def lembretes_enviados(sessao: Session, canal: str) -> frozenset[tuple[str, str]]:
    """(número, data do leilão em ISO) dos lembretes que já chegaram por este canal."""
    guardados = sessao.scalars(
        select(EnvioModelo.lembretes).where(
            EnvioModelo.canal == canal,
            EnvioModelo.ok.is_(True),
            EnvioModelo.lembretes.is_not(None),
        )
    )
    return frozenset((numero, quando) for pares in guardados for numero, quando in pares or ())


def ultimo_envio_ok(sessao: Session, tipo: str, canal: str) -> RegistroEnvio | None:
    """O último envio do tipo que deu certo no canal (os de outro canal não contam)."""
    modelo = sessao.scalars(
        select(EnvioModelo)
        .where(EnvioModelo.tipo == tipo, EnvioModelo.ok.is_(True), EnvioModelo.canal == canal)
        .order_by(EnvioModelo.enviado_em.desc(), EnvioModelo.id.desc())
        .limit(1)
    ).first()
    return _envio(modelo) if modelo is not None else None


def ultimos_envios(sessao: Session, limite: int = 20) -> list[RegistroEnvio]:
    modelos = sessao.scalars(
        select(EnvioModelo)
        .order_by(EnvioModelo.enviado_em.desc(), EnvioModelo.id.desc())
        .limit(limite)
    )
    return [_envio(m) for m in modelos]


def entraram_desde(
    sessao: Session,
    desde: datetime | None = None,
    *,
    apos_id: int | None = None,
    ate_id: int | None = None,
) -> set[str]:
    """Números com evento `entrou` ou `voltou` na janela."""
    eventos = [EventoHistorico.ENTROU.value, EventoHistorico.VOLTOU.value]
    h = HistoricoImovelModelo
    return set(
        sessao.scalars(
            select(h.numero).where(h.evento.in_(eventos), *_janela(desde, apos_id, ate_id))
        )
    )


def numeros_por_evento(
    sessao: Session,
    desde: datetime | None,
    *eventos: EventoHistorico,
    apos_id: int | None = None,
    ate_id: int | None = None,
) -> tuple[set[str], ...]:
    """Um conjunto de números por evento pedido, na ordem, numa consulta só (cada ida ao banco da
    nuvem custa dezenas de milissegundos)."""
    h = HistoricoImovelModelo
    por_evento: dict[str, set[str]] = {e.value: set() for e in eventos}
    linhas = sessao.execute(
        select(h.evento, h.numero).where(
            h.evento.in_(list(por_evento)), *_janela(desde, apos_id, ate_id)
        )
    )
    for evento, numero in linhas:
        por_evento[evento].add(numero)
    return tuple(por_evento.values())


def horarios_das_visitas(sessao: Session, desde: datetime) -> list[datetime]:
    """Horário de toda visita (de qualquer status) desde `desde`, do mais antigo ao mais novo."""
    return list(
        sessao.scalars(
            select(VisitaModelo.visitada_em)
            .where(VisitaModelo.visitada_em >= desde)
            .order_by(VisitaModelo.visitada_em)
        )
    )


def maior_id_do_historico(sessao: Session) -> int:
    """O id mais alto já gravado em `historico_imoveis` (0 sem nenhum): o marco do diário."""
    return sessao.scalar(select(func.coalesce(func.max(HistoricoImovelModelo.id), 0))) or 0


def geocodificacao_guardada(
    conexao: Connection, chave: str
) -> tuple[PrecisaoEndereco, Ponto | None] | None:
    """O que o geocodificador respondeu para o endereço, se já foi consultado."""
    linha = conexao.execute(
        select(
            GeocodificacaoModelo.precisao, GeocodificacaoModelo.lon, GeocodificacaoModelo.lat
        ).where(GeocodificacaoModelo.chave == chave)
    ).first()
    if linha is None:
        return None
    precisao, lon, lat = linha
    ponto = None if lon is None or lat is None else Ponto(lon, lat)
    return PrecisaoEndereco(precisao), ponto


def chaves_geocodificadas(conexao: Connection) -> set[str]:
    """Os endereços que já têm resposta guardada, numa consulta só."""
    return set(conexao.execute(select(GeocodificacaoModelo.chave)).scalars())


def guardar_geocodificacao(
    conexao: Connection,
    chave: str,
    precisao: PrecisaoEndereco,
    ponto: Ponto | None,
    agora: datetime,
) -> None:
    valores = {
        "precisao": precisao.value,
        "lon": ponto.lon if ponto else None,
        "lat": ponto.lat if ponto else None,
        "consultado_em": agora,
    }
    conexao.execute(
        pg_insert(GeocodificacaoModelo)
        .values(chave=chave, **valores)
        .on_conflict_do_update(index_elements=["chave"], set_=valores)
    )


def medicoes_gravadas(sessao: Session) -> dict[str, tuple[str, str]]:
    """Número do imóvel → (hash do endereço medido, versão dos mapas usada)."""
    linhas = sessao.execute(
        select(
            MedicaoLocalizacaoModelo.numero,
            MedicaoLocalizacaoModelo.endereco_hash,
            MedicaoLocalizacaoModelo.versao_mapas,
        )
    )
    return {numero: (hash_, versao) for numero, hash_, versao in linhas}


def gravar_medicao(
    sessao: Session,
    numero: str,
    medicao: Medicao,
    endereco_hash: str,
    versao_mapas: str,
    agora: datetime,
) -> None:
    s = medicao.sinais
    cidade = s.cidade if s is not None else None
    sessao.merge(
        MedicaoLocalizacaoModelo(
            numero=numero,
            endereco_hash=endereco_hash,
            precisao=medicao.precisao.value,
            lon=medicao.ponto.lon if medicao.ponto else None,
            lat=medicao.ponto.lat if medicao.ponto else None,
            comercio=s.comercio if s else None,
            renda_relativa=s.renda_relativa if s else None,
            distancia_vila_m=s.distancia_vila_m if s else None,
            enchente=s.enchente if s else None,
            urbano=s.urbano if s else None,
            cidade_crescimento_pp=cidade.crescimento_vs_uf_pp if cidade else None,
            cidade_uso_ocasional_pct=cidade.uso_ocasional_pct if cidade else None,
            cidade_renda_relativa=cidade.renda_vs_mediana_uf if cidade else None,
            versao_mapas=versao_mapas,
            medido_em=agora,
        )
    )


def ler_medicao(sessao: Session, numero: str) -> Medicao | None:
    m = sessao.get(MedicaoLocalizacaoModelo, numero)
    return None if m is None else _medicao(m)


def medicoes(sessao: Session, numeros: Collection[str] | None = None) -> dict[str, Medicao]:
    """As medições gravadas por número do imóvel (de todos, ou só dos `numeros`)."""
    consulta = select(MedicaoLocalizacaoModelo)
    if numeros is not None:
        consulta = consulta.where(MedicaoLocalizacaoModelo.numero.in_(list(numeros)))
    return {m.numero: _medicao(m) for m in sessao.scalars(consulta)}


def medicoes_com_endereco(
    sessao: Session, numeros: Collection[str] | None = None
) -> dict[str, tuple[str, Medicao]]:
    """Por número do imóvel, o hash do endereço medido e a medição."""
    consulta = _so_de(select(MedicaoLocalizacaoModelo), MedicaoLocalizacaoModelo.numero, numeros)
    return {m.numero: (m.endereco_hash, _medicao(m)) for m in sessao.scalars(consulta)}


def _medicao(m: MedicaoLocalizacaoModelo) -> Medicao:
    precisao = PrecisaoEndereco(m.precisao)
    if precisao is PrecisaoEndereco.NAO_ACHADO or m.lon is None or m.lat is None:
        return Medicao(precisao, None, None)
    numeros_cidade = (m.cidade_crescimento_pp, m.cidade_uso_ocasional_pct, m.cidade_renda_relativa)
    cidade = None if all(v is None for v in numeros_cidade) else SinaisCidade(*numeros_cidade)
    return Medicao(
        precisao,
        Ponto(m.lon, m.lat),
        SinaisLocalizacao(
            comercio=m.comercio,
            renda_relativa=m.renda_relativa,
            distancia_vila_m=m.distancia_vila_m,
            enchente=m.enchente,
            urbano=m.urbano,
            cidade=cidade,
        ),
    )


def _lugar_evitado(m: LugarEvitadoModelo) -> LugarEvitado:
    return LugarEvitado(m.id, m.uf, m.cidade, m.bairro, m.criado_em)


def lugares_evitados(sessao: Session) -> list[LugarEvitado]:
    consulta = select(LugarEvitadoModelo).order_by(
        LugarEvitadoModelo.criado_em, LugarEvitadoModelo.id
    )
    return [_lugar_evitado(m) for m in sessao.scalars(consulta)]


def evitar_lugar(
    sessao: Session, uf: str, cidade: str, bairro: str | None, agora: datetime
) -> tuple[LugarEvitado, bool]:
    """Põe a cidade (bairro `None`) ou o bairro da UF na lista "nunca mais"; `True` se é novo.

    O mesmo lugar com outra grafia (acento, caixa, apóstrofo) é o mesmo: devolve o que já existe,
    com a grafia da primeira vez, e `False`.
    """
    chave_c = chave_cidade(cidade)
    chave_b = chave_cidade(bairro) if bairro is not None else ""
    # ON CONFLICT: dois cliques ao mesmo tempo não dão erro; o segundo espera o primeiro e lê.
    id_novo = sessao.scalar(
        pg_insert(LugarEvitadoModelo)
        .values(
            uf=uf,
            cidade=cidade,
            bairro=bairro,
            chave_cidade=chave_c,
            chave_bairro=chave_b,
            criado_em=agora,
        )
        .on_conflict_do_nothing(constraint="uq_lugares_evitados_chave")
        .returning(LugarEvitadoModelo.id)
    )
    modelo = sessao.scalars(
        select(LugarEvitadoModelo).where(
            LugarEvitadoModelo.uf == uf,
            LugarEvitadoModelo.chave_cidade == chave_c,
            LugarEvitadoModelo.chave_bairro == chave_b,
        )
    ).one()
    return _lugar_evitado(modelo), id_novo is not None


def remover_lugar_evitado(sessao: Session, id_: int) -> bool:
    modelo = sessao.get(LugarEvitadoModelo, id_)
    if modelo is None:
        return False
    sessao.delete(modelo)
    sessao.flush()
    return True
