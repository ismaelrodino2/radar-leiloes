from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ultimos_envios
from radar.api.app import criar_app
from radar.core.notificacao import ErroEnvio, Mensagem
from radar.servicos.verificacao import registrar_visita
from tests.fabricas import AUTH, LINHA_OK, MUNICIPIOS_API, _preparar, visita
from tests.paginas import LINKS_SFI


class Gravador:
    canal = "arquivo"

    def __init__(self, falhar: bool = False) -> None:
        self.mensagens: list[Mensagem] = []
        self.falhar = falhar

    def enviar(self, mensagem: Mensagem) -> None:
        if self.falhar:
            raise ErroEnvio("recusado")
        self.mensagens.append(mensagem)


def _cliente(fabrica: sessionmaker[Session], notificador: Gravador | None = None) -> TestClient:
    return TestClient(
        criar_app(
            fabrica,
            "segredo",
            Path("dados-nao-usado"),
            notificador or Gravador(),
            None,
            MUNICIPIOS_API,
        )
    )


def test_rota_de_verificacao(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).post("/email/verificacao", headers=AUTH)
    assert r.json() == {"ok": False, "assunto": None, "erro": "nenhuma verificação para enviar"}


def test_rota_exige_token(fabrica: sessionmaker[Session]) -> None:
    assert _cliente(fabrica).post("/email/verificacao").status_code == 401


def test_rota_envia_a_ultima_rodada(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(links=LINKS_SFI), datetime.now(UTC))
    gravador = Gravador()
    r = _cliente(fabrica, gravador).post("/email/verificacao", headers=AUTH)
    corpo = r.json()
    assert corpo["ok"] is True and corpo["erro"] is None
    assert corpo["assunto"] == gravador.mensagens[0].assunto
    with fabrica() as sessao:
        assert [e.ok for e in ultimos_envios(sessao)] == [True]


def test_rota_com_falha_devolve_o_erro(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(links=LINKS_SFI), datetime.now(UTC))
    r = _cliente(fabrica, Gravador(falhar=True)).post("/email/verificacao", headers=AUTH)
    assert r.status_code == 200
    assert r.json()["ok"] is False and r.json()["erro"] == "recusado"


def test_comando_api_com_smtp_incompleto_falha_com_mensagem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from radar.cli.main import app as app_cli
    from tests.cli import ENV, runner

    monkeypatch.setattr("uvicorn.run", lambda *a, **k: None)
    env = {
        **ENV,
        "RADAR_DATABASE_URL": "postgresql+pg8000://u:s@127.0.0.1/x",
        "RADAR_API_TOKEN": "segredo",
        "RADAR_NOTIFICADOR": "smtp",
    }
    r = runner.invoke(app_cli, ["api"], env=env)
    assert r.exit_code == 1 and "RADAR_SMTP_HOST" in r.output and "Traceback" not in r.output
