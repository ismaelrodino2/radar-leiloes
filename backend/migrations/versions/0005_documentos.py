"""documentos

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-13 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "documentos",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.String(length=20), nullable=False),
        sa.Column("tipo", sa.String(length=10), nullable=False),
        sa.Column("codigo", sa.String(length=40), nullable=True),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=15), nullable=False),
        sa.Column("arquivo", sa.String(length=255), nullable=True),
        sa.Column("tamanho", sa.Integer(), nullable=True),
        sa.Column("tentado_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status_http", sa.Integer(), nullable=True),
        sa.Column("erro", sa.Text(), nullable=True),
        sa.Column("texto", sa.Text(), nullable=True),
        sa.Column("dados", sa.JSON(), nullable=True),
        sa.ForeignKeyConstraint(["numero"], ["imoveis.numero"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_documentos_numero"), "documentos", ["numero"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_documentos_numero"), table_name="documentos")
    op.drop_table("documentos")
