"""O e-mail diário: o que entra, em que ordem e com que texto. Sem SMTP nem I/O."""

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from html import escape

from radar.core.avaliado import ImovelAvaliado
from radar.core.coleta import RegistroColeta, ResultadoColeta
from radar.core.estado import EstadoImovel
from radar.core.formato import formatar_reais
from radar.core.historico import QuedaPreco, RegistroHistorico
from radar.core.imovel import Modalidade
from radar.core.notificacao import Mensagem
from radar.core.pendencias import motivos_de_interesse
from radar.core.regras import Regra
from radar.core.textos import ROTULO_ESTADO, ROTULO_REGRA

AVISO_TRIAGEM = "Estudo e triagem, não assessoria jurídica nem financeira."
AVISO_DESCONTO = "Desconto sobre a avaliação do banco; confira o valor de mercado."
SEM_LINK_DO_RADAR = "Para abrir o Radar, clique no ícone do Radar no Chrome."


@dataclass(frozen=True)
class ItemResumo:
    numero: str
    cidade: str
    bairro: str
    preco: Decimal
    rotulo_preco: str
    caixa_necessario: Decimal
    motivo: str
    link: str


@dataclass(frozen=True)
class ResumoDiario:
    desde: datetime
    acompanhados: tuple[ItemResumo, ...]
    novos: tuple[ItemResumo, ...]
    quedas: tuple[ItemResumo, ...]
    red_flags: tuple[ItemResumo, ...]
    sairam: tuple[ItemResumo, ...]
    ultima_coleta: RegistroColeta | None

    @property
    def vazio(self) -> bool:
        return not (self.acompanhados or self.novos or self.quedas or self.red_flags or self.sairam)


def _horario(momento: datetime) -> str:
    return momento.astimezone().strftime("%d/%m/%Y %H:%M")


def _red_flag(avaliado: ImovelAvaliado, ligadas: AbstractSet[Regra]) -> str:
    flags = avaliado.red_flags(ligadas)
    if not flags:
        return "red flag nova"
    return f"red flag nova: {ROTULO_REGRA[flags[0].regra]}"


def _motivo_de_interesse(avaliado: ImovelAvaliado, ligadas: AbstractSet[Regra]) -> str:
    resultado = avaliado.resultado
    if resultado.passou:
        return motivos_de_interesse(resultado)[0]
    alertas = avaliado.alertas(ligadas)
    return f"alerta: {ROTULO_REGRA[alertas[0]]}" if alertas else ""


def _motivo_da_verificacao(avaliado: ImovelAvaliado, ligadas: AbstractSet[Regra]) -> str:
    """Nada é novo numa verificação sob demanda: red flag, interesse, alerta ou o estado."""
    flags = avaliado.red_flags(ligadas)
    if flags:
        return f"red flag: {ROTULO_REGRA[flags[0].regra]}"
    return _motivo_de_interesse(avaliado, ligadas) or ROTULO_ESTADO[avaliado.estado]


def _item(avaliado: ImovelAvaliado, motivo: str) -> ItemResumo:
    imovel = avaliado.resultado.imovel
    sfi = imovel.modalidade is Modalidade.LEILAO_SFI
    return ItemResumo(
        numero=imovel.numero,
        cidade=imovel.cidade,
        bairro=imovel.bairro,
        preco=imovel.preco,
        rotulo_preco="lance mínimo" if sfi else "preço",
        caixa_necessario=avaliado.resultado.caixa.total,
        motivo=motivo,
        link=imovel.link,
    )


