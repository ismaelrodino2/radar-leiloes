"""mapas por estado: UF nas tabelas de mapas, cache do Nominatim e sem os endereços do CNEFE

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-16 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Setores e municípios sabem o estado pelo código do IBGE (os dois primeiros dígitos); as
# outras tabelas de mapas ganham a sigla. O que já está carregado é do RS.
_COM_UF = ("favelas", "comercio", "enchente", "enchente_cobertura")

_SUBIR = """
ALTER TABLE mapas.fontes ADD COLUMN uf varchar(2) NOT NULL DEFAULT 'RS';
ALTER TABLE mapas.fontes ALTER COLUMN uf DROP DEFAULT;
ALTER TABLE mapas.fontes DROP CONSTRAINT fontes_pkey;
ALTER TABLE mapas.fontes ADD PRIMARY KEY (nome, uf);
ALTER TABLE mapas.referencias ADD COLUMN uf varchar(2) NOT NULL DEFAULT 'RS';
ALTER TABLE mapas.referencias ALTER COLUMN uf DROP DEFAULT;
ALTER TABLE mapas.referencias DROP CONSTRAINT referencias_pkey;
ALTER TABLE mapas.referencias ADD PRIMARY KEY (uf, chave);
ALTER TABLE mapas.municipios ADD COLUMN uf varchar(2) NOT NULL DEFAULT 'RS';
ALTER TABLE mapas.municipios ALTER COLUMN uf DROP DEFAULT;
ALTER TABLE mapas.municipios DROP CONSTRAINT municipios_chave_key;
ALTER TABLE mapas.municipios ADD CONSTRAINT municipios_uf_chave_key UNIQUE (uf, chave);
DROP INDEX mapas.comercio_geom;
DROP TABLE mapas.enderecos;
DELETE FROM mapas.fontes WHERE nome = 'enderecos'
"""

_DESCER = """
DELETE FROM mapas.fontes WHERE uf <> 'RS';
ALTER TABLE mapas.fontes DROP CONSTRAINT fontes_pkey;
ALTER TABLE mapas.fontes DROP COLUMN uf;
ALTER TABLE mapas.fontes ADD PRIMARY KEY (nome);
DELETE FROM mapas.referencias WHERE uf <> 'RS';
ALTER TABLE mapas.referencias DROP CONSTRAINT referencias_pkey;
ALTER TABLE mapas.referencias DROP COLUMN uf;
ALTER TABLE mapas.referencias ADD PRIMARY KEY (chave);
DELETE FROM mapas.municipios WHERE uf <> 'RS';
ALTER TABLE mapas.municipios DROP CONSTRAINT municipios_uf_chave_key;
ALTER TABLE mapas.municipios DROP COLUMN uf;
ALTER TABLE mapas.municipios ADD CONSTRAINT municipios_chave_key UNIQUE (chave);
CREATE INDEX comercio_geom ON mapas.comercio USING gist (geom);
CREATE TABLE mapas.enderecos (
    id bigserial PRIMARY KEY,
    municipio varchar(7) NOT NULL,
    logradouro text NOT NULL,
    numero integer,
    localidade text NOT NULL,
    lon double precision NOT NULL,
    lat double precision NOT NULL
);
CREATE INDEX enderecos_rua ON mapas.enderecos (municipio, logradouro)
"""


def _executar(comandos: str) -> None:
    for comando in comandos.split(";"):
        if comando.strip():
            op.execute(comando)


def upgrade() -> None:
    """Upgrade schema."""
    _executar(_SUBIR)
    for tabela in _COM_UF:
        op.execute(f"ALTER TABLE mapas.{tabela} ADD COLUMN uf varchar(2) NOT NULL DEFAULT 'RS'")
        op.execute(f"ALTER TABLE mapas.{tabela} ALTER COLUMN uf DROP DEFAULT")
    op.drop_column("medicoes_localizacao", "enderecos_reserva")
    op.create_table(
        "geocodificacoes",
        sa.Column("chave", sa.String(length=64), nullable=False),
        sa.Column("precisao", sa.String(length=20), nullable=False),
        sa.Column("lon", sa.Float(), nullable=True),
        sa.Column("lat", sa.Float(), nullable=True),
        sa.Column("consultado_em", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("chave"),
    )


def downgrade() -> None:
    """Downgrade schema. Os mapas de outros estados saem; os endereços voltam vazios."""
    op.drop_table("geocodificacoes")
    op.add_column(
        "medicoes_localizacao",
        sa.Column("enderecos_reserva", sa.Boolean(), nullable=False, server_default="false"),
    )
    for tabela in _COM_UF:
        op.execute(f"DELETE FROM mapas.{tabela} WHERE uf <> 'RS'")
        op.execute(f"ALTER TABLE mapas.{tabela} DROP COLUMN uf")
    op.execute("DELETE FROM mapas.setores WHERE municipio NOT LIKE '43%'")
    _executar(_DESCER)
