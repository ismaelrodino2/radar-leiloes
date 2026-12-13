import re
import unicodedata
from datetime import datetime
from pathlib import Path

from radar.adapters.notificacao.smtp import montar_email
from radar.core.notificacao import ErroEnvio, Mensagem


def _nome_seguro(assunto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", assunto).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^A-Za-z0-9]+", "-", sem_acento).strip("-") or "email"


class NotificadorArquivo:
    """Grava o e-mail como `.eml`, para desenvolver sem mandar nada."""

    canal = "arquivo"

    def __init__(self, pasta: Path) -> None:
        self._pasta = pasta
        # Caminho completo do último `.eml` gravado (para a CLI dizer onde foi parar).
        self.ultimo_arquivo: Path | None = None

    def enviar(self, mensagem: Mensagem) -> None:
        email = montar_email(mensagem, "radar@localhost", "voce@localhost")
        nome = f"{datetime.now().strftime('%Y%m%d-%H%M%S')}-{_nome_seguro(mensagem.assunto)}.eml"
        try:
            self._pasta.mkdir(parents=True, exist_ok=True)
            caminho = self._pasta / nome
            caminho.write_bytes(email.as_bytes())
        except OSError as erro:
            raise ErroEnvio(f"{type(erro).__name__} ao gravar o e-mail") from None
        self.ultimo_arquivo = caminho.resolve()
