import logging
import secrets
from collections.abc import AsyncIterator, Callable, Iterator, Mapping
from contextlib import asynccontextmanager, contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from threading import Thread
from typing import Annotated, Any

from fastapi import BackgroundTasks, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    criar_anotacao,
    evitar_lugar,
    fotos_das_ultimas_visitas,
    gravar_configuracao,
    gravar_valor_mercado,
    ler_configuracao,
    lugares_evitados,
    marcar_acompanhado,
    pedir_reverificacao,
    remover_lugar_evitado,
)
from radar.adapters.configuracao import ItemInvalido
from radar.adapters.download_caixa import criar_cliente
from radar.adapters.mapas.consultas import ufs_com_mapa
from radar.api.esquemas import (
    AchadoSaida,
    AcompanharEntrada,
    AnotacaoEntrada,
    ConfiguracaoEntrada,
    ConfiguracaoSaida,
    ContagemSaida,
    DetalheImovelSaida,
    EnvioSaida,
    ImovelSaida,
    InicioSaida,
    ItemFilaSaida,
    LugarEvitadoEntrada,
    LugarEvitadoSaida,
    MelhorOportunidadeSaida,
    MunicipioSaida,
    PerfilEntrada,
    Saude,
    SimulacaoSaida,
    ValorMercadoEntrada,
    VisitaEntrada,
    VisitaSaida,
)
from radar.api.montagem import (
    configuracao_de,
    montar_configuracao,
    montar_detalhe,
    montar_item,
    texto_decimal,
)
from radar.core.configuracao import Configuracao
from radar.core.estado import EstadoImovel
from radar.core.localizacao import ParametrosLocalizacao
from radar.core.municipios import UFS, Municipios
from radar.core.notificacao import Notificador
from radar.core.ordem import OrdemImoveis, chave_de_ordem, quase_passou
from radar.core.pagina import Link
from radar.core.regras import aplicar_perfil
from radar.core.regras_localizacao import LugarEvitado
from radar.core.texto import normalizar_texto
from radar.servicos.avaliacao import (
    ImovelAvaliado,
    avaliar_ativos,
    detalhar_imovel,
)
from radar.servicos.avaliacoes_guardadas import AvaliacoesGuardadas
from radar.servicos.contagem import Guardada
from radar.servicos.documentos import baixar_edital, caminho_da_matricula
from radar.servicos.email import enviar_verificacao, saude_atual
from radar.servicos.fila import montar_fila
from radar.servicos.inicio import (
    abrir_radar,
    contar_oportunidades,
    novidades_atuais,
    novidades_e_novos_na_lista,
)
from radar.servicos.verificacao import ImovelDesconhecido, VisitaRecebida, registrar_visita

MENSAGEM_TOKEN = "token ausente ou inválido"
# Paginação da lista de imóveis (só a tabela usa; o mapa pede a lista inteira).
POR_PAGINA_PADRAO = 50
POR_PAGINA_MAXIMO = 200
MENSAGEM_SEM_CONFIGURACAO = "rode `radar configurar` primeiro"

PREFIXO_DE_VALOR = "Value error, "

_NUMERO_INVALIDO = "número inválido"
_DATA_INVALIDA = "data inválida (use AAAA-MM-DD)"
_FORMATO_INVALIDO = "formato inválido"
_VERDADEIRO_OU_FALSO = "use verdadeiro ou falso"

