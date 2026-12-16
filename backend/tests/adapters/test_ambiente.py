from pathlib import Path

import pytest

from radar.adapters.ambiente import AmbienteInvalido, carregar_ambiente

VARS = (
    "RADAR_DATABASE_URL",
    "RADAR_DATABASE_URL_TESTE",
    "RADAR_INTERVALO_MINIMO_MINUTOS",
    "RADAR_API_TOKEN",
    "RADAR_API_PORTA",
    "RADAR_DADOS_DIR",
    "RADAR_NOTIFICADOR",
    "RADAR_SMTP_HOST",
    "RADAR_SMTP_PORTA",
    "RADAR_SMTP_USUARIO",
    "RADAR_SMTP_SENHA",
    "RADAR_EMAIL_REMETENTE",
    "RADAR_EMAIL_DESTINATARIO",
    "RADAR_LINK_RADAR",
    "RADAR_OCR_COMANDO",
    "RADAR_IA_TIMEOUT_S",
    "RADAR_NOMINATIM_URL",
    "ANTHROPIC_API_KEY",
    "OPENAI_API_KEY",
    "LANGSMITH_API_KEY",
)
URL = "postgresql+pg8000://u:s@127.0.0.1:5432/radar"


@pytest.fixture(autouse=True)
def _limpa_ambiente(monkeypatch: pytest.MonkeyPatch) -> None:
    for nome in VARS:
        monkeypatch.delenv(nome, raising=False)


def test_le_o_arquivo_env(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"RADAR_DATABASE_URL={URL}\n", encoding="utf-8")
    amb = carregar_ambiente(env)
    assert amb.database_url == URL
    assert amb.database_url_teste is None
    assert amb.intervalo_minimo_minutos == 60
    assert amb.api_token is None
    assert amb.api_porta == 8765


def test_nominatim_publico_por_padrao_e_trocavel(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"RADAR_DATABASE_URL={URL}\n", encoding="utf-8")
    assert carregar_ambiente(env).nominatim_url == "https://nominatim.openstreetmap.org"
    env.write_text(
        f"RADAR_DATABASE_URL={URL}\nRADAR_NOMINATIM_URL=http://127.0.0.1:8080\n", encoding="utf-8"
    )
    assert carregar_ambiente(env).nominatim_url == "http://127.0.0.1:8080"


def test_le_token_e_porta_da_api(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        f"RADAR_DATABASE_URL={URL}\nRADAR_API_TOKEN=abc\nRADAR_API_PORTA=9000\n", encoding="utf-8"
    )
    amb = carregar_ambiente(env)
    assert amb.api_token == "abc"
    assert amb.api_porta == 9000


def test_variavel_de_ambiente_vence_o_arquivo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = tmp_path / ".env"
    env.write_text("RADAR_DATABASE_URL=do-arquivo\n", encoding="utf-8")
    monkeypatch.setenv("RADAR_DATABASE_URL", "do-ambiente")
    assert carregar_ambiente(env).database_url == "do-ambiente"


def test_sem_url_do_banco_explica_o_que_fazer(tmp_path: Path) -> None:
    with pytest.raises(AmbienteInvalido, match=r"RADAR_DATABASE_URL.*\.env\.example"):
        carregar_ambiente(tmp_path / "nao-existe.env")


def test_intervalo_zero_e_invalido(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RADAR_DATABASE_URL", "x")
    monkeypatch.setenv("RADAR_INTERVALO_MINIMO_MINUTOS", "0")
    with pytest.raises(AmbienteInvalido, match="RADAR_INTERVALO_MINIMO_MINUTOS"):
        carregar_ambiente(tmp_path / "nao-existe.env")


def test_dados_dir_e_opcional_e_vem_do_env(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"RADAR_DATABASE_URL={URL}\n", encoding="utf-8")
    assert carregar_ambiente(env).dados_dir is None
    env.write_text(f"RADAR_DATABASE_URL={URL}\nRADAR_DADOS_DIR=/dados\n", encoding="utf-8")
    assert carregar_ambiente(env).dados_dir == Path("/dados")


def test_padroes_do_email(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"RADAR_DATABASE_URL={URL}\n", encoding="utf-8")
    amb = carregar_ambiente(env)
    assert amb.notificador == "arquivo"
    assert amb.smtp_porta == 587
    assert amb.smtp_host is None and amb.smtp_senha is None
    assert amb.link_radar == "http://radar.localhost/"


def test_le_o_smtp_e_esconde_a_senha(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        f"RADAR_DATABASE_URL={URL}\nRADAR_NOTIFICADOR=smtp\nRADAR_SMTP_HOST=smtp.exemplo\n"
        "RADAR_SMTP_PORTA=465\nRADAR_SMTP_SENHA=segredo\nRADAR_SMTP_USUARIO=\n"
        "RADAR_LINK_RADAR=\n",
        encoding="utf-8",
    )
    amb = carregar_ambiente(env)
    assert amb.notificador == "smtp" and amb.smtp_porta == 465
    assert amb.smtp_host == "smtp.exemplo" and amb.smtp_usuario is None
    assert amb.smtp_senha is not None and amb.smtp_senha.get_secret_value() == "segredo"
    assert "segredo" not in repr(amb)
    assert amb.link_radar == ""


def test_chave_da_anthropic_e_o_tempo_do_modelo(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        f"RADAR_DATABASE_URL={URL}\nANTHROPIC_API_KEY=chave-de-teste\nRADAR_IA_TIMEOUT_S=120\n",
        encoding="utf-8",
    )
    amb = carregar_ambiente(env)
    assert amb.anthropic_api_key is not None
    assert amb.anthropic_api_key.get_secret_value() == "chave-de-teste"
    assert "chave-de-teste" not in repr(amb)
    assert amb.ia_timeout_s == 120


def test_sem_chave_da_anthropic_e_tempo_padrao(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"RADAR_DATABASE_URL={URL}\nANTHROPIC_API_KEY=\n", encoding="utf-8")
    amb = carregar_ambiente(env)
    assert amb.anthropic_api_key is None and amb.ia_timeout_s == 600


def test_chave_do_langsmith_e_segredo_e_pode_faltar(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"RADAR_DATABASE_URL={URL}\nLANGSMITH_API_KEY=chave-ls\n", encoding="utf-8")
    amb = carregar_ambiente(env)
    assert amb.langsmith_api_key is not None
    assert amb.langsmith_api_key.get_secret_value() == "chave-ls"
    assert "chave-ls" not in repr(amb)
    env.write_text(f"RADAR_DATABASE_URL={URL}\nLANGSMITH_API_KEY=\n", encoding="utf-8")
    assert carregar_ambiente(env).langsmith_api_key is None


def test_chave_da_openai(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(f"RADAR_DATABASE_URL={URL}\nOPENAI_API_KEY=chave-openai\n", encoding="utf-8")
    amb = carregar_ambiente(env)
    assert amb.openai_api_key is not None
    assert amb.openai_api_key.get_secret_value() == "chave-openai"
    assert "chave-openai" not in repr(amb)
