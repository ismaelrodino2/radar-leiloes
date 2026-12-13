import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from radar.cli.main import app
from radar.core.analise import AnaliseFalhou, AnaliseMatricula, Onus, TextoOcr, TipoOnus, UsoModelo
from tests.cli import runner
from tests.cli.test_ia_cli import _env_ia
from tests.ia_exemplos import MATRICULA_COM_PENHORA, TRECHO_PENHORA

ROTULOS = (
    '[{"arquivo": "matriculas/a.pdf", "onus": [{"tipo": "penhora", "cancelado": false}],'
    ' "fracao_ideal": false, "data_certidao": "2026-08-28"}]'
)


class _Ocr:
    chamadas = 0

    def __init__(self, comando: list[str]) -> None:
        pass

    def ler_pdf(self, caminho: Path) -> TextoOcr:
        _Ocr.chamadas += 1
        return TextoOcr((MATRICULA_COM_PENHORA,), 85.0)


class _Analisador:
    criados: list["_Analisador"] = []
    recebidos: list[tuple[str, str]] = []

    def __init__(self, modelo: str, permite_externo: bool, **opcoes: Any) -> None:
        self.modelo, self.permite_externo, self.opcoes = modelo, permite_externo, opcoes
        _Analisador.criados.append(self)

    def conferir(self) -> None:
        if not self.modelo.startswith("ollama:") and not self.permite_externo:
            raise AnaliseFalhou("modelo externo bloqueado: ligue RADAR_IA_PERMITE_EXTERNO")

    def analisar_matricula(
        self, texto: str, confianca_ocr: float | None = None
    ) -> AnaliseMatricula:
        _Analisador.recebidos.append((self.modelo, texto))
        if "fora" in self.modelo:
            raise AnaliseFalhou("Ollama fora do ar: rode `ollama serve`")
        penhora = Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA)
        uso = UsoModelo(self.modelo, 1_000_000, 0, 2.0)
        return AnaliseMatricula((penhora,), False, date(2026, 8, 28), self.modelo, usos=(uso,))


@pytest.fixture(autouse=True)
def _dubles(monkeypatch: pytest.MonkeyPatch) -> None:
    _Ocr.chamadas = 0
    _Analisador.criados, _Analisador.recebidos = [], []
    monkeypatch.setattr("radar.cli.main.OcrTesseract", _Ocr)
    monkeypatch.setattr("radar.adapters.ia.langchain_analyzer.LangChainAnalyzer", _Analisador)


def _preparar(tmp_path: Path, rotulos: str | None = ROTULOS) -> Path:
    pasta = tmp_path / "avaliacao"
    pasta.mkdir()
    if rotulos is not None:
        (pasta / "rotulos.json").write_text(rotulos, encoding="utf-8")
    return pasta


def _avaliar(url_teste: str, tmp_path: Path, *args: str, **env: str) -> Any:
    return runner.invoke(
        app,
        ["ia", "avaliar", "--dados-dir", str(tmp_path), *args],
        env=_env_ia(url_teste, **env),
    )


def test_sem_rotulos_diz_o_caminho_e_a_pendencia(url_teste: str, tmp_path: Path) -> None:
    r = _avaliar(url_teste, tmp_path, "--modelos", "ollama:qwen3:8b")
    assert r.exit_code == 1
    assert "dados/avaliacao/rotulos.json" in r.output and "pendencias-usuario" in r.output
    assert _Ocr.chamadas == 0


