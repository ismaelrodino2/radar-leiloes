from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import pytest
from rich.console import Console
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_documento
from radar.adapters.download_caixa import criar_cliente, url_csv
from radar.cli.main import ROTULO_INFORMATIVO, _imprimir_resumo_matriculas, app
from radar.core.achados import Informativo
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento, url_matricula
from radar.core.edital import DadosEdital
from radar.core.textos import LEMBRETE_CARTORIO
from radar.servicos.documentos import ResumoDocumentos, baixar_matriculas_pendentes
from tests.cli import _arquivos, _env, runner
from tests.fabricas import LINHA_OK, _configurar, _preparar, montar_csv

PDF = b"%PDF-1.4\nconteudo de exemplo\n%%EOF"
NUMERO = "1000000000001"


def _sem_dormir(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Troca a espera do serviço de matrículas por uma lista que registra as pausas."""
    pausas: list[float] = []
    real = baixar_matriculas_pendentes
    monkeypatch.setattr(
        "radar.cli.main.baixar_matriculas_pendentes",
        lambda *a, **k: real(*a, **{**k, "dormir": pausas.append}),
    )
    return pausas


def _mock(monkeypatch: pytest.MonkeyPatch, respostas: dict[str, httpx.Response]) -> list[str]:
    pedidos: list[str] = []

    def responder(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(str(pedido.url))
        return respostas[str(pedido.url)]

    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(transport=httpx.MockTransport(responder)),
    )
    return pedidos


def test_matriculas_baixa_e_resume(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _mock(monkeypatch, {url_matricula("RS", NUMERO): httpx.Response(200, content=PDF)})
    r = runner.invoke(app, ["matriculas", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "Matrículas: 1 baixada, 0 indisponíveis, 0 com erro; 0 pendentes." in r.output
    assert LEMBRETE_CARTORIO in " ".join(r.output.split())
    assert (tmp_path / "caixa" / "matriculas" / f"{NUMERO}.pdf").exists()


def test_matriculas_302_para_e_sai_com_codigo_1(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _mock(
        monkeypatch, {url_matricula("RS", NUMERO): httpx.Response(302, headers={"Location": "/x"})}
    )
    r = runner.invoke(app, ["matriculas", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 1
    assert "Matrículas: 0 baixadas, 0 indisponíveis, 0 com erro; 1 pendente." in r.output
    assert "Parou: possível bloqueio anti-robô." in r.output


def test_matriculas_sem_configuracao_manda_configurar(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    r = runner.invoke(app, ["matriculas", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 1 and "configurar" in r.output and "Traceback" not in r.output


def test_coletar_com_arquivo_nao_baixa_matriculas(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(fabrica)
    pedidos = _mock(monkeypatch, {})
    arquivo, _ = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = runner.invoke(
        app,
        ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)],
        env=_env(url_teste),
    )
    assert r.exit_code == 0, r.output
    assert "radar matriculas" in r.output
    assert pedidos == []


def test_coletar_sem_arquivo_baixa_as_matriculas(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(fabrica)
    pausas = _sem_dormir(monkeypatch)
    _mock(
        monkeypatch,
        {
            url_csv("RS"): httpx.Response(200, content=montar_csv(LINHA_OK)),
            url_matricula("RS", NUMERO): httpx.Response(200, content=PDF),
        },
    )
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "Matrículas: 1 baixada, 0 indisponíveis, 0 com erro; 0 pendentes." in r.output
    assert (tmp_path / "caixa" / "matriculas" / f"{NUMERO}.pdf").exists()
    assert pausas == [5.0]  # espera antes do primeiro pedido, logo depois do download do CSV


def test_matriculas_sozinho_nao_espera_antes_do_primeiro_pedido(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    pausas = _sem_dormir(monkeypatch)
    _mock(monkeypatch, {url_matricula("RS", NUMERO): httpx.Response(200, content=PDF)})
    r = runner.invoke(app, ["matriculas", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert pausas == []


@pytest.mark.parametrize(
    ("baixadas", "indisponiveis", "pendentes", "esperado"),
    [
        (1, 1, 1, "1 baixada, 1 indisponível, 2 com erro; 1 pendente."),
        (3, 3, 3, "3 baixadas, 3 indisponíveis, 2 com erro; 3 pendentes."),
        (0, 0, 0, "0 baixadas, 0 indisponíveis, 2 com erro; 0 pendentes."),
    ],
)
def test_resumo_das_matriculas_concorda_no_singular_e_no_plural(
    baixadas: int, indisponiveis: int, pendentes: int, esperado: str
) -> None:
    console = Console(width=200, record=True)
    _imprimir_resumo_matriculas(
        ResumoDocumentos(baixadas, indisponiveis, 2, pendentes, False), console
    )
    assert f"Matrículas: {esperado}" in console.export_text()


SP = ZoneInfo("America/Sao_Paulo")
AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)


def _doc(fabrica: sessionmaker[Session], **campos: Any) -> None:
    base: dict[str, Any] = {
        "numero": NUMERO,
        "tipo": TipoDocumento.MATRICULA,
        "url": "https://exemplo.test/d.pdf",
        "status": StatusDocumento.BAIXADO,
        "tentado_em": AGORA,
    }
    with fabrica.begin() as s:
        gravar_documento(s, RegistroDocumento(**{**base, **campos}))


def _documentos(url_teste: str, numero: str = NUMERO) -> tuple[int, str]:
    r = runner.invoke(app, ["documentos", numero], env=_env(url_teste))
    return r.exit_code, " ".join(r.output.split())


def test_documentos_sem_nada_baixado(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    codigo, saida = _documentos(url_teste)
    assert codigo == 0
    assert "Matrícula: ainda não tentada" in saida
    assert "Edital: ainda não baixado" in saida
    assert LEMBRETE_CARTORIO in saida
    assert "Estudo e triagem, não assessoria jurídica nem financeira." in saida


def test_documentos_com_matricula_e_edital_completo(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _doc(fabrica, arquivo=f"caixa/matriculas/{NUMERO}.pdf", tamanho=10)
    dados = DadosEdital(
        datetime(2027, 1, 15, 10, 0, tzinfo=SP),
        datetime(2027, 1, 29, 9, 30, tzinfo=SP),
        "www.leiloeiro-exemplo.com.br",
        "LEILOEIRO EXEMPLO",
    )
    _doc(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo="EL00000000CPAEX",
        arquivo="caixa/editais/EL00000000CPAEX.pdf",
        dados=dados.para_json(),
    )
    codigo, saida = _documentos(url_teste)
    assert codigo == 0
    assert "Matrícula: baixada" in saida and f"caixa/matriculas/{NUMERO}.pdf" in saida
    assert "12/12/2026" in saida  # data da tentativa
    assert LEMBRETE_CARTORIO in saida
    assert "Edital EL00000000CPAEX: baixado" in saida
    assert "1º leilão: 15/01/2027 10:00" in saida
    assert "2º leilão: 29/01/2027 09:30" in saida
    assert "Site do leilão: www.leiloeiro-exemplo.com.br" in saida
    assert "Leiloeiro: LEILOEIRO EXEMPLO" in saida
    assert "não encontrado no edital" not in saida


def test_documentos_mostra_nao_encontrado_no_que_faltou(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _doc(fabrica, status=StatusDocumento.INDISPONIVEL)
    dados = DadosEdital(None, datetime(2027, 1, 29, 9, 30, tzinfo=SP), None, None)
    _doc(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    _, saida = _documentos(url_teste)
    assert "Matrícula: indisponível" in saida
    assert "1º leilão: não encontrado no edital" in saida
    assert "2º leilão: 29/01/2027 09:30" in saida
    assert "Site do leilão: não encontrado no edital" in saida
    assert "Leiloeiro: não encontrado no edital" in saida


def test_documentos_edital_com_erro_mostra_o_motivo(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _doc(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo="EL1",
        status=StatusDocumento.ERRO,
        erro="PDF sem texto extraível",
    )
    _, saida = _documentos(url_teste)
    assert "Edital EL1: erro" in saida and "PDF sem texto extraível" in saida
    assert "1º leilão" not in saida


def test_documentos_imovel_desconhecido(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = runner.invoke(app, ["documentos", "999"], env=_env(url_teste))
    assert r.exit_code == 1 and "999" in r.output and "não encontrado" in r.output


def test_todo_informativo_tem_rotulo() -> None:
    assert set(ROTULO_INFORMATIVO) == set(Informativo)


def test_documentos_erro_novo_ainda_mostra_as_datas_do_ultimo_baixado(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    dados = DadosEdital(datetime(2027, 1, 15, 10, 0, tzinfo=SP), None, None, "LEILOEIRO EXEMPLO")
    _doc(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    _doc(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo="EL2",
        status=StatusDocumento.ERRO,
        erro="PDF sem texto extraível",
        tentado_em=datetime(2026, 12, 13, 15, 0, tzinfo=UTC),
    )
    _, saida = _documentos(url_teste)
    assert "Edital EL2: erro" in saida
    assert "Último edital baixado (EL1)" in saida
    assert "1º leilão: 15/01/2027 10:00" in saida
    assert "Leiloeiro: LEILOEIRO EXEMPLO" in saida
