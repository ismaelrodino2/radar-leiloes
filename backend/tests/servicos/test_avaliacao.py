from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import gravar_documento
from radar.core.achados import Informativo
from radar.core.coleta import OrigemColeta
from radar.core.configuracao import Configuracao
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from radar.core.edital import DadosEdital
from radar.servicos.avaliacao import avaliar_ativos, avaliar_com_estado
from radar.servicos.coleta import executar_coleta
from tests.fabricas import LINHA_OK, custos, montar_csv, preferencias, regras

AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)


def test_avalia_so_os_ativos(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    executar_coleta(
        fabrica, lambda: montar_csv(LINHA_OK), OrigemColeta.ARQUIVO, tmp_path, AGORA, HORA
    )
    with fabrica() as s:
        av = avaliar_ativos(s, Configuracao(preferencias(), custos(), regras()))
    assert av is not None and av.data_geracao == "11/12/2026"
    assert [r.imovel.numero for r in av.resultados] == ["1000000000001"]


def test_sem_coleta_devolve_none(fabrica: sessionmaker[Session]) -> None:
    with fabrica() as s:
        assert avaliar_ativos(s, Configuracao(preferencias(), custos(), regras())) is None


SP = ZoneInfo("America/Sao_Paulo")


def _coletar(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    executar_coleta(
        fabrica, lambda: montar_csv(LINHA_OK), OrigemColeta.ARQUIVO, tmp_path, AGORA, HORA
    )


def _gravar(fabrica: sessionmaker[Session], **campos: Any) -> None:
    base: dict[str, Any] = {
        "numero": "1000000000001",
        "tipo": TipoDocumento.MATRICULA,
        "url": "https://exemplo.test/d.pdf",
        "status": StatusDocumento.BAIXADO,
        "tentado_em": AGORA,
    }
    with fabrica.begin() as s:
        gravar_documento(s, RegistroDocumento(**{**base, **campos}))


def _avaliar(fabrica: sessionmaker[Session], agora: datetime = AGORA) -> Any:
    with fabrica() as s:
        [a] = avaliar_com_estado(s, Configuracao(preferencias(), custos(), regras()), agora)
    return a


def test_sem_documentos_nao_ha_status_nem_edital(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    a = _avaliar(fabrica)
    assert a.status_matricula is None and a.edital is None


def test_avaliado_traz_status_da_matricula_e_dados_do_edital(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    _gravar(fabrica, status=StatusDocumento.INDISPONIVEL)
    dados = DadosEdital(
        datetime(2027, 1, 15, 10, 0, tzinfo=SP), None, "www.leiloeiro-exemplo.com.br", None
    )
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    a = _avaliar(fabrica)
    assert a.status_matricula is StatusDocumento.INDISPONIVEL
    assert a.edital == dados
    assert Informativo.LEILAO_ENCERRADO not in a.resultado.informativos


def test_leilao_encerrado_entra_nos_informativos(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    dados = DadosEdital(
        datetime(2026, 11, 1, 10, 0, tzinfo=SP),
        datetime(2026, 11, 15, 10, 0, tzinfo=SP),
        None,
        None,
    )
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    a = _avaliar(fabrica)
    assert Informativo.LEILAO_ENCERRADO in a.resultado.informativos
    # antes da 2ª data, o leilão ainda não acabou
    assert (
        Informativo.LEILAO_ENCERRADO
        not in _avaliar(fabrica, datetime(2026, 11, 10, tzinfo=UTC)).resultado.informativos
    )


def test_edital_com_erro_nao_conta_como_dados(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, status=StatusDocumento.ERRO, erro="x")
    assert _avaliar(fabrica).edital is None


def test_quem_saiu_da_lista_nao_recebe_leilao_encerrado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    outra = LINHA_OK.replace("1000000000001", "1000000000002")
    _coletar(fabrica, tmp_path)
    executar_coleta(
        fabrica, lambda: montar_csv(outra), OrigemColeta.ARQUIVO, tmp_path, AGORA + 2 * HORA, HORA
    )
    dados = DadosEdital(
        datetime(2026, 11, 1, 10, 0, tzinfo=SP),
        datetime(2026, 11, 15, 10, 0, tzinfo=SP),
        None,
        None,
    )
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    with fabrica() as s:
        [a, b] = avaliar_com_estado(
            s, Configuracao(preferencias(), custos(), regras()), AGORA + 3 * HORA
        )
    assert a.resultado.imovel.numero == "1000000000001"
    assert a.edital == dados  # os dados continuam à mostra
    assert Informativo.LEILAO_ENCERRADO not in a.resultado.informativos
    assert b.edital is None


def test_erro_novo_nao_esconde_os_dados_do_ultimo_edital_baixado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    dados = DadosEdital(datetime(2027, 1, 15, 10, 0, tzinfo=SP), None, None, "LEILOEIRO EXEMPLO")
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    _gravar(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        status=StatusDocumento.ERRO,
        erro="x",
        tentado_em=AGORA + timedelta(hours=30),
    )
    assert _avaliar(fabrica).edital == dados
