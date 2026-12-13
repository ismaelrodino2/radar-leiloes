"""localizacao: PostGIS, schema mapas e as medições de localização por imóvel

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-14 18:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SEM_POSTGIS = (
    "O banco não tem PostGIS. Troque a imagem do serviço banco para postgis/postgis:18-3.6 "
    "(compose.yaml) e rode docker compose up -d banco."
)

# As tabelas de mapas não têm modelo SQLAlchemy: são lidas e gravadas com SQL, em
# `adapters/mapas`. Toda geometria está em SRID 4326 (lon, lat).
_MAPAS = """
CREATE TABLE mapas.fontes (
    nome text PRIMARY KEY,
    arquivo text NOT NULL,
    linhas integer NOT NULL,
    carregada_em timestamptz NOT NULL
);
CREATE TABLE mapas.referencias (
    chave text PRIMARY KEY,
    valor numeric
);
CREATE TABLE mapas.municipios (
    codigo varchar(7) PRIMARY KEY,
    nome text NOT NULL,
    chave text NOT NULL UNIQUE,
    crescimento_pct numeric(6, 2),
    uso_ocasional_pct numeric(5, 2),
    renda_media numeric(12, 2),
    mediana_renda_setores numeric(12, 2)
);
CREATE TABLE mapas.setores (
    codigo varchar(16) PRIMARY KEY,
    municipio varchar(7) NOT NULL,
    urbano boolean,
    renda_media numeric(12, 2),
    geom geometry(MultiPolygon, 4326) NOT NULL
);
CREATE INDEX setores_municipio ON mapas.setores (municipio);
CREATE INDEX setores_geom ON mapas.setores USING gist (geom);
CREATE TABLE mapas.favelas (
    id serial PRIMARY KEY,
    geom geometry(Geometry, 4326) NOT NULL
);
CREATE INDEX favelas_geom ON mapas.favelas USING gist (geom);
CREATE TABLE mapas.enchente (
    id serial PRIMARY KEY,
    geom geometry(Geometry, 4326) NOT NULL
);
CREATE INDEX enchente_geom ON mapas.enchente USING gist (geom);
CREATE TABLE mapas.enchente_cobertura (
    id serial PRIMARY KEY,
    geom geometry(Geometry, 4326) NOT NULL
);
CREATE INDEX enchente_cobertura_geom ON mapas.enchente_cobertura USING gist (geom);
CREATE TABLE mapas.comercio (
    id serial PRIMARY KEY,
    peso smallint NOT NULL,
    geom geometry(Point, 4326) NOT NULL
);
CREATE INDEX comercio_geom ON mapas.comercio USING gist (geom);
CREATE INDEX comercio_geog ON mapas.comercio USING gist ((geom::geography));
CREATE TABLE mapas.enderecos (
    id bigserial PRIMARY KEY,
    municipio varchar(7) NOT NULL,
    logradouro text NOT NULL,
    numero integer,
    localidade text NOT NULL,
    lon double precision NOT NULL,
    lat double precision NOT NULL
);
CREATE INDEX enderecos_rua ON mapas.enderecos (municipio, logradouro);
"""


def upgrade() -> None:
    """Upgrade schema."""
    conexao = op.get_bind()
    disponivel = conexao.execute(
        sa.text("SELECT 1 FROM pg_available_extensions WHERE name = 'postgis'")
    ).scalar()
    if disponivel is None:
        raise RuntimeError(SEM_POSTGIS)
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("CREATE SCHEMA IF NOT EXISTS mapas")
    for comando in _MAPAS.split(";"):
        if comando.strip():
            op.execute(comando)
    op.create_table(
        "medicoes_localizacao",
        sa.Column("numero", sa.String(length=20), nullable=False),
        sa.Column("endereco_hash", sa.String(length=64), nullable=False),
        sa.Column("precisao", sa.String(length=20), nullable=False),
        sa.Column("lon", sa.Float(), nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("comercio", sa.Integer(), nullable=True),
        sa.Column("renda_relativa", sa.Numeric(precision=6, scale=3), nullable=True),
        sa.Column("distancia_vila_m", sa.Integer(), nullable=True),
        sa.Column("enchente", sa.Boolean(), nullable=True),
        sa.Column("urbano", sa.Boolean(), nullable=True),
        sa.Column("cidade_crescimento_pp", sa.Numeric(precision=6, scale=2), nullable=True),
        sa.Column("cidade_uso_ocasional_pct", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("cidade_renda_relativa", sa.Numeric(precision=6, scale=3), nullable=True),
        sa.Column("versao_mapas", sa.String(length=40), nullable=False),
        sa.Column("medido_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["numero"], ["imoveis.numero"]),
        sa.PrimaryKeyConstraint("numero"),
    )


def downgrade() -> None:
    """Downgrade schema. A extensão PostGIS fica: outro uso do banco pode precisar dela."""
    op.drop_table("medicoes_localizacao")
    op.execute("DROP SCHEMA IF EXISTS mapas CASCADE")
