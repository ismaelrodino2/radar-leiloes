"""uf_nas_coletas: a UF em cada versão do CSV e em cada coleta

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-14 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UF_ANTIGA = "RS"


def upgrade() -> None:
    op.add_column("versoes_csv", sa.Column("uf", sa.String(length=2), nullable=True))
    op.add_column("coletas", sa.Column("uf", sa.String(length=2), nullable=True))
    op.execute(sa.text("UPDATE versoes_csv SET uf = :uf").bindparams(uf=_UF_ANTIGA))
    op.execute(sa.text("UPDATE coletas SET uf = :uf").bindparams(uf=_UF_ANTIGA))
    op.alter_column("versoes_csv", "uf", nullable=False)


def downgrade() -> None:
    op.drop_column("coletas", "uf")
    op.drop_column("versoes_csv", "uf")
