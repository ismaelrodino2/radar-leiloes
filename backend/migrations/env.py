from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection

from radar.adapters.ambiente import carregar_ambiente
from radar.adapters.banco.conexao import criar_engine
from radar.adapters.banco.modelos import Base, incluir_objeto

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _url() -> str:
    # Por atributo, não por set_main_option: a senha pode ter "%".
    url = config.attributes.get("url")
    if url is None:
        url = carregar_ambiente().database_url
    return str(url)


def _executar(conexao: Connection) -> None:
    context.configure(
        connection=conexao, target_metadata=target_metadata, include_object=incluir_objeto
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        include_object=incluir_objeto,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = criar_engine(_url())
    try:
        with engine.connect() as conexao:
            _executar(conexao)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
