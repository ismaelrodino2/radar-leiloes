from email import message_from_bytes, policy
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import imoveis_ativos
from radar.adapters.download_caixa import criar_cliente
from radar.adapters.lista_github import url_lista_github
from radar.adapters.mega.cliente import URL_LISTA
from radar.cli.main import app
from tests.cli import _env, runner
from tests.cli.test_ciclo_cli import AGORA, CSV_RS
from tests.cli.test_coletar import _configurar
from tests.mega_exemplos import cartao, link, pagina_lista, pagina_lote

LOTE = cartao(1, cidade="Porto Alegre")


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> dict[str, httpx.Response]:
    """O que o Mega responde por URL; o resto é 404. Nada sai para a rede, e nada espera."""
    respostas = {
        URL_LISTA: httpx.Response(200, text=pagina_lista([LOTE])),
        link(1): httpx.Response(200, text=pagina_lote(1, avaliacao="200.000,00")),
    }

    def atender(pedido: httpx.Request) -> httpx.Response:
        return respostas.get(str(pedido.url), httpx.Response(404))

    def criar() -> httpx.Client:
        return criar_cliente(transport=httpx.MockTransport(atender))

    monkeypatch.setattr("radar.cli.main.criar_cliente", criar)
    monkeypatch.setattr("radar.cli.mega.criar_cliente", criar)
    monkeypatch.setattr("radar.cli.mega.dormir", lambda s: None)
    monkeypatch.setattr("radar.cli.main._agora", lambda: AGORA)
    return respostas


def _coletar(url_teste: str, tmp_path: Path, *extra: str) -> tuple[int, str]:
    r = runner.invoke(
        app,
        ["coletar", "--fonte", "mega", "--dados-dir", str(tmp_path), *extra],
        env=_env(url_teste),
    )
    return r.exit_code, r.output


def test_coletar_do_mega(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    site: dict[str, httpx.Response],
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    codigo, saida = _coletar(url_teste, tmp_path)
    assert codigo == 0, saida
    assert "Mega · RS · nova versão · 1 entraram, 0 saíram, 0 mudaram" in saida
    assert "Localização:" in saida
    with fabrica() as s:
        assert set(imoveis_ativos(s)) == {"MEGA-1"}


def test_mega_bloqueado_sai_com_1_e_nao_insiste(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    site: dict[str, httpx.Response],
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    site[URL_LISTA] = httpx.Response(403)
    codigo, saida = _coletar(url_teste, tmp_path)
    assert codigo == 1 and "Mega · RS · falha (status 403)" in saida
    codigo, saida = _coletar(url_teste, tmp_path)
    assert codigo == 0 and "tento de novo amanhã" in saida


def test_arquivo_e_mega_nao_combinam(url_teste: str, tmp_path: Path, engine: object) -> None:
    codigo, saida = _coletar(url_teste, tmp_path, "--arquivo", "x.csv")
    assert codigo == 1 and "--arquivo" in saida


def _rodar(url_teste: str, tmp_path: Path, comando: str = "ciclo", **extra: str) -> tuple[int, str]:
    env = {
        **_env(url_teste),
        "RADAR_NOTIFICADOR": "arquivo",
        "RADAR_FONTE_LISTA": "github",
        "RADAR_FONTE_MEGA": "true",
        **extra,
    }
    r = runner.invoke(app, [comando, "--dados-dir", str(tmp_path)], env=env)
    return r.exit_code, r.output + r.stderr


@pytest.fixture
def site_com_caixa(site: dict[str, httpx.Response]) -> dict[str, httpx.Response]:
    lista = httpx.Response(200, content=CSV_RS.decode("iso-8859-1").encode("utf-8"))
    site[url_lista_github("RS")] = lista
    return site


def test_ciclo_le_o_mega_antes_do_email_uma_vez_por_dia(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    site_com_caixa: dict[str, httpx.Response],
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    codigo, saida = _rodar(url_teste, tmp_path)
    assert codigo == 0, saida
    assert saida.index("Mega · RS · nova versão") < saida.index("e-mail gravado")
    [eml] = (tmp_path / "emails").glob("*.eml")
    assert "MEGA-1" in message_from_bytes(eml.read_bytes(), policy=policy.default).as_string()
    codigo, saida = _rodar(url_teste, tmp_path)
    assert codigo == 0 and "Mega" not in saida


def test_ciclo_so_le_o_mega_se_ligado(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    site_com_caixa: dict[str, httpx.Response],
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    codigo, saida = _rodar(url_teste, tmp_path, RADAR_FONTE_MEGA="false")
    assert codigo == 0 and "Mega" not in saida


@pytest.mark.parametrize("quebra", [httpx.Response(403), httpx.Response(200, text="<p>x</p>")])
def test_falha_do_mega_nao_derruba_a_caixa_nem_o_email(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    site_com_caixa: dict[str, httpx.Response],
    quebra: httpx.Response,
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    site_com_caixa[URL_LISTA] = quebra
    codigo, saida = _rodar(url_teste, tmp_path)
    assert codigo == 1
    assert "Mega · RS · falha" in saida and "RS · nova versão" in saida
    assert "e-mail gravado" in saida


def test_erro_inesperado_no_mega_nao_derruba_o_email(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    site_com_caixa: dict[str, httpx.Response],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configurar(url_teste, tmp_path, "RS")

    def quebrar(*_a: object, **_k: object) -> None:
        raise KeyError("isca-secreta")

    monkeypatch.setattr("radar.cli.main.rodar_mega", quebrar)
    codigo, saida = _rodar(url_teste, tmp_path)
    assert codigo == 1 and "e-mail gravado" in saida
    assert "Mega · erro inesperado (KeyError)" in saida and "isca" not in saida


def test_registro_publico_nao_diz_quantos_lotes_interessam(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    site_com_caixa: dict[str, httpx.Response],
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    _, saida = _rodar(url_teste, tmp_path, RADAR_REGISTRO_PUBLICO="true")
    [linha] = [x for x in saida.splitlines() if "Mega" in x]
    assert linha.endswith("· Mega · lido")


def test_registro_publico_diz_que_o_mega_falhou(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    site_com_caixa: dict[str, httpx.Response],
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    site_com_caixa[URL_LISTA] = httpx.Response(403)
    _, saida = _rodar(url_teste, tmp_path, RADAR_REGISTRO_PUBLICO="true")
    [linha] = [x for x in saida.splitlines() if "Mega" in x]
    assert linha.endswith("· Mega · falha (status 403); veja com `radar coletas`")


def test_apoio_baixa_as_matriculas_do_mega(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    site_com_caixa: dict[str, httpx.Response],
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    _rodar(url_teste, tmp_path)
    with fabrica() as s:
        lote = imoveis_ativos(s)["MEGA-1"].lote
    assert lote is not None and lote.link_matricula is not None
    site_com_caixa[lote.link_matricula] = httpx.Response(200, content=b"%PDF-1.4 teste")
    codigo, saida = _rodar(url_teste, tmp_path, "apoio")
    assert codigo == 0, saida
    assert (tmp_path / "mega" / "matriculas" / "MEGA-1.pdf").exists()
