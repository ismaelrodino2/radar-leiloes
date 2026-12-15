"""estados_na_configuracao: preferências e ITBI por UF e município do IBGE

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-14 10:00:00.000000

"""

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from alembic import op

from radar.core.geocodificacao import chave_cidade

# revision identifiers, used by Alembic.
revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_UF_ANTIGA = "RS"

_configuracao = sa.table(
    "configuracao",
    sa.column("id", sa.Integer),
    sa.column("cidades", sa.JSON),
    sa.column("itbi_por_cidade", sa.JSON),
    sa.column("estados", sa.JSON),
    sa.column("itbi_por_municipio", sa.JSON),
)


def _arquivo_de_municipios() -> Path:
    variavel = os.environ.get("RADAR_MUNICIPIOS_ARQUIVO")
    if variavel:
        return Path(variavel)
    return Path(__file__).resolve().parents[2] / "municipios_ibge.json"


def _municipios_do_rs() -> dict[str, dict[str, str]]:
    caminho = _arquivo_de_municipios()
    try:
        itens = json.loads(caminho.read_text(encoding="utf-8"))
    except FileNotFoundError as erro:
        raise RuntimeError(
            f"Lista de municípios não encontrada em {caminho}: rode "
            "`uv run python scripts/baixar_municipios.py` (precisa da API do IBGE)."
        ) from erro
    return {chave_cidade(i["nome"]): i for i in itens if i["uf"] == _UF_ANTIGA}


def _achar(do_rs: dict[str, dict[str, str]], nome: str) -> dict[str, str]:
    item = do_rs.get(chave_cidade(nome))
    if item is None:
        raise RuntimeError(
            f"cidade gravada sem par no IBGE ({_UF_ANTIGA}): {nome}; "
            "corrija a configuração e rode de novo"
        )
    return item


def upgrade() -> None:
    op.add_column("configuracao", sa.Column("estados", sa.JSON(), nullable=True))
    op.add_column("configuracao", sa.Column("itbi_por_municipio", sa.JSON(), nullable=True))
    conexao = op.get_bind()
    linhas = conexao.execute(
        sa.select(_configuracao.c.id, _configuracao.c.cidades, _configuracao.c.itbi_por_cidade)
    ).all()
    do_rs: dict[str, dict[str, str]] | None = None
    for id_, cidades, itbi_por_cidade in linhas:
        if (cidades or itbi_por_cidade) and do_rs is None:
            do_rs = _municipios_do_rs()
        escolhidas: list[dict[str, str]] = []
        for nome in cidades or []:
            item = _achar(do_rs or {}, nome)
            escolhidas.append({"codigo": item["codigo"], "nome": item["nome"]})
        itbi: list[dict[str, str]] = []
        for nome, percentual in (itbi_por_cidade or {}).items():
            item = _achar(do_rs or {}, nome)
            itbi.append(
                {
                    "codigo": item["codigo"],
                    "nome": item["nome"],
                    "uf": _UF_ANTIGA,
                    "percentual": str(percentual),
                }
            )
        conexao.execute(
            sa.update(_configuracao)
            .where(_configuracao.c.id == id_)
            .values(estados={_UF_ANTIGA: escolhidas}, itbi_por_municipio=itbi)
        )
    op.alter_column("configuracao", "estados", nullable=False)
    op.alter_column("configuracao", "itbi_por_municipio", nullable=False)
    op.drop_column("configuracao", "cidades")
    op.drop_column("configuracao", "itbi_por_cidade")


def downgrade() -> None:
    op.add_column("configuracao", sa.Column("cidades", sa.JSON(), nullable=True))
    op.add_column("configuracao", sa.Column("itbi_por_cidade", sa.JSON(), nullable=True))
    conexao = op.get_bind()
    linhas = conexao.execute(
        sa.select(_configuracao.c.id, _configuracao.c.estados, _configuracao.c.itbi_por_municipio)
    ).all()
    for id_, estados, itbi_por_municipio in linhas:
        nomes: list[Any] = [m["nome"] for escolhidas in estados.values() for m in escolhidas]
        itbi = {i["nome"]: i["percentual"] for i in itbi_por_municipio}
        conexao.execute(
            sa.update(_configuracao)
            .where(_configuracao.c.id == id_)
            .values(cidades=sorted(nomes), itbi_por_cidade=itbi)
        )
    op.alter_column("configuracao", "cidades", nullable=False)
    op.alter_column("configuracao", "itbi_por_cidade", nullable=False)
    op.drop_column("configuracao", "estados")
    op.drop_column("configuracao", "itbi_por_municipio")
