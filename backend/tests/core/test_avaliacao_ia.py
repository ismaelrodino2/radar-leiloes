from dataclasses import replace
from datetime import date
from decimal import Decimal

from radar.core.analise import AnaliseMatricula, Onus, TipoOnus, UsoModelo
from radar.core.avaliacao_ia import ErroPreco, ResultadoDocumento, Rotulo, custo, resumir


def _r(
    onus: set[tuple[TipoOnus, bool]] | list[tuple[TipoOnus, bool]],
    fracao: bool | None = None,
    data: date | None = None,
) -> Rotulo:
    return Rotulo("a.pdf", tuple(sorted(onus)), fracao, data)


def _a(
    onus: list[tuple[TipoOnus, bool]],
    fracao: bool | None = None,
    data: date | None = None,
    escalou: bool = False,
) -> AnaliseMatricula:
    return AnaliseMatricula(
        onus=tuple(Onus(t, None, c, "x" * 20) for t, c in onus),
        fracao_ideal=fracao,
        data_certidao=data,
        modelo="m",
        escalou=escalou,
    )


def test_precisao_e_revocacao() -> None:
    docs = [
        ResultadoDocumento(
            _r({(TipoOnus.PENHORA, False), (TipoOnus.HIPOTECA, True)}),
            _a([(TipoOnus.PENHORA, False), (TipoOnus.USUFRUTO, False)]),
            None,
            2.0,
            Decimal(0),
        )
    ]
    m = resumir("m", docs)
    assert (m.precisao_onus, m.revocacao_onus) == (Decimal("0.50"), Decimal("0.50"))


def test_pares_somam_entre_documentos() -> None:
    docs = [
        ResultadoDocumento(
            _r({(TipoOnus.PENHORA, False)}), _a([(TipoOnus.PENHORA, False)]), None, 1.0, Decimal(0)
        ),
        ResultadoDocumento(
            _r({(TipoOnus.HIPOTECA, False), (TipoOnus.USUFRUTO, False)}),
            _a([(TipoOnus.HIPOTECA, True)]),
            None,
            3.0,
            Decimal(0),
        ),
    ]
    m = resumir("m", docs)
    assert m.precisao_onus == Decimal("0.50")  # 1 de 2 previstos
    assert m.revocacao_onus == Decimal("0.33")  # 1 de 3 rotulados
    assert m.tempo_medio_s == Decimal("2.00")


def test_cancelado_diferente_nao_casa() -> None:
    docs = [
        ResultadoDocumento(
            _r({(TipoOnus.PENHORA, True)}), _a([(TipoOnus.PENHORA, False)]), None, 1.0, Decimal(0)
        )
    ]
    m = resumir("m", docs)
    assert (m.precisao_onus, m.revocacao_onus) == (Decimal("0.00"), Decimal("0.00"))


def test_fracao_e_data() -> None:
    docs = [
        ResultadoDocumento(
            _r(set(), False, date(2026, 8, 28)),
            _a([], False, date(2026, 8, 28)),
            None,
            1.0,
            Decimal(0),
        ),
        ResultadoDocumento(
            _r(set(), True, date(2026, 8, 28)),
            _a([], False, date(2026, 8, 1)),
            None,
            1.0,
            Decimal(0),
        ),
    ]
    m = resumir("m", docs)
    assert (m.acerto_fracao, m.acerto_data) == (Decimal("0.50"), Decimal("0.50"))


def test_rotulo_nulo_fica_fora_da_metrica() -> None:
    docs = [
        ResultadoDocumento(
            _r(set(), None, None), _a([], True, date(2026, 1, 1)), None, 1.0, Decimal(0)
        )
    ]
    m = resumir("m", docs)
    assert m.acerto_fracao is None and m.acerto_data is None


def test_erro_conta_separado() -> None:
    docs = [ResultadoDocumento(_r(set()), None, "Ollama fora do ar", 0.1, Decimal(0))]
    m = resumir("m", docs)
    assert m.erros == 1
    assert m.documentos == 1
    assert m.precisao_onus is None and m.revocacao_onus is None


def test_custo_total_e_escaladas() -> None:
    docs = [
        ResultadoDocumento(_r(set()), _a([], escalou=True), None, 1.0, Decimal("0.0065")),
        ResultadoDocumento(_r(set()), _a([]), None, 1.0, Decimal("0.0010")),
    ]
    m = resumir("m", docs)
    assert m.custo_total_usd == Decimal("0.0075")
    assert m.escaladas == 1


def test_custo() -> None:
    uso = UsoModelo("anthropic:claude-haiku-5-5", 4_000, 500, 3.0)
    assert custo(uso, {"anthropic:claude-haiku-5-5": (Decimal("1"), Decimal("5"))}) == Decimal(
        "0.0065"
    )
    assert custo(replace(uso, modelo="ollama:qwen3:8b"), {}) == Decimal(0)


def test_custo_sem_preco() -> None:
    uso = UsoModelo("anthropic:claude-haiku-5-5", 10, 10, 1.0)
    try:
        custo(uso, {})
    except ErroPreco as e:
        assert "sem preço para anthropic:claude-haiku-5-5 em precos_modelos.toml" in str(e)
    else:
        raise AssertionError("esperava ErroPreco")


def test_onus_repetidos_contam_cada_um() -> None:
    penhoras = [(TipoOnus.PENHORA, False), (TipoOnus.PENHORA, False)]
    m = resumir("m", [ResultadoDocumento(_r(penhoras), _a(penhoras), None, 1.0, Decimal(0))])
    assert (m.precisao_onus, m.revocacao_onus) == (Decimal("1.00"), Decimal("1.00"))
    so_uma = resumir(
        "m", [ResultadoDocumento(_r(penhoras), _a(penhoras[:1]), None, 1.0, Decimal(0))]
    )
    assert (so_uma.precisao_onus, so_uma.revocacao_onus) == (Decimal("1.00"), Decimal("0.50"))
