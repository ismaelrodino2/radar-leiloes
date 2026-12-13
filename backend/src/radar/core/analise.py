from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from radar.core.anotacoes import Ocupacao
from radar.core.documentos import TipoDocumento


class AnaliseFalhou(Exception):
    """A leitura do documento pelo modelo não deu resultado (modelo fora do ar, saída inválida)."""


@dataclass(frozen=True)
class TextoOcr:
    """Texto lido de um PDF escaneado, uma string por página."""

    paginas: tuple[str, ...]
    # 0 a 100: média da confiança das palavras que o OCR reconheceu; None se não leu nenhuma.
    confianca_media: float | None

    @property
    def texto(self) -> str:
        return "\n\n".join(self.paginas)


class Ocr(Protocol):
    def ler_pdf(self, caminho: Path) -> TextoOcr: ...


class TipoOnus(StrEnum):
    PENHORA = "penhora"
    INDISPONIBILIDADE = "indisponibilidade"
    ARROLAMENTO = "arrolamento"
    ACAO_JUDICIAL = "acao_judicial"
    HIPOTECA = "hipoteca"
    USUFRUTO = "usufruto"
    ALIENACAO_FIDUCIARIA = "alienacao_fiduciaria"
    OUTRO = "outro"


@dataclass(frozen=True)
class Onus:
    tipo: TipoOnus
    ato: str | None  # ex.: "R-5", "AV-7"
    cancelado: bool
    trecho: str  # copiado do texto; o core confere se ele existe de fato
    # Trecho da averbação que cancelou o ônus. Só vale com `cancelado=True`, e o core confere
    # que ele existe no texto e fala em cancelamento.
    trecho_cancelamento: str | None = None


@dataclass(frozen=True)
class UsoModelo:
    """Uma chamada a um modelo: quem foi, quantos tokens gastou e quanto levou."""

    modelo: str
    tokens_entrada: int
    tokens_saida: int
    duracao_s: float


@dataclass(frozen=True)
class AnaliseMatricula:
    onus: tuple[Onus, ...]
    fracao_ideal: bool | None
    data_certidao: date | None
    modelo: str
    # Trecho que mostra a fração ideal (ou o imóvel inteiro); sem ele, a regra não é verificada.
    trecho_fracao: str | None = None
    # O modelo leu o texto anonimizado (modelo externo): os trechos citados trazem os rótulos
    # ([CPF], [NOME]...) e são conferidos contra o texto anonimizado.
    anonimizado: bool = False
    # Proveniência: a versão do prompt e o tamanho do texto que o modelo recebeu.
    versao_prompt: str | None = None
    tamanho_texto: int | None = None
    # Nota de 0 a 1 dada pelo código (`core/confianca.py`), nunca pelo modelo, e os motivos dela.
    # None: análise sem nota (feita antes do plano 10).
    confianca: Decimal | None = None
    motivos_confianca: tuple[str, ...] = ()
    # O modelo forte foi chamado para este documento (uma vez só, mesmo que tenha perdido).
    escalou: bool = False
    # Cada chamada a modelo que levou a esta análise (local e, se houve, forte).
    usos: tuple[UsoModelo, ...] = ()
    # O modelo forte foi chamado e falhou (ficou a local, sem contar como escalada): o documento
    # pode voltar à fila, no máximo até a 2ª falha.
    falhou_forte: bool = False


@dataclass(frozen=True)
class AnaliseEdital:
    ocupacao: Ocupacao | None
    trecho: str | None
    modelo: str
    # Os mesmos campos de proveniência da análise da matrícula.
    anonimizado: bool = False
    versao_prompt: str | None = None
    tamanho_texto: int | None = None


class DocumentAnalyzer(Protocol):
    @property
    def modelo(self) -> str:
        """Nome do modelo ("provedor:modelo"), para registrar quem leu o documento."""
        ...

    def analisar_matricula(
        self, texto: str, confianca_ocr: float | None = None
    ) -> AnaliseMatricula:
        """`confianca_ocr` (0 a 100, do OCR do documento) entra só na nota de confiança."""
        ...

    def analisar_edital(self, texto: str, numero: str, endereco: str) -> AnaliseEdital:
        """O edital pode ter vários lotes: o modelo responde sobre o imóvel `numero`/`endereco`."""
        ...


@dataclass(frozen=True)
class RegistroAnalise:
    """Uma tentativa de ler um documento com IA (mesmos campos da tabela `analises`)."""

    documento_id: int
    numero: str
    tipo: TipoDocumento
    modelo: str
    criada_em: datetime
    ok: bool
    # Só com `ok`; o tipo bate com `tipo` (matrícula ou edital).
    analise: AnaliseMatricula | AnaliseEdital | None
    # O texto lido do documento (OCR ou texto do PDF), para conferir os trechos citados.
    texto: str | None
    erro: str | None
    duracao_ms: int
    confianca_ocr: float | None = None
    # Código do edital lido (só no edital): a análise só vale para o edital vigente.
    codigo: str | None = None
