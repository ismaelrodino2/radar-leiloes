from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_configuracao, ler_configuracao
from radar.core.configuracao import Configuracao
from radar.core.localizacao import PONTOS_PADRAO, Faixa, ParametrosLocalizacao
from radar.core.municipios import Municipio
from radar.core.regras import Perfil, Regra, aplicar_perfil
from tests.fabricas import PORTO_ALEGRE, custos, preferencias, regras

VILA_AURORA_RS = Municipio("4399001", "Vila Aurora", "RS")
VILA_AURORA_SP = Municipio("3599001", "Vila Aurora", "SP")
T1 = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)


def test_configuracao_volta_identica(fabrica: sessionmaker[Session]) -> None:
    cfg = Configuracao(
        preferencias(),
        custos(itbi_por_municipio={PORTO_ALEGRE: Decimal("2.5")}),
        replace(aplicar_perfil(Perfil.AGRESSIVO), ligadas=frozenset({Regra.GRAVAME})),
    )
    with fabrica.begin() as s:
        gravar_configuracao(s, cfg, T1)
    with fabrica() as s:
        assert ler_configuracao(s) == cfg


def test_gravar_de_novo_substitui(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(s, Configuracao(preferencias(), custos(), regras()), T1)
        gravar_configuracao(
            s,
            Configuracao(preferencias(caixa_disponivel=Decimal("1")), custos(), regras()),
            T1,
        )
    with fabrica() as s:
        lida = ler_configuracao(s)
        assert lida is not None
        assert lida.preferencias.caixa_disponivel == Decimal("1")


def test_gravar_em_transacoes_separadas_substitui(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(s, Configuracao(preferencias(), custos(), regras()), T1)
    with fabrica.begin() as s:
        gravar_configuracao(
            s, Configuracao(preferencias(estados={"RS": frozenset()}), custos(), regras()), T1
        )
    with fabrica() as s:
        lida = ler_configuracao(s)
        assert lida is not None
        assert lida.preferencias.estados == {"RS": frozenset()}


def test_banco_sem_configuracao(fabrica: sessionmaker[Session]) -> None:
    with fabrica() as s:
        assert ler_configuracao(s) is None


def test_grava_e_le_parametros_da_localizacao(fabrica: sessionmaker[Session]) -> None:
    parametros = ParametrosLocalizacao(-3, {**PONTOS_PADRAO, Faixa.ENCHENTE_DENTRO: 0})
    cfg = Configuracao(preferencias(), custos(), regras(), parametros)
    with fabrica.begin() as s:
        gravar_configuracao(s, cfg, T1)
    with fabrica() as s:
        lida = ler_configuracao(s)
    assert lida is not None and lida.localizacao == parametros


def test_sem_parametros_gravados_vale_o_padrao(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(s, Configuracao(preferencias(), custos(), regras()), T1)
    with fabrica() as s:
        lida = ler_configuracao(s)
    assert lida is not None and lida.localizacao == ParametrosLocalizacao()


def test_pontos_gravados_antes_de_faixa_nova_ganham_o_padrao(
    fabrica: sessionmaker[Session],
) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(s, Configuracao(preferencias(), custos(), regras()), T1)
        s.execute(
            text(
                "UPDATE configuracao SET localizacao_pontos = "
                """'{"enchente_dentro": 0, "faixa_que_nao_existe": 9}'"""
            )
        )
    with fabrica() as s:
        lida = ler_configuracao(s)
    assert lida is not None
    assert lida.localizacao.pontos == {**PONTOS_PADRAO, Faixa.ENCHENTE_DENTRO: 0}


def test_grava_so_os_pontos_que_mudaram(fabrica: sessionmaker[Session]) -> None:
    # Assim a calibração pode mudar o padrão depois, sem os bancos ficarem presos ao antigo.
    parametros = ParametrosLocalizacao(-2, {**PONTOS_PADRAO, Faixa.ENCHENTE_DENTRO: 0})
    with fabrica.begin() as s:
        gravar_configuracao(s, Configuracao(preferencias(), custos(), regras(), parametros), T1)
    with fabrica() as s:
        gravados = s.execute(text("SELECT localizacao_pontos FROM configuracao")).scalar_one()
    assert gravados == {"enchente_dentro": 0}


def test_configuracao_ida_e_volta_com_dois_estados(fabrica: sessionmaker[Session]) -> None:
    cfg = Configuracao(
        preferencias(estados={"RS": frozenset({VILA_AURORA_RS}), "SP": frozenset()}),
        custos(itbi_por_municipio={VILA_AURORA_SP: Decimal("2"), VILA_AURORA_RS: Decimal("4")}),
        regras(),
    )
    with fabrica.begin() as s:
        gravar_configuracao(s, cfg, T1)
    with fabrica() as s:
        assert ler_configuracao(s) == cfg
