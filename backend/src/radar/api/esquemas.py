from pydantic import BaseModel, Field

from radar.core.achados import Fonte, ResultadoRegra
from radar.core.anotacoes import Ocupacao
from radar.core.estado import EstadoImovel, StatusVisita
from radar.core.regras import Regra


class Saude(BaseModel):
    ok: bool


class ItemFilaSaida(BaseModel):
    numero: str
    link: str


class LinkEntrada(BaseModel):
    texto: str = Field(max_length=500)
    href: str = Field(max_length=2_000)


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


class ImovelSaida(BaseModel):
    numero: str
    cidade: str
    bairro: str
    modalidade: str
    preco: str
    rotulo_preco: str
    caixa_necessario: str
    sobra: str
    so_pela_folga: bool
    desconto: str
    desconto_real: str | None
    estado: EstadoImovel
    motivos: list[str]
    alertas: list[str]
    informativos: list[str]
    acompanhado: bool
    verificacao_antiga: bool
    dados_mudaram: bool
    link: str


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


class MatriculaSaida(BaseModel):
    status: str | None
    url_caixa: str
    disponivel_local: bool


class AnotacaoSaida(BaseModel):
    id: int
    data: str
    texto: str
    ocupacao: Ocupacao | None
    criada_em: str


class DetalheImovelSaida(ImovelSaida):
    caixa: list[ParcelaSaida]
    historico: list[HistoricoSaida]
    achados: list[AchadoDetalheSaida]
    pendencias: list[str]
    motivos_de_interesse: list[str]
    fotos: list[str]
    edital: EditalSaida | None
    matricula: MatriculaSaida
    anotacoes: list[AnotacaoSaida]
    valor_mercado: str | None
