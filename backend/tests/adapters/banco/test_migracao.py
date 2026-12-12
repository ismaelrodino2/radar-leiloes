from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect

from radar.adapters.banco.modelos import Base


def test_migracao_bate_com_os_modelos(engine: Engine) -> None:
    with engine.connect() as conexao:
        assert compare_metadata(MigrationContext.configure(conexao), Base.metadata) == []


def test_tabelas_existem(engine: Engine) -> None:
    tabelas = {"versoes_csv", "coletas", "imoveis", "historico_imoveis"}
    assert tabelas <= set(inspect(engine).get_table_names())
