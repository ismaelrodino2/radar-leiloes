from pathlib import Path

from typer.testing import Result

from radar.cli.main import app
from tests.cli import AVISO, ENV, _arquivos, runner
from tests.fabricas import LINHA_OK, TOML_VALIDO, montar_csv


def _invocar(*args: str | Path) -> Result:
    return runner.invoke(app, [str(a) for a in args], env=ENV)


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
    toml = TOML_VALIDO.replace("caixa_disponivel = 61000", "caixa_disponivel = 1000000").replace(
        "financiar = true", "financiar = false"
    )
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


def test_funil_arquivo_e_uma_pasta(tmp_path: Path) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    resultado = _invocar("funil", "--arquivo", tmp_path, "--config", config)
    assert resultado.exit_code == 1
    assert "Erro:" in resultado.output
    assert "Traceback" not in resultado.output
