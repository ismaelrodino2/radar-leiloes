"""analises: confiança da leitura, escalada para o modelo forte e motivos da nota

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-14 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "analises", sa.Column("confianca", sa.Numeric(precision=3, scale=2), nullable=True)
    )
    op.add_column(
        "analises",
        sa.Column("escalou", sa.Boolean(), server_default="false", nullable=False),
    )
    op.add_column("analises", sa.Column("motivos_confianca", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("analises", "motivos_confianca")
    op.drop_column("analises", "escalou")
    op.drop_column("analises", "confianca")