# Mensagens do Pydantic em português, pelo tipo do erro; `{...}` vem do `ctx` do erro. Tipo fora
# desta lista mantém a mensagem original (os `ValueError` nossos já vêm em português).
MENSAGENS_DE_VALIDACAO: dict[str, str] = {
    "missing": "campo obrigatório",
    "extra_forbidden": "campo desconhecido",
    "less_than_equal": "deve ser no máximo {le}",
    "less_than": "deve ser menor que {lt}",
    "greater_than": "deve ser maior que {gt}",
    "greater_than_equal": "deve ser no mínimo {ge}",
    "decimal_parsing": _NUMERO_INVALIDO,
    "decimal_type": _NUMERO_INVALIDO,
    "float_parsing": _NUMERO_INVALIDO,
    "float_type": _NUMERO_INVALIDO,
    "finite_number": _NUMERO_INVALIDO,
    "int_parsing": "use um número inteiro",
    "int_type": "use um número inteiro",
    "decimal_max_places": "use no máximo {decimal_places} casas decimais",
    "decimal_max_digits": "número grande demais",
    "decimal_whole_digits": "número grande demais",
    "bool_parsing": _VERDADEIRO_OU_FALSO,
    "bool_type": _VERDADEIRO_OU_FALSO,
    "string_type": "deve ser texto",
    "string_too_short": "deve ter pelo menos {min_length} caractere(s)",
    "string_too_long": "deve ter no máximo {max_length} caracteres",
    "too_short": "deve ter pelo menos {min_length} item(ns)",
    "too_long": "deve ter no máximo {max_length} itens",
    "enum": "valor inválido; use {expected}",
    "literal_error": "valor inválido; use {expected}",
    "list_type": "deve ser uma lista",
    "dict_type": _FORMATO_INVALIDO,
    "model_type": _FORMATO_INVALIDO,
    "model_attributes_type": _FORMATO_INVALIDO,
    "date_parsing": _DATA_INVALIDA,
    "date_from_datetime_parsing": _DATA_INVALIDA,
    "date_type": _DATA_INVALIDA,
}

logger = logging.getLogger(__name__)


def _mensagem_de_validacao(item: Mapping[str, Any]) -> str:
    modelo = MENSAGENS_DE_VALIDACAO.get(str(item["type"]))
    if modelo is None:
        return str(item["msg"]).removeprefix(PREFIXO_DE_VALOR)
    # "'a', 'b' or 'c'": o "or" vem do Pydantic, em inglês.
    contexto = {k: str(v).replace(" or ", " ou ") for k, v in (item.get("ctx") or {}).items()}
    try:
        return modelo.format(**contexto)
    except KeyError:
        return str(item["msg"])


def _erro_de_validacao(_: Request, erro: RequestValidationError) -> JSONResponse:
    """422 com `detail` = lista de `{campo, mensagem}`; `campo` é o caminho com pontos
    (`preferencias.percentual_financiado`), sem o prefixo `body`/`query`. JSON malformado
    aponta o `corpo` (o Pydantic poria a posição do caractere no caminho)."""
    detalhes = []
    for item in erro.errors():
        if item["type"] == "json_invalid":
            detalhes.append({"campo": "corpo", "mensagem": "JSON inválido"})
            continue
        caminho = [str(p) for p in item["loc"][1:]]
        detalhes.append(
            {"campo": ".".join(caminho) or "corpo", "mensagem": _mensagem_de_validacao(item)}
        )
    return JSONResponse(status_code=422, content={"detail": detalhes})


def _item_invalido(_: Request, erro: ItemInvalido) -> JSONResponse:
    """422 no campo do item: `("estados", "MG", 0)` vira `preferencias.estados.MG.0` e a chave do
    ITBI vira `custos.itbi_por_municipio.<código>`."""
    primeiro, *resto = erro.caminho
    mensagem = str(erro)
    if primeiro == "estados":
        campo = ".".join(["preferencias", "estados", *(str(p) for p in resto)])
    else:
        campo = ".".join(["custos", "itbi_por_municipio", *(str(p) for p in resto)])
        mensagem = f"{resto[0]}: código não existe na lista do IBGE"
    return JSONResponse(
        status_code=422, content={"detail": [{"campo": campo, "mensagem": mensagem}]}
    )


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


def _localizacao_gravada(sessao: Session) -> ParametrosLocalizacao:
    atual = ler_configuracao(sessao)
    return atual.localizacao if atual is not None else ParametrosLocalizacao()


