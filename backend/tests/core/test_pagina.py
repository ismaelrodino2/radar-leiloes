import pytest

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.pagina import LeituraPagina, Link, interpretar_pagina
from radar.core.regras import Regra
from tests.paginas import (
    CONDOMINIO_10,
    LINKS_SFI,
    LINKS_VENDA_ONLINE,
    PAGINA_CONDOMINIO_SEM_LIMITE,
    PAGINA_GRAVAME_COMPRADOR,
    PAGINA_INDISPONIVEL,
    PAGINA_LIMITE_10,
    PAGINA_SEM_ONUS,
    PAGINA_TRECHO_ESTRANHO,
    TRIBUTOS_10,
    pagina_com_despesas,
)

FOTO = "https://venda-imoveis.caixa.gov.br/fotos/F100000000000121.jpg"


def _achado(leitura: LeituraPagina, regra: Regra) -> Achado:
    return next(a for a in leitura.achados if a.regra == regra)


def _resultado(texto: str, regra: Regra, links: tuple[Link, ...] = LINKS_SFI) -> ResultadoRegra:
    return _achado(interpretar_pagina(texto, links, []), regra).resultado


def _pagina(trecho: str) -> str:
    """O trecho dentro de uma página de detalhe: fora dela, nenhuma regra é lida (R18)."""
    return pagina_com_despesas(trecho)


def test_sem_mencao_a_gravame_passa_com_nota() -> None:
    a = _achado(interpretar_pagina(PAGINA_SEM_ONUS, LINKS_SFI, []), Regra.GRAVAME)
    assert a.resultado == ResultadoRegra.PASSOU
    assert a.nota == "a página não menciona; confira a matrícula"


@pytest.mark.parametrize(
    "frase",
    [
        "Não há gravame averbado.",
        "Sem penhora averbada na matrícula.",
        "Não consta registro de indisponibilidade.",
        "Não há gravame, penhora ou indisponibilidade averbada.",
        "Inexiste qualquer ônus de penhora sobre o imóvel.",
    ],
)
def test_negacao_nunca_e_red_flag_mas_nao_e_interpretada(frase: str) -> None:
    # Spec 8.4: "não há gravame" não é red flag. O radar não interpreta negação: vira
    # `nao_verificado`, nunca `passou`.
    a = _achado(interpretar_pagina(_pagina(frase), LINKS_SFI, []), Regra.GRAVAME)
    assert a.resultado == ResultadoRegra.NAO_VERIFICADO
    assert a.nota == "a página cita ônus; confira a matrícula"


@pytest.mark.parametrize(
    "texto",
    [
        "Não há gravame averbado.\nA regularização cabe ao adquirente.",
        "Não há gravame averbado, regularização por conta do comprador.",
        "Imóvel vendido sem baixa da penhora, regularização por conta do comprador.",
        "Venda sem cancelamento do gravame averbado; regularização a cargo do adquirente.",
        "Não há gravame; há penhora averbada, regularização por conta do comprador.",
        "Sem penhora averbada, mas com indisponibilidade por conta do comprador.",
        "Não há registro de penhora, mas o comprador arcará com a baixa.",
        "Não há registro da penhora na matrícula, que segue pendente de baixa pelo adquirente.",
    ],
)
def test_mencao_a_onus_nunca_passa(texto: str) -> None:
    assert _resultado(_pagina(texto), Regra.GRAVAME) in (
        ResultadoRegra.ACHOU,
        ResultadoRegra.NAO_VERIFICADO,
    )


@pytest.mark.parametrize(
    "frase",
    [
        "Imóvel com hipoteca registrada.",
        "Há usufruto vitalício averbado.",
        "Existem ônus na matrícula.",
    ],
)
def test_outros_onus_tambem_ficam_nao_verificados(frase: str) -> None:
    assert _resultado(_pagina(frase), Regra.GRAVAME) == ResultadoRegra.NAO_VERIFICADO


@pytest.mark.parametrize(
    "frase",
    [
        "Hipotecas e penhoras a regularizar pelo comprador.",
        "Imóvel com gravames averbados.",
        "Existem penhoras na matrícula.",
        "Constam hipotecas registradas.",
        "Indisponibilidades averbadas.",
        "Imóvel hipotecado ao banco.",
        "Imóvel penhorado em execução.",
        "Usufrutuário reside no imóvel.",
        "Imóvel com alienação fiduciária.",
        "Há arresto e sequestro registrados.",
        "Imóvel com pen\u00adhora averbada.",  # hífen invisível no meio da palavra
        "Imóvel com gra\u200bvame averbado.",  # caractere de largura zero
        "Imóvel gravado.",
        "Unidade gravada com restrição registrada.",
    ],
)
def test_plurais_flexoes_e_caracteres_invisiveis_nao_escapam(frase: str) -> None:
    assert _resultado(_pagina(frase), Regra.GRAVAME) != ResultadoRegra.PASSOU


