from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Engine, inspect

from radar.adapters.banco.modelos import Base
from tests.conftest import ALEMBIC_INI


def test_migracao_bate_com_os_modelos(engine: Engine) -> None:
    with engine.connect() as conexao:
        assert compare_metadata(MigrationContext.configure(conexao), Base.metadata) == []


def test_tabelas_existem(engine: Engine) -> None:
    tabelas = {"versoes_csv", "coletas", "imoveis", "historico_imoveis"}
    assert tabelas <= set(inspect(engine).get_table_names())


def test_migracao_0004_sobe_desce_e_sobe(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    novas = {"achados", "codigo_edital", "tem_link_matricula", "site_leiloeiro", "fotos"}
    novas |= {"reprocessada_em"}
    try:
        command.downgrade(configuracao, "0003")
        colunas = {c["name"] for c in inspect(engine).get_columns("visitas")}
        assert not novas & colunas and "texto" in colunas
        command.upgrade(configuracao, "head")
        colunas = {c["name"] for c in inspect(engine).get_columns("visitas")}
        assert novas <= colunas
    finally:
        command.upgrade(configuracao, "head")
    with engine.connect() as conexao:
        assert compare_metadata(MigrationContext.configure(conexao), Base.metadata) == []


def test_migracao_0008_sobe_desce_e_sobe(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    novas = {"canal", "historico_ate", "red_flags"}
    try:
        command.downgrade(configuracao, "0007")
        colunas = {c["name"] for c in inspect(engine).get_columns("envios")}
        assert not novas & colunas and "assunto" in colunas
        command.upgrade(configuracao, "head")
        colunas = {c["name"] for c in inspect(engine).get_columns("envios")}
        assert novas <= colunas
    finally:
        command.upgrade(configuracao, "head")


def test_migracao_0009_sobe_desce_e_sobe(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        command.downgrade(configuracao, "0008")
        assert "analises" not in inspect(engine).get_table_names()
        colunas = {c["name"] for c in inspect(engine).get_columns("documentos")}
        assert "confianca_ocr" not in colunas
        command.upgrade(configuracao, "head")
        assert "analises" in inspect(engine).get_table_names()
        colunas = {c["name"] for c in inspect(engine).get_columns("documentos")}
        assert "confianca_ocr" in colunas
    finally:
        command.upgrade(configuracao, "head")
    with engine.connect() as conexao:
        assert compare_metadata(MigrationContext.configure(conexao), Base.metadata) == []


def test_migracao_0010_sobe_desce_e_sobe(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    novas = {"confianca", "escalou", "motivos_confianca"}
    try:
        command.downgrade(configuracao, "0009")
        colunas = {c["name"] for c in inspect(engine).get_columns("analises")}
        assert not novas & colunas and "resultado" in colunas
        command.upgrade(configuracao, "head")
        colunas = {c["name"] for c in inspect(engine).get_columns("analises")}
        assert novas <= colunas
    finally:
        command.upgrade(configuracao, "head")
    with engine.connect() as conexao:
        assert compare_metadata(MigrationContext.configure(conexao), Base.metadata) == []
