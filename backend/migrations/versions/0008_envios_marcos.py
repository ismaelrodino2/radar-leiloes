"""envios: canal, marco do histórico e red flags vistas

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-13 22:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    # Envios antigos ficam sem canal nem marcos: o próximo diário cobre as últimas 24 h.
    op.add_column("envios", sa.Column("canal", sa.String(length=10), nullable=True))
    op.add_column("envios", sa.Column("historico_ate", sa.Integer(), nullable=True))
    op.add_column("envios", sa.Column("red_flags", sa.JSON(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("envios", "red_flags")
    op.drop_column("envios", "historico_ate")
    op.drop_column("envios", "canal")
