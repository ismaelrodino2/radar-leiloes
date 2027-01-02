import csv
import os
import secrets
import time
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from functools import wraps
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.ambiente import Ambiente, AmbienteInvalido, carregar_ambiente
from radar.adapters.banco.conexao import criar_engine, criar_fabrica
from radar.adapters.banco.repositorio import (
    analises_do_imovel,
    contar_downloads,
    contar_visitas_ok,
    gravar_configuracao,
    historico_do_imovel,
    imoveis_ativos,
    imovel_existe,
    ler_configuracao,
    listar_visitas,
    texto_da_visita,
    ultima_versao,
    ultimas_coletas,
    ultimo_documento,
    ultimos_envios,
)
from radar.adapters.banco.trava import TRAVA_COLETA, trava
from radar.adapters.configuracao import (
    ConfiguracaoInvalida,
    carregar_configuracao,
    carregar_localizacao,
)
from radar.adapters.csv_caixa import CsvInvalido, ler_csv_caixa
from radar.adapters.download_caixa import baixar_csv_caixa, criar_cliente, url_csv
from radar.adapters.lista_github import baixar_lista_github
from radar.adapters.municipios import MunicipiosAusentes, carregar_municipios
from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.adapters.ocr import OcrFalhou, OcrTesseract, dividir_comando
from radar.adapters.rotulos import RotulosInvalidos, carregar_precos, carregar_rotulos
from radar.cli.backup import backup_comando
from radar.cli.formato import (
    ROTULO_RESULTADO,
    formatar_horario,
    formatar_percentual,
    formatar_reais,
)
from radar.cli.leitor import leitor_comando
from radar.cli.mapas import (
    LIMITE_CONSULTAS_COLETA,
    PRAZO_LOCALIZACAO_COLETA,
    localizar_com_geocodificador,
    localizar_comando,
    mapas_app,
    texto_resumo_localizacao,
)
from radar.cli.mega import mega_falhou, mega_mudou, rodar_mega
from radar.cli.registro_publico import (
    linha_da_localizacao,
    linha_do_email,
    linha_publica_do_mega,
    linhas_da_coleta,
    linhas_do_mega,
)
from radar.core.achados import Informativo
from radar.core.achados_ia import (
    data_certidao_conferida,
    problema_do_edital,
    problema_do_onus,
    texto_conferido,
    trecho_confere,
)
from radar.core.analise import (
    AnaliseEdital,
    AnaliseFalhou,
    AnaliseMatricula,
    RegistroAnalise,
    TipoOnus,
)
from radar.core.anotacoes import Ocupacao
from radar.core.avaliacao_ia import ErroPreco, MetricasModelo
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta, foi_bloqueio
from radar.core.configuracao import Configuracao
from radar.core.diagnostico import diagnosticar, explicar
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from radar.core.edital import FUSO, DadosEdital
from radar.core.estado import EstadoImovel
from radar.core.funil import MotivoReprovacao, ResultadoEtapa1, alertas, aplicar_etapa1
from radar.core.imovel import FonteImovel, Modalidade
from radar.core.localizacao import PONTOS_PADRAO, ParametrosLocalizacao
from radar.core.municipios import Municipios
from radar.core.notificacao import ErroEnvio, Mensagem, Notificador, RegistroEnvio
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras, Perfil, Regra, aplicar_perfil
from radar.core.textos import (
    FICA_COM_VOCE,
    LEGENDA_VERIFICADO,
    LEMBRETE_CARTORIO,
    MENSAGEM_BANCO,
    NAO_VERIFICADO,
    ROTULO_ANTIGA_TABELA,
    ROTULO_DADOS_MUDARAM,
    ROTULO_ESTADO_TABELA,
)
from radar.servicos.analise import analisar_pendentes
from radar.servicos.avaliacao import ImovelAvaliado, avaliar_com_estado, documentos_que_valem
from radar.servicos.avaliacao_ia import avaliar
from radar.servicos.ciclo import (
    baixar_lista_parada,
    executar_rodada,
    executar_rodada_github,
)
from radar.servicos.coleta import (
    RelatorioColeta,
    ResultadoEstado,
    coletar_estados,
    executar_coleta,
)
from radar.servicos.documentos import ResumoDocumentos, baixar_matriculas_pendentes
from radar.servicos.email import criar_notificador, enviar_resumo_diario
from radar.servicos.mega import LeituraAdiada
from radar.servicos.verificacao import reprocessar_visitas

RAIZ_BACKEND = Path(__file__).resolve().parents[3]
CONFIG_PADRAO = RAIZ_BACKEND / "preferencias.toml"
DADOS_PADRAO = RAIZ_BACKEND.parent / "dados"
PRECOS_PADRAO = RAIZ_BACKEND / "precos_modelos.toml"

# Regras da etapa 2: ligar ou desligar só muda o estado de quem tem essas fontes.
NOTA_DAS_REGRAS_DA_ETAPA_2 = {
    Regra.GRAVAME: "só nos visitados ou com a matrícula lida por IA",
    Regra.CONDOMINIO_TRIBUTOS: "só nos imóveis visitados",
    Regra.OCUPADO: "só pelas suas anotações ou pelo edital lido por IA",
}

app = typer.Typer(no_args_is_help=True)
app.add_typer(mapas_app, name="mapas")
app.command("localizar")(localizar_comando)
app.command("backup")(backup_comando)
app.command("leitor")(leitor_comando)


@app.callback()
def principal() -> None:
    """Radar de imóveis da Caixa (RS)."""


def _falhar(mensagem: str) -> typer.Exit:
    typer.echo(f"Erro: {mensagem}", err=True)
    return typer.Exit(code=1)


# Um rótulo para cada informativo (um teste confere que nenhum fica de fora).
ROTULO_INFORMATIVO = {
    Informativo.DISPUTA: "disputa",
    Informativo.AREA_PEQUENA: "área < {area} m²",
    Informativo.VAGA_NAO_INFORMADA: "vaga?",
    Informativo.LEILAO_ENCERRADO: "encerrado?",
    Informativo.ALIENACAO_FIDUCIARIA: "alienação fiduciária",
    Informativo.SEM_VALOR_ALVO: "preço pode subir",
    Informativo.VENDA_CONDICIONAL: "venda condicional",
    Informativo.ACAO_JUDICIAL: "ação judicial",
    Informativo.CREDITO_EM_RISCO: "crédito em risco",
}


def _rotulo_informativo(informativo: Informativo, area_minima_m2: Decimal) -> str:
    return ROTULO_INFORMATIVO[informativo].format(area=_numero(area_minima_m2))


def _texto_estado(avaliado: ImovelAvaliado, regras: ConfiguracaoRegras) -> str:
    texto = ROTULO_ESTADO_TABELA[avaliado.estado]
    if avaliado.estado is EstadoImovel.RED_FLAG:
        motivos = ", ".join(a.regra.value for a in avaliado.red_flags(regras.ligadas))
        if motivos:
            texto += f": {motivos}"
    if avaliado.verificacao_antiga:
        texto += f" ({ROTULO_ANTIGA_TABELA})"
    if avaliado.dados_mudaram:
        texto += f" ({ROTULO_DADOS_MUDARAM})"
    return texto


def _montar_tabela(
    aprovados: list[ResultadoEtapa1],
    data_geracao: str,
    regras: ConfiguracaoRegras,
    avaliados: dict[str, ImovelAvaliado] | None = None,
) -> Table:
    ligadas = regras.ligadas
    # A 120 colunas o Rich zera as últimas colunas se nada o impede: o Estado tem largura fixa e
    # as demais dobram o texto (`fold`) em vez de cortar com reticências.
    tabela = Table(
        title=f"Imóveis que cabem no caixa (lista gerada em {data_geracao})",
        box=None,
        pad_edge=False,
        padding=(0, 1, 0, 0),
        header_style="bold",
    )
    tabela.add_column("Nº", no_wrap=True, min_width=13)
    tabela.add_column("Local", min_width=12, overflow="fold")
    tabela.add_column("Venda", min_width=6, overflow="fold")
    tabela.add_column("Preço", justify="right", min_width=13, overflow="fold")
    tabela.add_column("Desc.", justify="right", no_wrap=True)
    tabela.add_column("Caixa", justify="right", min_width=12, overflow="fold")
    tabela.add_column("Sobra", justify="right", min_width=12, overflow="fold")
    if avaliados is not None:
        tabela.add_column("Estado", width=14, overflow="fold")
    tabela.add_column("Alertas", width=12, overflow="fold")
    tabela.add_column("Info", min_width=8, overflow="fold")
    for r in sorted(aprovados, key=lambda r: r.caixa.total):
        im = r.imovel
        preco = formatar_reais(im.preco)
        if im.rotulo_preco != "preço":
            preco += f" ({im.rotulo_preco})"
        sobra = formatar_reais(r.sobra)
        if r.so_pela_folga:
            sobra = f"[red]{sobra} (cabe só pela folga)[/red]"
        # Com o banco, os alertas juntam etapa 1, visita e anotações; com --arquivo, só a etapa 1.
        if avaliados is not None:
            lista_alertas = avaliados[im.numero].alertas(ligadas)
        else:
            lista_alertas = alertas(r, ligadas)
        texto_alertas = ", ".join(a.value for a in lista_alertas)
        tabela.add_row(
            f"[link={im.link}]{escape(im.numero)}[/link]",
            f"{escape(im.cidade)} – {escape(im.uf)}\n{escape(im.bairro)}",
            escape(im.modalidade.value),
            preco,
            formatar_percentual(im.desconto),
            formatar_reais(r.caixa.total),
            sobra,
            *(
                [escape(_texto_estado(avaliados[im.numero], regras))]
                if avaliados is not None
                else []
            ),
            f"[red]{escape(texto_alertas)}[/red]" if texto_alertas else "",
            escape(
                "; ".join(_rotulo_informativo(i, regras.area_minima_m2) for i in r.informativos)
            ),
        )
    return tabela


