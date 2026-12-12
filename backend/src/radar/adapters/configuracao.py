import tomllib
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Self

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from radar.core.preferencias import ParametrosCusto, Preferencias

_Dinheiro = Annotated[Decimal, Field(ge=0)]
_Percentual = Annotated[Decimal, Field(ge=0, le=100)]


class ConfiguracaoInvalida(Exception):
    """A mensagem já vem pronta para mostrar ao usuário."""


class _ModeloPreferencias(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    caixa_disponivel: _Dinheiro
    cidades: list[str]
    preco_minimo: _Dinheiro
    preco_maximo: _Dinheiro
    desconto_minimo: _Percentual
    financiar: bool
    percentual_financiado: _Percentual

    @model_validator(mode="after")
    def _faixa_de_preco(self) -> Self:
        if self.preco_minimo > self.preco_maximo:
            raise ValueError("preco_minimo não pode ser maior que preco_maximo")
        return self


class _ModeloCustos(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    itbi_percentual_padrao: _Percentual
    itbi_por_cidade: dict[str, _Percentual] = Field(default_factory=dict)
    registro_percentual: _Percentual
    comissao_leiloeiro_percentual: _Percentual
    manutencao_mensal: _Dinheiro


def carregar_configuracao(caminho: Path) -> tuple[Preferencias, ParametrosCusto]:
    try:
        texto = caminho.read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise ConfiguracaoInvalida(f"{caminho}: o arquivo precisa estar em UTF-8") from e
    except OSError as e:
        motivo = e.strerror or type(e).__name__
        raise ConfiguracaoInvalida(f"{caminho}: não foi possível ler o arquivo ({motivo})") from e
    try:
        dados = tomllib.loads(texto, parse_float=Decimal)
    except tomllib.TOMLDecodeError as e:
        raise ConfiguracaoInvalida(f"{caminho}: TOML malformado ({e})") from e

    desconhecidas = sorted(set(dados) - {"preferencias", "custos"})
    if desconhecidas:
        raise ConfiguracaoInvalida(f"{caminho}: tabela desconhecida: {', '.join(desconhecidas)}")

    try:
        prefs = _ModeloPreferencias.model_validate(_tabela(dados, "preferencias"))
    except ValidationError as e:
        raise ConfiguracaoInvalida(_mensagem(caminho, "preferencias", e)) from e
    try:
        cust = _ModeloCustos.model_validate(_tabela(dados, "custos"))
    except ValidationError as e:
        raise ConfiguracaoInvalida(_mensagem(caminho, "custos", e)) from e

    return (
        Preferencias(
            caixa_disponivel=prefs.caixa_disponivel,
            cidades=frozenset(prefs.cidades),
            preco_minimo=prefs.preco_minimo,
            preco_maximo=prefs.preco_maximo,
            desconto_minimo=prefs.desconto_minimo,
            financiar=prefs.financiar,
            percentual_financiado=prefs.percentual_financiado,
        ),
        ParametrosCusto(
            itbi_percentual_padrao=cust.itbi_percentual_padrao,
            itbi_por_cidade=dict(cust.itbi_por_cidade),
            registro_percentual=cust.registro_percentual,
            comissao_leiloeiro_percentual=cust.comissao_leiloeiro_percentual,
            manutencao_mensal=cust.manutencao_mensal,
        ),
    )


def _tabela(dados: dict[str, Any], nome: str) -> Any:
    return dados.get(nome, {})


def _mensagem(caminho: Path, tabela: str, erro: ValidationError) -> str:
    linhas = [f"{caminho}: configuração inválida"]
    for item in erro.errors():
        campo = ".".join([tabela, *(str(parte) for parte in item["loc"])])
        linhas.append(f"  - {campo}: {item['msg']}")
    return "\n".join(linhas)
