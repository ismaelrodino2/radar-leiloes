from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class OrigemColeta(StrEnum):
    DOWNLOAD = "download"
    ARQUIVO = "arquivo"


class ResultadoColeta(StrEnum):
    NOVA_VERSAO = "nova_versao"
    SEM_MUDANCA = "sem_mudanca"
    FALHA = "falha"


@dataclass(frozen=True)
class VersaoCsv:
    hash: str
    data_geracao: str | None
    arquivo: str
    criada_em: datetime


@dataclass(frozen=True)
class RegistroColeta:
    iniciada_em: datetime
    origem: OrigemColeta
    resultado: ResultadoColeta
    status_http: int | None = None
    hash_csv: str | None = None
    entraram: int | None = None
    sairam: int | None = None
    alterados: int | None = None
    erro: str | None = None


def proximo_download_liberado(
    ultima_tentativa: datetime | None, agora: datetime, intervalo: timedelta
) -> datetime | None:
    """Devolve quando o próximo download é liberado; None quer dizer "pode baixar agora"."""
    if ultima_tentativa is None:
        return None
    liberado_em = ultima_tentativa + intervalo
    if agora >= liberado_em:
        return None
    return liberado_em