def test_compara_local_e_grava_o_relatorio(url_teste: str, tmp_path: Path) -> None:
    _preparar(tmp_path)
    r = _avaliar(url_teste, tmp_path, "--modelos", "ollama:qwen3:8b,ollama:outro")
    assert r.exit_code == 0, r.output
    assert "ollama:qwen3:8b" in r.output and "ollama:outro" in r.output
    assert "Estudo e triagem, não assessoria jurídica nem financeira." in r.output
    relatorios = list((tmp_path / "avaliacao" / "relatorios").glob("*.csv"))
    # Com segundos: duas avaliações no mesmo minuto não se sobrescrevem.
    assert len(relatorios) == 1 and len(relatorios[0].stem) == len("20261212-153045")
    with relatorios[0].open(encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    assert [linha["modelo"] for linha in linhas] == ["ollama:qwen3:8b", "ollama:outro"]
    assert linhas[0]["revocacao_onus"] == "1.00" and linhas[0]["custo_total_usd"] == "0"
    assert _Ocr.chamadas == 1
    # só locais e sem --langsmith: o texto vai como está
    assert _Analisador.recebidos[0][1] == MATRICULA_COM_PENHORA


def test_externo_sem_permissao_e_erro_antes_do_ocr(url_teste: str, tmp_path: Path) -> None:
    _preparar(tmp_path)
    r = _avaliar(url_teste, tmp_path, "--modelos", "ollama:qwen3:8b,anthropic:claude-haiku-5-5")
    assert r.exit_code == 1 and "RADAR_IA_PERMITE_EXTERNO" in r.output
    assert _Ocr.chamadas == 0 and _Analisador.recebidos == []


def test_externo_recebe_o_mesmo_texto_anonimizado_que_o_local(
    url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(tmp_path)
    monkeypatch.setattr("radar.cli.main.PRECOS_PADRAO", tmp_path / "precos.toml")
    (tmp_path / "precos.toml").write_text(
        '["anthropic:claude-haiku-5-5"]\nentrada = 1.00\nsaida = 5.00\n', encoding="utf-8"
    )
    r = _avaliar(
        url_teste,
        tmp_path,
        "--modelos",
        "ollama:qwen3:8b,anthropic:claude-haiku-5-5",
        RADAR_IA_PERMITE_EXTERNO="true",
        ANTHROPIC_API_KEY="chave-de-teste",
    )
    assert r.exit_code == 0, r.output
    (_, a), (_, b) = _Analisador.recebidos
    assert a == b and "000.000.000-00" not in a and "[CPF]" in a
    assert "chave-de-teste" not in r.output
    api = _Analisador.criados[1]
    assert api.opcoes["api_key"].get_secret_value() == "chave-de-teste"
    # 1 milhão de tokens de entrada a US$ 1,00 por milhão; o Ollama local custa zero
    with next((tmp_path / "avaliacao" / "relatorios").glob("*.csv")).open(
        encoding="utf-8", newline=""
    ) as f:
        linhas = list(csv.DictReader(f))
    assert [Decimal(linha["custo_total_usd"]) for linha in linhas] == [0, 1]


def test_externo_sem_preco_e_erro_antes_do_ocr(
    url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(tmp_path)
    (tmp_path / "precos.toml").write_text("", encoding="utf-8")
    monkeypatch.setattr("radar.cli.main.PRECOS_PADRAO", tmp_path / "precos.toml")
    r = _avaliar(
        url_teste,
        tmp_path,
        "--modelos",
        "anthropic:claude-haiku-5-5",
        RADAR_IA_PERMITE_EXTERNO="true",
    )
    assert r.exit_code == 1 and "precos_modelos.toml" in r.output and _Ocr.chamadas == 0


def test_recusa_tracing_mesmo_com_langsmith(url_teste: str, tmp_path: Path) -> None:
    _preparar(tmp_path)
    r = _avaliar(
        url_teste,
        tmp_path,
        "--modelos",
        "ollama:qwen3:8b",
        "--langsmith",
        LANGSMITH_TRACING="true",
    )
    assert r.exit_code == 1 and "sairia da máquina" in r.output and _Ocr.chamadas == 0


def test_langsmith_sem_chave_roda_so_local(url_teste: str, tmp_path: Path) -> None:
    _preparar(tmp_path)
    r = _avaliar(
        url_teste, tmp_path, "--modelos", "ollama:qwen3:8b", "--langsmith", LANGSMITH_API_KEY=""
    )
    assert r.exit_code == 0, r.output
    assert "LangSmith indisponível; resultados só locais" in r.output
    assert list((tmp_path / "avaliacao" / "relatorios").glob("*.csv"))


def test_langsmith_com_chave_anonimiza_tudo_e_envia(
    url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(tmp_path)
    enviados: list[dict[str, Any]] = []

    def enviar(nome: str, entradas: Any, metricas: Any, **k: Any) -> str:
        enviados.append({"nome": nome, "entradas": entradas, "metricas": metricas, **k})
        return "https://smith.exemplo/d/1"

    monkeypatch.setattr("radar.adapters.ia.langsmith.enviar_avaliacao", enviar)
    r = _avaliar(
        url_teste,
        tmp_path,
        "--modelos",
        "ollama:qwen3:8b",
        "--langsmith",
        LANGSMITH_API_KEY="chave-ls",
    )
    assert r.exit_code == 0, r.output
    assert "https://smith.exemplo/d/1" in r.output and "chave-ls" not in r.output
    # com --langsmith, até o modelo local recebe o texto anonimizado
    assert "[CPF]" in _Analisador.recebidos[0][1]
    assert enviados[0]["api_key"].get_secret_value() == "chave-ls"
    assert enviados[0]["entradas"][0][0] == _Analisador.recebidos[0][1]
    assert enviados[0]["metricas"][0].modelo == "ollama:qwen3:8b"
    relatorio = next((tmp_path / "avaliacao" / "relatorios").glob("*.csv"))
    assert enviados[0]["nome"] == f"radar-matriculas-{relatorio.stem}"


def test_erro_do_modelo_aparece_na_tabela_e_a_leva_segue(url_teste: str, tmp_path: Path) -> None:
    _preparar(tmp_path)
    r = _avaliar(url_teste, tmp_path, "--modelos", "ollama:fora,ollama:qwen3:8b")
    assert r.exit_code == 0, r.output
    with next((tmp_path / "avaliacao" / "relatorios").glob("*.csv")).open(
        encoding="utf-8", newline=""
    ) as f:
        linhas = list(csv.DictReader(f))
    assert linhas[0]["erros"] == "1" and linhas[1]["erros"] == "0"


def test_modelo_mal_escrito_e_lista_vazia(url_teste: str, tmp_path: Path) -> None:
    _preparar(tmp_path)
    assert _avaliar(url_teste, tmp_path, "--modelos", "semprovedor").exit_code == 1
    assert _avaliar(url_teste, tmp_path, "--modelos", " , ").exit_code == 1


def test_rotulos_invalidos_viram_erro(url_teste: str, tmp_path: Path) -> None:
    _preparar(tmp_path, '[{"arquivo": "a.pdf", "onus": [{"tipo": "assombracao"}]}]')
    r = _avaliar(url_teste, tmp_path, "--modelos", "ollama:qwen3:8b")
    assert r.exit_code == 1 and "item 1" in r.output


def test_ollama_remoto_nao_precisa_de_preco(
    url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Ollama em outra máquina leva o texto para fora (vai anonimizado), mas não cobra por token.
    _preparar(tmp_path)
    monkeypatch.setattr("radar.cli.main.PRECOS_PADRAO", tmp_path / "nao-existe.toml")
    r = _avaliar(
        url_teste,
        tmp_path,
        "--modelos",
        "ollama:qwen3:8b",
        RADAR_IA_PERMITE_EXTERNO="true",
        RADAR_OLLAMA_URL="http://192.0.2.10:11434",
    )
    assert r.exit_code == 0, r.output
    assert "[CPF]" in _Analisador.recebidos[0][1]
