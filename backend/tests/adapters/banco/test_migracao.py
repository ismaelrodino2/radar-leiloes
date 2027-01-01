import json
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import Connection, Engine, inspect, text
from sqlalchemy.orm import Session

from radar.adapters.banco.modelos import Base, incluir_objeto
from radar.adapters.banco.repositorio import ler_configuracao
from radar.core.localizacao import ParametrosLocalizacao
from radar.core.regras import Regra
from tests.conftest import ALEMBIC_INI
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO_JSON


def _diferencas(conexao: Connection) -> list[Any]:
    contexto = MigrationContext.configure(conexao, opts={"include_object": incluir_objeto})
    return list(compare_metadata(contexto, Base.metadata))


def test_migracao_bate_com_os_modelos(engine: Engine) -> None:
    with engine.connect() as conexao:
        assert _diferencas(conexao) == []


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
        assert _diferencas(conexao) == []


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
        assert _diferencas(conexao) == []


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
        assert _diferencas(conexao) == []


TABELAS_MAPAS = {
    "fontes",
    "referencias",
    "municipios",
    "setores",
    "favelas",
    "enchente",
    "enchente_cobertura",
    "comercio",
}


def test_migracao_0011_cria_schema_mapas(engine: Engine) -> None:
    assert set(inspect(engine).get_table_names(schema="mapas")) >= TABELAS_MAPAS
    assert "medicoes_localizacao" in inspect(engine).get_table_names()
    with engine.connect() as conexao:
        assert conexao.execute(text("SELECT ST_SRID(ST_MakePoint(0, 0)::geometry)")).scalar() == 0


