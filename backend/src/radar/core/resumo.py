"""O e-mail diário: o que entra, em que ordem e com que texto. Sem SMTP nem I/O."""

from collections.abc import Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from html import escape

from radar.core.achados import Fonte
from radar.core.avaliado import ImovelAvaliado
from radar.core.coleta import (
    DIAS_UTEIS_LISTA_PARADA,
    RegistroColeta,
    ResultadoColeta,
    lista_parada,
)
from radar.core.edital import FUSO
from radar.core.estado import EstadoImovel
from radar.core.formato import formatar_reais
from radar.core.historico import QuedaPreco, RegistroHistorico
from radar.core.imovel import FonteImovel, Imovel
from radar.core.localizacao import ATRIBUICAO_MAPAS, AvaliacaoLocalizacao, aviso_calibracao
from radar.core.lote import lote_encerrado
from radar.core.notificacao import Mensagem
from radar.core.pendencias import motivos_de_interesse
from radar.core.regras import Regra
from radar.core.textos import ROTULO_ESTADO, ROTULO_REGRA

AVISO_TRIAGEM = "Estudo e triagem, não assessoria jurídica nem financeira."
AVISO_DESCONTO = "Desconto sobre a avaliação do banco; confira o valor de mercado."
SEM_LINK_DO_RADAR = "Para abrir o Radar, clique no ícone do Radar no Chrome."
# Coleta que deu certo há mais tempo que isso fica em destaque: o radar pode ter parado.
COLETA_ATRASADA = timedelta(hours=26)
# Sem leitura do Mega há mais tempo que isso, ele foi desligado de propósito: não é atraso.
MEGA_DESLIGADO = timedelta(days=7)
ANTECEDENCIA_DO_LEMBRETE = timedelta(days=3)
LEILAO_JA_ACONTECEU = "o leilão já aconteceu e o lote saiu do site"


@dataclass(frozen=True)
class SaudeRadar:
    """A linha da saúde do radar; `alerta` a põe no topo, em destaque."""

    texto: str
    alerta: bool


@dataclass(frozen=True)
class ItemResumo:
    numero: str
    cidade: str
    uf: str
    bairro: str
    preco: Decimal
    rotulo_preco: str
    caixa_necessario: Decimal
    motivo: str
    link: str
    # "localização: nota −3, fraca (...)"; vazio sem nota (sem medição ou endereço não achado).
    localizacao: str = ""
    # "Mega Leilões · leilão em 12/01/2027 11:50 · lance inicial R$ ..."; vazio na Caixa.
    leilao: str = ""
    rotulo_do_link: str = FonteImovel.CAIXA.rotulo_do_link


@dataclass(frozen=True)
class ResumoDiario:
    desde: datetime
    acompanhados: tuple[ItemResumo, ...]
    novos: tuple[ItemResumo, ...]
    quedas: tuple[ItemResumo, ...]
    red_flags: tuple[ItemResumo, ...]
    sairam: tuple[ItemResumo, ...]
    saude: SaudeRadar
    # Acompanhados com leilão perto, e a chave que o envio guarda para não lembrar duas vezes.
    lembretes: tuple[ItemResumo, ...] = ()
    lembrados: frozenset[tuple[str, str]] = frozenset()

    @property
    def vazio(self) -> bool:
        return not _secoes(self)


def _horario(momento: datetime) -> str:
    return momento.astimezone(FUSO).strftime("%d/%m/%Y %H:%M")


_CONFIRA_NA_FONTE = {Fonte.MATRICULA_IA: "confira no PDF", Fonte.EDITAL_IA: "confira no edital"}


def _red_flag(avaliado: ImovelAvaliado, regra: Regra) -> str:
    """O nome da regra; com a fonte e o lembrete, quando só a leitura por IA achou o problema."""
    fonte = avaliado.fonte_so_da_ia(regra)
    if fonte is None:
        return ROTULO_REGRA[regra]
    return f"{ROTULO_REGRA[regra]} ({fonte.value} — {_CONFIRA_NA_FONTE[fonte]})"


def _red_flag_nova(avaliado: ImovelAvaliado, novas: AbstractSet[tuple[str, Regra]]) -> str:
    """A primeira regra (na ordem das regras) que virou red flag desde o último envio."""
    numero = avaliado.resultado.imovel.numero
    regras = {regra for n, regra in novas if n == numero}
    primeira = next(regra for regra in Regra if regra in regras)
    return f"red flag nova: {_red_flag(avaliado, primeira)}"


