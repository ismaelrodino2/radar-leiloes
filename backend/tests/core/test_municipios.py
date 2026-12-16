from radar.core.municipios import UFS
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO


def test_por_nome_so_na_uf() -> None:
    sp = MUNICIPIOS_EXEMPLO.por_nome("SP", "VILA AURORA")
    rs = MUNICIPIOS_EXEMPLO.por_nome("RS", "vila aurora")
    assert sp is not None and sp.codigo == "3599001"
    assert rs is not None and rs.codigo == "4399001"
    assert MUNICIPIOS_EXEMPLO.por_nome("MG", "Vila Aurora") is None


def test_por_nome_apostrofo_e_acento() -> None:
    santana = MUNICIPIOS_EXEMPLO.por_nome("RS", "SANTANA DO EXEMPLO")
    sao = MUNICIPIOS_EXEMPLO.por_nome("MG", "SAO TESTE")
    assert santana is not None and santana.nome == "Sant'Ana do Exemplo"
    assert sao is not None and sao.codigo == "3199001"


def test_do_estado_ordenado() -> None:
    nomes = [m.nome for m in MUNICIPIOS_EXEMPLO.do_estado("RS")]
    assert nomes == ["Porto Inventado", "Sant'Ana do Exemplo", "Vila Aurora"]


def test_por_codigo() -> None:
    achado = MUNICIPIOS_EXEMPLO.por_codigo("3599002")
    assert achado is not None and achado.nome == "Serra Inventada"
    assert MUNICIPIOS_EXEMPLO.por_codigo("0000000") is None


def test_str_do_municipio() -> None:
    municipio = MUNICIPIOS_EXEMPLO.por_codigo("3599001")
    assert municipio is not None
    assert str(municipio) == "Vila Aurora – SP"


def test_ufs() -> None:
    assert len(UFS) == 27
    assert UFS["RS"] == "43"
    assert list(UFS) == sorted(UFS)


def test_por_nome_com_apostrofo_seguido_de_espaco() -> None:
    achado = MUNICIPIOS_EXEMPLO.por_nome("RS", "SANT' ANA DO EXEMPLO")
    assert achado is not None and achado.codigo == "4399002"


def test_todo_estado_tem_nome() -> None:
    from radar.core.municipios import NOMES_UF, UFS

    assert set(NOMES_UF) == set(UFS)
    assert NOMES_UF["SP"] == "São Paulo"
