from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.modelos import DocumentoModelo
from radar.adapters.banco.repositorio import (
    evitar_lugar,
    ler_configuracao,
    status_matriculas,
    ultimos_documentos,
)
from radar.adapters.download_caixa import criar_cliente
from radar.core.documentos import (
    RegistroDocumento,
    StatusDocumento,
    TipoDocumento,
    url_edital,
    url_matricula,
)
from radar.core.edital import DadosEdital
from radar.core.imovel import FonteImovel
from radar.core.regras import Regra
from radar.servicos.avaliacao import avaliar_ativos
from radar.servicos.documentos import baixar_edital, baixar_matriculas_pendentes
from tests.editais import EDITAL_COMPLETO, PDF_COM_TEXTO, PDF_SEM_TEXTO, montar_pdf
from tests.fabricas import AGORA, LINHA_OK, _preparar, gravar_do_mega, lote_mega

PDF = b"%PDF-1.4\nconteudo de exemplo\n%%EOF"
NUMERO_1 = "1000000000001"
NUMERO_3 = "1000000000003"


def _cliente_por_url(respostas: dict[str, httpx.Response]) -> httpx.Client:
    return criar_cliente(transport=httpx.MockTransport(lambda r: respostas[str(r.url)]))


def _cliente_fixo(resposta: httpx.Response) -> httpx.Client:
    return criar_cliente(transport=httpx.MockTransport(lambda r: resposta))


def _linha(numero: str) -> str:
    return LINHA_OK.replace(NUMERO_1, numero)


def test_baixa_so_quem_passa_com_pausa_entre_downloads(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    fora = _linha("1000000000002").replace("PORTO ALEGRE", "CANOAS")
    _preparar(fabrica, tmp_path, [LINHA_OK, fora, _linha(NUMERO_3)])
    pausas: list[float] = []
    cliente = _cliente_por_url(
        {url_matricula("RS", n): httpx.Response(200, content=PDF) for n in (NUMERO_1, NUMERO_3)}
    )
    r = baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=pausas.append)
    assert (r.baixados, r.pendentes, r.parou_por_bloqueio) == (2, 0, False)
    assert pausas == [5.0]
    assert (tmp_path / "caixa" / "matriculas" / f"{NUMERO_1}.pdf").exists()
    with fabrica() as s:
        [doc] = [
            d for n, d in ultimos_documentos(s, TipoDocumento.MATRICULA).items() if n == NUMERO_1
        ]
    assert doc.arquivo == f"caixa/matriculas/{NUMERO_1}.pdf"
    assert doc.tamanho == len(PDF) and doc.status is StatusDocumento.BAIXADO


def test_pausa_inicial_espera_antes_do_primeiro_download(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, _linha(NUMERO_3)])
    pausas: list[float] = []
    cliente = _cliente_fixo(httpx.Response(200, content=PDF))
    baixar_matriculas_pendentes(
        fabrica, cliente, tmp_path, AGORA, dormir=pausas.append, pausa_inicial=True
    )
    assert pausas == [5.0, 5.0]


def test_pausa_inicial_nao_espera_sem_nada_para_baixar(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    pausas: list[float] = []
    cliente = _cliente_fixo(httpx.Response(200, content=PDF))
    baixar_matriculas_pendentes(
        fabrica, cliente, tmp_path, AGORA, dormir=pausas.append, pausa_inicial=True
    )
    assert pausas == []


def test_302_para_a_leva(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, _linha(NUMERO_3)])
    cliente = _cliente_fixo(httpx.Response(302, headers={"Location": "/x"}))
    r = baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda s: None)
    assert r.parou_por_bloqueio and r.baixados == 0 and r.pendentes == 2
    with fabrica() as s:
        assert ultimos_documentos(s, TipoDocumento.MATRICULA) == {}


def test_302_no_meio_da_leva_guarda_o_que_ja_baixou(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, _linha(NUMERO_3)])
    respostas = {
        url_matricula("RS", NUMERO_1): httpx.Response(200, content=PDF),
        url_matricula("RS", NUMERO_3): httpx.Response(302, headers={"Location": "/x"}),
    }
    r = baixar_matriculas_pendentes(
        fabrica, _cliente_por_url(respostas), tmp_path, AGORA, dormir=lambda s: None
    )
    assert (r.baixados, r.pendentes, r.parou_por_bloqueio) == (1, 1, True)


def test_404_vira_indisponivel_e_tira_no_conservador(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente = _cliente_fixo(httpx.Response(404))
    r = baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda s: None)
    assert r.indisponiveis == 1
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        [res] = avaliar_ativos(s, configuracao).resultados  # type: ignore[union-attr]
        assert status_matriculas(s) == {NUMERO_1: StatusDocumento.INDISPONIVEL}
    assert Regra.MATRICULA_INDISPONIVEL in res.motivos