@pytest.mark.parametrize(
    "frase",
    [
        "Consta bloqueio judicial na matrícula.",
        "Imóvel bloqueado por ordem judicial.",
        "Há bloqueios registrados.",
    ],
)
def test_bloqueio_judicial_nunca_passa(frase: str) -> None:
    assert _resultado(_pagina(frase), Regra.GRAVAME) == ResultadoRegra.NAO_VERIFICADO


def test_gravame_por_conta_do_comprador() -> None:
    assert _resultado(PAGINA_GRAVAME_COMPRADOR, Regra.GRAVAME) == ResultadoRegra.ACHOU


@pytest.mark.parametrize(
    "frase",
    [
        "Imóvel com penhora averbada, regularização por conta do comprador.",
        "Indisponibilidade averbada; a regularização fica sob responsabilidade do arrematante.",
    ],
)
def test_gravame_com_a_marca_na_mesma_frase(frase: str) -> None:
    assert _resultado(_pagina(frase), Regra.GRAVAME) == ResultadoRegra.ACHOU


def test_sem_nao_longe_do_termo_nao_nega() -> None:
    frase = "Vendido sem garantia, com penhora averbada, regularização por conta do comprador."
    assert _resultado(_pagina(frase), Regra.GRAVAME) == ResultadoRegra.ACHOU


def test_trecho_que_o_parser_nao_reconhece() -> None:
    assert _resultado(PAGINA_TRECHO_ESTRANHO, Regra.GRAVAME) == ResultadoRegra.NAO_VERIFICADO


def test_frase_de_despesas_logo_depois_do_gravame_nao_vira_marca() -> None:
    texto = "Há gravame registrado na matrícula.\nCondomínio: dívidas a cargo do comprador."
    assert _resultado(_pagina(texto), Regra.GRAVAME) == ResultadoRegra.NAO_VERIFICADO


