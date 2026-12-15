"""Nota de localização: faixas e pontos sobre números já medidos em mapas públicos.

O `core` não mede nada: recebe os números (comércio a pé, renda do setor, distância da vila...)
e só decide a faixa de cada um, os pontos e a nota. Mudar um limite ou um peso não exige medir
de novo (spec da localização, seções 6.4 e 7).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from types import MappingProxyType


@dataclass(frozen=True)
class Ponto:
    lon: float
    lat: float


class PrecisaoEndereco(StrEnum):
    NUMERO = "numero"
    NUMERO_VIZINHO = "numero_vizinho"
    RUA = "rua"
    NAO_ACHADO = "nao_achado"


class Sinal(StrEnum):
    COMERCIO = "comercio"
    RENDA = "renda"
    VILA = "vila"
    ENCHENTE = "enchente"
    SETOR = "setor"
    CIDADE = "cidade"


class Faixa(StrEnum):
    COMERCIO_MUITO = "comercio_muito"
    COMERCIO_BOM = "comercio_bom"
    COMERCIO_ALGUM = "comercio_algum"
    COMERCIO_POUCO = "comercio_pouco"
    COMERCIO_NADA = "comercio_nada"
    RENDA_MUITO_ALTA = "renda_muito_alta"
    RENDA_ALTA = "renda_alta"
    RENDA_MEDIA = "renda_media"
    RENDA_BAIXA = "renda_baixa"
    RENDA_MUITO_BAIXA = "renda_muito_baixa"
    VILA_DENTRO = "vila_dentro"
    VILA_ATE_100 = "vila_ate_100"
    VILA_ATE_300 = "vila_ate_300"
    VILA_LONGE = "vila_longe"
    ENCHENTE_DENTRO = "enchente_dentro"
    ENCHENTE_FORA = "enchente_fora"
    ENCHENTE_SEM_MAPA = "enchente_sem_mapa"
    SETOR_RURAL = "setor_rural"
    SETOR_URBANO = "setor_urbano"
    CIDADE_DOIS_OU_MAIS = "cidade_dois_ou_mais"
    CIDADE_UM = "cidade_um"
    CIDADE_NENHUM = "cidade_nenhum"


PONTOS_PADRAO: Mapping[Faixa, int] = MappingProxyType(
    {
        Faixa.COMERCIO_MUITO: 2,
        Faixa.COMERCIO_BOM: 1,
        Faixa.COMERCIO_ALGUM: 0,
        Faixa.COMERCIO_POUCO: -1,
        Faixa.COMERCIO_NADA: -1,
        Faixa.RENDA_MUITO_ALTA: 2,
        Faixa.RENDA_ALTA: 1,
        Faixa.RENDA_MEDIA: 0,
        Faixa.RENDA_BAIXA: -1,
        Faixa.RENDA_MUITO_BAIXA: -2,
        Faixa.VILA_DENTRO: -3,
        Faixa.VILA_ATE_100: -2,
        Faixa.VILA_ATE_300: -1,
        Faixa.VILA_LONGE: 0,
        Faixa.ENCHENTE_DENTRO: -1,
        Faixa.ENCHENTE_FORA: 0,
        Faixa.ENCHENTE_SEM_MAPA: 0,
        Faixa.SETOR_RURAL: -2,
        Faixa.SETOR_URBANO: 0,
        Faixa.CIDADE_DOIS_OU_MAIS: 2,
        Faixa.CIDADE_UM: 1,
        Faixa.CIDADE_NENHUM: 0,
    }
)
LIMITE_PADRAO = -2

# As faixas são nomeadas "<sinal>_<faixa>" (comercio_muito, vila_ate_100...).
SINAL_DA_FAIXA: Mapping[Faixa, Sinal] = MappingProxyType(
    {f: next(s for s in Sinal if f.value.startswith(f"{s.value}_")) for f in Faixa}
)

# Cortes das faixas: são medida, não gosto. Ficam fixos depois da calibração (spec 6.4).
COMERCIO_CORTES = (100, 30, 10, 1)
RENDA_CORTES = (Decimal("1.5"), Decimal("1.1"), Decimal("0.8"), Decimal("0.5"))
VILA_CORTES_M = (100, 300)
# Cidade procurada: pontos percentuais ao ano acima da taxa de crescimento do RS (2010-2022),
# parte dos domicílios de uso ocasional e renda média do município sobre a mediana dos municípios.
CRESCIMENTO_MINIMO_PP = Decimal("0.5")
USO_OCASIONAL_MINIMO_PCT = Decimal("20")
RENDA_CIDADE_MINIMA = Decimal("1.2")

ATRIBUICAO_MAPAS = (
    "Mapas: © colaboradores do OpenStreetMap (ODbL); IBGE, Censo 2022; IPH/UFRGS (CC BY 4.0); "
    "cópias do IPEA (geobr, censobr, padronizacao_cnefe) quando o IBGE não responde."
)

UFS_COM_MAPA = frozenset({"RS"})  # os mapas carregados (schema `mapas`) são só do RS

# Os cortes e os pontos padrão ainda não passaram pela calibração com lugares de referência
# (spec 6.6). Enquanto for falso, toda nota mostrada leva o aviso; a calibração troca, com teste.
NOTA_CALIBRADA = False
AVISO_NOTA_PROVISORIA = "Nota provisória, ainda não calibrada."


def _numero_curto(valor: Decimal) -> str:
    return f"{valor.normalize():f}".replace(".", ",")


def _rotulos_das_faixas() -> Mapping[Faixa, str]:
    muito, bom, algum, pouco = COMERCIO_CORTES
    r_muito_alta, r_alta, r_media, r_baixa = (_numero_curto(c) for c in RENDA_CORTES)
    perto, medio = VILA_CORTES_M
    return MappingProxyType(
        {
            Faixa.COMERCIO_MUITO: f"{muito} ou mais comércios a até 1 km",
            Faixa.COMERCIO_BOM: f"{bom} a {muito - 1} comércios",
            Faixa.COMERCIO_ALGUM: f"{algum} a {bom - 1} comércios",
            Faixa.COMERCIO_POUCO: f"{pouco} a {algum - 1} comércios",
            Faixa.COMERCIO_NADA: "nada no OSM",
            Faixa.RENDA_MUITO_ALTA: f"{r_muito_alta} ou mais da mediana da cidade",
            Faixa.RENDA_ALTA: f"{r_alta} a {r_muito_alta} da mediana",
            Faixa.RENDA_MEDIA: f"{r_media} a {r_alta} da mediana",
            Faixa.RENDA_BAIXA: f"{r_baixa} a {r_media} da mediana",
            Faixa.RENDA_MUITO_BAIXA: f"menos de {r_baixa} da mediana",
            Faixa.VILA_DENTRO: "dentro de vila",
            Faixa.VILA_ATE_100: f"vila a até {perto} m",
            Faixa.VILA_ATE_300: f"vila a até {medio} m",
            Faixa.VILA_LONGE: "vila mais longe",
            Faixa.ENCHENTE_DENTRO: "alagou em 2024",
            Faixa.ENCHENTE_FORA: "não alagou",
            Faixa.ENCHENTE_SEM_MAPA: "sem mapa de enchente",
            Faixa.SETOR_RURAL: "setor rural",
            Faixa.SETOR_URBANO: "setor urbano",
            Faixa.CIDADE_DOIS_OU_MAIS: "cumpre dois critérios ou mais",
            Faixa.CIDADE_UM: "cumpre um critério",
            Faixa.CIDADE_NENHUM: "nenhum critério",
        }
    )


# Rótulos para as Configurações: saem das constantes de corte, para a página não repetir número.
ROTULO_FAIXA: Mapping[Faixa, str] = _rotulos_das_faixas()
ROTULO_SINAL: Mapping[Sinal, str] = MappingProxyType(
    {
        Sinal.COMERCIO: "Comércio a pé",
        Sinal.RENDA: "Renda do setor",
        Sinal.VILA: "Vila",
        Sinal.ENCHENTE: "Enchente de 2024",
        Sinal.SETOR: "Setor do Censo",
        Sinal.CIDADE: "Cidade procurada",
    }
)


@dataclass(frozen=True)
class SinaisCidade:
    crescimento_vs_uf_pp: Decimal | None
    uso_ocasional_pct: Decimal | None
    renda_vs_mediana_uf: Decimal | None


@dataclass(frozen=True)
class SinaisLocalizacao:
    """Números medidos; `None` é "não verificado", nunca zero."""

    comercio: int | None
    renda_relativa: Decimal | None
    distancia_vila_m: int | None
    enchente: bool | None
    urbano: bool | None
    cidade: SinaisCidade | None


@dataclass(frozen=True)
class Medicao:
    precisao: PrecisaoEndereco
    ponto: Ponto | None
    sinais: SinaisLocalizacao | None
    # O endereço foi achado na cópia do IPEA, que guarda pontos de quadra e de setor pequeno
    # (precisão reduzida), e não no CNEFE do IBGE.
    enderecos_reserva: bool = False


@dataclass(frozen=True)
class ParametrosLocalizacao:
    limite: int = LIMITE_PADRAO
    pontos: Mapping[Faixa, int] = field(default_factory=lambda: PONTOS_PADRAO)


@dataclass(frozen=True)
class Parcela:
    sinal: Sinal
    faixa: Faixa | None
    pontos: int
    texto: str


@dataclass(frozen=True)
class AvaliacaoLocalizacao:
    precisao: PrecisaoEndereco
    nota: int | None
    parcelas: tuple[Parcela, ...]
    parcial: bool
    fraca: bool
    # A nota se cada sinal que falta caísse na pior faixa dele (nunca acima da nota). Diz se uma
    # nota parcial acima do limite ainda pode ficar fraca. `None` = igual à nota.
    pior_nota: int | None = None
    enderecos_reserva: bool = False
    # Onde o endereço foi achado (para o mapa); `None` sem endereço achado.
    ponto: Ponto | None = None


TEXTO_PRECISAO: Mapping[PrecisaoEndereco, str] = MappingProxyType(
    {
        PrecisaoEndereco.NUMERO: "Endereço achado pelo número.",
        PrecisaoEndereco.NUMERO_VIZINHO: "Endereço achado pelo número vizinho (aprox.).",
        PrecisaoEndereco.RUA: "Endereço achado só pela rua (aprox. pela rua).",
        PrecisaoEndereco.NAO_ACHADO: "Não verificado: endereço não achado no mapa.",
    }
)
TEXTO_ENDERECOS_IPEA = (
    "Endereços da cópia do IPEA (precisão reduzida): o ponto pode ser o da quadra, não o do número."
)


def texto_precisao(avaliacao: AvaliacaoLocalizacao) -> str:
    """Como o endereço foi achado, com o aviso quando ele veio da cópia do IPEA."""
    texto = TEXTO_PRECISAO[avaliacao.precisao]
    if avaliacao.enderecos_reserva and avaliacao.precisao is not PrecisaoEndereco.NAO_ACHADO:
        return f"{texto} {TEXTO_ENDERECOS_IPEA}"
    return texto


def _decimal_curto(valor: Decimal) -> str:
    arredondado = valor.quantize(Decimal("0.01"), ROUND_HALF_UP).normalize()
    return f"{arredondado:f}".replace(".", ",")


def _metros(valor: int) -> str:
    return f"{valor:,}".replace(",", ".")


def _faixa_comercio(comercio: int) -> tuple[Faixa, str]:
    muito, bom, algum, pouco = COMERCIO_CORTES
    if comercio == 0:
        return Faixa.COMERCIO_NADA, "Nada no OSM a até 1 km (OpenStreetMap)"
    nome = "comércio" if comercio == 1 else "comércios"
    texto = f"{_metros(comercio)} {nome} a até 1 km (OpenStreetMap)"
    if comercio >= muito:
        return Faixa.COMERCIO_MUITO, texto
    if comercio >= bom:
        return Faixa.COMERCIO_BOM, texto
    if comercio >= algum:
        return Faixa.COMERCIO_ALGUM, texto
    assert comercio >= pouco
    return Faixa.COMERCIO_POUCO, texto


def _faixa_renda(renda: Decimal) -> tuple[Faixa, str]:
    muito_alta, alta, media, baixa = RENDA_CORTES
    texto = f"Renda do setor: {_decimal_curto(renda)} da mediana da cidade (IBGE 2022)"
    if renda >= muito_alta:
        return Faixa.RENDA_MUITO_ALTA, texto
    if renda >= alta:
        return Faixa.RENDA_ALTA, texto
    if renda >= media:
        return Faixa.RENDA_MEDIA, texto
    if renda >= baixa:
        return Faixa.RENDA_BAIXA, texto
    return Faixa.RENDA_MUITO_BAIXA, texto


def _faixa_vila(distancia: int) -> tuple[Faixa, str]:
    perto, medio = VILA_CORTES_M
    if distancia <= 0:
        return Faixa.VILA_DENTRO, "Dentro de favela ou comunidade urbana (IBGE 2022)"
    if distancia <= perto:
        return Faixa.VILA_ATE_100, f"Vila a {_metros(distancia)} m (IBGE 2022)"
    if distancia <= medio:
        return Faixa.VILA_ATE_300, f"Vila a {_metros(distancia)} m (IBGE 2022)"
    return Faixa.VILA_LONGE, f"Vila mais próxima a {_metros(distancia)} m (IBGE 2022)"


def _faixa_cidade(cidade: SinaisCidade) -> tuple[Faixa, str] | None:
    criterios = [
        (cidade.crescimento_vs_uf_pp, CRESCIMENTO_MINIMO_PP, "população cresceu acima do RS"),
        (cidade.uso_ocasional_pct, USO_OCASIONAL_MINIMO_PCT, "muita casa de veraneio"),
        (cidade.renda_vs_mediana_uf, RENDA_CIDADE_MINIMA, "renda alta"),
    ]
    if all(valor is None for valor, _, _ in criterios):
        return None
    cumpridos = [nome for valor, corte, nome in criterios if valor is not None and valor >= corte]
    if not cumpridos:
        return Faixa.CIDADE_NENHUM, "Cidade sem sinal de procura (IBGE)"
    faixa = Faixa.CIDADE_DOIS_OU_MAIS if len(cumpridos) >= 2 else Faixa.CIDADE_UM
    return faixa, f"Cidade procurada: {', '.join(cumpridos)} (IBGE)"


_NAO_VERIFICADO: Mapping[Sinal, str] = MappingProxyType(
    {
        Sinal.COMERCIO: "Comércio a pé: não verificado (mapa não carregado)",
        Sinal.RENDA: "Renda do setor: não verificado (sem dado publicado)",
        Sinal.VILA: "Vila: não verificado (mapa não carregado)",
        Sinal.SETOR: "Setor do Censo: não verificado (mapa não carregado)",
        Sinal.CIDADE: "Cidade procurada: não verificado (dado não carregado)",
    }
)


def _faixas(sinais: SinaisLocalizacao) -> list[tuple[Sinal, tuple[Faixa, str] | None]]:
    if sinais.enchente is None:
        enchente = (Faixa.ENCHENTE_SEM_MAPA, "Sem mapa de enchente para esta cidade")
    elif sinais.enchente:
        enchente = (Faixa.ENCHENTE_DENTRO, "Alagou em maio de 2024 (IPH/UFRGS)")
    else:
        enchente = (Faixa.ENCHENTE_FORA, "Não alagou em maio de 2024 (IPH/UFRGS)")
    setor = None
    if sinais.urbano is not None:
        setor = (
            (Faixa.SETOR_URBANO, "Setor urbano (IBGE 2022)")
            if sinais.urbano
            else (Faixa.SETOR_RURAL, "Setor rural (IBGE 2022)")
        )
    return [
        (Sinal.COMERCIO, None if sinais.comercio is None else _faixa_comercio(sinais.comercio)),
        (
            Sinal.RENDA,
            None if sinais.renda_relativa is None else _faixa_renda(sinais.renda_relativa),
        ),
        (
            Sinal.VILA,
            None if sinais.distancia_vila_m is None else _faixa_vila(sinais.distancia_vila_m),
        ),
        (Sinal.ENCHENTE, enchente),
        (Sinal.SETOR, setor),
        (Sinal.CIDADE, None if sinais.cidade is None else _faixa_cidade(sinais.cidade)),
    ]


def avaliar_localizacao(
    medicao: Medicao, parametros: ParametrosLocalizacao | None = None
) -> AvaliacaoLocalizacao:
    """Nota = soma dos pontos das faixas. Sem endereço achado, não há nota."""
    parametros = parametros or ParametrosLocalizacao()
    if medicao.precisao is PrecisaoEndereco.NAO_ACHADO or medicao.sinais is None:
        return AvaliacaoLocalizacao(
            medicao.precisao, None, (), False, False, enderecos_reserva=medicao.enderecos_reserva
        )
    parcelas: list[Parcela] = []
    for sinal, resultado in _faixas(medicao.sinais):
        if resultado is None:
            parcelas.append(Parcela(sinal, None, 0, _NAO_VERIFICADO[sinal]))
        else:
            faixa, texto = resultado
            parcelas.append(Parcela(sinal, faixa, parametros.pontos[faixa], texto))
    nota = sum(p.pontos for p in parcelas)
    faltam = {p.sinal for p in parcelas if p.faixa is None}
    pior_nota = nota + sum(
        min(0, *(parametros.pontos[f] for f, s in SINAL_DA_FAIXA.items() if s is sinal))
        for sinal in faltam
    )
    return AvaliacaoLocalizacao(
        medicao.precisao,
        nota,
        tuple(parcelas),
        bool(faltam),
        nota <= parametros.limite,
        pior_nota,
        medicao.enderecos_reserva,
        medicao.ponto,
    )


def aviso_calibracao(avaliacao: AvaliacaoLocalizacao | None) -> str | None:
    """O aviso de nota provisória, quando há nota e a calibração ainda não foi feita."""
    if avaliacao is None or avaliacao.nota is None or NOTA_CALIBRADA:
        return None
    return AVISO_NOTA_PROVISORIA


class Opiniao(StrEnum):
    BOM = "bom"
    MEDIO = "medio"
    RUIM = "ruim"


def conferir_calibracao(
    lugares: Sequence[tuple[str, Opiniao, AvaliacaoLocalizacao]], limite: int = LIMITE_PADRAO
) -> list[str]:
    """Problemas da calibração (spec 6.6); lista vazia quer dizer que a nota separou bem.

    Pronto: todo `bom` tem nota maior que todo `ruim`, e nenhum `bom` fica na faixa fraca.
    """
    problemas = [f"{nome}: endereço não achado no mapa" for nome, _, a in lugares if a.nota is None]
    medidos = [(nome, opiniao, a.nota) for nome, opiniao, a in lugares if a.nota is not None]
    bons = [(nome, nota) for nome, opiniao, nota in medidos if opiniao is Opiniao.BOM]
    ruins = [(nome, nota) for nome, opiniao, nota in medidos if opiniao is Opiniao.RUIM]
    problemas += [f"{nome} (bom) ficou fraca: nota {nota}" for nome, nota in bons if nota <= limite]
    problemas += [
        f"{bom} (bom, nota {nota_bom}) não ficou acima de {ruim} (ruim, nota {nota_ruim})"
        for bom, nota_bom in bons
        for ruim, nota_ruim in ruins
        if nota_bom <= nota_ruim
    ]
    return problemas
