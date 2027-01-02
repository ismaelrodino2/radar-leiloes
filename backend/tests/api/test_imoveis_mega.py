from datetime import datetime
from pathlib import Path

from tests.api.test_imoveis import NUMERO, FabricaSessao, _cliente, _sem_rede_no_edital
from tests.fabricas import AGORA, AUTH, LINHA_OK, _preparar, gravar_do_mega, lote_mega

__all__ = ["_sem_rede_no_edital"]


def test_lista_diz_a_fonte_e_os_dados_do_leilao(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    gravar_do_mega(fabrica, AGORA, "MEGA-1")
    itens = {i["numero"]: i for i in _cliente(fabrica).get("/imoveis", headers=AUTH).json()}
    caixa, mega = itens[NUMERO], itens["MEGA-1"]
    assert (caixa["fonte"], caixa["site"], caixa["leilao_em"]) == ("caixa", "Caixa", None)
    assert caixa["lance_inicial"] is None
    assert (mega["fonte"], mega["site"]) == ("mega", "Mega Leilões")
    assert mega["rotulo_preco"] == "valor alvo" and mega["lance_inicial"] == "117800.00"
    assert datetime.fromisoformat(mega["leilao_em"]) == datetime.fromisoformat(
        "2027-01-12T14:50:00+00:00"
    )


def test_detalhe_do_mega(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    lote = gravar_do_mega(fabrica, AGORA, "MEGA-1").lote
    gravar_do_mega(fabrica, AGORA, "MEGA-1", "MEGA-2", lote=lote)
    d = _cliente(fabrica).get("/imoveis/MEGA-1", headers=AUTH).json()
    assert lote is not None and d["matricula"]["url"] == lote.link_matricula
    assert d["pode_verificar"] is False  # a extensão só visita a Caixa
    origens = {p["parcela"]: p["origem"] for p in d["caixa"]}
    assert origens["Entrada"] == "página do lote + preferência"
    assert origens["Reserva para dívidas"] == "o vendedor quita, diz a página"
    fontes = {a["regra"]: a["fonte"] for a in d["achados"]}
    assert fontes["ocupado"] == "página do lote"


def test_detalhe_do_mega_sem_matricula(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    sem = lote_mega({"link_matricula": None, "vendedor_quita_dividas": False})
    gravar_do_mega(fabrica, AGORA, "MEGA-1", lote=sem.lote)
    d = _cliente(fabrica).get("/imoveis/MEGA-1", headers=AUTH).json()
    assert d["matricula"]["url"] is None
    origens = {p["parcela"]: p["origem"] for p in d["caixa"]}
    assert origens["Reserva para dívidas"] == "regra conservadora"
