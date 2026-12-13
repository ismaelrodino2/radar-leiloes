from datetime import date
from typing import Any

import httpx
import pytest
from langchain_core.exceptions import OutputParserException
from langchain_core.messages import AIMessage
from pydantic import BaseModel, SecretStr, ValidationError

from radar.adapters.ambiente import Ambiente
from radar.adapters.ia import langchain_analyzer
from radar.adapters.ia.langchain_analyzer import LangChainAnalyzer, separar_modelo
from radar.adapters.ia.prompts import VERSAO_PROMPT
from radar.core.analise import AnaliseFalhou, AnaliseMatricula, Onus, TipoOnus, UsoModelo
from radar.core.anonimizar import TextoAnonimo, anonimizar
from radar.core.anotacoes import Ocupacao
from tests.ia_exemplos import EDITAL_OCUPADO, MATRICULA_COM_PENHORA

NUMERO = "1000000000001"
ENDERECO = "RUA EXEMPLO, N. 10"


class ModeloFalso:
    """Imita `with_structured_output(..., include_raw=True)`: raw, parsed e parsing_error."""

    def __init__(
        self,
        resposta: Any = None,
        erro: Exception | None = None,
        uso: dict[str, int] | None = None,
    ) -> None:
        self.resposta = resposta
        self.erro = erro
        self.uso = uso
        self.recebido: list[Any] = []
        self.esquema: Any = None
        self.include_raw: bool | None = None

    def with_structured_output(self, esquema: Any, include_raw: bool = False) -> "ModeloFalso":
        self.esquema, self.include_raw = esquema, include_raw
        return self

    def invoke(self, mensagens: Any) -> Any:
        self.recebido.append(mensagens)
        if self.erro:
            raise self.erro
        bruto = AIMessage(content="", usage_metadata=self.uso) if self.uso else AIMessage("")
        try:
            return {
                "raw": bruto,
                "parsed": self.esquema.model_validate(self.resposta),
                "parsing_error": None,
            }
        except ValidationError as erro:
            return {"raw": bruto, "parsed": None, "parsing_error": erro}


RESPOSTA = {
    "onus": [
        {
            "tipo": "penhora",
            "ato": "R-4",
            "cancelado": False,
            "trecho": "R-4 PENHORA",
            "trecho_cancelamento": None,
        }
    ],
    "fracao_ideal": False,
    "data_certidao": "2026-08-28",
}


def _analisador(
    falso: ModeloFalso, modelo: str = "ollama:qwen3:8b", externo: bool = False
) -> LangChainAnalyzer:
    return LangChainAnalyzer(modelo, externo, criar_modelo=lambda p, n: falso)


def test_separar_modelo() -> None:
    assert separar_modelo("ollama:qwen3:8b") == ("ollama", "qwen3:8b")


def test_converte_para_o_core() -> None:
    a = _analisador(ModeloFalso(RESPOSTA)).analisar_matricula(MATRICULA_COM_PENHORA)
    assert a == AnaliseMatricula(
        (Onus(TipoOnus.PENHORA, "R-4", False, "R-4 PENHORA"),),
        False,
        date(2026, 8, 28),
        "ollama:qwen3:8b",
        anonimizado=False,
        versao_prompt=VERSAO_PROMPT,
        tamanho_texto=len(MATRICULA_COM_PENHORA),
        usos=a.usos,
    )
    assert len(a.usos) == 1


def test_externo_registra_que_anonimizou_e_o_tamanho_enviado() -> None:
    falso = ModeloFalso(RESPOSTA)
    analisador = _analisador(falso, "anthropic:claude-haiku-5-5", True)
    a = analisador.analisar_matricula(MATRICULA_COM_PENHORA)
    assert a.anonimizado is True and a.versao_prompt == VERSAO_PROMPT
    assert a.tamanho_texto == len(anonimizar(MATRICULA_COM_PENHORA).texto)
    edital = ModeloFalso({"ocupacao": None, "trecho": None})
    e = _analisador(edital, "anthropic:claude-haiku-5-5", True).analisar_edital(
        EDITAL_OCUPADO, NUMERO, ENDERECO
    )
    assert e.anonimizado is True and e.versao_prompt == VERSAO_PROMPT
    assert e.tamanho_texto == len(EDITAL_OCUPADO)
    local = _analisador(ModeloFalso({"ocupacao": None, "trecho": None})).analisar_edital(
        EDITAL_OCUPADO, NUMERO, ENDERECO
    )
    assert local.anonimizado is False


