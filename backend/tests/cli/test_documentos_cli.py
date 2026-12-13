from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.download_caixa import URL_CSV_RS, criar_cliente
from radar.cli.main import app
from radar.core.documentos import url_matricula
from tests.cli import _arquivos, _env, runner
from tests.fabricas import LINHA_OK, _configurar, _preparar, montar_csv

PDF = b"%PDF-1.4\nconteudo de exemplo\n%%EOF"
NUMERO = "1000000000001"


def _mock(monkeypatch: pytest.MonkeyPatch, respostas: dict[str, httpx.Response]) -> list[str]:
    pedidos: list[str] = []

    def responder(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(str(pedido.url))
        return respostas[str(pedido.url)]

    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(transport=httpx.MockTransport(responder)),
    )
    return pedidos


def test_matriculas_baixa_e_resume(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _mock(monkeypatch, {url_matricula("RS", NUMERO): httpx.Response(200, content=PDF)})
    r = runner.invoke(app, ["matriculas", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "Matrículas: 1 baixadas, 0 indisponível, 0 com erro; 0 pendentes." in r.output
    assert (tmp_path / "caixa" / "matriculas" / f"{NUMERO}.pdf").exists()


def test_matriculas_302_para_e_sai_com_codigo_1(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _mock(
        monkeypatch, {url_matricula("RS", NUMERO): httpx.Response(302, headers={"Location": "/x"})}
    )
    r = runner.invoke(app, ["matriculas", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 1
    assert "Matrículas: 0 baixadas, 0 indisponível, 0 com erro; 1 pendentes." in r.output
    assert "Parou: possível bloqueio anti-robô." in r.output


def test_matriculas_sem_configuracao_manda_configurar(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    r = runner.invoke(app, ["matriculas", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 1 and "configurar" in r.output and "Traceback" not in r.output


def test_coletar_com_arquivo_nao_baixa_matriculas(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(fabrica)
    pedidos = _mock(monkeypatch, {})
    arquivo, _ = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = runner.invoke(
        app,
        ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)],
        env=_env(url_teste),
    )
    assert r.exit_code == 0, r.output
    assert "radar matriculas" in r.output
    assert pedidos == []


def test_coletar_sem_arquivo_baixa_as_matriculas(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(fabrica)
    _mock(
        monkeypatch,
        {
            URL_CSV_RS: httpx.Response(200, content=montar_csv(LINHA_OK)),
            url_matricula("RS", NUMERO): httpx.Response(200, content=PDF),
        },
    )
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "Matrículas: 1 baixadas, 0 indisponível, 0 com erro; 0 pendentes." in r.output
    assert (tmp_path / "caixa" / "matriculas" / f"{NUMERO}.pdf").exists()
