"""Servidor MCP só de leitura: 5 consultas fixas ao banco do radar."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    contar_downloads,
    historico_do_imovel,
    ler_configuracao,
    sairam_desde,
    ultima_versao,
)
from radar.adapters.banco.repositorio import quedas_de_preco as consultar_quedas
from radar.adapters.banco.repositorio import ultimas_coletas as consultar_coletas
from radar.core.achados import Achado, ResultadoRegra
from radar.core.diagnostico import diagnosticar, explicar
from radar.core.edital import FUSO
from radar.core.estado import EstadoImovel
from radar.core.imovel import Imovel, Modalidade
from radar.core.texto import normalizar_texto
from radar.core.textos import FICA_COM_VOCE, MENSAGEM_BANCO, NAO_VERIFICADO, ROTULO_ESTADO
from radar.servicos.avaliacao import ImovelAvaliado, avaliar_com_estado

AVISO = (
    "Estudo e triagem, não assessoria jurídica nem financeira. "
    "Desconto sobre a avaliação do banco; confira o valor de mercado."
)
MENSAGEM_SEM_CONFIGURACAO = (
    "O banco ainda não tem configuração. Rode `radar configurar` (em backend/) primeiro."
)
MENSAGEM_SEM_COLETA = "Nenhuma coleta no banco ainda. Rode `radar coletar` primeiro."
OBSERVACAO_SFI = "preço é o lance mínimo; o lance final pode ser maior"
OBSERVACAO_VALOR_ALVO = "preço é o valor alvo do vendedor; o lance final pode ser maior"
OBSERVACAO_LANCE = "preço é o lance inicial; o lance final pode ser bem maior"

_registro = logging.getLogger(__name__)
SOMENTE_LEITURA = ToolAnnotations(read_only_hint=True, open_world_hint=False)

DIAS_PADRAO, DIAS_MAXIMO = 7, 90
LIMITE_MAXIMO = 100
JANELA_COLETAS_DIAS = 7


def _dinheiro(valor: Decimal) -> str:
    return f"{valor:.2f}"


def _horario(valor: datetime) -> str:
    return valor.astimezone(FUSO).isoformat(timespec="seconds")


def _validar(nome: str, valor: int, maximo: int) -> None:
    if not 1 <= valor <= maximo:
        raise ToolError(f"`{nome}` precisa estar na faixa de 1 a {maximo} (recebi {valor}).")


def _resposta(
    itens: list[dict[str, Any]], mensagem: str | None = None, **extra: Any
) -> dict[str, Any]:
    resposta: dict[str, Any] = {"itens": itens, **extra, "aviso": AVISO}
    if mensagem is not None and not itens:
        resposta["mensagem"] = mensagem
    return resposta


@contextmanager
def _sessao(fabrica: sessionmaker[Session]) -> Iterator[Session]:
    try:
        with fabrica() as sessao:
            yield sessao
    except SQLAlchemyError as erro:
        _registro.warning("Falha ao ler o banco do radar.", exc_info=erro)
        raise ToolError(MENSAGEM_BANCO) from erro


def _identificacao(imovel: Imovel) -> dict[str, Any]:
    return {
        "numero": imovel.numero,
        "cidade": imovel.cidade,
        "uf": imovel.uf,
        "bairro": imovel.bairro,
        "fonte": imovel.fonte.site,
    }


def _observacao(imovel: Imovel) -> str | None:
    if imovel.lote is not None:
        return OBSERVACAO_LANCE if imovel.lote.valor_alvo is None else OBSERVACAO_VALOR_ALVO
    return OBSERVACAO_SFI if imovel.modalidade is Modalidade.LEILAO_SFI else None


def _dados_do_leilao(imovel: Imovel) -> dict[str, Any]:
    """Só dos lotes de leiloeiro; nos da Caixa, nenhum campo a mais."""
    lote = imovel.lote
    if lote is None:
        return {}
    return {
        "leilao_em": _horario(lote.leilao_em) if lote.leilao_em is not None else None,
        "lance_inicial": _dinheiro(lote.lance_inicial),
    }


def _achado_da_visita(achado: Achado) -> dict[str, Any]:
    return {
        "regra": achado.regra.value,
        "resultado": achado.resultado.value,
        "nota": achado.nota,
    }


def _achados_da_visita(avaliado: ImovelAvaliado) -> list[dict[str, Any]]:
    """Da etapa 2, só o que pede atenção: não passou, ou passou com uma nota a ler."""
    return [
        _achado_da_visita(a)
        for a in avaliado.achados_da_visita
        if a.resultado is not ResultadoRegra.PASSOU or a.nota
    ]


def criar_servidor(fabrica: sessionmaker[Session]) -> MCPServer:
    servidor = MCPServer("radar-leiloes")

    @servidor.tool(annotations=SOMENTE_LEITURA)
    def imoveis_que_cabem(cidade: str | None = None, limite: int = 20) -> dict[str, Any]:
        """Lista os imóveis ativos (da Caixa e do Mega Leilões) que passam no funil e cabem no
        caixa, do menor ao maior caixa necessário; `cidade` filtra. O caixa é o custo da compra
        mais as reservas (dívidas e manutenção). Se nada passa, `diagnostico` diz em que passo os
        imóveis acabaram. Só leitura: não coleta nem grava nada."""
        _validar("limite", limite, LIMITE_MAXIMO)
        with _sessao(fabrica) as sessao:
            configuracao = ler_configuracao(sessao)
            if configuracao is None:
                return _resposta([], MENSAGEM_SEM_CONFIGURACAO)
            versao = ultima_versao(sessao)
            if versao is None:
                return _resposta([], MENSAGEM_SEM_COLETA)
            avaliados = avaliar_com_estado(sessao, configuracao, datetime.now(UTC))
        regras = configuracao.regras
        ligadas = regras.ligadas
        ativos = [av for av in avaliados if av.estado is not EstadoImovel.SAIU_DA_LISTA]
        aprovados = [av for av in ativos if av.resultado.passou]
        extra: dict[str, Any] = {}
        if not aprovados:
            diagnostico = diagnosticar(
                (av.resultado for av in ativos),
                configuracao.preferencias,
                configuracao.custos,
                regras,
            )
            extra["diagnostico"] = list(explicar(diagnostico))
        ha_aprovados = bool(aprovados)
        nome_cidade = (cidade or "").strip()
        alvo = normalizar_texto(nome_cidade)
        if alvo:
            aprovados = [
                av for av in aprovados if normalizar_texto(av.resultado.imovel.cidade) == alvo
            ]
        aprovados.sort(key=lambda av: av.resultado.caixa.total)
        itens = [
            {
                **_identificacao(r.imovel),
                "modalidade": r.imovel.modalidade.value,
                "preco": _dinheiro(r.imovel.preco),
                "avaliacao": _dinheiro(r.imovel.avaliacao),
                "desconto": _dinheiro(r.imovel.desconto),
                "custo_da_compra": _dinheiro(r.caixa.custo_da_compra),
                "reservas": _dinheiro(r.caixa.reservas),
                "caixa_necessario": _dinheiro(r.caixa.total),
                "sobra": _dinheiro(r.sobra),
                "so_pela_folga": r.so_pela_folga,
                "alertas": [a.value for a in av.alertas(ligadas)],
                "red_flags": [
                    {"regra": a.regra.value, "fonte": a.fonte.value, "nota": a.nota}
                    for a in av.red_flags(ligadas)
                ],
                "informativos": [i.value for i in r.informativos],
                "estado": ROTULO_ESTADO[av.estado],
                "verificacao_antiga": av.verificacao_antiga,
                "dados_mudaram": av.dados_mudaram,
                "achados_da_visita": _achados_da_visita(av),
                "observacao": _observacao(r.imovel),
                **_dados_do_leilao(r.imovel),
                "link": r.imovel.link,
            }
            for av in aprovados[:limite]
            for r in [av.resultado]
        ]
        if alvo and not aprovados and ha_aprovados:
            mensagem = f"Nenhum imóvel que passa fica em {nome_cidade}."
        else:
            mensagem = "Nenhum imóvel passa com as preferências atuais."
        return _resposta(
            itens,
            mensagem,
            total=len(aprovados),
            nao_verificado=NAO_VERIFICADO,
            fica_com_voce=FICA_COM_VOCE,
            perfil=regras.perfil.value + (" (alterado)" if regras.alterado else ""),
            data_geracao=versao.data_geracao,
            **extra,
        )

    @servidor.tool(annotations=SOMENTE_LEITURA)
    def quedas_de_preco(dias: int = DIAS_PADRAO, limite: int = 20) -> dict[str, Any]:
        """Lista os imóveis cujo preço caiu nos últimos `dias` dias, cada queda comparada
        com o preço anterior (`total` é a contagem antes do corte de `limite`). Só leitura:
        não coleta nem grava nada."""
        _validar("dias", dias, DIAS_MAXIMO)
        _validar("limite", limite, LIMITE_MAXIMO)
        with _sessao(fabrica) as sessao:
            if ultima_versao(sessao) is None:
                return _resposta([], MENSAGEM_SEM_COLETA)
            quedas = consultar_quedas(sessao, datetime.now(UTC) - timedelta(days=dias))
        itens = [
            {
                **_identificacao(q.imovel),
                "preco_antes": _dinheiro(q.preco_antes),
                "preco_depois": _dinheiro(q.imovel.preco),
                "queda_percentual": _dinheiro(q.queda_percentual),
                "quando": _horario(q.quando),
                "link": q.imovel.link,
            }
            for q in quedas[:limite]
        ]
        return _resposta(
            itens, f"Nenhuma queda de preço nos últimos {dias} dias.", total=len(quedas)
        )

    @servidor.tool(annotations=SOMENTE_LEITURA)
    def historico_de_preco(numero: str) -> dict[str, Any]:
        """Mostra a história de um imóvel pelo número: quando entrou, mudou, saiu ou voltou,
        com preço, avaliação e desconto. Só leitura."""
        numero = numero.strip()
        with _sessao(fabrica) as sessao:
            if ultima_versao(sessao) is None:
                return _resposta([], MENSAGEM_SEM_COLETA)
            registros = historico_do_imovel(sessao, numero)
        itens = [
            {
                "quando": _horario(r.registrado_em),
                "evento": r.evento.value,
                "preco": _dinheiro(r.imovel.preco),
                "avaliacao": _dinheiro(r.imovel.avaliacao),
                "desconto": _dinheiro(r.imovel.desconto),
                "modalidade": r.imovel.modalidade.value,
            }
            for r in registros
        ]
        return _resposta(itens, f"Imóvel {numero} não encontrado no banco.")

    @servidor.tool(annotations=SOMENTE_LEITURA)
    def imoveis_que_sairam(dias: int = DIAS_PADRAO, limite: int = 20) -> dict[str, Any]:
        """Lista os imóveis que saíram da lista (da Caixa ou do Mega) nos últimos `dias`
        dias e ainda estão fora, um item por imóvel, o mais recente primeiro (`total` é a
        contagem antes do corte de `limite`). Só leitura."""
        _validar("dias", dias, DIAS_MAXIMO)
        _validar("limite", limite, LIMITE_MAXIMO)
        with _sessao(fabrica) as sessao:
            if ultima_versao(sessao) is None:
                return _resposta([], MENSAGEM_SEM_COLETA)
            saidas = sairam_desde(sessao, datetime.now(UTC) - timedelta(days=dias))
        vistos: set[str] = set()
        itens: list[dict[str, Any]] = []
        for saida in saidas:  # mais recente primeiro: a primeira ocorrência de cada número vale
            if saida.imovel.numero in vistos:
                continue
            vistos.add(saida.imovel.numero)
            itens.append(
                {
                    **_identificacao(saida.imovel),
                    "ultimo_preco": _dinheiro(saida.imovel.preco),
                    "quando": _horario(saida.registrado_em),
                    "link": saida.imovel.link,
                }
            )
        return _resposta(
            itens[:limite],
            f"Nenhum imóvel saiu da lista nos últimos {dias} dias.",
            total=len(itens),
        )

    @servidor.tool(annotations=SOMENTE_LEITURA)
    def ultimas_coletas(limite: int = 10) -> dict[str, Any]:
        """Mostra as últimas tentativas de coleta e quantos downloads dos últimos 7 dias
        foram bloqueados (HTTP 3xx). Só leitura: não aciona nenhuma coleta."""
        _validar("limite", limite, LIMITE_MAXIMO)
        with _sessao(fabrica) as sessao:
            registros = consultar_coletas(sessao, limite)
            downloads, bloqueados = contar_downloads(
                sessao, datetime.now(UTC) - timedelta(days=JANELA_COLETAS_DIAS)
            )
        itens = [
            {
                "quando": _horario(r.iniciada_em),
                "origem": r.origem.value,
                "fonte": r.fonte.site,
                "uf": r.uf,
                "resultado": r.resultado.value,
                "status_http": r.status_http,
                "entraram": r.entraram,
                "sairam": r.sairam,
                "alterados": r.alterados,
                "erro": r.erro,
            }
            for r in registros
        ]
        return _resposta(
            itens,
            MENSAGEM_SEM_COLETA,
            downloads_7_dias=downloads,
            bloqueados_7_dias=bloqueados,
        )

    return servidor
