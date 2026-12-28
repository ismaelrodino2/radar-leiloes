"""`radar leitor`: cria o usuário só de leitura que o MCP publicado usa no banco."""

import secrets
from pathlib import Path

import typer
from sqlalchemy.exc import SQLAlchemyError

from radar.adapters.ambiente import ARQUIVO_ENV_PADRAO, AmbienteInvalido, carregar_ambiente
from radar.adapters.banco.conexao import criar_engine
from radar.adapters.banco.leitor import NOME_LEITOR, criar_leitor, url_do_leitor
from radar.core.textos import MENSAGEM_BANCO

VARIAVEL = "RADAR_MCP_DATABASE_URL"


def _gravar_no_env(arquivo: Path, valor: str) -> None:
    """Troca a linha da variável, ou a põe no fim, sem mexer no resto do arquivo."""
    texto = arquivo.read_bytes().decode("utf-8") if arquivo.exists() else ""
    fim = "\r\n" if "\r\n" in texto else "\n"
    linhas = texto.splitlines()
    nova = f"{VARIAVEL}={valor}"
    posicoes = [i for i, linha in enumerate(linhas) if linha.startswith(f"{VARIAVEL}=")]
    if posicoes:
        linhas[posicoes[0]] = nova
    else:
        linhas.append(nova)
    temporario = arquivo.with_name(arquivo.name + ".tmp")
    temporario.write_bytes((fim.join(linhas) + fim).encode("utf-8"))
    temporario.replace(arquivo)


def leitor_comando() -> None:
    """Cria (ou troca a senha de) o usuário só de leitura do MCP e guarda a URL dele no .env."""
    senha = secrets.token_urlsafe(32)
    try:
        url = carregar_ambiente().database_url
        engine = criar_engine(url)
        try:
            criar_leitor(engine, senha)
        finally:
            engine.dispose()
        _gravar_no_env(ARQUIVO_ENV_PADRAO, url_do_leitor(url, senha))
    except (AmbienteInvalido, OSError) as erro:
        typer.echo(f"erro: {erro}", err=True)
        raise typer.Exit(code=1) from erro
    except SQLAlchemyError:
        # A mensagem do SQLAlchemy traz o comando, e o comando traz a senha.
        typer.echo(f"erro: {MENSAGEM_BANCO}", err=True)
        raise typer.Exit(code=1) from None
    typer.echo(f"Usuário {NOME_LEITOR} pronto: só lê. A URL está em {VARIAVEL}, no .env.")
