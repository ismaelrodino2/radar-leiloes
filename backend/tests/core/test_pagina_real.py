"""Roda o parser sobre as visitas reais do banco de uso, só lendo. Fica fora do CI.

É pulado sem `.env`, quando o banco de uso aponta para um banco `*_teste` (caso do CI), quando o
banco está fora do ar ou quando ainda não há visitas `ok`. Nunca mostra o texto das páginas: o
relatório de falha traz só as contagens por regra.
"""

from collections import Counter

import pytest
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

from radar.adapters.ambiente import AmbienteInvalido, carregar_ambiente
from radar.adapters.banco.conexao import criar_engine, criar_fabrica
from radar.adapters.banco.modelos import VisitaModelo
from radar.core.achados import ResultadoRegra
from radar.core.pagina import Link, interpretar_pagina
from radar.core.regras import Regra

FALHA = ("parser", "falhou")
NAO_DETALHE = ("parser", "nao_parece_detalhe")


def _contar_visitas_reais() -> Counter[tuple[str, str]]:
    """Conta (regra, resultado) sobre as visitas reais. Só o `Counter` sai daqui: os textos ficam
    neste quadro, e nenhuma exceção com texto escapa (nem com `pytest -l`)."""
    try:
        url = carregar_ambiente().database_url
    except AmbienteInvalido:
        pytest.skip("sem .env: não há banco de uso para ler")
    nome = make_url(url).database
    if nome is None or nome.endswith("_teste"):
        pytest.skip("o banco de uso aponta para um banco de teste (caso do CI)")
    engine = criar_engine(url, somente_leitura=True)
    contagem: Counter[tuple[str, str]] = Counter()
    try:
        with criar_fabrica(engine)() as sessao:
            linhas = sessao.execute(
                select(VisitaModelo.texto, VisitaModelo.links, VisitaModelo.imagens).where(
                    VisitaModelo.status == "ok"
                )
            )
            for texto, links, imagens in linhas:
                try:
                    leitura = interpretar_pagina(
                        texto, [Link(link["texto"], link["href"]) for link in links], imagens
                    )
                except Exception:
                    contagem[FALHA] += 1
                    continue
                if not leitura.pagina_de_detalhe:
                    contagem[NAO_DETALHE] += 1
                contagem.update((a.regra.value, a.resultado.value) for a in leitura.achados)
    except SQLAlchemyError:
        pytest.skip("banco de uso fora do ar")
    finally:
        engine.dispose()
    if not contagem:
        pytest.skip("ainda não há visitas ok no banco de uso")
    return contagem


def test_parser_entende_a_maioria_das_paginas_reais() -> None:
    contagem = _contar_visitas_reais()
    assert contagem[FALHA] == 0, f"o parser falhou em {contagem[FALHA]} visitas"
    # Toda captura real é uma página de detalhe: os marcadores de R18 precisam achá-la.
    assert contagem[NAO_DETALHE] == 0, f"{contagem[NAO_DETALHE]} visitas sem cara de detalhe"
    # Cada visita gera exatamente um achado de gravame.
    total = sum(contagem[Regra.GRAVAME.value, r.value] for r in ResultadoRegra)
    regras = sorted({regra for regra, _ in contagem if regra != FALHA[0]})
    resumo = "; ".join(
        f"{regra}: " + ", ".join(f"{r.value} {contagem[regra, r.value]}" for r in ResultadoRegra)
        for regra in regras
    )
    nao_entendidas = [
        regra
        for regra in regras
        if contagem[regra, ResultadoRegra.NAO_VERIFICADO.value] * 2 > total
    ]
    assert not nao_entendidas, f"{total} visitas · {resumo}"
