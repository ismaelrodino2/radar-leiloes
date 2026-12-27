"""Medição com o mapa inventado e um geocodificador dublê: nada chama o Nominatim de verdade."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import ler_medicao
from radar.adapters.mapas.carga import registrar_fonte
from radar.adapters.nominatim import GeocoderFalhou, Nominatim, criar_cliente_nominatim
from radar.core.localizacao import Medicao, Ponto, PrecisaoEndereco
from radar.servicos.localizacao import (
    TRAVA_GEOCODIFICADOR,
    ResumoLocalizacao,
    localizar,
    medir_endereco,
)
from tests.fabricas import LINHA_OK, _coletar_arquivo, _configurar
from tests.mapas_exemplo import CIDADE, PONTO, GeocoderDuble, carregar_exemplo

AGORA = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


def test_mede_pelo_numero(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    geocoder = GeocoderDuble()
    with mapas_vazios.begin() as c:
        medicao = medir_endereco(
            c, "RS", CIDADE, "CENTRO", "R. DAS FLORES, N. 10, APTO 1", None, geocoder, AGORA
        )
    assert medicao is not None
    assert medicao.precisao is PrecisaoEndereco.NUMERO
    assert medicao.ponto == PONTO
    assert medicao.sinais is not None
    assert medicao.sinais.comercio == 12
    assert geocoder.consultas == [(10, "rua das flores", CIDADE, "RS")]


def test_so_a_rua(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.begin() as c:
        medicao = medir_endereco(
            c, "RS", CIDADE, "CENTRO", "RUA DOS IPÊS, N. 5", None, GeocoderDuble(), AGORA
        )
    assert medicao is not None
    assert (medicao.precisao, medicao.ponto) == (PrecisaoEndereco.RUA, PONTO)


def test_cada_endereco_e_consultado_uma_vez(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    geocoder = GeocoderDuble()
    for endereco in ("RUA DAS FLORES, N. 10", "R. DAS FLORES, N. 10, APTO 2", "RUA SEM MAPA, N. 1"):
        with mapas_vazios.begin() as c:
            medir_endereco(c, "RS", CIDADE, "CENTRO", endereco, None, geocoder, AGORA)
    with mapas_vazios.begin() as c:
        # Sem geocodificador, o cache responde: o "não achado" também fica guardado.
        flores = medir_endereco(c, "RS", CIDADE, "CENTRO", "RUA DAS FLORES, N. 10")
        sem_mapa = medir_endereco(c, "RS", CIDADE, "CENTRO", "RUA SEM MAPA, N. 1")
    assert len(geocoder.consultas) == 2
    assert flores is not None and flores.ponto == PONTO
    assert sem_mapa == Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)


def test_sem_cache_e_sem_geocodificador_fica_pendente(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.begin() as c:
        assert medir_endereco(c, "RS", CIDADE, "CENTRO", "RUA DAS FLORES, N. 10") is None


def test_falha_do_geocodificador_nao_guarda_nada(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.begin() as c, pytest.raises(GeocoderFalhou):
        medir_endereco(
            c, "RS", CIDADE, "CENTRO", "RUA DAS FLORES, N. 10", None, GeocoderDuble(True), AGORA
        )
    with mapas_vazios.connect() as c:
        assert c.execute(text("SELECT count(*) FROM geocodificacoes")).scalar() == 0


def test_ponto_dado_pula_o_endereco(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    with mapas_vazios.begin() as c:
        medicao = medir_endereco(c, "RS", CIDADE, "CENTRO", "", Ponto(-51.2, -29.999))
    assert medicao is not None
    assert medicao.precisao is PrecisaoEndereco.NUMERO
    assert medicao.sinais is not None
    assert medicao.sinais.distancia_vila_m == 0


def test_cidade_desconhecida_nao_acha_nem_consulta(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    geocoder = GeocoderDuble()
    with mapas_vazios.begin() as c:
        medicao = medir_endereco(
            c, "RS", "CIDADE QUE NAO EXISTE", "CENTRO", "RUA DAS FLORES, N. 10", None, geocoder
        )
    assert medicao == Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)
    assert geocoder.consultas == []


def test_imovel_de_estado_sem_mapa_nao_consulta(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    geocoder = GeocoderDuble()
    with mapas_vazios.begin() as c:
        medicao = medir_endereco(
            c, "SP", CIDADE, "CENTRO", "R. DAS FLORES, N. 10", None, geocoder, AGORA
        )
    assert medicao == Medicao(PrecisaoEndereco.NAO_ACHADO, None, None)
    assert geocoder.consultas == []


def test_com_o_nominatim_dublado_por_mock_transport(mapas_vazios: Engine, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    resposta = [
        {
            "lat": str(PONTO.lat),
            "lon": str(PONTO.lon),
            "category": "building",
            "address": {"house_number": "10", "city": CIDADE, "ISO3166-2-lvl4": "BR-RS"},
        }
    ]
    cliente = criar_cliente_nominatim(
        httpx.MockTransport(lambda _: httpx.Response(200, json=resposta))
    )
    with mapas_vazios.begin() as c:
        medicao = medir_endereco(
            c, "RS", CIDADE, "CENTRO", "RUA DAS FLORES, N. 10", None, Nominatim(cliente), AGORA
        )
    assert medicao is not None
    assert (medicao.precisao, medicao.ponto) == (PrecisaoEndereco.NUMERO, PONTO)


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
    resumo = localizar(fabrica, AGORA, geocodificador=GeocoderDuble())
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


def test_localizar_nao_mede_imovel_de_sp_no_mapa_do_rs(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES.replace(";RS ;", ";SP ;")], AGORA)
    geocoder = GeocoderDuble()
    resumo = localizar(fabrica, AGORA, geocodificador=geocoder)
    assert resumo.por_precisao == {PrecisaoEndereco.NAO_ACHADO: 1}
    assert geocoder.consultas == []


def test_localizar_de_novo_so_mede_o_que_mudou(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, LINHA_SEM_RUA], AGORA)
    geocoder = GeocoderDuble()
    localizar(fabrica, AGORA, geocodificador=geocoder)
    assert localizar(fabrica, AGORA, geocodificador=geocoder).ja_medidos == 2
    mudou = LINHA_SEM_RUA.replace("RUA QUE NAO EXISTE, N. 5", "RUA DAS FLORES, N. 12")
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, mudou], AGORA + timedelta(days=1))
    resumo = localizar(fabrica, AGORA, geocodificador=geocoder)
    assert (resumo.medidos, resumo.ja_medidos) == (1, 1)
    assert resumo.por_precisao == {PrecisaoEndereco.RUA: 1}
    assert len(geocoder.consultas) == 3


def test_mapas_novos_ou_todos_medem_tudo_sem_consultar_de_novo(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, LINHA_SEM_RUA], AGORA)
    geocoder = GeocoderDuble()
    localizar(fabrica, AGORA, geocodificador=geocoder)
    assert localizar(fabrica, AGORA, todos=True, geocodificador=geocoder).medidos == 2
    with mapas_vazios.begin() as c:
        registrar_fonte(c, "comercio", "RS", "sul-latest.osm.pbf", 1, AGORA + timedelta(days=30))
    assert localizar(fabrica, AGORA, geocodificador=geocoder).medidos == 2
    assert len(geocoder.consultas) == 2


def test_geocodificador_fora_deixa_pendente_e_avisa(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, LINHA_SEM_RUA], AGORA)
    geocoder = GeocoderDuble(falhar=True)
    resumo = localizar(fabrica, AGORA, geocodificador=geocoder)
    assert (resumo.medidos, resumo.pendentes) == (0, 2)
    assert resumo.aviso == "o Nominatim respondeu 429"
    # Para na primeira falha: não insiste com o serviço.
    assert len(geocoder.consultas) == 1
    with fabrica() as s:
        assert ler_medicao(s, "1000000000001") is None
    resumo = localizar(fabrica, AGORA, geocodificador=GeocoderDuble())
    assert (resumo.medidos, resumo.pendentes) == (2, 0)


def test_outro_processo_consultando_mede_so_o_cache(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES], AGORA)
    geocoder = GeocoderDuble()
    with mapas_vazios.connect() as outro:
        outro.execute(text("SELECT pg_advisory_lock(:id)"), {"id": TRAVA_GEOCODIFICADOR})
        resumo = localizar(fabrica, AGORA, geocodificador=geocoder)
        outro.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": TRAVA_GEOCODIFICADOR})
    assert geocoder.consultas == []
    assert resumo.pendentes == 1
    assert resumo.aviso is not None and "outro" in resumo.aviso


def test_sem_mapas_nao_mede(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path, sem=("municipios",))
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES], AGORA)
    resumo = localizar(fabrica, AGORA, geocodificador=GeocoderDuble())
    assert resumo.faltam_fontes == ("municipios",)
    assert resumo.medidos == 0
    with fabrica() as s:
        assert ler_medicao(s, "1000000000001") is None


def test_limite_de_consultas_deixa_o_resto_para_depois(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, LINHA_SEM_RUA], AGORA)
    geocoder = GeocoderDuble()
    resumo = localizar(fabrica, AGORA, geocodificador=geocoder, limite_consultas=1)
    assert (resumo.medidos, resumo.pendentes) == (1, 1)
    assert resumo.aviso == "chegou ao limite de 1 consultas ao Nominatim nesta rodada"
    assert len(geocoder.consultas) == 1
    resumo = localizar(fabrica, AGORA, geocodificador=geocoder, limite_consultas=1)
    assert (resumo.medidos, resumo.pendentes) == (1, 0)


LINHA_LONGE = (
    LINHA_FLORES.replace("1000000000001", "1000000000003")
    .replace("RUA DAS FLORES, N. 10", "RUA DAS FLORES, N. 20")
    .replace("150.000,00;187.500,00", "900.000,00;1.125.000,00")
)


def test_com_configuracao_so_procura_quem_esta_perto_de_passar(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _configurar(fabrica)
    # A cidade do mapa inventado não está na configuração: um motivo para os dois. O caro ainda
    # sai do preço e do caixa, e fica longe.
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, LINHA_LONGE], AGORA)
    geocoder = GeocoderDuble()
    resumo = localizar(fabrica, AGORA, geocodificador=geocoder)
    assert [c[0] for c in geocoder.consultas] == [10]
    assert (resumo.medidos, resumo.longe, resumo.pendentes) == (1, 1, 0)
    with fabrica() as s:
        assert ler_medicao(s, "1000000000003") is None


def test_longe_ja_no_cache_e_medido_sem_consultar(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_LONGE], AGORA)
    localizar(fabrica, AGORA, geocodificador=GeocoderDuble())
    _configurar(fabrica)
    geocoder = GeocoderDuble()
    resumo = localizar(fabrica, AGORA, todos=True, geocodificador=geocoder)
    assert geocoder.consultas == []
    assert (resumo.medidos, resumo.longe) == (1, 0)


def test_quem_esta_longe_nao_gasta_consulta_ao_banco(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    """Com o banco longe (Neon), uma consulta por imóvel parava a rodada na nuvem."""
    carregar_exemplo(mapas_vazios, tmp_path)
    _configurar(fabrica)

    def consultas_com(quantos: int) -> int:
        linhas = [
            LINHA_LONGE.replace("1000000000003", f"10000000001{n:02d}").replace(
                "N. 20", f"N. {200 + n}"
            )
            for n in range(quantos)
        ]
        _coletar_arquivo(fabrica, tmp_path, linhas, AGORA)
        feitas: list[str] = []

        def anotar(*args: object) -> None:
            feitas.append(str(args[2]))

        event.listen(Engine, "before_cursor_execute", anotar)
        try:
            resumo = localizar(fabrica, AGORA, geocodificador=GeocoderDuble())
        finally:
            event.remove(Engine, "before_cursor_execute", anotar)
        assert (resumo.medidos, resumo.longe) == (0, quantos)
        return len(feitas)

    assert consultas_com(8) == consultas_com(2)


def test_longe_com_o_mesmo_endereco_de_quem_foi_achado_e_medido(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    _configurar(fabrica)
    longe = LINHA_LONGE.replace("N. 20", "N. 10")
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, longe], AGORA)
    localizar(fabrica, AGORA, geocodificador=GeocoderDuble())
    resumo = localizar(fabrica, AGORA, geocodificador=GeocoderDuble())
    assert (resumo.ja_medidos + resumo.medidos, resumo.longe) == (2, 0)


def test_prazo_deixa_o_resto_para_a_proxima_rodada(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, tmp_path: Path
) -> None:
    """A localização não pode gastar o tempo da rodada inteira: o e-mail vem depois dela."""
    carregar_exemplo(mapas_vazios, tmp_path)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_FLORES, LINHA_SEM_RUA], AGORA)
    geocoder = GeocoderDuble()
    relogio = iter([0.0, 599.0, 600.0]).__next__
    resumo = localizar(
        fabrica, AGORA, geocodificador=geocoder, prazo=timedelta(minutes=10), relogio=relogio
    )
    assert (resumo.medidos, resumo.pendentes) == (1, 1)
    assert resumo.aviso == "chegou ao prazo de 10 minutos; o resto fica para a próxima rodada"
    assert len(geocoder.consultas) == 1
    assert localizar(fabrica, AGORA, geocodificador=geocoder).pendentes == 0
