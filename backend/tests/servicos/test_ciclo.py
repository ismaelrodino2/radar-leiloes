from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import registrar_coleta
from radar.adapters.download_caixa import ErroDownload
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from radar.core.notificacao import ErroEnvio, Mensagem
from radar.servicos.ciclo import ResultadoRodada, executar_rodada
from tests.fabricas import LINHA_OK, _configurar, montar_csv
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO

HORA = timedelta(minutes=60)
DUAS_HORAS = timedelta(hours=2)
# 03h em São Paulo.
AGORA = datetime(2026, 12, 16, 6, 0, tzinfo=UTC)


def _csv(linha: str) -> bytes:
    """Gerado na véspera do relógio: lista mais velha acenderia o aviso de lista parada."""
    return montar_csv(linha).replace(b"11/12/2026", b"15/12/2026")


CSV_RS = _csv(LINHA_OK)
CSV_SC = _csv(LINHA_OK.replace("1000000000001", "3000000000001").replace(";RS ;", ";SC ;"))
CSV_SP = _csv(LINHA_OK.replace("1000000000001", "2000000000001").replace(";RS ;", ";SP ;"))
CSVS: dict[str, bytes | Exception] = {"RS": CSV_RS, "SC": CSV_SC, "SP": CSV_SP}
BLOQUEIO = ErroDownload("status 302", status_http=302)


class Notificador:
    canal = "arquivo"

    def __init__(self, falhas: int = 0) -> None:
        self.enviadas: list[Mensagem] = []
        self.falhas = falhas

    def enviar(self, mensagem: Mensagem) -> None:
        if self.falhas > 0:
            self.falhas -= 1
            raise ErroEnvio("SMTPServerDisconnected")
        self.enviadas.append(mensagem)


class Ambiente:
    """Um dia de testes: os estados escolhidos, o que a Caixa responde e o que foi chamado."""

    def __init__(
        self,
        fabrica: sessionmaker[Session],
        pasta: Path,
        ufs: list[str],
        respostas: Mapping[str, bytes | Exception] = CSVS,
        notificador: Notificador | None = None,
    ) -> None:
        self.fabrica = fabrica
        self.pasta = pasta
        self.ufs = ufs
        self.respostas = dict(respostas)
        self.notificador = notificador or Notificador()
        self.baixados: list[str] = []
        self.depois = 0
        _configurar(fabrica, estados={uf: frozenset() for uf in ufs})

    def rodar(self, agora: datetime) -> ResultadoRodada:
        def baixar(uf: str) -> bytes:
            self.baixados.append(uf)
            resposta = self.respostas[uf]
            if isinstance(resposta, Exception):
                raise resposta
            return resposta

        def depois() -> None:
            self.depois += 1

        return executar_rodada(
            self.fabrica,
            baixar,
            self.ufs,
            MUNICIPIOS_EXEMPLO,
            self.pasta,
            lambda: agora,
            HORA,
            self.notificador,
            None,
            depois,
        )


