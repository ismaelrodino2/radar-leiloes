import smtplib
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.ambiente import Ambiente, AmbienteInvalido
from radar.adapters.banco.repositorio import (
    criar_anotacao,
    entraram_desde,
    gravar_analise,
    gravar_documento,
    gravar_texto_ocr,
    horarios_das_visitas,
    maior_id_do_historico,
    marcar_acompanhado,
    registrar_coleta,
    registrar_envio,
    ultimo_envio_ok,
    ultimos_envios,
)
from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.adapters.notificacao.smtp import NotificadorSmtp
from radar.core.analise import AnaliseMatricula, Onus, RegistroAnalise, TipoOnus
from radar.core.anotacoes import Ocupacao
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from radar.core.estado import StatusVisita
from radar.core.imovel import FonteImovel
from radar.core.notificacao import ErroEnvio, Mensagem, RegistroEnvio
from radar.core.regras import Regra
from radar.servicos.email import (
    criar_notificador,
    enviar_resumo_diario,
    enviar_resumo_se_houver_algo,
    enviar_verificacao,
    saude_atual,
)
from radar.servicos.verificacao import registrar_visita
from tests.fabricas import (
    AGORA,
    HORA,
    LINHA_OK,
    PORTO_ALEGRE,
    _coletar_arquivo,
    _configurar,
    _preparar,
    gravar_do_mega,
    visita,
)
from tests.ia_exemplos import MATRICULA_COM_PENHORA, TRECHO_PENHORA
from tests.paginas import LINKS_SFI, PAGINA_GRAVAME_COMPRADOR, PAGINA_SEM_ONUS

LINHA_B = LINHA_OK.replace("1000000000001", "1000000000002")


def _mudar_preco(preco: str) -> str:
    return LINHA_OK.replace("150.000,00", preco)


class NotificadorFalso:
    def __init__(self, falhar: bool = False, canal: str = "arquivo") -> None:
        self.enviadas: list[Mensagem] = []
        self.falhar = falhar
        self.canal = canal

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
        marco = ultimo_envio_ok(s, "diario", "arquivo")
        assert marco is not None and marco.enviado_em == AGORA + HORA
        assert ultimo_envio_ok(s, "verificacao", "arquivo") is None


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


def _visitar_com_gravame(fabrica: sessionmaker[Session], quando: datetime) -> None:
    registrar_visita(fabrica, visita(texto=PAGINA_GRAVAME_COMPRADOR, links=LINKS_SFI), quando)


def test_nova_visita_nao_anuncia_a_red_flag_de_novo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _visitar_com_gravame(fabrica, AGORA + HORA)
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    _visitar_com_gravame(fabrica, AGORA + 3 * HORA)
    enviar_resumo_diario(fabrica, n, AGORA + 4 * HORA, None)
    assert n.enviadas[0].assunto == "Radar: 1 red flag nova"
    assert n.enviadas[1].assunto == "Radar: nada mudou"


def test_anotacao_ocupado_vira_red_flag_nova(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    with fabrica.begin() as s:
        criar_anotacao(
            s, "1000000000001", date(2026, 12, 12), "vizinho disse", Ocupacao.OCUPADO, AGORA
        )
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    assert n.enviadas[1].assunto == "Radar: 1 red flag nova"
    assert "red flag nova: ocupado" in n.enviadas[1].texto


def test_red_flag_que_some_e_volta_e_anunciada_de_novo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _visitar_com_gravame(fabrica, AGORA + HORA)
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA + 3 * HORA)
    enviar_resumo_diario(fabrica, n, AGORA + 4 * HORA, None)
    _visitar_com_gravame(fabrica, AGORA + 5 * HORA)
    enviar_resumo_diario(fabrica, n, AGORA + 6 * HORA, None)
    assert [m.assunto for m in n.enviadas] == [
        "Radar: 1 red flag nova",
        "Radar: nada mudou",
        "Radar: 1 red flag nova",
    ]


def test_historico_gravado_depois_do_marco_com_horario_antigo_entra(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    """A coleta carimba o horário do início e grava depois: vale o id, não o horário."""
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK, LINHA_B], AGORA + HORA)
    enviar_resumo_diario(fabrica, n, AGORA + 3 * HORA, None)
    assert n.enviadas[1].assunto == "Radar: 1 novo"
    assert "1000000000002" in n.enviadas[1].texto
    assert "Nada mudou" not in n.enviadas[1].texto


