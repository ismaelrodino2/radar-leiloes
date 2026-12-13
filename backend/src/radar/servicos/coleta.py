"""Uma coleta: obter o CSV, comparar com o banco, gravar e registrar a tentativa."""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_nova_versao,
    imoveis_ativos,
    numeros_fora_da_lista,
    registrar_coleta,
    ultima_tentativa_download,
    ultima_versao,
)
from radar.adapters.csv_caixa import CsvInvalido, ler_csv_caixa
from radar.adapters.download_caixa import ErroDownload
from radar.core.coleta import (
    OrigemColeta,
    RegistroColeta,
    ResultadoColeta,
    VersaoCsv,
    data_geracao_anterior,
    proximo_download_liberado,
)
from radar.core.historico import comparar_listas


class ColetaAdiada(Exception):
    """O último download foi há pouco; nada foi acessado nem gravado."""

    def __init__(self, liberada_em: datetime) -> None:
        super().__init__(f"Próximo download liberado em {liberada_em.isoformat()}")
        self.liberada_em = liberada_em


@dataclass(frozen=True)
class RelatorioColeta:
    registro: RegistroColeta
    ignoradas: int
    duplicados: int


def _erro_curto(erro: SQLAlchemyError) -> str:
    if isinstance(erro, DBAPIError):
        return f"{type(erro).__name__}: {erro.orig}"
    primeira = str(erro).splitlines()[0] if str(erro) else ""
    return f"{type(erro).__name__}: {primeira}"


def _gravar_copia(conteudo: bytes, destino: Path) -> None:
    temporario = destino.with_suffix(".csv.tmp")
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario.write_bytes(conteudo)
        temporario.replace(destino)
    except OSError:
        temporario.unlink(missing_ok=True)
        raise


def executar_coleta(
    fabrica: sessionmaker[Session],
    obter_csv: Callable[[], bytes],
    origem: OrigemColeta,
    dados_dir: Path,
    agora: datetime,
    intervalo_minimo: timedelta,
) -> RelatorioColeta:
    if origem == OrigemColeta.DOWNLOAD:
        with fabrica() as sessao:
            liberada_em = proximo_download_liberado(
                ultima_tentativa_download(sessao), agora, intervalo_minimo
            )
        if liberada_em is not None:
            raise ColetaAdiada(liberada_em)

    def encerrar(
        resultado: ResultadoColeta,
        *,
        status_http: int | None = None,
        hash_csv: str | None = None,
        erro: str | None = None,
        ignoradas: int = 0,
        duplicados: int = 0,
    ) -> RelatorioColeta:
        registro = RegistroColeta(
            iniciada_em=agora,
            origem=origem,
            resultado=resultado,
            status_http=status_http,
            hash_csv=hash_csv,
            erro=erro,
        )
        with fabrica.begin() as sessao:
            registrar_coleta(sessao, registro)
        return RelatorioColeta(registro, ignoradas, duplicados)

    status_ok = 200 if origem == OrigemColeta.DOWNLOAD else None
    try:
        conteudo = obter_csv()
    except ErroDownload as erro:
        return encerrar(ResultadoColeta.FALHA, status_http=erro.status_http, erro=str(erro))
    except OSError as erro:
        return encerrar(ResultadoColeta.FALHA, erro=str(erro))

    hash_csv = hashlib.sha256(conteudo).hexdigest()
    with fabrica() as sessao:
        anterior = ultima_versao(sessao)
    if anterior is not None and anterior.hash == hash_csv:
        return encerrar(ResultadoColeta.SEM_MUDANCA, status_http=status_ok, hash_csv=hash_csv)

    try:
        leitura = ler_csv_caixa(conteudo)
    except CsvInvalido as erro:
        return encerrar(
            ResultadoColeta.FALHA, status_http=status_ok, hash_csv=hash_csv, erro=str(erro)
        )
    if not leitura.imoveis:
        return encerrar(
            ResultadoColeta.FALHA,
            status_http=status_ok,
            hash_csv=hash_csv,
            erro="nenhum imóvel no CSV; nada foi alterado",
            ignoradas=leitura.ignoradas,
        )

    if anterior is not None and data_geracao_anterior(leitura.data_geracao, anterior.data_geracao):
        return encerrar(
            ResultadoColeta.FALHA,
            status_http=status_ok,
            hash_csv=hash_csv,
            erro=(
                f"CSV gerado em {leitura.data_geracao}, mais antigo que a última versão "
                f"({anterior.data_geracao}); nada foi alterado"
            ),
            ignoradas=leitura.ignoradas,
        )

    arquivo = f"caixa/versoes/{hash_csv}.csv"
    try:
        _gravar_copia(conteudo, dados_dir / arquivo)
    except OSError as erro:
        return encerrar(
            ResultadoColeta.FALHA,
            status_http=status_ok,
            hash_csv=hash_csv,
            erro=str(erro),
            ignoradas=leitura.ignoradas,
        )

    versao = VersaoCsv(
        hash=hash_csv, data_geracao=leitura.data_geracao, arquivo=arquivo, criada_em=agora
    )
    try:
        with fabrica.begin() as sessao:
            diferencas = comparar_listas(
                imoveis_ativos(sessao), numeros_fora_da_lista(sessao), leitura.imoveis
            )
            gravar_nova_versao(sessao, versao, diferencas)
            registro = RegistroColeta(
                iniciada_em=agora,
                origem=origem,
                resultado=ResultadoColeta.NOVA_VERSAO,
                status_http=status_ok,
                hash_csv=hash_csv,
                entraram=diferencas.entraram,
                sairam=len(diferencas.sairam),
                alterados=len(diferencas.alterados),
            )
            registrar_coleta(sessao, registro)
    except SQLAlchemyError as erro:
        try:
            return encerrar(
                ResultadoColeta.FALHA,
                status_http=status_ok,
                hash_csv=hash_csv,
                erro=_erro_curto(erro),
                ignoradas=leitura.ignoradas,
            )
        except SQLAlchemyError:
            raise erro from None
    return RelatorioColeta(registro, leitura.ignoradas, diferencas.duplicados)
