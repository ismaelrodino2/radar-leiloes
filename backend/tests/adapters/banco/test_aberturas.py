from datetime import timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.modelos import VisitaModelo
from radar.adapters.banco.repositorio import (
    fotos_da_ultima_visita,
    fotos_das_ultimas_visitas,
    gravar_marcas_abertura,
    ler_marcas_abertura,
    numeros_com_evento_desde,
)
from radar.core.historico import EventoHistorico
from radar.core.inicio import MarcasAbertura
from tests.adapters.banco import T1
from tests.fabricas import AGORA, LINHA_OK, _coletar_arquivo, _preparar

NUMERO = "1000000000001"


def test_sem_abertura_le_none(fabrica: sessionmaker[Session]) -> None:
    with fabrica() as s:
        assert ler_marcas_abertura(s) is None


def test_grava_e_le_as_marcas(fabrica: sessionmaker[Session]) -> None:
    primeira = MarcasAbertura(T1, T1 - timedelta(hours=1), T1 - timedelta(days=1))
    segunda = MarcasAbertura(
        T1 + timedelta(hours=2), T1 + timedelta(hours=1), T1 - timedelta(hours=3)
    )
    with fabrica.begin() as s:
        gravar_marcas_abertura(s, primeira)
    with fabrica.begin() as s:
        gravar_marcas_abertura(s, segunda)
    with fabrica() as s:
        assert ler_marcas_abertura(s) == segunda


def test_numeros_com_evento_desde_separa_entrou_de_voltou(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    outro = LINHA_OK.replace(NUMERO, "1000000000002")
    _preparar(fabrica, tmp_path, [LINHA_OK], AGORA)
    _coletar_arquivo(fabrica, tmp_path, [outro], AGORA + timedelta(hours=2))  # o primeiro sai
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA + timedelta(hours=4))
    with fabrica() as s:
        inicio = AGORA - timedelta(hours=1)
        dois = {NUMERO, "1000000000002"}
        assert numeros_com_evento_desde(s, inicio, EventoHistorico.ENTROU) == dois
        assert numeros_com_evento_desde(s, inicio, EventoHistorico.VOLTOU) == {NUMERO}
        depois = AGORA + timedelta(hours=1)  # corta a primeira coleta
        assert numeros_com_evento_desde(s, depois, EventoHistorico.ENTROU) == {"1000000000002"}
        assert numeros_com_evento_desde(s, depois, EventoHistorico.VOLTOU) == {NUMERO}
        fim = AGORA + timedelta(hours=5)
        assert numeros_com_evento_desde(s, fim, EventoHistorico.VOLTOU) == set()


def _visita_ok(numero: str, quando: object, fotos: list[str] | None) -> VisitaModelo:
    modelo = VisitaModelo(
        numero=numero,
        visitada_em=quando,
        status="ok",
        url_final="https://venda-imoveis.caixa.gov.br/x",
        texto="t",
        links=[],
        imagens=[],
    )
    if fotos is not None:  # sem o atributo, a coluna fica NULL (um None viraria o JSON null)
        modelo.fotos = fotos
    return modelo


def test_fotos_das_ultimas_visitas_bate_com_a_de_um_imovel(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], AGORA)
    with fabrica.begin() as s:
        s.add(_visita_ok(NUMERO, AGORA + timedelta(hours=1), ["a.jpg"]))
        s.add(_visita_ok(NUMERO, AGORA + timedelta(hours=2), ["b.jpg", "c.jpg"]))
        s.add(_visita_ok(NUMERO, AGORA + timedelta(hours=3), None))  # não leu fotos
    with fabrica() as s:
        todas = fotos_das_ultimas_visitas(s)
        assert todas == {NUMERO: ("b.jpg", "c.jpg")}
        assert todas[NUMERO] == fotos_da_ultima_visita(s, NUMERO)