def test_marco_e_por_canal(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    arquivo, smtp = NotificadorFalso(canal="arquivo"), NotificadorFalso(canal="smtp")
    enviar_resumo_diario(fabrica, arquivo, AGORA + HORA, None)
    enviar_resumo_diario(fabrica, smtp, AGORA + 2 * HORA, None)
    enviar_resumo_diario(fabrica, smtp, AGORA + 3 * HORA, None)
    assert arquivo.enviadas[0].assunto == "Radar: 1 novo"
    assert [m.assunto for m in smtp.enviadas] == ["Radar: 1 novo", "Radar: nada mudou"]
    with fabrica() as s:
        assert [e.canal for e in ultimos_envios(s)] == ["smtp", "smtp", "arquivo"]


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
            s,
            RegistroColeta(
                AGORA + HORA, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, 302, uf="RS"
            ),
        )
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    assert n.enviadas[0].texto.startswith(
        "Atenção: RS: a última coleta falhou (status 302); "
        "última coleta que deu certo: 12/12/2026 12:00."
    )


def test_saude_junta_os_estados_escolhidos(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _configurar(fabrica, estados={"RS": frozenset({PORTO_ALEGRE}), "SP": frozenset()})
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA)
    with fabrica.begin() as s:
        registrar_coleta(
            s,
            RegistroColeta(
                AGORA + HORA, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, 302, uf="SP"
            ),
        )
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    texto = n.enviadas[0].texto
    assert texto.startswith("Atenção: SP: a última coleta falhou (status 302)")
    assert "RS:" not in texto.split("\n")[0]


def test_coleta_certa_ha_mais_de_26_horas_fica_em_destaque(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + timedelta(hours=27), None)
    assert n.enviadas[0].texto.startswith(
        "Atenção: RS: a última coleta que deu certo foi em 12/12/2026 12:00, há mais de 26 horas."
    )


