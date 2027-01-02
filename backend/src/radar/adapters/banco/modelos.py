from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def incluir_objeto(
    objeto: object, nome: str | None, tipo: str, refletido: bool, comparado: object
) -> bool:
    """Para o Alembic: a tabela `spatial_ref_sys` é do PostGIS, não do radar."""
    return not (tipo == "table" and nome == "spatial_ref_sys")


class VersaoCsvModelo(Base):
    __tablename__ = "versoes_csv"

    id: Mapped[int] = mapped_column(primary_key=True)
    hash: Mapped[str] = mapped_column(String(64), index=True)
    data_geracao: Mapped[str | None] = mapped_column(String(20))
    arquivo: Mapped[str] = mapped_column(String(255))
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    uf: Mapped[str] = mapped_column(String(2))
    fonte: Mapped[str] = mapped_column(String(10), server_default="caixa")


class ColetaModelo(Base):
    __tablename__ = "coletas"

    id: Mapped[int] = mapped_column(primary_key=True)
    iniciada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    origem: Mapped[str] = mapped_column(String(20))
    resultado: Mapped[str] = mapped_column(String(20))
    status_http: Mapped[int | None] = mapped_column(Integer)
    hash_csv: Mapped[str | None] = mapped_column(String(64))
    entraram: Mapped[int | None] = mapped_column(Integer)
    sairam: Mapped[int | None] = mapped_column(Integer)
    alterados: Mapped[int | None] = mapped_column(Integer)
    erro: Mapped[str | None] = mapped_column(Text)
    uf: Mapped[str | None] = mapped_column(String(2))
    fonte: Mapped[str] = mapped_column(String(10), server_default="caixa")


class CamposImovel:
    """Campos de `Imovel` compartilhados por `imoveis` e `historico_imoveis`."""

    uf: Mapped[str] = mapped_column(String(2))
    cidade: Mapped[str] = mapped_column(Text)
    bairro: Mapped[str] = mapped_column(Text)
    endereco: Mapped[str] = mapped_column(Text)
    preco: Mapped[Decimal] = mapped_column(Numeric)
    avaliacao: Mapped[Decimal] = mapped_column(Numeric)
    desconto: Mapped[Decimal] = mapped_column(Numeric)
    aceita_financiamento: Mapped[bool] = mapped_column(Boolean)
    descricao: Mapped[str] = mapped_column(Text)
    modalidade: Mapped[str] = mapped_column(String(40))
    link: Mapped[str] = mapped_column(Text)
    # Só nos lotes de leiloeiro (`DadosLote.para_json`).
    lote: Mapped[dict[str, Any] | None] = mapped_column(JSON(none_as_null=True))
    fonte: Mapped[str] = mapped_column(String(10), server_default="caixa")


class ImovelModelo(CamposImovel, Base):
    __tablename__ = "imoveis"

    numero: Mapped[str] = mapped_column(String(20), primary_key=True)
    primeiro_visto_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    atualizado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    saiu_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reverificar_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acompanhado: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    valor_mercado: Mapped[Decimal | None] = mapped_column(Numeric)
    valor_mercado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class HistoricoImovelModelo(CamposImovel, Base):
    __tablename__ = "historico_imoveis"

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(ForeignKey("imoveis.numero"), index=True)
    versao_id: Mapped[int] = mapped_column(ForeignKey("versoes_csv.id"))
    registrado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    evento: Mapped[str] = mapped_column(String(10))


