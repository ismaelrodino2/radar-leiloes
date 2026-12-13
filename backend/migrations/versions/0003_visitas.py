"""visitas

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-12 22:13:16.518028

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "visitas",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.String(length=20), nullable=False),
        sa.Column("visitada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("url_final", sa.Text(), nullable=False),
        sa.Column("texto", sa.Text(), nullable=False),
        sa.Column("links", sa.JSON(), nullable=False),
        sa.Column("imagens", sa.JSON(), nullable=False),
        sa.Column("erro", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(["numero"], ["imoveis.numero"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_visitas_numero"), "visitas", ["numero"], unique=False)
    op.add_column("imoveis", sa.Column("reverificar_em", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("imoveis", "reverificar_em")
    op.drop_index(op.f("ix_visitas_numero"), table_name="visitas")
    op.drop_table("visitas")
