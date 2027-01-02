from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
)

from radar.adapters.configuracao import (
    ModeloLocalizacao,
    ModeloPreferencias,
    _Dinheiro,
    _Percentual,
    ate_dois_decimais,
)
from radar.core.achados import Fonte, ResultadoRegra
from radar.core.anotacoes import Ocupacao
from radar.core.estado import EstadoImovel, StatusVisita
from radar.core.imovel import FonteImovel
from radar.core.inicio import TipoNovidade
from radar.core.municipios import UFS
from radar.core.regras import Perfil, Regra

# Por que um imóvel não tem ponto no mapa.
MotivoSemPonto = Literal["nao_achado", "nao_medido", "sem_mapa_do_estado", "longe_do_que_procura"]


class Saude(BaseModel):
    ok: bool


class EnvioSaida(BaseModel):
    ok: bool
    assunto: str | None
    erro: str | None


class ItemFilaSaida(BaseModel):
    numero: str
    link: str


class LinkEntrada(BaseModel):
    texto: str = Field(max_length=500)
    href: str = Field(max_length=2_000)
    onclick: str = Field(default="", max_length=2_000)


class VisitaEntrada(BaseModel):
    numero: str = Field(min_length=1, max_length=20)
    url_final: str = Field(max_length=2_000)
    status: StatusVisita
    texto: str = Field(max_length=200_000)
    links: list[LinkEntrada] = Field(max_length=2_000)
    imagens: list[str] = Field(max_length=200)
    erro: str | None = Field(default=None, max_length=2_000)


class AchadoSaida(BaseModel):
    regra: Regra
    resultado: ResultadoRegra
    fonte: Fonte
    nota: str | None


class VisitaSaida(BaseModel):
    id: int
    estado: EstadoImovel
    achados: list[AchadoSaida]


class RedFlagSaida(BaseModel):
    """Regra ligada que achou problema, e de onde veio."""

    regra: Regra
    fonte: Fonte
    nota: str | None


class PontoSaida(BaseModel):
    lat: float
    lon: float


class ImovelSaida(BaseModel):
    numero: str
    cidade: str
    uf: str
    bairro: str
    modalidade: str
    preco: str
    rotulo_preco: str
    # De onde veio: "caixa" ou "mega", e o nome do site para mostrar.
    fonte: FonteImovel
    site: str
    # Só nos lotes de leiloeiro (null na Caixa e quando a página não diz a data).
    leilao_em: str | None
    lance_inicial: str | None
    caixa_necessario: str
    sobra: str
    so_pela_folga: bool
    desconto: str
    desconto_real: str | None
    estado: EstadoImovel
    motivos: list[str]
    alertas: list[str]
    red_flags: list[RedFlagSaida]
    informativos: list[str]
    acompanhado: bool
    verificacao_antiga: bool
    dados_mudaram: bool
    link: str
    # A nota de localização (null sem medição ou com o endereço não achado no mapa).
    nota_localizacao: int | None
    # Nota no limite ou abaixo (o vermelho da coluna) e nota ainda não calibrada.
    localizacao_fraca: bool
    nota_provisoria: bool
    # Só no início e na lista: o que há de novo no imóvel e as fotos da última visita.
    novidade: TipoNovidade | None = None
    queda_percentual: str | None = None
    fotos: list[str] = []
    # O mapa: onde o endereço foi achado (null sem ponto), como foi achado, por que não há ponto,
    # se o imóvel passou na etapa 1 e o texto da precisão (o mesmo do detalhe).
    ponto: PontoSaida | None
    precisao_ponto: Literal["numero", "numero_vizinho", "rua"] | None
    motivo_sem_ponto: MotivoSemPonto | None
    passou_na_etapa1: bool
    texto_precisao: str | None
    # A lista: fora do funil por um motivo só, quanto falta de caixa (só quando o motivo é o
    # caixa) e se entrou ou voltou desde a última abertura. No início, `novo_na_lista` é falso.
    quase_passou: bool
    falta_caixa: str | None
    novo_na_lista: bool = False


class InicioSaida(BaseModel):
    desde: datetime
    melhores: list[ImovelSaida]
    novidades: list[ImovelSaida]
    # O mesmo texto do topo do e-mail, só quando há alerta (coleta falhou, atrasou, lista parada).
    aviso_saude: str | None


