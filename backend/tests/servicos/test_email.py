import smtplib
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.ambiente import Ambiente, AmbienteInvalido
from radar.adapters.banco.repositorio import (
    entraram_desde,
    horarios_das_visitas,
    registrar_coleta,
    registrar_envio,
    ultimo_envio_ok,
    ultimos_envios,
)
from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.adapters.notificacao.smtp import NotificadorSmtp
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from radar.core.estado import StatusVisita
from radar.core.notificacao import ErroEnvio, Mensagem, RegistroEnvio
from radar.servicos.email import criar_notificador, enviar_resumo_diario, enviar_verificacao
from radar.servicos.verificacao import registrar_visita
from tests.fabricas import (
    AGORA,
    HORA,
    LINHA_OK,
    _coletar_arquivo,
    _preparar,
    visita,
)
from tests.paginas import LINKS_SFI, PAGINA_GRAVAME_COMPRADOR

LINHA_B = LINHA_OK.replace("1000000000001", "1000000000002")


def _mudar_preco(preco: str) -> str:
    return LINHA_OK.replace("150.000,00", preco)


class NotificadorFalso:
    def __init__(self, falhar: bool = False) -> None:
        self.enviadas: list[Mensagem] = []
        self.falhar = falhar

    def enviar(self, mensagem: Mensagem) -> None:
        if self.falhar:
            raise ErroEnvio("SMTPServerDisconnected")
        self.enviadas.append(mensagem)


def _ambiente(**campos: Any) -> Ambiente:
    return Ambiente(_env_file=None, database_url="postgresql+pg8000://x", **campos)


def test_falha_nao_avanca_o_marco(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = enviar_resumo_diario(fabrica, NotificadorFalso(falhar=True), AGORA, None)
    assert not r.ok and r.erro == "SMTPServerDisconnected"
    ok = NotificadorFalso()
    enviar_resumo_diario(fabrica, ok, AGORA + HORA, None)
    assert "Novos que cabem no caixa" in ok.enviadas[0].texto  # o novo da coleta ainda aparece
    with fabrica() as s:
        assert [(e.ok, e.tipo) for e in ultimos_envios(s)] == [(True, "diario"), (False, "diario")]
        assert ultimo_envio_ok(s, "diario") == AGORA + HORA
        assert ultimo_envio_ok(s, "verificacao") is None


def test_segundo_envio_do_dia_cobre_so_o_que_mudou_depois(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    assert n.enviadas[0].assunto == "Radar: 1 novo"
    assert n.enviadas[1].assunto == "Radar: nada mudou"


def test_primeiro_envio_cobre_as_ultimas_24_horas(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + timedelta(hours=25), None)
    assert n.enviadas[0].assunto == "Radar: nada mudou"


def test_queda_de_preco_e_saida_da_lista_entram_no_resumo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_B])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    _coletar_arquivo(fabrica, tmp_path, [_mudar_preco("140.000,00")], AGORA + 2 * HORA)
    enviar_resumo_diario(fabrica, n, AGORA + 3 * HORA, None)
    texto = n.enviadas[1].texto
    assert n.enviadas[1].assunto == "Radar: 1 queda de preço, 1 saiu da lista"
    assert "caiu de R$ 150.000,00 para R$ 140.000,00" in texto
    assert "== Saíram da lista ==" in texto and "1000000000002" in texto


