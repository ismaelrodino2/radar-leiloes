from radar.core.anonimizar import anonimizar


def test_anonimiza_cpf_cnpj_e_nomes() -> None:
    r = anonimizar(
        "Proprietário: FULANO DE TAL, CPF 000.000.000-00, casado com BELTRANA DA SILVA. "
        "Credora: EMPRESA EXEMPLO LTDA, CNPJ 00.000.000/0001-00."
    )
    assert "000.000.000-00" not in r.texto and "00.000.000/0001-00" not in r.texto
    assert "FULANO" not in r.texto and "BELTRANA" not in r.texto
    assert r.texto.count("[NOME]") == 3 and r.substituicoes == 5


def test_nao_mexe_em_texto_sem_dado_pessoal() -> None:
    assert anonimizar("R-4 PENHORA, processo 123.").substituicoes == 0


def test_nome_com_quebra_de_linha_depois_do_marcador() -> None:
    r = anonimizar("adquirente:\nFULANO DE\nTAL, brasileiro")
    assert "FULANO" not in r.texto and "[NOME]" in r.texto
    assert "brasileiro" in r.texto


def test_cpf_sem_pontuacao_e_rg() -> None:
    r = anonimizar("CPF 00000000000 e RG 0000000000 do outorgante")
    assert "00000000000" not in r.texto and "0000000000" not in r.texto
    assert "[CPF]" in r.texto and "[RG]" in r.texto


def test_cnpj_nao_vira_cpf_parcial() -> None:
    r = anonimizar("CNPJ 00.000.000/0001-00")
    assert r.texto == "CNPJ [CNPJ]" and r.substituicoes == 1