class MelhorOportunidadeSaida(BaseModel):
    cidade: str
    uf: str
    sobra: str


class ContagemSaida(BaseModel):
    oportunidades_novas: int
    melhor: MelhorOportunidadeSaida | None


class ParcelaSaida(BaseModel):
    parcela: str
    valor: str
    origem: str


class HistoricoSaida(BaseModel):
    evento: str
    registrado_em: str
    preco: str
    desconto: str


class AchadoDetalheSaida(AchadoSaida):
    ligada: bool


class EditalSaida(BaseModel):
    codigo: str | None
    data_1o_leilao: str | None
    data_2o_leilao: str | None
    site: str | None
    leiloeiro: str | None
    url_caixa: str | None


class MatriculaSaida(BaseModel):
    status: str | None
    # No site de origem; null quando a página do lote não traz a matrícula.
    url: str | None
    disponivel_local: bool
    # Da última leitura por IA (ISO; null sem leitura ou quando a data não aparece no texto lido)
    # e o modelo que leu.
    data_certidao: str | None
    analisada_por: str | None
    # A nota (0 a 1, texto) que o código deu à leitura, os motivos dela e se ficou abaixo do
    # limiar (RADAR_IA_CONFIANCA_MINIMA). Sem nota (leitura antiga ou sem leitura): null, false.
    confianca: str | None
    confianca_baixa: bool
    motivos_confianca: list[str]


class AnotacaoSaida(BaseModel):
    id: int
    data: str
    texto: str
    ocupacao: Ocupacao | None
    criada_em: str


class ParcelaLocalizacaoSaida(BaseModel):
    sinal: str
    # null = sinal não verificado.
    faixa: str | None
    pontos: int
    texto: str


class LocalizacaoSaida(BaseModel):
    """A nota aberta, sinal por sinal (spec da localização, 6.7). O link vale mesmo sem nota."""

    nota: int | None
    fraca: bool
    parcial: bool
    # null = ainda não medido.
    precisao: str | None
    texto_precisao: str
    parcelas: list[ParcelaLocalizacaoSaida]
    google_maps: str
    atribuicao: str
    aviso: str
    # "Nota provisória, ainda não calibrada." enquanto a calibração não foi feita; null sem nota.
    aviso_calibracao: str | None


class DetalheImovelSaida(ImovelSaida):
    caixa: list[ParcelaSaida]
    historico: list[HistoricoSaida]
    # Por regra, o achado mais grave (o que decide o estado).
    achados: list[AchadoDetalheSaida]
    # Cada achado com a sua fonte, lado a lado: a IA e as anotações nunca escondem a página.
    achados_por_fonte: list[AchadoDetalheSaida]
    pendencias: list[str]
    motivos_de_interesse: list[str]
    edital: EditalSaida | None
    matricula: MatriculaSaida
    anotacoes: list[AnotacaoSaida]
    valor_mercado: str | None
    # A extensão visitaria o imóvel se pedisse "verificar de novo" (mesma regra da fila).
    pode_verificar: bool
    localizacao: LocalizacaoSaida
    endereco: str
    aceita_financiamento: bool
    # Percentual que a pessoa quer financiar; nulo quando ela não quer financiar.
    financiamento_preferido: str | None


FUSO_LOCAL = ZoneInfo("America/Sao_Paulo")


def agora_utc() -> datetime:
    return datetime.now(UTC)


class RegrasEntrada(BaseModel):
    # `alterado` vem de volta no corpo que a página recebeu do GET; é derivado, então é ignorado.
    model_config = ConfigDict(extra="ignore", frozen=True)

    perfil: Perfil
    ligadas: list[Regra]
    folga_caixa_percentual: Annotated[Decimal, Field(ge=0, le=100)]
    area_minima_m2: Annotated[Decimal, Field(ge=0)]


class LocalizacaoEntrada(ModeloLocalizacao):
    # `faixas` vem de volta no corpo que a página recebeu do GET; é derivado, então é ignorado.
    model_config = ConfigDict(extra="ignore", frozen=True)


