"""Documentos da Caixa (matrícula e edital): endereços, status e regra de nova tentativa."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

_BASE = "https://venda-imoveis.caixa.gov.br/editais"
_ESPERA_ERRO = timedelta(hours=24)
_ESPERA_INDISPONIVEL = timedelta(days=7)


class TipoDocumento(StrEnum):
    MATRICULA = "matricula"
    EDITAL = "edital"


class StatusDocumento(StrEnum):
    BAIXADO = "baixado"
    INDISPONIVEL = "indisponivel"
    ERRO = "erro"


@dataclass(frozen=True)
class RegistroDocumento:
    """Uma tentativa de baixar um documento (mesmos campos da tabela `documentos`)."""

    numero: str
    tipo: TipoDocumento
    url: str
    status: StatusDocumento
    tentado_em: datetime
    codigo: str | None = None
    arquivo: str | None = None
    tamanho: int | None = None
    status_http: int | None = None
    erro: str | None = None
    texto: str | None = None
    dados: dict[str, Any] | None = None


def url_matricula(uf: str, numero: str) -> str:
    return f"{_BASE}/matricula/{uf}/{numero.zfill(13)}.pdf"


def url_edital(codigo: str) -> str:
    return f"{_BASE}/{codigo}.PDF"


def precisa_baixar(
    ultimo_status: StatusDocumento | None,
    ultima_tentativa: datetime | None,
    agora: datetime,
) -> bool:
    """Baixado nunca repete; erro volta depois de 24 h; indisponível, depois de 7 dias."""
    if ultimo_status is None or ultima_tentativa is None:
        return True
    if ultimo_status == StatusDocumento.BAIXADO:
        return False
    espera = _ESPERA_ERRO if ultimo_status == StatusDocumento.ERRO else _ESPERA_INDISPONIVEL
    return agora - ultima_tentativa >= espera
