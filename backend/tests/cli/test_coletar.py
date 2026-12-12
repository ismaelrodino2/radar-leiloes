from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.download_caixa import criar_cliente
from radar.cli.main import app
from tests.cli import AVISO, ENV, _arquivos, _env, runner
from tests.fabricas import LINHA_OK, montar_csv


def _mock_caixa(monkeypatch: pytest.MonkeyPatch, resposta: httpx.Response) -> None:
    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(transport=httpx.MockTransport(lambda r: resposta)),
    )


def test_coletar_arquivo_e_funil_do_banco(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = runner.invoke(
        app,
        ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)],
        env=_env(url_teste),
    )
    assert r.exit_code == 0, r.output
    assert "nova versão · 1 entraram, 0 saíram, 0 mudaram" in r.output
    r = runner.invoke(app, ["funil", "--config", str(config)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "1000000000001" in r.output and "1 de 1 imóveis passam" in r.output and AVISO in r.output


def test_coletar_mesmo_arquivo_duas_vezes_diz_sem_mudanca(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    arquivo, _ = _arquivos(tmp_path, montar_csv(LINHA_OK))
    args = ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)]
    runner.invoke(app, args, env=_env(url_teste))
    r = runner.invoke(app, args, env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "sem mudança (mesmo arquivo da última coleta)" in r.output


def test_coletar_mostra_repetidos(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    arquivo, _ = _arquivos(tmp_path, montar_csv(LINHA_OK, LINHA_OK))
    r = runner.invoke(
        app,
        ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)],
        env=_env(url_teste),
    )
    assert r.exit_code == 0, r.output
    assert "1 números de imóvel repetidos no CSV; ficou a primeira linha." in r.output


def test_coletar_arquivo_inexistente_registra_falha(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    r = runner.invoke(
        app,
        ["coletar", "--arquivo", str(tmp_path / "nao_existe.csv"), "--dados-dir", str(tmp_path)],
        env=_env(url_teste),
    )
    assert r.exit_code == 1 and "falha" in r.output and "Traceback" not in r.output


def test_coletar_baixa_para_dados_dir(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mock_caixa(monkeypatch, httpx.Response(200, content=montar_csv(LINHA_OK)))
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert (tmp_path / "caixa" / "Lista_imoveis_RS.csv").exists()


def test_coletar_302_falha_e_depois_adia(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mock_caixa(monkeypatch, httpx.Response(302, headers={"Location": "/x"}))
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 1 and "falha" in r.output and "302" in r.output
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0 and "download adiado" in r.output
    assert "menos de 60 min" in r.output


def test_funil_com_banco_vazio(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = runner.invoke(app, ["funil", "--config", str(config)], env=_env(url_teste))
    assert r.exit_code == 1 and "radar coletar" in r.output


def test_banco_fora_do_ar_explica_o_que_fazer(tmp_path: Path) -> None:
    env = {**ENV, "RADAR_DATABASE_URL": "postgresql+pg8000://radar:x@127.0.0.1:1/radar"}
    r = runner.invoke(app, ["coletar", "--arquivo", str(tmp_path / "a.csv")], env=env)
    assert r.exit_code == 1 and "docker compose up -d" in r.output and "Traceback" not in r.output