def test_condominio() -> None:
    assert _resultado(PAGINA_CONDOMINIO_SEM_LIMITE, Regra.CONDOMINIO_TRIBUTOS) == (
        ResultadoRegra.ACHOU
    )
    assert _resultado(PAGINA_LIMITE_10, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.PASSOU
    assert _resultado(_pagina("Imóvel residencial."), Regra.CONDOMINIO_TRIBUTOS) == (
        ResultadoRegra.NAO_VERIFICADO
    )


def test_condominio_e_tributos_em_linhas_separadas() -> None:
    assert _resultado(PAGINA_SEM_ONUS, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.PASSOU


def test_so_um_dos_assuntos_com_limite_nao_basta() -> None:
    texto = "Condomínio: dívidas a cargo do comprador só até o limite de 10% da avaliação."
    assert _resultado(_pagina(texto), Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


def test_tributos_sem_limite_e_red_flag_mesmo_com_condominio_limitado() -> None:
    texto = (
        "Condomínio: dívidas a cargo do comprador só até o limite de 10% da avaliação.\n"
        "Tributos: todos os débitos a cargo do comprador."
    )
    assert _resultado(_pagina(texto), Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.ACHOU


def test_despesa_citada_sem_padrao_conhecido() -> None:
    texto = "Condomínio: consulte a administradora.\nTributos: consulte a prefeitura."
    assert _resultado(_pagina(texto), Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


@pytest.mark.parametrize(
    "texto",
    [
        # Um só limite numa frase com os dois assuntos: não dá para saber a qual se refere.
        "Condomínio por conta do comprador e tributos até o limite de 10% da avaliação.",
        # 10% no sentido contrário: o comprador paga também o que passa do limite.
        "Condomínio: por conta do comprador, inclusive o que exceder 10% da avaliação.\n"
        "Tributos: por conta do comprador, inclusive o que exceder 10% da avaliação.",
        "Condomínio: por conta do comprador acima do limite de 10% da avaliação.\n"
        "Tributos: por conta do comprador acima do limite de 10% da avaliação.",
    ],
)
def test_limite_ambiguo_ou_invertido_nao_passa(texto: str) -> None:
    assert _resultado(_pagina(texto), Regra.CONDOMINIO_TRIBUTOS) != ResultadoRegra.PASSOU


def _ambos(regra: str) -> str:
    # Dentro da seção de despesas, para a regra testar a frase e não só a falta do título.
    return pagina_com_despesas(f"Condomínio: {regra}\nTributos: {regra}")


@pytest.mark.parametrize(
    "regra",
    [
        "a cargo do comprador, sem limite de 10% da avaliação.",
        "a cargo do comprador, mesmo que ultrapasse o limite de 10% da avaliação.",
        "a cargo do comprador, independentemente do limite de 10% da avaliação.",
        "não se aplica o limite de 10% da avaliação.",
    ],
)
def test_limite_negado_ou_invertido_nao_passa(regra: str) -> None:
    assert _resultado(_ambos(regra), Regra.CONDOMINIO_TRIBUTOS) != ResultadoRegra.PASSOU


@pytest.mark.parametrize(
    "regra",
    [
        "até o limite de 10% da avaliação; acima disso, também por conta do comprador.",
        "até o limite de 10% da avaliação - o restante também é do comprador.",
    ],
)
def test_observacao_depois_do_limite_cancela_a_aprovacao(regra: str) -> None:
    assert _resultado(_ambos(regra), Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


@pytest.mark.parametrize(
    "regra",
    [
        "por conta do comprador a partir do limite de 10% da avaliação.",
        "por conta do comprador depois de atingido o limite de 10% da avaliação.",
        "por conta do comprador, desconsiderado o limite de 10% da avaliação.",
        "por conta do comprador fora do limite de 10% da avaliação.",
        "por conta do comprador quando maior que o limite de 10% da avaliação.",
        "por conta do comprador, exceto quanto ao limite de 10% da avaliação.",
        "até o limite de 10% da avaliação, ficando o saldo por conta do comprador.",
        "todo o excesso a cargo do comprador.",
        "por conta do comprador até 10% da avaliação ou mais.",
        # A observação na frase seguinte também desmente o limite.
        "a cargo do comprador, limitadas a 10% da avaliação. Acima disso, por conta do comprador.",
        "a cargo dos compradores, limitadas a 10% da avaliação. O restante cabe aos compradores.",
        "a cargo do comprador, limitadas a 10% da avaliação. O saldo também.",
        "a cargo do comprador, limitadas a 10% da avaliação. Pode ser mais.",
    ],
)
def test_so_o_modelo_conhecido_do_limite_passa(regra: str) -> None:
    assert _resultado(_ambos(regra), Regra.CONDOMINIO_TRIBUTOS) != ResultadoRegra.PASSOU


def test_os_dois_assuntos_sem_limite_na_mesma_frase() -> None:
    texto = "Condomínio e tributos: tudo por conta do comprador."
    assert _resultado(_pagina(texto), Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.ACHOU


def test_nome_do_predio_com_condominio_nao_e_mencao_a_despesa() -> None:
    titulo = PAGINA_LIMITE_10.replace("RESIDENCIAL EXEMPLO", "CONDOMINIO RESIDENCIAL EXEMPLO")
    assert _resultado(titulo, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.PASSOU


@pytest.mark.parametrize(
    "frase",
    [
        "Venda da fração ideal de 50% do imóvel.",
        "Venda da nua propriedade.",
        "Venda de direitos sobre o imóvel.",
    ],
)
def test_fracao_ideal(frase: str) -> None:
    assert _resultado(_pagina(frase), Regra.FRACAO_IDEAL) == ResultadoRegra.ACHOU


def test_imovel_inteiro_passa_na_fracao_ideal() -> None:
    assert _resultado(PAGINA_SEM_ONUS, Regra.FRACAO_IDEAL) == ResultadoRegra.PASSOU


def test_links() -> None:
    leitura = interpretar_pagina(PAGINA_SEM_ONUS, LINKS_SFI, [FOTO])
    assert _achado(leitura, Regra.MATRICULA_INDISPONIVEL).nota is None
    assert leitura.codigo_edital == "EL00000000CPAEX"
    assert leitura.tem_link_matricula
    assert leitura.site_leiloeiro == "https://leiloeiro-exemplo.com.br/lote/1"
    assert leitura.fotos == (FOTO,)


def test_sem_link_da_matricula() -> None:
    sem = tuple(link for link in LINKS_SFI if "/matricula/" not in link.href)
    leitura = interpretar_pagina(PAGINA_SEM_ONUS, sem, [])
    assert not leitura.tem_link_matricula
    assert _achado(leitura, Regra.MATRICULA_INDISPONIVEL).resultado == ResultadoRegra.ACHOU


def test_botao_da_matricula_por_javascript_conta_como_link() -> None:
    leitura = interpretar_pagina(PAGINA_SEM_ONUS, LINKS_VENDA_ONLINE, [])
    assert leitura.tem_link_matricula
    a = _achado(leitura, Regra.MATRICULA_INDISPONIVEL)
    assert a.resultado == ResultadoRegra.PASSOU
    assert a.nota == "a página oferece o botão; o PDF é conferido no download"
    assert leitura.codigo_edital is None and leitura.site_leiloeiro is None


def test_codigo_edital_ignora_matricula_e_sai_em_maiusculas() -> None:
    links = [
        Link(
            "Matrícula", "https://venda-imoveis.caixa.gov.br/editais/matricula/RS/0000000000001.pdf"
        ),
        Link("Edital", "https://venda-imoveis.caixa.gov.br/editais/el00000000cpaex.pdf"),
    ]
    assert interpretar_pagina("", links, []).codigo_edital == "EL00000000CPAEX"


BOTAO_EDITAL = Link(
    "Baixar edital e anexos",
    "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1#",
)


def test_codigo_edital_do_texto_no_leilao_sfi() -> None:
    # O botão do edital abre por JavaScript (href com "#"); o código vem da linha "Edital:".
    texto = "Leilão SFI\nEdital:\xa00007/0326 - CPA/EX\nNúmero do item: 1\n"
    assert interpretar_pagina(texto, [BOTAO_EDITAL], []).codigo_edital == "EL00070326CPAEX"


def test_codigo_edital_do_texto_nao_vale_fora_do_leilao_sfi() -> None:
    # Na licitação aberta o endereço segue outra regra: o radar não chuta.
    texto = "Licitação Aberta\nEdital: 0007/0326 - CPVE/EX\n"
    assert interpretar_pagina(texto, [BOTAO_EDITAL], []).codigo_edital is None


def test_codigo_edital_do_link_vale_mais_que_o_do_texto() -> None:
    texto = "Leilão SFI\nEdital: 0007/0326 - CPA/EX\n"
    links = [Link("Edital", "https://venda-imoveis.caixa.gov.br/editais/EL00000000CPAEX.PDF")]
    assert interpretar_pagina(texto, links, []).codigo_edital == "EL00000000CPAEX"


def test_codigo_edital_no_javascript_do_botao() -> None:
    botao = Link(
        BOTAO_EDITAL.texto,
        BOTAO_EDITAL.href,
        onclick="abrirDocumento('/editais/EL00070326CPVEEX.PDF')",
    )
    texto = "Licitação Aberta\nEdital: 0007/0326 - CPVE/EX\n"
    assert interpretar_pagina(texto, [botao], []).codigo_edital == "EL00070326CPVEEX"


def test_fotos_sem_repeticao_e_so_da_pasta_de_fotos() -> None:
    outra = "https://venda-imoveis.caixa.gov.br/fotos/F100000000000122.jpg"
    imagens = [
        "https://venda-imoveis.caixa.gov.br/sistema/images/loading.gif",
        FOTO,
        outra,
        FOTO,
    ]
    assert interpretar_pagina("", [], imagens).fotos == (FOTO, outra)


def test_achados_vem_da_pagina_e_ocupado_nao_e_avaliado() -> None:
    leitura = interpretar_pagina(PAGINA_SEM_ONUS, LINKS_SFI, [])
    assert {a.regra for a in leitura.achados} == {
        Regra.GRAVAME,
        Regra.CONDOMINIO_TRIBUTOS,
        Regra.FRACAO_IDEAL,
        Regra.MATRICULA_INDISPONIVEL,
    }
    assert all(a.fonte == Fonte.PAGINA for a in leitura.achados)


def test_nao_verificado_traz_nota() -> None:
    a = _achado(interpretar_pagina(PAGINA_TRECHO_ESTRANHO, LINKS_SFI, []), Regra.GRAVAME)
    assert a.nota


# R14: a seção de despesas inteira precisa ser o modelo conhecido.
_SONDAS = [
    "Esse limite não se aplica.",
    "Limite revogado.",
    "Integralmente.",
    "Na prática, paga tudo.",
]


@pytest.mark.parametrize("sonda", _SONDAS)
@pytest.mark.parametrize(
    "secao",
    [
        "{sonda}\n{condominio}\n{tributos}",  # antes
        "{condominio}\n{sonda}\n{tributos}",  # entre
        "{condominio}\n{tributos}\n{sonda}",  # depois
        "{condominio} {sonda}\n{tributos}",  # na mesma linha, logo depois do condomínio
        "{condominio}\n{tributos} {sonda}",  # na mesma linha, logo depois dos tributos
    ],
)
def test_frase_a_mais_na_secao_de_despesas_nao_passa(secao: str, sonda: str) -> None:
    despesas = secao.format(sonda=sonda, condominio=CONDOMINIO_10, tributos=TRIBUTOS_10)
    texto = pagina_com_despesas(despesas)
    assert _resultado(texto, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


@pytest.mark.parametrize("sonda", _SONDAS)
def test_sonda_depois_do_modelo_de_cada_assunto(sonda: str) -> None:
    regra = f"a cargo do comprador, limitadas a 10% da avaliação. {sonda}"
    assert _resultado(_ambos(regra), Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


def test_modelo_sem_o_titulo_da_secao_nao_passa() -> None:
    texto = f"{CONDOMINIO_10}\n{TRIBUTOS_10}"
    assert _resultado(texto, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


def test_assunto_citado_fora_da_secao_nao_passa() -> None:
    # A seção acaba no link seguinte; o modelo dos tributos fica de fora dela.
    texto = pagina_com_despesas(CONDOMINIO_10).replace(
        "Galeria de fotos", f"Galeria de fotos\n{TRIBUTOS_10}"
    )
    assert _resultado(texto, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


def test_frase_de_onus_que_fala_do_limite_cancela_a_secao() -> None:
    texto = pagina_com_despesas(
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\nHá penhora averbada e esse limite não se aplica."
    )
    assert _resultado(texto, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


def test_onus_e_regularizacao_na_secao_nao_cancelam_o_limite() -> None:
    # Como na página real: a nota do ônus fica no fim da lista de despesas.
    assert _resultado(PAGINA_GRAVAME_COMPRADOR, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.PASSOU


def test_sem_o_link_que_fecha_a_secao_o_resto_da_pagina_entra_nela() -> None:
    assert _resultado(PAGINA_SEM_ONUS, Regra.CONDOMINIO_TRIBUTOS, links=()) == (
        ResultadoRegra.NAO_VERIFICADO
    )


# R15: cada folga da seção é um modelo inteiro (lista de permissão), sem texto livre.
_B = "\u00a0"
_C = CONDOMINIO_10.removeprefix(_B)
_NOTA = f"{_B}Imóvel com penhora averbada na matrícula."


@pytest.mark.parametrize(
    "despesas",
    [
        # Prefixo antes do condomínio: só o modelo de campanha, separado por " - ".
        f"{_B}Dívidas ficam com quem compra - {_C}\n{TRIBUTOS_10}",
        f"{_B}Quem compra quita o total - {_C}\n{TRIBUTOS_10}",
        f"{_B}Responsabilidade ilimitada - {_C}\n{TRIBUTOS_10}",
        f"{_B}Cobrança de 100% - {_C}\n{TRIBUTOS_10}",
        f"{_B}Independentemente do valor - {_C}\n{TRIBUTOS_10}",
        f"{_B}Qualquer valor fica com quem compra - {_C}\n{TRIBUTOS_10}",
        f"{_B}Oferta de exemplo; dívidas ficam com quem compra; {_C}\n{TRIBUTOS_10}",
        f"{_B}Imóvel participante da Campanha Exemplo; {_C}\n{TRIBUTOS_10}",
        f"{_B}Imóvel participante da campanha sem limite - {_C}\n{TRIBUTOS_10}",
        f"{_C.split('. ')[0]} - quem compra quita o total.\n{TRIBUTOS_10}",
        # Nota de ônus: só o modelo "imóvel com <ônus> averbado/registrado na matrícula", no fim.
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n"
        f"{_B}Penhora averbada, e as dívidas ficam com quem compra.",
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n{_B}Ônus de quem compra.",
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n{_B}Ônus condominial fica com quem compra.",
        f"{_NOTA}\n{CONDOMINIO_10}\n{TRIBUTOS_10}",
        f"{CONDOMINIO_10}\n{_NOTA}\n{TRIBUTOS_10}",
        # Regularização: só o modelo exato, e só logo depois da nota.
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n{_B}Imóvel gravado.\n"
        f"{_B}Regularização dos débitos por conta do arrematante.",
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n{_NOTA}\n"
        f"{_B}Regularização dos débitos por conta do arrematante.",
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n{_NOTA}\n{_B}Regularização integral cabe ao comprador.",
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n{_NOTA}\n"
        f"{_B}A regularização jamais por conta do comprador.",
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n{_B}Regularização a cargo do comprador.",
        # A seção só fecha no link conhecido; título com ":" não fecha.
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\nEsse limite não se aplica nos casos abaixo:\n"
        f"{_B}Imóvel ocupado.",
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\nObservação:\nEsse limite não se aplica.",
    ],
)
def test_folgas_da_secao_sao_modelos_inteiros(despesas: str) -> None:
    texto = pagina_com_despesas(despesas)
    assert _resultado(texto, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


def test_link_que_nao_e_o_fecho_conhecido_nao_fecha_a_secao() -> None:
    links = (*LINKS_SFI, Link("Veja quando o limite não vale", "javascript:limite();"))
    texto = pagina_com_despesas(
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n{_B}Veja quando o limite não vale"
    )
    assert _resultado(texto, Regra.CONDOMINIO_TRIBUTOS, links) == ResultadoRegra.NAO_VERIFICADO


def test_assunto_citado_fora_da_secao_sem_contexto_de_despesa_nao_passa() -> None:
    texto = PAGINA_SEM_ONUS.replace("Descrição:", "Descrição:\nCondomínio pago pelo comprador.")
    assert _resultado(texto, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.NAO_VERIFICADO


def test_nota_de_onus_e_regularizacao_no_fim_da_secao_passam() -> None:
    texto = pagina_com_despesas(
        f"{CONDOMINIO_10}\n{TRIBUTOS_10}\n{_NOTA}\n{_B}Regularização por conta do arrematante."
    )
    assert _resultado(texto, Regra.CONDOMINIO_TRIBUTOS) == ResultadoRegra.PASSOU
    assert _resultado(texto, Regra.GRAVAME) == ResultadoRegra.ACHOU


# R18: página que carregou mas não parece a de detalhe (aviso de "não disponível", página de
# erro, texto vazio porque o conteúdo ainda não tinha sido desenhado) não é lida como imóvel.
NOTA_NAO_DETALHE = "a página lida não parece a de detalhe do imóvel"
TODAS_AS_REGRAS_DA_PAGINA = {
    Regra.GRAVAME,
    Regra.CONDOMINIO_TRIBUTOS,
    Regra.FRACAO_IDEAL,
    Regra.MATRICULA_INDISPONIVEL,
}


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "  \n\t \n",
        PAGINA_INDISPONIVEL,
        # Sem a linha do número do imóvel ou sem o título da seção de despesas.
        PAGINA_SEM_ONUS.replace("Número do imóvel: 100000000001-0\n", ""),
        PAGINA_SEM_ONUS.replace("COMO FICAM AS DESPESAS:\n", ""),
    ],
)
@pytest.mark.parametrize("links", [(), LINKS_SFI])
def test_pagina_que_nao_e_de_detalhe_fica_toda_nao_verificada(
    texto: str, links: tuple[Link, ...]
) -> None:
    leitura = interpretar_pagina(texto, links, [])
    assert not leitura.pagina_de_detalhe
    assert {a.regra for a in leitura.achados} == TODAS_AS_REGRAS_DA_PAGINA
    assert all(a.resultado is ResultadoRegra.NAO_VERIFICADO for a in leitura.achados)
    assert all(a.nota == NOTA_NAO_DETALHE for a in leitura.achados)
    assert all(a.fonte is Fonte.PAGINA for a in leitura.achados)


@pytest.mark.parametrize(
    "texto",
    [
        PAGINA_SEM_ONUS,
        PAGINA_LIMITE_10,
        PAGINA_GRAVAME_COMPRADOR,
        PAGINA_CONDOMINIO_SEM_LIMITE,
        PAGINA_TRECHO_ESTRANHO,
    ],
)
def test_paginas_de_detalhe_escritas_a_mao_sao_reconhecidas(texto: str) -> None:
    leitura = interpretar_pagina(texto, LINKS_SFI, [])
    assert leitura.pagina_de_detalhe
    assert all(a.nota != NOTA_NAO_DETALHE for a in leitura.achados)
