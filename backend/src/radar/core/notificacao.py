from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


class ErroEnvio(Exception):
    """O envio falhou. A mensagem nunca traz segredo (senha, token)."""


@dataclass(frozen=True)
class Mensagem:
    assunto: str
    texto: str
    html: str


class Notificador(Protocol):
    def enviar(self, mensagem: Mensagem) -> None:
        """Entrega a mensagem; se falhar, levanta `ErroEnvio`."""
        ...


@dataclass(frozen=True)
class RegistroEnvio:
    tipo: str  # "diario" ou "verificacao"
    enviado_em: datetime
    ok: bool
    assunto: str
    erro: str | None = None