def test_ollama_recebe_texto_completo() -> None:
    falso = ModeloFalso(RESPOSTA)
    _analisador(falso).analisar_matricula(MATRICULA_COM_PENHORA)
    assert "000.000.000-00" in str(falso.recebido[0])


def test_externo_bloqueado_por_padrao() -> None:
    falso = ModeloFalso(RESPOSTA)
    analisador = _analisador(falso, "anthropic:claude-haiku-5-5", False)
    with pytest.raises(AnaliseFalhou, match="RADAR_IA_PERMITE_EXTERNO"):
        analisador.analisar_matricula("x")
    assert falso.recebido == []


def test_externo_recusa_texto_que_ainda_parece_ter_cpf(monkeypatch: pytest.MonkeyPatch) -> None:
    # Uma anonimização que deixasse escapar o número: a última checagem segura o envio.
    def sem_anonimizar(texto: str, manter: str | None = None) -> TextoAnonimo:
        return TextoAnonimo(texto, 0)

    monkeypatch.setattr(langchain_analyzer, "anonimizar", sem_anonimizar)
    falso = ModeloFalso(RESPOSTA)
    analisador = _analisador(falso, "anthropic:claude-haiku-5-5", True)
    mensagem = "texto anonimizado ainda parece ter CPF/CNPJ: documento não enviado"
    with pytest.raises(AnaliseFalhou, match=f"^{mensagem}$"):
        analisador.analisar_matricula(MATRICULA_COM_PENHORA)
    with pytest.raises(AnaliseFalhou, match=f"^{mensagem}$"):
        analisador.analisar_edital("Edital. Arrematante com CPF 000,111,222-33.", NUMERO, ENDERECO)
    assert falso.recebido == []


def test_edital_externo_mantem_o_numero_do_imovel() -> None:
    falso = ModeloFalso({"ocupacao": None, "trecho": None})
    analisador = _analisador(falso, "anthropic:claude-haiku-5-5", True)
    analisador.analisar_edital(f"Lote 1: imóvel nº {NUMERO}, CPF 000,111,222-33.", NUMERO, ENDERECO)
    [(_, _prompt), (_, enviado)] = falso.recebido[0]
    assert NUMERO in enviado and "000,111,222-33" not in enviado


def test_ollama_local_nao_passa_pela_checagem_de_cpf() -> None:
    falso = ModeloFalso(RESPOSTA)
    _analisador(falso).analisar_matricula(MATRICULA_COM_PENHORA)
    assert len(falso.recebido) == 1


def test_externo_recebe_texto_anonimizado() -> None:
    falso = ModeloFalso(RESPOSTA)
    _analisador(falso, "anthropic:claude-haiku-5-5", True).analisar_matricula(MATRICULA_COM_PENHORA)
    enviado = str(falso.recebido[0])
    assert "000.000.000-00" not in enviado and "FULANO" not in enviado


def test_resposta_fora_do_esquema() -> None:
    with pytest.raises(AnaliseFalhou, match="fora do formato"):
        _analisador(ModeloFalso({"onus": "muitos"})).analisar_matricula("x" * 600)


@pytest.mark.parametrize(
    "erro", [httpx.ConnectError("recusada"), ConnectionError("Failed to connect to Ollama")]
)
def test_ollama_fora_do_ar(erro: Exception) -> None:
    with pytest.raises(AnaliseFalhou, match="ollama serve"):
        _analisador(ModeloFalso(erro=erro)).analisar_matricula("x" * 600)


def test_outro_erro_do_modelo_vira_falha_com_mensagem() -> None:
    with pytest.raises(AnaliseFalhou, match="boom"):
        _analisador(ModeloFalso(erro=RuntimeError("boom"))).analisar_matricula("x" * 600)


