from dataclasses import replace
from decimal import Decimal
from typing import Any

from radar.core.avaliado import ImovelAvaliado
from radar.core.estado import EstadoImovel
from radar.core.funil import Motivo, MotivoReprovacao
from radar.core.ordem import OrdemImoveis, chave_de_ordem, falta_caixa, quase_passou
from tests.fabricas import avaliado


def _item(
    numero: str,
    *,
    estado: EstadoImovel | None = None,
    motivos: tuple[Motivo, ...] | None = None,
    preco: str = "150000",
    sobra: str | None = None,
    desconto: str | None = None,
    desconto_real: str | None = None,
) -> ImovelAvaliado:
    campos: dict[str, Any] = {"numero": numero, "preco": Decimal(preco)}
    if desconto is not None:
        campos["desconto"] = Decimal(desconto)
    # Sempre `passou=False` na fábrica (o preço pode sair da faixa do funil); os motivos reais
    # são postos à mão.
    if estado is None:
        estado = EstadoImovel.CABE_NO_CAIXA if motivos is None else EstadoImovel.FORA_DO_FUNIL
    base = avaliado(passou=False, estado=estado, **campos)
    resultado = replace(base.resultado, motivos=motivos or ())
    if sobra is not None:
        resultado = replace(resultado, sobra=Decimal(sobra))
    return replace(
        base,
        resultado=resultado,
        desconto_real=Decimal(desconto_real) if desconto_real is not None else None,
    )


def _numeros(itens: list[ImovelAvaliado], **chave: object) -> list[str]:
    itens.sort(key=lambda i: chave_de_ordem(i, **chave))  # type: ignore[arg-type]
    return [i.resultado.imovel.numero for i in itens]


def test_quase_passou_e_fora_do_funil_com_um_motivo_so() -> None:
    um = (MotivoReprovacao.PRECO,)
    dois = (MotivoReprovacao.PRECO, MotivoReprovacao.CAIXA)
    assert quase_passou(_item("A", motivos=um)) is True
    assert quase_passou(_item("A", motivos=dois)) is False
    assert quase_passou(_item("A")) is False
    assert quase_passou(_item("A", motivos=um, estado=EstadoImovel.SAIU_DA_LISTA)) is False


def test_falta_caixa_so_quando_o_unico_motivo_e_o_caixa() -> None:
    so_caixa = _item("A", motivos=(MotivoReprovacao.CAIXA,), sobra="-2500.00")
    assert falta_caixa(so_caixa) == Decimal("2500.00")
    assert falta_caixa(_item("A", motivos=(MotivoReprovacao.PRECO,), sobra="-2500.00")) is None
    assert falta_caixa(_item("A")) is None
    dois = _item("A", motivos=(MotivoReprovacao.CAIXA, MotivoReprovacao.PRECO), sobra="-2500.00")
    assert falta_caixa(dois) is None


def test_relevancia_mantem_o_estado_e_poe_menos_motivos_primeiro() -> None:
    cabe = _item("Z")
    um_motivo_caro = _item("B", motivos=(MotivoReprovacao.PRECO,), preco="190000")
    tres_motivos_barato = _item(
        "C",
        motivos=(MotivoReprovacao.PRECO, MotivoReprovacao.CAIXA, MotivoReprovacao.CIDADE),
        preco="100000",
    )
    assert _numeros([tres_motivos_barato, um_motivo_caro, cabe]) == ["Z", "B", "C"]

    barato = _item("Y", motivos=(MotivoReprovacao.PRECO,), preco="120000")
    mesmo_preco_a = _item("A", motivos=(MotivoReprovacao.PRECO,), preco="120000")
    assert _numeros([um_motivo_caro, barato, mesmo_preco_a]) == ["A", "Y", "B"]


def test_novos_poe_os_novos_antes() -> None:
    a = _item("A", preco="100000")
    b = _item("B", preco="190000")
    c = _item("C", preco="150000")
    d = _item("D", preco="120000")
    ordem = _numeros([a, b, c, d], ordem=OrdemImoveis.NOVOS, novos=frozenset({"B", "C"}))
    assert ordem == ["C", "B", "A", "D"]


def test_menor_caixa_ignora_o_estado() -> None:
    fora_barato = _item("F", motivos=(MotivoReprovacao.CIDADE,), preco="100000")
    cabe_caro = _item("C", preco="190000")
    cabe_meio = _item("M", preco="150000")
    ordem = _numeros([cabe_caro, cabe_meio, fora_barato], ordem=OrdemImoveis.MENOR_CAIXA)
    assert ordem == ["F", "M", "C"]


def test_maior_desconto_usa_o_desconto_real_quando_ha() -> None:
    a = _item("A", desconto="30.00")
    b = _item("B", desconto="20.00", desconto_real="45.00")
    c = _item("C", desconto="30.00")
    ordem = _numeros([a, b, c], ordem=OrdemImoveis.MAIOR_DESCONTO)
    assert ordem == ["B", "A", "C"]


def test_relevancia_dos_que_sairam_da_lista_segue_o_caixa_mesmo_com_motivos() -> None:
    # A ordem por quantidade de motivos só vale dentro do "Fora do funil".
    mais_motivos_barato = _item(
        "A",
        estado=EstadoImovel.SAIU_DA_LISTA,
        motivos=(MotivoReprovacao.PRECO, MotivoReprovacao.CAIXA),
        preco="100000",
    )
    um_motivo_caro = _item(
        "B", estado=EstadoImovel.SAIU_DA_LISTA, motivos=(MotivoReprovacao.PRECO,), preco="190000"
    )
    assert _numeros([um_motivo_caro, mais_motivos_barato]) == ["A", "B"]
