from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_medicao
from radar.cli.main import app
from tests.cli import ENV, _arquivos, _invocar_banco, runner
from tests.fabricas import HASH_LINHA_OK, LINHA_OK, MEDICAO_FRACA, TOML_VALIDO, montar_csv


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
    assert "folga de 10%" in r.output and "1 regras ligadas" in r.output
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
        assert r.exit_code == 1 and "uv run python -m radar configurar`" in r.output
        assert "Traceback" not in r.output
    for args in (("perfil", "agressivo"), ("regra", "gravame", "--ligar")):
        r = _invocar_banco(url_teste, *args)
        assert r.exit_code == 1 and "uv run python -m radar configurar`" in r.output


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
    assert "vaga?" in linha_do_imovel[0]

    # Contraste: a mesma regra ligada tira o imóvel do funil e some da coluna de alertas.
    r = _invocar_banco(url_teste, "regra", "fracao_ideal", "--ligar")
    assert r.exit_code == 0
    r = _invocar_banco(url_teste, "funil")
    assert "0 de 1 imóveis passam" in r.output
    assert not [x for x in r.output.splitlines() if "1000000000001" in x]
    assert "fracao_ideal 1" in r.output


def test_configuracao_marca_regras_que_so_valem_para_visitados(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    _invocar_banco(url_teste, "regra", "gravame", "--desligar")
    saida = _invocar_banco(url_teste, "configuracao").output
    assert "gravame: desligada (só nos visitados ou com a matrícula lida por IA)" in saida
    assert "ocupado: ligada (só pelas suas anotações ou pelo edital lido por IA)" in saida
    assert "ainda não avaliada" not in saida
    assert "condominio_tributos: ligada (só nos imóveis visitados)" in saida
    assert "matricula_indisponivel: ligada\n" in saida
    assert "fracao_ideal: ligada\n" in saida
    assert "nao_aceita_financiamento: ligada\n" in saida


def test_configuracao_rotula_folga_e_area_como_parametro_seu(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    saida = _invocar_banco(url_teste, "configuracao").output
    assert "folga do caixa: 0% (parâmetro seu)" in saida
    assert "área mínima: 30 m² (parâmetro seu)" in saida


def test_nomes_aceitam_maiusculas(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    assert _invocar_banco(url_teste, "perfil", "Agressivo").exit_code == 0
    r = _invocar_banco(url_teste, "regra", "GRAVAME", "--ligar")
    assert r.exit_code == 0, r.output


def test_configurar_sem_arquivo_usa_o_toml_padrao(
    fabrica: sessionmaker[Session], url_teste: str
) -> None:
    r = _invocar_banco(url_teste, "configurar")
    assert r.exit_code == 0, r.output
    assert "Preferências e custos gravados no banco." in r.output


def test_funil_mostra_perfil_e_alterado_do_banco(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    r = _invocar_banco(url_teste, "funil")
    assert "Regras: perfil conservador · folga 0% (parâmetro seu)" in r.output
    assert "alterado" not in r.output and "padrão do --arquivo" not in r.output
    _invocar_banco(url_teste, "regra", "ocupado", "--desligar")
    r = _invocar_banco(url_teste, "funil")
    assert "Regras: perfil conservador (alterado) · folga 0% (parâmetro seu)" in r.output


def test_funil_com_config_mantem_as_regras_agressivas_do_banco(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    toml = TOML_VALIDO.replace("caixa_disponivel = 61000", "caixa_disponivel = 58000")
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK), toml)
    _invocar_banco(url_teste, "configurar", "--arquivo", config)
    _invocar_banco(url_teste, "perfil", "agressivo")
    _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    r = _invocar_banco(url_teste, "funil", "--config", config)
    assert r.exit_code == 0, r.output
    assert "1 de 1 imóveis passam" in r.output
    assert "perfil agressivo" in r.output and "folga 10%" in r.output
    linha_do_imovel = [x for x in r.output.splitlines() if "1000000000001" in x]
    assert "cabe só pela folga" in linha_do_imovel[0]


def test_configurar_le_localizacao_do_toml_e_mantem_sem_a_tabela(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    com_tabela = (
        TOML_VALIDO + "\n[localizacao]\nlimite = -3\n\n[localizacao.pontos]\nenchente_dentro = 0\n"
    )
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK), com_tabela)
    assert _invocar_banco(url_teste, "configurar", "--arquivo", config).exit_code == 0
    saida = _invocar_banco(url_teste, "configuracao").output
    assert "nota de localização: limite -3 (parâmetro seu)" in saida
    assert "enchente_dentro: 0 pontos (padrão -1)" in saida

    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    assert _invocar_banco(url_teste, "configurar", "--arquivo", config).exit_code == 0
    saida = _invocar_banco(url_teste, "configuracao").output
    assert "nota de localização: limite -3 (parâmetro seu)" in saida


def test_funil_com_config_sem_localizacao_usa_a_nota_gravada(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    com_limite = TOML_VALIDO + "\n[localizacao]\nlimite = -4\n"
    arquivo, config_banco = _arquivos(tmp_path, montar_csv(LINHA_OK), com_limite)
    _invocar_banco(url_teste, "configurar", "--arquivo", config_banco)
    _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    _invocar_banco(url_teste, "regra", "localizacao_fraca", "--ligar")
    with fabrica.begin() as s:
        gravar_medicao(s, "1000000000001", MEDICAO_FRACA, HASH_LINHA_OK, "v1", datetime.now(UTC))
    sem_tabela = tmp_path / "sem_localizacao.toml"
    sem_tabela.write_text(TOML_VALIDO, encoding="utf-8")
    r = _invocar_banco(url_teste, "funil", "--config", sem_tabela)
    assert r.exit_code == 0, r.output
    assert "1 de 1 imóveis passam" in r.output
