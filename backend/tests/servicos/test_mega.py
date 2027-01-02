from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    historico_do_imovel,
    imoveis_ativos,
    ultima_coleta,
    ultima_versao,
)
from radar.adapters.mega.cliente import BloqueioMega, ErroMega, url_da_lista
from radar.core.coleta import ResultadoColeta
from radar.core.configuracao import Configuracao
from radar.core.imovel import FonteImovel
from radar.core.municipios import Municipio
from radar.core.regras import Regra
from radar.servicos.mega import PAUSA_S, LeituraAdiada, RelatorioMega, coletar_mega
from tests import mega_exemplos as ex
from tests.fabricas import configuracao_teste, imovel
from tests.mega_exemplos import cartao, pagina_lista, pagina_lote
from tests.servicos.test_coleta import CSV, _coletar

AGORA = datetime(2027, 1, 2, 13, 0, tzinfo=UTC)
DIA = timedelta(days=1)


class Site:
    """O site de mentira: o que ele devolve por URL e o que foi pedido."""

    def __init__(self, paginas: Mapping[str, str | Exception]) -> None:
        self.paginas = dict(paginas)
        self.pedidos: list[str] = []
        self.pausas: list[float] = []

    def baixar(self, url: str) -> str:
        self.pedidos.append(url)
        resposta = self.paginas.get(url, ErroMega("status 404", 404))
        if isinstance(resposta, Exception):
            raise resposta
        return resposta


def _site(*cartoes: str, lotes: Mapping[int, str | Exception] | None = None) -> Site:
    paginas: dict[str, str | Exception] = {url_da_lista(1): pagina_lista(cartoes)}
    for n, html in (lotes or {}).items():
        paginas[ex.link(n)] = html
    return Site(paginas)


def _ler(
    fabrica: sessionmaker[Session],
    site: Site,
    agora: datetime = AGORA,
    configuracao: Configuracao | None = None,
    **extra: Any,
) -> RelatorioMega:
    return coletar_mega(
        fabrica,
        site.baixar,
        configuracao or configuracao_teste(),
        lambda: agora,
        site.pausas.append,
        **extra,
    )


def _ativos(fabrica: sessionmaker[Session]) -> set[str]:
    with fabrica() as s:
        return set(imoveis_ativos(s, fonte=FonteImovel.MEGA))


def test_primeira_leitura_grava_o_lote_inteiro(fabrica: sessionmaker[Session]) -> None:
    site = _site(cartao(1), lotes={1: pagina_lote(1)})
    rel = _ler(fabrica, site)
    [registro] = rel.registros
    assert (registro.uf, registro.fonte) == ("RS", FonteImovel.MEGA)
    assert registro.resultado is ResultadoColeta.NOVA_VERSAO and registro.entraram == 1
    assert site.pedidos == [url_da_lista(1), ex.link(1)] and site.pausas == [PAUSA_S]
    with fabrica() as s:
        lido = imoveis_ativos(s, "RS", FonteImovel.MEGA)["MEGA-1"]
        assert lido.lote is not None and lido.lote.valor_alvo == Decimal("147250.00")
        assert lido.lote.leilao_em == datetime(2027, 1, 12, 14, 50, tzinfo=UTC)
        assert historico_do_imovel(s, "MEGA-1")[0].imovel == lido
        assert ultima_versao(s, "RS") is None  # a versão é do Mega, não da Caixa


def test_cpf_nao_chega_ao_banco(fabrica: sessionmaker[Session]) -> None:
    _ler(fabrica, _site(cartao(1), lotes={1: pagina_lote(1)}))
    with fabrica() as s:
        for tabela in ("imoveis", "historico_imoveis"):
            linhas = s.execute(text(f"SELECT {tabela}::text FROM {tabela}")).scalars().all()
            assert linhas and not any("111.222" in str(x) for x in linhas)


def test_so_abre_o_que_interessa(fabrica: sessionmaker[Session]) -> None:
    site = _site(
        cartao(1, uf="BA", cidade="Irecê"),
        cartao(2, cidade="Pelotas"),
        cartao(3, categoria="terrenos-e-lotes"),
        cartao(4, lance="999.000,00"),
        cartao(5, data="01/01/2027 às 10:00"),  # já aconteceu
        cartao(6, lance=None),
    )
    rel = _ler(fabrica, site)
    assert site.pedidos == [url_da_lista(1)]
    assert [r.resultado for r in rel.registros] == [ResultadoColeta.SEM_MUDANCA]


def test_estado_sem_cidade_escolhida_vale_inteiro(fabrica: sessionmaker[Session]) -> None:
    base = configuracao_teste()
    todo_rs = replace(
        base, preferencias=replace(base.preferencias, estados={"RS": frozenset[Municipio]()})
    )
    site = _site(cartao(2, cidade="Pelotas"))
    _ler(fabrica, site, configuracao=todo_rs)
    assert len(site.pedidos) == 2


