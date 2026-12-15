from datetime import UTC, date, datetime

from radar.core.ciclo import deve_enviar_email, dia_local, pendentes

# 09h em São Paulo (UTC-3).
AGORA = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
HOJE_CEDO = datetime(2026, 12, 16, 6, 0, tzinfo=UTC)
ONTEM = datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def test_dia_local_usa_a_meia_noite_de_sao_paulo() -> None:
    assert dia_local(datetime(2026, 12, 16, 2, 30, tzinfo=UTC)) == date(2026, 12, 15)
    assert dia_local(datetime(2026, 12, 16, 3, 0, tzinfo=UTC)) == date(2026, 12, 16)


def test_pendente_e_quem_nao_tem_coleta_ok_hoje() -> None:
    ok = {"RS": HOJE_CEDO, "SC": ONTEM, "SP": None}
    tentativa = {"RS": HOJE_CEDO, "SC": ONTEM, "SP": None}
    assert pendentes(["RS", "SC", "SP"], ok, tentativa, AGORA) == ["SP", "SC"]


def test_ordem_e_pela_ultima_tentativa_e_nunca_tentado_vai_primeiro() -> None:
    tentativa = {
        "SC": datetime(2026, 12, 16, 9, 0, tzinfo=UTC),
        "SP": datetime(2026, 12, 16, 7, 0, tzinfo=UTC),
        "MG": None,
    }
    ok: dict[str, datetime | None] = {"SC": None, "SP": None, "MG": None}
    assert pendentes(["SC", "SP", "MG"], ok, tentativa, AGORA) == ["MG", "SP", "SC"]


def test_estado_que_falha_sempre_nao_toma_a_vez_dos_outros() -> None:
    tentativa = {"SC": HOJE_CEDO, "SP": ONTEM}
    ok: dict[str, datetime | None] = {"SC": None, "SP": None}
    assert pendentes(["SC", "SP"], ok, tentativa, AGORA) == ["SP", "SC"]


def test_tudo_atualizado_nao_deixa_pendente() -> None:
    ok = {"RS": HOJE_CEDO, "SC": HOJE_CEDO}
    assert pendentes(["RS", "SC"], ok, ok, AGORA) == []


def test_email_sai_quando_nao_ha_pendentes() -> None:
    assert deve_enviar_email([], None, AGORA) is True


def test_email_espera_enquanto_ha_pendentes_antes_do_limite() -> None:
    assert deve_enviar_email(["SC"], None, AGORA) is False


def test_email_sai_incompleto_depois_do_limite() -> None:
    assert deve_enviar_email(["SC"], None, datetime(2026, 12, 16, 13, 30, tzinfo=UTC)) is True
    assert deve_enviar_email(["SC"], None, datetime(2026, 12, 16, 12, 59, tzinfo=UTC)) is False


def test_email_nao_repete_no_mesmo_dia() -> None:
    assert deve_enviar_email([], HOJE_CEDO, AGORA) is False
    assert deve_enviar_email([], ONTEM, AGORA) is True