def test_erro_depois_de_404_nao_apaga_o_indisponivel(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    baixar_matriculas_pendentes(
        fabrica, _cliente_fixo(httpx.Response(404)), tmp_path, AGORA, dormir=lambda s: None
    )
    depois = AGORA + timedelta(days=7)
    r = baixar_matriculas_pendentes(
        fabrica, _cliente_fixo(httpx.Response(503)), tmp_path, depois, dormir=lambda s: None
    )
    assert r.erros == 1
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        [res] = avaliar_ativos(s, configuracao).resultados  # type: ignore[union-attr]
        assert status_matriculas(s) == {NUMERO_1: StatusDocumento.INDISPONIVEL}
    assert Regra.MATRICULA_INDISPONIVEL in res.motivos


def test_erro_de_servidor_fica_registrado_e_nao_tira_do_funil(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente = _cliente_fixo(httpx.Response(503))
    r = baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda s: None)
    assert (r.erros, r.baixados, r.indisponiveis, r.pendentes) == (1, 0, 0, 0)
    with fabrica() as s:
        doc = ultimos_documentos(s, TipoDocumento.MATRICULA)[NUMERO_1]
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        [res] = avaliar_ativos(s, configuracao).resultados  # type: ignore[union-attr]
    assert doc.status is StatusDocumento.ERRO and doc.status_http == 503 and doc.erro
    assert res.passou


def test_erro_so_volta_depois_de_24h(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    erro = _cliente_fixo(httpx.Response(503))
    baixar_matriculas_pendentes(fabrica, erro, tmp_path, AGORA, dormir=lambda s: None)
    cedo = baixar_matriculas_pendentes(
        fabrica, erro, tmp_path, AGORA + timedelta(hours=23), dormir=lambda s: None
    )
    assert cedo.erros == 0 and cedo.pendentes == 0
    ok = _cliente_fixo(httpx.Response(200, content=PDF))
    tarde = baixar_matriculas_pendentes(
        fabrica, ok, tmp_path, AGORA + timedelta(hours=25), dormir=lambda s: None
    )
    assert tarde.baixados == 1


def test_limite_deixa_o_resto_pendente(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, _linha(NUMERO_3)])
    cliente = _cliente_fixo(httpx.Response(200, content=PDF))
    r = baixar_matriculas_pendentes(
        fabrica, cliente, tmp_path, AGORA, limite=1, dormir=lambda s: None
    )
    assert (r.baixados, r.pendentes) == (1, 1)


def test_baixada_nao_baixa_de_novo(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente = _cliente_por_url({url_matricula("RS", NUMERO_1): httpx.Response(200, content=PDF)})
    baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda s: None)
    r = baixar_matriculas_pendentes(
        fabrica, cliente, tmp_path, AGORA + timedelta(days=30), dormir=lambda s: None
    )
    assert r.baixados == 0 and r.pendentes == 0


def test_sem_configuracao_nao_baixa_nada(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    cliente = _cliente_fixo(httpx.Response(200, content=PDF))
    r = baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda s: None)
    assert (r.baixados, r.indisponiveis, r.erros, r.pendentes) == (0, 0, 0, 0)


CODIGO = "EL00000000CPAEX"


def _contando(resposta: httpx.Response) -> tuple[httpx.Client, list[str]]:
    pedidos: list[str] = []

    def responder(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(str(pedido.url))
        return resposta

    return criar_cliente(transport=httpx.MockTransport(responder)), pedidos


def _ultimo_edital(fabrica: sessionmaker[Session]) -> RegistroDocumento:
    with fabrica() as s:
        return ultimos_documentos(s, TipoDocumento.EDITAL)[NUMERO_1]


def test_edital_baixado_uma_vez(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, pedidos = _contando(httpx.Response(200, content=PDF_COM_TEXTO))
    for _ in range(2):
        r = baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, CODIGO, AGORA)
        assert r is StatusDocumento.BAIXADO
    assert pedidos == [url_edital(CODIGO)]
    assert (tmp_path / "caixa" / "editais" / f"{CODIGO}.pdf").exists()


def test_edital_grava_texto_dados_e_caminho_relativo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, _ = _contando(httpx.Response(200, content=montar_pdf(EDITAL_COMPLETO)))
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, CODIGO, AGORA)
    doc = _ultimo_edital(fabrica)
    assert doc.status is StatusDocumento.BAIXADO and doc.codigo == CODIGO
    assert doc.arquivo == f"caixa/editais/{CODIGO}.pdf"
    assert doc.texto is not None and "LEILOEIRO EXEMPLO" in doc.texto
    assert doc.dados is not None
    dados = DadosEdital.de_json(doc.dados)
    assert dados.leiloeiro == "LEILOEIRO EXEMPLO"
    assert dados.data_1o_leilao is not None and dados.data_2o_leilao is not None


def test_edital_corrompido_vira_erro_com_mensagem(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, _ = _contando(httpx.Response(200, content=b"%PDF-1.4 lixo"))
    assert baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, "EL1", AGORA) is StatusDocumento.ERRO
    doc = _ultimo_edital(fabrica)
    assert doc.status is StatusDocumento.ERRO and doc.erro and "PDF" in doc.erro


def test_edital_escaneado_vira_erro(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, _ = _contando(httpx.Response(200, content=PDF_SEM_TEXTO))
    assert baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, "EL1", AGORA) is StatusDocumento.ERRO
    assert "sem texto" in (_ultimo_edital(fabrica).erro or "")


def test_edital_404_vira_indisponivel(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, _ = _contando(httpx.Response(404))
    r = baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, "EL1", AGORA)
    assert r is StatusDocumento.INDISPONIVEL
    assert _ultimo_edital(fabrica).status_http == 404


def test_edital_302_vira_erro_registrado(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, _ = _contando(httpx.Response(302, headers={"Location": "/x"}))
    assert baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, "EL1", AGORA) is StatusDocumento.ERRO
    assert _ultimo_edital(fabrica).status_http == 302


@pytest.mark.parametrize("codigo", ["", "EL 1", "../x", "EL1/../../y", "A" * 41, "EL1?x=1", "ÉL1"])
def test_codigo_invalido_nao_faz_pedido(
    fabrica: sessionmaker[Session], tmp_path: Path, codigo: str
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, pedidos = _contando(httpx.Response(200, content=PDF_COM_TEXTO))
    assert (
        baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, codigo, AGORA) is StatusDocumento.ERRO
    )
    assert pedidos == []
    assert not (tmp_path / "caixa" / "editais").exists()
    doc = _ultimo_edital(fabrica)
    assert doc.status is StatusDocumento.ERRO and doc.codigo == (codigo[:40] or None)
    assert doc.erro and "código" in doc.erro


def test_edital_com_erro_recente_nao_repete_pedido(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, pedidos = _contando(httpx.Response(500))
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, CODIGO, AGORA)
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, CODIGO, AGORA + timedelta(hours=1))
    assert len(pedidos) == 1
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, CODIGO, AGORA + timedelta(hours=25))
    assert len(pedidos) == 2


