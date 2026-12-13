from pathlib import Path

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ARQUIVO_ENV_PADRAO = Path(__file__).resolve().parents[4] / ".env"


class Ambiente(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RADAR_", extra="ignore")

    database_url: str
    database_url_teste: str | None = None
    intervalo_minimo_minutos: int = Field(default=60, ge=1)
    api_token: str | None = None
    api_porta: int = Field(default=8765, ge=1, le=65535)
    # Pasta dos dados coletados para a API; sem ela, vale a mesma pasta padrão da CLI.
    dados_dir: Path | None = None

    @field_validator("dados_dir", mode="before")
    @classmethod
    def _vazio_conta_como_ausente(cls, valor: object) -> object:
        return None if valor == "" else valor


class AmbienteInvalido(Exception):
    """Configuração do .env ausente ou inválida; a mensagem já é para o usuário."""


def carregar_ambiente(arquivo_env: Path | None = ARQUIVO_ENV_PADRAO) -> Ambiente:
    try:
        return Ambiente(_env_file=arquivo_env)
    except ValidationError as erro:
        linhas = [f"{'RADAR_' + str(e['loc'][0]).upper()}: {e['msg']}" for e in erro.errors()]
        raise AmbienteInvalido(
            "Configuração inválida. "
            + "; ".join(linhas)
            + ". Copie .env.example para .env na raiz do repositório e ajuste."
        ) from erro
