"""Lê as páginas do Mega Leilões: a lista de lotes de um vendedor e a página de cada lote.

O dado pessoal do antigo dono (CPF, CNPJ, "Contribuinte") sai aqui, antes de qualquer gravação.
Frase que o leitor não reconhece vira "não sei" (None ou falso), nunca um chute; lote sem
endereço ou sem avaliação levanta `LoteIncompleto` e fica de fora, contado.
"""

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from html.parser import HTMLParser
from urllib.parse import urlsplit

from radar.core.edital import FUSO
from radar.core.imovel import FonteImovel, Imovel, Modalidade
from radar.core.lote import DadosLote
from radar.core.texto import normalizar_texto

PREFIXO_NUMERO = "MEGA-"
HOST_MEGA = "www.megaleiloes.com.br"
HOST_ARQUIVOS = "cdn1.megaleiloes.com.br"
TERRENO = "Terreno"
SEM_BAIRRO = "não informado"
_CASAS_E_APARTAMENTOS = frozenset({"casas", "apartamentos"})
_TIPOS = {
    "casas": "Casa",
    "apartamentos": "Apartamento",
    "terrenos-e-lotes": TERRENO,
    "imoveis-comerciais": "Imóvel comercial",
    "imoveis-rurais": "Imóvel rural",
    "galpoes": "Galpão",
}
_SEM_FECHAMENTO = frozenset(
    {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "wbr"}
)
_QUEBRAM_LINHA = frozenset({"br", "p", "div", "li", "tr", "h1", "h2", "h3"})
_IGNORADOS = frozenset({"script", "style", "select"})

_DINHEIRO = r"R\$\s*([\d.]+,\d{2})"
_DATA = re.compile(r"(\d{2})/(\d{2})/(\d{4})\s+às\s+(\d{1,2}):(\d{2})")
_CONTRIBUINTE = re.compile(r"/?\s*Contribuinte\s*:[^\n]*", re.IGNORECASE)
_DOCUMENTO_PESSOAL = re.compile(
    r"(?:\bC(?:PF|NPJ)\b\s*:?\s*)?"
    r"(?<!\d)(?:\d{3}\.\d{3}\.\d{3}-\d{2}|\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}|\d{14}|\d{11})(?!\d)"
)


class PaginaDesconhecida(Exception):
    """A página não é a que se esperava (desafio, erro ou site que mudou)."""


class LoteIncompleto(Exception):
    """Falta na página do lote um dado sem o qual o imóvel não pode ser avaliado."""


@dataclass(frozen=True)
class ItemLista:
    """O que a lista já diz de um lote, sem abrir a página dele."""

    numero: str
    link: str
    categoria: str
    uf: str
    cidade: str
    lance: Decimal
    leilao_em: datetime | None

    @property
    def tipo(self) -> str:
        return _TIPOS.get(self.categoria, self.categoria.replace("-", " ").capitalize())


@dataclass(frozen=True)
class PaginaLista:
    itens: tuple[ItemLista, ...]
    total: int  # quantos lotes o site diz ter, somando todas as páginas
    paginas: int
    sem_lance: int = 0  # venda direta "consulte": sem preço, não dá para avaliar

    @property
    def lidos(self) -> int:
        return len(self.itens) + self.sem_lance


@dataclass
class _No:
    tag: str
    atributos: dict[str, str] = field(default_factory=dict)
    filhos: "list[_No | str]" = field(default_factory=list)

    @property
    def classes(self) -> list[str]:
        return self.atributos.get("class", "").split()

    def todos(self) -> "Iterator[_No]":
        yield self
        for filho in self.filhos:
            if isinstance(filho, _No):
                yield from filho.todos()

    def por_classe(self, *classes: str) -> "list[_No]":
        return [n for n in self.todos() if all(c in n.classes for c in classes)]

    def por_id(self, id_: str) -> "_No | None":
        return next((n for n in self.todos() if n.atributos.get("id") == id_), None)

    def _pedacos(self) -> Iterator[str]:
        if self.tag in _QUEBRAM_LINHA:
            yield "\n"
        for filho in self.filhos:
            if isinstance(filho, _No):
                yield from filho._pedacos()
            else:
                # A quebra de linha do HTML não quebra a linha na tela.
                yield re.sub(r"\s+", " ", filho)
        if self.tag in _QUEBRAM_LINHA:
            yield "\n"

    def texto(self) -> str:
        linhas = (" ".join(linha.split()) for linha in "".join(self._pedacos()).split("\n"))
        return "\n".join(linha for linha in linhas if linha)


