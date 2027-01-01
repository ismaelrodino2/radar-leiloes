from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import anyio
import pytest
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.conexao import criar_engine, criar_fabrica
from radar.adapters.banco.repositorio import (
    criar_anotacao,
    gravar_configuracao,
    registrar_coleta,
    sairam_desde,
)
from radar.core.anotacoes import Ocupacao
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from radar.core.configuracao import Configuracao
from radar.core.edital import FUSO
from radar.core.imovel import FonteImovel
from radar.core.regras import Perfil, Regra, aplicar_perfil
from radar.core.textos import FICA_COM_VOCE, MENSAGEM_BANCO, NAO_VERIFICADO
from radar.mcp.servidor import AVISO, OBSERVACAO_LANCE, OBSERVACAO_VALOR_ALVO, criar_servidor
from radar.servicos.verificacao import registrar_visita as registrar
from tests.fabricas import (
    LINHA_OK,
    _coletar_arquivo,
    _configurar,
    custos,
    gravar_do_mega,
    lote_mega,
    preferencias,
    regras,
    visita,
)
from tests.fabricas import _preparar as preparar
from tests.paginas import LINKS_SFI, PAGINA_GRAVAME_COMPRADOR, PAGINA_SEM_ONUS

NUMERO = "1000000000001"
OUTRO = LINHA_OK.replace(NUMERO, "1000000000002")
BARATO = LINHA_OK.replace("150.000,00", "140.000,00")
SFI = LINHA_OK.replace("Venda Direta Online", "Leilão SFI - Edital Único").replace(";Sim;", ";Não;")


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


def _coletar(fabrica: sessionmaker[Session], pasta: Path, *linhas: str, minutos: int = 0) -> None:
    agora = datetime.now(UTC) - timedelta(hours=1) + timedelta(minutes=minutos)
    _coletar_arquivo(fabrica, pasta, list(linhas), agora)


def _preparar(fabrica: sessionmaker[Session], pasta: Path, linhas: list[str], **pref: Any) -> None:
    preparar(fabrica, pasta, linhas, datetime.now(UTC) - timedelta(hours=1), **pref)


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


def test_imoveis_que_cabem_traz_as_ressalvas(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")
    assert r["nao_verificado"] == NAO_VERIFICADO
    assert r["perfil"] == "conservador" and r["data_geracao"] == "11/12/2026"
    assert r["total"] == 1
    item = r["itens"][0]
    assert item["estado"] == "cabe no caixa, aguarda verificação"
    assert item["achados_da_visita"] == [] and item["verificacao_antiga"] is False
    assert not item.get("observacao")


def test_imoveis_que_cabem_mostra_o_estado_real(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    outra = LINHA_OK.replace(NUMERO, "1000000000002").replace("150.000,00", "151.000,00")
    _preparar(fabrica, tmp_path, [LINHA_OK, outra])
    registrar(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), datetime.now(UTC))
    r = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")
    por_numero = {i["numero"]: i for i in r["itens"]}
    assert por_numero[NUMERO]["estado"] == "red flag"
    gravame = [a for a in por_numero[NUMERO]["achados_da_visita"] if a["regra"] == "gravame"]
    assert gravame[0]["resultado"] == "achou"
    assert por_numero["1000000000002"]["estado"] == "cabe no caixa, aguarda verificação"
    assert r["nao_verificado"] == NAO_VERIFICADO


def test_imoveis_que_cabem_guarda_a_nota_do_que_passou(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), datetime.now(UTC))
    r = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")
    item = r["itens"][0]
    assert r["fica_com_voce"] == FICA_COM_VOCE
    assert "perfeito" not in r["fica_com_voce"]
    assert item["estado"] == "verificado pelo radar"
    notas = {a["regra"]: a for a in item["achados_da_visita"]}
    assert notas["gravame"]["nota"] == "a página não menciona; confira a matrícula"
    assert notas["gravame"]["resultado"] == "passou"


def test_imoveis_que_cabem_marca_verificacao_antiga(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar(
        fabrica,
        visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI),
        datetime.now(UTC) - timedelta(days=40),
    )
    item = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")["itens"][0]
    assert item["verificacao_antiga"] is True


def test_imoveis_que_cabem_marca_dados_que_mudaram(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), datetime.now(UTC))
    assert (
        _consultar(criar_servidor(fabrica), "imoveis_que_cabem")["itens"][0]["dados_mudaram"]
        is False
    )
    _coletar(fabrica, tmp_path, BARATO, minutos=90)
    item = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")["itens"][0]
    assert item["estado"] == "verificado pelo radar" and item["dados_mudaram"] is True


