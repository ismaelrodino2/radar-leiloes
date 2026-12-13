import logging
import secrets
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    criar_anotacao,
    gravar_configuracao,
    gravar_valor_mercado,
    ler_configuracao,
    marcar_acompanhado,
    pedir_reverificacao,
)
from radar.adapters.download_caixa import criar_cliente
from radar.api.esquemas import (
    AchadoSaida,
    AcompanharEntrada,
    AnotacaoEntrada,
    ConfiguracaoEntrada,
    ConfiguracaoSaida,
    DetalheImovelSaida,
    ImovelSaida,
    ItemFilaSaida,
    PerfilEntrada,
    Saude,
    SimulacaoSaida,
    ValorMercadoEntrada,
    VisitaEntrada,
    VisitaSaida,
)
from radar.api.montagem import (
    chave_de_ordem,
    configuracao_de,
    montar_configuracao,
    montar_detalhe,
    montar_item,
)
from radar.core.configuracao import Configuracao
from radar.core.estado import EstadoImovel
from radar.core.pagina import Link
from radar.core.regras import aplicar_perfil
from radar.core.texto import normalizar_texto
from radar.servicos.avaliacao import avaliar_ativos, avaliar_com_estado, detalhar_imovel
from radar.servicos.documentos import baixar_edital, caminho_da_matricula
from radar.servicos.fila import montar_fila
from radar.servicos.verificacao import ImovelDesconhecido, VisitaRecebida, registrar_visita

MENSAGEM_TOKEN = "token ausente ou inválido"
MENSAGEM_SEM_CONFIGURACAO = "rode `radar configurar` primeiro"

PREFIXO_DE_VALOR = "Value error, "

logger = logging.getLogger(__name__)


def _erro_de_validacao(_: Request, erro: RequestValidationError) -> JSONResponse:
    """422 com `detail` = lista de `{campo, mensagem}`; `campo` é o caminho com pontos
    (`preferencias.percentual_financiado`), sem o prefixo `body`/`query`."""
    detalhes = []
    for item in erro.errors():
        caminho = [str(p) for p in item["loc"][1:]]
        mensagem = str(item["msg"]).removeprefix(PREFIXO_DE_VALOR)
        detalhes.append({"campo": ".".join(caminho) or "corpo", "mensagem": mensagem})
    return JSONResponse(status_code=422, content={"detail": detalhes})


def _exigir_token(token: str) -> Callable[..., None]:
    esperado = token.encode("utf-8")

    def exigir_token(authorization: Annotated[str | None, Header()] = None) -> None:
        partes = (authorization or "").split(" ")
        if len(partes) != 2 or partes[0].lower() != "bearer" or not partes[1]:
            raise HTTPException(status_code=401, detail=MENSAGEM_TOKEN)
        if not secrets.compare_digest(partes[1].encode("utf-8"), esperado):
            raise HTTPException(status_code=401, detail=MENSAGEM_TOKEN)

    return exigir_token


def _exigir_configuracao(sessao: Session) -> Configuracao:
    configuracao = ler_configuracao(sessao)
    if configuracao is None:
        raise HTTPException(status_code=409, detail=MENSAGEM_SEM_CONFIGURACAO)
    return configuracao


@contextmanager
def _imovel_conhecido() -> Iterator[None]:
    try:
        yield
    except ImovelDesconhecido:
        raise HTTPException(status_code=404, detail="imóvel desconhecido") from None


