import hashlib
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    historico_do_imovel,
    imoveis_ativos,
    ultima_versao,
    ultimas_coletas,
)
from radar.adapters.download_caixa import ErroDownload
from radar.core.coleta import OrigemColeta
from radar.servicos.coleta import ColetaAdiada, RelatorioColeta, executar_coleta
from tests.fabricas import LINHA_OK, montar_csv

AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)
CSV = montar_csv(LINHA_OK)


def _coletar(
    fabrica: sessionmaker[Session],
    dados: Path,
    resposta: bytes | Exception,
    origem: OrigemColeta = OrigemColeta.DOWNLOAD,
    agora: datetime = AGORA,
) -> RelatorioColeta:
    def obter() -> bytes:
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    return executar_coleta(fabrica, obter, origem, dados, agora, HORA)


def test_primeira_coleta_grava_versao_imoveis_e_copia(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    rel = _coletar(fabrica, tmp_path, CSV)
    hash_ = hashlib.sha256(CSV).hexdigest()
    assert rel.registro.resultado == "nova_versao"
    assert (rel.registro.entraram, rel.registro.sairam, rel.registro.alterados) == (1, 0, 0)
    assert rel.registro.status_http == 200 and rel.registro.hash_csv == hash_
    assert (tmp_path / "caixa" / "versoes" / f"{hash_}.csv").read_bytes() == CSV
    with fabrica() as s:
        versao = ultima_versao(s)
        assert versao is not None and versao.arquivo == f"caixa/versoes/{hash_}.csv"


def test_mesmo_arquivo_nao_muda_nada(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, CSV)
    rel = _coletar(fabrica, tmp_path, CSV, agora=AGORA + timedelta(hours=6))
    assert rel.registro.resultado == "sem_mudanca"
    assert rel.registro.hash_csv == hashlib.sha256(CSV).hexdigest()
    with fabrica() as s:
        assert len(ultimas_coletas(s)) == 2
        assert len(historico_do_imovel(s, "1000000000001")) == 1


def test_so_a_data_de_geracao_mudou(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, CSV)
    outro_dia = CSV.replace(b"11/12/2026", b"12/12/2026")
    rel = _coletar(fabrica, tmp_path, outro_dia, agora=AGORA + timedelta(hours=6))
    assert rel.registro.resultado == "nova_versao"
    assert (rel.registro.entraram, rel.registro.sairam, rel.registro.alterados) == (0, 0, 0)
    with fabrica() as s:
        assert len(historico_do_imovel(s, "1000000000001")) == 1


def test_redirecionamento_vira_falha_com_status(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path, CSV)
    rel = _coletar(
        fabrica,
        tmp_path,
        ErroDownload("status 302", status_http=302),
        agora=AGORA + timedelta(hours=6),
    )
    assert rel.registro.resultado == "falha" and rel.registro.status_http == 302
    with fabrica() as s:
        assert "1000000000001" in imoveis_ativos(s)


def test_download_cedo_demais_e_adiado(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, ErroDownload("status 302", status_http=302))
    with pytest.raises(ColetaAdiada) as adiada:
        _coletar(fabrica, tmp_path, CSV, agora=AGORA + timedelta(minutes=30))
    assert adiada.value.liberada_em == AGORA + HORA
    with fabrica() as s:
        assert len(ultimas_coletas(s)) == 1


def test_arquivo_local_ignora_o_intervalo(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, ErroDownload("status 302", status_http=302))
    rel = _coletar(fabrica, tmp_path, CSV, OrigemColeta.ARQUIVO, AGORA + timedelta(minutes=1))
    assert rel.registro.resultado == "nova_versao" and rel.registro.status_http is None


def test_csv_invalido_vira_falha(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    rel = _coletar(fabrica, tmp_path, b"lixo", OrigemColeta.ARQUIVO)
    assert rel.registro.resultado == "falha" and "não parece o CSV" in (rel.registro.erro or "")


def test_lista_vazia_nao_tira_ninguem(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, CSV)
    rel = _coletar(fabrica, tmp_path, montar_csv(), agora=AGORA + timedelta(hours=6))
    assert rel.registro.resultado == "falha" and "nenhum imóvel" in (rel.registro.erro or "")
    with fabrica() as s:
        assert "1000000000001" in imoveis_ativos(s)


def test_numero_repetido_e_contado(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    rel = _coletar(fabrica, tmp_path, montar_csv(LINHA_OK, LINHA_OK))
    assert rel.registro.entraram == 1 and rel.duplicados == 1


def test_erro_do_banco_desfaz_a_versao(
    fabrica: sessionmaker[Session], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def quebra(*args: Any, **kwargs: Any) -> None:
        raise SQLAlchemyError("simulado\n[SQL: insert ...]")

    monkeypatch.setattr("radar.servicos.coleta.gravar_nova_versao", quebra)
    rel = _coletar(fabrica, tmp_path, CSV)
    assert rel.registro.resultado == "falha" and "simulado" in (rel.registro.erro or "")
    assert "[SQL" not in (rel.registro.erro or "")
    with fabrica() as s:
        assert ultima_versao(s) is None and len(ultimas_coletas(s)) == 1


def test_erro_de_rede_vira_falha_sem_status(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    rel = _coletar(fabrica, tmp_path, ErroDownload("sem rede"))
    assert rel.registro.resultado == "falha" and rel.registro.status_http is None


def test_se_registrar_a_falha_tambem_falha_sobe_o_erro_original(
    fabrica: sessionmaker[Session], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def quebra_versao(*args: Any, **kwargs: Any) -> None:
        raise SQLAlchemyError("original")

    def quebra_registro(*args: Any, **kwargs: Any) -> None:
        raise SQLAlchemyError("segundo")

    monkeypatch.setattr("radar.servicos.coleta.gravar_nova_versao", quebra_versao)
    monkeypatch.setattr("radar.servicos.coleta.registrar_coleta", quebra_registro)
    with pytest.raises(SQLAlchemyError, match="original"):
        _coletar(fabrica, tmp_path, CSV)


def test_csv_mais_antigo_que_a_ultima_versao_e_recusado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    novo = CSV.replace(b"11/12/2026", b"12/12/2026")
    _coletar(fabrica, tmp_path, novo)
    antigo = montar_csv(LINHA_OK.replace("1000000000001", "1000000000002")).replace(
        b"12/12/2026", b"11/12/2026"
    )
    rel = _coletar(fabrica, tmp_path, antigo, OrigemColeta.ARQUIVO, AGORA + timedelta(hours=6))
    assert rel.registro.resultado == "falha"
    assert "mais antigo" in (rel.registro.erro or "")
    assert "11/12/2026" in (rel.registro.erro or "") and "12/12/2026" in (rel.registro.erro or "")
    with fabrica() as s:
        assert set(imoveis_ativos(s)) == {"1000000000001"}
        versao = ultima_versao(s)
        assert versao is not None and versao.data_geracao == "12/12/2026"
    assert not (
        tmp_path / "caixa" / "versoes" / f"{hashlib.sha256(antigo).hexdigest()}.csv"
    ).exists()
