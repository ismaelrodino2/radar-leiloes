"""fonte dos imóveis: de que site veio cada imóvel, versão de lista e coleta

Revision ID: 0020
Revises: 0019
Create Date: 2027-01-01 17:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABELAS = ("versoes_csv", "coletas", "imoveis", "historico_imoveis")


def upgrade() -> None:
    # Tudo o que já existe veio da Caixa. O padrão fica no banco.
    for tabela in _TABELAS:
        op.add_column(
            tabela,
            sa.Column("fonte", sa.String(length=10), nullable=False, server_default="caixa"),
        )


def downgrade() -> None:
    for tabela in reversed(_TABELAS):
        op.drop_column(tabela, "fonte")
