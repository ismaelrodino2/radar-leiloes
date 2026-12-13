import secrets
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ler_configuracao
from radar.api.esquemas import AchadoSaida, ItemFilaSaida, Saude, VisitaEntrada, VisitaSaida
from radar.core.pagina import Link
from radar.servicos.fila import montar_fila
from radar.servicos.verificacao import ImovelDesconhecido, VisitaRecebida, registrar_visita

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
    def fila(limite: Annotated[int, Query(ge=1, le=10)] = 10) -> list[ItemFilaSaida]:
        with fabrica() as sessao:
            configuracao = ler_configuracao(sessao)
            if configuracao is None:
                raise HTTPException(status_code=409, detail="rode `radar configurar` primeiro")
            itens = montar_fila(sessao, configuracao, limite)
        return [ItemFilaSaida(numero=i.numero, link=i.link) for i in itens]

    @app.post("/visitas", dependencies=[exigir_token])
    def visitas(corpo: VisitaEntrada) -> VisitaSaida:
        visita = VisitaRecebida(
            numero=corpo.numero,
            url_final=corpo.url_final,
            status=corpo.status,
            texto=corpo.texto,
            links=tuple(Link(texto=x.texto, href=x.href) for x in corpo.links),
            imagens=tuple(corpo.imagens),
            erro=corpo.erro,
        )
        try:
            resposta = registrar_visita(fabrica, visita, datetime.now(UTC))
        except ImovelDesconhecido:
            raise HTTPException(status_code=404, detail="imóvel desconhecido") from None
        return VisitaSaida(
            id=resposta.id,
            estado=resposta.estado,
            achados=[
                AchadoSaida(regra=a.regra, resultado=a.resultado, fonte=a.fonte, nota=a.nota)
                for a in resposta.achados
            ],
        )

    return app