def _motivo(avaliado: ImovelAvaliado, ligadas: AbstractSet[Regra]) -> str:
    """Pelo estado do imóvel: red flag, senão o primeiro interesse, senão o primeiro alerta."""
    flags = avaliado.red_flags(ligadas)
    if flags:
        return f"red flag: {_red_flag(avaliado, flags[0].regra)}"
    resultado = avaliado.resultado
    if resultado.passou:
        return motivos_de_interesse(resultado)[0]
    alertas = avaliado.alertas(ligadas)
    return f"alerta: {ROTULO_REGRA[alertas[0]]}" if alertas else ""


def _motivo_da_verificacao(avaliado: ImovelAvaliado, ligadas: AbstractSet[Regra]) -> str:
    """Nada é novo numa verificação sob demanda: o motivo, ou o estado se não houver."""
    return _motivo(avaliado, ligadas) or ROTULO_ESTADO[avaliado.estado]


def _quedas_na_janela(
    quedas: Sequence[QuedaPreco], por_numero: dict[str, ImovelAvaliado]
) -> dict[str, str]:
    """Por imóvel, "caiu de <primeiro preço da janela> para <preço atual>".

    Várias quedas do mesmo imóvel viram uma; quem voltou a subir até o preço de antes sai.
    """
    primeira: dict[str, QuedaPreco] = {}
    for queda in sorted(quedas, key=lambda q: q.quando):
        primeira.setdefault(queda.imovel.numero, queda)
    textos: dict[str, str] = {}
    for numero, queda in primeira.items():
        av = por_numero.get(numero)
        if av is None:
            continue
        atual = av.resultado.imovel.preco
        if atual < queda.preco_antes:
            textos[numero] = (
                f"caiu de {formatar_reais(queda.preco_antes)} para {formatar_reais(atual)}"
            )
    return textos


def linha_localizacao(avaliacao: AvaliacaoLocalizacao | None) -> str:
    """A nota do imóvel para o e-mail; vazio sem nota (seria a mesma frase em todo imóvel)."""
    if avaliacao is None or avaliacao.nota is None:
        return ""
    nota = avaliacao.nota
    sinal = "+" if nota > 0 else "\u2212" if nota < 0 else ""
    partes = [f"localização: nota {sinal}{abs(nota)}"]
    if avaliacao.parcial:
        partes.append("parcial")
    if avaliacao.fraca:
        partes.append("fraca")
    linha = ", ".join(partes)
    aviso = aviso_calibracao(avaliacao)
    if aviso is not None:
        linha += " (provisória, ainda não calibrada)"
    return linha


def _item(avaliado: ImovelAvaliado, motivo: str) -> ItemResumo:
    imovel = avaliado.resultado.imovel
    return ItemResumo(
        numero=imovel.numero,
        cidade=imovel.cidade,
        uf=imovel.uf,
        bairro=imovel.bairro,
        preco=imovel.preco,
        rotulo_preco=imovel.rotulo_preco,
        caixa_necessario=avaliado.resultado.caixa.total,
        motivo=motivo,
        link=imovel.link,
        localizacao=linha_localizacao(avaliado.resultado.localizacao),
        leilao=_linha_do_leilao(imovel),
        rotulo_do_link=imovel.fonte.rotulo_do_link,
    )


def _linha_do_leilao(imovel: Imovel) -> str:
    lote = imovel.lote
    if lote is None:
        return ""
    quando = f"leilão em {_horario(lote.leilao_em)}" if lote.leilao_em else "leilão sem data"
    lance = formatar_reais(lote.lance_inicial)
    return f"{imovel.fonte.site} · {quando} · lance inicial {lance}"


def _a_lembrar(
    avaliados: Sequence[ImovelAvaliado], agora: datetime, ja_lembrados: AbstractSet[tuple[str, str]]
) -> dict[tuple[str, str], ItemResumo]:
    """Acompanhados ainda na lista, com leilão em até 3 dias e sem lembrete para essa data."""
    itens: dict[tuple[str, str], ItemResumo] = {}
    for a in avaliados:
        lote = a.resultado.imovel.lote
        if not a.acompanhado or a.estado is EstadoImovel.SAIU_DA_LISTA or lote is None:
            continue
        quando = lote.leilao_em
        if quando is None or not agora <= quando <= agora + ANTECEDENCIA_DO_LEMBRETE:
            continue
        chave = (a.resultado.imovel.numero, quando.astimezone(UTC).isoformat())
        if chave not in ja_lembrados:
            itens[chave] = _item(a, f"o leilão é em {_horario(quando)}")
    return itens