def test_codigo_novo_baixa_outro_edital(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, pedidos = _contando(httpx.Response(200, content=PDF_COM_TEXTO))
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, CODIGO, AGORA)
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, "EL2", AGORA)
    assert pedidos == [url_edital(CODIGO), url_edital("EL2")]
    assert _ultimo_edital(fabrica).codigo == "EL2"


def test_codigo_invalido_guarda_o_codigo_e_nao_repete_na_hora(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente, pedidos = _contando(httpx.Response(200, content=PDF_COM_TEXTO))
    longo = "A" * 50 + "/x"
    for _ in range(2):
        r = baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, longo, AGORA)
        assert r is StatusDocumento.ERRO
    assert pedidos == []
    with fabrica() as s:
        total = s.scalar(select(func.count()).select_from(DocumentoModelo))
    assert total == 1
    assert _ultimo_edital(fabrica).codigo == "A" * 40
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, longo, AGORA + timedelta(hours=25))
    with fabrica() as s:
        assert s.scalar(select(func.count()).select_from(DocumentoModelo)) == 2


def _edital_do(fabrica: sessionmaker[Session], numero: str) -> RegistroDocumento:
    with fabrica() as s:
        return ultimos_documentos(s, TipoDocumento.EDITAL)[numero]


def test_mesmo_edital_de_outro_imovel_nao_baixa_de_novo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, _linha(NUMERO_3)])
    cliente, pedidos = _contando(httpx.Response(200, content=montar_pdf(EDITAL_COMPLETO)))
    assert baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, CODIGO, AGORA) is (
        StatusDocumento.BAIXADO
    )
    r = baixar_edital(fabrica, cliente, tmp_path, NUMERO_3, CODIGO, AGORA + timedelta(minutes=5))
    assert r is StatusDocumento.BAIXADO
    assert pedidos == [url_edital(CODIGO)]
    primeiro, segundo = _edital_do(fabrica, NUMERO_1), _edital_do(fabrica, NUMERO_3)
    assert segundo.status is StatusDocumento.BAIXADO and segundo.codigo == CODIGO
    assert segundo.tentado_em == AGORA + timedelta(minutes=5)
    assert (segundo.arquivo, segundo.tamanho, segundo.texto, segundo.dados) == (
        primeiro.arquivo,
        primeiro.tamanho,
        primeiro.texto,
        primeiro.dados,
    )


