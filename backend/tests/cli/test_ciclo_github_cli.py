from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.download_caixa import criar_cliente
from radar.cli.main import app
from tests.cli import _env, runner
from tests.cli.test_ciclo_cli import AGORA, CSV_RS
from tests.cli.test_coletar import _configurar


class Rede:
    def __init__(self) -> None:
        self.hosts: list[str] = []
        self.lista = httpx.Response(200, content=CSV_RS.decode("iso-8859-1").encode("utf-8"))

    def atender(self, requisicao: httpx.Request) -> httpx.Response:
        self.hosts.append(requisicao.url.host)
        if requisicao.url.host == "raw.githubusercontent.com":
            return self.lista
        if "Lista_imoveis_" in requisicao.url.path:
            return httpx.Response(200, content=CSV_RS)
        return httpx.Response(404)


@pytest.fixture
def rede(monkeypatch: pytest.MonkeyPatch) -> Rede:
    r = Rede()
    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(transport=httpx.MockTransport(r.atender)),
    )
    monkeypatch.setattr("radar.cli.main._agora", lambda: AGORA)
    return r


def _rodar(comando: str, url_teste: str, tmp_path: Path, fonte: str = "github") -> tuple[int, str]:
    env = {**_env(url_teste), "RADAR_NOTIFICADOR": "arquivo", "RADAR_FONTE_LISTA": fonte}
    r = runner.invoke(app, [comando, "--dados-dir", str(tmp_path)], env=env)
    return r.exit_code, r.output


def test_ciclo_pelo_github_nunca_acessa_a_caixa(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, rede: Rede
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    codigo, saida = _rodar("ciclo", url_teste, tmp_path)
    assert codigo == 0, saida
    assert "RS · nova versão" in saida and "e-mail gravado" in saida
    assert set(rede.hosts) == {"raw.githubusercontent.com"}
    codigo, saida = _rodar("ciclo", url_teste, tmp_path)
    assert codigo == 0 and "Nada a fazer: todos os estados já têm lista nova hoje." in saida


def test_ciclo_pelo_github_com_falha_sai_com_1(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, rede: Rede
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    rede.lista = httpx.Response(404)
    codigo, saida = _rodar("ciclo", url_teste, tmp_path)
    assert codigo == 1 and "O GitHub respondeu com status 404" in saida


def test_apoio_baixa_as_matriculas_e_deixa_a_lista_em_paz(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, rede: Rede
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    _rodar("ciclo", url_teste, tmp_path)
    codigo, saida = _rodar("apoio", url_teste, tmp_path)
    assert codigo == 0, saida
    assert "Lista em dia" in saida and "Matrículas:" in saida


def test_apoio_vai_a_caixa_quando_a_lista_parou(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    rede: Rede,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    _rodar("ciclo", url_teste, tmp_path)
    monkeypatch.setattr("radar.cli.main._agora", lambda: AGORA + timedelta(days=5))
    codigo, saida = _rodar("apoio", url_teste, tmp_path)
    assert codigo == 0, saida
    assert "RS · sem mudança" in saida and "venda-imoveis.caixa.gov.br" in rede.hosts


def test_apoio_com_a_fonte_caixa_nao_faz_nada(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, rede: Rede
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    codigo, saida = _rodar("apoio", url_teste, tmp_path, fonte="caixa")
    assert codigo == 0 and "o ciclo já faz" in saida and rede.hosts == []
