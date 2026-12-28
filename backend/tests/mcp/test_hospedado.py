"""O módulo que a hospedagem importa: não conecta ao subir e não depende do .env."""

import importlib
import sys
from datetime import UTC, datetime, timedelta
from types import ModuleType

import anyio
import pytest
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import NullPool

from radar.adapters.ambiente import AmbienteInvalido
from radar.adapters.banco.conexao import criar_engine
from radar.mcp.servidor import _horario


def _importar() -> ModuleType:
    sys.modules.pop("radar.mcp.hospedado", None)
    return importlib.import_module("radar.mcp.hospedado")


def test_importar_nao_abre_conexao(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RADAR_DATABASE_URL", "postgresql://x:y@banco.invalid/z")
    modulo = _importar()
    assert len(anyio.run(modulo.mcp.list_tools)) == 5


def test_sem_a_variavel_falha_sem_ler_o_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RADAR_DATABASE_URL", raising=False)
    with pytest.raises(AmbienteInvalido, match="RADAR_DATABASE_URL"):
        _importar()


def test_responde_com_o_banco(
    url_teste: str, fabrica: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RADAR_DATABASE_URL", url_teste)
    modulo = _importar()

    async def chamar() -> object:
        return (await modulo.mcp.call_tool("ultimas_coletas", {})).structured_content

    assert isinstance(anyio.run(chamar), dict)


def test_sem_pool_nao_guarda_conexao(url_teste: str) -> None:
    assert isinstance(criar_engine(url_teste, sem_pool=True).pool, NullPool)
    assert not isinstance(criar_engine(url_teste).pool, NullPool)


def test_horario_e_sempre_o_de_sao_paulo() -> None:
    texto = _horario(datetime(2026, 12, 24, 15, 0, tzinfo=UTC))
    assert texto == "2026-12-24T12:00:00-03:00"
    assert datetime.fromisoformat(texto).utcoffset() == timedelta(hours=-3)
