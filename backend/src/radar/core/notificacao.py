from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from radar.core.regras import Regra


class ErroEnvio(Exception):
    """O envio falhou. A mensagem nunca traz segredo (senha, token)."""


@dataclass(frozen=True)
class Mensagem:
    assunto: str
    texto: str
    html: str


class Notificador(Protocol):
    # "arquivo" ou "smtp": o marco do e-mail diário é de cada canal.
    canal: str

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
    canal: str | None = None  # None: envio de antes do registro do canal
    # Só no diário: o maior id de `historico_imoveis` que o resumo leu e as red flags
    # (número, regra) que havia. O próximo diário do mesmo canal parte daqui.
    historico_ate: int | None = None
    red_flags: frozenset[tuple[str, Regra]] | None = None
    # Só no diário: (número, data do leilão em ISO) dos lembretes que foram neste envio.
    lembretes: frozenset[tuple[str, str]] = frozenset()
