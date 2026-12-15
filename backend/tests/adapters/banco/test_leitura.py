from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.conexao import criar_engine
from radar.adapters.banco.repositorio import quedas_de_preco, sairam_desde
from tests.adapters.banco import T1, _gravar
from tests.fabricas import imovel


def test_quedas_comparam_com_o_preco_anterior(fabrica: sessionmaker[Session]) -> None:
    im = imovel()
    precos = ["150000.00", "140000.00", "145000.00", "130000.00"]
    for i, p in enumerate(precos):
        _gravar(fabrica, "abcd"[i], T1 + timedelta(hours=6 * i), [replace(im, preco=Decimal(p))])
    with fabrica() as s:
        quedas = quedas_de_preco(s, T1)
    assert [(q.preco_antes, q.imovel.preco) for q in quedas] == [
        (Decimal("145000.00"), Decimal("130000.00")),
        (Decimal("150000.00"), Decimal("140000.00")),
    ]
    assert quedas[1].queda_percentual == Decimal("6.67")


def test_queda_fora_da_janela_nao_aparece(fabrica: sessionmaker[Session]) -> None:
    im = imovel()
    _gravar(fabrica, "a", T1, [im])
    _gravar(fabrica, "b", T1 + timedelta(hours=1), [replace(im, preco=Decimal("1.00"))])
    with fabrica() as s:
        assert quedas_de_preco(s, T1 + timedelta(hours=2)) == []


def test_queda_com_registro_anterior_fora_da_janela(fabrica: sessionmaker[Session]) -> None:
    im = imovel()
    _gravar(fabrica, "a", T1, [im])
    _gravar(fabrica, "b", T1 + timedelta(hours=10), [replace(im, preco=Decimal("140000.00"))])
    with fabrica() as s:
        quedas = quedas_de_preco(s, T1 + timedelta(hours=5))  # o registro `entrou` fica antes
    assert [(q.preco_antes, q.imovel.preco) for q in quedas] == [
        (Decimal("150000.00"), Decimal("140000.00"))
    ]


def test_queda_na_volta_compara_com_o_preco_da_saida(fabrica: sessionmaker[Session]) -> None:
    im = imovel()
    _gravar(fabrica, "a", T1, [im])
    _gravar(fabrica, "b", T1 + timedelta(hours=6), [])
    _gravar(fabrica, "c", T1 + timedelta(hours=12), [replace(im, preco=Decimal("120000.00"))])
    with fabrica() as s:
        quedas = quedas_de_preco(s, T1 + timedelta(hours=1))
    assert [(q.preco_antes, q.imovel.preco) for q in quedas] == [
        (Decimal("150000.00"), Decimal("120000.00"))
    ]


def test_sairam_so_quem_continua_fora(fabrica: sessionmaker[Session]) -> None:
    a, b = imovel(numero="1"), imovel(numero="2")
    _gravar(fabrica, "a", T1, [a, b])
    _gravar(fabrica, "b", T1 + timedelta(hours=6), [])
    _gravar(fabrica, "c", T1 + timedelta(hours=12), [b])
    with fabrica() as s:
        assert [r.imovel.numero for r in sairam_desde(s, T1)] == ["1"]


def test_sessao_somente_leitura_recusa_escrita(url_teste: str, engine: Engine) -> None:
    leitura = criar_engine(url_teste, somente_leitura=True)
    try:
        with leitura.connect() as conexao:
            assert conexao.execute(text("SELECT count(*) FROM coletas")).scalar_one() >= 0
        with pytest.raises(DBAPIError, match="read-only"), leitura.begin() as conexao:
            conexao.execute(text("DELETE FROM coletas"))
    finally:
        leitura.dispose()


def test_timeout_do_socket_e_configuravel(url_teste: str) -> None:
    # A carga dos mapas roda consultas de minutos; o resto do Radar fica com 5 s.
    curto, longo = criar_engine(url_teste, timeout_s=1), criar_engine(url_teste, timeout_s=5)
    try:
        with pytest.raises(DBAPIError), curto.connect() as c:
            c.execute(text("SELECT pg_sleep(1.5)"))
        with longo.connect() as c:
            c.execute(text("SELECT pg_sleep(1.5)"))
    finally:
        curto.dispose()
        longo.dispose()
