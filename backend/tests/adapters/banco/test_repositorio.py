from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    contar_downloads,
    gravar_nova_versao,
    historico_do_imovel,
    imoveis_ativos,
    numeros_fora_da_lista,
    registrar_coleta,
    ultima_tentativa_download,
    ultima_versao,
    ultimas_coletas,
)
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta, VersaoCsv
from radar.core.historico import comparar_listas
from radar.core.imovel import Imovel
from tests.fabricas import imovel

T1 = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)


def _versao(letra: str, quando: datetime) -> VersaoCsv:
    return VersaoCsv(
        hash=letra * 64,
        data_geracao="11/12/2026",
        arquivo=f"caixa/versoes/{letra * 64}.csv",
        criada_em=quando,
    )


def _gravar(
    fabrica: sessionmaker[Session], letra: str, quando: datetime, atuais: list[Imovel]
) -> None:
    with fabrica.begin() as s:
        dif = comparar_listas(imoveis_ativos(s), numeros_fora_da_lista(s), atuais)
        gravar_nova_versao(s, _versao(letra, quando), dif)


def test_imovel_volta_do_banco_identico(fabrica: sessionmaker[Session]) -> None:
    im = imovel(desconto=Decimal("47.725"))
    _gravar(fabrica, "a", T1, [im])
    with fabrica() as s:
        assert imoveis_ativos(s) == {im.numero: im}
        assert ultima_versao(s) == _versao("a", T1)


def test_mudou_saiu_e_voltou_no_historico(fabrica: sessionmaker[Session]) -> None:
    im = imovel()
    barato = replace(im, preco=Decimal("140000.00"))
    _gravar(fabrica, "a", T1, [im])
    _gravar(fabrica, "b", T1 + timedelta(hours=6), [barato])
    _gravar(fabrica, "c", T1 + timedelta(hours=12), [])
    with fabrica() as s:
        assert numeros_fora_da_lista(s) == {im.numero} and imoveis_ativos(s) == {}
    _gravar(fabrica, "d", T1 + timedelta(hours=18), [barato])
    with fabrica() as s:
        hist = historico_do_imovel(s, im.numero)
        assert [h.evento for h in hist] == ["entrou", "mudou", "saiu", "voltou"]
        assert hist[1].imovel.preco == Decimal("140000.00")
        assert hist[2].imovel == barato
        assert imoveis_ativos(s) == {im.numero: barato}


def test_coletas_mais_recentes_primeiro(fabrica: sessionmaker[Session]) -> None:
    falha = RegistroColeta(
        T1, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, status_http=302, erro="302"
    )
    ok = RegistroColeta(
        T1 + timedelta(hours=1),
        OrigemColeta.DOWNLOAD,
        ResultadoColeta.NOVA_VERSAO,
        status_http=200,
        hash_csv="a" * 64,
        entraram=1,
        sairam=0,
        alterados=0,
    )
    arquivo = RegistroColeta(
        T1 + timedelta(hours=2), OrigemColeta.ARQUIVO, ResultadoColeta.SEM_MUDANCA
    )
    with fabrica.begin() as s:
        for r in (falha, ok, arquivo):
            registrar_coleta(s, r)
    with fabrica() as s:
        assert ultima_tentativa_download(s) == ok.iniciada_em
        assert ultimas_coletas(s, limite=2) == [arquivo, ok]


def test_banco_vazio(fabrica: sessionmaker[Session]) -> None:
    with fabrica() as s:
        assert ultima_versao(s) is None
        assert ultima_tentativa_download(s) is None
        assert historico_do_imovel(s, "999") == []


def test_conta_downloads_e_bloqueios(fabrica: sessionmaker[Session]) -> None:
    with fabrica.begin() as s:
        for horas, status in ((1, 302), (2, 200), (200, 302)):  # o de 200 h fica fora da janela
            registrar_coleta(
                s,
                RegistroColeta(
                    T1 - timedelta(hours=horas),
                    OrigemColeta.DOWNLOAD,
                    ResultadoColeta.FALHA,
                    status_http=status,
                ),
            )
        registrar_coleta(s, RegistroColeta(T1, OrigemColeta.ARQUIVO, ResultadoColeta.NOVA_VERSAO))
    with fabrica() as s:
        assert contar_downloads(s, T1 - timedelta(days=7)) == (2, 1)
