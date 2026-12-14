"""enderecos_reserva: a medição diz se o endereço veio da cópia do IPEA (precisão reduzida)

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-14 21:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "medicoes_localizacao",
        sa.Column("enderecos_reserva", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("medicoes_localizacao", "enderecos_reserva")
