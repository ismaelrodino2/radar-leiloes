from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_analise, gravar_documento, gravar_texto_ocr
from radar.cli.main import _detalhes_da_leitura, _linha_do_andamento, app
from radar.core.analise import (
    AnaliseEdital,
    AnaliseMatricula,
    Onus,
    RegistroAnalise,
    TextoOcr,
    TipoOnus,
)
from radar.core.anotacoes import Ocupacao
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from radar.servicos.analise import ResumoAnalise
from tests.cli import AVISO, _env, runner
from tests.fabricas import AGORA, HORA, LINHA_OK, _preparar
from tests.ia_exemplos import (
    EDITAL_OCUPADO,
    EDITAL_OCUPADO_LONGO,
    MATRICULA_COM_CERTIDAO,
    MATRICULA_COM_PENHORA,
    TRECHO_IMOVEL_INTEIRO,
    TRECHO_PENHORA,
)

NUMERO = "1000000000001"
SEM_TRACING: dict[str, str | None] = {
    "LANGSMITH_TRACING": None,
    "LANGSMITH_TRACING_V2": None,
    "LANGCHAIN_TRACING": None,
    "LANGCHAIN_TRACING_V2": None,
}


def _env_ia(url_teste: str, **extra: str) -> dict[str, str | None]:
    return {
        **_env(url_teste),
        **SEM_TRACING,
        "RADAR_MODELO_IA": "ollama:qwen3:8b",
        "RADAR_IA_PERMITE_EXTERNO": "false",
        "RADAR_OLLAMA_URL": "http://127.0.0.1:11434",
        "RADAR_OCR_COMANDO": "tesseract",
        "RADAR_OLLAMA_NUM_CTX": "16384",
        **extra,
    }


