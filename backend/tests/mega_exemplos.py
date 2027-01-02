"""Páginas inventadas no formato do Mega Leilões: nenhum lote, endereço ou CPF é real."""

from collections.abc import Sequence

CPF_INVENTADO = "111.222.333-96"
BASE = "https://www.megaleiloes.com.br"


def link(
    numero: int,
    categoria: str = "apartamentos",
    uf: str = "rs",
    cidade: str = "porto-alegre",
) -> str:
    return f"{BASE}/imoveis/{categoria}/{uf}/{cidade}/imovel-de-teste-{cidade}-{uf}-x{numero}"


def cartao(
    numero: int,
    *,
    categoria: str = "apartamentos",
    uf: str = "RS",
    cidade: str = "Porto Alegre",
    lance: str | None = "117.800,00",
    data: str = "12/01/2027 às 11:50",
    titulo: str = "Apartamento 38 m² (01 vaga) - Centro",
) -> str:
    endereco = link(numero, categoria, uf.lower(), cidade.lower().replace(" ", "-"))
    praca = (
        f"""<div class="instance active">
            <span class="card-first-instance-date"><b>Data:</b> {data}</span>
            <span class="card-instance-value">R$ {lance}</span></div>"""
        if lance is not None
        else ""
    )
    return f"""<div class="col-sm-6 col-md-4 col-lg-3" data-key="{numero}">
<div class="card open">
  <a class="card-image lazyload" href="{endereco}?utm_source=megaleiloes&utm_term=X{numero}"></a>
  <div class="card-content"><div class="wrap">
    <a class="card-title" href="{endereco}?utm_source=megaleiloes">{titulo}</a>
    <div class="card-number pull-left">X{numero}</div>
    <a class="card-locality" href="{BASE}/{uf}/x" title="{cidade}, {uf}">{cidade}, {uf}</a></div>
    <div class="card-instance-info"><div class="card-status">Aberto para lances</div>{praca}</div>
  </div>
</div>
</div>"""


def pagina_lista(
    cartoes: Sequence[str], *, total: int | None = None, pagina: int = 1, paginas: int = 1
) -> str:
    total = len(cartoes) if total is None else total
    if not cartoes:
        miolo = '<div class="empty"><h1>No momento não temos leilões ativos.</h1></div>'
    else:
        miolo = (
            f'<div class="summary">Exibindo <b>1 - {len(cartoes)}</b> de <b>{total}</b> itens. '
            f"Página <b>{pagina}</b> de <b>{paginas}</b>.</div>" + "".join(cartoes)
        )
    return f'<html><body><div class="cards-container">{miolo}</div></body></html>'


QUITA_OS_DOIS = (
    "b. OS DÉBITOS DE IPTU E CONDOMÍNIO SERÃO QUITADOS PELO VENDEDOR ATÉ A DATA DO LEILÃO."
)
QUITA_IPTU = "b. OS DÉBITOS IPTU SERÃO QUITADOS PELO VENDEDOR ATÉ A DATA DO LEILÃO."
PAGAMENTO = (
    "<b>Casas e Apartamentos:</b><br>À vista ou Financiamento em até 420 meses; *<br>"
    "*Imóveis a partir de R$ 90.000,00 com financiamento de R$ 60.000,00. Consulte taxa vigente."
)


def pagina_lote(
    numero: int = 1,
    *,
    titulo: str = "Apartamento 38 m² (01 vaga) - Centro - Porto Alegre - RS",
    local: str = "Rua Exemplo, 10, Centro, Porto Alegre, RS",
    ocupacao: str | None = "DESOCUPADO",
    valor_alvo: str | None = "147.250,00",
    avaliacao: str | None = "155.000,00",
    lance: str = "117.800,00",
    data: str = "12/01/2027 às 11:50",
    clausulas: Sequence[str] = (QUITA_OS_DOIS,),
    condominio: str = "0,00",
    pagamento: str = PAGAMENTO,
    vagas: int | None = 1,
    areas: str = "38,17 m² de área privativa, 3,8 m² de área comum",
) -> str:
    alvo = f"Valor alvo: R$ {valor_alvo}<br>" if valor_alvo is not None else ""
    letra_a = f"a. {ocupacao}<br />" if ocupacao is not None else ""
    bloco_avaliacao = (
        f"""<div class="rating-value item"><div class="header">Valor de Avaliação</div>
        <div class="value">R$ {avaliacao} ( por extenso ) .</div></div>"""
        if avaliacao is not None
        else ""
    )
    bloco_vagas = f"<span><b>Vagas</b><br>{vagas}</span>" if vagas is not None else ""
    ocupacao_no_texto = f"Padrão, {ocupacao}." if ocupacao is not None else "Padrão."
    return f"""<html><body>
<h1 class="section-header"> {titulo} </h1>
<select><option>Lote 1</option></select>
{bloco_vagas}
<div class="locality item"><div class="header">Localização</div>
<div class="value"> {local} </div></div>
{bloco_avaliacao}
<div class="tab-content"><div id="tab-description" class="tab-pane active"><div class="content">
 IMOVEL DE TESTE, {ocupacao_no_texto} Área(s): {areas}. Matrícula(s): 1.234. Cartório: 1 CRI DE
 TESTE. Inscrição da Prefeitura: 205015/Contribuinte: {CPF_INVENTADO}.<br /><br />
{alvo}Dossie: 02.00000<br>{letra_a}
{"<br />".join(clausulas)}<br />
<br>Valor do condomínio: R$ {condominio}<br>Valor do IPTU: R$ 332,64<br>
VENDA CONDICIONAL (valor de venda sob aprovação do vendedor).<br>
Para imóveis DESOCUPADOS, as visitas deverão ser previamente agendadas.</div></div>
<div id="tab-payment-condition" class="tab-pane"><div class="payment-condition">{pagamento}</div>
</div>
<div id="tab-contract" class="tab-pane"><div class="content">EDITAL. IMÓVEL OCUPADO.</div></div>
</div>
<a href="https://cdn1.megaleiloes.com.br/batches/{numero}/megaleiloes_matricula_X{numero}.pdf">
Matrícula</a>
<div class="summary-info"><div class="instance first active passed">
<span class="card-first-instance-date">Data: {data}</span>
<span class="card-instance-value">R$ {lance}</span></div></div>
<div class="card open"><span class="card-first-instance-date">Data: 01/02/2027 às 10:00</span>
<span class="card-instance-value">R$ 9.999,00</span></div>
</body></html>"""
