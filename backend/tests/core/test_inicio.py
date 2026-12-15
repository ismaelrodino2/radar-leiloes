from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from radar.core.avaliado import ImovelAvaliado
from radar.core.estado import EstadoImovel
from radar.core.funil import ResultadoEtapa1
from radar.core.historico import QuedaPreco
from radar.core.inicio import (
    MarcasAbertura,
    Novidade,
    TipoNovidade,
    melhores,
    novidades,
    oportunidades_novas,
    registrar_abertura,
)
from radar.core.localizacao import AvaliacaoLocalizacao, PrecisaoEndereco
from tests.fabricas import avaliado

AGORA = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)
HORA = timedelta(hours=1)
DIA = timedelta(hours=24)


def queda(a: ImovelAvaliado, antes: str, quando: datetime) -> QuedaPreco:
    return QuedaPreco(imovel=a.resultado.imovel, preco_antes=Decimal(antes), quando=quando)


def com(
    a: ImovelAvaliado,
    *,
    sobra: str | None = None,
    nota: int | None = None,
    fraca: bool = False,
    so_pela_folga: bool = False,
    desconto: str | None = None,
    estado: EstadoImovel = EstadoImovel.VERIFICADO,
) -> ImovelAvaliado:
    r: ResultadoEtapa1 = a.resultado
    if sobra is not None:
        r = replace(r, sobra=Decimal(sobra))
    if desconto is not None:
        r = replace(r, imovel=replace(r.imovel, desconto=Decimal(desconto)))
    if nota is not None or fraca:
        r = replace(
            r,
            localizacao=AvaliacaoLocalizacao(PrecisaoEndereco.NUMERO, nota, (), False, fraca),
        )
    r = replace(r, so_pela_folga=so_pela_folga)
    return replace(a, resultado=r, estado=estado)


def numeros(lista: list[ImovelAvaliado]) -> list[str]:
    return [a.resultado.imovel.numero for a in lista]


def test_novo_vence_voltou_e_caiu() -> None:
    a = avaliado(numero="1")
    q = queda(a, "200000", AGORA)
    assert novidades([a], {"1"}, {"1"}, [q])["1"] == Novidade(TipoNovidade.NOVO, None)


def test_voltou_vence_caiu() -> None:
    a = avaliado(numero="1")
    q = queda(a, "200000", AGORA)
    assert novidades([a], set(), {"1"}, [q])["1"] == Novidade(TipoNovidade.VOLTOU, None)


def test_caiu_traz_o_percentual_contra_o_primeiro_preco_da_janela() -> None:
    a = avaliado(numero="1", preco=Decimal("150000"))
    quedas = [
        queda(a, "200000", AGORA),
        queda(a, "160000", AGORA + HORA),
    ]
    assert novidades([a], set(), set(), quedas)["1"] == Novidade(
        TipoNovidade.CAIU, Decimal("25.00")
    )


def test_a_queda_mais_antiga_vale_mesmo_fora_de_ordem() -> None:
    a = avaliado(numero="1", preco=Decimal("150000"))
    quedas = [
        queda(a, "160000", AGORA + HORA),
        queda(a, "200000", AGORA),
    ]
    assert novidades([a], set(), set(), quedas)["1"].queda_percentual == Decimal("25.00")


def test_quem_voltou_a_subir_ate_o_preco_de_antes_nao_caiu() -> None:
    a = avaliado(numero="1", preco=Decimal("150000"))
    assert novidades([a], set(), set(), [queda(a, "150000", AGORA)]) == {}


def test_quem_nao_passa_na_etapa1_ou_saiu_nao_e_novidade() -> None:
    fora = avaliado(numero="1", passou=False)
    saiu = avaliado(numero="2", estado=EstadoImovel.SAIU_DA_LISTA)
    assert novidades([fora, saiu], {"1", "2"}, set(), []) == {}


def test_red_flag_pode_ser_novidade() -> None:
    a = avaliado(numero="1", estado=EstadoImovel.RED_FLAG)
    assert novidades([a], {"1"}, set(), [])["1"].tipo is TipoNovidade.NOVO


