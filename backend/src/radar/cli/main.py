import typer

app = typer.Typer(no_args_is_help=True)


@app.callback()
def principal() -> None:
    """Radar de imóveis da Caixa (RS)."""


@app.command()
def funil() -> None:
    """Baixa o CSV da Caixa (RS), aplica a etapa 1 do funil e lista quem passa."""
    raise NotImplementedError
