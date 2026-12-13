from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from radar.core.anotacoes import Ocupacao


class AnaliseFalhou(Exception):
    """A leitura do documento pelo modelo não deu resultado (modelo fora do ar, saída inválida)."""


@dataclass(frozen=True)
class TextoOcr:
    """Texto lido de um PDF escaneado, uma string por página."""

    paginas: tuple[str, ...]
    # 0 a 100: média da confiança das palavras que o OCR reconheceu; None se não leu nenhuma.
    confianca_media: float | None

    @property
    def texto(self) -> str:
        return "\n\n".join(self.paginas)


class Ocr(Protocol):
    def ler_pdf(self, caminho: Path) -> TextoOcr: ...


class TipoOnus(StrEnum):
    PENHORA = "penhora"
    INDISPONIBILIDADE = "indisponibilidade"
    ARROLAMENTO = "arrolamento"
    ACAO_JUDICIAL = "acao_judicial"
    HIPOTECA = "hipoteca"
    USUFRUTO = "usufruto"
    ALIENACAO_FIDUCIARIA = "alienacao_fiduciaria"
    OUTRO = "outro"


@dataclass(frozen=True)
class Onus:
    tipo: TipoOnus
    ato: str | None  # ex.: "R-5", "AV-7"
    cancelado: bool
    trecho: str  # copiado do texto; o core confere se ele existe de fato
    # Trecho da averbação que cancelou o ônus. Só vale com `cancelado=True`, e o core confere
    # que ele existe no texto e fala em cancelamento.
    trecho_cancelamento: str | None = None


@dataclass(frozen=True)
class AnaliseMatricula:
    onus: tuple[Onus, ...]
    fracao_ideal: bool | None
    data_certidao: date | None
    modelo: str


@dataclass(frozen=True)
class AnaliseEdital:
    ocupacao: Ocupacao | None
    trecho: str | None
    modelo: str


class DocumentAnalyzer(Protocol):
    def analisar_matricula(self, texto: str) -> AnaliseMatricula: ...

    def analisar_edital(self, texto: str) -> AnaliseEdital: ...
