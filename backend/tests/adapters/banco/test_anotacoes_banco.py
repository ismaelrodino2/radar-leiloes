from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.modelos import ImovelModelo
from radar.adapters.banco.repositorio import (
    ImovelDesconhecido,
    anotacoes_de_todos,
    anotacoes_do_imovel,
    criar_anotacao,
    gravar_valor_mercado,
    marcar_acompanhado,
    pedidos_de_reverificacao,
    pedir_reverificacao,
)
from radar.core.anotacoes import Ocupacao
from radar.servicos.verificacao import ImovelDesconhecido as ImovelDesconhecidoDoServico
from tests.adapters.banco import T1
from tests.fabricas import AGORA, LINHA_OK, _preparar

NUMERO = "1000000000001"


def test_anotacao_e_valor_de_mercado(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        criar_anotacao(
            s, NUMERO, date(2026, 12, 12), "liguei, está desocupado", Ocupacao.DESOCUPADO, T1
        )
        gravar_valor_mercado(s, NUMERO, Decimal("200000"), T1)
        marcar_acompanhado(s, NUMERO, True)
    with fabrica() as s:
        [a] = anotacoes_do_imovel(s, NUMERO)
        assert a.ocupacao == Ocupacao.DESOCUPADO
        assert a.texto == "liguei, está desocupado" and a.data == date(2026, 12, 12)
        assert a.criada_em == T1
        modelo = s.get(ImovelModelo, NUMERO)
        assert modelo is not None
        assert modelo.acompanhado is True
        assert modelo.valor_mercado == Decimal("200000")
        assert modelo.valor_mercado_em == T1
        assert anotacoes_de_todos(s) == {NUMERO: [a]}


def test_apagar_valor_de_mercado(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        gravar_valor_mercado(s, NUMERO, Decimal("200000"), T1)
        gravar_valor_mercado(s, NUMERO, None, T1)
    with fabrica() as s:
        modelo = s.get(ImovelModelo, NUMERO)
        assert modelo is not None
        assert modelo.valor_mercado is None and modelo.valor_mercado_em is None


def test_imovel_comeca_sem_acompanhar(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica() as s:
        modelo = s.get(ImovelModelo, NUMERO)
        assert modelo is not None and modelo.acompanhado is False
        assert anotacoes_do_imovel(s, NUMERO) == []


def test_anotacoes_em_ordem_de_data_e_criacao(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        criar_anotacao(s, NUMERO, date(2026, 12, 12), "b", None, T1)
        criar_anotacao(s, NUMERO, date(2026, 12, 10), "a", None, T1)
    with fabrica() as s:
        assert [a.texto for a in anotacoes_do_imovel(s, NUMERO)] == ["a", "b"]


def test_pedir_reverificacao(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        pedir_reverificacao(s, NUMERO, AGORA)
    with fabrica() as s:
        assert pedidos_de_reverificacao(s) == {NUMERO: AGORA}


def test_numero_desconhecido(fabrica: sessionmaker[Session]) -> None:
    with pytest.raises(ImovelDesconhecido), fabrica.begin() as s:
        marcar_acompanhado(s, "999", True)
    with pytest.raises(ImovelDesconhecido), fabrica.begin() as s:
        gravar_valor_mercado(s, "999", Decimal("1"), T1)
    with pytest.raises(ImovelDesconhecido), fabrica.begin() as s:
        criar_anotacao(s, "999", date(2026, 12, 12), "x", None, T1)
    with pytest.raises(ImovelDesconhecido), fabrica.begin() as s:
        pedir_reverificacao(s, "999", T1)


def test_e_a_mesma_excecao_do_servico() -> None:
    assert ImovelDesconhecido is ImovelDesconhecidoDoServico