def montar_resumo(
    avaliados: Sequence[ImovelAvaliado],
    entraram_desde: AbstractSet[str],
    quedas: Sequence[QuedaPreco],
    sairam: Sequence[RegistroHistorico],
    red_flags_novas: AbstractSet[str],
    ultima_coleta: RegistroColeta | None,
    desde: datetime,
    *,
    ligadas: AbstractSet[Regra],
) -> ResumoDiario:
    por_numero = {a.resultado.imovel.numero: a for a in avaliados}

    def interessa(a: ImovelAvaliado) -> bool:
        return a.acompanhado or (a.resultado.passou and a.estado is not EstadoImovel.SAIU_DA_LISTA)

    def ativo(a: ImovelAvaliado) -> bool:
        return a.estado is not EstadoImovel.SAIU_DA_LISTA

    # O que mudou em cada imóvel acompanhado, na ordem em que as seções aparecem.
    mudancas: dict[str, list[str]] = {}
    novos: list[ItemResumo] = []
    for a in avaliados:
        numero = a.resultado.imovel.numero
        if numero not in entraram_desde:
            continue
        if a.acompanhado:
            mudancas.setdefault(numero, []).append("entrou na lista")
        elif a.resultado.passou and ativo(a):
            novos.append(_item(a, _motivo_de_interesse(a, ligadas)))

    itens_quedas: list[ItemResumo] = []
    for queda in quedas:
        numero = queda.imovel.numero
        av = por_numero.get(numero)
        if av is None or not interessa(av):
            continue
        antes, depois = formatar_reais(queda.preco_antes), formatar_reais(queda.imovel.preco)
        texto_queda = f"caiu de {antes} para {depois}"
        if av.acompanhado:
            mudancas.setdefault(numero, []).append(texto_queda)
        else:
            motivo = "; ".join(m for m in (texto_queda, _motivo_de_interesse(av, ligadas)) if m)
            itens_quedas.append(_item(av, motivo))

    itens_flags: list[ItemResumo] = []
    for numero in sorted(red_flags_novas):
        av = por_numero.get(numero)
        if av is None or not interessa(av) or not ativo(av):
            continue
        if av.acompanhado:
            mudancas.setdefault(numero, []).append(_red_flag(av, ligadas))
        else:
            itens_flags.append(_item(av, _red_flag(av, ligadas)))

    itens_sairam: list[ItemResumo] = []
    for registro in sairam:
        numero = registro.imovel.numero
        av = por_numero.get(numero)
        if av is None or not (av.acompanhado or av.resultado.passou):
            continue
        if av.acompanhado:
            mudancas.setdefault(numero, []).append("saiu da lista")
        else:
            itens_sairam.append(_item(av, _motivo_de_interesse(av, ligadas)))

    acompanhados = tuple(
        _item(por_numero[numero], "; ".join(motivos))
        for numero, motivos in sorted(mudancas.items())
    )
    return ResumoDiario(
        desde=desde,
        acompanhados=acompanhados,
        novos=tuple(novos),
        quedas=tuple(itens_quedas),
        red_flags=tuple(itens_flags),
        sairam=tuple(itens_sairam),
        ultima_coleta=ultima_coleta,
    )


def _saude(coleta: RegistroColeta | None) -> str:
    if coleta is None:
        return "Ainda não houve nenhuma coleta."
    if coleta.resultado is ResultadoColeta.FALHA:
        detalhe = f" (status {coleta.status_http})" if coleta.status_http is not None else ""
        return f"Atenção: a última coleta falhou{detalhe}."
    quando = _horario(coleta.iniciada_em)
    if coleta.resultado is ResultadoColeta.NOVA_VERSAO:
        return f"Última coleta: {quando}, com mudança."
    return f"Última coleta: {quando}, sem mudança."


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _assunto(resumo: ResumoDiario) -> str:
    partes = [
        (len(resumo.acompanhados), "acompanhado", "acompanhados"),
        (len(resumo.novos), "novo", "novos"),
        (len(resumo.quedas), "queda de preço", "quedas de preço"),
        (len(resumo.red_flags), "red flag nova", "red flags novas"),
        (len(resumo.sairam), "saiu da lista", "saíram da lista"),
    ]
    textos = [_plural(n, s, p) for n, s, p in partes if n]
    return f"Radar: {', '.join(textos)}" if textos else "Radar: nada mudou"


def _linhas_do_item(item: ItemResumo) -> list[str]:
    linhas = [
        f"{item.numero} · {item.cidade}, {item.bairro}",
        f"{item.rotulo_preco} {formatar_reais(item.preco)} · "
        f"caixa necessário {formatar_reais(item.caixa_necessario)}",
    ]
    if item.motivo:
        linhas.append(item.motivo)
    linhas.append(item.link)
    return linhas


def _secoes(resumo: ResumoDiario) -> list[tuple[str, tuple[ItemResumo, ...]]]:
    todas = [
        ("Acompanhados", resumo.acompanhados),
        ("Novos que cabem no caixa", resumo.novos),
        ("Quedas de preço", resumo.quedas),
        ("Red flags novas", resumo.red_flags),
        ("Saíram da lista", resumo.sairam),
    ]
    return [(titulo, itens) for titulo, itens in todas if itens]


def _texto_das_secoes(secoes: list[tuple[str, tuple[ItemResumo, ...]]]) -> list[str]:
    linhas: list[str] = []
    for titulo, itens in secoes:
        linhas += [f"== {titulo} ==", ""]
        for item in itens:
            linhas += [*_linhas_do_item(item), ""]
    return linhas


