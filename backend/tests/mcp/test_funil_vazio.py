"""A explicação do funil vazio no MCP, sem banco: a leitura é trocada por um dublê."""

from contextlib import nullcontext
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import anyio
import pytest

from radar.core.avaliado import ImovelAvaliado
from radar.core.configuracao import Configuracao
from radar.core.estado import EstadoImovel
from radar.core.funil import aplicar_etapa1
from radar.core.imovel import Imovel
from radar.mcp import servidor as modulo
from tests.fabricas import custos, imovel, preferencias, regras


def _consultar(
    monkeypatch: pytest.MonkeyPatch,
    imoveis: list[Imovel],
    caixa: str = "61000",
    sairam: frozenset[str] = frozenset(),
    **args: Any,
) -> dict[str, Any]:
    pref = preferencias(caixa_disponivel=Decimal(caixa))
    avaliados = [
        ImovelAvaliado(
            r,
            EstadoImovel.SAIU_DA_LISTA
            if r.imovel.numero in sairam
            else EstadoImovel.CABE_NO_CAIXA
            if r.passou
            else EstadoImovel.FORA_DO_FUNIL,
            None,
            False,
        )
        for r in aplicar_etapa1(imoveis, pref, custos(), regras())
    ]
    configuracao = Configuracao(pref, custos(), regras())
    versao = SimpleNamespace(data_geracao="31/12/2026")
    monkeypatch.setattr(modulo, "ler_configuracao", lambda _s: configuracao)
    monkeypatch.setattr(modulo, "ultima_versao", lambda _s: versao)
    monkeypatch.setattr(modulo, "avaliar_com_estado", lambda *_a: avaliados)
    fabrica: Any = lambda: nullcontext()  # noqa: E731
    mcp = modulo.criar_servidor(fabrica)

    async def chamar() -> Any:
        return await mcp.call_tool("imoveis_que_cabem", args)

    conteudo = anyio.run(chamar).structured_content
    assert isinstance(conteudo, dict)
    return conteudo


def test_item_separa_compra_de_reservas(monkeypatch: pytest.MonkeyPatch) -> None:
    r = _consultar(monkeypatch, [imovel()])
    [item] = r["itens"]
    assert item["custo_da_compra"] == "36750.00" and item["reservas"] == "23550.00"
    assert item["caixa_necessario"] == "60300.00"
    assert "diagnostico" not in r


def test_funil_vazio_traz_o_diagnostico(monkeypatch: pytest.MonkeyPatch) -> None:
    r = _consultar(monkeypatch, [imovel()], caixa="20000")
    assert r["mensagem"] == "Nenhum imóvel passa com as preferências atuais."
    assert "nada pode passar" in r["diagnostico"][0]
    assert r["diagnostico"][1].startswith("1 na lista")


def test_quem_saiu_da_lista_nao_conta(monkeypatch: pytest.MonkeyPatch) -> None:
    r = _consultar(monkeypatch, [imovel()], sairam=frozenset({imovel().numero}))
    assert r["diagnostico"] == ["0 na lista."]


def test_cidade_sem_resultado_continua_com_a_mensagem_dela(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    r = _consultar(monkeypatch, [imovel()], cidade="Canoas")
    assert r["mensagem"] == "Nenhum imóvel que passa fica em Canoas."
    assert "diagnostico" not in r
