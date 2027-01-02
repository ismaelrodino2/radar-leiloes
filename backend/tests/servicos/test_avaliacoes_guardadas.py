"""A lista avaliada fica na memória da API até algum dado que entra na conta mudar."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Barrier, Thread
from time import sleep
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ler_configuracao
from radar.core.achados import Informativo
from radar.servicos.avaliacao import ImovelAvaliado, avaliar_com_estado, avaliar_sem_marcas
from radar.servicos.avaliacoes_guardadas import AvaliacoesGuardadas
from tests.fabricas import LINHA_OK, _preparar, gravar_do_mega
from tests.servicos.test_contagem import ESCRITAS, NUMERO

OUTRO = "1000000000002"
CONTA = "radar.servicos.avaliacoes_guardadas.avaliar_sem_marcas"
LINHA_OUTRO = LINHA_OK.replace(NUMERO, OUTRO)
AGORA = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
# Estas não entram na avaliação guardada: as marcas são lidas a cada pedido, e a abertura do
# Radar e o pedido de verificar de novo não mudam nenhum imóvel avaliado.
SEM_NOVA_CONTA = {"aberturas", "acompanhado", "valor", "reverificar"}


@pytest.fixture
def contas(monkeypatch: pytest.MonkeyPatch) -> list[int]:
    feitas: list[int] = []
    original = avaliar_sem_marcas

    def contar(*args: Any) -> list[ImovelAvaliado]:
        feitas.append(1)
        return original(*args)

    monkeypatch.setattr(CONTA, contar)
    return feitas


def _avaliar(
    guardadas: AvaliacoesGuardadas, fabrica: sessionmaker[Session], agora: datetime = AGORA
) -> list[ImovelAvaliado]:
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        avaliados = guardadas.avaliar(s, configuracao, agora)
        assert avaliados == avaliar_com_estado(s, configuracao, agora)  # nunca difere do cálculo
    return avaliados


@pytest.mark.parametrize("nome", ESCRITAS)
def test_so_refaz_a_conta_quando_um_dado_dela_muda(
    fabrica: sessionmaker[Session], tmp_path: Path, contas: list[int], nome: str
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], AGORA)
    guardadas = AvaliacoesGuardadas()
    _avaliar(guardadas, fabrica)
    _avaliar(guardadas, fabrica)
    assert len(contas) == 1
    with fabrica.begin() as s:
        s.execute(text(ESCRITAS[nome].replace("'ok', now())", "'baixado', now())")))
    _avaliar(guardadas, fabrica)
    assert len(contas) == (1 if nome in SEM_NOVA_CONTA else 2)


def test_acompanhar_e_valor_de_mercado_aparecem_sem_refazer_a_conta(
    fabrica: sessionmaker[Session], tmp_path: Path, contas: list[int]
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], AGORA)
    guardadas = AvaliacoesGuardadas()
    _avaliar(guardadas, fabrica)
    with fabrica.begin() as s:
        s.execute(
            text(
                "UPDATE imoveis SET acompanhado = true, valor_mercado = 300000 "
                f"WHERE numero = '{NUMERO}'"
            )
        )
    primeiro, segundo = _avaliar(guardadas, fabrica)
    assert (primeiro.acompanhado, primeiro.valor_mercado) == (True, Decimal(300000))
    assert primeiro.desconto_real is not None
    assert (segundo.acompanhado, segundo.valor_mercado) == (False, None)
    with fabrica.begin() as s:
        s.execute(text("UPDATE imoveis SET acompanhado = false, valor_mercado = NULL"))
    assert not any(a.acompanhado or a.desconto_real for a in _avaliar(guardadas, fabrica))
    assert len(contas) == 1


def test_leilao_que_encerra_refaz_a_conta_na_hora(
    fabrica: sessionmaker[Session], tmp_path: Path, contas: list[int]
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], AGORA)
    lote = gravar_do_mega(fabrica, AGORA, "MEGA-1").lote
    assert lote is not None and lote.leilao_em is not None
    guardadas = AvaliacoesGuardadas()
    antes, depois = lote.leilao_em - timedelta(minutes=5), lote.leilao_em + timedelta(minutes=1)

    def encerrado(quando: datetime) -> bool:
        achados = {
            a.resultado.imovel.numero: a.resultado.informativos
            for a in _avaliar(guardadas, fabrica, quando)
        }
        return Informativo.LEILAO_ENCERRADO in achados["MEGA-1"]

    assert [encerrado(antes), encerrado(antes), encerrado(depois), encerrado(depois)] == [
        False,
        False,
        True,
        True,
    ]
    assert len(contas) == 2


def test_pedidos_ao_mesmo_tempo_fazem_uma_conta_so(
    fabrica: sessionmaker[Session],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], AGORA)
    contas: list[int] = []

    def devagar(*args: Any) -> list[ImovelAvaliado]:
        contas.append(1)
        sleep(0.2)
        return avaliar_sem_marcas(*args)

    monkeypatch.setattr(CONTA, devagar)
    guardadas, largada, vistos = AvaliacoesGuardadas(), Barrier(3), []

    def pedir() -> None:
        largada.wait()
        vistos.append(len(_avaliar(guardadas, fabrica)))

    fios = [Thread(target=pedir) for _ in range(3)]
    for fio in fios:
        fio.start()
    for fio in fios:
        fio.join()
    assert (vistos, len(contas)) == ([1, 1, 1], 1)


@pytest.fixture
def linhas_lidas(fabrica: sessionmaker[Session]) -> Iterator[list[int]]:
    """Quantas linhas cada consulta trouxe do banco."""
    lidas: list[int] = []
    motor = fabrica.kw["bind"]
    assert isinstance(motor, Engine)

    def anotar(_c: Any, cursor: Any, *_: Any) -> None:
        lidas.append(cursor.rowcount)

    event.listen(motor, "after_cursor_execute", anotar)
    yield lidas
    event.remove(motor, "after_cursor_execute", anotar)


def test_avaliar_um_imovel_le_so_ele_do_banco(
    fabrica: sessionmaker[Session], tmp_path: Path, linhas_lidas: list[int]
) -> None:
    linhas = [LINHA_OK.replace(NUMERO, f"10000000000{n:02d}") for n in range(1, 31)]
    _preparar(fabrica, tmp_path, linhas, AGORA)
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        todos = avaliar_com_estado(s, configuracao, AGORA)
        linhas_lidas.clear()
        [um] = avaliar_com_estado(s, configuracao, AGORA, [NUMERO])
    assert um == next(a for a in todos if a.resultado.imovel.numero == NUMERO)
    assert max(linhas_lidas) <= 1