def test_queda_repetida_na_janela_aparece_uma_vez_com_a_ultima(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    _coletar_arquivo(fabrica, tmp_path, [_mudar_preco("140.000,00")], AGORA + 2 * HORA)
    _coletar_arquivo(fabrica, tmp_path, [_mudar_preco("130.000,00")], AGORA + 3 * HORA)
    enviar_resumo_diario(fabrica, n, AGORA + 4 * HORA, None)
    texto = n.enviadas[1].texto
    assert n.enviadas[1].assunto == "Radar: 1 queda de preço"
    assert texto.count("caiu de") == 1
    assert "caiu de R$ 150.000,00 para R$ 130.000,00" in texto


def test_queda_desfeita_na_janela_nao_aparece(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    _coletar_arquivo(fabrica, tmp_path, [_mudar_preco("140.000,00")], AGORA + 2 * HORA)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA + 3 * HORA)  # volta a 150 mil
    enviar_resumo_diario(fabrica, n, AGORA + 4 * HORA, None)
    assert n.enviadas[1].assunto == "Radar: nada mudou"


def test_saida_repetida_na_janela_aparece_uma_vez(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_B])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_B], AGORA + 2 * HORA)  # o 1 sai
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK, LINHA_B], AGORA + 3 * HORA)  # volta
    _coletar_arquivo(fabrica, tmp_path, [LINHA_B], AGORA + 4 * HORA)  # sai de novo
    enviar_resumo_diario(fabrica, n, AGORA + 5 * HORA, None)
    texto = n.enviadas[1].texto
    assert texto.count("== Saíram da lista ==") == 1
    assert texto.count("1000000000001 ·") == 1


def test_red_flag_nova_so_conta_depois_do_marco(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), AGORA + HORA)
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    assert "Red flags novas" in n.enviadas[0].texto
    enviar_resumo_diario(fabrica, n, AGORA + 3 * HORA, None)
    assert n.enviadas[1].assunto == "Radar: nada mudou"


def test_imovel_novo_com_red_flag_conta_uma_vez(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), AGORA + HORA)
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    assert n.enviadas[0].assunto == "Radar: 1 red flag nova"
    assert "red flag nova: gravame; novo na lista" in n.enviadas[0].texto
    assert "Novos que cabem no caixa" not in n.enviadas[0].texto


def test_queda_em_imovel_com_red_flag_mostra_a_red_flag(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), AGORA + HORA)
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    _coletar_arquivo(fabrica, tmp_path, [_mudar_preco("140.000,00")], AGORA + 3 * HORA)
    enviar_resumo_diario(fabrica, n, AGORA + 4 * HORA, None)
    assert n.enviadas[1].assunto == "Radar: 1 queda de preço"
    assert "caiu de R$ 150.000,00 para R$ 140.000,00; red flag: gravame" in n.enviadas[1].texto
    assert "cabe no seu caixa" not in n.enviadas[1].texto


def test_coleta_que_falhou_diz_a_ultima_que_deu_certo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])  # deu certo às 12:00 de Brasília
    with fabrica.begin() as s:
        registrar_coleta(
            s, RegistroColeta(AGORA + HORA, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, 302)
        )
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    assert n.enviadas[0].texto.startswith(
        "Atenção: a última coleta falhou (status 302); "
        "última coleta que deu certo: 12/12/2026 12:00."
    )


def test_coleta_certa_ha_mais_de_26_horas_fica_em_destaque(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + timedelta(hours=27), None)
    assert n.enviadas[0].texto.startswith(
        "Atenção: a última coleta que deu certo foi em 12/12/2026 12:00, há mais de 26 horas."
    )


