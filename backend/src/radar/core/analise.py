from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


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
