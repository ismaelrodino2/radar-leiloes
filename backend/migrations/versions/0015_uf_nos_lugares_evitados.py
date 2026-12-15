"""uf_nos_lugares_evitados: a UF em cada lugar da lista "nunca mais"

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-14 13:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UF_ANTIGA = "RS"


def upgrade() -> None:
    op.add_column("lugares_evitados", sa.Column("uf", sa.String(length=2), nullable=True))
    op.execute(sa.text("UPDATE lugares_evitados SET uf = :uf").bindparams(uf=_UF_ANTIGA))
    op.alter_column("lugares_evitados", "uf", nullable=False)
    op.drop_constraint("uq_lugares_evitados_chave", "lugares_evitados", type_="unique")
    op.create_unique_constraint(
        "uq_lugares_evitados_chave", "lugares_evitados", ["uf", "chave_cidade", "chave_bairro"]
    )


def downgrade() -> None:
    # Duas UFs com a mesma cidade viram uma só: fica a mais antiga.
    op.execute(
        sa.text(
            "DELETE FROM lugares_evitados a USING lugares_evitados b "
            "WHERE a.chave_cidade = b.chave_cidade AND a.chave_bairro = b.chave_bairro "
            "AND a.id > b.id"
        )
    )
    op.drop_constraint("uq_lugares_evitados_chave", "lugares_evitados", type_="unique")
    op.create_unique_constraint(
        "uq_lugares_evitados_chave", "lugares_evitados", ["chave_cidade", "chave_bairro"]
    )
    op.drop_column("lugares_evitados", "uf")