AVISO_DESCONTO = "Desconto sobre a avaliação do banco; confira o valor de mercado."
AVISO_ESTUDO = "Estudo e triagem, não assessoria jurídica nem financeira."


def _abrir_banco() -> sessionmaker[Session]:
    return criar_fabrica(criar_engine(carregar_ambiente().database_url))


OUTRA_RODADA = "Outra rodada está em andamento; nada foi feito."


def _uma_rodada_por_vez[**P](comando: Callable[P, None]) -> Callable[P, None]:
    """O PC e o GitHub nunca coletam ao mesmo tempo; quem chega depois sai com 0."""

    @wraps(comando)
    def com_trava(*args: P.args, **kwargs: P.kwargs) -> None:
        prefixo = formatar_horario(_agora())
        with _erros_de_banco(prefixo):
            ambiente = carregar_ambiente()
            engine = criar_engine(ambiente.database_url)
            try:
                with trava(criar_fabrica(engine), TRAVA_COLETA) as livre:
                    if not livre:
                        typer.echo(f"{prefixo} · {OUTRA_RODADA}")
                        return
                    comando(*args, **kwargs)
            except (typer.Exit, SQLAlchemyError, AmbienteInvalido):
                raise
            except Exception as erro:
                if not ambiente.registro_publico:
                    raise
                # O traceback e a mensagem poderiam trazer dados do usuário.
                typer.echo(f"{prefixo} · erro inesperado ({type(erro).__name__})", err=True)
                raise typer.Exit(code=1) from None
            finally:
                engine.dispose()

    return com_trava


@contextmanager
def _erros_de_banco(prefixo: str | None = None) -> Iterator[None]:
    """Traduz erros de ambiente e de banco; com `prefixo`, a linha de erro começa com ele."""

    def falhar(mensagem: str) -> typer.Exit:
        if prefixo is None:
            return _falhar(mensagem)
        typer.echo(f"{prefixo} · erro: {mensagem}", err=True)
        return typer.Exit(code=1)

    try:
        yield
    except AmbienteInvalido as erro:
        raise falhar(str(erro)) from erro
    except SQLAlchemyError as erro:
        raise falhar(MENSAGEM_BANCO) from erro


def _esperar(pausa: timedelta) -> None:
    time.sleep(pausa.total_seconds())


def _hora_local(momento: datetime) -> str:
    return momento.astimezone().strftime("%H:%M")


def _imprimir_relatorio(relatorio: RelatorioColeta, prefixo: str, console: Console) -> None:
    registro = relatorio.registro
    rotulo = ROTULO_RESULTADO[registro.resultado]
    quem = f"{prefixo} · {registro.uf} · " if registro.uf else f"{prefixo} · "
    if registro.resultado == ResultadoColeta.NOVA_VERSAO:
        console.print(
            f"{quem}{rotulo} · {registro.entraram} entraram, "
            f"{registro.sairam} saíram, {registro.alterados} mudaram"
        )
    elif registro.resultado == ResultadoColeta.SEM_MUDANCA:
        motivo = (
            "a cópia no GitHub não tem lista mais nova"
            if registro.origem == OrigemColeta.GITHUB
            else "mesmo arquivo da última coleta"
        )
        console.print(f"{quem}{rotulo} ({motivo})")
    else:
        console.print(f"{quem}{rotulo}: {escape(registro.erro or 'erro desconhecido')}")
    if relatorio.ignoradas:
        console.print(f"{relatorio.ignoradas} linhas do CSV ignoradas (formato inesperado).")
    if relatorio.duplicados:
        console.print(
            f"{relatorio.duplicados} números de imóvel repetidos no CSV; ficou a primeira linha."
        )
    if relatorio.cidades_sem_par:
        console.print(
            f"{sum(relatorio.cidades_sem_par.values())} imóveis de {registro.uf} "
            "com cidade fora da lista do IBGE: "
            + escape(", ".join(f"{n} ({q})" for n, q in sorted(relatorio.cidades_sem_par.items())))
            + "."
        )


