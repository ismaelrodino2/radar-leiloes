import hashlib
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_nova_versao,
    historico_do_imovel,
    imoveis_ativos,
    ultima_versao,
    ultimas_coletas,
)
from radar.adapters.download_caixa import ErroDownload
from radar.core.coleta import OrigemColeta, VersaoCsv
from radar.core.historico import Diferencas
from radar.servicos.coleta import (
    PAUSA_ENTRE_ESTADOS,
    ColetaAdiada,
    RelatorioColeta,
    ResultadoEstado,
    coletar_estados,
    executar_coleta,
)
from tests.fabricas import LINHA_OK, gravar_do_mega, montar_csv
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO

AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)
CSV = montar_csv(LINHA_OK)


def _coletar(
    fabrica: sessionmaker[Session],
    dados: Path,
    resposta: bytes | Exception,
    origem: OrigemColeta = OrigemColeta.DOWNLOAD,
    agora: datetime = AGORA,
    uf: str | None = "RS",
) -> RelatorioColeta:
    def obter() -> bytes:
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    if origem == OrigemColeta.ARQUIVO:
        uf = None
    return executar_coleta(fabrica, obter, origem, dados, agora, HORA, uf, MUNICIPIOS_EXEMPLO)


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
        versao = ultima_versao(s, "RS")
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
        assert ultima_versao(s, "RS") is None and len(ultimas_coletas(s)) == 1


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
        versao = ultima_versao(s, "RS")
        assert versao is not None and versao.data_geracao == "12/12/2026"
    assert not (
        tmp_path / "caixa" / "versoes" / f"{hashlib.sha256(antigo).hexdigest()}.csv"
    ).exists()


LINHA_SP = LINHA_OK.replace("1000000000001", "2000000000001").replace(";RS ;", ";SP ;")
CSV_SP = montar_csv(LINHA_SP)


def test_coleta_de_sp_nao_mexe_no_rs(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, CSV)
    rel = _coletar(fabrica, tmp_path, CSV_SP, agora=AGORA + timedelta(hours=2), uf="SP")
    assert rel.registro.resultado == "nova_versao" and rel.registro.uf == "SP"
    assert (rel.registro.entraram, rel.registro.sairam) == (1, 0)
    with fabrica() as s:
        assert set(imoveis_ativos(s, "RS")) == {"1000000000001"}
        assert set(imoveis_ativos(s, "SP")) == {"2000000000001"}
        assert set(imoveis_ativos(s)) == {"1000000000001", "2000000000001"}
        versao = ultima_versao(s, "SP")
        assert versao is not None and versao.uf == "SP"
        rs = ultima_versao(s, "RS")
        assert rs is not None and rs.uf == "RS"


def test_numero_com_outra_uf(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, CSV)
    de_sp = montar_csv(LINHA_OK.replace(";RS ;", ";SP ;"))
    rel = _coletar(fabrica, tmp_path, de_sp, agora=AGORA + timedelta(hours=2), uf="SP")
    assert rel.registro.resultado == "falha"
    assert "imóvel 1000000000001 já está guardado como RS; nada foi alterado" in (
        rel.registro.erro or ""
    )
    with fabrica() as s:
        assert set(imoveis_ativos(s, "RS")) == {"1000000000001"}
        assert imoveis_ativos(s, "SP") == {}
        assert ultima_versao(s, "SP") is None
    assert not (
        tmp_path / "caixa" / "versoes" / f"{hashlib.sha256(de_sp).hexdigest()}.csv"
    ).exists()


