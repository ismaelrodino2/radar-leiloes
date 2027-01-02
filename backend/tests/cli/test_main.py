from pathlib import Path

from typer.testing import Result

from radar.cli.main import app
from radar.core.textos import NAO_VERIFICADO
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
    saida = " ".join(resultado.output.split())
    assert "nada pode passar" in saida and "R$ 28.300,00" in saida
    assert "1 na faixa de preço" in saida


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


def test_funil_em_120_colunas_mantem_o_numero_inteiro(tmp_path: Path) -> None:
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = runner.invoke(
        app, ["funil", "--arquivo", str(arquivo), "--config", str(config)], env={"COLUMNS": "120"}
    )
    assert r.exit_code == 0, r.output
    linhas = [x for x in r.output.splitlines() if "1000000000001" in x]
    assert len(linhas) == 1


def test_funil_informativos_curtos_e_legenda(tmp_path: Path) -> None:
    linha = (
        LINHA_OK.replace("1 vaga(s) de garagem", "sem vaga")
        .replace("50.00 de área total", "20.00 de área privativa")
        .replace("Venda Direta Online", "Venda Online")
    )
    arquivo, config = _arquivos(tmp_path, montar_csv(linha))
    r = _invocar("funil", "--arquivo", arquivo, "--config", config)
    assert r.exit_code == 0, r.output
    tabela = r.output.split("Legenda")[0]
    assert "disputa" in tabela and "vaga?" in tabela and "área < 30 m²" in tabela
    assert "vaga não informada: confirme" not in tabela
    assert "vaga? = vaga não informada: confirme" in r.output
    assert "disputa = modalidade com disputa" in r.output
    assert "área < 30 m² = área pequena" in r.output


def test_funil_sem_informativos_nao_imprime_legenda(tmp_path: Path) -> None:
    linha = LINHA_OK.replace("Venda Direta Online", "Leilão SFI - Edital Único").replace(
        ";Sim;", ";Não;"
    )
    toml = TOML_VALIDO.replace("financiar = true", "financiar = false")
    arquivo, config = _arquivos(tmp_path, montar_csv(linha), toml)
    r = _invocar("funil", "--arquivo", arquivo, "--config", config)
    assert r.exit_code == 0, r.output
    assert "Legenda" not in r.output


def test_funil_mostra_as_regras_usadas_com_arquivo(tmp_path: Path) -> None:
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = _invocar("funil", "--arquivo", arquivo, "--config", config)
    assert "Regras: perfil conservador · folga 0% (parâmetro seu)" in r.output
    assert "(padrão do --arquivo; o perfil salvo no banco não é usado)" in r.output
    assert "alterado" not in r.output


def test_funil_help_do_arquivo_cita_o_conservador() -> None:
    r = runner.invoke(app, ["funil", "--help"], env=ENV)
    assert "Conservador" in " ".join(r.output.split())


def test_funil_lista_so_motivos_com_contagem_e_avisa_etapa_2(tmp_path: Path) -> None:
    outra = LINHA_OK.replace("1000000000001", "1000000000002").replace("PORTO ALEGRE", "CANOAS")
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK, outra))
    r = _invocar("funil", "--arquivo", arquivo, "--config", config)
    motivos = next(x for x in r.output.splitlines() if x.startswith("Reprovados por motivo"))
    assert "cidade 1" in motivos
    assert "gravame" not in motivos and "preço" not in motivos
    assert NAO_VERIFICADO in " ".join(r.output.split())


def test_funil_sem_reprovados_diz_nenhum(tmp_path: Path) -> None:
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = _invocar("funil", "--arquivo", arquivo, "--config", config)
    assert "Reprovados por motivo: nenhum" in r.output
