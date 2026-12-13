"""Lê o texto e os links da página de detalhe da Caixa e tira dele os achados da etapa 2.

Os padrões foram escritos a partir de páginas reais capturadas pela extensão. A regra de ouro
(spec 8.4): frase que fala do assunto mas não casa nenhum padrão vira `nao_verificado`, nunca
um chute. O radar não interpreta negação: "não há gravame" nunca é red flag, mas vira
`nao_verificado`; o pior erro aceitável é um `nao_verificado` a mais, nunca um `passou` falso.
Pelo mesmo motivo, o limite de 10% do condomínio e dos tributos só passa quando a seção de
despesas inteira casa a estrutura conhecida (R14): uma frase a mais, em qualquer lugar dela,
derruba o limite. Página que carregou mas não parece a de detalhe (aviso de "não disponível",
página de erro, texto vazio) também não é lida (R18): todas as regras ficam `nao_verificado`.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.regras import Regra
from radar.core.texto import normalizar_texto


@dataclass(frozen=True)
class Link:
    texto: str
    href: str
    # Atributo `onclick` do link: botões da Caixa (edital) abrem o PDF por JavaScript.
    onclick: str = ""


@dataclass(frozen=True)
class LeituraPagina:
    achados: tuple[Achado, ...]
    codigo_edital: str | None
    tem_link_matricula: bool
    site_leiloeiro: str | None
    fotos: tuple[str, ...]
    pagina_de_detalhe: bool = True


NOTA_NAO_DETALHE = "a página lida não parece a de detalhe do imóvel"
NOTA_SEM_GRAVAME = "a página não menciona; confira a matrícula"
NOTA_CITA_ONUS = "a página cita ônus; confira a matrícula"
NOTA_NAO_RECONHECIDO = "a página fala do assunto, mas o radar não reconheceu a frase; leia a página"
NOTA_SEM_DESPESAS = "a página não fala de condomínio e tributos; confira o edital"
NOTA_GRAVAME = "gravame, penhora ou indisponibilidade com regularização por conta do comprador"
NOTA_DESPESAS = "condomínio ou tributos por conta do comprador, sem o limite de 10% da avaliação"
NOTA_FRACAO = "a página fala em fração ideal, nua propriedade ou venda de direitos"
NOTA_SEM_MATRICULA = "a página não traz o link da matrícula"
NOTA_BOTAO_MATRICULA = "a página oferece o botão; o PDF é conferido no download"

_GRAVIDADE = {
    ResultadoRegra.PASSOU: 0,
    ResultadoRegra.NAO_VERIFICADO: 1,
    ResultadoRegra.ACHOU: 2,
}

_COMPRADOR = r"(?:comprador\w*|adquirente\w*|arrematante\w*)"
# Radicais, sem \b no fim: pegam plurais e flexões ("penhoras", "hipotecado", "usufrutuário").
_TERMO_ONUS = re.compile(
    r"\b(?:gravame|gravad|penhor|indisponib|hipotec|usufrut|onus|onerad|aliena\w* fiduciari"
    r"|arrest|sequestr|constric|bloque(?:i|ad))"
)
# Hífen invisível e caracteres de largura zero quebrariam as palavras: saem antes de tudo.
_INVISIVEIS = dict.fromkeys(map(ord, "\u00ad\u200b\u200c\u200d\u2060\ufeff"))
_REGULARIZACAO_COMPRADOR = re.compile(rf"\bregularizacao\b.*\b{_COMPRADOR}")
_MARCA_COMPRADOR = re.compile(
    rf"\b(?:por conta|sob responsabilidade|a cargo)\s+d[oa]s?\s+{_COMPRADOR}"
    rf"|{_REGULARIZACAO_COMPRADOR.pattern}"
)
# Radicais: "condominial", "condominios", "tributario" também são menção ao assunto.
_CONDOMINIO = re.compile(r"\bcondomini")
_TRIBUTOS = re.compile(r"\b(?:tribut|iptu)")
# Lista de permissão (R11): o limite de 10% só vale se a cláusula do assunto, inteira, for o
# modelo afirmativo "encargo do comprador, limitado a 10% da avaliação". Qualquer palavra a
# mais, negação ou inversão faz o modelo não casar, e a regra fica `nao_verificado`.
_ROTULO = {
    "condominio": r"condominio",
    "tributos": r"(?:tributos|iptu)",
}
_MODELO_LIMITE = (
    r"(?:(?:os |as )?(?:debitos|dividas|despesas) )?"
    rf"(?:sob responsabilidade|de responsabilidade|por conta|a cargo) d[oa]s? {_COMPRADOR}"
    r"(?: (?:apenas|somente|so))?"
    r" (?:ate o limite de|ate|limitad[oa]s? a|quando o debito for inferior a"
    r"|se (?:o debito for|forem) inferior(?:es)? a)"
    r" 10 ?% (?:em relacao ao|do|da) (?:valor de )?avaliacao(?: do imovel)?"
)
_LIMITE_POR_ASSUNTO = {
    nome: re.compile(rf"{rotulo} ?:? {_MODELO_LIMITE}") for nome, rotulo in _ROTULO.items()
}
# Seção de despesas (R14, R15): começa numa linha de título que termina em ":" e cita despesas
# e precisa fechar numa linha que é o texto do link conhecido (corretores credenciados). Fechar
# em outro título, em outro link ou no fim da página a deixa desconhecida. Dentro dela, só
# modelos inteiros, nesta ordem: frases de assunto e da CAIXA; depois, opcional, a nota de ônus
# e, logo após ela, opcional, a regularização.
_TITULO_DESPESAS = re.compile(r"\bdespesas?\b.*:$")
# Toda página de detalhe real traz a linha do número do imóvel e o título da seção de despesas.
_LINHA_NUMERO_DO_IMOVEL = re.compile(r"numero do imovel:")
_FECHO_DA_SECAO = re.compile(r"corretor\w* credenciad\w*")
_CAIXA_PAGA_EXCESSO = re.compile(
    r"a caixa (?:paga|quita|arca com|realiza\w* o pagamento)(?: apenas| integralmente)?"
    r" (?:d?o valor que exceder|o que exceder|o excedente|quando o debito for superior a)"
    r"(?: (?:o|esse) limite(?: de)?)?(?: 10 ?% (?:do|da|em relacao ao) (?:valor de )?avaliacao)?"
    r"|o excedente (?:fica a cargo da|e pago pela|e quitado pela) caixa"
)
# Prefixo de campanha antes do condomínio, separado por " - ": a frase fixa e um nome de uma a
# quatro palavras que começam com maiúscula (o texto aqui ainda não perdeu as maiúsculas).
_PREFIXO_CAMPANHA = re.compile(r"(?i:imovel participante da campanha)(?: [A-Z][A-Za-z]*){1,4}")
_ONUS = (
    r"(?:gravames?|penhoras?|indisponibilidades?|hipotecas?|usufrutos?|onus|arrestos?"
    r"|sequestros?|constric(?:ao|oes)|alienac(?:ao|oes) fiduciarias?)"
)
_NOTA_ONUS = re.compile(
    rf"imovel com {_ONUS}(?:(?: ?/ ?| e | ou | ){_ONUS})* (?:averbad|registrad)[oa]s? na matricula"
)
_REGULARIZACAO_MODELO = re.compile(
    rf"regularizacao (?:por conta|a cargo|sob responsabilidade) d[oa]s? {_COMPRADOR}"
)
_CITA_10 = re.compile(r"\b10\s*%")
_FRACAO = re.compile(r"\bfracao ideal\b|\bnua propriedade\b|\bvenda de direitos\b")
_EDITAL = re.compile(r"/editais/([a-z0-9]+)\.pdf", re.IGNORECASE)
# Linha "Edital: 0007/0326 - CPA/RS" logo depois de "Leilão SFI" (texto já normalizado).
# No Leilão SFI o PDF fica em /editais/EL<número><ano><comissão><UF>.PDF (conferido em editais
# reais). Na licitação aberta a regra é outra, então ela não é deduzida.
_EDITAL_SFI = re.compile(r"leilao sfi\s+edital:\s*(\d{4})/(\d{4})\s*-\s*([a-z]{1,10})/([a-z]{2})\b")


@dataclass(frozen=True)
class _Texto:
    frases: list[str]  # normalizadas
    originais: list[str]  # as mesmas frases, sem acento, mas com as maiúsculas
    na_secao: frozenset[int]  # índices das frases que estão numa seção de despesas
    secao_conhecida: bool  # há seção de despesas, fechada no link conhecido, só com modelos
    titulo: frozenset[int]  # frases da linha de título da página (o nome do prédio)
    detalhe: bool  # tem a linha do número do imóvel e o título da seção de despesas


def _sem_acento(texto: str) -> str:
    """Como `normalizar_texto`, mas sem passar para minúsculas."""
    decomposto = unicodedata.normalize("NFKD", texto.translate(_INVISIVEIS))
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def _ler(texto: str, links: Sequence[Link]) -> _Texto:
    """Frases cortadas por ponto final e por quebra de linha, marcando as da seção de despesas."""
    textos_de_link = {_texto_do_link(link) for link in links}
    linhas = [" ".join(x.split()) for x in _sem_acento(texto).split("\n")]
    frases: list[str] = []
    originais: list[str] = []
    na_secao: set[int] = set()
    titulo: set[int] = set()
    secoes: list[list[int]] = []
    fechos: list[bool] = []
    secao: list[int] | None = None
    achou_titulo = False
    tem_numero = False
    for original in filter(None, linhas):
        linha = original.casefold()
        tem_numero = tem_numero or bool(_LINHA_NUMERO_DO_IMOVEL.match(linha))
        e_titulo_de_secao = linha.endswith(":")
        if secao is not None and (e_titulo_de_secao or linha in textos_de_link):
            fechos.append(bool(_FECHO_DA_SECAO.fullmatch(linha)))
            secao = None
        if e_titulo_de_secao and _TITULO_DESPESAS.search(linha):
            secao = []
            secoes.append(secao)
        # O título da página é a primeira linha toda em maiúsculas, sem ":".
        e_titulo = not achou_titulo and original.isupper() and ":" not in original
        achou_titulo = achou_titulo or e_titulo
        for pedaco in original.split("."):
            frase = pedaco.strip()
            if not frase:
                continue
            if secao is not None and not e_titulo_de_secao:
                na_secao.add(len(frases))
                secao.append(len(frases))
            if e_titulo:
                titulo.add(len(frases))
            frases.append(frase.casefold())
            originais.append(frase)
    if secao is not None:
        fechos.append(False)  # a página acabou sem fechar a seção
    conhecida = (
        bool(secoes)
        and all(fechos)
        and all(_secao_conhecida([frases[i] for i in s], [originais[i] for i in s]) for s in secoes)
    )
    detalhe = tem_numero and bool(secoes)
    return _Texto(frases, originais, frozenset(na_secao), conhecida, frozenset(titulo), detalhe)


def _mais_grave(resultados: Sequence[ResultadoRegra]) -> ResultadoRegra:
    return max(resultados, key=_GRAVIDADE.__getitem__)


def _achado(regra: Regra, resultado: ResultadoRegra, nota: str | None = None) -> Achado:
    return Achado(regra, resultado, Fonte.PAGINA, nota)


def _gravame(frases: list[str]) -> Achado:
    resultados: list[ResultadoRegra] = []
    for i, frase in enumerate(frases):
        if not _TERMO_ONUS.search(frase):
            continue
        seguinte = frases[i + 1] if i + 1 < len(frases) else ""
        # Na página real, a marca vem na frase seguinte: "Regularização por conta do ...".
        if _MARCA_COMPRADOR.search(frase) or _REGULARIZACAO_COMPRADOR.search(seguinte):
            resultados.append(ResultadoRegra.ACHOU)
        else:
            resultados.append(ResultadoRegra.NAO_VERIFICADO)
    if not resultados:
        return _achado(Regra.GRAVAME, ResultadoRegra.PASSOU, NOTA_SEM_GRAVAME)
    if ResultadoRegra.ACHOU in resultados:
        return _achado(Regra.GRAVAME, ResultadoRegra.ACHOU, NOTA_GRAVAME)
    return _achado(Regra.GRAVAME, ResultadoRegra.NAO_VERIFICADO, NOTA_CITA_ONUS)


def _clausulas(frase: str) -> list[str]:
    """A frase cortada também em ";" e " - " (a página junta prefixo e regra com um traço)."""
    return [c.strip() for c in re.split(r";|\s-\s", frase) if c.strip()]


def _plano(trecho: str) -> str:
    """Sem pontuação nem espaço repetido, para casar o modelo do começo ao fim."""
    return " ".join(re.sub(r"[,:;()]", " ", trecho).split())


def _frase_de_assunto(frase: str, original: str) -> bool:
    """A frase é o modelo de um assunto, com o prefixo de campanha opcional antes de " - "."""
    partes = re.split(r"\s-\s", original, maxsplit=1)
    if len(partes) == 2 and _PREFIXO_CAMPANHA.fullmatch(partes[0].strip()):
        frase = partes[1].casefold()
    return any(m.fullmatch(_plano(frase)) for m in _LIMITE_POR_ASSUNTO.values())


def _secao_conhecida(frases: list[str], originais: list[str]) -> bool:
    i = 0
    while i < len(frases) and (
        _frase_de_assunto(frases[i], originais[i])
        or _CAIXA_PAGA_EXCESSO.fullmatch(_plano(frases[i]))
    ):
        i += 1
    # Como na página real: a nota do ônus, se houver, fecha a lista; a regularização vem
    # logo depois dela.
    if i < len(frases) and _NOTA_ONUS.fullmatch(_plano(frases[i])):
        i += 1
        if i < len(frases) and _REGULARIZACAO_MODELO.fullmatch(_plano(frases[i])):
            i += 1
    return i == len(frases)


def _despesa(texto: _Texto, nome: str) -> ResultadoRegra | None:
    """Resultado das cláusulas que falam da despesa `nome`; `None` se a página não fala dela."""
    assunto = _CONDOMINIO if nome == "condominio" else _TRIBUTOS
    resultados: list[ResultadoRegra] = []
    for f, frase in enumerate(texto.frases):
        # O nome do prédio no título ("CONDOMINIO RESIDENCIAL ...") não é despesa.
        if f in texto.titulo and f not in texto.na_secao:
            continue
        for clausula in _clausulas(frase):
            if not assunto.search(clausula):
                continue
            na_secao = texto.secao_conhecida and f in texto.na_secao
            if na_secao and _LIMITE_POR_ASSUNTO[nome].fullmatch(_plano(clausula)):
                resultados.append(ResultadoRegra.PASSOU)
            elif _MARCA_COMPRADOR.search(clausula) and not _CITA_10.search(clausula):
                resultados.append(ResultadoRegra.ACHOU)
            else:
                resultados.append(ResultadoRegra.NAO_VERIFICADO)
    return _mais_grave(resultados) if resultados else None


def _condominio_tributos(texto: _Texto) -> Achado:
    condominio = _despesa(texto, "condominio")
    tributos = _despesa(texto, "tributos")
    if condominio is None and tributos is None:
        return _achado(Regra.CONDOMINIO_TRIBUTOS, ResultadoRegra.NAO_VERIFICADO, NOTA_SEM_DESPESAS)
    # Os dois assuntos precisam estar cobertos: condomínio com limite e tributos calados não passa.
    resultado = _mais_grave(
        [r if r is not None else ResultadoRegra.NAO_VERIFICADO for r in (condominio, tributos)]
    )
    return _com_nota(Regra.CONDOMINIO_TRIBUTOS, resultado, NOTA_DESPESAS)


def _com_nota(regra: Regra, resultado: ResultadoRegra, nota_achou: str) -> Achado:
    if resultado == ResultadoRegra.ACHOU:
        return _achado(regra, resultado, nota_achou)
    if resultado == ResultadoRegra.NAO_VERIFICADO:
        return _achado(regra, resultado, NOTA_NAO_RECONHECIDO)
    return _achado(regra, resultado)


def _fracao_ideal(frases: list[str]) -> Achado:
    if any(_FRACAO.search(frase) for frase in frases):
        return _achado(Regra.FRACAO_IDEAL, ResultadoRegra.ACHOU, NOTA_FRACAO)
    return _achado(Regra.FRACAO_IDEAL, ResultadoRegra.PASSOU)


def _texto_do_link(link: Link) -> str:
    return " ".join(normalizar_texto(link.texto).split())


def _e_pdf_matricula(link: Link) -> bool:
    return "/editais/matricula/" in link.href.lower()


def _e_botao_matricula(link: Link) -> bool:
    # Venda Online: o botão "Baixar matrícula do imóvel" abre por JavaScript (href com "#").
    return _texto_do_link(link).startswith("baixar matricula")


def _codigo_edital(links: Sequence[Link], texto: str) -> str | None:
    """O código do link (href ou JavaScript do botão); sem ele, o da linha "Edital:" do SFI."""
    for link in links:
        if _e_pdf_matricula(link):
            continue
        encontrado = _EDITAL.search(link.href) or _EDITAL.search(link.onclick)
        if encontrado:
            return encontrado.group(1).upper()
    sfi = _EDITAL_SFI.search(" ".join(normalizar_texto(texto).split()))
    return "EL" + "".join(sfi.groups()).upper() if sfi else None


_REGRAS_DA_PAGINA = (
    Regra.GRAVAME,
    Regra.CONDOMINIO_TRIBUTOS,
    Regra.FRACAO_IDEAL,
    Regra.MATRICULA_INDISPONIVEL,
)


def _achados(lido: _Texto, matricula: Achado) -> tuple[Achado, ...]:
    if not lido.detalhe:
        # Spec 8.4: o que o radar não reconhece fica `nao_verificado`, nunca um chute.
        return tuple(
            _achado(regra, ResultadoRegra.NAO_VERIFICADO, NOTA_NAO_DETALHE)
            for regra in _REGRAS_DA_PAGINA
        )
    return (
        _gravame(lido.frases),
        _condominio_tributos(lido),
        _fracao_ideal(lido.frases),
        matricula,
    )


def interpretar_pagina(texto: str, links: Sequence[Link], imagens: Sequence[str]) -> LeituraPagina:
    """Os dados dos links (edital, matrícula, leiloeiro, fotos) saem mesmo de página que não
    parece a de detalhe; as regras, não."""
    lido = _ler(texto, links)
    tem_pdf = any(_e_pdf_matricula(link) for link in links)
    tem_botao = any(_e_botao_matricula(link) for link in links)
    tem_link_matricula = tem_pdf or tem_botao
    if tem_pdf:
        matricula = _achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.PASSOU)
    elif tem_botao:
        matricula = _achado(
            Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.PASSOU, NOTA_BOTAO_MATRICULA
        )
    else:
        matricula = _achado(Regra.MATRICULA_INDISPONIVEL, ResultadoRegra.ACHOU, NOTA_SEM_MATRICULA)
    site_leiloeiro = next(
        (link.href for link in links if _texto_do_link(link) == "de seu lance"), None
    )
    fotos = tuple(dict.fromkeys(i for i in imagens if "/fotos/" in urlsplit(i).path))
    return LeituraPagina(
        achados=_achados(lido, matricula),
        codigo_edital=_codigo_edital(links, texto),
        tem_link_matricula=tem_link_matricula,
        site_leiloeiro=site_leiloeiro,
        fotos=fotos,
        pagina_de_detalhe=lido.detalhe,
    )