def test_edital_converte_para_o_core() -> None:
    falso = ModeloFalso({"ocupacao": "ocupado", "trecho": "ocupado por terceiros"})
    a = _analisador(falso).analisar_edital(EDITAL_OCUPADO, NUMERO, ENDERECO)
    assert a.ocupacao is Ocupacao.OCUPADO
    assert a.trecho == "ocupado por terceiros"
    assert a.modelo == "ollama:qwen3:8b"


def test_edital_sem_mencao() -> None:
    a = _analisador(ModeloFalso({"ocupacao": None, "trecho": None})).analisar_edital(
        "x", NUMERO, ENDERECO
    )
    assert a.ocupacao is None and a.trecho is None


def test_ambiente_tem_padroes_da_ia() -> None:
    amb = Ambiente(database_url="x", _env_file=None)
    assert amb.modelo_ia == "ollama:qwen3:8b"
    assert amb.ia_permite_externo is False
    assert amb.ollama_url == "http://127.0.0.1:11434"


def test_parse_do_langchain_vira_fora_do_formato() -> None:
    erro = OutputParserException("Failed to parse")
    with pytest.raises(AnaliseFalhou, match="fora do formato"):
        _analisador(ModeloFalso(erro=erro)).analisar_matricula("x" * 600)


def test_ollama_remoto_bloqueado() -> None:
    falso = ModeloFalso(RESPOSTA)
    analisador = LangChainAnalyzer(
        "ollama:qwen3:8b",
        False,
        criar_modelo=lambda p, n: falso,
        ollama_url="http://10.0.0.5:11434",
    )
    with pytest.raises(AnaliseFalhou, match="RADAR_OLLAMA_URL"):
        analisador.analisar_matricula(MATRICULA_COM_PENHORA)
    assert falso.recebido == []


def test_ollama_remoto_liberado_recebe_anonimizado() -> None:
    falso = ModeloFalso(RESPOSTA)
    LangChainAnalyzer(
        "ollama:qwen3:8b", True, criar_modelo=lambda p, n: falso, ollama_url="http://10.0.0.5:11434"
    ).analisar_matricula(MATRICULA_COM_PENHORA)
    assert "000.000.000-00" not in str(falso.recebido[0])


@pytest.mark.parametrize(
    "url", ["http://localhost:11434", "http://127.0.0.1:11434", "http://[::1]:11434"]
)
def test_ollama_loopback_recebe_texto_completo(url: str) -> None:
    falso = ModeloFalso(RESPOSTA)
    LangChainAnalyzer(
        "ollama:qwen3:8b", False, criar_modelo=lambda p, n: falso, ollama_url=url
    ).analisar_matricula(MATRICULA_COM_PENHORA)
    assert "000.000.000-00" in str(falso.recebido[0])


def test_conexao_de_provedor_externo_nao_diz_ollama() -> None:
    falso = ModeloFalso(erro=httpx.ConnectError("x"))
    with pytest.raises(AnaliseFalhou, match="provedor anthropic") as e:
        _analisador(falso, "anthropic:claude-haiku-5-5", True).analisar_matricula("x" * 600)
    assert "ollama" not in str(e.value).lower()


def test_erro_generico_nao_repete_texto_do_documento() -> None:
    erro = RuntimeError("falhou em 000.000.000-00 " + "y" * 500 + "\nsegunda linha SEGREDO")
    with pytest.raises(AnaliseFalhou) as e:
        _analisador(ModeloFalso(erro=erro)).analisar_matricula("x" * 600)
    mensagem = str(e.value)
    assert "RuntimeError" in mensagem and len(mensagem) < 300
    assert "000.000.000-00" not in mensagem and "SEGREDO" not in mensagem


@pytest.mark.parametrize("modelo", ["qwen3", "ollama:", ":qwen3"])
def test_modelo_sem_provedor(modelo: str) -> None:
    with pytest.raises(AnaliseFalhou, match="provedor:modelo"):
        _analisador(ModeloFalso(RESPOSTA), modelo).analisar_matricula("x")


