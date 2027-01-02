from collections.abc import Callable, Iterable, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.ambiente import Ambiente, AmbienteInvalido
from radar.adapters.banco.repositorio import (
    coletas_da_fonte,
    entraram_desde,
    horarios_das_visitas,
    lembretes_enviados,
    ler_configuracao,
    maior_id_do_historico,
    quedas_de_preco,
    registrar_envio,
    sairam_desde,
    ultima_coleta,
    ultima_coleta_ok,
    ultima_versao,
    ultimas_visitas,
    ultimo_envio_ok,
)
from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.adapters.notificacao.smtp import NotificadorSmtp
from radar.core.imovel import FonteImovel
from radar.core.notificacao import ErroEnvio, Mensagem, Notificador, RegistroEnvio
from radar.core.regras import Regra
from radar.core.resumo import (
    SaudeRadar,
    juntar_saude_do_mega,
    montar_resumo,
    red_flags_atuais,
    renderizar_resumo,
    renderizar_verificacao,
    saude_do_radar,
    ultima_rodada,
)
from radar.servicos.avaliacao import avaliar_com_estado

TIPO_DIARIO = "diario"
TIPO_VERIFICACAO = "verificacao"
JANELA_PRIMEIRO_ENVIO = timedelta(hours=24)
# Só visitas dessa janela contam como "a última verificação".
JANELA_VERIFICACAO = timedelta(days=7)


def criar_notificador(ambiente: Ambiente, dados_dir: Path) -> Notificador:
    if ambiente.notificador == "arquivo":
        return NotificadorArquivo(dados_dir / "emails")
    obrigatorias = {
        "RADAR_SMTP_HOST": ambiente.smtp_host,
        "RADAR_SMTP_USUARIO": ambiente.smtp_usuario,
        "RADAR_SMTP_SENHA": ambiente.smtp_senha,
        "RADAR_EMAIL_REMETENTE": ambiente.email_remetente,
        "RADAR_EMAIL_DESTINATARIO": ambiente.email_destinatario,
    }
    faltando = [nome for nome, valor in obrigatorias.items() if not valor]
    if faltando:
        raise AmbienteInvalido(
            "RADAR_NOTIFICADOR=smtp precisa de: " + ", ".join(faltando) + ". Veja o .env.example."
        )
    assert ambiente.smtp_host and ambiente.smtp_usuario and ambiente.smtp_senha
    assert ambiente.email_remetente and ambiente.email_destinatario
    return NotificadorSmtp(
        ambiente.smtp_host,
        ambiente.smtp_porta,
        ambiente.smtp_usuario,
        ambiente.smtp_senha,
        ambiente.email_remetente,
        ambiente.email_destinatario,
    )


def _um_por_numero[T](itens: Iterable[T], numero: Callable[[T], str]) -> list[T]:
    """Mantém só o primeiro de cada imóvel; as consultas vêm do mais novo para o mais antigo."""
    vistos: set[str] = set()
    unicos: list[T] = []
    for item in itens:
        chave = numero(item)
        if chave not in vistos:
            vistos.add(chave)
            unicos.append(item)
    return unicos


def saude_atual(sessao: Session, agora: datetime) -> SaudeRadar:
    """A saúde de cada estado escolhido; sem configuração, não há estado para olhar."""
    configuracao = ler_configuracao(sessao)
    ufs = sorted(configuracao.preferencias.estados) if configuracao is not None else []
    saude = saude_do_radar(
        {uf: (ultima_coleta(sessao, uf), ultima_coleta_ok(sessao, uf)) for uf in ufs},
        agora,
        {uf: versao.data_geracao for uf in ufs if (versao := ultima_versao(sessao, uf))},
    )
    return juntar_saude_do_mega(saude, coletas_da_fonte(sessao, FonteImovel.MEGA, 50), agora)


def _entregar(
    fabrica: sessionmaker[Session],
    notificador: Notificador,
    tipo: str,
    mensagem: Mensagem,
    agora: datetime,
    *,
    historico_ate: int | None = None,
    red_flags: frozenset[tuple[str, Regra]] | None = None,
    lembretes: frozenset[tuple[str, str]] = frozenset(),
) -> RegistroEnvio:
    canal = notificador.canal
    try:
        notificador.enviar(mensagem)
        ok, erro = True, None
    except ErroEnvio as falha:
        ok, erro = False, str(falha)
    registro = RegistroEnvio(
        tipo, agora, ok, mensagem.assunto, erro, canal, historico_ate, red_flags, lembretes
    )
    with fabrica.begin() as sessao:
        registrar_envio(sessao, registro)
    return registro


def enviar_resumo_diario(
    fabrica: sessionmaker[Session],
    notificador: Notificador,
    agora: datetime,
    link_radar: str | None,
    ficaram_de_fora: Sequence[str] = (),
) -> RegistroEnvio:
    """Manda o resumo do que mudou, mesmo que nada tenha mudado (o `radar email diario`)."""
    registro = _resumo_diario(fabrica, notificador, agora, link_radar, ficaram_de_fora, False)
    assert registro is not None  # sem `so_se_houver_algo`, sempre há envio
    return registro


