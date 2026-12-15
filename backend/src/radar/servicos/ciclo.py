"""Uma rodada do ciclo diário: baixa um estado por chamada e fecha o dia com o e-mail."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    ultima_coleta,
    ultima_coleta_ok,
    ultimo_download,
    ultimo_envio_ok,
)
from radar.core.ciclo import deve_enviar_email, pendentes
from radar.core.coleta import RegistroColeta, ResultadoColeta
from radar.core.municipios import Municipios
from radar.core.notificacao import Notificador, RegistroEnvio
from radar.servicos.coleta import ResultadoEstado, coletar_estados
from radar.servicos.email import TIPO_DIARIO, enviar_resumo_se_houver_algo


@dataclass(frozen=True)
class ResultadoRodada:
    estado: ResultadoEstado | None  # None: nada a baixar nesta rodada
    pendentes_depois: tuple[str, ...]
    email: RegistroEnvio | None  # None: não era hora de mandar, ou não havia o que dizer
    email_dispensado: bool = False  # era hora, mas nada mudou e não há aviso: não se manda


def _faltam(fabrica: sessionmaker[Session], ufs: list[str], agora: datetime) -> list[str]:
    with fabrica() as sessao:
        ok = {uf: _quando(ultima_coleta_ok(sessao, uf)) for uf in ufs}
        tentativa = {uf: _quando(ultima_coleta(sessao, uf)) for uf in ufs}
    return pendentes(ufs, ok, tentativa, agora)


def _liberada_em(fabrica: sessionmaker[Session], intervalo: timedelta) -> datetime | None:
    with fabrica() as sessao:
        ultimo = ultimo_download(sessao)
    return ultimo + intervalo if ultimo is not None else None


def _quando(registro: RegistroColeta | None) -> datetime | None:
    return registro.iniciada_em if registro is not None else None


def executar_rodada(
    fabrica: sessionmaker[Session],
    baixar: Callable[[str], bytes],
    ufs: list[str],
    municipios: Municipios,
    dados_dir: Path,
    relogio: Callable[[], datetime],
    intervalo_minimo: timedelta,
    notificador: Notificador,
    link_radar: str | None,
    depois_da_coleta: Callable[[], None],
) -> ResultadoRodada:
    """Baixa o estado que está na vez; se o dia fechou (ou passou da hora), manda o e-mail.

    `depois_da_coleta` roda só depois de uma coleta que não falhou (localização e matrículas),
    antes do e-mail, para o resumo já sair com elas.
    """
    fila = _faltam(fabrica, ufs, relogio())
    estado: ResultadoEstado | None = None
    if fila:
        liberada = _liberada_em(fabrica, intervalo_minimo)
        if liberada is not None and liberada > relogio():
            # Um download por vez, com pausa: vale também para quem roda o ciclo à mão.
            estado = ResultadoEstado(
                fila[0], None, adiada_ate=liberada, adiada_por_download_recente=True
            )
        else:
            [estado] = coletar_estados(
                fabrica,
                baixar,
                [fila[0]],
                municipios,
                dados_dir,
                relogio,
                intervalo_minimo,
                _sem_espera,
            )
            if estado.relatorio is not None and (
                estado.relatorio.registro.resultado is not ResultadoColeta.FALHA
            ):
                depois_da_coleta()
    faltam = tuple(_faltam(fabrica, ufs, relogio()))
    with fabrica() as sessao:
        marco = ultimo_envio_ok(sessao, TIPO_DIARIO, notificador.canal)
    email: RegistroEnvio | None = None
    era_hora = deve_enviar_email(faltam, marco.enviado_em if marco else None, relogio())
    if era_hora:
        email = enviar_resumo_se_houver_algo(
            fabrica,
            notificador,
            relogio(),
            link_radar,
            ficaram_de_fora=faltam,
        )
    return ResultadoRodada(estado, faltam, email, email_dispensado=era_hora and email is None)


def _sem_espera(pausa: timedelta) -> None:
    """Um estado só por rodada: `coletar_estados` nunca chega a pedir pausa."""
