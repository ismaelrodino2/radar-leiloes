"""O usuário do banco para o MCP publicado: só lê, e só as tabelas que as consultas usam."""

import re

from sqlalchemy import Engine, text
from sqlalchemy.engine import make_url

NOME_LEITOR = "radar_leitor"
# Consulta nova no MCP que leia outra tabela precisa dela aqui (o teste das 5 consultas acusa).
TABELAS_DO_LEITOR = (
    "analises",
    "anotacoes",
    "coletas",
    "configuracao",
    "documentos",
    "historico_imoveis",
    "imoveis",
    "lugares_evitados",
    "medicoes_localizacao",
    "versoes_csv",
    "visitas",
)
# `CREATE ROLE` não aceita parâmetro: a senha vai no texto do comando, então só com o que
# `secrets.token_urlsafe` produz.
_SEGURO = re.compile(r"[A-Za-z0-9_-]+")


def criar_leitor(engine: Engine, senha: str, nome: str = NOME_LEITOR) -> None:
    """Cria o usuário, ou troca a senha dele, e refaz as permissões do zero."""
    if not _SEGURO.fullmatch(senha) or not re.fullmatch(r"[a-z_]+", nome):
        raise ValueError("nome ou senha com caractere não aceito")
    with engine.begin() as conexao:
        existe = conexao.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :n"), {"n": nome})
        verbo = "ALTER" if existe else "CREATE"
        for comando in (
            f"{verbo} ROLE {nome} LOGIN PASSWORD '{senha}'",
            f"ALTER ROLE {nome} SET default_transaction_read_only = on",
            f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {nome}",
            f"GRANT USAGE ON SCHEMA public TO {nome}",
            f"GRANT SELECT ON {', '.join(TABELAS_DO_LEITOR)} TO {nome}",
        ):
            conexao.exec_driver_sql(comando)


def url_do_leitor(url: str, senha: str, nome: str = NOME_LEITOR) -> str:
    """A mesma URL do dono, com o usuário e a senha do leitor."""
    return make_url(url).set(username=nome, password=senha).render_as_string(hide_password=False)
