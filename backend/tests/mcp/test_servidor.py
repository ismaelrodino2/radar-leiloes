from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.conexao import criar_engine, criar_fabrica
from radar.adapters.banco.repositorio import gravar_configuracao
from radar.core.coleta import OrigemColeta
from radar.core.configuracao import Configuracao
from radar.mcp.servidor import AVISO, criar_servidor
from radar.servicos.coleta import executar_coleta
from tests.fabricas import LINHA_OK, custos, montar_csv, preferencias, regras

NUMERO = "1000000000001"
OUTRO = LINHA_OK.replace(NUMERO, "1000000000002")
BARATO = LINHA_OK.replace("150.000,00", "140.000,00")


def _chamar(servidor: MCPServer, nome: str, **args: Any) -> Any:
    async def chamar() -> Any:
        return await servidor.call_tool(nome, args)

    return anyio.run(chamar)


def _resultado(retorno: Any) -> dict[str, Any]:
    """Tira o dicionário do retorno de `call_tool` (CallToolResult do SDK mcp 2.x)."""
    conteudo = retorno.structured_content
    assert isinstance(conteudo, dict)
    return conteudo


def _consultar(servidor: MCPServer, nome: str, **args: Any) -> dict[str, Any]:
    return _resultado(_chamar(servidor, nome, **args))


