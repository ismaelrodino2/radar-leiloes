from pydantic import BaseModel, Field

from radar.core.achados import Fonte, ResultadoRegra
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