def _lugar(lugar: LugarEvitado, novo: bool = False) -> LugarEvitadoSaida:
    return LugarEvitadoSaida(
        id=lugar.id,
        uf=lugar.uf,
        cidade=lugar.cidade,
        bairro=lugar.bairro,
        criado_em=lugar.criado_em.isoformat(),
        novo=novo,
    )


@contextmanager
def _imovel_conhecido() -> Iterator[None]:
    try:
        yield
    except ImovelDesconhecido:
        raise HTTPException(status_code=404, detail="imóvel desconhecido") from None


def criar_app(
    fabrica: sessionmaker[Session],
    token: str,
    dados_dir: Path,
    notificador: Notificador,
    link_radar: str | None,
    municipios: Municipios,
    confianca_minima: Decimal = Decimal("0.7"),
    aquecer_ao_subir: bool = False,
) -> FastAPI:
    """App local da extensão. Sem CORS de propósito: páginas comuns não leem as respostas.

    `dados_dir` é a pasta onde os editais baixados em segundo plano são guardados;
    `notificador` e `link_radar` servem ao e-mail sob demanda (sem link: `None`);
    `municipios` é a lista do IBGE (valida os códigos das cidades e sugere as da UF);
    `confianca_minima` é o limiar abaixo do qual a leitura por IA tem confiança baixa;
    `aquecer_ao_subir` avalia a lista assim que a API sobe, para a primeira tela abrir rápido.
    """
    if not token:
        raise ValueError("token vazio")

    @asynccontextmanager
    async def ao_subir(_: FastAPI) -> AsyncIterator[None]:
        if aquecer_ao_subir:
            # Numa thread à parte: a API já responde enquanto a lista é avaliada.
            Thread(target=aquecer, daemon=True).start()
        yield

    app = FastAPI(
        title="radar-leiloes", docs_url=None, redoc_url=None, openapi_url=None, lifespan=ao_subir
    )
    app.state.fabrica = fabrica
    contagem_guardada: Guardada[ContagemSaida] = Guardada()
    avaliacoes = AvaliacoesGuardadas()
    app.add_exception_handler(RequestValidationError, _erro_de_validacao)  # type: ignore[arg-type]
    app.add_exception_handler(ItemInvalido, _item_invalido)  # type: ignore[arg-type]
    exigir_token = Depends(_exigir_token(token))

    def aquecer() -> None:
        """Refaz a avaliação guardada, para a próxima tela não esperar. Falha só fica no log."""
        try:
            with fabrica() as sessao:
                configuracao = ler_configuracao(sessao)
                if configuracao is not None:
                    avaliacoes.avaliar(sessao, configuracao, datetime.now(UTC))
        except Exception:
            logger.exception("falha ao avaliar a lista em segundo plano")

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
        ordem: OrdemImoveis = OrdemImoveis.RELEVANCIA,
        quase_passou_: Annotated[bool | None, Query(alias="quase_passou")] = None,
        novos: bool | None = None,
        uf: Annotated[str | None, Query(pattern=r"^[A-Za-z]{2}$")] = None,
        pagina: Annotated[int | None, Query(ge=1)] = None,
        por_pagina: Annotated[int, Query(ge=1, le=POR_PAGINA_MAXIMO)] = POR_PAGINA_PADRAO,
        *,
        resposta: Response,
    ) -> list[ImovelSaida]:
        with fabrica() as sessao:
            configuracao = _exigir_configuracao(sessao)
            agora = datetime.now(UTC)
            avaliados = avaliacoes.avaliar(sessao, configuracao, agora)
            novas, entraram = novidades_e_novos_na_lista(sessao, avaliados, agora)
            fotos = fotos_das_ultimas_visitas(sessao)
            # Quem entrou e saiu da lista depois não é "novo": só vale quem está na lista agora.
            na_lista = {
                a.resultado.imovel.numero
                for a in avaliados
                if a.estado is not EstadoImovel.SAIU_DA_LISTA
            }
            novos_na_lista = entraram & na_lista
            com_mapa = ufs_com_mapa(sessao.connection())
        alvo = normalizar_texto(cidade) if cidade is not None else None
        escolhidos = [
            a
            for a in avaliados
            if (estado is None or a.estado is estado)
            and (alvo is None or normalizar_texto(a.resultado.imovel.cidade) == alvo)
            and (uf is None or a.resultado.imovel.uf.upper() == uf.upper())
            and (acompanhados is None or a.acompanhado is acompanhados)
            and (quase_passou_ is None or quase_passou(a) is quase_passou_)
            and (novos is None or (a.resultado.imovel.numero in novos_na_lista) is novos)
        ]
        escolhidos.sort(key=lambda a: chave_de_ordem(a, ordem, novos_na_lista))
        # O total vai sempre no cabeçalho; sem `pagina`, a lista vem inteira (o mapa precisa).
        resposta.headers["X-Total-Count"] = str(len(escolhidos))
        if pagina is not None:
            inicio_da_pagina = (pagina - 1) * por_pagina
            escolhidos = escolhidos[inicio_da_pagina : inicio_da_pagina + por_pagina]
        return [
            montar_item(
                a,
                configuracao.regras,
                novas.get(a.resultado.imovel.numero),
                fotos.get(a.resultado.imovel.numero, ()),
                a.resultado.imovel.numero in novos_na_lista,
                ufs_com_mapa=com_mapa,
            )
            for a in escolhidos
        ]

    @app.post("/inicio", dependencies=[exigir_token])
    def inicio() -> InicioSaida:
        with fabrica.begin() as sessao:
            configuracao = _exigir_configuracao(sessao)
            agora = datetime.now(UTC)
            dados = abrir_radar(sessao, configuracao, agora, avaliacoes.avaliar)
            saude = saude_atual(sessao, agora)
            com_mapa = ufs_com_mapa(sessao.connection())
        regras = configuracao.regras

        def saida(itens: list[ImovelAvaliado]) -> list[ImovelSaida]:
            return [
                montar_item(
                    a,
                    regras,
                    dados.marcas.get(a.resultado.imovel.numero),
                    dados.fotos.get(a.resultado.imovel.numero, ()),
                    ufs_com_mapa=com_mapa,
                )
                for a in itens
            ]

        return InicioSaida(
            desde=dados.desde,
            melhores=saida(dados.melhores),
            novidades=saida(dados.novidades),
            aviso_saude=saude.texto if saude.alerta else None,
        )

    @app.get("/inicio/contagem", dependencies=[exigir_token])
    def contagem() -> ContagemSaida:
        with fabrica() as sessao:
            agora = datetime.now(UTC)
            return contagem_guardada.obter(sessao, agora, lambda: _contar(sessao, agora))

    def _contar(sessao: Session, agora: datetime) -> ContagemSaida:
        novas = contar_oportunidades(
            sessao, _exigir_configuracao(sessao), agora, avaliacoes.avaliar
        )
        if not novas:
            return ContagemSaida(oportunidades_novas=0, melhor=None)
        imovel = novas[0].resultado.imovel
        return ContagemSaida(
            oportunidades_novas=len(novas),
            melhor=MelhorOportunidadeSaida(
                cidade=imovel.cidade, uf=imovel.uf, sobra=texto_decimal(novas[0].resultado.sobra)
            ),
        )

    def detalhe_atualizado(sessao: Session, numero: str) -> DetalheImovelSaida:
        configuracao = _exigir_configuracao(sessao)
        agora = datetime.now(UTC)
        detalhe = detalhar_imovel(
            sessao,
            configuracao,
            numero,
            agora,
            avaliacoes.um(sessao, configuracao, numero, agora),
        )
        if detalhe is None:
            raise HTTPException(status_code=404, detail="imóvel desconhecido")
        local = caminho_da_matricula(sessao, dados_dir, numero)
        novidade = novidades_atuais(sessao, [detalhe.avaliado], agora).get(numero)
        return montar_detalhe(
            detalhe,
            configuracao.regras,
            local,
            confianca_minima,
            novidade,
            preferencias=configuracao.preferencias,
            ufs_com_mapa=ufs_com_mapa(sessao.connection()),
        )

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
    def anotar(
        numero: str, corpo: AnotacaoEntrada, segundo_plano: BackgroundTasks
    ) -> DetalheImovelSaida:
        segundo_plano.add_task(aquecer)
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

    @app.post("/email/verificacao", dependencies=[exigir_token])
    def email_da_verificacao() -> EnvioSaida:
        registro = enviar_verificacao(fabrica, notificador, datetime.now(UTC), link_radar)
        return EnvioSaida(ok=registro.ok, assunto=registro.assunto or None, erro=registro.erro)

    @app.get("/configuracao", dependencies=[exigir_token])
    def configuracao_atual() -> ConfiguracaoSaida:
        with fabrica() as sessao:
            return montar_configuracao(_exigir_configuracao(sessao))

    @app.put("/configuracao", dependencies=[exigir_token])
    def gravar(corpo: ConfiguracaoEntrada, segundo_plano: BackgroundTasks) -> ConfiguracaoSaida:
        segundo_plano.add_task(aquecer)
        with fabrica.begin() as sessao:
            nova = configuracao_de(corpo, _localizacao_gravada(sessao), municipios)
            gravar_configuracao(sessao, nova, datetime.now(UTC))
        return montar_configuracao(nova)

    @app.get("/municipios/{uf}", dependencies=[exigir_token])
    def municipios_do_estado(uf: str) -> list[MunicipioSaida]:
        if uf not in UFS:
            raise HTTPException(status_code=404, detail="estado desconhecido")
        return [MunicipioSaida(codigo=m.codigo, nome=m.nome) for m in municipios.do_estado(uf)]

    @app.post("/configuracao/perfil", dependencies=[exigir_token])
    def perfil(corpo: PerfilEntrada, segundo_plano: BackgroundTasks) -> ConfiguracaoSaida:
        segundo_plano.add_task(aquecer)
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
            avaliacao = avaliar_ativos(
                sessao, configuracao_de(corpo, _localizacao_gravada(sessao), municipios)
            )
        if avaliacao is None:
            return SimulacaoSaida(passam=0, total=0)
        passam = sum(1 for r in avaliacao.resultados if r.passou)
        return SimulacaoSaida(passam=passam, total=len(avaliacao.resultados))

    @app.get("/lugares-evitados", dependencies=[exigir_token])
    def listar_lugares() -> list[LugarEvitadoSaida]:
        with fabrica() as sessao:
            return [_lugar(lugar) for lugar in lugares_evitados(sessao)]

    @app.post("/lugares-evitados", dependencies=[exigir_token])
    def evitar(corpo: LugarEvitadoEntrada, segundo_plano: BackgroundTasks) -> LugarEvitadoSaida:
        segundo_plano.add_task(aquecer)
        # "nunca mais este bairro/esta cidade": o mesmo lugar duas vezes devolve o que já existe.
        with fabrica.begin() as sessao:
            lugar, novo = evitar_lugar(
                sessao, corpo.uf, corpo.cidade, corpo.bairro, datetime.now(UTC)
            )
            return _lugar(lugar, novo)

    @app.delete("/lugares-evitados/{id_}", dependencies=[exigir_token], status_code=204)
    def deixar_de_evitar(id_: int) -> Response:
        # Serve de "desfazer" para o toast da página.
        with fabrica.begin() as sessao:
            if not remover_lugar_evitado(sessao, id_):
                raise HTTPException(status_code=404, detail="lugar não está na lista")
        return Response(status_code=204)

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
            links=tuple(Link(texto=x.texto, href=x.href, onclick=x.onclick) for x in corpo.links),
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