def test_perfil_alterado_aparece(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(
            s,
            Configuracao(preferencias(), custos(), regras(ligadas=frozenset({Regra.GRAVAME}))),
            datetime.now(UTC),
        )
    _coletar(fabrica, tmp_path, LINHA_OK)
    r = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")
    assert r["perfil"] == "conservador (alterado)"


def test_sfi_avisa_que_preco_e_lance_minimo(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [SFI], caixa_disponivel=Decimal("1000000"), financiar=False)
    item = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")["itens"][0]
    assert item["observacao"] == "preço é o lance mínimo; o lance final pode ser maior"


def test_cabe_so_pela_folga_com_alertas(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    linha = LINHA_OK.replace("1 vaga(s) de garagem", "fração ideal de 50%, sem vaga")
    with fabrica.begin() as s:
        gravar_configuracao(
            s,
            Configuracao(
                preferencias(caixa_disponivel=Decimal("58000")),
                custos(),
                aplicar_perfil(Perfil.AGRESSIVO),
            ),
            datetime.now(UTC),
        )
    _coletar(fabrica, tmp_path, linha)
    item = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")["itens"][0]
    assert item["so_pela_folga"] is True
    assert "fracao_ideal" in item["alertas"]


def test_alerta_da_pagina_em_regra_desligada(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    """Agressivo desliga o gravame: o achado da página vira alerta (spec 8.3)."""
    with fabrica.begin() as s:
        gravar_configuracao(
            s,
            Configuracao(preferencias(), custos(), aplicar_perfil(Perfil.AGRESSIVO)),
            datetime.now(UTC),
        )
    _coletar(fabrica, tmp_path, LINHA_OK)
    registrar(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), datetime.now(UTC))
    item = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")["itens"][0]
    assert item["estado"] == "verificado pelo radar"
    assert item["alertas"] == ["gravame"]


def _anotar_ocupado(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        criar_anotacao(
            s, NUMERO, date(2026, 12, 12), "morador lá", Ocupacao.OCUPADO, datetime.now(UTC)
        )


def test_anotacao_de_ocupado_e_alerta_com_a_regra_desligada(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(
            s,
            Configuracao(preferencias(), custos(), aplicar_perfil(Perfil.AGRESSIVO)),
            datetime.now(UTC),
        )
    _coletar(fabrica, tmp_path, LINHA_OK)
    _anotar_ocupado(fabrica)
    item = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")["itens"][0]
    assert item["alertas"] == ["ocupado"] and item["red_flags"] == []


def test_anotacao_de_ocupado_e_red_flag_com_a_regra_ligada(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _anotar_ocupado(fabrica)
    item = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")["itens"][0]
    assert item["estado"] == "red flag" and item["alertas"] == []
    assert item["red_flags"] == [
        {"regra": "ocupado", "fonte": "anotação sua", "nota": "anotação de 12/12/2026"}
    ]


def test_ordena_pelo_caixa_necessario(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    # NUMERO (150.000) vem antes de CARO na lista, mas CARO precisa de mais caixa.
    caro = OUTRO.replace("150.000,00", "155.000,00")
    _preparar(fabrica, tmp_path, [caro, LINHA_OK], caixa_disponivel=Decimal("1000000"))
    r = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")
    assert [i["numero"] for i in r["itens"]] == [NUMERO, "1000000000002"]
    assert Decimal(r["itens"][0]["caixa_necessario"]) < Decimal(r["itens"][1]["caixa_necessario"])


def test_cidade_que_esvazia_a_lista_e_nomeada(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    s = criar_servidor(fabrica)
    r = _consultar(s, "imoveis_que_cabem", cidade="Canoas")
    assert r["itens"] == [] and "Canoas" in r["mensagem"] and r["total"] == 0
    for vazia in ("", "   "):
        r = _consultar(s, "imoveis_que_cabem", cidade=vazia)
        assert len(r["itens"]) == 1


def test_total_mostra_o_que_o_limite_cortou(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, OUTRO])
    r = _consultar(criar_servidor(fabrica), "imoveis_que_cabem", limite=1)
    assert len(r["itens"]) == 1 and r["total"] == 2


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
    r = _consultar(s, "historico_de_preco", numero=NUMERO)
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
    assert item["uf"] == "RS"


def test_saidas_tem_total_e_limite(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    ficou = LINHA_OK.replace(NUMERO, "1000000000003")
    _configurar(fabrica)
    _coletar(fabrica, tmp_path, LINHA_OK, OUTRO, ficou)
    _coletar(fabrica, tmp_path, ficou, minutos=1)  # os outros dois saem
    r = _consultar(criar_servidor(fabrica), "imoveis_que_sairam", limite=1)
    assert len(r["itens"]) == 1 and r["total"] == 2


def test_quedas_tem_total_e_limite(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _configurar(fabrica)
    _coletar(fabrica, tmp_path, LINHA_OK, OUTRO)
    _coletar(fabrica, tmp_path, BARATO, OUTRO.replace("150.000,00", "140.000,00"), minutos=1)
    r = _consultar(criar_servidor(fabrica), "quedas_de_preco", limite=1)
    assert len(r["itens"]) == 1 and r["total"] == 2


def test_limite_fora_da_faixa_nas_listas_de_historico(fabrica: sessionmaker[Session]) -> None:
    s = criar_servidor(fabrica)
    for nome in ("quedas_de_preco", "imoveis_que_sairam"):
        with pytest.raises(ToolError, match="1 a 100"):
            _chamar(s, nome, limite=101)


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
    assert r["total"] == 1
    with fabrica() as sessao:
        saidas = sairam_desde(sessao, datetime.now(UTC) - timedelta(days=7))
    assert len(saidas) == 2  # dois `saiu` do NUMERO; o item é o mais recente
    assert r["itens"][0]["quando"] == saidas[0].registrado_em.astimezone(FUSO).isoformat(
        timespec="seconds"
    )
    assert datetime.fromisoformat(r["itens"][0]["quando"]).utcoffset() is not None


def test_ultimas_coletas(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _consultar(criar_servidor(fabrica), "ultimas_coletas", limite=5)
    item = r["itens"][0]
    assert item["origem"] == "arquivo" and item["resultado"] == "nova_versao"
    assert item["entraram"] == 1 and item["erro"] is None and item["uf"] == "RS"
    assert r["downloads_7_dias"] == 0 and r["bloqueados_7_dias"] == 0
    assert r["aviso"] == AVISO


def test_banco_fora_do_ar(caplog: pytest.LogCaptureFixture) -> None:
    fabrica = criar_fabrica(criar_engine("postgresql+pg8000://radar:x@127.0.0.1:1/radar"))
    with (
        caplog.at_level("WARNING", logger="radar.mcp.servidor"),
        pytest.raises(ToolError, match="alembic upgrade head") as info,
    ):
        _chamar(criar_servidor(fabrica), "ultimas_coletas")
    assert MENSAGEM_BANCO in str(info.value) and "docker compose up -d" in str(info.value)
    registros = [r for r in caplog.records if r.name == "radar.mcp.servidor"]
    assert registros and registros[0].exc_info is not None


def test_ferramentas_declaram_somente_leitura(fabrica: sessionmaker[Session]) -> None:
    ferramentas = anyio.run(criar_servidor(fabrica).list_tools)
    assert len(ferramentas) == 5
    for t in ferramentas:
        assert t.annotations is not None, t.name
        assert t.annotations.read_only_hint is True, t.name
        assert t.annotations.open_world_hint is False, t.name


def test_lotes_do_mega_no_mcp(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    agora = datetime.now(UTC)
    gravar_do_mega(fabrica, agora, "MEGA-1")
    servidor = criar_servidor(fabrica)
    itens = {i["numero"]: i for i in _consultar(servidor, "imoveis_que_cabem")["itens"]}
    assert itens[NUMERO]["fonte"] == "Caixa" and "leilao_em" not in itens[NUMERO]
    lote = itens["MEGA-1"]
    assert lote["fonte"] == "Mega Leilões" and lote["lance_inicial"] == "117800.00"
    assert lote["leilao_em"] == "2027-01-12T11:50:00-03:00"
    assert lote["observacao"] == OBSERVACAO_VALOR_ALVO
    registro = RegistroColeta(
        agora, OrigemColeta.DOWNLOAD, ResultadoColeta.SEM_MUDANCA, uf="RS", fonte=FonteImovel.MEGA
    )
    with fabrica.begin() as s:
        registrar_coleta(s, registro)
    assert _consultar(servidor, "ultimas_coletas")["itens"][0]["fonte"] == "Mega Leilões"
    gravar_do_mega(fabrica, agora)
    [saiu] = _consultar(servidor, "imoveis_que_sairam")["itens"]
    assert saiu["fonte"] == "Mega Leilões"


def test_lote_sem_valor_alvo_avisa_que_o_preco_sobe(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    gravar_do_mega(fabrica, datetime.now(UTC), "MEGA-1", lote=lote_mega({"valor_alvo": None}).lote)
    itens = _consultar(criar_servidor(fabrica), "imoveis_que_cabem")["itens"]
    [lote] = [i for i in itens if i["numero"] == "MEGA-1"]
    assert lote["observacao"] == OBSERVACAO_LANCE