def test_saude_da_coleta_vem_da_ultima_coleta(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    assert "Última coleta:" in n.enviadas[0].texto


def test_sem_configuracao_manda_nada_mudou(fabrica: sessionmaker[Session]) -> None:
    n = NotificadorFalso()
    r = enviar_resumo_diario(fabrica, n, AGORA, None)
    assert r.ok and n.enviadas[0].assunto == "Radar: nada mudou"


def test_verificacao_sem_visitas(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    r = enviar_verificacao(fabrica, n, AGORA, None)
    assert r.erro == "nenhuma verificação para enviar" and not r.ok and n.enviadas == []


def test_verificacao_manda_so_a_ultima_rodada(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_B])
    registrar_visita(fabrica, visita(numero="1000000000002"), AGORA)  # rodada antiga
    registrar_visita(fabrica, visita(), AGORA + HORA)  # rodada atual
    n = NotificadorFalso()
    r = enviar_verificacao(fabrica, n, AGORA + 2 * HORA, "http://radar.localhost/")
    assert r.ok and r.tipo == "verificacao"
    assert n.enviadas[0].assunto == "Radar: resultado da verificação (1 imóvel)"
    assert "1000000000001" in n.enviadas[0].texto and "1000000000002" not in n.enviadas[0].texto
    with fabrica() as s:
        assert [e.tipo for e in ultimos_envios(s)] == ["verificacao"]


def test_verificacao_com_falha_registra_o_erro(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(status=StatusVisita.DESAFIO), AGORA)
    r = enviar_verificacao(fabrica, NotificadorFalso(falhar=True), AGORA + HORA, None)
    assert not r.ok and r.erro == "SMTPServerDisconnected"
    with fabrica() as s:
        assert ultimo_envio_ok(s, "verificacao") is None


def test_repositorio_de_envios_e_consultas(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(), AGORA + HORA)
    with fabrica.begin() as s:
        registrar_envio(s, RegistroEnvio("diario", AGORA, True, "a"))
        registrar_envio(s, RegistroEnvio("diario", AGORA + HORA, False, "b", "erro"))
    with fabrica() as s:
        assert ultimo_envio_ok(s, "diario") == AGORA
        assert ultimos_envios(s, 1) == [RegistroEnvio("diario", AGORA + HORA, False, "b", "erro")]
        assert entraram_desde(s, AGORA) == {"1000000000001"}
        assert entraram_desde(s, AGORA + HORA) == set()
        assert horarios_das_visitas(s, AGORA) == [AGORA + HORA]
        assert horarios_das_visitas(s, AGORA + 2 * HORA) == []


def test_senha_nao_vaza_no_registro_nem_na_saida(
    fabrica: sessionmaker[Session],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    class Recusa:
        def __init__(self, host: str, porta: int, timeout: int = 30) -> None:
            pass

        def __enter__(self) -> "Recusa":
            return self

        def __exit__(self, *a: object) -> None:
            return None

        def starttls(self, context: object = None) -> None:
            pass

        def login(self, usuario: str, senha: str) -> None:
            raise smtplib.SMTPAuthenticationError(535, f"bad {senha}".encode())

    _preparar(fabrica, tmp_path, [LINHA_OK])
    notificador = NotificadorSmtp(
        "h", 587, "eu", SecretStr("senha-super-secreta"), "a@b", "a@b", fabrica_smtp=Recusa
    )
    r = enviar_resumo_diario(fabrica, notificador, AGORA + HORA, None)
    assert not r.ok and r.erro is not None and "535" in r.erro
    with fabrica() as s:
        [registro] = ultimos_envios(s)
    saida = capsys.readouterr()
    tudo = f"{r!r}{registro!r}{saida.out}{saida.err}{caplog.text}"
    assert "senha-super-secreta" not in tudo


def test_criar_notificador_arquivo_e_o_padrao(tmp_path: Path) -> None:
    n = criar_notificador(_ambiente(), tmp_path)
    assert isinstance(n, NotificadorArquivo)
    n.enviar(Mensagem("Radar: nada mudou", "t", "<p>t</p>"))
    assert len(list((tmp_path / "emails").glob("*.eml"))) == 1


def test_criar_notificador_smtp_completo(tmp_path: Path) -> None:
    ambiente = _ambiente(
        notificador="smtp",
        smtp_host="h",
        smtp_usuario="u",
        smtp_senha=SecretStr("s"),
        email_remetente="a@b",
        email_destinatario="c@d",
    )
    assert isinstance(criar_notificador(ambiente, tmp_path), NotificadorSmtp)


def test_criar_notificador_smtp_nomeia_as_variaveis_faltando(tmp_path: Path) -> None:
    with pytest.raises(AmbienteInvalido) as erro:
        criar_notificador(_ambiente(notificador="smtp", smtp_host="h"), tmp_path)
    msg = str(erro.value)
    for variavel in (
        "RADAR_SMTP_USUARIO",
        "RADAR_SMTP_SENHA",
        "RADAR_EMAIL_REMETENTE",
        "RADAR_EMAIL_DESTINATARIO",
    ):
        assert variavel in msg
    assert "RADAR_SMTP_HOST" not in msg
