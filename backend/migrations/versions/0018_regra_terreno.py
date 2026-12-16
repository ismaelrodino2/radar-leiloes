"""regra terreno: ligada na configuração já gravada

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-16 12:00:00.000000

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0018"
down_revision: str | Sequence[str] | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # `terreno` vem ligada em todos os perfis: a configuração gravada ganha a regra, e o perfil
    # dela não vira "alterado".
    op.execute(
        "UPDATE configuracao SET regras_ligadas = "
        "(regras_ligadas::jsonb || '[\"terreno\"]'::jsonb)::json "
        "WHERE NOT (regras_ligadas::jsonb @> '[\"terreno\"]'::jsonb)"
    )


def downgrade() -> None:
    op.execute("UPDATE configuracao SET regras_ligadas = (regras_ligadas::jsonb - 'terreno')::json")