def test_terreno_so_fica_de_fora_com_a_regra_ligada(fabrica: sessionmaker[Session]) -> None:
    base = configuracao_teste()
    sem_regra = replace(
        base, regras=replace(base.regras, ligadas=base.regras.ligadas - {Regra.TERRENO})
    )
    site = _site(cartao(3, categoria="terrenos-e-lotes"))
    _ler(fabrica, site, configuracao=sem_regra)
    assert len(site.pedidos) == 2


def test_dia_seguinte_so_abre_quem_mudou(fabrica: sessionmaker[Session]) -> None:
    lotes = {1: pagina_lote(1), 2: pagina_lote(2)}
    _ler(fabrica, _site(cartao(1), cartao(2), lotes=lotes))
    mais_barato = pagina_lote(2, lance="100.000,00", valor_alvo="125.000,00")
    site = _site(cartao(1), cartao(2, lance="100.000,00"), lotes={1: lotes[1], 2: mais_barato})
    rel = _ler(fabrica, site, AGORA + DIA)
    assert site.pedidos == [url_da_lista(1), ex.link(2)]
    assert (rel.registros[0].entraram, rel.registros[0].alterados) == (0, 1)
    igual = _ler(fabrica, site, AGORA + 2 * DIA)
    assert igual.registros[0].resultado is ResultadoColeta.SEM_MUDANCA


def test_guardado_que_deixou_de_interessar_continua_na_lista(
    fabrica: sessionmaker[Session],
) -> None:
    _ler(fabrica, _site(cartao(1), lotes={1: pagina_lote(1)}))
    base = configuracao_teste()
    barato = replace(base, preferencias=replace(base.preferencias, preco_maximo=Decimal(1000)))
    _ler(fabrica, _site(cartao(1)), AGORA + DIA, barato)
    assert _ativos(fabrica) == {"MEGA-1"}


def test_mega_e_caixa_nao_se_apagam(fabrica: sessionmaker[Session], tmp_path: Any) -> None:
    _coletar(fabrica, tmp_path, CSV)
    _ler(fabrica, _site(cartao(1), lotes={1: pagina_lote(1)}))
    _coletar(fabrica, tmp_path, CSV.replace(b"11/12/2026", b"12/12/2026"), agora=AGORA + DIA)
    with fabrica() as s:
        assert set(imoveis_ativos(s, "RS")) == {"1000000000001", "MEGA-1"}
    _ler(fabrica, _site(), AGORA + 20 * DIA)
    with fabrica() as s:
        assert set(imoveis_ativos(s, "RS")) == {"1000000000001"}


def test_lista_em_varias_paginas(fabrica: sessionmaker[Session]) -> None:
    site = Site(
        {
            url_da_lista(1): pagina_lista([cartao(1)], total=2, paginas=2),
            url_da_lista(2): pagina_lista([cartao(2)], total=2, pagina=2, paginas=2),
            ex.link(1): pagina_lote(1),
            ex.link(2): pagina_lote(2),
        }
    )
    _ler(fabrica, site)
    assert _ativos(fabrica) == {"MEGA-1", "MEGA-2"} and len(site.pausas) == 3


def _sem_mudar_nada(fabrica: sessionmaker[Session], site: Site) -> str:
    """A leitura falha, e os lotes guardados continuam na lista."""
    _ler(fabrica, _site(cartao(1), lotes={1: pagina_lote(1)}))
    rel = _ler(fabrica, site, AGORA + DIA)
    assert [r.resultado for r in rel.registros] == [ResultadoColeta.FALHA]
    assert _ativos(fabrica) == {"MEGA-1"}
    return rel.registros[0].erro or ""


def test_lista_cortada_nao_tira_ninguem(fabrica: sessionmaker[Session]) -> None:
    cortada = Site({url_da_lista(1): pagina_lista([cartao(9)], total=5)})
    assert "cortada" in _sem_mudar_nada(fabrica, cortada)


def test_pagina_estranha_nao_tira_ninguem(fabrica: sessionmaker[Session]) -> None:
    _sem_mudar_nada(fabrica, Site({url_da_lista(1): "<html>você é humano?</html>"}))


def test_site_fora_do_ar_nao_tira_ninguem(fabrica: sessionmaker[Session]) -> None:
    _sem_mudar_nada(fabrica, Site({url_da_lista(1): ErroMega("status 500", 500)}))


