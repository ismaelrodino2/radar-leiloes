from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ler_medicao
from radar.adapters.mapas.carga import PREFIXO_IPEA, registrar_fonte
from radar.core.localizacao import Medicao, Ponto, PrecisaoEndereco
from radar.servicos.localizacao import ResumoLocalizacao, localizar, medir_endereco
from tests.fabricas import LINHA_OK, _coletar_arquivo
from tests.mapas_exemplo import CIDADE, PONTO, carregar_exemplo


def test_mede_pelo_numero(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        medicao = medir_endereco(c, "RS", CIDADE, "CENTRO", "R. DAS FLORES, N. 10, APTO 1")
    assert medicao.precisao is PrecisaoEndereco.NUMERO
    assert medicao.ponto == PONTO
    assert medicao.sinais is not None
    assert medicao.sinais.comercio == 12


def test_ponto_dado_pula_o_endereco(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        medicao = medir_endereco(c, "RS", CIDADE, "CENTRO", "", Ponto(-51.2, -29.999))
    assert medicao.precisao is PrecisaoEndereco.NUMERO
    assert medicao.sinais is not None
    assert medicao.sinais.distancia_vila_m == 0


def test_cidade_desconhecida_nao_acha(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        medicao = medir_endereco(
            c, "RS", "CIDADE QUE NAO EXISTE", "CENTRO", "RUA DAS FLORES, N. 10"
        )
    assert medicao == Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)


def test_imovel_de_sp_fica_nao_achado(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        medicao = medir_endereco(c, "SP", CIDADE, "CENTRO", "R. DAS FLORES, N. 10, APTO 1")
    assert medicao == Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)


def test_localizar_nao_mede_imovel_de_sp_no_mapa_do_rs(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES.replace(";RS ;", ";SP ;")], AGORA)
    resumo = localizar(fabrica, AGORA)
    assert resumo.por_precisao == {PrecisaoEndereco.NAO_ACHADO: 1}


def test_rua_desconhecida_nao_acha(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        medicao = medir_endereco(c, "RS", CIDADE, "CENTRO", "RUA QUE NAO EXISTE, N. 10")
    assert medicao == Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)


AGORA = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
LINHA_FLORES = (
    LINHA_OK.replace("PORTO ALEGRE", CIDADE)
    .replace("SÃO JOÃO", "CENTRO")
    .replace("RUA EXEMPLO, N. 10", "RUA DAS FLORES, N. 10")
)
LINHA_SEM_RUA = LINHA_FLORES.replace("1000000000001", "1000000000002").replace(
    "RUA DAS FLORES, N. 10", "RUA QUE NAO EXISTE, N. 5"
)


def test_localizar_mede_os_imoveis(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, LINHA_SEM_RUA], AGORA)
    resumo = localizar(fabrica, AGORA)
    assert resumo == ResumoLocalizacao(
        medidos=2,
        ja_medidos=0,
        por_precisao={PrecisaoEndereco.NUMERO: 1, PrecisaoEndereco.NAO_ACHADO: 1},
        faltam_fontes=(),
    )
    with fabrica() as s:
        medicao = ler_medicao(s, "1000000000001")
    assert medicao is not None
    assert medicao.ponto == PONTO


def test_localizar_de_novo_so_mede_o_que_mudou(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, LINHA_SEM_RUA], AGORA)
    localizar(fabrica, AGORA)
    assert localizar(fabrica, AGORA).ja_medidos == 2
    mudou = LINHA_SEM_RUA.replace("RUA QUE NAO EXISTE, N. 5", "RUA DAS FLORES, N. 12")
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, mudou], AGORA + timedelta(days=1))
    resumo = localizar(fabrica, AGORA)
    assert (resumo.medidos, resumo.ja_medidos) == (1, 1)
    assert resumo.por_precisao == {PrecisaoEndereco.NUMERO: 1}


def test_mapas_novos_ou_todos_medem_tudo_de_novo(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, LINHA_SEM_RUA], AGORA)
    localizar(fabrica, AGORA)
    assert localizar(fabrica, AGORA, todos=True).medidos == 2
    with mapas_vazios.begin() as c:
        registrar_fonte(c, "comercio", "sul-latest.osm.pbf", 1, AGORA + timedelta(days=30))
    assert localizar(fabrica, AGORA).medidos == 2


def test_sem_mapas_nao_mede(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path, sem=("enderecos", "municipios"))
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES], AGORA)
    resumo = localizar(fabrica, AGORA)
    assert resumo.faltam_fontes == ("enderecos", "municipios")
    assert resumo.medidos == 0
    with fabrica() as s:
        assert ler_medicao(s, "1000000000001") is None


def _enderecos_da_copia(engine: Engine) -> None:
    with engine.begin() as c:
        registrar_fonte(c, "enderecos", f"{PREFIXO_IPEA}cnefe.parquet", 1, AGORA)


def test_endereco_achado_na_copia_do_ipea_fica_marcado(
    mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.connect() as c:
        assert not medir_endereco(
            c, "RS", CIDADE, "CENTRO", "R. DAS FLORES, N. 10"
        ).enderecos_reserva
    _enderecos_da_copia(mapas_vazios)
    with mapas_vazios.connect() as c:
        assert medir_endereco(c, "RS", CIDADE, "CENTRO", "R. DAS FLORES, N. 10").enderecos_reserva
        dado = medir_endereco(c, "RS", CIDADE, "CENTRO", "", Ponto(-51.2, -29.999))
    assert not dado.enderecos_reserva


def test_marca_da_copia_e_gravada_na_medicao(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _enderecos_da_copia(mapas_vazios)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES], AGORA)
    localizar(fabrica, AGORA)
    with fabrica() as s:
        medicao = ler_medicao(s, "1000000000001")
    assert medicao is not None
    assert medicao.enderecos_reserva
