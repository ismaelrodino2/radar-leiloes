"""Mede a localização de um endereço: acha o ponto no CNEFE e mede os sinais em volta."""

import hashlib
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import Connection
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_medicao, imoveis_ativos, medicoes_gravadas
from radar.adapters.mapas.consultas import (
    candidatos,
    enderecos_da_reserva,
    fontes_carregadas,
    medir,
    municipio_por_nome,
    versao_mapas,
)
from radar.core.geocodificacao import chave_cidade, chave_logradouro, escolher_ponto, ler_endereco
from radar.core.imovel import Imovel
from radar.core.localizacao import Medicao, Ponto, PrecisaoEndereco

NAO_ACHADO = Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)


def medir_endereco(
    conexao: Connection,
    uf: str,
    cidade: str,
    bairro: str,
    endereco: str,
    ponto: Ponto | None = None,
) -> Medicao:
    """Com `ponto` dado, o endereço não é procurado (vale como achado pelo número)."""
    municipio = municipio_por_nome(conexao, uf, cidade)
    if ponto is not None:
        return Medicao(PrecisaoEndereco.NUMERO, ponto, medir(conexao, ponto, municipio or ""))
    lido = ler_endereco(endereco)
    if municipio is None or lido is None:
        return NAO_ACHADO
    precisao, achado = escolher_ponto(
        lido.numero, bairro, candidatos(conexao, municipio, lido.logradouro)
    )
    if achado is None:
        return NAO_ACHADO
    return Medicao(
        precisao, achado, medir(conexao, achado, municipio), enderecos_da_reserva(conexao)
    )


# Sem estas, não há como achar o endereço nem a cidade: nada é medido.
FONTES_NECESSARIAS = ("enderecos", "municipios")
LOTE = 100


def hash_endereco(imovel: Imovel) -> str:
    chave = "|".join(
        [
            chave_cidade(imovel.cidade),
            chave_cidade(imovel.bairro),
            chave_logradouro(imovel.endereco),
        ]
    )
    return hashlib.sha256(chave.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class ResumoLocalizacao:
    medidos: int
    ja_medidos: int
    por_precisao: Mapping[PrecisaoEndereco, int] = field(default_factory=dict)
    faltam_fontes: tuple[str, ...] = ()


def localizar(
    fabrica: sessionmaker[Session], agora: datetime, todos: bool = False
) -> ResumoLocalizacao:
    """Mede os imóveis ativos cujo endereço ou versão dos mapas mudou (todos, com `todos`)."""
    with fabrica() as sessao:
        conexao = sessao.connection()
        faltam = tuple(f for f in FONTES_NECESSARIAS if f not in fontes_carregadas(conexao))
        versao = versao_mapas(conexao)
        if faltam or versao is None:
            return ResumoLocalizacao(0, 0, faltam_fontes=faltam or FONTES_NECESSARIAS)
        imoveis = imoveis_ativos(sessao)
        gravadas = medicoes_gravadas(sessao)
    pendentes = [
        (imovel, hash_)
        for imovel in imoveis.values()
        for hash_ in [hash_endereco(imovel)]
        if todos or gravadas.get(imovel.numero) != (hash_, versao)
    ]
    contagem: Counter[PrecisaoEndereco] = Counter()
    for inicio in range(0, len(pendentes), LOTE):
        with fabrica.begin() as sessao:
            conexao = sessao.connection()
            for imovel, hash_ in pendentes[inicio : inicio + LOTE]:
                medicao = medir_endereco(
                    conexao, imovel.uf, imovel.cidade, imovel.bairro, imovel.endereco
                )
                gravar_medicao(sessao, imovel.numero, medicao, hash_, versao, agora)
                contagem[medicao.precisao] += 1
    return ResumoLocalizacao(len(pendentes), len(imoveis) - len(pendentes), dict(contagem))