def montar_resumo(
    avaliados: Sequence[ImovelAvaliado],
    entraram_desde: AbstractSet[str],
    quedas: Sequence[QuedaPreco],
    sairam: Sequence[RegistroHistorico],
    red_flags_novas: AbstractSet[tuple[str, Regra]],
    saude: SaudeRadar,
    desde: datetime,
    *,
    ligadas: AbstractSet[Regra],
    agora: datetime | None = None,
    ja_lembrados: AbstractSet[tuple[str, str]] = frozenset(),
) -> ResumoDiario:
    """`agora` decide o que depende da data do leilão; sem ele, não há lembrete nem encerrado."""
    por_numero = {a.resultado.imovel.numero: a for a in avaliados}

    def interessa(a: ImovelAvaliado) -> bool:
        return a.acompanhado or (a.resultado.passou and a.estado is not EstadoImovel.SAIU_DA_LISTA)

    def ativo(a: ImovelAvaliado) -> bool:
        return a.estado is not EstadoImovel.SAIU_DA_LISTA

    textos_quedas = _quedas_na_janela(quedas, por_numero)
    # Quem ganhou red flag aparece só em "Red flags novas" (e o acompanhado, em "Acompanhados").
    com_flag_nova = {
        numero
        for numero, _ in red_flags_novas
        if numero in por_numero and interessa(por_numero[numero]) and ativo(por_numero[numero])
    }
    # O que mudou em cada imóvel acompanhado, na ordem em que as seções aparecem.
    mudancas: dict[str, list[str]] = {}
    # O que mais mudou em quem ganhou red flag (vai depois da red flag, na mesma linha).
    extras: dict[str, list[str]] = {}
    novos: list[ItemResumo] = []
    ja_nos_novos: set[str] = set()
    for a in avaliados:
        numero = a.resultado.imovel.numero
        if numero not in entraram_desde:
            continue
        if a.acompanhado:
            mudancas.setdefault(numero, []).append("entrou na lista")
        elif numero in com_flag_nova:
            extras.setdefault(numero, []).append("novo na lista")
        elif a.resultado.passou and ativo(a):
            # Voltou mais barato: conta só como novo, com a queda no motivo.
            motivo = "; ".join(m for m in (_motivo(a, ligadas), textos_quedas.get(numero)) if m)
            novos.append(_item(a, motivo))
            ja_nos_novos.add(numero)

    itens_quedas: list[ItemResumo] = []
    for numero, texto_queda in textos_quedas.items():
        av = por_numero[numero]
        if not interessa(av) or numero in ja_nos_novos:
            continue
        if av.acompanhado:
            mudancas.setdefault(numero, []).append(texto_queda)
        elif numero in com_flag_nova:
            extras.setdefault(numero, []).append(texto_queda)
        else:
            motivo = "; ".join(m for m in (texto_queda, _motivo(av, ligadas)) if m)
            itens_quedas.append(_item(av, motivo))

    itens_flags: list[ItemResumo] = []
    for numero in sorted(com_flag_nova):
        av = por_numero[numero]
        flag = _red_flag_nova(av, red_flags_novas)
        if av.acompanhado:
            mudancas.setdefault(numero, []).append(flag)
        else:
            itens_flags.append(_item(av, "; ".join([flag, *extras.get(numero, [])])))

    itens_sairam: list[ItemResumo] = []
    for registro in sairam:
        numero = registro.imovel.numero
        saiu = por_numero.get(numero)
        if saiu is None or not (saiu.acompanhado or saiu.resultado.passou):
            continue
        # Depois do leilão, todo lote some do site: isso não é notícia, só para quem o seguia.
        acabou = agora is not None and lote_encerrado(saiu.resultado.imovel.lote, agora)
        if saiu.acompanhado:
            texto = LEILAO_JA_ACONTECEU if acabou else "saiu da lista"
            mudancas.setdefault(numero, []).append(texto)
        elif not acabou:
            itens_sairam.append(_item(saiu, _motivo(saiu, ligadas)))

    acompanhados = tuple(
        _item(por_numero[numero], "; ".join(motivos))
        for numero, motivos in sorted(mudancas.items())
    )
    lembretes = _a_lembrar(avaliados, agora, ja_lembrados) if agora is not None else {}
    return ResumoDiario(
        desde=desde,
        lembretes=tuple(lembretes.values()),
        lembrados=frozenset(lembretes),
        acompanhados=acompanhados,
        novos=tuple(novos),
        quedas=tuple(itens_quedas),
        red_flags=tuple(itens_flags),
        sairam=tuple(itens_sairam),
        saude=saude,
    )


