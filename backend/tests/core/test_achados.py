from radar.core.achados import Achado, Fonte, ResultadoRegra, combinar
from radar.core.regras import Regra


def test_combinar_fica_o_mais_grave() -> None:
    passou = Achado(Regra.GRAVAME, ResultadoRegra.PASSOU, Fonte.PAGINA)
    achou = Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.MATRICULA_IA)
    nv = Achado(Regra.CONDOMINIO_TRIBUTOS, ResultadoRegra.NAO_VERIFICADO, Fonte.PAGINA)
    assert combinar([passou, achou, nv]) == {
        Regra.GRAVAME: achou,
        Regra.CONDOMINIO_TRIBUTOS: nv,
    }


def test_combinar_nao_verificado_vence_passou_e_empate_fica_o_primeiro() -> None:
    passou = Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.CSV)
    nv = Achado(Regra.OCUPADO, ResultadoRegra.NAO_VERIFICADO, Fonte.PAGINA)
    assert combinar([passou, nv])[Regra.OCUPADO] == nv
    a = Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA)
    b = Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.ANOTACAO)
    assert combinar([a, b])[Regra.GRAVAME] is a


def test_combinar_vazio() -> None:
    assert combinar([]) == {}


def test_fonte_dos_mapas() -> None:
    assert Fonte.MAPAS.value == "mapas públicos"
