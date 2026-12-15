"""aberturas_radar: as marcas da última abertura da página do Radar (uma linha só)

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-15 10:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0017"
down_revision: str | Sequence[str] | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "aberturas_radar",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("ultima", sa.DateTime(timezone=True), nullable=False),
        sa.Column("marca", sa.DateTime(timezone=True), nullable=False),
        sa.Column("desde", sa.DateTime(timezone=True), nullable=False),
        # Os mesmos marcos em id de historico_imoveis (o id vale mais que o horário).
        sa.Column("ultima_id", sa.Integer(), nullable=False),
        sa.Column("marca_id", sa.Integer(), nullable=False),
        sa.Column("desde_id", sa.Integer(), nullable=True),
        sa.CheckConstraint("id = 1", name="ck_aberturas_radar_linha_unica"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("aberturas_radar")