class PreferenciasEntrada(ModeloPreferencias):
    """As do TOML, com `estados` em códigos do IBGE (a página troca os nomes pelos códigos)."""

    # Vem de volta no corpo que a página recebeu do GET; é derivado, então é ignorado.
    ufs_disponiveis: list[str] = Field(default_factory=list, exclude=True)


class CustosEntrada(BaseModel):
    """Os custos do TOML, com o ITBI por município em código do IBGE -> percentual."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    itbi_percentual_padrao: _Percentual
    itbi_por_municipio: dict[str, _Percentual] = Field(default_factory=dict)
    registro_percentual: _Percentual
    comissao_leiloeiro_percentual: _Percentual
    manutencao_mensal: _Dinheiro


class ConfiguracaoEntrada(BaseModel):
    """Mesmas regras do TOML, mas as cidades chegam como códigos do IBGE."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    preferencias: PreferenciasEntrada
    custos: CustosEntrada
    regras: RegrasEntrada
    # Sem ela (a extensão de antes do plano 12), valem os parâmetros gravados.
    localizacao: LocalizacaoEntrada | None = None


_TextoDeLugar = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class LugarEvitadoEntrada(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    uf: str
    cidade: _TextoDeLugar
    # null = a cidade inteira.
    bairro: _TextoDeLugar | None = None

    @field_validator("uf")
    @classmethod
    def _uf_existe(cls, valor: str) -> str:
        if valor not in UFS:
            raise ValueError("UF desconhecida")
        return valor


class LugarEvitadoSaida(BaseModel):
    id: int
    uf: str
    cidade: str
    bairro: str | None
    criado_em: str
    # Só o POST preenche: falso quando o lugar já estava na lista (a página não oferece desfazer).
    novo: bool = False


class PerfilEntrada(BaseModel):
    perfil: Perfil


class SimulacaoSaida(BaseModel):
    passam: int
    total: int


class AcompanharEntrada(BaseModel):
    acompanhado: bool


class ValorMercadoEntrada(BaseModel):
    valor: (
        Annotated[
            Decimal,
            BeforeValidator(ate_dois_decimais),
            Field(gt=0, max_digits=14, decimal_places=2),
        ]
        | None
    )


class AnotacaoEntrada(BaseModel):
    data: date
    texto: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
    ocupacao: Ocupacao | None

    @field_validator("data")
    @classmethod
    def _nao_futura(cls, valor: date) -> date:
        # O usuário escreve a data local: compara com o dia de hoje em São Paulo, não em UTC.
        if valor > agora_utc().astimezone(FUSO_LOCAL).date():
            raise ValueError("a data não pode ser futura")
        return valor


class MunicipioSaida(BaseModel):
    codigo: str
    nome: str


class ItbiMunicipioSaida(BaseModel):
    codigo: str
    nome: str
    uf: str
    percentual: str


class PreferenciasSaida(BaseModel):
    caixa_disponivel: str
    # Por UF escolhida, as cidades escolhidas; lista vazia = todas as cidades do estado.
    estados: dict[str, list[MunicipioSaida]]
    # As 27 UFs, em ordem alfabética (a Caixa publica um CSV por UF). Ignorado na volta.
    ufs_disponiveis: list[str]
    preco_minimo: str
    preco_maximo: str
    desconto_minimo: str
    financiar: bool
    percentual_financiado: str


class CustosSaida(BaseModel):
    itbi_percentual_padrao: str
    itbi_por_municipio: list[ItbiMunicipioSaida]
    registro_percentual: str
    comissao_leiloeiro_percentual: str
    manutencao_mensal: str


class RegrasSaida(BaseModel):
    perfil: Perfil
    alterado: bool
    ligadas: list[Regra]
    folga_caixa_percentual: str
    area_minima_m2: str


class FaixaSaida(BaseModel):
    faixa: str
    sinal: str
    rotulo_sinal: str
    rotulo: str
    padrao: int


class LocalizacaoConfigSaida(BaseModel):
    limite: int
    # Todas as faixas, com os pontos que valem hoje.
    pontos: dict[str, int]
    # Rótulos e pontos padrão, na ordem das faixas: a página não escreve corte nenhum.
    faixas: list[FaixaSaida]


class ConfiguracaoSaida(BaseModel):
    preferencias: PreferenciasSaida
    custos: CustosSaida
    regras: RegrasSaida
    localizacao: LocalizacaoConfigSaida
