"""Uma rodada do ciclo diário: atualiza a lista e fecha o dia com o e-mail.

Da Caixa (`executar_rodada`), um estado por chamada. Da cópia no GitHub
(`executar_rodada_github`), todos de uma vez, sem acessar a Caixa; `baixar_lista_parada` é a
reserva que vai à Caixa quando a cópia para.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    ultima_coleta,
    ultima_coleta_ok,
    ultima_tentativa_download,
    ultima_versao,
    ultimo_download,
    ultimo_envio_ok,
)
from radar.core.ciclo import deve_enviar_email, dia_local, pendentes
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta, lista_parada
from radar.core.municipios import Municipios
from radar.core.notificacao import Notificador, RegistroEnvio
from radar.servicos.coleta import (
    RelatorioColeta,
    ResultadoEstado,
    coletar_estados,
    executar_coleta,
)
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
        estado = _baixar_da_caixa(
            fabrica, baixar, fila[0], municipios, dados_dir, relogio, intervalo_minimo
        )
        if estado.relatorio is not None and (
            estado.relatorio.registro.resultado is not ResultadoColeta.FALHA
        ):
            depois_da_coleta()
    faltam = tuple(_faltam(fabrica, ufs, relogio()))
    email, dispensado = _fechar_o_dia(fabrica, notificador, relogio(), link_radar, faltam, faltam)
    return ResultadoRodada(estado, faltam, email, email_dispensado=dispensado)


def _baixar_da_caixa(
    fabrica: sessionmaker[Session],
    baixar: Callable[[str], bytes],
    uf: str,
    municipios: Municipios,
    dados_dir: Path,
    relogio: Callable[[], datetime],
    intervalo_minimo: timedelta,
) -> ResultadoEstado:
    liberada = _liberada_em(fabrica, intervalo_minimo)
    if liberada is not None and liberada > relogio():
        # Um download por vez, com pausa: vale também para quem roda o ciclo à mão.
        return ResultadoEstado(uf, None, adiada_ate=liberada, adiada_por_download_recente=True)
    [estado] = coletar_estados(
        fabrica, baixar, [uf], municipios, dados_dir, relogio, intervalo_minimo, _sem_espera
    )
    return estado


def _fechar_o_dia(
    fabrica: sessionmaker[Session],
    notificador: Notificador,
    agora: datetime,
    link_radar: str | None,
    esperando: Sequence[str],
    ficaram_de_fora: Sequence[str],
) -> tuple[RegistroEnvio | None, bool]:
    """O e-mail do dia, se for hora, e se ele foi dispensado por não haver o que dizer."""
    with fabrica() as sessao:
        marco = ultimo_envio_ok(sessao, TIPO_DIARIO, notificador.canal)
    if not deve_enviar_email(esperando, marco.enviado_em if marco else None, agora):
        return None, False
    email = enviar_resumo_se_houver_algo(
        fabrica, notificador, agora, link_radar, ficaram_de_fora=ficaram_de_fora
    )
    return email, email is None


@dataclass(frozen=True)
class ResultadoRodadaGithub:
    relatorios: tuple[RelatorioColeta, ...]
    email: RegistroEnvio | None
    email_dispensado: bool


def _sem_lista_nova_hoje(
    fabrica: sessionmaker[Session], ufs: Sequence[str], agora: datetime
) -> list[str]:
    with fabrica() as sessao:
        versoes = {uf: ultima_versao(sessao, uf) for uf in ufs}
    return [
        uf
        for uf, versao in sorted(versoes.items())
        if versao is None or dia_local(versao.criada_em) != dia_local(agora)
    ]


def executar_rodada_github(
    fabrica: sessionmaker[Session],
    baixar: Callable[[str], bytes],
    ufs: list[str],
    municipios: Municipios,
    dados_dir: Path,
    relogio: Callable[[], datetime],
    notificador: Notificador,
    link_radar: str | None,
    depois_da_coleta: Callable[[], None],
    outra_fonte_mudou: bool = False,
) -> ResultadoRodadaGithub:
    """Lê da cópia os estados que ainda não têm lista nova hoje e, se for hora, manda o e-mail.

    Achar a lista de ontem não fecha o dia: a de hoje pode sair mais tarde. O e-mail espera a
    lista nova de todos ou a hora limite; "ficaram de fora" são só os que falharam hoje.
    Com `outra_fonte_mudou` (o Mega, lido antes), `depois_da_coleta` roda sem lista nova da Caixa.
    """
    relatorios = [
        executar_coleta(
            fabrica,
            lambda uf=uf: baixar(uf),  # type: ignore[misc]
            OrigemColeta.GITHUB,
            dados_dir,
            relogio(),
            timedelta(0),
            uf,
            municipios,
        )
        for uf in _sem_lista_nova_hoje(fabrica, ufs, relogio())
    ]
    if outra_fonte_mudou or any(
        r.registro.resultado is ResultadoColeta.NOVA_VERSAO for r in relatorios
    ):
        depois_da_coleta()
    email, dispensado = _fechar_o_dia(
        fabrica,
        notificador,
        relogio(),
        link_radar,
        _sem_lista_nova_hoje(fabrica, ufs, relogio()),
        _faltam(fabrica, ufs, relogio()),
    )
    return ResultadoRodadaGithub(tuple(relatorios), email, dispensado)


def baixar_lista_parada(
    fabrica: sessionmaker[Session],
    baixar: Callable[[str], bytes],
    ufs: Sequence[str],
    municipios: Municipios,
    dados_dir: Path,
    relogio: Callable[[], datetime],
    intervalo_minimo: timedelta,
) -> ResultadoEstado | None:
    """A reserva: baixa da Caixa um estado com a lista parada (ou sem lista); None se não há.

    Um estado por chamada e uma tentativa por estado por dia, para não insistir com a Caixa.
    """
    agora = relogio()
    with fabrica() as sessao:
        tentativas = {uf: ultima_tentativa_download(sessao, uf) for uf in ufs}
        versoes = {uf: ultima_versao(sessao, uf) for uf in ufs}
    paradas = [
        uf
        for uf, versao in versoes.items()
        if versao is None or lista_parada(versao.data_geracao, dia_local(agora))
    ]
    # A tentativa de hoje conta como feita, tenha dado certo ou não.
    fila = pendentes(paradas, tentativas, tentativas, agora)
    if not fila:
        return None
    return _baixar_da_caixa(
        fabrica, baixar, fila[0], municipios, dados_dir, relogio, intervalo_minimo
    )


def _sem_espera(pausa: timedelta) -> None:
    """Um estado só por rodada: `coletar_estados` nunca chega a pedir pausa."""
