from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.modelos import VisitaModelo
from radar.adapters.banco.repositorio import (
    ler_configuracao,
    ultimas_verificacoes,
    ultimas_visitas,
)
from radar.core.achados import Achado, Fonte, ResultadoRegra
from radar.core.estado import EstadoImovel, StatusVisita
from radar.core.pagina import LeituraPagina
from radar.core.regras import Regra
from radar.servicos.avaliacao import ImovelAvaliado, avaliar_com_estado
from radar.servicos.fila import montar_fila
from radar.servicos.verificacao import (
    ImovelDesconhecido,
    registrar_visita,
    reprocessar_visitas,
)
from tests.fabricas import AGORA, HORA, LINHA_OK, _coletar_arquivo, _preparar, visita
from tests.paginas import (
    LINKS_SFI,
    PAGINA_GRAVAME_COMPRADOR,
    PAGINA_INDISPONIVEL,
    PAGINA_SEM_ONUS,
)

LEITURA_COM_GRAVAME = LeituraPagina(
    achados=(Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA, "nota de teste"),),
    codigo_edital=None,
    tem_link_matricula=True,
    site_leiloeiro=None,
    fotos=(),
)


def test_registrar_visita_grava_e_devolve_resposta(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = registrar_visita(fabrica, visita(status=StatusVisita.DESAFIO), AGORA)
    assert isinstance(r.id, int)
    assert r.estado == EstadoImovel.NAO_VERIFICADO and r.achados == ()
    with fabrica() as s:
        assert ultimas_visitas(s) == {"1000000000001": AGORA}


def test_numero_desconhecido_nao_grava(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with pytest.raises(ImovelDesconhecido):
        registrar_visita(fabrica, visita(numero="999"), AGORA)
    with fabrica() as s:
        assert ultimas_visitas(s) == {}


def test_visita_com_gravame_vira_red_flag(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = registrar_visita(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), AGORA)
    assert r.estado == EstadoImovel.RED_FLAG
    assert any(a.regra is Regra.GRAVAME and a.resultado is ResultadoRegra.ACHOU for a in r.achados)


def test_visita_limpa_vira_verificado_e_guarda_a_leitura(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    assert r.estado == EstadoImovel.VERIFICADO
    with fabrica() as s:
        modelo = s.scalars(select(VisitaModelo)).one()
        assert modelo.tem_link_matricula is True
        assert modelo.site_leiloeiro == "https://leiloeiro-exemplo.com.br/lote/1"
        assert modelo.codigo_edital is not None
        assert modelo.reprocessada_em is None
        gravame = next(a for a in modelo.achados or [] if a["regra"] == "gravame")
    # a nota de um "passou" não se perde
    assert gravame["resultado"] == "passou"
    assert gravame["nota"] == "a página não menciona; confira a matrícula"
    assert gravame["fonte"] == "página da Caixa"


def test_visita_com_erro_nao_interpreta_a_pagina(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(
        fabrica, visita(status=StatusVisita.ERRO, texto="", links=(), erro="tempo"), AGORA
    )
    with fabrica() as s:
        modelo = s.scalars(select(VisitaModelo)).one()
        assert modelo.achados is None and modelo.tem_link_matricula is None


def test_reprocessar_usa_o_parser_atual(
    fabrica: sessionmaker[Session], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    monkeypatch.setattr(
        "radar.servicos.verificacao.interpretar_pagina", lambda *a: LEITURA_COM_GRAVAME
    )
    assert reprocessar_visitas(fabrica, AGORA + HORA) == 1
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        [av] = [a for a in avaliar_com_estado(s, configuracao, AGORA + HORA) if a.resultado.passou]
        assert s.scalars(select(VisitaModelo)).one().reprocessada_em == AGORA + HORA
    assert av.estado == EstadoImovel.RED_FLAG
    # segunda vez: nada muda
    assert reprocessar_visitas(fabrica, AGORA + 2 * HORA) == 0


def test_reprocessar_ignora_visita_que_nao_e_ok(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(status=StatusVisita.DESAFIO), AGORA)
    assert reprocessar_visitas(fabrica, AGORA + HORA) == 0


def test_visita_antiga_sem_leitura_e_nao_verificada(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    """Visita gravada antes da migração 0004 (achados nulos) nunca vira "verificado"."""
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    with fabrica.begin() as s:
        s.scalars(select(VisitaModelo)).one().achados = None
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        [av] = [a for a in avaliar_com_estado(s, configuracao, AGORA) if a.resultado.passou]
    assert av.estado == EstadoImovel.NAO_VERIFICADO


def test_ultimas_verificacoes_prefere_a_ultima_ok(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    registrar_visita(fabrica, visita(status=StatusVisita.DESAFIO), AGORA + HORA)
    with fabrica() as s:
        v = ultimas_verificacoes(s)["1000000000001"]
    assert v.status is StatusVisita.OK and v.visitada_em == AGORA
    assert v.achados  # os achados da visita ok


def test_ultimas_verificacoes_sem_ok_usa_a_mais_recente(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(status=StatusVisita.ERRO, texto="", erro="x"), AGORA)
    registrar_visita(fabrica, visita(status=StatusVisita.DESAFIO), AGORA + timedelta(minutes=5))
    with fabrica() as s:
        v = ultimas_verificacoes(s)["1000000000001"]
    assert v.status is StatusVisita.DESAFIO


def test_verificacao_fica_antiga_depois_de_30_dias(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        [recente] = avaliar_com_estado(s, configuracao, AGORA + timedelta(days=29))
        [antiga] = avaliar_com_estado(s, configuracao, AGORA + timedelta(days=31))
    assert recente.estado == EstadoImovel.VERIFICADO and not recente.verificacao_antiga
    assert antiga.verificacao_antiga


def test_avaliar_com_estado_inclui_quem_saiu_da_lista(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    outra = LINHA_OK.replace("1000000000001", "1000000000002")
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _coletar_arquivo(fabrica, tmp_path, [outra], AGORA + 2 * HORA)
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        estados = {
            a.resultado.imovel.numero: a.estado
            for a in avaliar_com_estado(s, configuracao, AGORA + 3 * HORA)
        }
    assert estados == {
        "1000000000001": EstadoImovel.SAIU_DA_LISTA,
        "1000000000002": EstadoImovel.CABE_NO_CAIXA,
    }


@pytest.mark.parametrize("texto", ["", PAGINA_INDISPONIVEL])
def test_pagina_que_nao_e_de_detalhe_vale_como_falha_de_leitura(
    fabrica: sessionmaker[Session], tmp_path: Path, texto: str
) -> None:
    """R18: a página carregou, mas não é a de detalhe. Não vira red flag, não sai da fila."""
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = registrar_visita(fabrica, visita(texto=texto, links=LINKS_SFI), AGORA)
    assert r.estado == EstadoImovel.NAO_VERIFICADO
    assert r.achados and all(a.resultado is ResultadoRegra.NAO_VERIFICADO for a in r.achados)
    assert {a.nota for a in r.achados} == {"a página lida não parece a de detalhe do imóvel"}
    with fabrica() as s:
        modelo = s.scalars(select(VisitaModelo)).one()
        assert modelo.status == "erro"
        assert modelo.erro == "a página lida não parece a de detalhe do imóvel"
        assert modelo.texto == texto  # o texto bruto fica guardado, para estudar
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        assert [i.numero for i in montar_fila(s, configuracao)] == ["1000000000001"]


def test_pagina_que_nao_e_de_detalhe_nao_apaga_a_leitura_anterior(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), AGORA)
    r = registrar_visita(fabrica, visita(texto=PAGINA_INDISPONIVEL), AGORA + HORA)
    assert r.estado == EstadoImovel.RED_FLAG  # vale a última leitura ok


def _avaliado(fabrica: sessionmaker[Session], agora: datetime) -> ImovelAvaliado:
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        [av] = avaliar_com_estado(s, configuracao, agora, {"1000000000001"})
    return av


def test_csv_que_mudou_depois_da_visita_marca_dados_mudaram(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    """O imóvel voltou para a fila: o estado ainda é o da página velha e precisa dizer isso."""
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), AGORA + HORA)
    assert not _avaliado(fabrica, AGORA + HORA).dados_mudaram
    mudou = LINHA_OK.replace("150.000,00", "149.000,00")
    _coletar_arquivo(fabrica, tmp_path, [mudou], AGORA + 2 * HORA)
    av = _avaliado(fabrica, AGORA + 2 * HORA)
    assert av.estado == EstadoImovel.RED_FLAG and av.dados_mudaram


def test_csv_igual_ou_visita_que_falhou_nao_marca_dados_mudaram(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(status=StatusVisita.ERRO, texto="", erro="x"), AGORA + HORA)
    _coletar_arquivo(
        fabrica, tmp_path, [LINHA_OK.replace("150.000,00", "149.000,00")], AGORA + 2 * HORA
    )
    assert not _avaliado(fabrica, AGORA + 2 * HORA).dados_mudaram  # sem leitura ok, nada a dizer
    registrar_visita(fabrica, visita(), AGORA + 3 * HORA)
    _coletar_arquivo(
        fabrica, tmp_path, [LINHA_OK.replace("150.000,00", "149.000,00")], AGORA + 4 * HORA
    )
    assert not _avaliado(fabrica, AGORA + 4 * HORA).dados_mudaram
