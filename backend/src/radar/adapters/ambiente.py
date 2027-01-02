from decimal import Decimal
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ARQUIVO_ENV_PADRAO = Path(__file__).resolve().parents[4] / ".env"


class Ambiente(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RADAR_", extra="ignore")

    database_url: str
    database_url_teste: str | None = None
    intervalo_minimo_minutos: int = Field(default=60, ge=1)
    # De onde o `radar ciclo` lê a lista: direto da Caixa ou da cópia pública no GitHub.
    fonte_lista: Literal["caixa", "github"] = "caixa"
    # O `radar ciclo` lê também os lotes do Santander no Mega Leilões, uma vez por dia.
    fonte_mega: bool = False
    # O registro do `radar ciclo` é público (GitHub Actions): só estado, resultado e contagens.
    registro_publico: bool = False
    api_token: str | None = None
    api_porta: int = Field(default=8765, ge=1, le=65535)
    # Pasta dos dados coletados para a API; sem ela, vale a mesma pasta padrão da CLI.
    dados_dir: Path | None = None
    # E-mail: `arquivo` grava .eml em dados/emails/; `smtp` manda de verdade.
    notificador: Literal["arquivo", "smtp"] = "arquivo"
    smtp_host: str | None = None
    smtp_porta: int = Field(default=587, ge=1, le=65535)
    smtp_usuario: str | None = None
    smtp_senha: SecretStr | None = None
    email_remetente: str | None = None
    email_destinatario: str | None = None
    # Vazio = sem link: o e-mail diz para clicar no ícone do Radar no Chrome.
    link_radar: str = "http://radar.localhost/"
    # Comando do Tesseract; pode ser "docker run --rm -i radar-ocr tesseract".
    # Divida com shlex.split(..., posix=False).
    ocr_comando: str = "tesseract"
    # Comando do ogr2ogr (GDAL) que converte os mapas; "{pasta}" vira a pasta dados/mapas.
    # O padrão roda no container, porque o Windows bloqueia as DLLs do GDAL.
    gdal_comando: str = (
        'docker run --rm -v "{pasta}:/mapas" -w /mapas ghcr.io/osgeo/gdal:ubuntu-small-3.13.4 '
        "ogr2ogr"
    )
    # Comando do pg_dump do backup semanal; a senha vai por PGPASSWORD, nunca na linha de comando.
    pg_dump_comando: str = "docker run --rm -e PGPASSWORD postgis/postgis:18-3.6 pg_dump"
    # Geocodificador que acha o ponto do imóvel (`radar localizar`). O público aceita no máximo 1
    # consulta por segundo; troque pela URL de um Nominatim próprio quando houver.
    nominatim_url: str = "https://nominatim.openstreetmap.org"
    # IA: "provedor:modelo". Só o Ollama local recebe o texto completo da matrícula.
    modelo_ia: str = "ollama:qwen3:8b"
    # Com false, configurar um modelo de outro provedor é erro; ligado, o texto sai anonimizado.
    ia_permite_externo: bool = False
    # Modelo mais forte, chamado uma vez quando a confiança da leitura local fica abaixo do limiar.
    # Vazio: sem escalada. Externo, só com `ia_permite_externo` (e o texto sai anonimizado).
    modelo_ia_forte: str | None = None
    ia_confianca_minima: Decimal = Field(default=Decimal("0.7"), ge=0, le=1)
    ollama_url: str = "http://127.0.0.1:11434"
    # Janela de contexto do Ollama (tokens): o padrão dele, 2048, cortaria a matrícula em silêncio.
    ollama_num_ctx: int = Field(default=16384, ge=2048)
    # Quanto esperar a resposta do modelo; o local, só com CPU, leva minutos por documento.
    ia_timeout_s: int = Field(default=600, ge=1)
    # Chave do provedor externo, com o nome que o próprio provedor usa (sem o prefixo RADAR_).
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")
    openai_api_key: SecretStr | None = Field(default=None, validation_alias="OPENAI_API_KEY")
    # Chave do LangSmith (só `radar ia avaliar --langsmith`); também sem o prefixo RADAR_.
    langsmith_api_key: SecretStr | None = Field(default=None, validation_alias="LANGSMITH_API_KEY")

    @field_validator(
        "dados_dir",
        "smtp_host",
        "smtp_usuario",
        "smtp_senha",
        "email_remetente",
        "email_destinatario",
        "anthropic_api_key",
        "openai_api_key",
        "langsmith_api_key",
        "modelo_ia_forte",
        mode="before",
    )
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
