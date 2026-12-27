"""A contagem do ícone só relê a lista quando algum dado mudou (o Neon cobra o tráfego)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import assinatura_dos_dados
from radar.servicos.contagem import ContagemGuardada
from tests.fabricas import LINHA_OK, _preparar

NUMERO = "1000000000001"
# 9h em São Paulo: cabem 6 horas antes de o dia virar.
AGORA = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)

DOCUMENTO = (
    "INSERT INTO documentos (numero, tipo, url, status, tentado_em) "
    f"VALUES ('{NUMERO}', 'matricula', 'u', 'ok', now())"
)
VISITA = (
    "INSERT INTO visitas (numero, visitada_em, status, url_final, texto, links, imagens) "
    f"VALUES ('{NUMERO}', now(), 'ok', 'u', 't', '[]', '[]')"
)
MEDICAO = (
    "INSERT INTO medicoes_localizacao (numero, endereco_hash, precisao, versao_mapas, medido_em) "
    f"VALUES ('{NUMERO}', 'h', 'nao_achado', 'v', now())"
)
ESCRITAS = {
    "historico": "INSERT INTO historico_imoveis (numero, versao_id, registrado_em, evento, uf, "
    "cidade, bairro, endereco, preco, avaliacao, desconto, aceita_financiamento, descricao, "
    "modalidade, link) SELECT numero, versao_id, now(), 'alterou', uf, cidade, bairro, endereco, "
    "preco, avaliacao, desconto, aceita_financiamento, descricao, modalidade, link "
    "FROM historico_imoveis LIMIT 1",
    "coletas": "INSERT INTO coletas (iniciada_em, origem, resultado) "
    "VALUES (now(), 'github', 'sem_mudanca')",
    "documentos": DOCUMENTO,
    "analises": f"WITH d AS ({DOCUMENTO} RETURNING id) INSERT INTO analises "
    "(documento_id, numero, tipo, modelo, criada_em, ok, duracao_ms) "
    f"SELECT id, '{NUMERO}', 'matricula', 'm', now(), true, 1 FROM d",
    "anotacoes": "INSERT INTO anotacoes (numero, data, texto, criada_em) "
    f"VALUES ('{NUMERO}', '2026-12-14', 't', now())",
    "visitas": VISITA,
    "configuracao": "UPDATE configuracao SET caixa_disponivel = caixa_disponivel + 1",
    "aberturas": "INSERT INTO aberturas_radar (id, ultima, marca, desde, ultima_id, marca_id) "
    "VALUES (1, now(), now(), now(), 1, 1)",
    "lugares": "INSERT INTO lugares_evitados (uf, cidade, chave_cidade, chave_bairro, criado_em) "
    "VALUES ('RS', 'X', 'X', '', now())",
    "medicoes": MEDICAO,
    "acompanhado": f"UPDATE imoveis SET acompanhado = true WHERE numero = '{NUMERO}'",
    "valor": f"UPDATE imoveis SET valor_mercado = 1 WHERE numero = '{NUMERO}'",
    "reverificar": f"UPDATE imoveis SET reverificar_em = now() WHERE numero = '{NUMERO}'",
}


def _assinatura(fabrica: sessionmaker[Session]) -> str:
    with fabrica() as s:
        return assinatura_dos_dados(s)


@pytest.mark.parametrize("escrita", ESCRITAS.values(), ids=ESCRITAS.keys())
def test_cada_escrita_muda_a_assinatura(
    fabrica: sessionmaker[Session], tmp_path: Path, escrita: str
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], AGORA)
    antes = _assinatura(fabrica)
    assert antes == _assinatura(fabrica)
    with fabrica.begin() as s:
        s.execute(text(escrita))
    assert _assinatura(fabrica) != antes


def test_mudanca_no_lugar_tambem_conta(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    # Mesma linha regravada: visita reprocessada e endereço medido de novo.
    _preparar(fabrica, tmp_path, [LINHA_OK], AGORA)
    with fabrica.begin() as s:
        s.execute(text(VISITA))
        s.execute(text(MEDICAO))
    vistas = [_assinatura(fabrica)]
    for escrita in (
        "UPDATE visitas SET reprocessada_em = now()",
        "UPDATE medicoes_localizacao SET medido_em = now() + interval '1 second'",
    ):
        with fabrica.begin() as s:
            s.execute(text(escrita))
        vistas.append(_assinatura(fabrica))
    assert len(set(vistas)) == 3


def test_so_recalcula_quando_muda_ou_vence(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], AGORA)
    contas: list[int] = []

    def calcular() -> int:
        contas.append(1)
        return len(contas)

    guardada: ContagemGuardada[int] = ContagemGuardada()

    def obter(quando: datetime) -> int:
        with fabrica() as s:
            return guardada.obter(s, quando, calcular)

    assert [obter(AGORA), obter(AGORA + timedelta(hours=5))] == [1, 1]
    assert obter(AGORA + timedelta(hours=6)) == 2  # leilão encerra e verificação envelhece
    with fabrica.begin() as s:
        s.execute(text(ESCRITAS["acompanhado"]))
    assert obter(AGORA + timedelta(hours=6)) == 3
    noite = datetime(2026, 12, 15, 2, 30, tzinfo=UTC)  # 23h30 do dia 14 em São Paulo
    assert [obter(noite), obter(noite + timedelta(hours=1))] == [4, 5]