def test_edital_com_arquivo_sumido_baixa_de_novo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, _linha(NUMERO_3)])
    cliente, pedidos = _contando(httpx.Response(200, content=PDF_COM_TEXTO))
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, CODIGO, AGORA)
    (tmp_path / "caixa" / "editais" / f"{CODIGO}.pdf").unlink()
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_3, CODIGO, AGORA)
    assert len(pedidos) == 2


def test_edital_302_pausa_os_proximos_editais_por_24h(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, _linha(NUMERO_3)])
    cliente, pedidos = _contando(httpx.Response(302, headers={"Location": "/x"}))
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_1, "EL1", AGORA)
    r = baixar_edital(fabrica, cliente, tmp_path, NUMERO_3, "EL2", AGORA + timedelta(hours=1))
    assert r is StatusDocumento.ERRO
    assert len(pedidos) == 1
    pausado = _edital_do(fabrica, NUMERO_3)
    assert pausado.status is StatusDocumento.ERRO and pausado.codigo == "EL2"
    assert pausado.status_http is None and "pausado" in (pausado.erro or "")
    baixar_edital(fabrica, cliente, tmp_path, NUMERO_3, "EL3", AGORA + timedelta(hours=25))
    assert len(pedidos) == 2


def test_nao_baixa_matricula_de_lugar_evitado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    evitado = _linha(NUMERO_3).replace("SÃO JOÃO", "BAIRRO EVITADO")
    _preparar(fabrica, tmp_path, [LINHA_OK, evitado])
    with fabrica.begin() as s:
        evitar_lugar(s, "RS", "Porto Alegre", "Bairro Evitado", AGORA)
    cliente = _cliente_por_url({url_matricula("RS", NUMERO_1): httpx.Response(200, content=PDF)})
    r = baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda s: None)
    assert (r.baixados, r.pendentes) == (1, 0)
    assert not (tmp_path / "caixa" / "matriculas" / f"{NUMERO_3}.pdf").exists()


def test_nao_pede_a_caixa_a_matricula_de_lote_do_mega(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    gravar_do_mega(fabrica, AGORA, "MEGA-1")
    cliente, pedidos = _contando(httpx.Response(200, content=PDF_COM_TEXTO))
    with cliente:
        baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda _: None)
    assert len(pedidos) == 1 and "MEGA" not in pedidos[0]


def test_matricula_do_mega_vem_do_link_da_pagina(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    lote = gravar_do_mega(fabrica, AGORA, "MEGA-1", "MEGA-2")
    assert lote.lote is not None
    cliente, pedidos = _contando(httpx.Response(200, content=PDF_COM_TEXTO))
    with cliente:
        resumo = baixar_matriculas_pendentes(
            fabrica, cliente, tmp_path, AGORA, dormir=lambda _: None, fonte=FonteImovel.MEGA
        )
    assert resumo.baixados == 2 and pedidos[0] == lote.lote.link_matricula
    assert (tmp_path / "mega" / "matriculas" / "MEGA-1.pdf").read_bytes() == PDF_COM_TEXTO


@pytest.mark.parametrize("link", [None, "https://outro-site.example/m.pdf"])
def test_matricula_do_mega_so_do_site_dele(
    fabrica: sessionmaker[Session], tmp_path: Path, link: str | None
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    modelo = lote_mega({"link_matricula": link})
    gravar_do_mega(fabrica, AGORA, "MEGA-1", lote=modelo.lote)
    cliente, pedidos = _contando(httpx.Response(200, content=PDF_COM_TEXTO))
    with cliente:
        baixar_matriculas_pendentes(
            fabrica, cliente, tmp_path, AGORA, dormir=lambda _: None, fonte=FonteImovel.MEGA
        )
    assert pedidos == []


def test_mega_que_recusa_o_acesso_para_a_leva(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    gravar_do_mega(fabrica, AGORA, "MEGA-1", "MEGA-2")
    cliente, pedidos = _contando(httpx.Response(403))
    with cliente:
        resumo = baixar_matriculas_pendentes(
            fabrica, cliente, tmp_path, AGORA, dormir=lambda _: None, fonte=FonteImovel.MEGA
        )
    assert resumo.parou_por_bloqueio and len(pedidos) == 1