def _imprimir_estado(
    resultado: ResultadoEstado,
    bloqueio: RegistroColeta | None,
    intervalo: timedelta,
    prefixo: str,
    console: Console,
) -> None:
    uf = resultado.uf
    if resultado.relatorio is not None:
        _imprimir_relatorio(resultado.relatorio, prefixo, console)
    elif resultado.adiada_ate is not None:
        quando = _hora_local(resultado.adiada_ate)
        minutos = int(intervalo.total_seconds() // 60)
        if resultado.adiada_por_bloqueio:
            motivo = "a Caixa bloqueou um download há pouco"
        elif resultado.adiada_por_download_recente:
            motivo = f"o último download (de outro estado) foi há menos de {minutos} min"
        else:
            motivo = f"o último download de {uf} foi há menos de {minutos} min"
        console.print(f"{prefixo} · {uf} · adiado: {motivo}; tente depois das {quando}.")
    elif bloqueio is not None:
        quando = _hora_local(bloqueio.iniciada_em + intervalo)
        console.print(
            f"{prefixo} · {uf} · pulado: a Caixa bloqueou o download de {bloqueio.uf}; "
            f"tente depois das {quando}."
        )


OPCAO_DADOS_DIR = typer.Option(
    help="Pasta dos dados (o .eml vai para <pasta>/emails). Padrão: RADAR_DADOS_DIR ou dados/."
)


def _agora() -> datetime:
    """O relógio do ciclo diário (os testes o trocam: a hora decide se o e-mail sai)."""
    return datetime.now(UTC)


def _criar_baixador(dados_dir: Path) -> Callable[[str], bytes]:
    """O download do CSV da Caixa de um estado, guardando a cópia em `<dados>/caixa/`."""

    def baixar(uf: str) -> bytes:
        with criar_cliente() as cliente:
            destino = baixar_csv_caixa(
                cliente, dados_dir / "caixa" / f"Lista_imoveis_{uf}.csv", url_csv(uf)
            )
        return destino.read_bytes()

    return baixar


def _coletar_do_mega(dados_dir: Path) -> None:
    agora = _agora()
    console = Console(soft_wrap=True)
    prefixo = formatar_horario(agora)
    with _erros_de_banco(prefixo):
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            configuracao = _exigir_configuracao(sessao)
        try:
            relatorio = rodar_mega(fabrica, configuracao, agora)
        except LeituraAdiada as adiada:
            console.print(f"{prefixo} · Mega · {adiada}")
            return
        for linha in linhas_do_mega(relatorio):
            console.print(f"{prefixo} · {linha}")
        falhou = mega_falhou(relatorio)
        if mega_mudou(relatorio):
            _localizar_depois_da_coleta(fabrica, agora, console)
        if not falhou:
            _baixar_matriculas(fabrica, dados_dir, agora, 20, console, True, FonteImovel.MEGA)
    if falhou:
        raise typer.Exit(code=1)


@app.command()
@_uma_rodada_por_vez
def coletar(
    arquivo: Annotated[
        Path | None, typer.Option(help="CSV já salvo; com ele, não acessa a rede.")
    ] = None,
    dados_dir: Annotated[Path, typer.Option(help="Pasta dos dados coletados.")] = DADOS_PADRAO,
    fonte: Annotated[
        FonteImovel, typer.Option(help="De onde ler: a lista da Caixa ou os lotes do Mega.")
    ] = FonteImovel.CAIXA,
) -> None:
    """Lê a lista de cada estado escolhido, grava as versões novas e o histórico."""
    if fonte is FonteImovel.MEGA:
        if arquivo is not None:
            raise _falhar("--arquivo só vale para a Caixa, não com --fonte mega.")
        _coletar_do_mega(dados_dir)
        return
    agora = datetime.now(UTC)
    console = Console(soft_wrap=True)
    prefixo = formatar_horario(agora)

    with _erros_de_banco(prefixo):
        ambiente = carregar_ambiente()
        fabrica = criar_fabrica(criar_engine(ambiente.database_url))
        intervalo = timedelta(minutes=ambiente.intervalo_minimo_minutos)
        municipios = _carregar_lista_municipios()
        resultados: list[ResultadoEstado] = []
        if arquivo is not None:
            relatorio = executar_coleta(
                fabrica,
                arquivo.read_bytes,
                OrigemColeta.ARQUIVO,
                dados_dir,
                agora,
                intervalo,
                None,
                municipios,
            )
            resultados.append(ResultadoEstado(relatorio.registro.uf or "", relatorio))
        else:
            with fabrica() as sessao:
                configuracao = ler_configuracao(sessao)
            ufs = list(configuracao.preferencias.estados) if configuracao else []
            if not ufs:
                console.print(
                    f"{prefixo} · Nenhum estado escolhido: rode `radar configurar` antes."
                )
                raise typer.Exit(code=1)

            resultados = coletar_estados(
                fabrica,
                _criar_baixador(dados_dir),
                ufs,
                municipios,
                dados_dir,
                lambda: datetime.now(UTC),
                intervalo,
                _esperar,
            )

    bloqueio = next(
        (
            r.relatorio.registro
            for r in resultados
            if r.relatorio is not None and foi_bloqueio(r.relatorio.registro)
        ),
        None,
    )
    for resultado in resultados:
        _imprimir_estado(resultado, bloqueio, intervalo, prefixo, console)
    relatorios = [r.relatorio for r in resultados if r.relatorio is not None]
    houve_sucesso = any(r.registro.resultado != ResultadoColeta.FALHA for r in relatorios)
    deu_problema = any(r.registro.resultado == ResultadoColeta.FALHA for r in relatorios) or any(
        r.pulado_por_bloqueio for r in resultados
    )
    if houve_sucesso:
        _localizar_depois_da_coleta(fabrica, agora, console)
        if arquivo is not None:
            console.print(
                "Com --arquivo não acesso a rede: rode `radar matriculas` "
                "para baixar as matrículas."
            )
        else:
            with _erros_de_banco(prefixo):
                _baixar_matriculas(
                    fabrica, dados_dir, agora, 20, console, depois_de_baixar_o_csv=True
                )
    if deu_problema:
        raise typer.Exit(code=1)


@dataclass(frozen=True)
class MegaNoCiclo:
    mudou: bool = False
    falhou: bool = False


def _mega_no_ciclo(
    fabrica: sessionmaker[Session],
    configuracao: Configuracao,
    agora: datetime,
    publico: bool,
    prefixo: str,
    console: Console,
) -> MegaNoCiclo:
    """Lê o Mega, uma vez por dia. Nada daqui impede a lista da Caixa nem o e-mail."""
    try:
        relatorio = rodar_mega(fabrica, configuracao, agora, uma_vez_por_dia=True)
    except LeituraAdiada:
        return MegaNoCiclo()
    except SQLAlchemyError:
        raise  # o banco fora do ar para a rodada toda, com a mensagem certa
    except Exception as erro:
        # A mensagem poderia trazer o que é do usuário, e o registro pode ser público.
        console.print(f"{prefixo} · Mega · erro inesperado ({type(erro).__name__})")
        return MegaNoCiclo(falhou=True)
    linhas = [linha_publica_do_mega(relatorio)] if publico else linhas_do_mega(relatorio)
    for linha in linhas:
        console.print(f"{prefixo} · {linha}")
    return MegaNoCiclo(mega_mudou(relatorio), mega_falhou(relatorio))


@app.command()
@_uma_rodada_por_vez
def ciclo(
    dados_dir: Annotated[Path | None, OPCAO_DADOS_DIR] = None,
) -> None:
    """Uma rodada do ciclo diário: atualiza a lista e, fechado o dia, manda o e-mail.

    Com RADAR_FONTE_LISTA=github, lê todos os estados da cópia pública e não acessa a Caixa.
    """
    agora = _agora()
    console = Console(soft_wrap=True)
    prefixo = formatar_horario(agora)
    with _erros_de_banco(prefixo):
        ambiente = carregar_ambiente()
        publico = ambiente.registro_publico
        if publico and ambiente.fonte_lista != "github":
            raise AmbienteInvalido("RADAR_REGISTRO_PUBLICO só vale com RADAR_FONTE_LISTA=github.")
        pasta = _pasta_de_dados(dados_dir, ambiente)
        notificador = criar_notificador(ambiente, pasta)
        fabrica = criar_fabrica(criar_engine(ambiente.database_url))
        intervalo = timedelta(minutes=ambiente.intervalo_minimo_minutos)
        with fabrica() as sessao:
            configuracao = ler_configuracao(sessao)
        ufs = sorted(configuracao.preferencias.estados) if configuracao else []
        if not ufs:
            console.print(f"{prefixo} · Nenhum estado escolhido: rode `radar configurar` antes.")
            raise typer.Exit(code=1)

        assert configuracao is not None  # há estados escolhidos
        mega = (
            _mega_no_ciclo(fabrica, configuracao, agora, publico, prefixo, console)
            if ambiente.fonte_mega
            else MegaNoCiclo()
        )
        if ambiente.fonte_lista == "github":
            rodada_github = executar_rodada_github(
                fabrica,
                _baixar_do_github,
                ufs,
                _carregar_lista_municipios(),
                pasta,
                _agora,
                notificador,
                ambiente.link_radar or None,
                lambda: _localizar_depois_da_coleta(fabrica, agora, console),
                outra_fonte_mudou=mega.mudou,
            )
            for relatorio_github in rodada_github.relatorios:
                if publico:
                    for linha in linhas_da_coleta(relatorio_github):
                        console.print(f"{prefixo} · {linha}")
                else:
                    _imprimir_relatorio(relatorio_github, prefixo, console)
            if rodada_github.email_dispensado:
                console.print(f"{prefixo} · {SEM_EMAIL_HOJE}")
            elif not rodada_github.relatorios and rodada_github.email is None:
                console.print(f"{prefixo} · Nada a fazer: todos os estados já têm lista nova hoje.")
            falhou = any(
                r.registro.resultado == ResultadoColeta.FALHA for r in rodada_github.relatorios
            )
            email = rodada_github.email
            if publico and email is not None:
                console.print(f"{prefixo} · {linha_do_email(email)}")
                enviou = email.ok
            else:
                enviou = _imprimir_envio(email, notificador, prefixo, console)
            if not enviou or falhou or mega.falhou:
                raise typer.Exit(code=1)
            return

        if mega.mudou:
            _localizar_depois_da_coleta(fabrica, agora, console)
            _baixar_matriculas(fabrica, pasta, agora, 20, console, True, FonteImovel.MEGA)

        def depois_da_coleta() -> None:
            _localizar_depois_da_coleta(fabrica, agora, console)
            _baixar_matriculas(fabrica, pasta, agora, 20, console, depois_de_baixar_o_csv=True)

        rodada = executar_rodada(
            fabrica,
            _criar_baixador(pasta),
            ufs,
            _carregar_lista_municipios(),
            pasta,
            _agora,
            intervalo,
            notificador,
            ambiente.link_radar or None,
            depois_da_coleta,
        )

    deu_problema = False
    if rodada.estado is not None:
        relatorio = rodada.estado.relatorio
        bloqueio = (
            relatorio.registro
            if relatorio is not None and foi_bloqueio(relatorio.registro)
            else None
        )
        _imprimir_estado(rodada.estado, bloqueio, intervalo, prefixo, console)
        deu_problema = relatorio is not None and relatorio.registro.resultado == (
            ResultadoColeta.FALHA
        )
    if rodada.pendentes_depois:
        console.print(f"{prefixo} · Ainda faltam: {', '.join(rodada.pendentes_depois)}.")
    if rodada.email_dispensado:
        console.print(f"{prefixo} · {SEM_EMAIL_HOJE}")
    elif rodada.estado is None and rodada.email is None:
        console.print(
            f"{prefixo} · Nada a fazer: todos os estados já atualizaram hoje "
            "e o e-mail de hoje já saiu."
        )
    if (
        not _imprimir_envio(rodada.email, notificador, prefixo, console)
        or deu_problema
        or mega.falhou
    ):
        raise typer.Exit(code=1)


SEM_EMAIL_HOJE = "Sem e-mail hoje: nada mudou e está tudo bem."


def _imprimir_envio(
    email: RegistroEnvio | None, notificador: Notificador, prefixo: str, console: Console
) -> bool:
    """Diz o que aconteceu com o e-mail; False só se o envio falhou."""
    if email is None:
        return True
    if not email.ok:
        typer.echo(f"{prefixo} · falha no envio: {email.erro}", err=True)
        return False
    arquivo = _arquivo_gravado(notificador)
    onde = f"e-mail gravado em {arquivo}" if arquivo else "e-mail enviado"
    console.print(f"{prefixo} · {onde} · {email.assunto}")
    return True


def _baixar_do_github(uf: str) -> bytes:
    with criar_cliente() as cliente:
        return baixar_lista_github(cliente, uf)


@app.command()
@_uma_rodada_por_vez
def apoio(
    dados_dir: Annotated[Path | None, OPCAO_DADOS_DIR] = None,
) -> None:
    """O que só este computador faz quando a lista vem do GitHub, porque acessa a Caixa.

    Baixa a lista de um estado direto da Caixa, só se a cópia parou, e as matrículas pendentes.
    """
    agora = _agora()
    console = Console(soft_wrap=True)
    prefixo = formatar_horario(agora)
    with _erros_de_banco(prefixo):
        ambiente = carregar_ambiente()
        if ambiente.fonte_lista != "github":
            console.print(f"{prefixo} · Nada a fazer: a lista vem da Caixa e o ciclo já faz isso.")
            return
        pasta = _pasta_de_dados(dados_dir, ambiente)
        fabrica = criar_fabrica(criar_engine(ambiente.database_url))
        intervalo = timedelta(minutes=ambiente.intervalo_minimo_minutos)
        with fabrica() as sessao:
            ufs = sorted(_exigir_configuracao(sessao).preferencias.estados)
        estado = baixar_lista_parada(
            fabrica,
            _criar_baixador(pasta),
            ufs,
            _carregar_lista_municipios(),
            pasta,
            _agora,
            intervalo,
        )
        relatorio = estado.relatorio if estado is not None else None
        if estado is None:
            console.print(f"{prefixo} · Lista em dia, ou a Caixa já foi consultada hoje.")
        else:
            _imprimir_estado(estado, None, intervalo, prefixo, console)
        falhou = relatorio is not None and relatorio.registro.resultado == ResultadoColeta.FALHA
        # Em toda rodada: o Nominatim pode ter recusado o GitHub, e aqui os endereços andam.
        _localizar_depois_da_coleta(fabrica, agora, console)
        bloqueou = relatorio is not None and foi_bloqueio(relatorio.registro)
        if not bloqueou:
            resumo = _baixar_matriculas(
                fabrica, pasta, agora, 20, console, depois_de_baixar_o_csv=relatorio is not None
            )
            falhou = falhou or resumo.parou_por_bloqueio
        with fabrica() as sessao:
            tem_mega = bool(imoveis_ativos(sessao, fonte=FonteImovel.MEGA))
        if tem_mega:
            console.print("Matrículas do Mega Leilões:")
            do_mega = _baixar_matriculas(fabrica, pasta, agora, 20, console, fonte=FonteImovel.MEGA)
            falhou = falhou or do_mega.parou_por_bloqueio
    if falhou:
        raise typer.Exit(code=1)


def _localizar_depois_da_coleta(
    fabrica: sessionmaker[Session], agora: datetime, console: Console
) -> None:
    """Ponto pelo Nominatim (até `LIMITE_CONSULTAS_COLETA` endereços novos) e medição nos mapas.

    Roda também com --arquivo. Erro aqui não derruba a coleta.
    """
    ambiente = carregar_ambiente()
    try:
        resumo = localizar_com_geocodificador(
            fabrica,
            agora,
            ambiente,
            limite_consultas=LIMITE_CONSULTAS_COLETA,
            prazo=PRAZO_LOCALIZACAO_COLETA,
        )
    except SQLAlchemyError:
        console.print(f"Localização: não medi ({MENSAGEM_BANCO})")
        return
    texto = linha_da_localizacao if ambiente.registro_publico else texto_resumo_localizacao
    console.print(texto(resumo))


def _plural(quantidade: int, singular: str, plural: str) -> str:
    return f"{quantidade} {singular if quantidade == 1 else plural}"


def _imprimir_resumo_matriculas(resumo: ResumoDocumentos, console: Console) -> None:
    baixadas = _plural(resumo.baixados, "baixada", "baixadas")
    indisponiveis = _plural(resumo.indisponiveis, "indisponível", "indisponíveis")
    pendentes = _plural(resumo.pendentes, "pendente", "pendentes")
    console.print(f"Matrículas: {baixadas}, {indisponiveis}, {resumo.erros} com erro; {pendentes}.")
    if resumo.parou_por_bloqueio:
        console.print("Parou: possível bloqueio anti-robô.")
    console.print(LEMBRETE_CARTORIO)


def _baixar_matriculas(
    fabrica: sessionmaker[Session],
    dados_dir: Path,
    agora: datetime,
    limite: int,
    console: Console,
    depois_de_baixar_o_csv: bool = False,
    fonte: FonteImovel = FonteImovel.CAIXA,
) -> ResumoDocumentos:
    with criar_cliente() as cliente:
        resumo = baixar_matriculas_pendentes(
            fabrica,
            cliente,
            dados_dir,
            agora,
            limite,
            pausa_inicial=depois_de_baixar_o_csv,
            fonte=fonte,
        )
    _imprimir_resumo_matriculas(resumo, console)
    return resumo


@app.command()
def matriculas(
    limite: Annotated[int, typer.Option(min=1, help="Máximo de matrículas desta execução.")] = 20,
    dados_dir: Annotated[Path, typer.Option(help="Pasta dos dados coletados.")] = DADOS_PADRAO,
) -> None:
    """Baixa a matrícula (PDF) dos imóveis que passam na etapa 1 e ainda não a têm."""
    console = Console(soft_wrap=True)
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            _exigir_configuracao(sessao)
        resumo = _baixar_matriculas(fabrica, dados_dir, datetime.now(UTC), limite, console)
    if resumo.parou_por_bloqueio:
        raise typer.Exit(code=1)


ROTULO_STATUS_MATRICULA = {
    StatusDocumento.BAIXADO: "baixada",
    StatusDocumento.INDISPONIVEL: "indisponível (a Caixa não tem o arquivo)",
    StatusDocumento.ERRO: "erro ao baixar",
}
ROTULO_STATUS_EDITAL = {
    StatusDocumento.BAIXADO: "baixado",
    StatusDocumento.INDISPONIVEL: "indisponível (a Caixa não tem o arquivo)",
    StatusDocumento.ERRO: "erro",
}
NAO_ENCONTRADO_NO_EDITAL = "não encontrado no edital"


def _linhas_matricula(registro: RegistroDocumento | None) -> list[str]:
    if registro is None:
        return ["Matrícula: ainda não tentada (`radar matriculas` baixa quem passa na etapa 1)."]
    linhas = [f"Matrícula: {ROTULO_STATUS_MATRICULA[registro.status]}"]
    if registro.arquivo:
        linhas.append(f"  arquivo: {escape(registro.arquivo)} (dentro da pasta de dados)")
    if registro.erro:
        linhas.append(f"  motivo: {escape(registro.erro)}")
    linhas.append(f"  tentativa: {formatar_horario(registro.tentado_em)}")
    return linhas


def _data_do_leilao(momento: datetime | None) -> str:
    if momento is None:
        return NAO_ENCONTRADO_NO_EDITAL
    return momento.astimezone(FUSO).strftime("%d/%m/%Y %H:%M")


def _linhas_edital(registro: RegistroDocumento | None) -> list[str]:
    if registro is None:
        return [
            "Edital: ainda não baixado (só vem depois de uma visita da extensão "
            "cuja página traz o link do edital)."
        ]
    nome = f"Edital {escape(registro.codigo)}" if registro.codigo else "Edital"
    linhas = [f"{nome}: {ROTULO_STATUS_EDITAL[registro.status]}"]
    if registro.erro:
        linhas.append(f"  motivo: {escape(registro.erro)}")
    linhas.append(f"  tentativa: {formatar_horario(registro.tentado_em)}")
    if registro.status is StatusDocumento.BAIXADO and registro.dados is not None:
        dados = DadosEdital.de_json(registro.dados)
        linhas += [
            f"  1º leilão: {_data_do_leilao(dados.data_1o_leilao)}",
            f"  2º leilão: {_data_do_leilao(dados.data_2o_leilao)}",
            f"  Site do leilão: {escape(dados.site_leilao or NAO_ENCONTRADO_NO_EDITAL)}",
            f"  Leiloeiro: {escape(dados.leiloeiro or NAO_ENCONTRADO_NO_EDITAL)}",
        ]
    return linhas


@app.command()
def documentos(numero: Annotated[str, typer.Argument(help="Número do imóvel.")]) -> None:
    """Mostra a matrícula e o edital baixados de um imóvel, e as datas lidas do edital."""
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            if not imovel_existe(sessao, numero):
                raise _falhar(f"Imóvel {numero} não encontrado no banco.")
            matricula = ultimo_documento(sessao, numero, TipoDocumento.MATRICULA)
            edital = ultimo_documento(sessao, numero, TipoDocumento.EDITAL)
            ultimo_bom = (
                ultimo_documento(sessao, numero, TipoDocumento.EDITAL, so_baixado=True)
                if edital is not None and edital.status is not StatusDocumento.BAIXADO
                else None
            )
    console = Console(soft_wrap=True)
    console.print(f"Documentos do imóvel {escape(numero)}")
    for linha in _linhas_matricula(matricula):
        console.print(linha)
    console.print(LEMBRETE_CARTORIO)
    for linha in _linhas_edital(edital):
        console.print(linha)
    if ultimo_bom is not None:
        console.print(f"Último edital baixado ({escape(ultimo_bom.codigo or '?')}):")
        for linha in _linhas_edital(ultimo_bom)[2:]:  # sem o título e sem a tentativa
            console.print(linha)
    console.print(AVISO_ESTUDO)


def _ou_traco(valor: object) -> str:
    return "—" if valor is None else escape(str(valor))


@app.command()
def coletas(
    limite: Annotated[int, typer.Option(min=1, help="Quantas tentativas mostrar.")] = 20,
) -> None:
    """Mostra as últimas tentativas de coleta e quantos downloads foram bloqueados."""
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            registros = ultimas_coletas(sessao, limite)
            downloads, bloqueados = contar_downloads(sessao, datetime.now(UTC) - timedelta(days=7))

    tabela = Table(title="Últimas coletas")
    for titulo in ("Horário", "UF", "Origem", "Resultado"):
        tabela.add_column(titulo)
    for titulo in ("HTTP", "Entraram", "Saíram", "Mudaram"):
        tabela.add_column(titulo, justify="right")
    tabela.add_column("Erro")
    for r in registros:
        tabela.add_row(
            formatar_horario(r.iniciada_em),
            _ou_traco(r.uf),
            r.origem.value,
            ROTULO_RESULTADO[r.resultado],
            _ou_traco(r.status_http),
            _ou_traco(r.entraram),
            _ou_traco(r.sairam),
            _ou_traco(r.alterados),
            escape(r.erro[:80]) if r.erro else "—",
        )
    Console().print(tabela)
    Console().print(f"Downloads nos últimos 7 dias: {downloads}, bloqueados (3xx): {bloqueados}")


@app.command()
def historico(numero: Annotated[str, typer.Argument(help="Número do imóvel.")]) -> None:
    """Mostra a história de um imóvel: quando entrou, mudou, saiu ou voltou."""
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            registros = historico_do_imovel(sessao, numero)
    if not registros:
        raise _falhar(f"Imóvel {numero} não encontrado no banco.")

    tabela = Table(title=f"Histórico do imóvel {escape(numero)}")
    for titulo in ("Data", "Evento"):
        tabela.add_column(titulo)
    for titulo in ("Preço", "Avaliação", "Desconto"):
        tabela.add_column(titulo, justify="right", no_wrap=True)
    tabela.add_column("Modalidade")
    tabela.add_column("Aceita financiamento")
    for r in registros:
        im = r.imovel
        tabela.add_row(
            formatar_horario(r.registrado_em),
            r.evento.value,
            formatar_reais(im.preco),
            formatar_reais(im.avaliacao),
            formatar_percentual(im.desconto),
            escape(im.modalidade.value),
            "Sim" if im.aceita_financiamento else "Não",
        )
    console = Console()
    console.print(tabela)
    console.print(AVISO_DESCONTO)
    console.print(AVISO_ESTUDO)


visitas_app = typer.Typer()
app.add_typer(visitas_app, name="visitas")


@visitas_app.callback(invoke_without_command=True)
def visitas(
    ctx: typer.Context,
    limite: Annotated[int, typer.Option(min=1, help="Quantas visitas mostrar.")] = 20,
) -> None:
    """Lista as últimas visitas da extensão (use `visitas texto ID` para ler uma)."""
    if ctx.invoked_subcommand is not None:
        return
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            resumos = listar_visitas(sessao, limite)
    console = Console()
    if not resumos:
        console.print("Nenhuma visita no banco ainda.")
        return
    tabela = Table(title="Últimas visitas")
    tabela.add_column("ID", justify="right")
    tabela.add_column("Horário")
    tabela.add_column("Nº", no_wrap=True, min_width=13)
    tabela.add_column("Status")
    tabela.add_column("Caracteres", justify="right")
    for v in resumos:
        tabela.add_row(
            str(v.id),
            formatar_horario(v.visitada_em),
            escape(v.numero),
            v.status.value,
            str(v.tamanho_texto),
        )
    console.print(tabela)
    console.print(AVISO_ESTUDO)


@visitas_app.command("texto")
def visitas_texto(
    id_visita: Annotated[int, typer.Argument(metavar="ID", help="ID da visita.")],
) -> None:
    """Imprime o texto bruto de uma visita, como a extensão leu, para estudar o formato."""
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            texto = texto_da_visita(sessao, id_visita)
    if texto is None:
        raise _falhar(f"Visita {id_visita} não encontrada no banco.")
    typer.echo(texto)


@visitas_app.command("reprocessar")
def visitas_reprocessar() -> None:
    """Reaplica o parser atual ao texto guardado das visitas `ok` e atualiza os achados."""
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            total = contar_visitas_ok(sessao)
        mudaram = reprocessar_visitas(fabrica, datetime.now(UTC))
    typer.echo(f"{total} visitas reprocessadas, {mudaram} mudaram de resultado.")


def _imprimir_funil(
    console: Console,
    resultados: list[ResultadoEtapa1],
    regras: ConfiguracaoRegras,
    data_geracao: str | None,
    ignoradas: int,
    origem_custos: str,
    regras_do_arquivo: bool = False,
    avaliados: dict[str, ImovelAvaliado] | None = None,
    *,
    preferencias: Preferencias,
    custos: ParametrosCusto,
) -> None:
    aprovados = [r for r in resultados if r.passou]

    alterado = " (alterado)" if regras.alterado else ""
    linha_regras = (
        f"Regras: perfil {regras.perfil.value}{alterado} · "
        f"folga {_numero(regras.folga_caixa_percentual)}% (parâmetro seu)"
    )
    if regras_do_arquivo:
        linha_regras += " (padrão do --arquivo; o perfil salvo no banco não é usado)"
    console.print(linha_regras)

    if aprovados:
        console.print(
            _montar_tabela(aprovados, data_geracao or "data desconhecida", regras, avaliados)
        )
        legenda = [
            f"{_rotulo_informativo(i, regras.area_minima_m2)} = {i.value}"
            for i in Informativo
            if any(i in r.informativos for r in aprovados)
        ]
        if legenda:
            console.print(f"Legenda dos informativos: {escape('; '.join(legenda))}")
    else:
        console.print("Nenhum imóvel passa com as preferências atuais.")
        for frase in explicar(diagnosticar(resultados, preferencias, custos, regras)):
            console.print(f"  {frase}")
    console.print(f"{len(aprovados)} de {len(resultados)} imóveis passam na etapa 1.")
    if ignoradas:
        console.print(f"{ignoradas} linhas do CSV ignoradas (formato inesperado).")

    contagem = Counter(m for r in resultados for m in r.motivos)
    partes = " · ".join(
        f"{m.value} {contagem[m]}" for m in (*MotivoReprovacao, *Regra) if contagem[m] > 0
    )
    console.print(f"Reprovados por motivo: {partes or 'nenhum'}")
    if avaliados is not None and any(
        a.estado is EstadoImovel.VERIFICADO for a in avaliados.values()
    ):
        console.print(LEGENDA_VERIFICADO)
    console.print(NAO_VERIFICADO)
    console.print(FICA_COM_VOCE)

    if any(r.imovel.modalidade == Modalidade.LEILAO_SFI for r in aprovados):
        console.print(
            "Leilão SFI: o preço é o lance mínimo do 2º leilão; o lance final pode ser maior."
        )
    console.print(
        "Caixa necessário = entrada + ITBI + registro + comissão + reserva de 10% da avaliação "
        "para dívidas + 12 meses de manutenção. ITBI, registro, comissão e manutenção são "
        f"parâmetros seus, {escape(origem_custos)}."
    )
    console.print(AVISO_DESCONTO)
    console.print(AVISO_ESTUDO)


def _carregar_lista_municipios() -> Municipios:
    try:
        return carregar_municipios()
    except MunicipiosAusentes as erro:
        raise _falhar(str(erro)) from erro


def _carregar_toml(caminho: Path) -> tuple[Preferencias, ParametrosCusto]:
    try:
        return carregar_configuracao(caminho, _carregar_lista_municipios())
    except ConfiguracaoInvalida as erro:
        raise _falhar(str(erro)) from erro


def _carregar_localizacao(caminho: Path) -> ParametrosLocalizacao | None:
    try:
        return carregar_localizacao(caminho)
    except ConfiguracaoInvalida as erro:
        raise _falhar(str(erro)) from erro


@app.command()
def funil(
    arquivo: Annotated[
        Path | None,
        typer.Option(
            help="CSV salvo; com ele, não usa o banco nem a rede e aplica o perfil Conservador."
        ),
    ] = None,
    config: Annotated[
        Path | None,
        typer.Option(help="TOML que troca preferências e custos (padrão com --arquivo)."),
    ] = None,
) -> None:
    """Aplica a etapa 1 do funil e lista quem passa (lê do banco, ou de --arquivo)."""
    console = Console()
    if arquivo is not None:
        caminho = config or CONFIG_PADRAO
        preferencias, custos = _carregar_toml(caminho)
        try:
            leitura = ler_csv_caixa(arquivo.read_bytes())
        except CsvInvalido as erro:
            raise _falhar(str(erro)) from erro
        except OSError as erro:
            motivo = erro.strerror or type(erro).__name__
            raise _falhar(f"{arquivo}: não foi possível ler o arquivo ({motivo})") from erro
        regras = aplicar_perfil(Perfil.CONSERVADOR)
        resultados = aplicar_etapa1(leitura.imoveis, preferencias, custos, regras)
        _imprimir_funil(
            console,
            resultados,
            regras,
            leitura.data_geracao,
            leitura.ignoradas,
            f"no arquivo {caminho}",
            regras_do_arquivo=True,
            preferencias=preferencias,
            custos=custos,
        )
        return

    toml = _carregar_toml(config) if config is not None else None
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            salva = ler_configuracao(sessao)
            if toml is None and salva is None:
                raise _falhar(MENSAGEM_SEM_CONFIGURACAO)
            regras = salva.regras if salva is not None else aplicar_perfil(Perfil.CONSERVADOR)
            if toml is not None:
                assert config is not None
                # A nota vem da tabela [localizacao] do arquivo; sem ela, a gravada no banco.
                localizacao = _carregar_localizacao(config) or (
                    salva.localizacao if salva is not None else ParametrosLocalizacao()
                )
                configuracao = Configuracao(toml[0], toml[1], regras, localizacao)
            else:
                assert salva is not None
                configuracao = salva
            versao = ultima_versao(sessao)
            avaliados = avaliar_com_estado(sessao, configuracao, datetime.now(UTC))
    if versao is None:
        raise _falhar(
            "Nenhuma coleta no banco ainda. Rode `uv run python -m radar coletar` primeiro."
        )
    ativos = [a for a in avaliados if a.estado is not EstadoImovel.SAIU_DA_LISTA]
    origem = f"no arquivo {config}" if config is not None else "na configuração do banco"
    _imprimir_funil(
        console,
        [a.resultado for a in ativos],
        configuracao.regras,
        versao.data_geracao,
        0,
        origem,
        avaliados={a.resultado.imovel.numero: a for a in ativos},
        preferencias=configuracao.preferencias,
        custos=configuracao.custos,
    )


MENSAGEM_SEM_CONFIGURACAO = (
    "O banco ainda não tem configuração. Rode "
    "`uv run python -m radar configurar` (em backend/) primeiro."
)


def _exigir_configuracao(sessao: Session) -> Configuracao:
    configuracao = ler_configuracao(sessao)
    if configuracao is None:
        raise _falhar(MENSAGEM_SEM_CONFIGURACAO)
    return configuracao


def _numero(valor: Decimal) -> str:
    return f"{valor.normalize():f}"


@app.command()
def configurar(
    arquivo: Annotated[Path, typer.Option(help="TOML com preferências e custos.")] = CONFIG_PADRAO,
) -> None:
    """Grava preferências e custos do TOML no banco (as regras ficam como estão).

    A nota de localização vem da tabela `[localizacao]`; sem ela, fica a que está no banco.
    """
    preferencias, custos = _carregar_toml(arquivo)
    localizacao = _carregar_localizacao(arquivo)
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica.begin() as sessao:
            atual = ler_configuracao(sessao)
            regras = atual.regras if atual is not None else aplicar_perfil(Perfil.CONSERVADOR)
            if localizacao is None:
                localizacao = atual.localizacao if atual is not None else ParametrosLocalizacao()
            gravar_configuracao(
                sessao,
                Configuracao(preferencias, custos, regras, localizacao),
                datetime.now(UTC),
            )
    typer.echo("Preferências e custos gravados no banco.")


@app.command()
def perfil(
    nome: Annotated[Perfil, typer.Argument(case_sensitive=False, help="Perfil de investidor.")],
) -> None:
    """Aplica um perfil: regras ligadas e folga de caixa (mantém a área mínima)."""
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica.begin() as sessao:
            atual = _exigir_configuracao(sessao)
            regras = aplicar_perfil(nome, atual.regras.area_minima_m2)
            gravar_configuracao(sessao, replace(atual, regras=regras), datetime.now(UTC))
    typer.echo(
        f"Perfil {nome.value} aplicado: {len(regras.ligadas)} regras ligadas, "
        f"folga de {_numero(regras.folga_caixa_percentual)}%."
    )


@app.command()
def regra(
    nome: Annotated[Regra, typer.Argument(case_sensitive=False, help="Regra a mudar.")],
    ligar: Annotated[bool, typer.Option("--ligar", help="Liga a regra.")] = False,
    desligar: Annotated[bool, typer.Option("--desligar", help="Desliga a regra.")] = False,
) -> None:
    """Liga ou desliga uma regra (use --ligar ou --desligar)."""
    if ligar == desligar:
        raise _falhar("Use exatamente uma opção: --ligar ou --desligar.")
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica.begin() as sessao:
            atual = _exigir_configuracao(sessao)
            ligadas = atual.regras.ligadas | {nome} if ligar else atual.regras.ligadas - {nome}
            regras = replace(atual.regras, ligadas=frozenset(ligadas))
            gravar_configuracao(sessao, replace(atual, regras=regras), datetime.now(UTC))
    estado = "ligada" if ligar else "desligada"
    alterado = ", alterado" if regras.alterado else ""
    typer.echo(f"Regra {nome.value} {estado} (perfil {regras.perfil.value}{alterado}).")


@app.command()
def configuracao() -> None:
    """Mostra preferências, custos, perfil e regras gravados no banco."""
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            atual = _exigir_configuracao(sessao)
    p, c, r = atual.preferencias, atual.custos, atual.regras
    console = Console(soft_wrap=True)
    console.print("Preferências")
    console.print(f"  caixa disponível: {formatar_reais(p.caixa_disponivel)}")
    for uf, escolhidas in sorted(p.estados.items()):
        cidades = ", ".join(sorted(m.nome for m in escolhidas)) or "todas"
        console.print(f"  {uf}: {escape(cidades)}")
    console.print(f"  preço: {formatar_reais(p.preco_minimo)} a {formatar_reais(p.preco_maximo)}")
    console.print(f"  desconto mínimo: {formatar_percentual(p.desconto_minimo)}")
    console.print(
        f"  financiar: {'sim' if p.financiar else 'não'}"
        f" ({_numero(p.percentual_financiado)}% financiado)"
    )
    console.print("Custos (parâmetro seu)")
    console.print(f"  ITBI padrão: {_numero(c.itbi_percentual_padrao)}%")
    for municipio, valor in sorted(c.itbi_por_municipio.items()):
        console.print(f"  ITBI em {escape(str(municipio))}: {_numero(valor)}%")
    console.print(f"  registro: {_numero(c.registro_percentual)}%")
    console.print(f"  comissão do leiloeiro: {_numero(c.comissao_leiloeiro_percentual)}%")
    console.print(f"  manutenção mensal: {formatar_reais(c.manutencao_mensal)}")
    console.print("Regras")
    console.print(f"  perfil: {r.perfil.value}{' (alterado)' if r.alterado else ''}")
    for regra_ in Regra:
        estado = "ligada" if regra_ in r.ligadas else "desligada"
        fonte = NOTA_DAS_REGRAS_DA_ETAPA_2.get(regra_)
        nota = f" ({fonte})" if fonte else ""
        console.print(f"  {regra_.value}: {estado}{nota}")
    console.print(f"  folga do caixa: {_numero(r.folga_caixa_percentual)}% (parâmetro seu)")
    console.print(f"  área mínima: {_numero(r.area_minima_m2)} m² (parâmetro seu)")
    console.print(f"  nota de localização: limite {atual.localizacao.limite} (parâmetro seu)")
    for faixa, pontos in atual.localizacao.pontos.items():
        padrao = PONTOS_PADRAO.get(faixa)
        if pontos != padrao:
            console.print(f"  {faixa.value}: {pontos} pontos (padrão {padrao})")
    console.print(AVISO_ESTUDO)


@app.command()
def mcp() -> None:
    """Sobe o servidor MCP (só leitura) por stdio, para um assistente de IA consultar o banco."""
    # Nada de rich nem print aqui: o stdout é só do protocolo MCP.
    from radar.mcp.servidor import criar_servidor

    try:
        url = carregar_ambiente().database_url
    except AmbienteInvalido as erro:
        raise _falhar(str(erro)) from erro
    fabrica = criar_fabrica(criar_engine(url, somente_leitura=True))
    criar_servidor(fabrica).run("stdio")


@app.command()
def token() -> None:
    """Gera um token novo para a API local (cole a linha RADAR_API_TOKEN no .env e na extensão)."""
    valor = secrets.token_urlsafe(32)
    typer.echo(valor)
    typer.echo(f"RADAR_API_TOKEN={valor}")


@app.command()
def api(
    host: Annotated[
        str,
        typer.Option(help="Endereço de escuta. Use 0.0.0.0 só dentro do container."),
    ] = "127.0.0.1",
) -> None:
    """Sobe a API local (por padrão só em 127.0.0.1) que a extensão do Chrome consulta."""
    import uvicorn

    from radar.api.app import criar_app

    try:
        ambiente = carregar_ambiente()
    except AmbienteInvalido as erro:
        raise _falhar(str(erro)) from erro
    if not ambiente.api_token:
        raise _falhar("Defina RADAR_API_TOKEN no .env (gere com `radar token`).")
    municipios = _carregar_lista_municipios()
    fabrica = criar_fabrica(criar_engine(ambiente.database_url))
    dados_dir = ambiente.dados_dir or DADOS_PADRAO
    try:
        notificador = criar_notificador(ambiente, dados_dir)
    except AmbienteInvalido as erro:
        raise _falhar(str(erro)) from erro
    uvicorn.run(
        criar_app(
            fabrica,
            ambiente.api_token,
            dados_dir,
            notificador,
            ambiente.link_radar or None,
            municipios=municipios,
            confianca_minima=ambiente.ia_confianca_minima,
            aquecer_ao_subir=True,
        ),
        host=host,
        port=ambiente.api_porta,
    )


email_app = typer.Typer(no_args_is_help=True)
app.add_typer(email_app, name="email")


def _pasta_de_dados(dados_dir: Path | None, ambiente: Ambiente) -> Path:
    """Como em `radar api`: a opção, senão `RADAR_DADOS_DIR`, senão a pasta padrão."""
    return dados_dir or ambiente.dados_dir or DADOS_PADRAO


def _arquivo_gravado(notificador: Notificador) -> Path | None:
    """O `.eml` que o notificador de arquivo acabou de gravar (None para o SMTP)."""
    return notificador.ultimo_arquivo if isinstance(notificador, NotificadorArquivo) else None


@email_app.command("diario")
def email_diario(
    dados_dir: Annotated[Path | None, OPCAO_DADOS_DIR] = None,
) -> None:
    """Manda o resumo do que mudou desde o último e-mail diário que deu certo."""
    prefixo = formatar_horario(datetime.now(UTC))
    with _erros_de_banco(prefixo):
        ambiente = carregar_ambiente()
        notificador = criar_notificador(ambiente, _pasta_de_dados(dados_dir, ambiente))
        fabrica = criar_fabrica(criar_engine(ambiente.database_url))
        registro = enviar_resumo_diario(
            fabrica, notificador, datetime.now(UTC), ambiente.link_radar or None
        )
    if not registro.ok:
        typer.echo(f"{prefixo} · falha no envio: {registro.erro}", err=True)
        raise typer.Exit(code=1)
    arquivo = _arquivo_gravado(notificador)
    if arquivo is not None:
        typer.echo(f"{prefixo} · e-mail gravado em {arquivo} · {registro.assunto}")
    else:
        typer.echo(f"{prefixo} · e-mail enviado: {registro.assunto}")


@email_app.command("teste")
def email_teste(
    dados_dir: Annotated[Path | None, OPCAO_DADOS_DIR] = None,
) -> None:
    """Manda um e-mail de teste, para conferir o SMTP do .env (nada vai para o banco)."""
    prefixo = formatar_horario(datetime.now(UTC))
    with _erros_de_banco(prefixo):
        ambiente = carregar_ambiente()
        notificador = criar_notificador(ambiente, _pasta_de_dados(dados_dir, ambiente))
    mensagem = Mensagem(
        "Radar: teste de envio",
        "Se você leu isto, o envio de e-mail do radar está funcionando.\n",
        "<p>Se você leu isto, o envio de e-mail do radar está funcionando.</p>",
    )
    try:
        notificador.enviar(mensagem)
    except ErroEnvio as erro:
        typer.echo(f"{prefixo} · falha no envio: {erro}", err=True)
        raise typer.Exit(code=1) from erro
    arquivo = _arquivo_gravado(notificador)
    onde = f"gravado em {arquivo}" if arquivo else f"enviado para {ambiente.email_destinatario}"
    typer.echo(f"{prefixo} · {onde}")


@app.command()
def envios(
    limite: Annotated[int, typer.Option(min=1, help="Quantos envios mostrar.")] = 20,
) -> None:
    """Mostra os últimos e-mails que o radar tentou mandar."""
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            registros = ultimos_envios(sessao, limite)
    tabela = Table(title="Últimos envios")
    for titulo in ("Horário", "Tipo", "Canal", "Ok", "Assunto ou erro"):
        tabela.add_column(titulo)
    for r in registros:
        tabela.add_row(
            formatar_horario(r.enviado_em),
            r.tipo,
            r.canal or "?",
            "sim" if r.ok else "não",
            escape(r.assunto if r.ok else (r.erro or "erro desconhecido")),
        )
    Console().print(tabela)


ia_app = typer.Typer(no_args_is_help=True)
app.add_typer(ia_app, name="ia")

# Qualquer uma delas liga o tracing do LangSmith, que mandaria o texto para fora da máquina.
VARIAVEIS_DE_TRACING = (
    "LANGSMITH_TRACING",
    "LANGSMITH_TRACING_V2",
    "LANGCHAIN_TRACING",
    "LANGCHAIN_TRACING_V2",
)
LEMBRETE_IA = "A leitura por IA é triagem e pode errar: confira no PDF da matrícula."
ROTULO_ONUS = {
    TipoOnus.PENHORA: "penhora",
    TipoOnus.INDISPONIBILIDADE: "indisponibilidade",
    TipoOnus.ARROLAMENTO: "arrolamento",
    TipoOnus.ACAO_JUDICIAL: "ação judicial",
    TipoOnus.HIPOTECA: "hipoteca",
    TipoOnus.USUFRUTO: "usufruto",
    TipoOnus.ALIENACAO_FIDUCIARIA: "alienação fiduciária",
    TipoOnus.OUTRO: "outro ônus",
}
ROTULO_DOCUMENTO = {TipoDocumento.MATRICULA: "matrícula", TipoDocumento.EDITAL: "edital"}


def _tracing_ligado() -> str | None:
    for nome in VARIAVEIS_DE_TRACING:
        if os.environ.get(nome, "").strip().lower() not in ("", "false", "0", "no", "off"):
            return nome
    return None


def _segundos(duracao_ms: int) -> str:
    return f"{round(duracao_ms / 1000)} s"


def _linha_do_andamento(registro: RegistroAnalise) -> str:
    inicio = f"{registro.numero} · {ROTULO_DOCUMENTO[registro.tipo]}"
    if registro.ok:
        lida = f"{inicio} · lida em {_segundos(registro.duracao_ms)}"
        analise = registro.analise
        if isinstance(analise, AnaliseMatricula) and analise.confianca is not None:
            lida += f" · confiança {str(analise.confianca).replace('.', ',')}"
            if analise.escalou:
                lida += " (escalou para o modelo forte)"
        return lida
    return f"{inicio} · erro: {escape(registro.erro or 'erro desconhecido')}"


@ia_app.command("analisar")
def ia_analisar(
    limite: Annotated[
        int,
        typer.Option(
            min=1,
            help="Máximo de documentos (matrícula ou edital) desta execução; o modelo é lento.",
        ),
    ] = 5,
    dados_dir: Annotated[
        Path | None, typer.Option(help="Pasta dos dados. Padrão: RADAR_DADOS_DIR ou dados/.")
    ] = None,
) -> None:
    """Lê com IA a matrícula (com OCR) e o edital de quem passa na etapa 1.

    Com RADAR_MODELO_IA_FORTE, a matrícula vai uma vez ao modelo forte quando a confiança da
    leitura local fica abaixo de RADAR_IA_CONFIANCA_MINIMA ou quando o modelo local falha.
    """
    ligado = _tracing_ligado()
    if ligado is not None:
        raise _falhar(
            f"{ligado} está ligado: o texto completo da matrícula sairia da máquina. "
            "Desligue o tracing para rodar a leitura por IA."
        )
    console = Console(soft_wrap=True)
    with _erros_de_banco():
        ambiente = carregar_ambiente()
        fabrica = criar_fabrica(criar_engine(ambiente.database_url))
        with fabrica() as sessao:
            _exigir_configuracao(sessao)
    try:
        comando = dividir_comando(ambiente.ocr_comando)
    except OcrFalhou as erro:
        raise _falhar(str(erro)) from erro
    # Importado aqui: o LangChain e o LangGraph demoram a carregar e só este comando precisa deles.
    from radar.adapters.ia.fluxo import criar_analisador

    analisador = criar_analisador(ambiente)
    try:
        analisador.conferir()
    except AnaliseFalhou as erro:
        raise _falhar(f"configuração da IA ({ambiente.modelo_ia}): {erro}") from erro
    console.print(
        f"Lendo até {limite} documentos com {escape(ambiente.modelo_ia)}; "
        "o modelo local é lento e pode levar minutos por documento."
    )
    if analisador.forte is not None:
        console.print(
            f"Modelo forte: {escape(analisador.forte.modelo)}, chamado uma vez por matrícula "
            f"quando a confiança da leitura local fica abaixo de {ambiente.ia_confianca_minima} "
            "ou quando o modelo local falha."
        )
    elif analisador.aviso is not None:
        console.print(escape(analisador.aviso))
    with _erros_de_banco():
        resumo = analisar_pendentes(
            fabrica,
            OcrTesseract(comando),
            analisador,
            _pasta_de_dados(dados_dir, ambiente),
            datetime.now(UTC),
            limite=limite,
            ao_registrar=lambda registro: console.print(_linha_do_andamento(registro)),
            reler_abaixo_de=ambiente.ia_confianca_minima if analisador.forte is not None else None,
        )
    analisadas = _plural(resumo.analisadas, "analisada", "analisadas")
    pendentes = _plural(resumo.pendentes, "pendente", "pendentes")
    console.print(f"IA: {analisadas}, {resumo.erros} com erro; {pendentes}.")
    if resumo.erros:
        console.print(
            "Os documentos com erro de OCR ou do modelo voltam na próxima execução "
            "(já contam nos pendentes); texto curto demais, ou edital sem o número do imóvel, "
            "não volta."
        )
    if resumo.analisadas or resumo.erros:
        console.print("Veja o que foi lido com `radar ia ver NÚMERO`.")
    console.print(LEMBRETE_IA)
    console.print(AVISO_ESTUDO)


def _sim_nao(valor: bool | None, vazio: str) -> str:
    if valor is None:
        return vazio
    return "sim" if valor else "não"


def _linha_da_certidao(analise: AnaliseMatricula, texto_ocr: str) -> str:
    dita = analise.data_certidao
    if dita is None:
        return "  Data da certidão: não encontrada"
    if data_certidao_conferida(analise, texto_ocr) is None:
        return (
            "  Data da certidão: não encontrada no texto "
            f"(o modelo disse {dita:%d/%m/%Y}; confira no PDF)"
        )
    return f"  Data da certidão: {dita:%d/%m/%Y} (confira no PDF)"


def _linhas_da_matricula(registro: RegistroAnalise, analise: AnaliseMatricula) -> list[str]:
    # Os trechos são conferidos contra o texto que o modelo leu (anonimizado, se foi externo).
    texto = texto_conferido(registro.texto or "", analise.anonimizado)
    linhas = []
    if not analise.onus:
        linhas.append("  Ônus: nenhum encontrado pelo modelo")
    else:
        linhas.append("  Ônus:")
    for onus in analise.onus:
        situacao = "cancelado" if onus.cancelado else "não cancelado"
        partes = [onus.ato or "ato não informado", ROTULO_ONUS[onus.tipo], situacao]
        linhas.append(f"    {escape(' · '.join(partes))}")
        linhas.append(f'      trecho: "{escape(onus.trecho)}"')
        if onus.cancelado and onus.trecho_cancelamento:
            linhas.append(f'      cancelamento: "{escape(onus.trecho_cancelamento)}"')
        problema = problema_do_onus(onus, texto)
        if problema is not None:
            linhas.append(f"      ({escape(problema)})")
    fracao = f"  Fração ideal: {_sim_nao(analise.fracao_ideal, 'não informada')}"
    if analise.fracao_ideal is not None:
        if analise.trecho_fracao is None or not trecho_confere(analise.trecho_fracao, texto):
            fracao += " (trecho não encontrado no texto da matrícula)"
        else:
            fracao += f' · trecho: "{escape(analise.trecho_fracao)}"'
    linhas += [fracao, _linha_da_certidao(analise, registro.texto or "")]
    return linhas


ROTULO_OCUPACAO = {Ocupacao.OCUPADO: "ocupado", Ocupacao.DESOCUPADO: "desocupado"}


def _linhas_do_edital(registro: RegistroAnalise, analise: AnaliseEdital) -> list[str]:
    if analise.ocupacao is None:
        return ["  Ocupação: o edital não fala nisso (segundo o modelo)"]
    linhas = [f"  Ocupação: {ROTULO_OCUPACAO[analise.ocupacao]}"]
    if analise.trecho:
        linhas.append(f'    trecho: "{escape(analise.trecho)}"')
    problema = problema_do_edital(analise, registro.texto or "", registro.numero)
    if problema is not None:
        linhas.append(f"    ({escape(problema)})")
    return linhas


LEITURA_ANTIGA = " (leitura antiga: não vale mais)"


def _detalhes_da_leitura(registro: RegistroAnalise) -> str:
    analise = registro.analise
    versao = analise.versao_prompt if analise is not None else None
    prompt = f"prompt {escape(versao)}" if versao else "prompt não registrado"
    detalhes = [f"Modelo: {escape(registro.modelo)}", prompt, _segundos(registro.duracao_ms)]
    if registro.confianca_ocr is not None:
        detalhes.append(f"confiança do OCR {registro.confianca_ocr:.0f}%")
    if analise is not None and analise.anonimizado:
        detalhes.append("texto anonimizado")
    if isinstance(analise, AnaliseMatricula) and analise.confianca is not None:
        detalhes.append(f"confiança da leitura {str(analise.confianca).replace('.', ',')}")
        if analise.escalou:
            detalhes.append("escalou para o modelo forte")
        if analise.motivos_confianca:
            detalhes.append(escape("motivos: " + "; ".join(analise.motivos_confianca)))
    return f"  {' · '.join(detalhes)}"


def _linhas_da_analise(
    tipo: TipoDocumento, analises: list[RegistroAnalise], documentos_que_valem: set[int]
) -> list[str]:
    rotulo = ROTULO_DOCUMENTO[tipo].capitalize()
    do_tipo = [a for a in analises if a.tipo is tipo]
    if not do_tipo:
        return [f"{rotulo}: ainda não analisada (`radar ia analisar`)."]
    linhas = []
    ultima = do_tipo[0]
    if not ultima.ok:
        linhas.append(
            f"{rotulo}: a última tentativa ({formatar_horario(ultima.criada_em)}) deu erro: "
            f"{escape(ultima.erro or 'erro desconhecido')}"
        )
    boa = next((a for a in do_tipo if a.ok), None)
    if boa is None:
        return linhas
    # Leitura de uma matrícula que já foi baixada de novo, ou de um edital que não é o vigente.
    antiga = "" if boa.documento_id in documentos_que_valem else LEITURA_ANTIGA
    if tipo is TipoDocumento.EDITAL:
        nome = f"Edital {escape(boa.codigo)}" if boa.codigo else "Edital"
        linhas.append(f"{nome}, lido por IA em {formatar_horario(boa.criada_em)}{antiga}")
    else:
        linhas.append(f"{rotulo}, lida por IA em {formatar_horario(boa.criada_em)}{antiga}")
    linhas.append(_detalhes_da_leitura(boa))
    if isinstance(boa.analise, AnaliseMatricula):
        linhas += _linhas_da_matricula(boa, boa.analise)
    elif isinstance(boa.analise, AnaliseEdital):
        linhas += _linhas_do_edital(boa, boa.analise)
    return linhas


@ia_app.command("ver")
def ia_ver(numero: Annotated[str, typer.Argument(help="Número do imóvel.")]) -> None:
    """Mostra o que a IA leu na matrícula e no edital de um imóvel, com os trechos citados."""
    with _erros_de_banco():
        fabrica = _abrir_banco()
        with fabrica() as sessao:
            if not imovel_existe(sessao, numero):
                raise _falhar(f"Imóvel {numero} não encontrado no banco.")
            analises = analises_do_imovel(sessao, numero)
            valem = documentos_que_valem(sessao, numero)
    console = Console(soft_wrap=True)
    console.print(f"Leitura por IA do imóvel {escape(numero)}")
    for tipo in TipoDocumento:
        for linha in _linhas_da_analise(tipo, analises, valem):
            console.print(linha)
    console.print(LEMBRETE_IA)
    console.print(AVISO_ESTUDO)


MENSAGEM_SEM_ROTULOS = (
    "arquivo de rótulos não encontrado: {caminho}. Crie dados/avaliacao/rotulos.json "
    "com as matrículas lidas por você; os passos estão em docs/avaliacao-ia.md."
)
COLUNAS_RELATORIO = (
    "modelo",
    "documentos",
    "erros",
    "precisao_onus",
    "revocacao_onus",
    "acerto_fracao",
    "acerto_data",
    "tempo_medio_s",
    "custo_total_usd",
    "escaladas",
)
AVISO_LANGSMITH_INDISPONIVEL = "LangSmith indisponível; resultados só locais"


def _linha_do_relatorio(m: MetricasModelo) -> list[str]:
    def texto(valor: object) -> str:
        return "" if valor is None else str(valor)

    return [
        m.modelo,
        str(m.documentos),
        str(m.erros),
        texto(m.precisao_onus),
        texto(m.revocacao_onus),
        texto(m.acerto_fracao),
        texto(m.acerto_data),
        str(m.tempo_medio_s),
        str(m.custo_total_usd),
        str(m.escaladas),
    ]


def _lista_de_modelos(texto: str) -> list[str]:
    modelos: list[str] = []
    for item in texto.split(","):
        item = item.strip()
        if item and item not in modelos:
            modelos.append(item)
    if not modelos:
        raise _falhar('informe ao menos um modelo, ex.: --modelos "ollama:qwen3:8b"')
    return modelos


@ia_app.command("avaliar")
def ia_avaliar(
    modelos: Annotated[
        str,
        typer.Option(
            help='Modelos separados por vírgula, ex.: "ollama:qwen3:8b,anthropic:claude-haiku-5-5".'
        ),
    ],
    rotulos: Annotated[
        Path | None,
        typer.Option(help="Rótulos feitos à mão. Padrão: dados/avaliacao/rotulos.json."),
    ] = None,
    langsmith: Annotated[
        bool,
        typer.Option(
            "--langsmith",
            help="Envia o dataset (texto anonimizado e rótulo) e as métricas ao LangSmith.",
        ),
    ] = False,
    dados_dir: Annotated[
        Path | None, typer.Option(help="Pasta dos dados. Padrão: RADAR_DADOS_DIR ou dados/.")
    ] = None,
) -> None:
    """Compara modelos na leitura de matrículas rotuladas à mão (acerto, tempo e custo)."""
    ligado = _tracing_ligado()
    if ligado is not None:
        raise _falhar(
            f"{ligado} está ligado: o texto completo da matrícula sairia da máquina. "
            "Desligue o tracing; a avaliação não usa tracing."
        )
    console = Console(soft_wrap=True)
    with _erros_de_banco():
        ambiente = carregar_ambiente()
    nomes = _lista_de_modelos(modelos)
    # Importado aqui: o LangChain demora a carregar e só os comandos de IA precisam dele.
    from radar.adapters.ia import langchain_analyzer
    from radar.adapters.ia import langsmith as ls
    from radar.adapters.ia.fluxo import chave_do_modelo

    analisadores: dict[str, langchain_analyzer.LangChainAnalyzer] = {}
    externos: list[str] = []  # o texto sai da máquina (vai anonimizado)
    pagos: list[str] = []  # cobram por token: precisam de preço (o Ollama, mesmo remoto, não)
    for nome in nomes:
        try:
            provedor, _ = langchain_analyzer.separar_modelo(nome)
        except AnaliseFalhou as erro:
            raise _falhar(f"modelo {nome}: {erro}") from erro
        analisador = langchain_analyzer.LangChainAnalyzer(
            nome,
            ambiente.ia_permite_externo,
            ollama_url=ambiente.ollama_url,
            ollama_num_ctx=ambiente.ollama_num_ctx,
            api_key=chave_do_modelo(ambiente, nome),
            timeout_s=ambiente.ia_timeout_s,
        )
        try:
            analisador.conferir()
        except AnaliseFalhou as erro:
            raise _falhar(f"modelo {nome}: {erro}") from erro
        if provedor != "ollama" or not langchain_analyzer.ollama_e_local(ambiente.ollama_url):
            externos.append(nome)
        if provedor != "ollama":
            pagos.append(nome)
        analisadores[nome] = analisador
    try:
        precos = carregar_precos(PRECOS_PADRAO) if pagos else {}
    except ErroPreco as erro:
        raise _falhar(str(erro)) from erro
    for nome in pagos:
        if nome not in precos:
            raise _falhar(f"sem preço para {nome} em precos_modelos.toml")
    pasta = _pasta_de_dados(dados_dir, ambiente) / "avaliacao"
    caminho_rotulos = rotulos or pasta / "rotulos.json"
    if not caminho_rotulos.exists():
        raise _falhar(MENSAGEM_SEM_ROTULOS.format(caminho=caminho_rotulos))
    try:
        lista = carregar_rotulos(caminho_rotulos)
        comando = dividir_comando(ambiente.ocr_comando)
    except (RotulosInvalidos, OcrFalhou) as erro:
        raise _falhar(str(erro)) from erro
    if not lista:
        raise _falhar(f"{caminho_rotulos} não tem nenhuma matrícula rotulada.")
    chave = ambiente.langsmith_api_key if langsmith else None
    if langsmith and chave is None:
        console.print(AVISO_LANGSMITH_INDISPONIVEL)
    # Modelo externo e LangSmith levam o texto para fora: todos leem o texto anonimizado, para
    # que a comparação seja justa.
    anonimizar_tudo = bool(externos) or chave is not None
    console.print(
        f"Avaliando {len(lista)} matrículas com {escape(', '.join(nomes))}; "
        "o modelo local é lento e pode levar minutos por documento."
    )
    if anonimizar_tudo:
        console.print("Todos os modelos recebem o texto anonimizado.")
    resultado = avaliar(lista, pasta, OcrTesseract(comando), analisadores, precos, anonimizar_tudo)
    for aviso in resultado.avisos:
        console.print(f"Aviso: {escape(aviso)}")
    tabela = Table(title="Avaliação da leitura de matrículas")
    for coluna in (
        "Modelo",
        "Docs",
        "Erros",
        "Precisão ônus",
        "Revocação ônus",
        "Acerto fração",
        "Acerto data",
        "Tempo médio (s)",
        "Custo (US$)",
        "Escaladas",
    ):
        tabela.add_column(coluna)
    for m in resultado.metricas:
        modelo, *demais = _linha_do_relatorio(m)
        tabela.add_row(escape(modelo), *(valor or "—" for valor in demais))
    console.print(tabela)
    agora = datetime.now()
    carimbo = agora.strftime("%Y%m%d-%H%M%S")
    destino = pasta / "relatorios" / f"{carimbo}.csv"
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        with destino.open("w", encoding="utf-8", newline="") as arquivo:
            gravador = csv.writer(arquivo)
            gravador.writerow(COLUNAS_RELATORIO)
            gravador.writerows(_linha_do_relatorio(m) for m in resultado.metricas)
    except OSError as erro:
        raise _falhar(f"não deu para gravar o relatório em {destino}: {erro}") from erro
    console.print(f"Relatório: {escape(str(destino))}")
    if langsmith and chave is not None:
        url = ls.enviar_avaliacao(
            f"radar-matriculas-{carimbo}",
            resultado.entradas,
            resultado.metricas,
            api_key=chave,
            avisar=lambda aviso: console.print(f"Aviso: {escape(aviso)}"),
        )
        console.print(escape(url) if url else AVISO_LANGSMITH_INDISPONIVEL)
    console.print(LEMBRETE_IA)
    console.print(AVISO_ESTUDO)
