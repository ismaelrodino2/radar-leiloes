"""As regras de localização da etapa 1: `lugar_evitado` e `localizacao_fraca`.

Recebem o que já está no banco (a medição do imóvel e a lista de lugares que o usuário marcou
"nunca") e devolvem um `Achado` por regra. Na dúvida, o radar mostra: só uma nota fraca medida
por inteiro, com o endereço achado pelo número, dá `ACHOU` (spec da localização, seção 6.5).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from urllib.parse import quote

from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.edital import FUSO
from radar.core.geocodificacao import chave_cidade
from radar.core.imovel import Imovel
from radar.core.localizacao import (
    AvaliacaoLocalizacao,
    Medicao,
    ParametrosLocalizacao,
    PrecisaoEndereco,
)
from radar.core.regras import Regra

TEXTO_NAO_MEDIDO = "Localização ainda não medida."
_PRECISAS = frozenset({PrecisaoEndereco.NUMERO, PrecisaoEndereco.NUMERO_VIZINHO})


@dataclass(frozen=True)
class LugarEvitado:
    """Cidade (bairro `None`) ou bairro de uma cidade de uma UF que o usuário marcou "nunca"."""

    id: int
    uf: str
    cidade: str
    bairro: str | None
    criado_em: datetime


@dataclass(frozen=True)
class DadosLocalizacao:
    """O que a etapa 1 precisa para as regras de localização (medições por número do imóvel)."""

    medicoes: Mapping[str, Medicao]
    lugares_evitados: Sequence[LugarEvitado]
    parametros: ParametrosLocalizacao


def lugar_evitado_do_imovel(imovel: Imovel, lugares: Sequence[LugarEvitado]) -> LugarEvitado | None:
    """O lugar da lista que pega o imóvel; a cidade inteira vence o bairro."""
    cidade = chave_cidade(imovel.cidade)
    bairro = chave_cidade(imovel.bairro)
    da_cidade = [
        lugar for lugar in lugares if lugar.uf == imovel.uf and chave_cidade(lugar.cidade) == cidade
    ]
    for lugar in da_cidade:
        if lugar.bairro is None:
            return lugar
    for lugar in da_cidade:
        if lugar.bairro is not None and chave_cidade(lugar.bairro) == bairro:
            return lugar
    return None


def achado_lugar_evitado(imovel: Imovel, lugares: Sequence[LugarEvitado]) -> Achado:
    lugar = lugar_evitado_do_imovel(imovel, lugares)
    if lugar is None:
        return Achado(Regra.LUGAR_EVITADO, ResultadoRegra.PASSOU, Fonte.ANOTACAO)
    # No horário de Brasília, a mesma data que a página mostra.
    data = f"{lugar.criado_em.astimezone(FUSO):%d/%m/%Y}"
    nota = (
        f"cidade inteira, marcada em {data}"
        if lugar.bairro is None
        else f"bairro {lugar.bairro}, marcado em {data}"
    )
    return Achado(Regra.LUGAR_EVITADO, ResultadoRegra.ACHOU, Fonte.ANOTACAO, nota)


def achado_localizacao(avaliacao: AvaliacaoLocalizacao | None, limite: int) -> Achado:
    """`ACHOU` só com nota fraca, completa e pelo número; o resto fraco é "não verificado"."""

    def achado(resultado: ResultadoRegra, nota: str) -> Achado:
        return Achado(Regra.LOCALIZACAO_FRACA, resultado, Fonte.MAPAS, nota)

    if avaliacao is None:
        return achado(ResultadoRegra.NAO_VERIFICADO, "localização ainda não medida")
    if avaliacao.nota is None:
        return achado(ResultadoRegra.NAO_VERIFICADO, "endereço não achado no mapa")
    nota = avaliacao.nota
    if nota > limite:
        pior = avaliacao.pior_nota if avaliacao.pior_nota is not None else nota
        if pior <= limite:
            # Na dúvida, o radar mostra: nem passa nem reprova o que falta medir.
            return achado(
                ResultadoRegra.NAO_VERIFICADO,
                f"nota {nota}, parcial: pode ficar fraca com o sinal que falta",
            )
        sufixo = " (parcial)" if avaliacao.parcial else ""
        return achado(ResultadoRegra.PASSOU, f"nota {nota}{sufixo}")
    # Endereço da cópia do IPEA é aproximado (quadra ou setor): não reprova sozinho.
    if avaliacao.parcial or avaliacao.precisao not in _PRECISAS or avaliacao.enderecos_reserva:
        return achado(
            ResultadoRegra.NAO_VERIFICADO, f"localização fraca, medida aproximada: nota {nota}"
        )
    return achado(ResultadoRegra.ACHOU, f"nota {nota} (limite {limite})")


def link_google_maps(imovel: Imovel) -> str:
    """Só um link de busca: o radar não lê nada do Google (spec 6.7)."""
    consulta = f"{imovel.endereco}, {imovel.bairro}, {imovel.cidade}, {imovel.uf}"
    return f"https://www.google.com/maps/search/?api=1&query={quote(consulta, safe='')}"
