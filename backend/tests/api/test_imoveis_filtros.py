"""A lista de imóveis: "quase passou", "novo na lista" e a ordem (plano 20)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_marcas_abertura,
    ler_marcas_abertura,
    maior_id_do_historico,
)
from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.api.app import criar_app
from radar.core.inicio import MarcasAbertura
from radar.servicos import inicio as inicio_servico
from tests.fabricas import AUTH, LINHA_OK, MUNICIPIOS_API, _coletar_arquivo, _preparar

FabricaSessao = sessionmaker[Session]
A = "1000000000001"
B = "1000000000002"
C = "1000000000003"


def _linha(numero: str, preco: str, desconto: str = "20.00") -> str:
    return (
        LINHA_OK.replace(A, numero)
        .replace("150.000,00", preco)
        .replace("20.00;Sim", f"{desconto};Sim")
    )


# Mais barato que o mínimo de R$ 100 mil: fora do funil por um motivo só (o preço).
LINHA_A = _linha(A, "150.000,00", "20.00")
LINHA_B = _linha(B, "120.000,00", "15.00")
LINHA_C = _linha(C, "90.000,00", "40.00")
CAIXA_GRANDE = Decimal("500000")


def _cliente(fabrica: FabricaSessao) -> TestClient:
    pasta = Path("dados-nao-usado")
    return TestClient(
        criar_app(fabrica, "segredo", pasta, NotificadorArquivo(pasta), None, MUNICIPIOS_API)
    )


def _lista(fabrica: FabricaSessao, consulta: str = "") -> list[dict[str, Any]]:
    r = _cliente(fabrica).get(f"/imoveis{consulta}", headers=AUTH)
    assert r.status_code == 200, r.text
    lista: list[dict[str, Any]] = r.json()
    return lista


def _numeros(lista: list[dict[str, Any]]) -> list[str]:
    return [i["numero"] for i in lista]


def _recente() -> datetime:
    return datetime.now(UTC) - timedelta(minutes=5)


def _abrir_depois_da_coleta(fabrica: FabricaSessao) -> None:
    """Uma abertura gravada agora: tudo o que já foi coletado deixa de ser novo."""
    agora = datetime.now(UTC)
    with fabrica.begin() as s:
        marco = maior_id_do_historico(s)
        gravar_marcas_abertura(
            s,
            MarcasAbertura(
                ultima=agora,
                marca=agora,
                desde=agora - timedelta(hours=5),
                ultima_id=marco,
                marca_id=marco,
                desde_id=marco,
            ),
        )


def _preparar_tres(fabrica: FabricaSessao, tmp_path: Path) -> None:
    """A e B cabem no caixa, C fica fora só pelo preço. A e B são antigos; C é o único novo."""
    agora = datetime.now(UTC)
    _preparar(
        fabrica,
        tmp_path,
        [LINHA_A, LINHA_B],
        agora - timedelta(hours=3),
        caixa_disponivel=CAIXA_GRANDE,
    )
    _abrir_depois_da_coleta(fabrica)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_A, LINHA_B, LINHA_C], agora - timedelta(hours=1))


def test_item_traz_quase_passou_e_falta_de_caixa(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], caixa_disponivel=Decimal("50000"))
    [item] = _lista(fabrica)
    assert item["estado"] == "fora_do_funil" and item["motivos"] == ["caixa"]
    assert item["quase_passou"] is True
    assert item["falta_caixa"] == "10300.00"


def test_quem_passa_nao_quase_passou(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    [item] = _lista(fabrica)
    assert item["quase_passou"] is False
    assert item["falta_caixa"] is None


def test_quase_passou_por_outro_motivo_nao_tem_falta_de_caixa(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_C], caixa_disponivel=CAIXA_GRANDE)
    [item] = _lista(fabrica)
    assert item["quase_passou"] is True
    assert item["falta_caixa"] is None


def test_filtro_quase_passou(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_A, LINHA_C], caixa_disponivel=CAIXA_GRANDE)
    assert _numeros(_lista(fabrica, "?quase_passou=true")) == [C]
    assert _numeros(_lista(fabrica, "?quase_passou=false")) == [A]
    assert _lista(fabrica, "?estado=cabe_no_caixa&quase_passou=true") == []


def test_item_marca_novo_na_lista(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], _recente())
    assert _lista(fabrica)[0]["novo_na_lista"] is True
    _abrir_depois_da_coleta(fabrica)
    assert _lista(fabrica)[0]["novo_na_lista"] is False


def test_filtro_novos(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar_tres(fabrica, tmp_path)
    assert _numeros(_lista(fabrica, "?novos=true")) == [C]
    assert sorted(_numeros(_lista(fabrica, "?novos=false"))) == [A, B]
    assert {i["numero"]: i["novo_na_lista"] for i in _lista(fabrica)} == {
        A: False,
        B: False,
        C: True,
    }


def test_quem_entrou_e_saiu_da_lista_nao_e_novo(fabrica: FabricaSessao, tmp_path: Path) -> None:
    agora = datetime.now(UTC)
    _preparar(fabrica, tmp_path, [LINHA_A, LINHA_B], agora - timedelta(hours=4))
    _coletar_arquivo(fabrica, tmp_path, [LINHA_A], agora - timedelta(hours=2))
    por_numero = {i["numero"]: i for i in _lista(fabrica)}
    assert por_numero[B]["estado"] == "saiu_da_lista"
    assert por_numero[B]["novo_na_lista"] is False
    assert por_numero[A]["novo_na_lista"] is True
    assert _numeros(_lista(fabrica, "?novos=true")) == [A]


def test_novos_combina_com_estado(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar_tres(fabrica, tmp_path)
    assert _lista(fabrica, "?novos=true&estado=cabe_no_caixa") == []
    assert _numeros(_lista(fabrica, "?novos=true&estado=fora_do_funil")) == [C]


def test_ordem_relevancia_e_a_padrao(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar_tres(fabrica, tmp_path)
    # Quem cabe antes de quem ficou fora; entre os que cabem, o de menor caixa.
    assert _numeros(_lista(fabrica)) == [B, A, C]
    assert _numeros(_lista(fabrica, "?ordem=relevancia")) == [B, A, C]


def test_ordem_novos(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar_tres(fabrica, tmp_path)
    assert _numeros(_lista(fabrica, "?ordem=novos")) == [C, B, A]


def test_ordem_menor_caixa(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar_tres(fabrica, tmp_path)
    assert _numeros(_lista(fabrica, "?ordem=menor_caixa")) == [C, B, A]


def test_ordem_maior_desconto(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar_tres(fabrica, tmp_path)
    assert _numeros(_lista(fabrica, "?ordem=maior_desconto")) == [C, A, B]


def test_ordem_combina_com_o_filtro(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar_tres(fabrica, tmp_path)
    assert _numeros(_lista(fabrica, "?ordem=menor_caixa&estado=cabe_no_caixa")) == [B, A]


def test_ordem_invalida_da_422(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).get("/imoveis?ordem=aleatoria", headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "ordem"


def test_inicio_nao_marca_novo_na_lista(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], _recente())
    d = _cliente(fabrica).post("/inicio", headers=AUTH).json()
    itens = d["melhores"] + d["novidades"]
    assert itens and all(i["novo_na_lista"] is False for i in itens)
    assert all({"quase_passou", "falta_caixa"} <= set(i) for i in itens)


def test_lista_le_as_marcas_de_abertura_uma_vez_so(
    fabrica: FabricaSessao, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`novidade` e `novo_na_lista` saem da mesma janela: as marcas são lidas uma vez por pedido."""
    _preparar_tres(fabrica, tmp_path)
    chamadas: list[int] = []
    original = ler_marcas_abertura

    def contando(sessao: Session) -> MarcasAbertura | None:
        chamadas.append(1)
        return original(sessao)

    monkeypatch.setattr(inicio_servico, "ler_marcas_abertura", contando)
    _lista(fabrica)
    assert len(chamadas) == 1


