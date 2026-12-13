from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.cli.main import app
from tests.cli import ENV, _arquivos, _invocar_banco, runner
from tests.fabricas import LINHA_OK, TOML_VALIDO, montar_csv


def test_configurar_e_funil_usam_o_banco(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = _invocar_banco(url_teste, "configurar", "--arquivo", config)
    assert r.exit_code == 0
    assert "Preferências e custos gravados no banco." in r.output
    _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    r = _invocar_banco(url_teste, "funil")
    assert r.exit_code == 0, r.output
    assert "1 de 1 imóveis passam" in r.output
    assert "R$ 60.300,00" in r.output


def test_perfil_e_regra(fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    r = _invocar_banco(url_teste, "perfil", "agressivo")
    assert "folga de 10%" in r.output and "0 regras ligadas" in r.output
    r = _invocar_banco(url_teste, "regra", "gravame", "--ligar")
    assert r.exit_code == 0 and "alterado" in r.output
    saida = _invocar_banco(url_teste, "configuracao").output
    assert "gravame: ligada" in saida
    assert "ocupado: desligada" in saida
    assert "agressivo (alterado)" in saida
    assert "parâmetro seu" in saida


def test_regra_exige_exatamente_um_switch(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    assert _invocar_banco(url_teste, "regra", "gravame").exit_code == 1
    r = _invocar_banco(url_teste, "regra", "gravame", "--ligar", "--desligar")
    assert r.exit_code == 1 and "Traceback" not in r.output


def test_nomes_errados_listam_os_validos(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    r = _invocar_banco(url_teste, "perfil", "agresivo")
    assert r.exit_code != 0 and "conservador" in r.output and "agressivo" in r.output
    r = _invocar_banco(url_teste, "regra", "gravames", "--ligar")
    assert r.exit_code != 0 and "condominio_tributos" in r.output


def test_sem_configuracao_explica(fabrica: sessionmaker[Session], url_teste: str) -> None:
    for comando in ("funil", "configuracao"):
        r = _invocar_banco(url_teste, comando)
        assert r.exit_code == 1 and "radar configurar --arquivo" in r.output
        assert "Traceback" not in r.output
    for args in (("perfil", "agressivo"), ("regra", "gravame", "--ligar")):
        r = _invocar_banco(url_teste, *args)
        assert r.exit_code == 1 and "radar configurar --arquivo" in r.output


def test_configurar_toml_invalido(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    toml = TOML_VALIDO.replace("caixa_disponivel", "caixa_disponivle")
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK), toml)
    r = _invocar_banco(url_teste, "configurar", "--arquivo", config)
    assert r.exit_code == 1 and "Traceback" not in r.output


def test_configurar_de_novo_mantem_as_regras(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    _invocar_banco(url_teste, "perfil", "agressivo")
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    assert "perfil: agressivo" in _invocar_banco(url_teste, "configuracao").output


def test_funil_com_config_troca_so_preferencias(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    r = _invocar_banco(url_teste, "funil", "--config", config)
    assert r.exit_code == 0, r.output
    assert "1 de 1 imóveis passam" in r.output


def test_funil_conservador_reprova_pelo_caixa(tmp_path: Path) -> None:
    toml = TOML_VALIDO.replace("caixa_disponivel = 61000", "caixa_disponivel = 58000")
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK), toml)
    r = runner.invoke(app, ["funil", "--arquivo", str(arquivo), "--config", str(config)], env=ENV)
    assert "0 de 1" in r.output and "caixa 1" in r.output


def test_funil_sfi_rotula_lance_minimo(tmp_path: Path) -> None:
    linha = LINHA_OK.replace("Venda Direta Online", "Leilão SFI - Edital Único").replace(
        ";Sim;", ";Não;"
    )
    toml = TOML_VALIDO.replace("caixa_disponivel = 61000", "caixa_disponivel = 1000000").replace(
        "financiar = true", "financiar = false"
    )
    arquivo, config = _arquivos(tmp_path, montar_csv(linha), toml)
    r = runner.invoke(app, ["funil", "--arquivo", str(arquivo), "--config", str(config)], env=ENV)
    assert "R$ 150.000,00 (lance mínimo)" in r.output


def test_agressivo_mostra_folga_e_alertas(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    # caixa necessário de 60.300 não cabe em 58.000, mas cabe com 10% de folga.
    toml = TOML_VALIDO.replace("caixa_disponivel = 61000", "caixa_disponivel = 58000")
    linha = LINHA_OK.replace("1 vaga(s) de garagem", "fração ideal de 50%, sem vaga")
    arquivo, config = _arquivos(tmp_path, montar_csv(linha), toml)
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    r = _invocar_banco(url_teste, "funil")
    assert "0 de 1 imóveis passam" in r.output
    _invocar_banco(url_teste, "perfil", "agressivo")
    r = _invocar_banco(url_teste, "funil")
    assert "1 de 1 imóveis passam" in r.output
    linha_do_imovel = [x for x in r.output.splitlines() if "1000000000001" in x]
    assert len(linha_do_imovel) == 1
    assert "cabe só pela folga" in linha_do_imovel[0]
    assert "fracao_ideal" in linha_do_imovel[0]
    assert "vaga não informada" in linha_do_imovel[0]

    # Contraste: a mesma regra ligada tira o imóvel do funil e some da coluna de alertas.
    r = _invocar_banco(url_teste, "regra", "fracao_ideal", "--ligar")
    assert r.exit_code == 0
    r = _invocar_banco(url_teste, "funil")
    assert "0 de 1 imóveis passam" in r.output
    assert not [x for x in r.output.splitlines() if "1000000000001" in x]
    assert "fracao_ideal 1" in r.output