def _resumo_falso(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    chamadas: list[dict[str, Any]] = []

    def falso(*args: Any, **kwargs: Any) -> ResumoAnalise:
        chamadas.append({"args": args, **kwargs})
        return ResumoAnalise(analisadas=3, erros=1, pendentes=4)

    monkeypatch.setattr("radar.cli.main.analisar_pendentes", falso)
    return chamadas


def test_ia_analisar_recusa_tracing(url_teste: str, monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas = _resumo_falso(monkeypatch)
    r = runner.invoke(app, ["ia", "analisar"], env=_env_ia(url_teste, LANGSMITH_TRACING="true"))
    assert r.exit_code == 1 and "sairia da máquina" in r.output
    assert chamadas == []


def test_ia_analisar_resume(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    chamadas = _resumo_falso(monkeypatch)
    r = runner.invoke(
        app,
        ["ia", "analisar", "--limite", "2", "--dados-dir", str(tmp_path)],
        env=_env_ia(url_teste),
    )
    assert r.exit_code == 0, r.output
    assert "IA: 3 analisadas, 1 com erro; 4 pendentes." in r.output
    assert "Os documentos com erro de OCR ou do modelo voltam na próxima execução" in r.output
    assert "confira no PDF" in r.output and AVISO in " ".join(r.output.split())
    [chamada] = chamadas
    assert chamada["limite"] == 2 and chamada["args"][3] == tmp_path


def test_ia_analisar_forte_externo_sem_licenca_avisa_uma_vez_e_nao_reanalisa(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    chamadas = _resumo_falso(monkeypatch)
    env = _env_ia(url_teste, RADAR_MODELO_IA_FORTE="anthropic:claude-haiku-5-5")
    r = runner.invoke(app, ["ia", "analisar", "--dados-dir", str(tmp_path)], env=env)
    assert r.exit_code == 0, r.output
    aviso = "modelo forte externo desligado: RADAR_IA_PERMITE_EXTERNO=false"
    assert r.output.count(aviso) == 1
    assert chamadas[0]["reler_abaixo_de"] is None


def test_ia_analisar_com_forte_libera_reler_e_diz_o_modelo(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    chamadas = _resumo_falso(monkeypatch)
    env = _env_ia(
        url_teste,
        RADAR_MODELO_IA_FORTE="anthropic:claude-haiku-5-5",
        RADAR_IA_PERMITE_EXTERNO="true",
        RADAR_IA_CONFIANCA_MINIMA="0.8",
        ANTHROPIC_API_KEY="chave-de-teste",
    )
    r = runner.invoke(app, ["ia", "analisar", "--dados-dir", str(tmp_path)], env=env)
    assert r.exit_code == 0, r.output
    assert "modelo forte externo desligado" not in r.output
    assert "anthropic:claude-haiku-5-5" in r.output
    assert "ou quando o modelo local falha" in " ".join(r.output.split())
    assert chamadas[0]["reler_abaixo_de"] == Decimal("0.8")


def test_ajuda_do_ia_analisar_fala_do_modelo_forte() -> None:
    r = runner.invoke(app, ["ia", "analisar", "--help"])
    ajuda = " ".join(r.output.replace("│", " ").split())
    assert "RADAR_MODELO_IA_FORTE" in ajuda and "quando o modelo local falha" in ajuda


def test_ia_analisar_com_forte_sem_chave_avisa_e_nao_rele(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    chamadas = _resumo_falso(monkeypatch)
    env = _env_ia(
        url_teste,
        RADAR_MODELO_IA_FORTE="anthropic:claude-haiku-5-5",
        RADAR_IA_PERMITE_EXTERNO="true",
        ANTHROPIC_API_KEY="",  # vazio vence o .env: conta como ausente
    )
    r = runner.invoke(app, ["ia", "analisar", "--dados-dir", str(tmp_path)], env=env)
    assert r.exit_code == 0, r.output
    assert r.output.count("modelo forte desligado: falta ANTHROPIC_API_KEY") == 1
    assert chamadas[0]["reler_abaixo_de"] is None


def test_andamento_mostra_a_confianca_e_a_escalada() -> None:
    analise = AnaliseMatricula((), False, None, "m", confianca=Decimal("0.60"), escalou=True)
    registro = RegistroAnalise(
        1, NUMERO, TipoDocumento.MATRICULA, "m", AGORA, True, analise, None, None, 2000
    )
    assert "confiança 0,60 (escalou para o modelo forte)" in _linha_do_andamento(registro)
    sem_nota = RegistroAnalise(
        1,
        NUMERO,
        TipoDocumento.MATRICULA,
        "m",
        AGORA,
        True,
        AnaliseMatricula((), False, None, "m"),
        None,
        None,
        2000,
    )
    assert "confiança" not in _linha_do_andamento(sem_nota)


def test_ia_ver_detalhes_trazem_a_nota_os_motivos_e_a_escalada() -> None:
    analise = AnaliseMatricula(
        (),
        False,
        None,
        "m",
        confianca=Decimal("0.60"),
        escalou=True,
        motivos_confianca=("trecho do R-9 não encontrado",),
    )
    registro = RegistroAnalise(
        1, NUMERO, TipoDocumento.MATRICULA, "m", AGORA, True, analise, None, None, 2000
    )
    detalhes = _detalhes_da_leitura(registro)
    assert "confiança da leitura 0,60" in detalhes and "escalou para o modelo forte" in detalhes
    assert "trecho do R-9 não encontrado" in detalhes


def test_ia_analisar_sem_configuracao_falha(
    fabrica: sessionmaker[Session], url_teste: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    chamadas = _resumo_falso(monkeypatch)
    r = runner.invoke(app, ["ia", "analisar"], env=_env_ia(url_teste))
    assert r.exit_code == 1 and "radar configurar" in r.output and chamadas == []


@pytest.mark.parametrize(
    ("extra", "trecho"),
    [
        ({"RADAR_MODELO_IA": "anthropic:claude-haiku-5-5"}, "RADAR_IA_PERMITE_EXTERNO"),
        ({"RADAR_OLLAMA_URL": "http://10.0.0.5:11434"}, "RADAR_OLLAMA_URL"),
        ({"RADAR_OCR_COMANDO": " "}, "RADAR_OCR_COMANDO"),
    ],
)
def test_ia_analisar_com_configuracao_que_vaza_ou_falta_para_antes(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    extra: dict[str, str],
    trecho: str,
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    chamadas = _resumo_falso(monkeypatch)
    r = runner.invoke(app, ["ia", "analisar"], env=_env_ia(url_teste, **extra))
    assert r.exit_code == 1 and trecho in r.output and chamadas == []
    assert "Traceback" not in r.output


def _gravar_analises(
    fabrica: sessionmaker[Session],
    *,
    com_erro_depois: bool = False,
    texto_matricula: str = MATRICULA_COM_CERTIDAO,
) -> None:
    with fabrica.begin() as s:
        doc = gravar_documento(
            s,
            RegistroDocumento(
                numero=NUMERO,
                tipo=TipoDocumento.MATRICULA,
                url="https://exemplo.test/m.pdf",
                status=StatusDocumento.BAIXADO,
                tentado_em=AGORA,
                arquivo=f"caixa/matriculas/{NUMERO}.pdf",
            ),
        )
        gravar_texto_ocr(s, doc, texto_matricula, 85.0)
        edital = gravar_documento(
            s,
            RegistroDocumento(
                numero=NUMERO,
                tipo=TipoDocumento.EDITAL,
                url="https://exemplo.test/e.pdf",
                status=StatusDocumento.BAIXADO,
                tentado_em=AGORA,
                codigo="EL00000000CPAEX",
                texto=EDITAL_OCUPADO_LONGO,
            ),
        )
        onus = (
            Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA),
            Onus(TipoOnus.HIPOTECA, "R-9", True, "R-9 HIPOTECA inventada pelo modelo"),
        )
        analise = AnaliseMatricula(
            onus,
            False,
            date(2026, 8, 28),
            "ollama:qwen3:8b",
            TRECHO_IMOVEL_INTEIRO,
            versao_prompt="2026-12-13",
        )
        gravar_analise(
            s,
            RegistroAnalise(
                documento_id=doc,
                numero=NUMERO,
                tipo=TipoDocumento.MATRICULA,
                modelo="ollama:qwen3:8b",
                criada_em=AGORA,
                ok=True,
                analise=analise,
                texto=None,
                erro=None,
                duracao_ms=61_000,
                confianca_ocr=85.0,
            ),
        )
        gravar_analise(
            s,
            RegistroAnalise(
                documento_id=edital,
                numero=NUMERO,
                tipo=TipoDocumento.EDITAL,
                modelo="ollama:qwen3:8b",
                criada_em=AGORA,
                ok=True,
                analise=AnaliseEdital(Ocupacao.OCUPADO, EDITAL_OCUPADO[:60], "ollama:qwen3:8b"),
                texto=None,
                erro=None,
                duracao_ms=5_000,
            ),
        )
        if com_erro_depois:
            gravar_analise(
                s,
                RegistroAnalise(
                    documento_id=doc,
                    numero=NUMERO,
                    tipo=TipoDocumento.MATRICULA,
                    modelo="ollama:qwen3:8b",
                    criada_em=AGORA + HORA,
                    ok=False,
                    analise=None,
                    texto=None,
                    erro="Ollama fora do ar: rode `ollama serve`",
                    duracao_ms=10,
                ),
            )


def test_ia_ver_mostra_onus_fracao_certidao_e_modelo(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _gravar_analises(fabrica)
    r = runner.invoke(app, ["ia", "ver", NUMERO], env=_env_ia(url_teste))
    assert r.exit_code == 0, r.output
    saida = " ".join(r.output.split())
    assert "R-4 · penhora · não cancelado" in saida
    assert TRECHO_PENHORA in saida
    assert "R-9 · hipoteca · cancelado" in saida
    assert "trecho não encontrado no texto da matrícula" in saida
    assert f'Fração ideal: não · trecho: "{TRECHO_IMOVEL_INTEIRO}"' in saida
    assert "Edital EL00000000CPAEX, lido por IA" in saida
    assert "Data da certidão: 28/08/2026 (confira no PDF)" in saida
    assert "Modelo: ollama:qwen3:8b · prompt 2026-12-13" in saida and "61 s" in saida
    assert "prompt não registrado" in saida  # o edital foi gravado sem a versão do prompt
    # Em venda direta o edital não vale: a leitura dele aparece marcada.
    linhas = [" ".join(linha.split()) for linha in r.output.splitlines()]
    [edital] = [linha for linha in linhas if linha.startswith("Edital EL00000000CPAEX")]
    assert edital.endswith("(leitura antiga: não vale mais)")
    [matricula] = [linha for linha in linhas if linha.startswith("Matrícula, lida por IA")]
    assert "leitura antiga" not in matricula
    assert "Ocupação: ocupado" in saida
    assert "confira no PDF" in saida and AVISO in saida


def test_ia_ver_mostra_a_ultima_tentativa_com_erro(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _gravar_analises(fabrica, com_erro_depois=True)
    r = runner.invoke(app, ["ia", "ver", NUMERO], env=_env_ia(url_teste))
    saida = " ".join(r.output.split())
    assert r.exit_code == 0, r.output
    assert "Ollama fora do ar" in saida and "R-4 · penhora" in saida


def test_ia_ver_nao_mostra_como_certa_a_data_que_nao_esta_no_texto(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _gravar_analises(fabrica, texto_matricula=MATRICULA_COM_PENHORA)
    r = runner.invoke(app, ["ia", "ver", NUMERO], env=_env_ia(url_teste))
    assert r.exit_code == 0, r.output
    saida = " ".join(r.output.split())
    assert (
        "Data da certidão: não encontrada no texto (o modelo disse 28/08/2026; confira no PDF)"
        in saida
    )


def test_ia_ver_marca_a_leitura_de_uma_matricula_antiga(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _gravar_analises(fabrica)
    with fabrica.begin() as s:
        gravar_documento(
            s,
            RegistroDocumento(
                numero=NUMERO,
                tipo=TipoDocumento.MATRICULA,
                url="https://exemplo.test/m.pdf",
                status=StatusDocumento.BAIXADO,
                tentado_em=AGORA + HORA,
                arquivo=f"caixa/matriculas/{NUMERO}.pdf",
            ),
        )
    r = runner.invoke(app, ["ia", "ver", NUMERO], env=_env_ia(url_teste))
    assert r.exit_code == 0, r.output
    linhas = [" ".join(linha.split()) for linha in r.output.splitlines()]
    [matricula] = [linha for linha in linhas if linha.startswith("Matrícula, lida por IA")]
    assert matricula.endswith("(leitura antiga: não vale mais)")


def test_ia_ver_sem_analise(fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = runner.invoke(app, ["ia", "ver", NUMERO], env=_env_ia(url_teste))
    assert r.exit_code == 0, r.output
    assert "ainda não analisada" in r.output


def test_ia_ver_de_imovel_desconhecido(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = runner.invoke(app, ["ia", "ver", "9999999999999"], env=_env_ia(url_teste))
    assert r.exit_code == 1 and "não encontrado" in r.output


class _OcrFalso:
    def __init__(self, comando: list[str]) -> None:
        self.comando = comando

    def ler_pdf(self, caminho: Path) -> TextoOcr:
        return TextoOcr((MATRICULA_COM_PENHORA,), 85.0)


class _AnalisadorFalso:
    def __init__(self, modelo: str, permite_externo: bool, **opcoes: Any) -> None:
        self.modelo, self.opcoes = modelo, opcoes

    def conferir(self) -> None:
        pass

    def analisar_matricula(
        self, texto: str, confianca_ocr: float | None = None
    ) -> AnaliseMatricula:
        penhora = Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA)
        return AnaliseMatricula((penhora,), False, date(2026, 8, 28), self.modelo)

    def analisar_edital(self, texto: str, numero: str, endereco: str) -> AnaliseEdital:
        return AnaliseEdital(None, None, self.modelo)


def test_ia_analisar_de_ponta_a_ponta_diz_o_numero_de_cada_imovel(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    pasta = tmp_path / "caixa" / "matriculas"
    pasta.mkdir(parents=True)
    (pasta / f"{NUMERO}.pdf").write_bytes(b"%PDF-1.4 exemplo")
    with fabrica.begin() as s:
        gravar_documento(
            s,
            RegistroDocumento(
                numero=NUMERO,
                tipo=TipoDocumento.MATRICULA,
                url="https://exemplo.test/m.pdf",
                status=StatusDocumento.BAIXADO,
                tentado_em=AGORA,
                arquivo=f"caixa/matriculas/{NUMERO}.pdf",
            ),
        )
    criados: list[_AnalisadorFalso] = []

    def criar(modelo: str, permite_externo: bool, **opcoes: Any) -> _AnalisadorFalso:
        criados.append(_AnalisadorFalso(modelo, permite_externo, **opcoes))
        return criados[-1]

    monkeypatch.setattr("radar.cli.main.OcrTesseract", _OcrFalso)
    monkeypatch.setattr("radar.adapters.ia.langchain_analyzer.LangChainAnalyzer", criar)
    env = _env_ia(
        url_teste,
        RADAR_OLLAMA_URL="http://localhost:11434",
        RADAR_OLLAMA_NUM_CTX="8192",
        RADAR_IA_TIMEOUT_S="90",
        ANTHROPIC_API_KEY="chave-de-teste",
    )
    r = runner.invoke(app, ["ia", "analisar", "--dados-dir", str(tmp_path)], env=env)
    assert r.exit_code == 0, r.output
    assert f"{NUMERO} · matrícula · lida" in r.output
    assert "IA: 1 analisada, 0 com erro; 0 pendentes." in r.output
    assert criados[0].opcoes["ollama_url"] == "http://localhost:11434"
    assert criados[0].opcoes["ollama_num_ctx"] == 8192
    assert criados[0].opcoes["timeout_s"] == 90
    # O modelo local (Ollama) não recebe a chave de nenhum provedor externo.
    assert criados[0].opcoes["api_key"] is None
    assert "chave-de-teste" not in r.output
    r = runner.invoke(app, ["ia", "ver", NUMERO], env=env)
    assert "R-4 · penhora · não cancelado" in " ".join(r.output.split())
