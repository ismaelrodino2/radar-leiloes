from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import registrar_coleta
from radar.adapters.download_caixa import criar_cliente
from radar.cli.main import app
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from tests.cli import _env, runner
from tests.cli.test_coletar import _configurar
from tests.fabricas import LINHA_OK, montar_csv

LINHA_SC = LINHA_OK.replace("1000000000001", "3000000000001").replace(";RS ;", ";SC ;")
CSV_RS = montar_csv(LINHA_OK)
CSV_SC = montar_csv(LINHA_SC)


def _caixa_por_estado(
    monkeypatch: pytest.MonkeyPatch, respostas: dict[str, httpx.Response]
) -> list[str]:
    """Responde o CSV de cada estado e diz 404 a tudo mais (a matrícula é "indisponível")."""
    pedidos: list[str] = []

    def atender(requisicao: httpx.Request) -> httpx.Response:
        if "Lista_imoveis_" not in requisicao.url.path:
            return httpx.Response(404)
        uf = requisicao.url.path.rsplit("_", 1)[1].removesuffix(".csv")
        pedidos.append(uf)
        return respostas[uf]

    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(transport=httpx.MockTransport(atender)),
    )
    monkeypatch.setattr("radar.cli.main._esperar", lambda pausa: None)
    return pedidos


def _env_arquivo(url_teste: str) -> dict[str, str]:
    return {**_env(url_teste), "RADAR_NOTIFICADOR": "arquivo"}


def _ciclo(url_teste: str, tmp_path: Path) -> tuple[int, str]:
    r = runner.invoke(app, ["ciclo", "--dados-dir", str(tmp_path)], env=_env_arquivo(url_teste))
    return r.exit_code, r.output


# 03h em São Paulo: antes da hora limite, então o e-mail só sai com o ciclo fechado.
AGORA = datetime(2026, 12, 16, 6, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def _relogio(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("radar.cli.main._agora", lambda: AGORA)


def _rs_ja_atualizado_hoje(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as sessao:
        registrar_coleta(
            sessao,
            RegistroColeta(
                AGORA - timedelta(hours=2),
                OrigemColeta.ARQUIVO,
                ResultadoColeta.NOVA_VERSAO,
                uf="RS",
            ),
        )


def test_ciclo_sem_estado_escolhido_recusa(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pedidos = _caixa_por_estado(monkeypatch, {})
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 1 and "Nenhum estado escolhido" in saida
    assert "radar configurar" in saida and pedidos == []


def test_ciclo_baixa_um_estado_e_diz_quem_falta(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS", "SC")
    pedidos = _caixa_por_estado(
        monkeypatch,
        {"RS": httpx.Response(200, content=CSV_RS), "SC": httpx.Response(200, content=CSV_SC)},
    )
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 0, saida
    assert pedidos == ["RS"]
    assert "RS · nova versão" in saida and "Ainda faltam: SC" in saida
    assert list((tmp_path / "emails").glob("*.eml")) == []


def test_ciclo_fecha_e_manda_o_email(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS", "SC")
    _rs_ja_atualizado_hoje(fabrica)
    pedidos = _caixa_por_estado(monkeypatch, {"SC": httpx.Response(200, content=CSV_SC)})
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 0, saida
    assert pedidos == ["SC"]
    assert "e-mail gravado em" in saida
    assert len(list((tmp_path / "emails").glob("*.eml"))) == 1


def test_ciclo_sem_nada_a_fazer(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS", "SC")
    _rs_ja_atualizado_hoje(fabrica)
    pedidos = _caixa_por_estado(monkeypatch, {"SC": httpx.Response(200, content=CSV_SC)})
    _ciclo(url_teste, tmp_path)
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 0, saida
    assert pedidos == ["SC"]
    assert "Nada a fazer: todos os estados já atualizaram hoje e o e-mail de hoje já saiu." in saida
    assert len(list((tmp_path / "emails").glob("*.eml"))) == 1


def test_ciclo_bloqueio_sai_com_codigo_1(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS", "SC")
    _caixa_por_estado(monkeypatch, {"RS": httpx.Response(302, headers={"Location": "/x"})})
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 1
    assert "RS · falha" in saida and "302" in saida
    assert list((tmp_path / "emails").glob("*.eml")) == []


def test_ciclo_adiado_sai_com_codigo_0(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS", "SC")
    _caixa_por_estado(monkeypatch, {"RS": httpx.Response(302, headers={"Location": "/x"})})
    _ciclo(url_teste, tmp_path)
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 0, saida
    assert "adiado" in saida


def test_ciclo_logo_depois_de_outro_download_adia_o_proximo_estado(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS", "SC")
    pedidos = _caixa_por_estado(
        monkeypatch,
        {"RS": httpx.Response(200, content=CSV_RS), "SC": httpx.Response(200, content=CSV_SC)},
    )
    _ciclo(url_teste, tmp_path)
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 0, saida
    assert pedidos == ["RS"]
    assert "SC · adiado: o último download (de outro estado) foi há menos de 60 min" in saida
