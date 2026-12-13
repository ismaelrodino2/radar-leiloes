from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.modelos import VisitaModelo
from radar.adapters.banco.repositorio import criar_anotacao
from radar.cli.main import app
from radar.core.anotacoes import Ocupacao
from radar.core.estado import StatusVisita
from radar.core.textos import FICA_COM_VOCE
from radar.servicos.verificacao import registrar_visita
from tests.cli import _env, runner
from tests.fabricas import AGORA, LINHA_OK, _coletar_arquivo, _preparar, visita
from tests.paginas import LINKS_SFI, PAGINA_GRAVAME_COMPRADOR, PAGINA_SEM_ONUS

TEXTO = PAGINA_SEM_ONUS + "RUA EXEMPLO. " * 100
TAMANHO = str(len(TEXTO))


def _gravar(fabrica: sessionmaker[Session], tmp_path: Path) -> tuple[int, int]:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    primeira = registrar_visita(fabrica, visita(texto=TEXTO), AGORA)
    segunda = registrar_visita(
        fabrica,
        visita(status=StatusVisita.ERRO, texto="", erro="tempo esgotado"),
        AGORA + timedelta(minutes=1),
    )
    return primeira.id, segunda.id


def test_visitas_lista_da_mais_recente_para_a_mais_antiga(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _gravar(fabrica, tmp_path)
    r = runner.invoke(app, ["visitas"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "1000000000001" in r.output
    assert r.output.index("erro") < r.output.index("ok")
    assert TAMANHO in r.output  # tamanho do texto da primeira visita
    assert "Estudo e triagem" in r.output


def test_visitas_respeita_o_limite(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _gravar(fabrica, tmp_path)
    r = runner.invoke(app, ["visitas", "--limite", "1"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "erro" in r.output and TAMANHO not in r.output


def test_visitas_sem_nenhuma(fabrica: sessionmaker[Session], url_teste: str) -> None:
    r = runner.invoke(app, ["visitas"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "Nenhuma visita no banco ainda." in r.output


def test_visitas_texto_imprime_o_texto_bruto(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    primeira, _ = _gravar(fabrica, tmp_path)
    r = runner.invoke(app, ["visitas", "texto", str(primeira)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert r.output == TEXTO + "\n"


def test_visitas_texto_id_desconhecido(fabrica: sessionmaker[Session], url_teste: str) -> None:
    r = runner.invoke(app, ["visitas", "texto", "999"], env=_env(url_teste))
    assert r.exit_code == 1 and "Visita 999 não encontrada no banco." in r.output


def test_reprocessar_conta_as_visitas_e_as_mudancas(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    registrar_visita(fabrica, visita(status=StatusVisita.DESAFIO), AGORA + timedelta(minutes=1))
    r = runner.invoke(app, ["visitas", "reprocessar"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "1 visitas reprocessadas, 0 mudaram de resultado." in r.output
    # a visita ganha uma leitura velha; o reprocessamento a corrige
    with fabrica.begin() as s:
        s.execute(
            update(VisitaModelo)
            .where(VisitaModelo.status == "ok")
            .values(texto=PAGINA_GRAVAME_COMPRADOR)
        )
    r = runner.invoke(app, ["visitas", "reprocessar"], env=_env(url_teste))
    assert "1 visitas reprocessadas, 1 mudaram de resultado." in r.output
    with fabrica() as s:
        assert s.scalars(
            select(VisitaModelo.reprocessada_em).where(VisitaModelo.status == "ok")
        ).one()


def test_funil_mostra_o_estado_de_quem_foi_visitado(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    outra = LINHA_OK.replace("1000000000001", "1000000000002")
    _preparar(fabrica, tmp_path, [LINHA_OK, outra])
    registrar_visita(
        fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), datetime.now(UTC)
    )
    r = runner.invoke(app, ["funil"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "Estado" in r.output
    visitado = next(x for x in r.output.splitlines() if "1000000000001" in x)
    nao_visitado = next(x for x in r.output.splitlines() if "1000000000002" in x)
    assert "red flag" in visitado
    assert "a verificar" in nao_visitado


def test_funil_rotula_verificacao_antiga(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    velha = datetime.now(UTC) - timedelta(days=40)
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), velha)
    r = runner.invoke(app, ["funil"], env=_env(url_teste))
    linha = " ".join(r.output.split())
    assert "verificado*" in linha and "(antiga)" in linha
    assert "verificado* = verificado pelo radar" in linha


def test_funil_diz_o_que_continua_com_o_usuario(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = runner.invoke(app, ["funil"], env=_env(url_teste))
    assert " ".join(FICA_COM_VOCE.split()) in " ".join(r.output.split())
    assert "perfeito" not in r.output


def test_funil_mostra_alerta_da_pagina_em_regra_desligada(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    """Agressivo desliga o gravame: o achado da página vira alerta, não some (spec 8.3)."""
    _preparar(fabrica, tmp_path, [LINHA_OK])
    assert runner.invoke(app, ["perfil", "agressivo"], env=_env(url_teste)).exit_code == 0
    registrar_visita(
        fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), datetime.now(UTC)
    )
    r = runner.invoke(app, ["funil"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    linha = next(x for x in r.output.splitlines() if "1000000000001" in x)
    assert "verificado*" in linha and "gravame" in linha


def test_funil_avisa_que_os_dados_mudaram_depois_da_visita(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    agora = datetime.now(UTC)
    _preparar(fabrica, tmp_path, [LINHA_OK], agora - timedelta(hours=3))
    registrar_visita(
        fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), agora - timedelta(hours=2)
    )
    mudou = LINHA_OK.replace("150.000,00", "149.000,00")
    _coletar_arquivo(fabrica, tmp_path, [mudou], agora - timedelta(hours=1))
    r = runner.invoke(app, ["funil"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    # A coluna Estado dobra o texto: cada pedaço fica numa linha da mesma linha da tabela.
    palavras = r.output.split()
    assert "verificado*" in palavras and "(dados" in palavras and "mudaram)" in palavras


def _anotar_ocupado(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        criar_anotacao(
            s, "1000000000001", date(2026, 12, 12), "morador", Ocupacao.OCUPADO, datetime.now(UTC)
        )


def test_funil_mostra_alerta_da_anotacao_em_regra_desligada(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    assert runner.invoke(app, ["perfil", "agressivo"], env=_env(url_teste)).exit_code == 0
    _anotar_ocupado(fabrica)
    r = runner.invoke(app, ["funil"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    linha = next(x for x in r.output.splitlines() if "1000000000001" in x)
    assert "ocupado" in linha


def test_funil_diz_qual_regra_deu_red_flag(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _anotar_ocupado(fabrica)
    r = runner.invoke(app, ["funil"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    # A coluna Estado é estreita: o nome da regra dobra para a linha de baixo da mesma linha.
    linhas = r.output.splitlines()
    i = next(n for n, x in enumerate(linhas) if "1000000000001" in x)
    assert "red flag:" in linhas[i] and "ocupado" in " ".join(linhas[i : i + 3])
