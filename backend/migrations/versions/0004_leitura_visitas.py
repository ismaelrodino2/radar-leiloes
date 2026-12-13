"""leitura das visitas

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-13 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("visitas", sa.Column("achados", sa.JSON(), nullable=True))
    op.add_column("visitas", sa.Column("codigo_edital", sa.String(length=40), nullable=True))
    op.add_column("visitas", sa.Column("tem_link_matricula", sa.Boolean(), nullable=True))
    op.add_column("visitas", sa.Column("site_leiloeiro", sa.Text(), nullable=True))
    op.add_column("visitas", sa.Column("fotos", sa.JSON(), nullable=True))
    op.add_column(
        "visitas", sa.Column("reprocessada_em", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("visitas", "reprocessada_em")
    op.drop_column("visitas", "fotos")
    op.drop_column("visitas", "site_leiloeiro")
    op.drop_column("visitas", "tem_link_matricula")
    op.drop_column("visitas", "codigo_edital")
    op.drop_column("visitas", "achados")
