import io
from datetime import UTC, datetime
from decimal import Decimal

from rich.console import Console

from radar.cli.main import _montar_tabela
from radar.core.estado import EstadoImovel, StatusVisita, Verificacao
from radar.core.funil import ResultadoEtapa1, aplicar_etapa1
from radar.core.imovel import Modalidade
from radar.servicos.avaliacao import ImovelAvaliado
from tests.fabricas import custos, imovel, preferencias, regras

T = datetime(2026, 12, 12, tzinfo=UTC)
ROTULOS = {
    EstadoImovel.CABE_NO_CAIXA: "a verificar",
    EstadoImovel.VERIFICADO: "verificado*",
    EstadoImovel.RED_FLAG: "red flag",
    EstadoImovel.NAO_VERIFICADO: "não verificado",
}


def _avaliado(resultado: ResultadoEtapa1, estado: EstadoImovel, antiga: bool) -> ImovelAvaliado:
    return ImovelAvaliado(resultado, estado, Verificacao(T, StatusVisita.OK, ()), antiga)


def test_tabela_com_estado_cabe_em_120_colunas_sem_reticencias() -> None:
    prefs = preferencias(caixa_disponivel=Decimal("58000"))
    casos = [
        (imovel(bairro="SÃO JOÃO", numero="1000000000001"), EstadoImovel.CABE_NO_CAIXA, False),
        (imovel(bairro="SÃO JOÃO", numero="1000000000002"), EstadoImovel.VERIFICADO, False),
        (imovel(bairro="SÃO JOÃO", numero="1000000000003"), EstadoImovel.RED_FLAG, False),
        (imovel(bairro="SÃO JOÃO", numero="1000000000004"), EstadoImovel.NAO_VERIFICADO, True),
        (
            imovel(
                bairro="SÃO JOÃO",
                numero="1000000000005",
                modalidade=Modalidade.LEILAO_SFI,
                preco=Decimal("130000"),
            ),
            EstadoImovel.VERIFICADO,
            True,
        ),
    ]
    folga = regras(folga_caixa_percentual=Decimal(10))
    resultados = aplicar_etapa1([c[0] for c in casos], prefs, custos(), folga)
    assert any(r.so_pela_folga for r in resultados)
    aprovados = [r for r in resultados if r.passou]
    avaliados = {
        r.imovel.numero: _avaliado(r, c[1], c[2])
        for r, c in zip(resultados, casos, strict=True)
        if r.passou
    }
    tabela = _montar_tabela(aprovados, "11/12/2026", folga, avaliados)
    console = Console(width=120, record=True, file=io.StringIO())
    console.print(tabela)
    texto = console.export_text()
    assert "…" not in texto
    for esperado in (
        "PORTO ALEGRE",
        "SÃO JOÃO",
        "a verificar",
        "verificado*",
        "red flag",
        "não verificado",
        "(antiga)",
        "(lance",
        "mínimo)",
        "(cabe",
        "folga)",
    ):
        assert esperado in texto, texto