def test_csv_de_outra_uf_do_esperado(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    rel = _coletar(fabrica, tmp_path, CSV_SP, uf="RS")
    assert rel.registro.resultado == "falha"
    assert "CSV de SP, esperado RS; nada foi alterado" in (rel.registro.erro or "")
    with fabrica() as s:
        assert imoveis_ativos(s) == {}


def test_mesmo_hash_por_estado(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    hash_ = hashlib.sha256(CSV).hexdigest()
    outro_estado = VersaoCsv(hash_, "11/12/2026", f"caixa/versoes/{hash_}.csv", AGORA, "SP")
    with fabrica.begin() as s:
        gravar_nova_versao(s, outro_estado, Diferencas((), (), (), (), 0))
    rel = _coletar(fabrica, tmp_path, CSV, agora=AGORA + timedelta(hours=2))
    assert rel.registro.resultado == "nova_versao"
    rel = _coletar(fabrica, tmp_path, CSV, agora=AGORA + timedelta(hours=4))
    assert rel.registro.resultado == "sem_mudanca" and rel.registro.uf == "RS"


def test_cidades_sem_par(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    com_par = LINHA_OK.replace("PORTO ALEGRE", "VILA AURORA")
    sem_par = LINHA_OK.replace("1000000000001", "1000000000002").replace(
        "PORTO ALEGRE", "INEXISTENTE"
    )
    rel = _coletar(fabrica, tmp_path, montar_csv(com_par, sem_par))
    assert rel.cidades_sem_par == {"INEXISTENTE": 1} and rel.registro.entraram == 2
    with fabrica() as s:
        assert set(imoveis_ativos(s)) == {"1000000000001", "1000000000002"}


def test_bloqueio_de_um_estado_adia_os_outros(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path, CSV)
    _coletar(
        fabrica,
        tmp_path,
        ErroDownload("status 302", status_http=302),
        agora=AGORA + timedelta(hours=3),
        uf="SC",
    )
    with pytest.raises(ColetaAdiada) as adiada:
        _coletar(fabrica, tmp_path, CSV_SP, agora=AGORA + timedelta(hours=3, minutes=20), uf="SP")
    assert adiada.value.liberada_em == AGORA + timedelta(hours=4)
    rel = _coletar(fabrica, tmp_path, CSV_SP, agora=AGORA + timedelta(hours=4), uf="SP")
    assert rel.registro.resultado == "nova_versao"


def test_intervalo_conta_por_estado(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, CSV)
    rel = _coletar(fabrica, tmp_path, CSV_SP, agora=AGORA + timedelta(minutes=5), uf="SP")
    assert rel.registro.resultado == "nova_versao"
    with pytest.raises(ColetaAdiada):
        _coletar(fabrica, tmp_path, CSV, agora=AGORA + timedelta(minutes=30))


LINHA_SC = LINHA_OK.replace("1000000000001", "3000000000001").replace(";RS ;", ";SC ;")
CSVS = {"RS": CSV, "SC": montar_csv(LINHA_SC), "SP": CSV_SP}


def _rodada(
    fabrica: sessionmaker[Session],
    dados: Path,
    ufs: list[str],
    respostas: Mapping[str, bytes | Exception],
    agora: datetime = AGORA,
) -> tuple[list[ResultadoEstado], list[str], list[timedelta]]:
    baixados: list[str] = []
    esperas: list[timedelta] = []

    def baixar(uf: str) -> bytes:
        baixados.append(uf)
        resposta = respostas[uf]
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    resultados = coletar_estados(
        fabrica, baixar, ufs, MUNICIPIOS_EXEMPLO, dados, lambda: agora, HORA, esperas.append
    )
    return resultados, baixados, esperas


def test_rodada_para_no_bloqueio(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    resultados, baixados, _ = _rodada(
        fabrica,
        tmp_path,
        ["SP", "RS", "SC"],
        {"RS": CSV, "SC": ErroDownload("status 302", status_http=302), "SP": CSV_SP},
    )
    assert baixados == ["RS", "SC"]
    assert [r.uf for r in resultados] == ["RS", "SC", "SP"]
    assert [r.pulado_por_bloqueio for r in resultados] == [False, False, True]
    assert resultados[2].relatorio is None
    assert (
        resultados[1].relatorio is not None and resultados[1].relatorio.registro.status_http == 302
    )
    with fabrica() as s:
        assert set(imoveis_ativos(s, "RS")) == {"1000000000001"}
        assert imoveis_ativos(s, "SP") == {}


def test_pausa_entre_downloads(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    resultados, baixados, esperas = _rodada(fabrica, tmp_path, ["RS", "SC", "SP"], CSVS)
    assert baixados == ["RS", "SC", "SP"]
    assert esperas == [PAUSA_ENTRE_ESTADOS, PAUSA_ENTRE_ESTADOS]
    assert timedelta(seconds=60) == PAUSA_ENTRE_ESTADOS
    assert all(r.relatorio is not None for r in resultados)


def test_falha_que_nao_e_bloqueio_segue(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    resultados, baixados, _ = _rodada(
        fabrica, tmp_path, ["RS", "SC"], {"RS": b"isto nao e um csv", "SC": CSVS["SC"]}
    )
    assert baixados == ["RS", "SC"]
    assert [r.relatorio.registro.resultado for r in resultados if r.relatorio] == [
        "falha",
        "nova_versao",
    ]
    assert not any(r.pulado_por_bloqueio for r in resultados)


def test_estado_adiado_nao_baixa_nem_espera(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, CSV)
    resultados, baixados, esperas = _rodada(
        fabrica,
        tmp_path,
        ["RS", "SC"],
        CSVS,
        agora=AGORA + timedelta(minutes=10),
    )
    assert baixados == ["SC"] and esperas == []
    assert resultados[0].relatorio is None
    assert resultados[0].adiada_ate == AGORA + HORA and not resultados[0].adiada_por_bloqueio
    assert resultados[1].adiada_ate is None


def test_adiada_por_bloqueio_antigo(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, ErroDownload("status 302", status_http=302), uf="SC")
    resultados, baixados, _ = _rodada(
        fabrica, tmp_path, ["RS"], CSVS, agora=AGORA + timedelta(minutes=10)
    )
    assert baixados == []
    assert resultados[0].adiada_ate == AGORA + HORA and resultados[0].adiada_por_bloqueio


def _linhas(quantas: int) -> list[str]:
    return [LINHA_OK.replace("1000000000001", f"10000000{n:05d}") for n in range(quantas)]


def _csv_de(data: str, *linhas: str) -> bytes:
    return montar_csv(*linhas).replace(b"11/12/2026", data.encode())


def test_copia_do_github_nao_espera_intervalo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path, ErroDownload("status 302", status_http=302))
    rel = _coletar(fabrica, tmp_path, CSV, OrigemColeta.GITHUB, AGORA + timedelta(minutes=1))
    assert rel.registro.resultado == "nova_versao" and rel.registro.origem == "github"
    assert rel.registro.status_http == 200


@pytest.mark.parametrize("data", ["11/12/2026", "10/12/2026"])
def test_copia_do_github_igual_ou_mais_velha_e_sem_mudanca(
    fabrica: sessionmaker[Session], tmp_path: Path, data: str
) -> None:
    _coletar(fabrica, tmp_path, CSV)
    velha = _csv_de(data, *_linhas(3))
    rel = _coletar(fabrica, tmp_path, velha, OrigemColeta.GITHUB, AGORA + HORA)
    assert rel.registro.resultado == "sem_mudanca" and rel.registro.erro is None
    with fabrica() as s:
        assert set(imoveis_ativos(s)) == {"1000000000001"}


def test_copia_do_github_cortada_e_recusada(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _coletar(fabrica, tmp_path, montar_csv(*_linhas(20)))
    cortada = _csv_de("12/12/2026", *_linhas(9))
    rel = _coletar(fabrica, tmp_path, cortada, OrigemColeta.GITHUB, AGORA + HORA)
    assert rel.registro.resultado == "falha"
    assert rel.registro.erro == (
        "a lista veio com 9 imóveis e a guardada tem 20: parece cortada; nada foi alterado"
    )
    with fabrica() as s:
        assert len(imoveis_ativos(s)) == 20
    metade = _csv_de("12/12/2026", *_linhas(10))
    rel = _coletar(fabrica, tmp_path, metade, OrigemColeta.GITHUB, AGORA + 2 * HORA)
    assert rel.registro.resultado == "nova_versao" and rel.registro.sairam == 10


def test_coleta_da_caixa_nao_tira_lote_do_mega(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    gravar_do_mega(fabrica, AGORA, "MEGA-1")
    rel = _coletar(fabrica, tmp_path, CSV)
    assert (rel.registro.entraram, rel.registro.sairam) == (1, 0)
    with fabrica() as s:
        assert set(imoveis_ativos(s, "RS")) == {"1000000000001", "MEGA-1"}


def test_lista_do_mega_nao_tira_imovel_da_caixa(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path, CSV)
    gravar_do_mega(fabrica, AGORA + timedelta(hours=1), "MEGA-1")
    gravar_do_mega(fabrica, AGORA + timedelta(hours=2))
    with fabrica() as s:
        assert set(imoveis_ativos(s, "RS")) == {"1000000000001"}


def test_lotes_do_mega_nao_fazem_a_lista_da_caixa_parecer_cortada(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path, CSV, OrigemColeta.GITHUB)
    gravar_do_mega(fabrica, AGORA, *(f"MEGA-{n}" for n in range(40)))
    outro_dia = CSV.replace(b"11/12/2026", b"12/12/2026")
    rel = _coletar(
        fabrica, tmp_path, outro_dia, OrigemColeta.GITHUB, agora=AGORA + timedelta(days=1)
    )
    assert rel.registro.resultado == "nova_versao"
