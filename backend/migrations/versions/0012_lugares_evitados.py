"""lugares_evitados: a lista "nunca mais" e os parâmetros da nota de localização

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-13 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lugares_evitados",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("cidade", sa.Text(), nullable=False),
        sa.Column("bairro", sa.Text(), nullable=True),
        sa.Column("chave_cidade", sa.Text(), nullable=False),
        # "" = a cidade inteira (NULL não conta como igual numa restrição UNIQUE).
        sa.Column("chave_bairro", sa.Text(), nullable=False),
        sa.Column("criado_em", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("chave_cidade", "chave_bairro", name="uq_lugares_evitados_chave"),
    )
    op.add_column(
        "configuracao",
        sa.Column("localizacao_limite", sa.Integer(), server_default="-2", nullable=False),
    )
    op.add_column(
        "configuracao",
        sa.Column("localizacao_pontos", sa.JSON(), server_default="{}", nullable=False),
    )
    # `lugar_evitado` vem ligada em todos os perfis: a configuração gravada ganha a regra, e o
    # perfil dela não vira "alterado".
    op.execute(
        "UPDATE configuracao SET regras_ligadas = "
        "(regras_ligadas::jsonb || '[\"lugar_evitado\"]'::jsonb)::json "
        "WHERE NOT (regras_ligadas::jsonb @> '[\"lugar_evitado\"]'::jsonb)"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE configuracao SET regras_ligadas = "
        "(regras_ligadas::jsonb - 'lugar_evitado' - 'localizacao_fraca')::json"
    )
    op.drop_column("configuracao", "localizacao_pontos")
    op.drop_column("configuracao", "localizacao_limite")
    op.drop_table("lugares_evitados")