def red_flags_atuais(
    avaliados: Sequence[ImovelAvaliado], ligadas: AbstractSet[Regra]
) -> frozenset[tuple[str, Regra]]:
    """(número, regra) de cada red flag dos imóveis em estado red flag.

    O diário guarda esse conjunto; as novas são as de agora que não estavam no último envio.
    """
    return frozenset(
        (a.resultado.imovel.numero, achado.regra)
        for a in avaliados
        if a.estado is EstadoImovel.RED_FLAG
        for achado in a.red_flags(ligadas)
    )


def _problema_do_estado(
    ultima: RegistroColeta, ultima_ok: RegistroColeta | None, agora: datetime
) -> str | None:
    """O texto do problema daquele estado, ou None quando a coleta está em dia."""
    if ultima.resultado is ResultadoColeta.FALHA:
        detalhe = f" (status {ultima.status_http})" if ultima.status_http is not None else ""
        certa = (
            f"última coleta que deu certo: {_horario(ultima_ok.iniciada_em)}"
            if ultima_ok is not None
            else "nenhuma coleta deu certo ainda"
        )
        return f"a última coleta falhou{detalhe}; {certa}."
    if agora - ultima.iniciada_em > COLETA_ATRASADA:
        quando = _horario(ultima.iniciada_em)
        return f"a última coleta que deu certo foi em {quando}, há mais de 26 horas."
    return None


def saude_do_radar(
    por_estado: Mapping[str, tuple[RegistroColeta | None, RegistroColeta | None]],
    agora: datetime,
    geracoes: Mapping[str, str | None] | None = None,
) -> SaudeRadar:
    """Por estado, a última coleta e a última que deu certo; falha ou atraso de 26 h viram alerta.

    `geracoes` é a data de geração da lista guardada de cada estado: a coleta pode dar certo todo
    dia lendo sempre a mesma lista, e isso também é alerta.

    Estado sem nenhuma coleta fica de fora. Com problema, o texto só traz os estados com
    problema, cada um com a UF na frente.
    """
    coletados = {uf: par for uf, par in por_estado.items() if par[0] is not None}
    if not coletados:
        return SaudeRadar("Ainda não houve nenhuma coleta.", alerta=False)
    problemas: list[str] = []
    for uf, (ultima, ultima_ok) in coletados.items():
        assert ultima is not None
        problema = _problema_do_estado(ultima, ultima_ok, agora)
        if problema is not None:
            problemas.append(f"{uf}: {problema}")
        gerada = (geracoes or {}).get(uf)
        if lista_parada(gerada, agora.astimezone(FUSO).date()):
            problemas.append(
                f"{uf}: a lista é de {gerada} e não muda há {DIAS_UTEIS_LISTA_PARADA} dias úteis "
                "ou mais; a fonte pode ter parado."
            )
    if problemas:
        return SaudeRadar(f"Atenção: {' '.join(problemas)}", alerta=True)
    partes = []
    for uf, (ultima, _) in coletados.items():
        assert ultima is not None
        mudanca = (
            "com mudança" if ultima.resultado is ResultadoColeta.NOVA_VERSAO else "sem mudança"
        )
        partes.append(f"{uf} {_horario(ultima.iniciada_em)}, {mudanca}")
    return SaudeRadar(f"Última coleta: {'; '.join(partes)}.", alerta=False)


def juntar_saude_do_mega(
    saude: SaudeRadar, leituras: Sequence[RegistroColeta], agora: datetime
) -> SaudeRadar:
    """Acrescenta a última leitura do Mega. `leituras` vem da mais nova para a mais antiga.

    Uma leitura do Mega grava uma coleta por estado, todas na mesma hora.
    """
    if not leituras or agora - leituras[0].iniciada_em > MEGA_DESLIGADO:
        return saude
    quando = leituras[0].iniciada_em
    falha = next(
        (r for r in leituras if r.iniciada_em == quando and r.resultado is ResultadoColeta.FALHA),
        None,
    )
    if falha is not None:
        detalhe = f" (status {falha.status_http})" if falha.status_http not in (None, 200) else ""
        problema = f"última leitura do Mega falhou{detalhe}."
    elif agora - quando > COLETA_ATRASADA:
        problema = f"última leitura do Mega foi em {_horario(quando)}, há mais de 26 horas."
    else:
        if saude.alerta:
            return saude
        return SaudeRadar(f"{saude.texto} Mega lido em {_horario(quando)}.", alerta=False)
    if saude.alerta:
        return SaudeRadar(f"{saude.texto} A {problema}", alerta=True)
    return SaudeRadar(f"Atenção: a {problema}", alerta=True)


