import pytest

from radar.core.anonimizar import TextoAnonimo, anonimizar, contem_dado_pessoal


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


@pytest.mark.parametrize(
    "cpf",
    ["000. 000. 000-00", "000 000 000 00", "000.000.000- 00", "00000000000", "000.000.000-00"],
)
def test_cpf_com_ruido_de_ocr(cpf: str) -> None:
    r = anonimizar(f"CPF {cpf}, brasileiro")
    assert r.texto == "CPF [CPF], brasileiro" and r.substituicoes == 1


@pytest.mark.parametrize(
    "cnpj", ["00 000 000/0001 00", "00. 000. 000/0001-00", "00000000000100", "00.000.000/0001-00"]
)
def test_cnpj_com_ruido_de_ocr(cnpj: str) -> None:
    r = anonimizar(f"CNPJ {cnpj}.")
    assert r.texto == "CNPJ [CNPJ]." and r.substituicoes == 1


def test_numeros_comuns_ficam() -> None:
    texto = (
        "processo 0001234-56.2010.8.21.0001, valor R$ 123.456,78, área 50,00 m2, matrícula 12.345"
    )
    assert anonimizar(texto) == TextoAnonimo(texto, 0)


@pytest.mark.parametrize(
    "texto, some",
    [
        ("adquirente: FULANO", ["FULANO"]),
        ("adquirente Fulano de Tal, brasileiro", ["Fulano", "Tal"]),
        ("vendedora MARIA D'AVILA SÁ-FILHO, solteira", ["AVILA", "FILHO"]),
        ("casada com FULANO DE TAL e BELTRANA DA SILVA, residentes", ["FULANO", "BELTRANA"]),
        ("filho de FULANO e de MARIA DA SILVA, nascido", ["FULANO", "MARIA", "SILVA"]),
        ("compradora(a) JOSÉ DOS SANTOS", ["JOS", "SANTOS"]),
        ("comprador(a): ANA DE SOUZA", ["ANA", "SOUZA"]),
        ("espólio de JOÃO DA SILVA", ["JOÃO"]),
        ("devedora\nBELTRANA\nDA SILVA", ["BELTRANA"]),
    ],
)
def test_nomes_variados(texto: str, some: list[str]) -> None:
    r = anonimizar(texto)
    assert r.substituicoes >= 1 and "[NOME]" in r.texto
    for parte in some:
        assert parte not in r.texto


def test_nome_nao_atravessa_linha_em_branco() -> None:
    r = anonimizar("adquirente: FULANO DE TAL\n\nAV-7 CANCELAMENTO da penhora")
    assert "AV-7 CANCELAMENTO" in r.texto and "FULANO" not in r.texto


def test_nome_nao_engole_texto_em_minuscula() -> None:
    r = anonimizar("credora: Empresa Exemplo Ltda, com sede em Cidade")
    assert "Empresa" not in r.texto and "com sede em Cidade" in r.texto


@pytest.mark.parametrize(
    "texto",
    [
        "proprietários FULANO DE TAL e BELTRANA DA SILVA, residentes",
        "proprietário(s): FULANO DE TAL e BELTRANA DA SILVA, residentes",
        "adquirentes FULANO DE TAL e BELTRANA DA SILVA, residentes",
        "devedor(es) FULANO DE TAL e BELTRANA DA SILVA, residentes",
        "credores FULANO DE TAL e BELTRANA DA SILVA, residentes",
        "vendedor(es): FULANO DE TAL e BELTRANA DA SILVA, residentes",
    ],
)
def test_marcadores_no_plural(texto: str) -> None:
    r = anonimizar(texto)
    assert "FULANO" not in r.texto and "BELTRANA" not in r.texto, r.texto
    assert "residentes" in r.texto


@pytest.mark.parametrize(
    "marcador",
    [
        "exequente",
        "executado",
        "executada",
        "fiduciante",
        "fiduciantes",
        "devedores fiduciantes",
        "devedor(es) fiduciante(s)",
        "DEVEDOR FIDUCIANTE",
        "transmitente",
        "cedente",
        "cessionário",
        "cessionária",
        "doador",
        "doadora",
        "doador(a)",
        "donatário",
        "donatária",
        "herdeiro",
        "herdeira",
        "herdeiros",
        "inventariante",
        "usufrutuário",
        "usufrutuária",
        "cônjuge",
        "esposa",
        "marido",
        "requerente",
        "requerido",
        "requerida",
        "em favor de",
        "EM FAVOR DE",
    ],
)
def test_marcadores_novos(marcador: str) -> None:
    r = anonimizar(f"{marcador}: FULANO DE TAL, brasileiro")
    assert "FULANO" not in r.texto and "TAL" not in r.texto, r.texto
    assert "[NOME]" in r.texto and "brasileiro" in r.texto


@pytest.mark.parametrize(
    "texto",
    [
        "casado\ncom FULANO DE TAL, brasileiro",
        "em\nfavor de FULANO DE TAL, brasileiro",
        "devedores\nfiduciantes: FULANO DE TAL, brasileiro",
        "Proprietário:FULANO DE TAL, brasileiro",
        "credora ,FULANO DE TAL, brasileiro",
    ],
)
def test_marcador_com_quebra_de_linha_ou_sem_espaco(texto: str) -> None:
    r = anonimizar(texto)
    assert "FULANO" not in r.texto, r.texto
    assert "brasileiro" in r.texto


def test_palavra_que_so_comeca_com_o_marcador_nao_e_marcador() -> None:
    texto = "Credenciamento Exemplo e Maridoca Exemplo"
    assert anonimizar(texto) == TextoAnonimo(texto, 0)


@pytest.mark.parametrize(
    ("texto", "rotulo"),
    [
        ("CPF 000.000.\n000-00, brasileiro", "[CPF]"),
        ("CPF 000\n000 000 00, brasileiro", "[CPF]"),
        ("CNPJ 00.000.000/\n0001-00, brasileiro", "[CNPJ]"),
    ],
)
def test_cpf_e_cnpj_partidos_na_quebra_de_linha(texto: str, rotulo: str) -> None:
    r = anonimizar(texto)
    assert r.texto == f"{texto.split()[0]} {rotulo}, brasileiro", r.texto


@pytest.mark.parametrize(
    "texto",
    ["cpf 00000000000", "CPF 000.000.000-00", "CNPJ 00.000.000/0001-00", "CNPJ 00000000000100"],
)
def test_contem_dado_pessoal_acha_cpf_e_cnpj(texto: str) -> None:
    assert contem_dado_pessoal(texto)


def test_contem_dado_pessoal_nao_acusa_texto_anonimizado() -> None:
    assert not contem_dado_pessoal("R-4 PENHORA")
    assert not contem_dado_pessoal(anonimizar("Adquirente: FULANO, CPF 000.000.000-00").texto)