def test_novidade_e_novo_na_lista_concordam_mesmo_se_a_abertura_muda_no_meio(
    fabrica: FabricaSessao, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Uma abertura gravada entre duas leituras não pode separar `novidade` de `novo_na_lista`."""
    agora = datetime.now(UTC)
    d = "1000000000004"
    linha_d = _linha(d, "130.000,00", "18.00")
    _preparar(
        fabrica, tmp_path, [LINHA_A], agora - timedelta(hours=3), caixa_disponivel=CAIXA_GRANDE
    )
    _abrir_depois_da_coleta(fabrica)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_A, linha_d], agora - timedelta(hours=1))
    original = ler_marcas_abertura
    leituras: list[MarcasAbertura | None] = []

    def mudando(sessao: Session) -> MarcasAbertura | None:
        marcas = original(sessao)
        leituras.append(marcas)
        if len(leituras) > 1:  # da segunda leitura em diante, a "abertura nova" já valeu
            agora = datetime.now(UTC)
            marco = maior_id_do_historico(sessao)
            return MarcasAbertura(
                ultima=agora,
                marca=agora,
                desde=agora,
                ultima_id=marco,
                marca_id=marco,
                desde_id=marco,
            )
        return marcas

    monkeypatch.setattr(inicio_servico, "ler_marcas_abertura", mudando)
    por_numero = {i["numero"]: i for i in _lista(fabrica)}
    assert por_numero[d]["novo_na_lista"] is True
    assert por_numero[d]["novidade"] is not None


def test_quase_passou_invalido_da_422(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).get("/imoveis?quase_passou=abc", headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "quase_passou"


def test_novos_invalido_da_422(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).get("/imoveis?novos=abc", headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "novos"


def test_cidade_combina_com_quase_passou(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_A, LINHA_C], caixa_disponivel=CAIXA_GRANDE)
    cidade = _lista(fabrica, "?quase_passou=true")[0]["cidade"]
    assert _numeros(_lista(fabrica, f"?quase_passou=true&cidade={cidade}")) == [C]
    assert _lista(fabrica, "?quase_passou=true&cidade=Outra Cidade") == []
    assert _numeros(_lista(fabrica, f"?quase_passou=false&cidade={cidade}")) == [A]


def test_detalhe_do_imovel_continua_funcionando(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_C], caixa_disponivel=CAIXA_GRANDE)
    r = _cliente(fabrica).get(f"/imoveis/{C}", headers=AUTH)
    assert r.status_code == 200, r.text
    assert r.json()["numero"] == C
    assert r.json()["quase_passou"] is True  # o detalhe herda os campos novos da lista


def test_filtro_por_uf(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_A, LINHA_C], caixa_disponivel=CAIXA_GRANDE)
    assert sorted(_numeros(_lista(fabrica, "?uf=RS"))) == [A, C]
    assert sorted(_numeros(_lista(fabrica, "?uf=rs"))) == [A, C]
    assert _lista(fabrica, "?uf=SP") == []


def test_uf_combina_com_quase_passou(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_A, LINHA_C], caixa_disponivel=CAIXA_GRANDE)
    assert _numeros(_lista(fabrica, "?quase_passou=true&uf=RS")) == [C]
    assert _lista(fabrica, "?quase_passou=true&uf=MG") == []


@pytest.mark.parametrize("uf", ["R", "RSS", "R1"])
def test_uf_invalida_da_422(fabrica: FabricaSessao, tmp_path: Path, uf: str) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).get(f"/imoveis?uf={uf}", headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "uf"


def test_paginacao_devolve_a_pagina_e_o_total(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_A, LINHA_B, LINHA_C], caixa_disponivel=CAIXA_GRANDE)
    cliente = _cliente(fabrica)
    todos = _numeros(_lista(fabrica, "?ordem=maior_desconto"))
    assert len(todos) == 3
    r = cliente.get("/imoveis?ordem=maior_desconto&pagina=1&por_pagina=2", headers=AUTH)
    assert r.status_code == 200, r.text
    assert _numeros(r.json()) == todos[:2]
    assert r.headers["X-Total-Count"] == "3"
    r = cliente.get("/imoveis?ordem=maior_desconto&pagina=2&por_pagina=2", headers=AUTH)
    assert _numeros(r.json()) == todos[2:]
    assert r.headers["X-Total-Count"] == "3"
    r = cliente.get("/imoveis?pagina=3&por_pagina=2", headers=AUTH)
    assert r.json() == []
    assert r.headers["X-Total-Count"] == "3"


def test_paginacao_conta_o_total_depois_do_filtro(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_A, LINHA_C], caixa_disponivel=CAIXA_GRANDE)
    r = _cliente(fabrica).get("/imoveis?quase_passou=true&pagina=1", headers=AUTH)
    assert _numeros(r.json()) == [C]
    assert r.headers["X-Total-Count"] == "1"


def test_sem_pagina_devolve_tudo_com_o_total(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_A, LINHA_B, LINHA_C], caixa_disponivel=CAIXA_GRANDE)
    r = _cliente(fabrica).get("/imoveis?por_pagina=1", headers=AUTH)
    assert len(r.json()) == 3
    assert r.headers["X-Total-Count"] == "3"


@pytest.mark.parametrize(
    ("consulta", "campo"),
    [
        ("pagina=0", "pagina"),
        ("pagina=x", "pagina"),
        ("pagina=1&por_pagina=0", "por_pagina"),
        ("pagina=1&por_pagina=201", "por_pagina"),
    ],
)
def test_paginacao_invalida_da_422(
    fabrica: FabricaSessao, tmp_path: Path, consulta: str, campo: str
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).get(f"/imoveis?{consulta}", headers=AUTH)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == campo