def test_baixa_so_um_estado_por_rodada_e_nao_manda_email_ainda(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS", "SC"])
    r = a.rodar(AGORA)
    assert a.baixados == ["RS"]
    assert r.pendentes_depois == ("SC",)
    assert r.email is None and a.notificador.enviadas == []
    assert a.depois == 1


def test_segunda_rodada_baixa_o_outro_e_manda_o_email(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS", "SC"])
    a.rodar(AGORA)
    r = a.rodar(AGORA + DUAS_HORAS)
    assert a.baixados == ["RS", "SC"]
    assert r.pendentes_depois == ()
    assert r.email is not None and r.email.ok
    assert len(a.notificador.enviadas) == 1


def test_terceira_rodada_nao_faz_nada(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS", "SC"])
    a.rodar(AGORA)
    a.rodar(AGORA + DUAS_HORAS)
    r = a.rodar(AGORA + 2 * DUAS_HORAS)
    assert r.estado is None and r.email is None
    assert a.baixados == ["RS", "SC"] and a.depois == 2
    assert len(a.notificador.enviadas) == 1


def test_bloqueio_nao_derruba_e_o_mesmo_estado_volta_depois(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS", "SC"], {**CSVS, "RS": BLOQUEIO})
    r1 = a.rodar(AGORA)
    assert r1.estado is not None and r1.estado.relatorio is not None
    assert r1.estado.relatorio.registro.status_http == 302
    assert a.depois == 0
    r2 = a.rodar(AGORA + DUAS_HORAS)  # SC nunca foi tentado: passa na frente de RS
    assert a.baixados == ["RS", "SC"] and r2.pendentes_depois == ("RS",)
    a.respostas["RS"] = CSV_RS
    r3 = a.rodar(AGORA + 2 * DUAS_HORAS)
    assert a.baixados == ["RS", "SC", "RS"]
    assert r3.pendentes_depois == () and r3.email is not None and r3.email.ok


def test_estado_que_falha_sempre_nao_impede_os_outros(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS", "SC", "SP"], {**CSVS, "RS": ErroDownload("rede")})
    for rodada in range(3):
        a.rodar(AGORA + rodada * DUAS_HORAS)
    assert a.baixados == ["RS", "SC", "SP"]


def test_depois_do_limite_o_email_sai_com_quem_ficou_de_fora(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS", "SC"], {**CSVS, "RS": BLOQUEIO})
    r = a.rodar(datetime(2026, 12, 16, 13, 30, tzinfo=UTC))  # 10h30 em São Paulo
    assert r.email is not None and r.email.ok
    assert "não atualizaram hoje: RS, SC" in a.notificador.enviadas[0].texto


def test_email_que_falhou_e_tentado_de_novo(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS"], notificador=Notificador(falhas=1))
    r1 = a.rodar(AGORA)
    assert r1.email is not None and r1.email.ok is False
    r2 = a.rodar(AGORA + DUAS_HORAS)
    assert r2.estado is None
    assert r2.email is not None and r2.email.ok
    assert len(a.notificador.enviadas) == 1


def test_adiada_por_bloqueio_recente_nao_baixa_nem_manda_email_antes_do_limite(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS"])
    with fabrica.begin() as s:
        registrar_coleta(
            s,
            RegistroColeta(
                AGORA - timedelta(minutes=30),
                OrigemColeta.DOWNLOAD,
                ResultadoColeta.FALHA,
                302,
                uf="SC",
            ),
        )
    r = a.rodar(AGORA)
    assert r.estado is not None and r.estado.adiada_ate is not None
    assert a.baixados == [] and a.depois == 0
    assert r.email is None


@pytest.mark.parametrize(
    ("coleta_ok", "baixa"),
    [
        (datetime(2026, 12, 16, 2, 30, tzinfo=UTC), True),  # 23h30 de São Paulo, dia 15
        (datetime(2026, 12, 16, 3, 30, tzinfo=UTC), False),  # 00h30 de São Paulo, dia 16
    ],
)
def test_virada_do_dia_e_a_meia_noite_de_sao_paulo(
    fabrica: sessionmaker[Session], tmp_path: Path, coleta_ok: datetime, baixa: bool
) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS"])
    with fabrica.begin() as s:
        registrar_coleta(
            s,
            RegistroColeta(coleta_ok, OrigemColeta.ARQUIVO, ResultadoColeta.NOVA_VERSAO, uf="RS"),
        )
    a.rodar(datetime(2026, 12, 16, 12, 0, tzinfo=UTC))
    assert a.baixados == (["RS"] if baixa else [])


def test_outro_estado_so_baixa_depois_do_intervalo_do_ultimo_download(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS", "SC"])
    a.rodar(AGORA)
    cedo = a.rodar(AGORA + timedelta(minutes=10))
    assert a.baixados == ["RS"] and a.depois == 1
    assert cedo.estado is not None and cedo.estado.relatorio is None
    assert cedo.estado.adiada_ate == AGORA + HORA
    assert cedo.estado.adiada_por_download_recente
    assert cedo.email is None
    a.rodar(AGORA + HORA)
    assert a.baixados == ["RS", "SC"]


def test_dia_sem_novidade_e_sem_aviso_nao_manda_email(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    a = Ambiente(fabrica, tmp_path, ["RS"])
    primeiro = a.rodar(AGORA - timedelta(days=1))  # novidade: o imóvel entrou; e-mail sai
    assert primeiro.email is not None and primeiro.email.ok
    hoje = a.rodar(AGORA)  # o mesmo CSV: nada mudou
    assert hoje.pendentes_depois == ()
    assert hoje.email is None and hoje.email_dispensado
    assert len(a.notificador.enviadas) == 1
