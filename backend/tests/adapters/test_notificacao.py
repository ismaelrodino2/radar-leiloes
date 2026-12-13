import smtplib
import ssl
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr

from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.adapters.notificacao.smtp import NotificadorSmtp
from radar.core.notificacao import ErroEnvio, Mensagem


class SmtpFalso:
    instancias: list["SmtpFalso"] = []

    def __init__(
        self, host: str, porta: int, timeout: int = 30, context: ssl.SSLContext | None = None
    ) -> None:
        self.chamadas: list[tuple[Any, ...]] = [("conectar", host, porta)]
        self.contextos: list[ssl.SSLContext | None] = [context]
        SmtpFalso.instancias.append(self)

    def __enter__(self) -> "SmtpFalso":
        return self

    def __exit__(self, *a: object) -> None:
        return None

    def starttls(self, context: ssl.SSLContext | None = None) -> None:
        self.chamadas.append(("starttls",))
        self.contextos.append(context)

    def login(self, usuario: str, senha: str) -> None:
        self.chamadas.append(("login", usuario))

    def send_message(self, mensagem: Any) -> None:
        self.chamadas.append(("enviar", mensagem["Subject"], mensagem["To"]))


class SmtpSslFalso(SmtpFalso):
    def starttls(self, context: ssl.SSLContext | None = None) -> None:
        raise AssertionError("porta 465 não usa starttls")


def _smtp(porta: int = 587, **fabricas: Any) -> NotificadorSmtp:
    return NotificadorSmtp(
        "smtp.exemplo",
        porta,
        "eu",
        SecretStr("segredo"),
        "eu@exemplo",
        "eu@exemplo",
        **fabricas,
    )


def test_smtp_usa_starttls_e_manda() -> None:
    _smtp(fabrica_smtp=SmtpFalso).enviar(Mensagem("Radar: nada mudou", "texto", "<p>html</p>"))
    assert SmtpFalso.instancias[-1].chamadas == [
        ("conectar", "smtp.exemplo", 587),
        ("starttls",),
        ("login", "eu"),
        ("enviar", "Radar: nada mudou", "eu@exemplo"),
    ]


def test_porta_465_usa_ssl_direto() -> None:
    _smtp(465, fabrica_smtp_ssl=SmtpSslFalso).enviar(Mensagem("a", "b", "c"))
    assert SmtpFalso.instancias[-1].chamadas == [
        ("conectar", "smtp.exemplo", 465),
        ("login", "eu"),
        ("enviar", "a", "eu@exemplo"),
    ]


def _verifica_o_certificado(contexto: ssl.SSLContext | None) -> bool:
    return (
        contexto is not None
        and contexto.check_hostname is True
        and contexto.verify_mode == ssl.CERT_REQUIRED
    )


def test_starttls_verifica_o_certificado() -> None:
    _smtp(fabrica_smtp=SmtpFalso).enviar(Mensagem("a", "b", "c"))
    conexao, starttls = SmtpFalso.instancias[-1].contextos
    assert conexao is None and _verifica_o_certificado(starttls)


def test_ssl_direto_verifica_o_certificado() -> None:
    _smtp(465, fabrica_smtp_ssl=SmtpSslFalso).enviar(Mensagem("a", "b", "c"))
    [conexao] = SmtpFalso.instancias[-1].contextos
    assert _verifica_o_certificado(conexao)


@pytest.mark.parametrize(
    "erro",
    [
        UnicodeEncodeError("ascii", "segredo-ç", 8, 9, "segredo"),
        ValueError("valor estranho com segredo"),
    ],
)
def test_erro_de_texto_vira_erro_de_envio_sem_segredo(erro: Exception) -> None:
    class Quebra(SmtpFalso):
        def login(self, usuario: str, senha: str) -> None:
            raise erro

    with pytest.raises(ErroEnvio) as capturado:
        _smtp(fabrica_smtp=Quebra).enviar(Mensagem("a", "b", "c"))
    assert str(capturado.value) == type(erro).__name__


def test_falha_de_login_nao_mostra_a_senha() -> None:
    class Recusa(SmtpFalso):
        def login(self, usuario: str, senha: str) -> None:
            raise smtplib.SMTPAuthenticationError(535, b"bad credentials segredo")

    with pytest.raises(ErroEnvio) as erro:
        _smtp(fabrica_smtp=Recusa).enviar(Mensagem("a", "b", "c"))
    assert "535" in str(erro.value) and "SMTPAuthenticationError" in str(erro.value)
    assert "segredo" not in str(erro.value)


def test_falha_de_rede_vira_erro_de_envio() -> None:
    class SemRede(SmtpFalso):
        def __init__(
            self, host: str, porta: int, timeout: int = 30, context: ssl.SSLContext | None = None
        ) -> None:
            raise ConnectionRefusedError("recusou segredo")

    with pytest.raises(ErroEnvio) as erro:
        _smtp(fabrica_smtp=SemRede).enviar(Mensagem("a", "b", "c"))
    assert "ConnectionRefusedError" in str(erro.value) and "segredo" not in str(erro.value)


def test_mensagem_tem_texto_e_html() -> None:
    capturada: list[Any] = []

    class Captura(SmtpFalso):
        def send_message(self, mensagem: Any) -> None:
            capturada.append(mensagem)

    _smtp(fabrica_smtp=Captura).enviar(Mensagem("Radar: á", "texto simples", "<p>html</p>"))
    [mensagem] = capturada
    assert mensagem.get_content_type() == "multipart/alternative"
    tipos = [p.get_content_type() for p in mensagem.iter_parts()]
    assert tipos == ["text/plain", "text/html"]


def test_arquivo_grava_eml(tmp_path: Path) -> None:
    NotificadorArquivo(tmp_path).enviar(Mensagem("Radar: nada mudou", "texto", "<p>x</p>"))
    [eml] = tmp_path.glob("*.eml")
    assert "Radar: nada mudou" in eml.read_text(encoding="utf-8")
    assert eml.name.endswith("-Radar-nada-mudou.eml")


def test_arquivo_tira_acento_do_nome_e_cria_a_pasta(tmp_path: Path) -> None:
    pasta = tmp_path / "emails"
    NotificadorArquivo(pasta).enviar(Mensagem("Radar: 1 queda de preço", "t", "<p>x</p>"))
    [eml] = pasta.glob("*.eml")
    assert "preco" in eml.name and eml.name.isascii()
