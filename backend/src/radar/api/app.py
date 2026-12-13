import secrets
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy.orm import Session, sessionmaker

from radar.api.esquemas import Saude

MENSAGEM_TOKEN = "token ausente ou inválido"


def _exigir_token(token: str) -> Callable[..., None]:
    esperado = token.encode("utf-8")

    def exigir_token(authorization: Annotated[str | None, Header()] = None) -> None:
        partes = (authorization or "").split(" ")
        if len(partes) != 2 or partes[0].lower() != "bearer" or not partes[1]:
            raise HTTPException(status_code=401, detail=MENSAGEM_TOKEN)
        if not secrets.compare_digest(partes[1].encode("utf-8"), esperado):
            raise HTTPException(status_code=401, detail=MENSAGEM_TOKEN)

    return exigir_token


def criar_app(fabrica: sessionmaker[Session], token: str) -> FastAPI:
    """App local da extensão. Sem CORS de propósito: páginas comuns não leem as respostas."""
    if not token:
        raise ValueError("token vazio")
    app = FastAPI(title="radar-leiloes", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.fabrica = fabrica
    exigir_token = Depends(_exigir_token(token))

    @app.get("/saude")
    def saude() -> Saude:
        return Saude(ok=True)

    @app.get("/fila", dependencies=[exigir_token])
    def fila() -> list[dict[str, Any]]:
        return []

    return app
