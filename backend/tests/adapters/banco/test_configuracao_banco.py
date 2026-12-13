from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_configuracao, ler_configuracao
from radar.core.configuracao import Configuracao
from radar.core.regras import Perfil, Regra, aplicar_perfil
from tests.fabricas import custos, preferencias, regras

T1 = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)


def test_configuracao_volta_identica(fabrica: sessionmaker[Session]) -> None:
    cfg = Configuracao(
        preferencias(),
        custos(itbi_por_cidade={"Porto Alegre": Decimal("2.5")}),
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
            s, Configuracao(preferencias(cidades=frozenset()), custos(), regras()), T1
        )
    with fabrica() as s:
        lida = ler_configuracao(s)
        assert lida is not None
        assert lida.preferencias.cidades == frozenset()


def test_banco_sem_configuracao(fabrica: sessionmaker[Session]) -> None:
    with fabrica() as s:
        assert ler_configuracao(s) is None