def _configurar(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(s, Configuracao(preferencias(), custos(), regras()), datetime.now(UTC))


def _coletar(fabrica: sessionmaker[Session], pasta: Path, *linhas: str, minutos: int = 0) -> None:
    agora = datetime.now(UTC) - timedelta(hours=1) + timedelta(minutes=minutos)
    executar_coleta(
        fabrica,
        lambda: montar_csv(*linhas),
        OrigemColeta.ARQUIVO,
        pasta,
        agora,
        timedelta(minutes=60),
    )


def _preparar(fabrica: sessionmaker[Session], pasta: Path, linhas: list[str]) -> None:
    _configurar(fabrica)
    _coletar(fabrica, pasta, *linhas)


def test_lista_as_cinco_ferramentas(fabrica: sessionmaker[Session]) -> None:
    servidor = criar_servidor(fabrica)
    nomes = {t.name for t in anyio.run(servidor.list_tools)}
    assert nomes == {
        "imoveis_que_cabem",
        "quedas_de_preco",
        "historico_de_preco",
        "imoveis_que_sairam",
        "ultimas_coletas",
    }


def test_imoveis_que_cabem(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _consultar(criar_servidor(fabrica), "imoveis_que_cabem", cidade="porto alegre")
    assert r["aviso"] == AVISO
    item = r["itens"][0]
    assert item["numero"] == NUMERO
    assert item["caixa_necessario"] == "60300.00"
    assert item["preco"] == "150000.00" and item["avaliacao"] == "187500.00"
    assert item["desconto"] == "20.00" and item["sobra"] == "700.00"
    assert item["so_pela_folga"] is False and item["alertas"] == []
    assert item["link"].startswith("https://")


def test_imoveis_que_cabem_filtra_cidade_e_limite(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, OUTRO])
    s = criar_servidor(fabrica)
    assert len(_consultar(s, "imoveis_que_cabem")["itens"]) == 2
    assert len(_consultar(s, "imoveis_que_cabem", limite=1)["itens"]) == 1
    r = _consultar(s, "imoveis_que_cabem", cidade="Canoas")
    assert r["itens"] == [] and r["mensagem"]


def test_limite_fora_da_faixa(fabrica: sessionmaker[Session]) -> None:
    with pytest.raises(ToolError, match="1 a 100"):
        _chamar(criar_servidor(fabrica), "imoveis_que_cabem", limite=0)


def test_banco_vazio_explica(fabrica: sessionmaker[Session]) -> None:
    s = criar_servidor(fabrica)
    r = _consultar(s, "imoveis_que_cabem")
    assert r["itens"] == [] and "radar configurar" in r["mensagem"] and r["aviso"] == AVISO
    for nome in ("quedas_de_preco", "imoveis_que_sairam", "ultimas_coletas"):
        r = _consultar(s, nome)
        assert r["itens"] == [] and "radar coletar" in r["mensagem"] and r["aviso"] == AVISO


def test_configurado_sem_coleta_pede_coleta(fabrica: sessionmaker[Session]) -> None:
    _configurar(fabrica)
    r = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")
    assert r["itens"] == [] and "radar coletar" in r["mensagem"]


def test_historico_tira_espacos_e_desconhecido_explica(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    s = criar_servidor(fabrica)
    r = _consultar(s, "historico_de_preco", numero=f" {NUMERO} ")
    item = r["itens"][0]
    assert item["evento"] == "entrou" and item["preco"] == "150000.00"
    assert item["modalidade"] == "Venda Direta Online"
    assert datetime.fromisoformat(item["quando"]).utcoffset() is not None
    r = _consultar(s, "historico_de_preco", numero="999")
    assert r["itens"] == [] and "não encontrado" in r["mensagem"] and r["aviso"] == AVISO


def test_quedas_de_preco(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _configurar(fabrica)
    _coletar(fabrica, tmp_path, LINHA_OK)
    _coletar(fabrica, tmp_path, BARATO, minutos=1)
    r = _consultar(criar_servidor(fabrica), "quedas_de_preco", dias=7)
    assert len(r["itens"]) == 1
    item = r["itens"][0]
    assert item["numero"] == NUMERO
    assert item["preco_antes"] == "150000.00" and item["preco_depois"] == "140000.00"
    assert item["queda_percentual"] == "6.67"
    assert item["cidade"] == "PORTO ALEGRE" and item["link"].startswith("https://")


def test_sem_queda_na_janela_diz_isso(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _consultar(criar_servidor(fabrica), "quedas_de_preco")
    assert r["itens"] == [] and r["mensagem"]


def test_dias_fora_da_faixa(fabrica: sessionmaker[Session]) -> None:
    s = criar_servidor(fabrica)
    with pytest.raises(ToolError, match="1 a 90"):
        _chamar(s, "quedas_de_preco", dias=365)
    with pytest.raises(ToolError, match="1 a 90"):
        _chamar(s, "imoveis_que_sairam", dias=0)


def test_imoveis_que_sairam_deduplica_mantendo_o_mais_recente(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _configurar(fabrica)
    _coletar(fabrica, tmp_path, LINHA_OK, OUTRO)
    _coletar(fabrica, tmp_path, OUTRO, minutos=1)  # NUMERO sai
    _coletar(fabrica, tmp_path, LINHA_OK, OUTRO, minutos=2)  # NUMERO volta
    _coletar(fabrica, tmp_path, OUTRO.replace("150.000,00", "149.000,00"), minutos=3)  # sai de novo
    r = _consultar(criar_servidor(fabrica), "imoveis_que_sairam")
    assert [i["numero"] for i in r["itens"]] == [NUMERO]
    assert r["itens"][0]["ultimo_preco"] == "150000.00"
    assert datetime.fromisoformat(r["itens"][0]["quando"]).utcoffset() is not None


def test_ultimas_coletas(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _consultar(criar_servidor(fabrica), "ultimas_coletas", limite=5)
    item = r["itens"][0]
    assert item["origem"] == "arquivo" and item["resultado"] == "nova_versao"
    assert item["entraram"] == 1 and item["erro"] is None
    assert r["downloads_7_dias"] == 0 and r["bloqueados_7_dias"] == 0
    assert r["aviso"] == AVISO


def test_banco_fora_do_ar() -> None:
    fabrica = criar_fabrica(criar_engine("postgresql+pg8000://radar:x@127.0.0.1:1/radar"))
    with pytest.raises(ToolError, match="docker compose up -d"):
        _chamar(criar_servidor(fabrica), "ultimas_coletas")
