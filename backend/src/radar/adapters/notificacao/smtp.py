import smtplib
import ssl
from email.message import EmailMessage
from typing import Any

from pydantic import SecretStr

from radar.core.notificacao import ErroEnvio, Mensagem

PORTA_SSL = 465
TIMEOUT_SEGUNDOS = 30


def montar_email(mensagem: Mensagem, remetente: str, destinatario: str) -> EmailMessage:
    """Texto e HTML na mesma mensagem (`multipart/alternative`)."""
    email = EmailMessage()
    email["Subject"] = mensagem.assunto
    email["From"] = remetente
    email["To"] = destinatario
    email.set_content(mensagem.texto)
    email.add_alternative(mensagem.html, subtype="html")
    return email


class NotificadorSmtp:
    canal = "smtp"

    def __init__(
        self,
        host: str,
        porta: int,
        usuario: str,
        senha: SecretStr,
        remetente: str,
        destinatario: str,
        fabrica_smtp: Any = smtplib.SMTP,
        fabrica_smtp_ssl: Any = smtplib.SMTP_SSL,
    ) -> None:
        self._host = host
        self._porta = porta
        self._usuario = usuario
        self._senha = senha
        self._remetente = remetente
        self._destinatario = destinatario
        self._fabrica_smtp = fabrica_smtp
        self._fabrica_smtp_ssl = fabrica_smtp_ssl

    def enviar(self, mensagem: Mensagem) -> None:
        email = montar_email(mensagem, self._remetente, self._destinatario)
        # Contexto padrão: confere o certificado e o nome do servidor.
        contexto = ssl.create_default_context()
        try:
            if self._porta == PORTA_SSL:
                with self._fabrica_smtp_ssl(
                    self._host, self._porta, timeout=TIMEOUT_SEGUNDOS, context=contexto
                ) as s:
                    s.login(self._usuario, self._senha.get_secret_value())
                    s.send_message(email)
            else:
                with self._fabrica_smtp(self._host, self._porta, timeout=TIMEOUT_SEGUNDOS) as s:
                    s.starttls(context=contexto)
                    s.login(self._usuario, self._senha.get_secret_value())
                    s.send_message(email)
        # ValueError inclui UnicodeError (senha ou endereço com acento, por exemplo).
        except (smtplib.SMTPException, OSError, ValueError) as erro:
            # Só o tipo e o código: o texto do servidor ou do sistema pode citar a senha.
            codigo = getattr(erro, "smtp_code", None)
            detalhe = f" (código {codigo})" if codigo is not None else ""
            raise ErroEnvio(f"{type(erro).__name__}{detalhe}") from None
