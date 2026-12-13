import pytest

from radar.core.anonimizar import TextoAnonimo, anonimizar, contem_dado_pessoal
from tests.ia_exemplos import MATRICULA_COM_CERTIDAO, MATRICULA_PENHORA_COM_CNPJ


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
    texto = "processo 0000000, valor R$ 123.456,78, área 50,00 m2, matrícula 12.345, R-4, AV-12"
    assert anonimizar(texto) == TextoAnonimo(texto, 0)


def test_numero_longo_de_processo_vira_numero() -> None:
    # Mais de 10 dígitos seguidos (com separadores folgados) podem ser um CPF ou CNPJ mal lido:
    # mascarar demais é o lado seguro.
    r = anonimizar("processo 0001234-56.2010.8.21.0001, em execução")
    assert r.texto == "processo [NUMERO], em execução" and r.substituicoes == 1


def test_datas_atos_e_matricula_curta_ficam() -> None:
    texto = anonimizar(MATRICULA_COM_CERTIDAO).texto
    for trecho in ("28/08/2026", "04/04/2012", "R-4", "AV-3", "MATRÍCULA Nº 00.000", "nº 0000000"):
        assert trecho in texto
    assert "[NUMERO]" not in texto


# CPFs (fictícios) com separadores que o OCR inventa e que as regras de CPF e CNPJ não pegam.
CPF_MAL_LIDOS = [
    "CPF 000 . 111 . 222 - 33",
    "CPF 000,111,222-33",
    "CPF n 000.111.222/33",
    "cpf 0001112223 3",
]


@pytest.mark.parametrize("texto", CPF_MAL_LIDOS)
def test_contem_dado_pessoal_acha_cpf_com_separador_estranho(texto: str) -> None:
    assert contem_dado_pessoal(texto)


@pytest.mark.parametrize("texto", CPF_MAL_LIDOS)
def test_cpf_com_separador_estranho_e_mascarado(texto: str) -> None:
    r = anonimizar(f"{texto}, brasileiro")
    assert not any(d in r.texto for d in "0123") and "[NUMERO]" in r.texto
    assert not contem_dado_pessoal(r.texto)


@pytest.mark.parametrize("texto", ["CPF 1234", "C.N.P.J.: 0001", "cnpj - 12"])
def test_digitos_logo_depois_de_cpf_ou_cnpj_contam_e_sao_mascarados(texto: str) -> None:
    assert contem_dado_pessoal(texto)
    r = anonimizar(texto)
    assert "[NUMERO]" in r.texto and not contem_dado_pessoal(r.texto)


@pytest.mark.parametrize("numero", ["1000000000001", "0.1000.0000000-01"])
def test_numero_do_imovel_pedido_fica(numero: str) -> None:
    # O número do imóvel na Caixa não é dado pessoal, e a conferência do edital precisa dele.
    texto = f"Imóvel nº {numero}, arrematante com CPF 000,111,222-33."
    r = anonimizar(texto, manter="1000000000001")
    assert r.texto == f"Imóvel nº {numero}, arrematante com CPF [NUMERO]."
    assert not contem_dado_pessoal(r.texto, manter="1000000000001")
    assert contem_dado_pessoal(r.texto)
    assert "[NUMERO]" in anonimizar(texto).texto.split(",")[0]


@pytest.mark.parametrize(
    "texto",
    [
        MATRICULA_COM_CERTIDAO,
        MATRICULA_PENHORA_COM_CNPJ,
        "Proprietário: FULANO, CPF 000.000.000-00 0, RG 0000000 e CNPJ 00.000.000/0001-00 12",
    ],
)
def test_texto_anonimizado_sempre_passa_na_checagem(texto: str) -> None:
    assert not contem_dado_pessoal(anonimizar(texto).texto)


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
    assert not contem_dado_pessoal("Data: 04/04/2012. Matrícula 12.345, processo nº 0000000.")
    assert not contem_dado_pessoal(anonimizar("Adquirente: FULANO, CPF 000.000.000-00").texto)


# Achados numa matrícula real (nomes e números aqui são inventados): nome depois de um verbo,
# sem palavra-marca, mas seguido da qualificação da pessoa.
@pytest.mark.parametrize(
    "texto",
    [
        "VENDEU o imóvel objeto desta matrícula para,\nFULANO DE TAL SOUZA, brasileiro, solteiro",
        "datado de 01.01.2020, - FULANO DE TAL SOUZA, brasileira, casada,\nauxiliar",
        "PENHOROU o imóvel objeto desta matrícula de FULANO DE TAL SOUZA,\nCPF nº [CPF], com",
        "transferido a Fulano de Tal Souza, solteiro, maior, residente",
        "a favor de FULANO DE TAL, viúvo, aposentado",
    ],
)
def test_nome_seguido_da_qualificacao(texto: str) -> None:
    r = anonimizar(texto)
    assert "FULANO" not in r.texto and "Fulano" not in r.texto, r.texto
    assert "[NOME]" in r.texto


def test_qualificacao_nao_engole_o_que_vem_antes() -> None:
    r = anonimizar("PENHOROU o imóvel objeto desta matrícula de FULANO DE TAL, brasileiro")
    assert r.texto.startswith("PENHOROU o imóvel objeto desta matrícula de [NOME], brasileiro")


def test_nome_do_oficial_do_registro() -> None:
    r = anonimizar("Oficial do Registro de Imóveis: Fulano Beltrano Silva\n\nCertidão")
    assert "Fulano" not in r.texto and r.texto.endswith("[NOME]\n\nCertidão")
    # O OCR troca letras: "Ilóveis", "Mpóveis".
    assert "Fulano" not in anonimizar("Oficial do Registro de Ilóveis: Fulano Silva").texto


@pytest.mark.parametrize("marca", ["CI nº", "Cl nº", "C.I. nº", "CI:"])
def test_identidade_escrita_ci(marca: str) -> None:
    r = anonimizar(f"FULANO, {marca}\n10.000.000.00, CPF nº [CPF]")
    assert "10.000.000.00" not in r.texto and "[RG]" in r.texto


@pytest.mark.parametrize(
    "texto",
    [
        "certificado digital em nome de Fulano de Tal Souza, emitido em 01.01.2020",
        "inscrita no CNPJ nº [CNPJ], representada por Fulano Beltrano Silva, CPF nº [CPF]",
        "e Fulano Beltrano Silva, CI nº [RG], CPF nº [CPF]",
        "OFÍCIO DE REGISTRO DE IMÓVEIS\nDr. Fulano Beltrano Silva - Registrador Titular",
        "OFÍCIO DE REGISTRO DE IMÓVEIS\nFulano Beltrano Silva - Oficial Registrador",
        "[NUMERO]\n\nFulano Beltrano Silva - Escrevente Autorizada",
        "e Fulano Beltrano, OAB/RS nº 00.000, CI nº [RG]",
    ],
)
def test_nome_com_papel_ou_representacao(texto: str) -> None:
    r = anonimizar(texto)
    assert "Fulano" not in r.texto, r.texto
    assert "[NOME]" in r.texto
