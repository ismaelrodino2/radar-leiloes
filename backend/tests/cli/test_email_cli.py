from pathlib import Path

import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ultimos_envios
from radar.cli.main import app
from radar.core.notificacao import Mensagem
from radar.servicos.email import TIPO_DIARIO
from tests.cli import _env, runner

SENHA = "segredo-123"


def _env_smtp(url_teste: str) -> dict[str, str]:
    return {
        **_env(url_teste),
        "RADAR_NOTIFICADOR": "smtp",
        "RADAR_SMTP_HOST": "127.0.0.1",
        "RADAR_SMTP_PORTA": "1",
        "RADAR_SMTP_USUARIO": "eu",
        "RADAR_SMTP_SENHA": SENHA,
        "RADAR_EMAIL_REMETENTE": "a@b",
        "RADAR_EMAIL_DESTINATARIO": "a@b",
    }


def test_email_teste_com_smtp_recusando_nao_mostra_senha(url_teste: str) -> None:
    r = runner.invoke(app, ["email", "teste"], env=_env_smtp(url_teste))
    assert r.exit_code == 1
    assert SENHA not in r.output
    assert "falha no envio" in r.output


def test_email_teste_com_arquivo_diz_onde_gravou(url_teste: str, tmp_path: Path) -> None:
    env = {**_env(url_teste), "RADAR_NOTIFICADOR": "arquivo"}
    r = runner.invoke(app, ["email", "teste", "--dados-dir", str(tmp_path)], env=env)
    assert r.exit_code == 0, r.output
    arquivos = list((tmp_path / "emails").glob("*.eml"))
    assert len(arquivos) == 1
    assert f"gravado em {arquivos[0].resolve()}" in r.output


def test_email_teste_usa_a_pasta_de_dados_do_env(url_teste: str, tmp_path: Path) -> None:
    env = {**_env(url_teste), "RADAR_NOTIFICADOR": "arquivo", "RADAR_DADOS_DIR": str(tmp_path)}
    r = runner.invoke(app, ["email", "teste"], env=env)
    assert r.exit_code == 0, r.output
    [arquivo] = (tmp_path / "emails").glob("*.eml")
    assert f"gravado em {arquivo.resolve()}" in r.output


def test_email_teste_com_smtp_falso_diz_para_quem_foi(
    url_teste: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    enviadas: list[Mensagem] = []

    class Falso:
        def enviar(self, mensagem: Mensagem) -> None:
            enviadas.append(mensagem)

    monkeypatch.setattr("radar.cli.main.criar_notificador", lambda ambiente, dados_dir: Falso())
    r = runner.invoke(app, ["email", "teste"], env=_env_smtp(url_teste))
    assert r.exit_code == 0, r.output
    assert enviadas[0].assunto == "Radar: teste de envio"
    assert "enviado para a@b" in r.output


def test_email_diario_com_arquivo(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    env = {**_env(url_teste), "RADAR_NOTIFICADOR": "arquivo"}
    r = runner.invoke(app, ["email", "diario", "--dados-dir", str(tmp_path)], env=env)
    assert r.exit_code == 0, r.output
    [arquivo] = (tmp_path / "emails").glob("*.eml")
    assert f"e-mail gravado em {arquivo.resolve()} · Radar: nada mudou" in r.output
    assert "e-mail enviado" not in r.output
    with fabrica() as sessao:
        assert [e.tipo for e in ultimos_envios(sessao)] == [TIPO_DIARIO]


def test_email_diario_com_falha_sai_com_1_e_registra(
    fabrica: sessionmaker[Session], url_teste: str
) -> None:
    r = runner.invoke(app, ["email", "diario"], env=_env_smtp(url_teste))
    assert r.exit_code == 1
    assert SENHA not in r.output
    assert "falha no envio:" in r.output
    with fabrica() as sessao:
        (envio,) = ultimos_envios(sessao)
    assert envio.ok is False and envio.erro and SENHA not in envio.erro


def test_email_diario_smtp_incompleto_nomeia_as_variaveis(url_teste: str) -> None:
    env = {**_env(url_teste), "RADAR_NOTIFICADOR": "smtp"}
    r = runner.invoke(app, ["email", "diario"], env=env)
    assert r.exit_code == 1
    assert "RADAR_SMTP_HOST" in r.output and "Traceback" not in r.output


def test_envios_lista_os_registros(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    env = {**_env(url_teste), "RADAR_NOTIFICADOR": "arquivo"}
    runner.invoke(app, ["email", "diario", "--dados-dir", str(tmp_path)], env=env)
    r = runner.invoke(app, ["envios", "--limite", "5"], env=env)
    assert r.exit_code == 0, r.output
    assert "diario" in r.output and "Radar: nada mudou" in r.output
    assert "Canal" in r.output and "arquivo" in r.output


def test_envios_mostra_o_erro_e_nunca_a_senha(
    fabrica: sessionmaker[Session], url_teste: str
) -> None:
    runner.invoke(app, ["email", "diario"], env=_env_smtp(url_teste))
    r = runner.invoke(app, ["envios"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "não" in r.output and SENHA not in r.output