def _plural(n: int, singular: str, plural: str) -> str:
    return f"{n} {singular if n == 1 else plural}"


def _assunto(resumo: ResumoDiario) -> str:
    partes = [
        (len(resumo.lembretes), "leilão chegando", "leilões chegando"),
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
        f"{item.numero} · {item.cidade} – {item.uf}, {item.bairro}",
        f"{item.rotulo_preco} {formatar_reais(item.preco)} · "
        f"caixa necessário {formatar_reais(item.caixa_necessario)}",
    ]
    if item.leilao:
        linhas.append(item.leilao)
    if item.motivo:
        linhas.append(item.motivo)
    if item.localizacao:
        linhas.append(item.localizacao)
    linhas.append(item.link)
    return linhas


def _secoes(resumo: ResumoDiario) -> list[tuple[str, tuple[ItemResumo, ...]]]:
    todas = [
        ("Leilão em até 3 dias", resumo.lembretes),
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
    motivo = "".join(f"<br>{escape(linha)}" for linha in (item.leilao, item.motivo) if linha)
    if item.localizacao:
        motivo += f"<br>{escape(item.localizacao)}"
    return (
        f"<li><strong>{escape(item.numero)}</strong> · {escape(item.cidade)} – {escape(item.uf)}, "
        f"{escape(item.bairro)}<br>{escape(item.rotulo_preco)} {formatar_reais(item.preco)} · "
        f"caixa necessário {formatar_reais(item.caixa_necessario)}{motivo}"
        f'<br><a href="{escape(item.link)}">{escape(item.rotulo_do_link)}</a></li>'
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
    saude: SaudeRadar,
    link_radar: str | None,
    itens: Sequence[ItemResumo] = (),
) -> Mensagem:
    """O e-mail; com alguma nota de localização à mostra, o rodapé leva a atribuição dos mapas."""
    falhou = saude.alerta
    rodape = [AVISO_TRIAGEM, AVISO_DESCONTO]
    if any(i.localizacao for i in itens):
        rodape.append(ATRIBUICAO_MAPAS)
    texto_radar = f"Abrir o Radar: {link_radar}" if link_radar else SEM_LINK_DO_RADAR
    html_radar = _link_html(link_radar) if link_radar else escape(SEM_LINK_DO_RADAR)
    # Coleta que falhou ou atrasou vai para o topo, em destaque: mostra que o radar parou.
    texto = [saude.texto, "", *topo_texto] if falhou else list(topo_texto)
    texto += [texto_radar, ""] + ([] if falhou else [saude.texto, ""])
    texto += rodape
    aviso = f'<p><strong style="color:#b91c1c">{escape(saude.texto)}</strong></p>'
    html = [
        *([aviso] if falhou else []),
        *topo_html,
        f"<p>{html_radar}</p>",
        *([] if falhou else [f"<p>{escape(saude.texto)}</p>"]),
        f"<p><small>{'<br>'.join(escape(linha) for linha in rodape)}</small></p>",
    ]
    return Mensagem(
        assunto, "\n".join(texto) + "\n", "<html><body>" + "".join(html) + "</body></html>"
    )


def renderizar_resumo(resumo: ResumoDiario, link_radar: str | None) -> Mensagem:
    secoes = _secoes(resumo)
    if resumo.vazio:
        linha = f"Nada mudou desde {_horario(resumo.desde)}."
        topo_texto, topo_html = [linha, ""], [f"<p>{escape(linha)}</p>"]
    else:
        topo_texto = _texto_das_secoes(secoes)
        topo_html = _html_das_secoes(secoes)
    itens = [item for _, do_titulo in secoes for item in do_titulo]
    return _montar(_assunto(resumo), topo_texto, topo_html, resumo.saude, link_radar, itens)


def renderizar_verificacao(
    avaliados: Sequence[ImovelAvaliado],
    link_radar: str | None,
    *,
    ligadas: AbstractSet[Regra],
    saude: SaudeRadar,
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
    return _montar(assunto, topo_texto, topo_html, saude, link_radar, itens)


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