def criar_app(fabrica: sessionmaker[Session], token: str, dados_dir: Path) -> FastAPI:
    """App local da extensão. Sem CORS de propósito: páginas comuns não leem as respostas.

    `dados_dir` é a pasta onde os editais baixados em segundo plano são guardados.
    """
    if not token:
        raise ValueError("token vazio")
    app = FastAPI(title="radar-leiloes", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.fabrica = fabrica
    app.add_exception_handler(RequestValidationError, _erro_de_validacao)  # type: ignore[arg-type]
    exigir_token = Depends(_exigir_token(token))

    def baixar_edital_em_segundo_plano(numero: str, codigo: str) -> None:
        # Roda depois da resposta. Qualquer falha fica no log: nunca derruba a API.
        try:
            with criar_cliente() as cliente:
                baixar_edital(fabrica, cliente, dados_dir, numero, codigo, datetime.now(UTC))
        except Exception:
            logger.exception("falha ao baixar o edital %s do imóvel %s", codigo, numero)

    @app.get("/saude")
    def saude() -> Saude:
        return Saude(ok=True)

    @app.get("/fila", dependencies=[exigir_token])
    def fila(limite: Annotated[int, Query(ge=1, le=10)] = 10) -> list[ItemFilaSaida]:
        with fabrica() as sessao:
            configuracao = _exigir_configuracao(sessao)
            itens = montar_fila(sessao, configuracao, limite)
        return [ItemFilaSaida(numero=i.numero, link=i.link) for i in itens]

    @app.get("/imoveis", dependencies=[exigir_token])
    def imoveis(
        estado: EstadoImovel | None = None,
        cidade: str | None = None,
        acompanhados: bool | None = None,
    ) -> list[ImovelSaida]:
        with fabrica() as sessao:
            configuracao = _exigir_configuracao(sessao)
            avaliados = avaliar_com_estado(sessao, configuracao, datetime.now(UTC))
        alvo = normalizar_texto(cidade) if cidade is not None else None
        escolhidos = [
            a
            for a in avaliados
            if (estado is None or a.estado is estado)
            and (alvo is None or normalizar_texto(a.resultado.imovel.cidade) == alvo)
            and (acompanhados is None or a.acompanhado is acompanhados)
        ]
        escolhidos.sort(key=chave_de_ordem)
        return [montar_item(a, configuracao.regras) for a in escolhidos]

    def detalhe_atualizado(sessao: Session, numero: str) -> DetalheImovelSaida:
        configuracao = _exigir_configuracao(sessao)
        detalhe = detalhar_imovel(sessao, configuracao, numero, datetime.now(UTC))
        if detalhe is None:
            raise HTTPException(status_code=404, detail="imóvel desconhecido")
        local = caminho_da_matricula(sessao, dados_dir, numero)
        return montar_detalhe(detalhe, configuracao.regras, local)

    @app.get("/imoveis/{numero}", dependencies=[exigir_token])
    def imovel(numero: str) -> DetalheImovelSaida:
        with fabrica() as sessao:
            return detalhe_atualizado(sessao, numero)

    @app.post("/imoveis/{numero}/acompanhar", dependencies=[exigir_token])
    def acompanhar(numero: str, corpo: AcompanharEntrada) -> DetalheImovelSaida:
        with fabrica.begin() as sessao:
            _exigir_configuracao(sessao)
            with _imovel_conhecido():
                marcar_acompanhado(sessao, numero, corpo.acompanhado)
            return detalhe_atualizado(sessao, numero)

    @app.put("/imoveis/{numero}/valor-mercado", dependencies=[exigir_token])
    def valor_de_mercado(numero: str, corpo: ValorMercadoEntrada) -> DetalheImovelSaida:
        with fabrica.begin() as sessao:
            _exigir_configuracao(sessao)
            with _imovel_conhecido():
                gravar_valor_mercado(sessao, numero, corpo.valor, datetime.now(UTC))
            return detalhe_atualizado(sessao, numero)

    @app.post("/imoveis/{numero}/anotacoes", dependencies=[exigir_token])
    def anotar(numero: str, corpo: AnotacaoEntrada) -> DetalheImovelSaida:
        with fabrica.begin() as sessao:
            _exigir_configuracao(sessao)
            with _imovel_conhecido():
                criar_anotacao(
                    sessao, numero, corpo.data, corpo.texto, corpo.ocupacao, datetime.now(UTC)
                )
            return detalhe_atualizado(sessao, numero)

    @app.post("/imoveis/{numero}/reverificar", dependencies=[exigir_token])
    def reverificar(numero: str) -> DetalheImovelSaida:
        with fabrica.begin() as sessao:
            _exigir_configuracao(sessao)
            with _imovel_conhecido():
                pedir_reverificacao(sessao, numero, datetime.now(UTC))
            return detalhe_atualizado(sessao, numero)

    @app.get("/configuracao", dependencies=[exigir_token])
    def configuracao_atual() -> ConfiguracaoSaida:
        with fabrica() as sessao:
            return montar_configuracao(_exigir_configuracao(sessao))

    @app.put("/configuracao", dependencies=[exigir_token])
    def gravar(corpo: ConfiguracaoEntrada) -> ConfiguracaoSaida:
        nova = configuracao_de(corpo)
        with fabrica.begin() as sessao:
            gravar_configuracao(sessao, nova, datetime.now(UTC))
        return montar_configuracao(nova)

    @app.post("/configuracao/perfil", dependencies=[exigir_token])
    def perfil(corpo: PerfilEntrada) -> ConfiguracaoSaida:
        with fabrica.begin() as sessao:
            atual = _exigir_configuracao(sessao)
            regras = aplicar_perfil(corpo.perfil, atual.regras.area_minima_m2)
            nova = replace(atual, regras=regras)
            gravar_configuracao(sessao, nova, datetime.now(UTC))
        return montar_configuracao(nova)

    @app.post("/configuracao/simular", dependencies=[exigir_token])
    def simular(corpo: ConfiguracaoEntrada) -> SimulacaoSaida:
        # Só lê: avalia os imóveis ativos com a configuração enviada e não grava nada.
        with fabrica() as sessao:
            avaliacao = avaliar_ativos(sessao, configuracao_de(corpo))
        if avaliacao is None:
            return SimulacaoSaida(passam=0, total=0)
        passam = sum(1 for r in avaliacao.resultados if r.passou)
        return SimulacaoSaida(passam=passam, total=len(avaliacao.resultados))

    @app.get("/documentos/{numero}/matricula", dependencies=[exigir_token])
    def matricula(numero: str) -> FileResponse:
        with fabrica() as sessao:
            caminho = caminho_da_matricula(sessao, dados_dir, numero)
        if caminho is None:
            raise HTTPException(status_code=404, detail="matrícula não disponível")
        return FileResponse(caminho, media_type="application/pdf")

    @app.post("/visitas", dependencies=[exigir_token])
    def visitas(corpo: VisitaEntrada, segundo_plano: BackgroundTasks) -> VisitaSaida:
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
        if resposta.codigo_edital is not None:
            segundo_plano.add_task(
                baixar_edital_em_segundo_plano, corpo.numero, resposta.codigo_edital
            )
        return VisitaSaida(
            id=resposta.id,
            estado=resposta.estado,
            achados=[
                AchadoSaida(regra=a.regra, resultado=a.resultado, fonte=a.fonte, nota=a.nota)
                for a in resposta.achados
            ],
        )

    return app