class _Arvore(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.raiz = _No("raiz")
        self._abertos = [self.raiz]
        self._ignorando: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._ignorando is not None:
            return
        if tag in _IGNORADOS:
            self._ignorando = tag
            return
        no = _No(tag, {nome: valor or "" for nome, valor in attrs})
        self._abertos[-1].filhos.append(no)
        if tag not in _SEM_FECHAMENTO:
            self._abertos.append(no)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._ignorando is None and tag not in _IGNORADOS:
            no = _No(tag, {nome: valor or "" for nome, valor in attrs})
            self._abertos[-1].filhos.append(no)

    def handle_endtag(self, tag: str) -> None:
        if self._ignorando is not None:
            if tag == self._ignorando:
                self._ignorando = None
            return
        for posicao in range(len(self._abertos) - 1, 0, -1):
            if self._abertos[posicao].tag == tag:
                del self._abertos[posicao:]
                return

    def handle_data(self, data: str) -> None:
        if self._ignorando is None:
            self._abertos[-1].filhos.append(data)


def _arvore(html: str) -> _No:
    leitor = _Arvore()
    leitor.feed(html)
    leitor.close()
    return leitor.raiz


def _valor(texto: str) -> Decimal:
    return Decimal(texto.replace(".", "").replace(",", "."))


def _dinheiro(texto: str) -> Decimal | None:
    achado = re.search(_DINHEIRO, texto)
    return _valor(achado.group(1)) if achado else None


def _data(texto: str) -> datetime | None:
    achado = _DATA.search(texto)
    if achado is None:
        return None
    dia, mes, ano, hora, minuto = (int(g) for g in achado.groups())
    try:
        return datetime(ano, mes, dia, hora, minuto, tzinfo=FUSO)
    except ValueError:
        return None


def _texto_da_classe(no: _No, *classes: str) -> str:
    achados = no.por_classe(*classes)
    return achados[0].texto() if achados else ""


def _ler_cartao(cartao: _No) -> ItemLista | None:
    """O item de um cartão; None quando o lote não tem lance. Cartão irreconhecível levanta."""
    numero = re.fullmatch(r"X(\d{1,12})", _texto_da_classe(cartao, "card-number"))
    titulos = cartao.por_classe("card-title")
    partes = urlsplit(titulos[0].atributos.get("href", "")) if titulos else urlsplit("")
    caminho = partes.path.strip("/").split("/")
    local = re.fullmatch(r"(.+), ([A-Z]{2})", _texto_da_classe(cartao, "card-locality"))
    if (
        numero is None
        or local is None
        or partes.scheme != "https"
        or partes.hostname != HOST_MEGA
        or len(caminho) < 2
        or caminho[0] != "imoveis"
    ):
        raise PaginaDesconhecida("um lote da lista veio num formato que o radar não conhece")
    pracas = cartao.por_classe("instance", "active") or cartao.por_classe("instance")
    praca = pracas[0] if pracas else None
    lance = _dinheiro(_texto_da_classe(praca, "card-instance-value")) if praca else None
    if praca is None or not lance:
        return None
    return ItemLista(
        numero=f"{PREFIXO_NUMERO}{numero.group(1)}",
        link=f"https://{HOST_MEGA}{partes.path}",
        categoria=caminho[1],
        uf=local.group(2),
        cidade=local.group(1),
        lance=lance,
        leilao_em=_data(_texto_da_classe(praca, "card-first-instance-date")),
    )


def ler_lista(html: str) -> PaginaLista:
    """Uma página da lista. Nenhum lote só vale quando a própria página diz que não há."""
    raiz = _arvore(html)
    if not raiz.por_classe("cards-container"):
        raise PaginaDesconhecida("a página não é a lista de lotes")
    resumo = re.search(
        r"de ([\d.]+) ite(?:ns|m)\. Página \d+ de (\d+)", _texto_da_classe(raiz, "summary")
    )
    cartoes = [n for n in raiz.todos() if "data-key" in n.atributos]
    if resumo is None or not cartoes:
        if not cartoes and raiz.por_classe("empty"):
            return PaginaLista((), 0, 1)
        raise PaginaDesconhecida("a lista veio sem lotes e sem dizer que está vazia")
    itens = [_ler_cartao(c) for c in cartoes]
    com_lance = tuple(i for i in itens if i is not None)
    return PaginaLista(
        itens=com_lance,
        total=int(resumo.group(1).replace(".", "")),
        paginas=int(resumo.group(2)),
        sem_lance=len(itens) - len(com_lance),
    )


def _sem_dado_pessoal(texto: str) -> str:
    return _DOCUMENTO_PESSOAL.sub("[documento removido]", _CONTRIBUINTE.sub("", texto))


def _local(texto: str, item: ItemLista) -> tuple[str, str, str]:
    """(endereço no formato da Caixa, bairro, cidade): "Rua X, 10, Centro, Cidade, UF"."""
    partes = [p.strip() for p in texto.replace("\n", " ").split(",") if p.strip()]
    if (
        len(partes) == 3
        and partes[-1] == item.uf
        and normalizar_texto(partes[1]) == normalizar_texto(item.cidade)
    ):
        partes.insert(1, SEM_BAIRRO)
    if len(partes) < 4 or partes[-1] != item.uf:
        raise LoteIncompleto("a página não traz o endereço completo")
    *rua, bairro, cidade, _ = partes
    if len(rua) > 1 and rua[1].isdigit():
        rua[1] = f"N. {rua[1]}"  # é assim que o leitor de endereço acha o número
    return ", ".join(rua), bairro, cidade


def _ocupado(descricao: str) -> bool | None:
    ditos = {d.upper() for d in re.findall(r"\b(?:des)?ocupado\b", descricao, re.IGNORECASE)}
    return ditos == {"OCUPADO"} if len(ditos) == 1 else None


def _vendedor_quita(descricao: str, com_condominio: bool) -> bool:
    texto = normalizar_texto(descricao)
    quitados = " ".join(re.findall(r"debitos ([a-z ,/]+?) serao quitados pelo vendedor", texto))
    for linha in texto.splitlines() or [texto]:
        if "arrematante" in linha and re.search(r"\b(?:iptu|condominio|tributos)\b", linha):
            return False
    return "iptu" in quitados and ("condominio" in quitados or not com_condominio)


def _limites_do_financiamento(pagamento: str) -> tuple[Decimal, Decimal] | None:
    """(preço mínimo, mínimo a financiar) de casa e apartamento; None se a página não oferece."""
    oferta = re.search(r"casas e apartamentos\s*:([^*]*)", pagamento, re.IGNORECASE)
    limites = re.search(
        rf"a partir de {_DINHEIRO} com financiamento de {_DINHEIRO}", pagamento, re.IGNORECASE
    )
    if oferta is None or limites is None or "financiamento" not in oferta.group(1).lower():
        return None
    return _valor(limites.group(1)), _valor(limites.group(2))


def _numero_de(padrao: str, texto: str) -> Decimal | None:
    achado = re.search(padrao, texto, re.IGNORECASE)
    return _valor(achado.group(1)) if achado else None


def _link_da_matricula(raiz: _No) -> str | None:
    for no in raiz.todos():
        partes = urlsplit(no.atributos.get("href", ""))
        if (
            partes.scheme == "https"
            and partes.hostname == HOST_ARQUIVOS
            and "matricula" in partes.path.lower()
            and partes.path.lower().endswith(".pdf")
        ):
            return f"https://{HOST_ARQUIVOS}{partes.path}"
    return None


def ler_lote(html: str, item: ItemLista) -> Imovel:
    """O imóvel de um lote: o preço é o valor alvo (sem ele, o lance inicial)."""
    raiz = _arvore(html)
    aba = raiz.por_id("tab-description")
    titulo = next((n.texto().replace("\n", " ") for n in raiz.todos() if n.tag == "h1"), "")
    if aba is None or not titulo:
        raise PaginaDesconhecida("a página não é a de um lote")
    bruta = aba.texto()
    local = raiz.por_classe("locality", "item")
    endereco, bairro, cidade = _local(_texto_da_classe(local[0], "value") if local else "", item)
    avaliacoes = raiz.por_classe("rating-value", "item")
    avaliacao = _dinheiro(avaliacoes[0].texto()) if avaliacoes else None
    if not avaliacao:
        raise LoteIncompleto("a página não traz o valor de avaliação")

    alvo = _numero_de(rf"valor alvo\s*:\s*{_DINHEIRO}", bruta) or None
    preco = alvo or item.lance
    condominio = _numero_de(rf"valor do condom[ií]nio\s*:\s*{_DINHEIRO}", bruta)
    com_condominio = (
        item.categoria == "apartamentos"
        or "condominio" in normalizar_texto(f"{titulo} {bruta.splitlines()[0]}")
        or bool(condominio)
    )
    pagamento = raiz.por_id("tab-payment-condition")
    limites = (
        _limites_do_financiamento(pagamento.texto().replace("\n", " "))
        if pagamento is not None and item.categoria in _CASAS_E_APARTAMENTOS
        else None
    )
    aceita = limites is not None and preco >= limites[0]
    linhas = [normalizar_texto(linha) for linha in bruta.splitlines()]
    vagas = re.search(r"(\d+)\s*vaga", titulo, re.IGNORECASE)
    return Imovel(
        numero=item.numero,
        uf=item.uf,
        cidade=cidade,
        bairro=bairro,
        endereco=endereco,
        preco=preco,
        avaliacao=avaliacao,
        desconto=((avaliacao - preco) / avaliacao * 100).quantize(Decimal("0.01"), ROUND_HALF_UP),
        aceita_financiamento=aceita,
        descricao=_sem_dado_pessoal(f"{titulo}\n{bruta}"),
        modalidade=Modalidade.LEILAO_CONDICIONADO,
        link=item.link,
        fonte=FonteImovel.MEGA,
        lote=DadosLote(
            tipo=item.tipo,
            lance_inicial=item.lance,
            valor_alvo=alvo,
            leilao_em=item.leilao_em,
            ocupado=_ocupado(bruta),
            vendedor_quita_dividas=_vendedor_quita(bruta, com_condominio),
            financiamento_minimo=limites[1] if limites is not None and aceita else None,
            venda_condicional=any("venda condicional" in linha for linha in linhas),
            acao_judicial=any("acao judicial" in linha for linha in linhas),
            acao_por_conta_do_comprador=any(
                "acao judicial" in linha and "arrematante" in linha for linha in linhas
            ),
            area_privativa=_numero_de(r"([\d.]+(?:,\d+)?) m² de área privativa", bruta),
            vagas=int(vagas.group(1)) if vagas else None,
            link_matricula=_link_da_matricula(raiz),
        ),
    )