def _html_do_item(item: ItemResumo) -> str:
    motivo = f"<br>{escape(item.motivo)}" if item.motivo else ""
    return (
        f"<li><strong>{escape(item.numero)}</strong> · {escape(item.cidade)}, "
        f"{escape(item.bairro)}<br>{escape(item.rotulo_preco)} {formatar_reais(item.preco)} · "
        f"caixa necessário {formatar_reais(item.caixa_necessario)}{motivo}"
        f'<br><a href="{escape(item.link)}">Abrir na Caixa</a></li>'
    )


def _html_das_secoes(secoes: list[tuple[str, tuple[ItemResumo, ...]]]) -> list[str]:
    partes: list[str] = []
    for titulo, itens in secoes:
        lista = "".join(_html_do_item(i) for i in itens)
        partes.append(f"<h3>{escape(titulo)}</h3><ul>{lista}</ul>")
    return partes


def _link_html(link: str) -> str:
    return f'<a href="{escape(link)}">Abrir o Radar</a>'


def _montar(
    assunto: str,
    topo_texto: list[str],
    topo_html: list[str],
    saude: str,
    link_radar: str | None,
) -> Mensagem:
    falhou = saude.startswith("Atenção")
    texto_radar = f"Abrir o Radar: {link_radar}" if link_radar else SEM_LINK_DO_RADAR
    html_radar = _link_html(link_radar) if link_radar else escape(SEM_LINK_DO_RADAR)
    # Coleta que falhou vai para o topo, em destaque: é o que mostra que o radar parou.
    texto = [saude, "", *topo_texto] if falhou else list(topo_texto)
    texto += [texto_radar, ""] + ([] if falhou else [saude, ""]) + [AVISO_TRIAGEM, AVISO_DESCONTO]
    aviso = f'<p><strong style="color:#b91c1c">{escape(saude)}</strong></p>'
    html = [
        *([aviso] if falhou else []),
        *topo_html,
        f"<p>{html_radar}</p>",
        *([] if falhou else [f"<p>{escape(saude)}</p>"]),
        f"<p><small>{escape(AVISO_TRIAGEM)}<br>{escape(AVISO_DESCONTO)}</small></p>",
    ]
    return Mensagem(
        assunto, "\n".join(texto) + "\n", "<html><body>" + "".join(html) + "</body></html>"
    )


def renderizar_resumo(resumo: ResumoDiario, link_radar: str | None) -> Mensagem:
    saude = _saude(resumo.ultima_coleta)
    if resumo.vazio:
        linha = f"Nada mudou desde {_horario(resumo.desde)}."
        topo_texto, topo_html = [linha, ""], [f"<p>{escape(linha)}</p>"]
    else:
        secoes = _secoes(resumo)
        topo_texto = _texto_das_secoes(secoes)
        topo_html = _html_das_secoes(secoes)
    return _montar(_assunto(resumo), topo_texto, topo_html, saude, link_radar)


def renderizar_verificacao(
    avaliados: Sequence[ImovelAvaliado],
    link_radar: str | None,
    *,
    ligadas: AbstractSet[Regra],
    ultima_coleta: RegistroColeta | None = None,
) -> Mensagem:
    """O resultado da última verificação (o botão "enviar por e-mail"): uma lista só."""
    itens = tuple(_item(a, _motivo_da_verificacao(a, ligadas)) for a in avaliados)
    assunto = f"Radar: resultado da verificação ({_plural(len(itens), 'imóvel', 'imóveis')})"
    if itens:
        topo_texto = _texto_das_secoes([("Resultado da verificação", itens)])
        topo_html = _html_das_secoes([("Resultado da verificação", itens)])
    else:
        topo_texto, topo_html = (
            ["Nenhum imóvel na verificação.", ""],
            ["<p>Nenhum imóvel na verificação.</p>"],
        )
    return _montar(assunto, topo_texto, topo_html, _saude(ultima_coleta), link_radar)


def ultima_rodada(
    horarios: Sequence[datetime], intervalo: timedelta = timedelta(minutes=10)
) -> tuple[datetime, datetime] | None:
    """Início e fim da última sequência de visitas, com no máximo `intervalo` entre elas."""
    if not horarios:
        return None
    ordenados = sorted(horarios)
    inicio = fim = ordenados[-1]
    for anterior in reversed(ordenados[:-1]):
        if inicio - anterior > intervalo:
            break
        inicio = anterior
    return inicio, fim