def test_fabrica_padrao_passa_base_url_so_para_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[tuple[str, dict[str, Any]]] = []

    def falso_init(nome: str, **kwargs: Any) -> ModeloFalso:
        chamadas.append((nome, kwargs))
        return ModeloFalso(RESPOSTA)

    monkeypatch.setattr(langchain_analyzer, "init_chat_model", falso_init)
    LangChainAnalyzer("ollama:qwen3:8b", True, ollama_url="http://127.0.0.1:1").analisar_matricula(
        "x"
    )
    LangChainAnalyzer("anthropic:claude-haiku-5-5", True).analisar_matricula("x")
    assert chamadas[0][1]["base_url"] == "http://127.0.0.1:1"
    assert chamadas[0][1]["model_provider"] == "ollama"
    # Contexto grande: o texto longo do OCR não é cortado em silêncio.
    assert chamadas[0][1]["num_ctx"] == 16384
    assert "base_url" not in chamadas[1][1] and "num_ctx" not in chamadas[1][1]


def test_num_ctx_configuravel(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas: list[dict[str, Any]] = []

    def falso_init(nome: str, **kwargs: Any) -> ModeloFalso:
        chamadas.append(kwargs)
        return ModeloFalso(RESPOSTA)

    monkeypatch.setattr(langchain_analyzer, "init_chat_model", falso_init)
    LangChainAnalyzer("ollama:qwen3:8b", False, ollama_num_ctx=32768).analisar_matricula("x")
    assert chamadas[0]["num_ctx"] == 32768
    amb = Ambiente(database_url="x", _env_file=None)
    assert amb.ollama_num_ctx == 16384


def test_ollama_sem_raciocinio(monkeypatch: pytest.MonkeyPatch) -> None:
    # Num CPU, o "pensar em voz alta" do qwen3 custa dezenas de minutos por matrícula.
    chamadas: list[dict[str, Any]] = []

    def falso_init(nome: str, **kwargs: Any) -> ModeloFalso:
        chamadas.append(kwargs)
        return ModeloFalso(RESPOSTA)

    monkeypatch.setattr(langchain_analyzer, "init_chat_model", falso_init)
    LangChainAnalyzer("ollama:qwen3:8b", False).analisar_matricula("x")
    LangChainAnalyzer("anthropic:claude-haiku-5-5", True).analisar_matricula("x")
    assert chamadas[0]["reasoning"] is False
    assert "reasoning" not in chamadas[1]


def test_edital_externo_recebe_texto_anonimizado() -> None:
    falso = ModeloFalso({"ocupacao": None, "trecho": None})
    _analisador(falso, "anthropic:claude-haiku-5-5", True).analisar_edital(
        "Proprietário: FULANO DE TAL, CPF 000.000.000-00", NUMERO, ENDERECO
    )
    enviado = str(falso.recebido[0])
    assert "000.000.000-00" not in enviado and "FULANO" not in enviado


def test_trecho_cancelamento_e_convertido() -> None:
    resposta = {
        "onus": [
            {
                "tipo": "penhora",
                "ato": "R-4",
                "cancelado": True,
                "trecho": "R-4 PENHORA",
                "trecho_cancelamento": "AV-5 CANCELAMENTO",
            }
        ]
    }
    a = _analisador(ModeloFalso(resposta)).analisar_matricula("x")
    assert a.onus[0].trecho_cancelamento == "AV-5 CANCELAMENTO"
    assert a.onus[0].cancelado is True


@pytest.mark.parametrize(
    "resposta",
    [
        {"onus": [], "data_certidao": "ontem"},
        {"onus": [{"tipo": "hipoteca2", "cancelado": False, "trecho": "x"}]},
    ],
)
def test_data_ou_tipo_invalidos_viram_fora_do_formato(resposta: dict[str, Any]) -> None:
    with pytest.raises(AnaliseFalhou, match="fora do formato"):
        _analisador(ModeloFalso(resposta)).analisar_matricula("x" * 600)


def test_expoe_o_nome_do_modelo() -> None:
    assert _analisador(ModeloFalso(RESPOSTA)).modelo == "ollama:qwen3:8b"


@pytest.mark.parametrize(
    ("modelo", "url", "trecho"),
    [
        ("anthropic:claude-haiku-5-5", "http://127.0.0.1:11434", "RADAR_IA_PERMITE_EXTERNO"),
        ("ollama:qwen3:8b", "http://10.0.0.5:11434", "RADAR_OLLAMA_URL"),
        ("qwen3", "http://127.0.0.1:11434", "provedor:modelo"),
    ],
)
def test_conferir_recusa_configuracao_antes_de_chamar(modelo: str, url: str, trecho: str) -> None:
    falso = ModeloFalso(RESPOSTA)
    analisador = LangChainAnalyzer(modelo, False, criar_modelo=lambda p, n: falso, ollama_url=url)
    with pytest.raises(AnaliseFalhou, match=trecho):
        analisador.conferir()
    assert falso.recebido == []


def test_conferir_aceita_ollama_local_e_externo_liberado() -> None:
    falso = ModeloFalso(RESPOSTA)
    LangChainAnalyzer("ollama:qwen3:8b", False, criar_modelo=lambda p, n: falso).conferir()
    LangChainAnalyzer("anthropic:x", True, criar_modelo=lambda p, n: falso).conferir()
    assert falso.recebido == []


def test_edital_pergunta_pelo_lote_do_imovel() -> None:
    falso = ModeloFalso({"ocupacao": None, "trecho": None})
    _analisador(falso).analisar_edital(EDITAL_OCUPADO, NUMERO, ENDERECO)
    enviado = str(falso.recebido[0])
    assert NUMERO in enviado and ENDERECO in enviado and EDITAL_OCUPADO in enviado


def test_trecho_da_fracao_e_convertido() -> None:
    resposta = {**RESPOSTA, "fracao_ideal": True, "trecho_fracao": "fração ideal de 50%"}
    a = _analisador(ModeloFalso(resposta)).analisar_matricula(MATRICULA_COM_PENHORA)
    assert a.fracao_ideal is True and a.trecho_fracao == "fração ideal de 50%"


def _fabrica_que_registra(
    monkeypatch: pytest.MonkeyPatch,
) -> list[tuple[str, dict[str, Any]]]:
    chamadas: list[tuple[str, dict[str, Any]]] = []

    def falso_init(nome: str, **kwargs: Any) -> ModeloFalso:
        chamadas.append((nome, kwargs))
        return ModeloFalso(RESPOSTA)

    monkeypatch.setattr(langchain_analyzer, "init_chat_model", falso_init)
    return chamadas


def test_chave_vai_para_o_provedor_externo_e_nunca_para_o_ollama(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chamadas = _fabrica_que_registra(monkeypatch)
    chave = SecretStr("chave-de-teste")
    LangChainAnalyzer("anthropic:claude-haiku-5-5", True, api_key=chave).analisar_matricula("x")
    LangChainAnalyzer("ollama:qwen3:8b", False, api_key=chave).analisar_matricula("x")
    LangChainAnalyzer("anthropic:claude-haiku-5-5", True).analisar_matricula("x")
    assert chamadas[0][1]["api_key"] == chave
    assert "api_key" not in chamadas[1][1] and "api_key" not in chamadas[2][1]


def test_tempo_limite_vai_para_o_cliente(monkeypatch: pytest.MonkeyPatch) -> None:
    chamadas = _fabrica_que_registra(monkeypatch)
    LangChainAnalyzer("ollama:qwen3:8b", False).analisar_matricula("x")
    LangChainAnalyzer("ollama:qwen3:8b", False, timeout_s=30).analisar_matricula("x")
    LangChainAnalyzer("anthropic:claude-haiku-5-5", True, timeout_s=45).analisar_matricula("x")
    assert chamadas[0][1]["client_kwargs"] == {"trust_env": False, "timeout": 600}
    assert chamadas[1][1]["client_kwargs"]["timeout"] == 30
    assert chamadas[2][1]["timeout"] == 45


class _Esquema(BaseModel):
    campo: int


def test_erro_ao_montar_o_modelo_nao_e_fora_do_formato() -> None:
    def criar(provedor: str, nome: str) -> Any:
        _Esquema.model_validate({})  # ValidationError, como um provedor mal configurado

    analisador = LangChainAnalyzer("anthropic:claude-haiku-5-5", True, criar_modelo=criar)
    with pytest.raises(AnaliseFalhou) as e:
        analisador.analisar_matricula("x" * 600)
    assert "fora do formato" not in str(e.value)
    assert "configurar o modelo anthropic:claude-haiku-5-5" in str(e.value)


def test_erro_ao_montar_o_modelo_nao_mostra_a_chave() -> None:
    def criar(provedor: str, nome: str) -> Any:
        raise RuntimeError("chave chave-de-teste recusada")

    analisador = LangChainAnalyzer(
        "anthropic:x", True, criar_modelo=criar, api_key=SecretStr("chave-de-teste")
    )
    with pytest.raises(AnaliseFalhou) as e:
        analisador.analisar_matricula("x" * 600)
    assert "chave-de-teste" not in str(e.value) and "RuntimeError" in str(e.value)


class _ErroDoProvedor(Exception):
    pass


def _erro_com_causa_de_timeout() -> Exception:
    try:
        try:
            raise httpx.ReadTimeout("lento")
        except httpx.ReadTimeout as causa:
            raise _ErroDoProvedor("Request timed out.") from causa
    except _ErroDoProvedor as erro:
        return erro


@pytest.mark.parametrize(
    "erro", [httpx.ReadTimeout("lento"), TimeoutError("lento"), _erro_com_causa_de_timeout()]
)
def test_modelo_que_nao_responde_a_tempo(erro: Exception) -> None:
    analisador = LangChainAnalyzer(
        "ollama:qwen3:8b", False, criar_modelo=lambda p, n: ModeloFalso(erro=erro), timeout_s=30
    )
    with pytest.raises(AnaliseFalhou, match="o modelo não respondeu em 30 s"):
        analisador.analisar_matricula("x" * 600)


def test_resumo_do_erro_troca_a_chave_antes_de_truncar() -> None:
    chave = "sk-ant-QWERTYUIOPASDFGH"
    erro = RuntimeError("falha " + "x" * 184 + f" {chave} fim")
    resumo = langchain_analyzer._resumo_do_erro(erro, SecretStr(chave))
    for i in range(len(chave) - 5):
        assert chave[i : i + 6] not in resumo


def test_usos_traz_os_tokens_e_a_duracao_da_chamada() -> None:
    uso = {"input_tokens": 1200, "output_tokens": 80, "total_tokens": 1280}
    relogio = iter([10.0, 12.5])
    analisador = LangChainAnalyzer(
        "ollama:qwen3:8b",
        False,
        criar_modelo=lambda p, n: ModeloFalso(RESPOSTA, uso=uso),
        relogio=lambda: next(relogio),
    )
    a = analisador.analisar_matricula(MATRICULA_COM_PENHORA)
    assert a.usos == (UsoModelo("ollama:qwen3:8b", 1200, 80, 2.5),)


def test_sem_usage_metadata_registra_zeros_sem_quebrar() -> None:
    falso = ModeloFalso(RESPOSTA)
    a = _analisador(falso).analisar_matricula(MATRICULA_COM_PENHORA)
    assert falso.include_raw is True
    [uso] = a.usos
    assert (uso.modelo, uso.tokens_entrada, uso.tokens_saida) == ("ollama:qwen3:8b", 0, 0)
    assert uso.duracao_s >= 0


def test_resposta_sem_o_bruto_tambem_nao_quebra() -> None:
    class SemBruto(ModeloFalso):
        def invoke(self, mensagens: Any) -> Any:
            return {"parsed": self.esquema.model_validate(self.resposta), "parsing_error": None}

    a = _analisador(SemBruto(RESPOSTA)).analisar_matricula(MATRICULA_COM_PENHORA)
    assert a.usos[0].tokens_entrada == 0