def enviar_resumo_se_houver_algo(
    fabrica: sessionmaker[Session],
    notificador: Notificador,
    agora: datetime,
    link_radar: str | None,
    ficaram_de_fora: Sequence[str] = (),
) -> RegistroEnvio | None:
    """Como `enviar_resumo_diario`, mas o resumo vazio e sem aviso de saúde não é enviado.

    Nada é registrado nesse caso (devolve None): a novidade de hoje entra no próximo resumo,
    que parte do último envio. Aviso de saúde é coleta que falhou, atrasou ou estado que ficou
    de fora do ciclo.
    """
    return _resumo_diario(fabrica, notificador, agora, link_radar, ficaram_de_fora, True)


def _resumo_diario(
    fabrica: sessionmaker[Session],
    notificador: Notificador,
    agora: datetime,
    link_radar: str | None,
    ficaram_de_fora: Sequence[str],
    so_se_houver_algo: bool,
) -> RegistroEnvio | None:
    """Manda o que mudou desde o último diário que deu certo no mesmo canal.

    Sem esse envio, cobre as últimas 24 h. O histórico é lido pelos ids (o marco guarda o maior
    id lido), e as red flags novas são as de agora que o último envio não tinha. Com
    `ficaram_de_fora` (o ciclo diário fechou incompleto), a linha de saúde do topo os nomeia.
    Com `so_se_houver_algo`, o resumo vazio e sem aviso de saúde não é enviado nem registrado
    (devolve None): a novidade de hoje entra no próximo, que parte do último envio.
    """
    with fabrica() as sessao:
        # Lido antes de tudo: o que a coleta gravar depois fica para o próximo envio.
        ate_id = maior_id_do_historico(sessao)
        marco = ultimo_envio_ok(sessao, TIPO_DIARIO, notificador.canal)
        apos_id = marco.historico_ate if marco is not None else None
        if marco is not None and apos_id is not None:
            desde, desde_consulta = marco.enviado_em, None
        else:
            desde = desde_consulta = agora - JANELA_PRIMEIRO_ENVIO
        configuracao = ler_configuracao(sessao)
        avaliados = (
            avaliar_com_estado(sessao, configuracao, agora) if configuracao is not None else []
        )
        ligadas = configuracao.regras.ligadas if configuracao is not None else frozenset[Regra]()
        flags = red_flags_atuais(avaliados, ligadas)
        saude = saude_atual(sessao, agora)
        if ficaram_de_fora:
            nomes = ", ".join(sorted(ficaram_de_fora))
            resto = saude.texto.removeprefix("Atenção: ")
            saude = SaudeRadar(f"Atenção: não atualizaram hoje: {nomes}. {resto}", alerta=True)
        vistas = marco.red_flags if marco is not None and marco.red_flags is not None else None
        resumo = montar_resumo(
            avaliados,
            entraram_desde(sessao, desde_consulta, apos_id=apos_id, ate_id=ate_id),
            quedas_de_preco(sessao, desde_consulta, apos_id=apos_id, ate_id=ate_id),
            _um_por_numero(
                sairam_desde(sessao, desde_consulta, apos_id=apos_id, ate_id=ate_id),
                lambda r: r.imovel.numero,
            ),
            flags - vistas if vistas is not None else flags,
            saude,
            desde,
            ligadas=ligadas,
            agora=agora,
            ja_lembrados=lembretes_enviados(sessao, notificador.canal),
        )
    if so_se_houver_algo and resumo.vazio and not resumo.saude.alerta:
        return None
    return _entregar(
        fabrica,
        notificador,
        TIPO_DIARIO,
        renderizar_resumo(resumo, link_radar or None),
        agora,
        historico_ate=ate_id,
        red_flags=flags,
        lembretes=resumo.lembrados,
    )


def enviar_verificacao(
    fabrica: sessionmaker[Session],
    notificador: Notificador,
    agora: datetime,
    link_radar: str | None,
) -> RegistroEnvio:
    """Manda o resultado da última rodada de visitas (o play da extensão)."""
    with fabrica() as sessao:
        rodada = ultima_rodada(horarios_das_visitas(sessao, agora - JANELA_VERIFICACAO))
        configuracao = ler_configuracao(sessao)
        if rodada is None or configuracao is None:
            return RegistroEnvio(
                TIPO_VERIFICACAO, agora, False, "", "nenhuma verificação para enviar"
            )
        inicio, fim = rodada
        numeros = {n for n, quando in ultimas_visitas(sessao).items() if inicio <= quando <= fim}
        avaliados = avaliar_com_estado(sessao, configuracao, agora, numeros)
        mensagem = renderizar_verificacao(
            avaliados,
            link_radar or None,
            ligadas=configuracao.regras.ligadas,
            saude=saude_atual(sessao, agora),
        )
    return _entregar(fabrica, notificador, TIPO_VERIFICACAO, mensagem, agora)
