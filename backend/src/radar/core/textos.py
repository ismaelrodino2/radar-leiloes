"""Textos que a CLI e o servidor MCP mostram igual."""

from radar.core.estado import EstadoImovel
from radar.core.regras import Regra

NAO_VERIFICADO = (
    "Ocupação ainda não é verificada. A matrícula em PDF é baixada de todo imóvel que passa na "
    "etapa 1 (404 da Caixa = indisponível). Gravame, condomínio/tributos e o link da matrícula na "
    "página só são checados nos imóveis que a extensão já visitou; a fração ideal vem do CSV e, "
    "nos visitados, também da página. Nos lotes do Mega Leilões, a ocupação e as dívidas são o "
    "que a página do lote diz: o radar não confere."
)
LEMBRETE_CARTORIO = "Tire uma matrícula atualizada no cartório antes de arrematar."
FICA_COM_VOCE = (
    "Continua com você, mesmo em imóvel verificado pelo radar: a ocupação, a matrícula "
    "atualizada tirada no cartório e o valor de mercado."
)
LEGENDA_VERIFICADO = "verificado* = verificado pelo radar (só as regras da página, não é garantia)"
ROTULO_ESTADO = {
    EstadoImovel.FORA_DO_FUNIL: "fora do funil",
    EstadoImovel.CABE_NO_CAIXA: "cabe no caixa, aguarda verificação",
    EstadoImovel.VERIFICADO: "verificado pelo radar",
    EstadoImovel.RED_FLAG: "red flag",
    EstadoImovel.NAO_VERIFICADO: "não verificado",
    EstadoImovel.SAIU_DA_LISTA: "saiu da lista",
}
ROTULO_REGRA = {
    Regra.NAO_ACEITA_FINANCIAMENTO: "não aceita financiamento",
    Regra.GRAVAME: "gravame",
    Regra.CONDOMINIO_TRIBUTOS: "condomínio e tributos",
    Regra.FRACAO_IDEAL: "fração ideal",
    Regra.MATRICULA_INDISPONIVEL: "matrícula indisponível",
    Regra.OCUPADO: "ocupado",
    Regra.LUGAR_EVITADO: "lugar que você evita",
    Regra.LOCALIZACAO_FRACA: "localização fraca",
    Regra.TERRENO: "terreno ou gleba",
}
ROTULO_VERIFICACAO_ANTIGA = "verificação antiga"
# Rótulos curtos da tabela do `funil`: todo imóvel dela já passou na etapa 1.
ROTULO_ESTADO_TABELA = {
    EstadoImovel.FORA_DO_FUNIL: "fora do funil",
    EstadoImovel.CABE_NO_CAIXA: "a verificar",
    EstadoImovel.VERIFICADO: "verificado*",
    EstadoImovel.RED_FLAG: "red flag",
    EstadoImovel.NAO_VERIFICADO: "não verificado",
    EstadoImovel.SAIU_DA_LISTA: "saiu da lista",
}
ROTULO_ANTIGA_TABELA = "antiga"
# O CSV mudou depois da última leitura: o estado ainda é o da página velha (volta para a fila).
ROTULO_DADOS_MUDARAM = "dados mudaram"
MENSAGEM_BANCO = (
    "Não consegui usar o banco. Confira se ele está no ar (`docker compose up -d`, "
    "na raiz do repositório) e se as tabelas existem "
    "(`uv run python -m alembic upgrade head`, em backend/)."
)
