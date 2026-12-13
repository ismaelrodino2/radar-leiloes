from datetime import timedelta
from pathlib import Path

import httpx
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ler_configuracao, status_matriculas, ultimos_documentos
from radar.adapters.download_caixa import criar_cliente
from radar.core.documentos import StatusDocumento, TipoDocumento, url_matricula
from radar.core.regras import Regra
from radar.servicos.avaliacao import avaliar_ativos
from radar.servicos.documentos import baixar_matriculas_pendentes
from tests.fabricas import AGORA, LINHA_OK, _preparar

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
