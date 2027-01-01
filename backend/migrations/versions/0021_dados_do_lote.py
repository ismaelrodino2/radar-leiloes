"""dados do lote de leiloeiro (Mega) nos imóveis e lembretes de leilão nos envios

Revision ID: 0021
Revises: 0020
Create Date: 2027-01-01 20:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for tabela in ("imoveis", "historico_imoveis"):
        op.add_column(tabela, sa.Column("lote", sa.JSON(none_as_null=True), nullable=True))
    op.add_column("envios", sa.Column("lembretes", sa.JSON(none_as_null=True), nullable=True))


def downgrade() -> None:
    op.drop_column("envios", "lembretes")
    for tabela in ("historico_imoveis", "imoveis"):
        op.drop_column(tabela, "lote")