def test_saude_da_coleta_vem_da_ultima_coleta(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    assert "Última coleta:" in n.enviadas[0].texto


def test_resumo_diario_diz_quem_ficou_de_fora(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None, ficaram_de_fora=("SC", "SP"))
    assert n.enviadas[0].texto.startswith("Atenção: não atualizaram hoje: SC, SP. ")
    assert "não atualizaram hoje: SC, SP" in n.enviadas[0].html


def test_resumo_diario_sem_ficaram_de_fora_continua_igual(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    assert "não atualizaram hoje" not in n.enviadas[0].texto


def test_ficaram_de_fora_em_ordem_alfabetica(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None, ficaram_de_fora=("SP", "RS"))
    assert "não atualizaram hoje: RS, SP." in n.enviadas[0].texto


def test_ficaram_de_fora_com_coleta_que_falhou_nao_repete_atencao(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _configurar(fabrica, estados={"RS": frozenset({PORTO_ALEGRE}), "SP": frozenset()})
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA)
    with fabrica.begin() as s:
        registrar_coleta(
            s,
            RegistroColeta(
                AGORA + HORA, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, 302, uf="SP"
            ),
        )
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None, ficaram_de_fora=("SP",))
    primeira = n.enviadas[0].texto.split("\n")[0]
    assert primeira.startswith("Atenção: não atualizaram hoje: SP. SP: a última coleta falhou")
    assert primeira.count("Atenção") == 1


def test_so_se_houver_algo_manda_quando_ha_novidade(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    registro = enviar_resumo_se_houver_algo(fabrica, n, AGORA + HORA, None)
    assert registro is not None and registro.ok and len(n.enviadas) == 1


def test_so_se_houver_algo_nao_manda_resumo_vazio_nem_registra_envio(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)  # o marco: o que já foi dito
    registro = enviar_resumo_se_houver_algo(fabrica, n, AGORA + 2 * HORA, None)
    assert registro is None and len(n.enviadas) == 1
    with fabrica() as s:
        assert len(ultimos_envios(s)) == 1


def test_so_se_houver_algo_manda_resumo_vazio_se_ha_aviso(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    registro = enviar_resumo_se_houver_algo(
        fabrica, n, AGORA + 2 * HORA, None, ficaram_de_fora=("SC",)
    )
    assert registro is not None and registro.ok and len(n.enviadas) == 2
    assert "não atualizaram hoje: SC" in n.enviadas[1].texto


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
        assert ultimo_envio_ok(s, "verificacao", "arquivo") is None


def test_repositorio_de_envios_e_consultas(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(), AGORA + HORA)
    flags = frozenset({("1000000000001", Regra.GRAVAME), ("1000000000001", Regra.OCUPADO)})
    certo = RegistroEnvio("diario", AGORA, True, "a", None, "smtp", 7, flags)
    with fabrica.begin() as s:
        registrar_envio(s, certo)
        registrar_envio(s, RegistroEnvio("diario", AGORA + HORA, False, "b", "erro", "smtp"))
        registrar_envio(s, RegistroEnvio("diario", AGORA + HORA, True, "c", None, "arquivo", 9))
    with fabrica() as s:
        assert ultimo_envio_ok(s, "diario", "smtp") == certo
        assert ultimo_envio_ok(s, "verificacao", "smtp") is None
        assert ultimos_envios(s, 2)[1] == RegistroEnvio(
            "diario", AGORA + HORA, False, "b", "erro", "smtp"
        )
        assert maior_id_do_historico(s) == 1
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


def test_penhora_lida_por_ia_vira_red_flag_nova(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    with fabrica.begin() as s:
        doc = gravar_documento(
            s,
            RegistroDocumento(
                numero="1000000000001",
                tipo=TipoDocumento.MATRICULA,
                url="https://exemplo.test/m.pdf",
                status=StatusDocumento.BAIXADO,
                tentado_em=AGORA,
            ),
        )
        gravar_texto_ocr(s, doc, MATRICULA_COM_PENHORA, 85.0)
        penhora = Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA)
        gravar_analise(
            s,
            RegistroAnalise(
                documento_id=doc,
                numero="1000000000001",
                tipo=TipoDocumento.MATRICULA,
                modelo="dublê",
                criada_em=AGORA + HORA,
                ok=True,
                analise=AnaliseMatricula((penhora,), None, None, "dublê"),
                texto=None,
                erro=None,
                duracao_ms=1000,
            ),
        )
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    assert n.enviadas[1].assunto == "Radar: 1 red flag nova"
    assert "red flag nova: gravame (matrícula, lida por IA — confira no PDF)" in n.enviadas[1].texto


def test_lista_parada_manda_o_email_mesmo_sem_novidade(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])  # lista gerada em 11/12/2026
    quando = AGORA + timedelta(days=5)
    with fabrica.begin() as s:
        registrar_envio(
            s,
            RegistroEnvio(
                "diario", quando - HORA, True, "Radar", canal="arquivo", historico_ate=999
            ),
        )
        registrar_coleta(
            s,
            RegistroColeta(quando, OrigemColeta.DOWNLOAD, ResultadoColeta.SEM_MUDANCA, uf="RS"),
        )
    n = NotificadorFalso()
    enviar_resumo_se_houver_algo(fabrica, n, quando, None)
    assert n.enviadas[0].texto.startswith("Atenção: RS: a lista é de 11/12/2026 e não muda há")


def test_lembrete_do_leilao_sai_uma_vez(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    lote = gravar_do_mega(fabrica, AGORA, "MEGA-1")
    with fabrica.begin() as s:
        marcar_acompanhado(s, "MEGA-1", True)
    assert lote.lote is not None and lote.lote.leilao_em is not None
    vespera = lote.lote.leilao_em - timedelta(days=1)
    enviar_resumo_diario(fabrica, NotificadorFalso(), vespera - timedelta(days=5), None)
    enviar_resumo_diario(fabrica, NotificadorFalso(falhar=True), vespera, None)
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, vespera, None)  # o que falhou não conta como lembrado
    enviar_resumo_diario(fabrica, n, vespera + HORA, None)
    assert "Leilão em até 3 dias" in n.enviadas[0].texto
    assert "Leilão em até 3 dias" not in n.enviadas[1].texto
    outro_canal = NotificadorFalso(canal="smtp")
    enviar_resumo_diario(fabrica, outro_canal, vespera + HORA, None)
    assert "Leilão em até 3 dias" in outro_canal.enviadas[0].texto


def test_falha_do_mega_aparece_na_saude(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    falha = RegistroColeta(
        AGORA,
        OrigemColeta.DOWNLOAD,
        ResultadoColeta.FALHA,
        status_http=403,
        uf="RS",
        fonte=FonteImovel.MEGA,
    )
    with fabrica.begin() as s:
        registrar_coleta(s, falha)
        assert saude_atual(s, AGORA).texto.endswith("leitura do Mega falhou (status 403).")