def test_melhores_so_verificado_ou_cabe_sem_folga_nem_localizacao_fraca() -> None:
    ok = com(avaliado(numero="ok"), estado=EstadoImovel.VERIFICADO)
    cabe = com(avaliado(numero="cabe"), estado=EstadoImovel.CABE_NO_CAIXA, sobra="1")
    red = com(avaliado(numero="red"), estado=EstadoImovel.RED_FLAG, sobra="999999")
    nao = com(avaliado(numero="nao"), estado=EstadoImovel.NAO_VERIFICADO, sobra="999999")
    folga = com(avaliado(numero="folga"), so_pela_folga=True, sobra="999999")
    fraca = com(avaliado(numero="fraca"), fraca=True, nota=-3, sobra="999999")
    saiu = com(avaliado(numero="saiu"), estado=EstadoImovel.SAIU_DA_LISTA, sobra="999999")
    fora = com(avaliado(numero="fora"), estado=EstadoImovel.FORA_DO_FUNIL, sobra="999999")
    ok = com(ok, sobra="10")
    todos = [red, nao, folga, fraca, saiu, fora, cabe, ok]
    assert numeros(melhores(todos)) == ["ok", "cabe"]


def test_melhores_pela_sobra_depois_nota_depois_desconto_depois_numero() -> None:
    sobra_alta = com(avaliado(numero="9"), sobra="500")
    nota_alta = com(avaliado(numero="8"), sobra="100", nota=2)
    nota_baixa = com(avaliado(numero="7"), sobra="100", nota=1)
    sem_nota = com(avaliado(numero="6"), sobra="100")
    desc_alto = com(avaliado(numero="5"), sobra="50", nota=0, desconto="30")
    desc_baixo = com(avaliado(numero="4"), sobra="50", nota=0, desconto="20")
    num_a = com(avaliado(numero="2"), sobra="40", desconto="10")
    num_b = com(avaliado(numero="1"), sobra="40", desconto="10")
    todos = [num_b, num_a, desc_baixo, desc_alto, sem_nota, nota_baixa, nota_alta, sobra_alta]
    assert numeros(melhores(todos)) == ["9", "8", "7"]
    assert numeros(melhores(todos, quantos=8)) == ["9", "8", "7", "6", "5", "4", "1", "2"]


def test_oportunidades_novas_sao_novidades_elegiveis_na_ordem_dos_melhores() -> None:
    a = com(avaliado(numero="1"), sobra="10")
    b = com(avaliado(numero="2"), sobra="20")
    c = com(avaliado(numero="3"), sobra="30")
    vermelha = com(avaliado(numero="4"), sobra="99", estado=EstadoImovel.RED_FLAG)
    nova = Novidade(TipoNovidade.NOVO, None)
    novas = {"1": nova, "2": nova, "4": nova}
    assert numeros(oportunidades_novas([a, b, c, vermelha], novas)) == ["2", "1"]


def marcas(
    ultima: datetime, marca: datetime, desde: datetime, ids: tuple[int, int, int | None]
) -> MarcasAbertura:
    ultima_id, marca_id, desde_id = ids
    return MarcasAbertura(ultima, marca, desde, ultima_id, marca_id, desde_id)


def test_primeira_abertura_cobre_24_horas() -> None:
    # Sem abertura anterior, não há marca de id: a janela é a de horário (24 h).
    esperado = marcas(AGORA, AGORA, AGORA - DIA, (10, 10, None))
    assert registrar_abertura(None, AGORA, historico_ate=10) == esperado


def test_abertura_antes_de_30_minutos_so_move_a_ultima() -> None:
    m = marcas(AGORA, AGORA, AGORA - DIA, (10, 10, None))
    depois = AGORA + timedelta(minutes=29)
    esperado = marcas(depois, AGORA, AGORA - DIA, (15, 10, None))
    assert registrar_abertura(m, depois, historico_ate=15) == esperado


def test_abertura_depois_de_30_minutos_vira_a_marca() -> None:
    m = marcas(AGORA, AGORA, AGORA - DIA, (12, 10, None))
    depois = AGORA + timedelta(minutes=30)
    # A janela nova começa no id da marca anterior, não no horário dela.
    esperado = marcas(depois, depois, AGORA, (20, 20, 10))
    assert registrar_abertura(m, depois, historico_ate=20) == esperado