def test_migracao_0011_sobe_desce_e_sobe(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        command.downgrade(configuracao, "0010")
        assert "medicoes_localizacao" not in inspect(engine).get_table_names()
        assert "mapas" not in inspect(engine).get_schema_names()
        command.upgrade(configuracao, "head")
        assert set(inspect(engine).get_table_names(schema="mapas")) >= TABELAS_MAPAS
    finally:
        command.upgrade(configuracao, "head")
    with engine.connect() as conexao:
        assert _diferencas(conexao) == []


_CONFIGURACAO_ANTIGA = """
INSERT INTO configuracao (id, caixa_disponivel, cidades, preco_minimo, preco_maximo,
    desconto_minimo, financiar, percentual_financiado, itbi_percentual_padrao, itbi_por_cidade,
    registro_percentual, comissao_leiloeiro_percentual, manutencao_mensal, perfil,
    regras_ligadas, folga_caixa_percentual, area_minima_m2, atualizada_em)
VALUES (1, 20000, '[]', 0, 200000, 0, true, 80, 3, '{}', 1.5, 5, 500, 'conservador',
    '["condominio_tributos", "fracao_ideal", "gravame", "matricula_indisponivel",
      "nao_aceita_financiamento", "ocupado"]', 0, 30, now())
"""


def test_migracao_0012_liga_lugar_evitado_na_configuracao_existente(
    url_teste: str, engine: Engine
) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE configuracao"))
        command.downgrade(configuracao, "0011")
        with engine.begin() as conexao:
            conexao.execute(text(_CONFIGURACAO_ANTIGA))
        command.upgrade(configuracao, "head")
        with Session(engine) as sessao:
            lida = ler_configuracao(sessao)
        assert lida is not None
        assert Regra.LUGAR_EVITADO in lida.regras.ligadas
        assert not lida.regras.alterado
        assert lida.localizacao == ParametrosLocalizacao()
    finally:
        command.upgrade(configuracao, "head")
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE configuracao"))


def test_migracao_0018_liga_terreno_na_configuracao_existente(
    url_teste: str, engine: Engine
) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE configuracao"))
        command.downgrade(configuracao, "0011")
        with engine.begin() as conexao:
            conexao.execute(text(_CONFIGURACAO_ANTIGA))
        command.upgrade(configuracao, "0017")
        with engine.begin() as conexao:
            antes = conexao.execute(text("SELECT regras_ligadas FROM configuracao")).scalar_one()
        assert "terreno" not in antes
        command.upgrade(configuracao, "head")
        with Session(engine) as sessao:
            lida = ler_configuracao(sessao)
        assert lida is not None
        assert Regra.TERRENO in lida.regras.ligadas
        assert not lida.regras.alterado
        command.downgrade(configuracao, "0017")
        with engine.begin() as conexao:
            depois = conexao.execute(text("SELECT regras_ligadas FROM configuracao")).scalar_one()
        assert "terreno" not in depois
    finally:
        command.upgrade(configuracao, "head")
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE configuracao"))


def test_migracao_0012_sobe_desce_e_sobe(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    novas = {"localizacao_limite", "localizacao_pontos"}
    try:
        command.downgrade(configuracao, "0011")
        assert "lugares_evitados" not in inspect(engine).get_table_names()
        colunas = {c["name"] for c in inspect(engine).get_columns("configuracao")}
        assert not novas & colunas
        command.upgrade(configuracao, "head")
        assert "lugares_evitados" in inspect(engine).get_table_names()
        colunas = {c["name"] for c in inspect(engine).get_columns("configuracao")}
        assert novas <= colunas
    finally:
        command.upgrade(configuracao, "head")
    with engine.connect() as conexao:
        assert _diferencas(conexao) == []


def _gravar_configuracao_0012(engine: Engine, cidades: list[str], itbi: dict[str, str]) -> None:
    with engine.begin() as conexao:
        conexao.execute(text("TRUNCATE configuracao"))
        conexao.execute(
            text(
                _CONFIGURACAO_ANTIGA.replace("'[]', 0, 200000", ":cidades, 0, 200000").replace(
                    "3, '{}', 1.5", "3, :itbi, 1.5"
                )
            ),
            {"cidades": json.dumps(cidades), "itbi": json.dumps(itbi)},
        )


def test_migracao_0013_converte_cidades(
    url_teste: str, engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arquivo = tmp_path / "municipios.json"
    arquivo.write_text(MUNICIPIOS_EXEMPLO_JSON, encoding="utf-8")
    monkeypatch.setenv("RADAR_MUNICIPIOS_ARQUIVO", str(arquivo))
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        command.downgrade(configuracao, "0012")
        _gravar_configuracao_0012(engine, ["VILA AURORA"], {"vila aurora": "2.5"})
        command.upgrade(configuracao, "head")
        with engine.connect() as conexao:
            estados, itbi = conexao.execute(
                text("SELECT estados, itbi_por_municipio FROM configuracao")
            ).one()
        assert estados == {"RS": [{"codigo": "4399001", "nome": "Vila Aurora"}]}
        assert itbi == [
            {"codigo": "4399001", "nome": "Vila Aurora", "uf": "RS", "percentual": "2.5"}
        ]
        command.downgrade(configuracao, "0012")
        with engine.connect() as conexao:
            cidades, itbi_antigo = conexao.execute(
                text("SELECT cidades, itbi_por_cidade FROM configuracao")
            ).one()
        assert cidades == ["Vila Aurora"] and itbi_antigo == {"Vila Aurora": "2.5"}
    finally:
        command.upgrade(configuracao, "head")
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE configuracao"))
    with engine.connect() as conexao:
        assert _diferencas(conexao) == []


def test_migracao_0013_cidade_sem_par(
    url_teste: str, engine: Engine, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arquivo = tmp_path / "municipios.json"
    arquivo.write_text(MUNICIPIOS_EXEMPLO_JSON, encoding="utf-8")
    monkeypatch.setenv("RADAR_MUNICIPIOS_ARQUIVO", str(arquivo))
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        command.downgrade(configuracao, "0012")
        _gravar_configuracao_0012(engine, ["Cidade Que Nao Existe"], {})
        with pytest.raises(RuntimeError, match="sem par no IBGE .RS.: Cidade Que Nao Existe"):
            command.upgrade(configuracao, "head")
    finally:
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE configuracao"))
        command.upgrade(configuracao, "head")


def test_migracao_0014_preenche_rs(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        command.downgrade(configuracao, "0013")
        colunas = {c["name"] for c in inspect(engine).get_columns("coletas")}
        assert "uf" not in colunas
        with engine.begin() as conexao:
            conexao.execute(
                text("TRUNCATE coletas, historico_imoveis, imoveis, versoes_csv CASCADE")
            )
            conexao.execute(
                text(
                    "INSERT INTO versoes_csv (hash, data_geracao, arquivo, criada_em) "
                    "VALUES ('a', '11/12/2026', 'x.csv', now())"
                )
            )
            conexao.execute(
                text(
                    "INSERT INTO coletas (iniciada_em, origem, resultado) "
                    "VALUES (now(), 'download', 'falha')"
                )
            )
        command.upgrade(configuracao, "head")
        with engine.connect() as conexao:
            assert conexao.execute(text("SELECT uf FROM versoes_csv")).scalars().all() == ["RS"]
            assert conexao.execute(text("SELECT uf FROM coletas")).scalars().all() == ["RS"]
        command.downgrade(configuracao, "0013")
        assert "uf" not in {c["name"] for c in inspect(engine).get_columns("versoes_csv")}
    finally:
        command.upgrade(configuracao, "head")
        with engine.begin() as conexao:
            conexao.execute(
                text("TRUNCATE coletas, historico_imoveis, imoveis, versoes_csv CASCADE")
            )
    with engine.connect() as conexao:
        assert _diferencas(conexao) == []


def test_migracao_0015_preenche_rs(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        command.downgrade(configuracao, "0014")
        assert "uf" not in {c["name"] for c in inspect(engine).get_columns("lugares_evitados")}
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE lugares_evitados"))
            conexao.execute(
                text(
                    "INSERT INTO lugares_evitados "
                    "(cidade, bairro, chave_cidade, chave_bairro, criado_em) "
                    "VALUES ('Cidade A', NULL, 'CIDADE A', '', now())"
                )
            )
        command.upgrade(configuracao, "head")
        with engine.connect() as conexao:
            ufs = conexao.execute(text("SELECT uf FROM lugares_evitados")).scalars().all()
            assert ufs == ["RS"]
        command.downgrade(configuracao, "0014")
        assert "uf" not in {c["name"] for c in inspect(engine).get_columns("lugares_evitados")}
    finally:
        command.upgrade(configuracao, "head")
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE lugares_evitados"))
    with engine.connect() as conexao:
        assert _diferencas(conexao) == []


def test_migracao_0016_marca_da_copia_do_ipea_sobe_e_desce(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        command.downgrade(configuracao, "0015")
        colunas = {c["name"] for c in inspect(engine).get_columns("medicoes_localizacao")}
        assert "enderecos_reserva" not in colunas
        command.upgrade(configuracao, "0016")
        colunas = {c["name"] for c in inspect(engine).get_columns("medicoes_localizacao")}
        assert "enderecos_reserva" in colunas
    finally:
        command.upgrade(configuracao, "head")


def test_migracao_0019_mapas_por_estado_sobe_e_desce(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    try:
        command.downgrade(configuracao, "0018")
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE mapas.fontes, mapas.referencias, mapas.municipios"))
            conexao.execute(
                text(
                    "INSERT INTO mapas.fontes VALUES ('setores', 'RS_setores.gpkg', 1, now());"
                    "INSERT INTO mapas.fontes VALUES ('enderecos', '43_RS.zip', 1, now());"
                    "INSERT INTO mapas.referencias VALUES ('crescimento_uf_pct', 0.15);"
                    "INSERT INTO mapas.municipios (codigo, nome, chave) "
                    "VALUES ('4300001', 'Bom Jesus', 'bom jesus')"
                )
            )
        command.upgrade(configuracao, "head")
        with engine.begin() as conexao:
            fontes = conexao.execute(text("SELECT nome, uf FROM mapas.fontes")).all()
            assert fontes == [("setores", "RS")]
            assert conexao.execute(text("SELECT uf FROM mapas.referencias")).scalar() == "RS"
            assert conexao.execute(text("SELECT uf FROM mapas.municipios")).scalar() == "RS"
            # A mesma cidade em outro estado agora cabe.
            conexao.execute(
                text(
                    "INSERT INTO mapas.municipios (codigo, uf, nome, chave) "
                    "VALUES ('4200001', 'SC', 'Bom Jesus', 'bom jesus')"
                )
            )
        tabelas = set(inspect(engine).get_table_names(schema="mapas"))
        assert "enderecos" not in tabelas
        assert "geocodificacoes" in set(inspect(engine).get_table_names())
        command.downgrade(configuracao, "0018")
        assert "enderecos" in set(inspect(engine).get_table_names(schema="mapas"))
        assert "geocodificacoes" not in set(inspect(engine).get_table_names())
    finally:
        command.upgrade(configuracao, "head")
        with engine.begin() as conexao:
            conexao.execute(text("TRUNCATE mapas.fontes, mapas.referencias, mapas.municipios"))
    with engine.connect() as conexao:
        assert _diferencas(conexao) == []


_COM_FONTE = ("versoes_csv", "coletas", "imoveis", "historico_imoveis")


def test_migracao_0020_o_que_ja_existe_e_da_caixa(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    limpar = text("TRUNCATE coletas, historico_imoveis, imoveis, versoes_csv CASCADE")
    campos = (
        "uf, cidade, bairro, endereco, preco, avaliacao, desconto, aceita_financiamento, "
        "descricao, modalidade, link"
    )
    valores = "'RS', 'A', 'B', 'C', 1, 1, 0, true, 'D', 'Venda Online', 'L'"
    # Como o código anterior grava, sem saber da coluna.
    gravar = (
        "INSERT INTO versoes_csv (id, hash, arquivo, criada_em, uf) "
        "VALUES (:id, :numero, 'x.csv', now(), 'RS')",
        "INSERT INTO coletas (iniciada_em, origem, resultado, hash_csv) "
        "VALUES (now(), 'download', 'falha', :numero)",
        f"INSERT INTO imoveis (numero, primeiro_visto_em, atualizado_em, {campos}) "
        f"VALUES (:numero, now(), now(), {valores})",
        f"INSERT INTO historico_imoveis (numero, versao_id, registrado_em, evento, {campos}) "
        f"VALUES (:numero, :id, now(), 'entrou', {valores})",
    )

    def inserir(id_: int) -> None:
        with engine.begin() as conexao:
            for sql in gravar:
                conexao.execute(text(sql), {"id": id_, "numero": str(id_)})

    try:
        command.downgrade(configuracao, "0019")
        for tabela in _COM_FONTE:
            assert "fonte" not in {c["name"] for c in inspect(engine).get_columns(tabela)}
        with engine.begin() as conexao:
            conexao.execute(limpar)
        inserir(1)
        command.upgrade(configuracao, "head")
        inserir(2)
        with engine.connect() as conexao:
            for tabela in _COM_FONTE:
                fontes = conexao.execute(text(f"SELECT fonte FROM {tabela}")).scalars().all()
                assert fontes == ["caixa", "caixa"]
    finally:
        command.upgrade(configuracao, "head")
        with engine.begin() as conexao:
            conexao.execute(limpar)
    with engine.connect() as conexao:
        assert _diferencas(conexao) == []


def test_migracao_0021_sobe_desce_e_sobe(url_teste: str, engine: Engine) -> None:
    configuracao = Config(str(ALEMBIC_INI))
    configuracao.attributes["url"] = url_teste
    novas = {"imoveis": "lote", "historico_imoveis": "lote", "envios": "lembretes"}
    try:
        command.downgrade(configuracao, "0020")
        for tabela, coluna in novas.items():
            assert coluna not in {c["name"] for c in inspect(engine).get_columns(tabela)}
    finally:
        command.upgrade(configuracao, "head")
    for tabela, coluna in novas.items():
        assert coluna in {c["name"] for c in inspect(engine).get_columns(tabela)}