def test_metade_dos_lotes_futuros_sumiu_de_uma_vez(fabrica: sessionmaker[Session]) -> None:
    numeros = range(1, 25)
    _ler(
        fabrica,
        _site(*(cartao(n) for n in numeros), lotes={n: pagina_lote(n) for n in numeros}),
    )
    rel = _ler(fabrica, _site(cartao(1)), AGORA + DIA)
    assert rel.registros[0].resultado is ResultadoColeta.FALHA and len(_ativos(fabrica)) == 24
    # Depois da data do leilão, é normal todos saírem juntos.
    depois = _ler(fabrica, _site(), AGORA + 20 * DIA)
    assert depois.registros[0].sairam == 24


def test_bloqueio_no_meio_guarda_o_que_leu_e_para(fabrica: sessionmaker[Session]) -> None:
    site = _site(
        cartao(1),
        cartao(2),
        cartao(3),
        lotes={1: pagina_lote(1), 2: BloqueioMega("status 403", 403), 3: pagina_lote(3)},
    )
    rel = _ler(fabrica, site)
    assert rel.pendentes == 2 and ex.link(3) not in site.pedidos
    assert rel.registros[0].resultado is ResultadoColeta.FALHA
    assert (rel.registros[0].status_http, rel.registros[0].entraram) == (403, 1)
    assert _ativos(fabrica) == {"MEGA-1"}
    with pytest.raises(LeituraAdiada):  # bloqueado: não insiste no mesmo dia
        _ler(fabrica, site, AGORA + timedelta(hours=4))
    site.paginas[ex.link(2)] = pagina_lote(2)
    _ler(fabrica, site, AGORA + DIA)
    assert _ativos(fabrica) == {"MEGA-1", "MEGA-2", "MEGA-3"}


def test_site_que_cai_no_meio_para_a_leitura(fabrica: sessionmaker[Session]) -> None:
    fora_do_ar = ErroMega("não consegui abrir a página do Mega: ConnectTimeout")
    lotes: dict[int, str | Exception] = {1: pagina_lote(1)}
    lotes |= {n: fora_do_ar for n in range(2, 9)}
    site = _site(*(cartao(n) for n in range(1, 9)), lotes=lotes)
    rel = _ler(fabrica, site)
    # A lista, o lote bom e três erros seguidos: cada espera por um site parado custa caro.
    assert len(site.pedidos) == 5 and rel.pendentes == 4
    assert rel.registros[0].resultado is ResultadoColeta.FALHA
    assert _ativos(fabrica) == {"MEGA-1"}


def test_limite_por_rodada(fabrica: sessionmaker[Session]) -> None:
    site = _site(cartao(1), cartao(2), lotes={1: pagina_lote(1), 2: pagina_lote(2)})
    assert _ler(fabrica, site, limite=1).pendentes == 1
    assert len(_ativos(fabrica)) == 1


def test_lote_incompleto_e_contado(fabrica: sessionmaker[Session]) -> None:
    site = _site(cartao(1), cartao(2), lotes={1: pagina_lote(1, avaliacao=None), 2: pagina_lote(2)})
    rel = _ler(fabrica, site)
    assert rel.incompletos == 1 and _ativos(fabrica) == {"MEGA-2"}
    assert rel.registros[0].resultado is ResultadoColeta.NOVA_VERSAO


def test_site_que_mudou_de_formato_vira_falha(fabrica: sessionmaker[Session]) -> None:
    numeros = (1, 2, 3)
    site = _site(*(cartao(n) for n in numeros), lotes={n: "<html></html>" for n in numeros})
    rel = _ler(fabrica, site)
    assert rel.incompletos == 3
    assert rel.registros[0].resultado is ResultadoColeta.FALHA
    assert "formato" in (rel.registros[0].erro or "")


def test_uma_vez_por_dia_na_rodada(fabrica: sessionmaker[Session]) -> None:
    site = _site(cartao(1), lotes={1: pagina_lote(1)})
    _ler(fabrica, site, uma_vez_por_dia=True)
    with pytest.raises(LeituraAdiada):
        _ler(fabrica, site, AGORA + timedelta(hours=3), uma_vez_por_dia=True)
    _ler(fabrica, site, AGORA + DIA, uma_vez_por_dia=True)


def test_falha_comum_pode_tentar_de_novo_no_dia(fabrica: sessionmaker[Session]) -> None:
    _ler(fabrica, Site({}), uma_vez_por_dia=True)
    bom = _site(cartao(1), lotes={1: pagina_lote(1)})
    _ler(fabrica, bom, AGORA + timedelta(hours=3), uma_vez_por_dia=True)
    with fabrica() as s:
        ultima = ultima_coleta(s, "RS", FonteImovel.MEGA)
    assert ultima is not None and ultima.resultado is ResultadoColeta.NOVA_VERSAO
    assert imovel().lote is None
