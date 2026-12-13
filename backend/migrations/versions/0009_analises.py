"""analises: leituras por IA da matrícula e do edital; confiança do OCR nos documentos

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-13 23:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("documentos", sa.Column("confianca_ocr", sa.Float(), nullable=True))
    op.create_table(
        "analises",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("documento_id", sa.Integer(), nullable=False),
        sa.Column("numero", sa.String(length=20), nullable=False),
        sa.Column("tipo", sa.String(length=10), nullable=False),
        sa.Column("modelo", sa.String(length=80), nullable=False),
        sa.Column("criada_em", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ok", sa.Boolean(), nullable=False),
        sa.Column("resultado", sa.JSON(), nullable=True),
        sa.Column("erro", sa.Text(), nullable=True),
        sa.Column("duracao_ms", sa.Integer(), nullable=False),
        sa.Column("confianca_ocr", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["documento_id"], ["documentos.id"]),
        sa.ForeignKeyConstraint(["numero"], ["imoveis.numero"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_analises_numero"), "analises", ["numero"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_analises_numero"), table_name="analises")
    op.drop_table("analises")
    op.drop_column("documentos", "confianca_ocr")