class ConfiguracaoModelo(Base):
    """Linha única (id = 1) com preferências, custos e regras."""

    __tablename__ = "configuracao"
    __table_args__ = (CheckConstraint("id = 1", name="ck_configuracao_linha_unica"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    caixa_disponivel: Mapped[Decimal] = mapped_column(Numeric)
    # {"RS": [{"codigo": "4314902", "nome": "Porto Alegre"}]}; lista vazia = todas.
    estados: Mapped[dict[str, Any]] = mapped_column(JSON)
    preco_minimo: Mapped[Decimal] = mapped_column(Numeric)
    preco_maximo: Mapped[Decimal] = mapped_column(Numeric)
    desconto_minimo: Mapped[Decimal] = mapped_column(Numeric)
    financiar: Mapped[bool] = mapped_column(Boolean)
    percentual_financiado: Mapped[Decimal] = mapped_column(Numeric)
    itbi_percentual_padrao: Mapped[Decimal] = mapped_column(Numeric)
    # [{"codigo", "nome", "uf", "percentual"}]
    itbi_por_municipio: Mapped[list[dict[str, Any]]] = mapped_column(JSON)
    registro_percentual: Mapped[Decimal] = mapped_column(Numeric)
    comissao_leiloeiro_percentual: Mapped[Decimal] = mapped_column(Numeric)
    manutencao_mensal: Mapped[Decimal] = mapped_column(Numeric)
    perfil: Mapped[str] = mapped_column(String(20))
    regras_ligadas: Mapped[list[str]] = mapped_column(JSON)
    folga_caixa_percentual: Mapped[Decimal] = mapped_column(Numeric)
    area_minima_m2: Mapped[Decimal] = mapped_column(Numeric)
    # Nota de localização: o limite e os pontos por faixa (só as faixas gravadas; as outras
    # ganham o padrão na leitura).
    localizacao_limite: Mapped[int] = mapped_column(Integer, server_default="-2")
    localizacao_pontos: Mapped[dict[str, int]] = mapped_column(JSON, server_default="{}")
    atualizada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LugarEvitadoModelo(Base):
    """Cidade ou bairro que o usuário marcou "nunca mais". Fica só no banco, nunca no TOML."""

    __tablename__ = "lugares_evitados"
    __table_args__ = (
        UniqueConstraint("uf", "chave_cidade", "chave_bairro", name="uq_lugares_evitados_chave"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    uf: Mapped[str] = mapped_column(String(2))
    cidade: Mapped[str] = mapped_column(Text)
    bairro: Mapped[str | None] = mapped_column(Text)
    chave_cidade: Mapped[str] = mapped_column(Text)
    # "" = a cidade inteira.
    chave_bairro: Mapped[str] = mapped_column(Text)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class AberturaRadarModelo(Base):
    """Linha única (id = 1) com as marcas da última abertura da página do Radar."""

    __tablename__ = "aberturas_radar"
    __table_args__ = (CheckConstraint("id = 1", name="ck_aberturas_radar_linha_unica"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ultima: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    marca: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    desde: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ultima_id: Mapped[int] = mapped_column(Integer)
    marca_id: Mapped[int] = mapped_column(Integer)
    desde_id: Mapped[int | None] = mapped_column(Integer)


class VisitaModelo(Base):
    """Texto bruto de cada visita da extensão a uma página de detalhe."""

    __tablename__ = "visitas"

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(ForeignKey("imoveis.numero"), index=True)
    visitada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(10))
    url_final: Mapped[str] = mapped_column(Text)
    texto: Mapped[str] = mapped_column(Text)
    links: Mapped[list[dict[str, str]]] = mapped_column(JSON)
    imagens: Mapped[list[str]] = mapped_column(JSON)
    erro: Mapped[str | None] = mapped_column(Text)
    achados: Mapped[list[dict[str, Any]] | None] = mapped_column(JSON)
    codigo_edital: Mapped[str | None] = mapped_column(String(40))
    tem_link_matricula: Mapped[bool | None] = mapped_column(Boolean)
    site_leiloeiro: Mapped[str | None] = mapped_column(Text)
    fotos: Mapped[list[str] | None] = mapped_column(JSON)
    reprocessada_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class DocumentoModelo(Base):
    """Cada tentativa de baixar uma matrícula ou um edital."""

    __tablename__ = "documentos"

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(ForeignKey("imoveis.numero"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))
    codigo: Mapped[str | None] = mapped_column(String(40))
    url: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15))
    arquivo: Mapped[str | None] = mapped_column(String(255))
    tamanho: Mapped[int | None] = mapped_column(Integer)
    tentado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status_http: Mapped[int | None] = mapped_column(Integer)
    erro: Mapped[str | None] = mapped_column(Text)
    # Na matrícula, o texto do OCR (guardado para não refazer); no edital, o texto do PDF.
    texto: Mapped[str | None] = mapped_column(Text)
    dados: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # 0 a 100, só quando `texto` veio do OCR.
    confianca_ocr: Mapped[float | None] = mapped_column(Float)


class AnaliseModelo(Base):
    """Cada tentativa de ler uma matrícula ou um edital com IA (com o resultado ou o erro)."""

    __tablename__ = "analises"

    id: Mapped[int] = mapped_column(primary_key=True)
    documento_id: Mapped[int] = mapped_column(ForeignKey("documentos.id"))
    numero: Mapped[str] = mapped_column(ForeignKey("imoveis.numero"), index=True)
    tipo: Mapped[str] = mapped_column(String(10))
    modelo: Mapped[str] = mapped_column(String(80))
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ok: Mapped[bool] = mapped_column(Boolean)
    resultado: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    erro: Mapped[str | None] = mapped_column(Text)
    duracao_ms: Mapped[int] = mapped_column(Integer)
    confianca_ocr: Mapped[float | None] = mapped_column(Float)
    # Da matrícula: a nota (0 a 1) que o código deu à análise, os motivos dela e se o modelo forte
    # foi chamado. Nulos/falso no edital e nas análises anteriores ao plano 10.
    confianca: Mapped[Decimal | None] = mapped_column(Numeric(3, 2))
    escalou: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    motivos_confianca: Mapped[list[str] | None] = mapped_column(JSON)


class AnotacaoModelo(Base):
    """Nota do usuário sobre um imóvel, com a ocupação que ela afirma (se afirma)."""

    __tablename__ = "anotacoes"

    id: Mapped[int] = mapped_column(primary_key=True)
    numero: Mapped[str] = mapped_column(ForeignKey("imoveis.numero"), index=True)
    data: Mapped[date] = mapped_column(Date)
    texto: Mapped[str] = mapped_column(Text)
    ocupacao: Mapped[str | None] = mapped_column(String(12))
    criada_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class EnvioModelo(Base):
    """Cada tentativa de envio de e-mail.

    O próximo diário parte do último que deu certo no mesmo canal: lê o histórico depois de
    `historico_ate` e compara as red flags de agora com `red_flags`.
    """

    __tablename__ = "envios"

    id: Mapped[int] = mapped_column(primary_key=True)
    tipo: Mapped[str] = mapped_column(String(15), index=True)
    enviado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ok: Mapped[bool] = mapped_column(Boolean)
    assunto: Mapped[str] = mapped_column(Text)
    erro: Mapped[str | None] = mapped_column(Text)
    canal: Mapped[str | None] = mapped_column(String(10))
    historico_ate: Mapped[int | None] = mapped_column(Integer)
    # Lista de [número, regra].
    red_flags: Mapped[list[list[str]] | None] = mapped_column(JSON)
    # Lista de [número, data do leilão em ISO]: os lembretes que foram neste envio.
    lembretes: Mapped[list[list[str]] | None] = mapped_column(JSON(none_as_null=True))


class GeocodificacaoModelo(Base):
    """Cache do geocodificador (Nominatim): cada endereço é consultado uma vez.

    A chave é o hash de UF, cidade, logradouro e número. "Não achado" também fica guardado.
    """

    __tablename__ = "geocodificacoes"

    chave: Mapped[str] = mapped_column(String(64), primary_key=True)
    precisao: Mapped[str] = mapped_column(String(20))
    lon: Mapped[float | None] = mapped_column(Float)
    lat: Mapped[float | None] = mapped_column(Float)
    consultado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MedicaoLocalizacaoModelo(Base):
    """Os números de localização medidos nos mapas para um imóvel (a nota sai no `core`).

    Coluna nula é sinal "não verificado". `versao_mapas` diz com que carga dos mapas foi medido.
    """

    __tablename__ = "medicoes_localizacao"

    numero: Mapped[str] = mapped_column(ForeignKey("imoveis.numero"), primary_key=True)
    endereco_hash: Mapped[str] = mapped_column(String(64))
    precisao: Mapped[str] = mapped_column(String(20))
    lon: Mapped[float | None] = mapped_column(Float)
    lat: Mapped[float | None] = mapped_column(Float)
    comercio: Mapped[int | None] = mapped_column(Integer)
    renda_relativa: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    distancia_vila_m: Mapped[int | None] = mapped_column(Integer)
    enchente: Mapped[bool | None] = mapped_column(Boolean)
    urbano: Mapped[bool | None] = mapped_column(Boolean)
    cidade_crescimento_pp: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    cidade_uso_ocasional_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    cidade_renda_relativa: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    versao_mapas: Mapped[str] = mapped_column(String(40))
    medido_em: Mapped[datetime] = mapped_column(DateTime(timezone=True))
