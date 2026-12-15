import re
import tomllib
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Annotated, Any, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    ValidationError,
    model_validator,
)

from radar.core.localizacao import PONTOS_PADRAO, Faixa, ParametrosLocalizacao
from radar.core.municipios import UFS, Municipio, Municipios
from radar.core.preferencias import ParametrosCusto, Preferencias

MENSAGEM_CENTAVOS = "use no máximo 2 casas decimais (centavos)"


def ate_dois_decimais(valor: object) -> object:
    """Recusa dinheiro com mais de 2 casas olhando o valor cru, antes de o Decimal normalizar.

    Assim "250.000" (duzentos e cinquenta mil escrito do jeito brasileiro) é recusado em vez de
    virar 250. O que não é número passa adiante para o Pydantic apontar o erro.
    """
    if isinstance(valor, bool) or not isinstance(valor, str | float | Decimal):
        return valor
    try:
        numero = Decimal(str(valor).strip())
    except InvalidOperation:
        return valor
    expoente = numero.as_tuple().exponent
    if isinstance(expoente, int) and expoente < -2:
        raise ValueError(MENSAGEM_CENTAVOS)
    return valor


_Dinheiro = Annotated[Decimal, BeforeValidator(ate_dois_decimais), Field(ge=0)]
_Percentual = Annotated[Decimal, Field(ge=0, le=100)]


class ConfiguracaoInvalida(Exception):
    """A mensagem já vem pronta para mostrar ao usuário."""


class ItemInvalido(ValueError):
    """Uma cidade ou um estado que a lista do IBGE não conhece; `caminho` diz onde está."""

    def __init__(self, caminho: tuple[str | int, ...], mensagem: str) -> None:
        super().__init__(mensagem)
        self.caminho = caminho


_CODIGO = re.compile(r"\d{7}")
_CHAVE_ITBI = re.compile(r"^(?P<nome>.+?)\s+-\s*(?P<uf>[A-Za-z]{2})$")


def _resolver(municipios: Municipios, uf: str, valor: str) -> Municipio | None:
    valor = valor.strip()
    if _CODIGO.fullmatch(valor):
        achado = municipios.por_codigo(valor)
        return achado if achado is not None and achado.uf == uf else None
    return municipios.por_nome(uf, valor)


def resolver_estados(
    estados: Mapping[str, Sequence[str]], municipios: Municipios
) -> dict[str, frozenset[Municipio]]:
    """Cada item é um código de 7 dígitos ou um nome, sempre dentro da UF em que foi escrito."""
    if not estados:
        raise ItemInvalido(("estados",), "escolha pelo menos um estado")
    resolvidos: dict[str, frozenset[Municipio]] = {}
    for uf, itens in estados.items():
        if uf not in UFS:
            raise ItemInvalido(("estados", uf), f"{uf}: estado desconhecido")
        escolhidos: set[Municipio] = set()
        for indice, valor in enumerate(itens):
            achado = _resolver(municipios, uf, valor)
            if achado is None:
                raise ItemInvalido(
                    ("estados", uf, indice), f"{valor}: não existe em {uf} na lista do IBGE"
                )
            escolhidos.add(achado)
        resolvidos[uf] = frozenset(escolhidos)
    return resolvidos


def resolver_itbi(itbi: Mapping[str, Decimal], municipios: Municipios) -> dict[Municipio, Decimal]:
    """A chave é "Nome - UF" ou o código do IBGE."""
    resolvidos: dict[Municipio, Decimal] = {}
    for chave, percentual in itbi.items():
        texto = chave.strip()
        achado: Municipio | None
        if _CODIGO.fullmatch(texto):
            achado = municipios.por_codigo(texto)
        else:
            partes = _CHAVE_ITBI.match(texto)
            achado = None
            if partes is not None:
                achado = municipios.por_nome(partes["uf"].upper(), partes["nome"])
        if achado is None:
            raise ItemInvalido(
                ("itbi_por_cidade", chave),
                f'{chave}: não existe na lista do IBGE (escreva "Nome - UF" ou o código)',
            )
        resolvidos[achado] = percentual
    return resolvidos


