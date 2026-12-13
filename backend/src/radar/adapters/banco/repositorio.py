"""Consultas e gravações no banco. Nada aqui dá commit: quem chama controla a transação."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from radar.adapters.banco.modelos import (
    AnotacaoModelo,
    ColetaModelo,
    ConfiguracaoModelo,
    DocumentoModelo,
    EnvioModelo,
    HistoricoImovelModelo,
    ImovelModelo,
    VersaoCsvModelo,
    VisitaModelo,
)
from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.anotacoes import Anotacao, Ocupacao
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta, VersaoCsv
from radar.core.configuracao import Configuracao
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from radar.core.estado import StatusVisita, Verificacao
from radar.core.historico import Diferencas, EventoHistorico, QuedaPreco, RegistroHistorico
from radar.core.imovel import Imovel, Modalidade
from radar.core.notificacao import RegistroEnvio
from radar.core.pagina import LeituraPagina, Link
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras, Perfil, Regra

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
    return campos


def _para_imovel(modelo: ImovelModelo | HistoricoImovelModelo) -> Imovel:
    return Imovel(
        numero=modelo.numero,
        modalidade=Modalidade(modelo.modalidade),
        **{nome: getattr(modelo, nome) for nome in _CAMPOS_IMOVEL},
    )


def ultima_versao(sessao: Session) -> VersaoCsv | None:
    modelo = sessao.scalars(
        select(VersaoCsvModelo).order_by(
            VersaoCsvModelo.criada_em.desc(), VersaoCsvModelo.id.desc()
        )
    ).first()
    if modelo is None:
        return None
    return VersaoCsv(
        hash=modelo.hash,
        data_geracao=modelo.data_geracao,
        arquivo=modelo.arquivo,
        criada_em=modelo.criada_em,
    )


def imoveis_ativos(sessao: Session) -> dict[str, Imovel]:
    modelos = sessao.scalars(select(ImovelModelo).where(ImovelModelo.saiu_em.is_(None)))
    return {m.numero: _para_imovel(m) for m in modelos}


def imoveis_fora_da_lista(sessao: Session) -> dict[str, Imovel]:
    modelos = sessao.scalars(select(ImovelModelo).where(ImovelModelo.saiu_em.is_not(None)))
    return {m.numero: _para_imovel(m) for m in modelos}


def numeros_fora_da_lista(sessao: Session) -> set[str]:
    return set(sessao.scalars(select(ImovelModelo.numero).where(ImovelModelo.saiu_em.is_not(None))))


def gravar_nova_versao(sessao: Session, versao: VersaoCsv, diferencas: Diferencas) -> None:
    quando = versao.criada_em
    modelo_versao = VersaoCsvModelo(
        hash=versao.hash,
        data_geracao=versao.data_geracao,
        arquivo=versao.arquivo,
        criada_em=quando,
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
        )
    )
    sessao.flush()


def ultima_tentativa_download(sessao: Session) -> datetime | None:
    return sessao.scalars(
        select(ColetaModelo.iniciada_em)
        .where(ColetaModelo.origem == OrigemColeta.DOWNLOAD.value)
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
    )


def ultimas_coletas(sessao: Session, limite: int = 20) -> list[RegistroColeta]:
    modelos = sessao.scalars(
        select(ColetaModelo)
        .order_by(ColetaModelo.iniciada_em.desc(), ColetaModelo.id.desc())
        .limit(limite)
    )
    return [_registro_coleta(m) for m in modelos]


def ultima_coleta_ok(sessao: Session) -> RegistroColeta | None:
    """A coleta mais recente que não falhou."""
    modelo = sessao.scalars(
        select(ColetaModelo)
        .where(ColetaModelo.resultado != ResultadoColeta.FALHA.value)
        .order_by(ColetaModelo.iniciada_em.desc(), ColetaModelo.id.desc())
        .limit(1)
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
    """Devolve (tentativas de download desde `desde`, quantas com status HTTP 3xx)."""
    bloqueado = func.count().filter(ColetaModelo.status_http.between(300, 399))
    linha = sessao.execute(
        select(func.count(), bloqueado).where(
            ColetaModelo.origem == OrigemColeta.DOWNLOAD.value,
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
            cidades=frozenset(m.cidades),
            preco_minimo=m.preco_minimo,
            preco_maximo=m.preco_maximo,
            desconto_minimo=m.desconto_minimo,
            financiar=m.financiar,
            percentual_financiado=m.percentual_financiado,
        ),
        custos=ParametrosCusto(
            itbi_percentual_padrao=m.itbi_percentual_padrao,
            itbi_por_cidade={c: Decimal(v) for c, v in m.itbi_por_cidade.items()},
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
    )


def gravar_configuracao(sessao: Session, configuracao: Configuracao, agora: datetime) -> None:
    pref, custos, regras = configuracao.preferencias, configuracao.custos, configuracao.regras
    modelo = sessao.get(ConfiguracaoModelo, 1)
    if modelo is None:
        modelo = ConfiguracaoModelo(id=1)
        sessao.add(modelo)
    modelo.caixa_disponivel = pref.caixa_disponivel
    modelo.cidades = sorted(pref.cidades)
    modelo.preco_minimo = pref.preco_minimo
    modelo.preco_maximo = pref.preco_maximo
    modelo.desconto_minimo = pref.desconto_minimo
    modelo.financiar = pref.financiar
    modelo.percentual_financiado = pref.percentual_financiado
    modelo.itbi_percentual_padrao = custos.itbi_percentual_padrao
    modelo.itbi_por_cidade = {c: str(v) for c, v in custos.itbi_por_cidade.items()}
    modelo.registro_percentual = custos.registro_percentual
    modelo.comissao_leiloeiro_percentual = custos.comissao_leiloeiro_percentual
    modelo.manutencao_mensal = custos.manutencao_mensal
    modelo.perfil = regras.perfil.value
    modelo.regras_ligadas = sorted(r.value for r in regras.ligadas)
    modelo.folga_caixa_percentual = regras.folga_caixa_percentual
    modelo.area_minima_m2 = regras.area_minima_m2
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


def ultimas_mudancas(sessao: Session) -> dict[str, datetime]:
    """Número -> horário do último evento `entrou`, `mudou` ou `voltou`."""
    eventos = [
        EventoHistorico.ENTROU.value,
        EventoHistorico.MUDOU.value,
        EventoHistorico.VOLTOU.value,
    ]
    linhas = sessao.execute(
        select(HistoricoImovelModelo.numero, func.max(HistoricoImovelModelo.registrado_em))
        .where(HistoricoImovelModelo.evento.in_(eventos))
        .group_by(HistoricoImovelModelo.numero)
    )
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


def ultimas_verificacoes(sessao: Session) -> dict[str, Verificacao]:
    """Por imóvel, a última visita `ok`; sem nenhuma `ok`, a última de qualquer status.

    Combina com a fila, em que só a visita `ok` tira o imóvel da fila.
    """
    linhas = sessao.execute(
        select(
            VisitaModelo.numero, VisitaModelo.visitada_em, VisitaModelo.status, VisitaModelo.achados
        ).order_by(VisitaModelo.visitada_em, VisitaModelo.id)
    )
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
        links=[{"texto": link.texto, "href": link.href} for link in visita.links],
        imagens=list(visita.imagens),
        erro=visita.erro,
    )
    if leitura is not None:
        _aplicar_leitura(modelo, leitura)
    sessao.add(modelo)
    sessao.flush()
    return modelo.id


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
            tuple(Link(x["texto"], x["href"]) for x in m.links),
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


def dados_dos_editais(sessao: Session) -> dict[str, dict[str, dict[str, Any]]]:
    """Os dados lidos de cada edital `baixado`: imóvel, depois código do edital.

    Para cada código vale o download mais recente; o último código de cada imóvel é o do edital
    baixado mais recentemente. Uma tentativa mais nova com `erro` ou `indisponivel` não apaga
    esses dados. Não traz o texto do edital, que é grande.
    """
    linhas = sessao.execute(
        select(DocumentoModelo.numero, DocumentoModelo.codigo, DocumentoModelo.dados)
        .where(
            DocumentoModelo.tipo == TipoDocumento.EDITAL.value,
            DocumentoModelo.status == StatusDocumento.BAIXADO.value,
            DocumentoModelo.dados.is_not(None),
            DocumentoModelo.codigo.is_not(None),
        )
        .order_by(DocumentoModelo.tentado_em, DocumentoModelo.id)
    )
    resultado: dict[str, dict[str, dict[str, Any]]] = {}
    for numero, codigo, dados in linhas:
        por_codigo = resultado.setdefault(numero, {})
        por_codigo.pop(codigo, None)  # reinserir põe o código no fim: o último é o mais novo
        por_codigo[codigo] = dados
    return resultado


def codigos_de_edital_visitados(sessao: Session) -> dict[str, str | None]:
    """Por imóvel com visita `ok`, o código do edital lido na última dessas visitas."""
    linhas = sessao.execute(
        select(VisitaModelo.numero, VisitaModelo.codigo_edital)
        .where(VisitaModelo.status == "ok")
        .order_by(VisitaModelo.visitada_em, VisitaModelo.id)
    )
    return {numero: codigo for numero, codigo in linhas}


def status_matriculas(sessao: Session) -> dict[str, StatusDocumento]:
    """O status que vale para a regra da matrícula: o último conclusivo de cada imóvel.

    `baixado` e `indisponivel` são conclusivos; um `erro` mais novo não os apaga (um erro não
    prova nada). `erro` só aparece para quem nunca teve resposta conclusiva.
    """
    modelos = sessao.scalars(
        select(DocumentoModelo)
        .where(DocumentoModelo.tipo == TipoDocumento.MATRICULA.value)
        .order_by(DocumentoModelo.tentado_em, DocumentoModelo.id)
    )
    resultado: dict[str, StatusDocumento] = {}
    for m in modelos:
        status = StatusDocumento(m.status)
        if status is StatusDocumento.ERRO and resultado.get(m.numero) not in (None, status):
            continue
        resultado[m.numero] = status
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


def anotacoes_de_todos(sessao: Session) -> dict[str, list[Anotacao]]:
    modelos = sessao.scalars(
        select(AnotacaoModelo).order_by(
            AnotacaoModelo.data, AnotacaoModelo.criada_em, AnotacaoModelo.id
        )
    )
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


def marcas_do_usuario(sessao: Session) -> dict[str, tuple[bool, Decimal | None]]:
    """Por imóvel: se está acompanhado e o valor de mercado que o usuário anotou."""
    linhas = sessao.execute(
        select(ImovelModelo.numero, ImovelModelo.acompanhado, ImovelModelo.valor_mercado)
    )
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
        m.tipo, m.enviado_em, m.ok, m.assunto, m.erro, m.canal, m.historico_ate, flags
    )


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
