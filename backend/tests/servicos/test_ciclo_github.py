"""O ciclo que lê a cópia do GitHub, e a reserva que vai à Caixa quando a cópia para."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ultima_versao, ultimas_coletas
from radar.adapters.download_caixa import ErroDownload
from radar.servicos.ciclo import (
    ResultadoRodadaGithub,
    baixar_lista_parada,
    executar_rodada_github,
)
from radar.servicos.coleta import ResultadoEstado
from tests.fabricas import LINHA_OK, _configurar, montar_csv
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO
from tests.servicos.test_ciclo import Notificador

HORA = timedelta(hours=1)
# Quarta, 16/12/2026, 7h em São Paulo.
SETE = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)
ONZE = SETE + 4 * HORA


def _csv(uf: str, data: str, preco: str = "150.000,00") -> bytes:
    prefixo = {"RS": "1", "SC": "3"}[uf]
    linha = LINHA_OK.replace("1000000000001", f"{prefixo}000000000001").replace(";RS ;", f";{uf} ;")
    return montar_csv(linha.replace("150.000,00", preco)).replace(b"11/12/2026", data.encode())


class Copia:
    def __init__(self, fabrica: sessionmaker[Session], pasta: Path, *ufs: str) -> None:
        self.fabrica, self.pasta, self.ufs = fabrica, pasta, list(ufs)
        self.respostas: dict[str, bytes | Exception] = {}
        self.lidos: list[str] = []
        self.notificador = Notificador()
        self.depois = 0
        _configurar(fabrica, estados={uf: frozenset() for uf in ufs})

    def _baixar(self, uf: str) -> bytes:
        self.lidos.append(uf)
        resposta = self.respostas[uf]
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    def ciclo(self, agora: datetime) -> ResultadoRodadaGithub:
        def depois() -> None:
            self.depois += 1

        return executar_rodada_github(
            self.fabrica,
            self._baixar,
            self.ufs,
            MUNICIPIOS_EXEMPLO,
            self.pasta,
            lambda: agora,
            self.notificador,
            None,
            depois,
        )

    def reserva(self, agora: datetime) -> ResultadoEstado | None:
        return baixar_lista_parada(
            self.fabrica,
            self._baixar,
            self.ufs,
            MUNICIPIOS_EXEMPLO,
            self.pasta,
            lambda: agora,
            HORA,
        )


@pytest.fixture
def copia(fabrica: sessionmaker[Session], tmp_path: Path) -> Copia:
    c = Copia(fabrica, tmp_path, "RS", "SC")
    c.respostas = {uf: _csv(uf, "15/12/2026") for uf in ("RS", "SC")}
    return c


def test_le_todos_os_estados_na_mesma_rodada_e_manda_o_email(copia: Copia) -> None:
    r = copia.ciclo(SETE)
    assert copia.lidos == ["RS", "SC"] and copia.depois == 1
    assert [x.registro.resultado for x in r.relatorios] == ["nova_versao", "nova_versao"]
    assert r.email is not None and r.email.ok
    copia.ciclo(ONZE)
    assert copia.lidos == ["RS", "SC"]  # os dois já têm lista nova hoje
    assert len(copia.notificador.enviadas) == 1


def test_lista_de_ontem_nao_fecha_o_dia(copia: Copia) -> None:
    copia.ciclo(SETE - timedelta(days=1))
    antes = len(copia.notificador.enviadas)
    r = copia.ciclo(SETE)  # a lista do dia ainda não saiu
    assert [x.registro.resultado for x in r.relatorios] == ["sem_mudanca", "sem_mudanca"]
    assert r.email is None and not r.email_dispensado
    assert copia.depois == 1
    copia.respostas = {uf: _csv(uf, "16/12/2026", "140.000,00") for uf in ("RS", "SC")}
    assert copia.ciclo(SETE + 2 * HORA).email is not None
    assert len(copia.notificador.enviadas) == antes + 1


def test_sem_lista_nova_depois_das_dez_nao_acusa_ninguem(copia: Copia) -> None:
    copia.ciclo(SETE - timedelta(days=1))
    antes = len(copia.notificador.enviadas)
    r = copia.ciclo(ONZE)
    assert r.email is None and r.email_dispensado
    assert len(copia.notificador.enviadas) == antes


def test_estado_que_falha_nao_impede_os_outros(copia: Copia) -> None:
    copia.respostas["RS"] = ErroDownload("sumiu", status_http=404)
    assert copia.ciclo(SETE).email is None
    assert copia.lidos == ["RS", "SC"]
    r = copia.ciclo(ONZE)
    assert r.email is not None
    primeira = copia.notificador.enviadas[0].texto.split("\n")[0]
    assert "não atualizaram hoje: RS." in primeira and "status 404" in primeira


def test_reserva_nao_vai_a_caixa_com_a_lista_em_dia(copia: Copia) -> None:
    copia.ciclo(SETE)
    copia.lidos.clear()
    assert copia.reserva(ONZE) is None and copia.lidos == []


def test_reserva_baixa_um_estado_por_vez_e_uma_vez_por_dia(copia: Copia) -> None:
    copia.ciclo(SETE)
    copia.lidos.clear()
    sexta = SETE + timedelta(days=2)  # 16, 17 e 18: três dias úteis depois do dia 15
    copia.respostas = {uf: _csv(uf, "17/12/2026") for uf in ("RS", "SC")}
    r = copia.reserva(sexta)
    assert r is not None and r.relatorio is not None and copia.lidos == ["RS"]
    r = copia.reserva(sexta + HORA / 2)
    assert r is not None and r.adiada_por_download_recente and copia.lidos == ["RS"]
    copia.reserva(sexta + 2 * HORA)
    assert copia.lidos == ["RS", "SC"]
    assert copia.reserva(sexta + 4 * HORA) is None
    with copia.fabrica() as s:
        versao = ultima_versao(s, "SC")
        assert versao is not None and versao.data_geracao == "17/12/2026"
        assert ultimas_coletas(s)[0].origem == "download"


def test_reserva_que_falhou_so_tenta_de_novo_no_outro_dia(copia: Copia) -> None:
    copia.ufs = ["RS"]
    copia.respostas["RS"] = ErroDownload("status 302", status_http=302)
    copia.reserva(SETE)  # nunca teve lista: também vale a reserva
    assert copia.reserva(SETE + 3 * HORA) is None and copia.lidos == ["RS"]
    copia.reserva(SETE + timedelta(days=1))
    assert copia.lidos == ["RS", "RS"]