class ModeloPreferencias(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    caixa_disponivel: _Dinheiro
    estados: dict[str, list[str]]
    preco_minimo: _Dinheiro
    preco_maximo: _Dinheiro
    desconto_minimo: _Percentual
    financiar: bool
    percentual_financiado: _Percentual

    @model_validator(mode="before")
    @classmethod
    def _formato_antigo(cls, dados: Any) -> Any:
        if isinstance(dados, dict) and "cidades" in dados:
            raise ValueError(
                "o campo cidades mudou: use a tabela [preferencias.estados], com uma lista "
                'de cidades por UF (ex.: RS = ["Porto Alegre"])'
            )
        return dados

    @model_validator(mode="after")
    def _faixa_de_preco(self) -> Self:
        if self.preco_minimo > self.preco_maximo:
            raise ValueError("preco_minimo não pode ser maior que preco_maximo")
        return self


class ModeloCustos(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    itbi_percentual_padrao: _Percentual
    itbi_por_cidade: dict[str, _Percentual] = Field(default_factory=dict)
    registro_percentual: _Percentual
    comissao_leiloeiro_percentual: _Percentual
    manutencao_mensal: _Dinheiro


_FAIXAS_DA_CIDADE = frozenset({Faixa.CIDADE_DOIS_OU_MAIS, Faixa.CIDADE_UM, Faixa.CIDADE_NENHUM})
_Pontos = Annotated[int, Field(ge=-5, le=5)]


class ModeloLocalizacao(BaseModel):
    """Limite e pontos da nota de localização: só as faixas que mudam; as outras ficam no padrão.

    Os cortes das faixas (100 m, 1,5 da mediana etc.) são medida e não entram aqui (spec 6.4).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    limite: Annotated[int, Field(ge=-20, le=20)]
    pontos: dict[Faixa, _Pontos] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _cidade_nunca_tira_ponto(self) -> Self:
        if any(self.pontos[f] < 0 for f in _FAIXAS_DA_CIDADE if f in self.pontos):
            raise ValueError("a cidade procurada nunca tira ponto (use 0 ou mais)")
        return self

    def parametros(self) -> ParametrosLocalizacao:
        return ParametrosLocalizacao(self.limite, {**PONTOS_PADRAO, **self.pontos})


def _ler_toml(caminho: Path) -> dict[str, Any]:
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
    desconhecidas = sorted(set(dados) - {"preferencias", "custos", "localizacao"})
    if desconhecidas:
        raise ConfiguracaoInvalida(f"{caminho}: tabela desconhecida: {', '.join(desconhecidas)}")
    return dados


def carregar_localizacao(caminho: Path) -> ParametrosLocalizacao | None:
    """Os parâmetros da tabela `[localizacao]`, ou None quando o arquivo não tem a tabela."""
    dados = _ler_toml(caminho)
    if "localizacao" not in dados:
        return None
    try:
        return ModeloLocalizacao.model_validate(dados["localizacao"]).parametros()
    except ValidationError as e:
        raise ConfiguracaoInvalida(_mensagem(caminho, "localizacao", e)) from e


def carregar_configuracao(
    caminho: Path, municipios: Municipios
) -> tuple[Preferencias, ParametrosCusto]:
    dados = _ler_toml(caminho)
    try:
        prefs = ModeloPreferencias.model_validate(_tabela(dados, "preferencias"))
    except ValidationError as e:
        raise ConfiguracaoInvalida(_mensagem(caminho, "preferencias", e)) from e
    try:
        cust = ModeloCustos.model_validate(_tabela(dados, "custos"))
    except ValidationError as e:
        raise ConfiguracaoInvalida(_mensagem(caminho, "custos", e)) from e

    try:
        estados = resolver_estados(prefs.estados, municipios)
        itbi = resolver_itbi(cust.itbi_por_cidade, municipios)
    except ItemInvalido as e:
        tabela = "preferencias" if e.caminho[0] == "estados" else "custos"
        campo = ".".join([tabela, *(str(parte) for parte in e.caminho)])
        raise ConfiguracaoInvalida(f"{caminho}: configuração inválida\n  - {campo}: {e}") from e

    return (
        Preferencias(
            caixa_disponivel=prefs.caixa_disponivel,
            estados=estados,
            preco_minimo=prefs.preco_minimo,
            preco_maximo=prefs.preco_maximo,
            desconto_minimo=prefs.desconto_minimo,
            financiar=prefs.financiar,
            percentual_financiado=prefs.percentual_financiado,
        ),
        ParametrosCusto(
            itbi_percentual_padrao=cust.itbi_percentual_padrao,
            itbi_por_municipio=itbi,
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
