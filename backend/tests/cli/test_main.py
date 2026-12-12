from pathlib import Path

import httpx
import pytest
from typer.testing import CliRunner, Result

from radar.adapters.download_caixa import criar_cliente
from radar.cli.main import app
from tests.fabricas import LINHA_OK, TOML_VALIDO, montar_csv

runner = CliRunner()
ENV = {"COLUMNS": "200"}
AVISO = "Estudo e triagem, não assessoria jurídica nem financeira."


def _invocar(*args: str | Path) -> Result:
    return runner.invoke(app, [str(a) for a in args], env=ENV)


def _arquivos(tmp_path: Path, csv: bytes, toml: str = TOML_VALIDO) -> tuple[Path, Path]:
    arquivo = tmp_path / "lista.csv"
    arquivo.write_bytes(csv)
    config = tmp_path / "preferencias.toml"
    config.write_text(toml, encoding="utf-8")
    return arquivo, config


def test_help_lista_comando_funil() -> None:
    resultado = runner.invoke(app, ["--help"])
    assert resultado.exit_code == 0
    assert "funil" in resultado.output


def test_funil_lista_quem_passa(tmp_path: Path) -> None:
    outra = LINHA_OK.replace("1000000000001", "1000000000002").replace("PORTO ALEGRE", "CANOAS")
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK, outra))
    resultado = _invocar("funil", "--arquivo", arquivo, "--config", config)
    assert resultado.exit_code == 0, resultado.output
    saida = resultado.output
    assert "1000000000001" in saida
    assert "R$ 60.300,00" in saida
    assert "R$ 700,00" in saida
    assert "1 de 2 imóveis passam" in saida
    assert "cidade 1" in saida
    assert AVISO in saida
    assert "1000000000002" not in saida


def test_funil_sem_ninguem_passando(tmp_path: Path) -> None:
    toml = TOML_VALIDO.replace("caixa_disponivel = 61000", "caixa_disponivel = 1000")
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK), toml)
    resultado = _invocar("funil", "--arquivo", arquivo, "--config", config)
    assert resultado.exit_code == 0, resultado.output
    assert "Nenhum imóvel passa com as preferências atuais." in resultado.output


def test_funil_marca_leilao_sfi(tmp_path: Path) -> None:
    linha = LINHA_OK.replace("Venda Direta Online", "Leilão SFI - Edital Único").replace(
        ";Sim;", ";Não;"
    )
    toml = TOML_VALIDO.replace("caixa_disponivel = 61000", "caixa_disponivel = 1000000")
    arquivo, config = _arquivos(tmp_path, montar_csv(linha), toml)
    resultado = _invocar("funil", "--arquivo", arquivo, "--config", config)
    assert resultado.exit_code == 0, resultado.output
    assert "lance mínimo do 2º leilão" in resultado.output


def test_funil_config_invalida_sai_com_erro(tmp_path: Path) -> None:
    toml = TOML_VALIDO.replace("caixa_disponivel", "caixa_disponivle")
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK), toml)
    resultado = _invocar("funil", "--arquivo", arquivo, "--config", config)
    assert resultado.exit_code == 1
    assert "Erro:" in resultado.output
    assert "caixa_disponivle" in resultado.output
    assert "Traceback" not in resultado.output


def test_funil_arquivo_inexistente(tmp_path: Path) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    resultado = _invocar("funil", "--arquivo", tmp_path / "nao_existe.csv", "--config", config)
    assert resultado.exit_code == 1
    assert "Erro:" in resultado.output


def test_funil_baixa_para_dados_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, content=montar_csv(LINHA_OK))
            )
        ),
    )
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    resultado = _invocar("funil", "--config", config, "--dados-dir", tmp_path)
    assert resultado.exit_code == 0, resultado.output
    assert (tmp_path / "caixa" / "Lista_imoveis_RS.csv").exists()


def test_funil_erro_de_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(transport=httpx.MockTransport(lambda r: httpx.Response(500))),
    )
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    resultado = _invocar("funil", "--config", config, "--dados-dir", tmp_path)
    assert resultado.exit_code == 1
    assert "Erro:" in resultado.output


def test_funil_arquivo_e_uma_pasta(tmp_path: Path) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    resultado = _invocar("funil", "--arquivo", tmp_path, "--config", config)
    assert resultado.exit_code == 1
    assert "Erro:" in resultado.output
    assert "Traceback" not in resultado.output


def test_funil_dados_dir_e_um_arquivo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, content=montar_csv(LINHA_OK))
            )
        ),
    )
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    arquivo_comum = tmp_path / "nao_e_pasta"
    arquivo_comum.write_text("x", encoding="utf-8")
    resultado = _invocar("funil", "--config", config, "--dados-dir", arquivo_comum)
    assert resultado.exit_code == 1
    assert "Erro:" in resultado.output
    assert "Traceback" not in resultado.output
