"""Duas fontes no mesmo estado: o que é de uma nunca conta como sendo da outra."""

from datetime import timedelta

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    contar_downloads,
    historico_do_imovel,
    imoveis_ativos,
    numeros_fora_da_lista,
    registrar_coleta,
    ultima_coleta,
    ultima_coleta_ok,
    ultima_tentativa_download,
    ultima_versao,
    ultimo_bloqueio,
    ultimo_download,
)
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from radar.core.imovel import FonteImovel
from tests.adapters.banco import T1, _gravar
from tests.fabricas import gravar_do_mega, imovel

MEGA = "MEGA-132893"


def test_imovel_sem_fonte_informada_e_da_caixa() -> None:
    assert imovel().fonte is FonteImovel.CAIXA


def test_ativos_por_fonte_e_de_todas(fabrica: sessionmaker[Session]) -> None:
    _gravar(fabrica, "a", T1, [imovel()])
    do_mega = gravar_do_mega(fabrica, T1, MEGA)
    with fabrica() as s:
        assert set(imoveis_ativos(s)) == {"1000000000001", MEGA}
        assert set(imoveis_ativos(s, "RS")) == {"1000000000001", MEGA}
        assert set(imoveis_ativos(s, "RS", FonteImovel.CAIXA)) == {"1000000000001"}
        assert imoveis_ativos(s, "RS", FonteImovel.MEGA) == {MEGA: do_mega}


def test_historico_guarda_a_fonte(fabrica: sessionmaker[Session]) -> None:
    gravar_do_mega(fabrica, T1, MEGA)
    with fabrica() as s:
        [registro] = historico_do_imovel(s, MEGA)
    assert registro.imovel.fonte is FonteImovel.MEGA


def test_fora_da_lista_por_fonte(fabrica: sessionmaker[Session]) -> None:
    gravar_do_mega(fabrica, T1, MEGA)
    gravar_do_mega(fabrica, T1 + timedelta(hours=1))  # a lista do Mega veio sem ele
    with fabrica() as s:
        assert numeros_fora_da_lista(s, "RS", FonteImovel.MEGA) == {MEGA}
        assert numeros_fora_da_lista(s, "RS", FonteImovel.CAIXA) == set()


def test_ultima_versao_e_da_caixa_se_nao_disser_a_fonte(fabrica: sessionmaker[Session]) -> None:
    _gravar(fabrica, "a", T1, [imovel()])
    gravar_do_mega(fabrica, T1 + timedelta(hours=1), MEGA)
    with fabrica() as s:
        for uf in (None, "RS"):
            caixa, mega = ultima_versao(s, uf), ultima_versao(s, uf, FonteImovel.MEGA)
            assert caixa is not None and caixa.criada_em == T1
            assert caixa.fonte is FonteImovel.CAIXA
            assert mega is not None and mega.fonte is FonteImovel.MEGA


def test_coleta_do_mega_nao_conta_para_a_caixa(fabrica: sessionmaker[Session]) -> None:
    """Nem como coleta boa, nem como tentativa, nem como bloqueio da Caixa."""
    bloqueada = RegistroColeta(
        T1,
        OrigemColeta.DOWNLOAD,
        ResultadoColeta.FALHA,
        status_http=302,
        uf="RS",
        fonte=FonteImovel.MEGA,
    )
    boa = RegistroColeta(
        T1 + timedelta(hours=1),
        OrigemColeta.DOWNLOAD,
        ResultadoColeta.NOVA_VERSAO,
        status_http=200,
        uf="RS",
        fonte=FonteImovel.MEGA,
    )
    with fabrica.begin() as s:
        registrar_coleta(s, bloqueada)
        registrar_coleta(s, boa)
    with fabrica() as s:
        assert ultima_coleta(s, "RS") is None and ultima_coleta_ok(s, "RS") is None
        assert ultima_coleta(s, "RS", FonteImovel.MEGA) == boa
        assert ultima_coleta_ok(s, "RS", FonteImovel.MEGA) == boa
        assert ultima_tentativa_download(s, "RS") is None
        assert ultimo_download(s) is None and ultimo_bloqueio(s) is None
        assert contar_downloads(s, T1 - timedelta(days=7)) == (0, 0)
