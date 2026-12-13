"""Mede a localização de um endereço: acha o ponto no CNEFE e mede os sinais em volta."""

from sqlalchemy import Connection

from radar.adapters.mapas.consultas import candidatos, medir, municipio_por_nome
from radar.core.geocodificacao import escolher_ponto, ler_endereco
from radar.core.localizacao import Medicao, Ponto, PrecisaoEndereco

NAO_ACHADO = Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)


def medir_endereco(
    conexao: Connection, cidade: str, bairro: str, endereco: str, ponto: Ponto | None = None
) -> Medicao:
    """Com `ponto` dado, o endereço não é procurado (vale como achado pelo número)."""
    municipio = municipio_por_nome(conexao, cidade)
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
    return Medicao(precisao, achado, medir(conexao, achado, municipio))
