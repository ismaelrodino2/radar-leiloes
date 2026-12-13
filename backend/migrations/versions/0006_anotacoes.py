"""anotacoes

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "anotacoes",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.String(length=20), nullable=False),
        sa.Column("data", sa.Date(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("ocupacao", sa.String(length=12), nullable=True),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["numero"], ["imoveis.numero"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_anotacoes_numero"), "anotacoes", ["numero"], unique=False)
    op.add_column(
        "imoveis",
        sa.Column("acompanhado", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("imoveis", sa.Column("valor_mercado", sa.Numeric(), nullable=True))
    op.add_column(
        "imoveis", sa.Column("valor_mercado_em", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("imoveis", "valor_mercado_em")
    op.drop_column("imoveis", "valor_mercado")
    op.drop_column("imoveis", "acompanhado")
    op.drop_index(op.f("ix_anotacoes_numero"), table_name="anotacoes")
    op.drop_table("anotacoes")
