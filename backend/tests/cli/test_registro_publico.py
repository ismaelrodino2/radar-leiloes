"""O registro do GitHub é público: nada do usuário pode aparecer nele."""

from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.nominatim import GeocoderFalhou
from radar.cli.main import app
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from radar.core.notificacao import ErroEnvio, Mensagem
from radar.servicos.coleta import RelatorioColeta
from radar.servicos.localizacao import ResumoLocalizacao
from tests.cli import _env, runner
from tests.cli.test_ciclo_cli import AGORA
from tests.cli.test_ciclo_github_cli import Rede, rede  # noqa: F401
from tests.cli.test_coletar import _configurar

ISCA = "isca-secreta"


class NotificadorQueFalha:
    canal = "smtp"

    def __init__(self) -> None:
        self.assuntos: list[str] = []

    def enviar(self, mensagem: Mensagem) -> None:
        self.assuntos.append(mensagem.assunto)
        raise ErroEnvio(f"550 {ISCA}@exemplo.com recusado por smtp.{ISCA}.com")


def _ciclo(url_teste: str, tmp_path: Path, **extra: str) -> tuple[int, str]:
    env = {
        **_env(url_teste),
        "RADAR_FONTE_LISTA": "github",
        "RADAR_REGISTRO_PUBLICO": "true",
        **extra,
    }
    r = runner.invoke(app, ["ciclo", "--dados-dir", str(tmp_path)], env=env)
    return r.exit_code, r.output + r.stderr


def _dizer(resumo: ResumoLocalizacao) -> Callable[..., ResumoLocalizacao]:
    return lambda *_a, **_k: resumo


def test_nada_do_usuario_aparece_no_registro(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    rede: Rede,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    notificador = NotificadorQueFalha()
    monkeypatch.setattr("radar.cli.main.criar_notificador", lambda *_: notificador)
    aviso = str(GeocoderFalhou(f"falhou em RUA {ISCA}"))
    monkeypatch.setattr(
        "radar.cli.main.localizar_com_geocodificador",
        _dizer(ResumoLocalizacao(3, 0, pendentes=2, aviso=aviso, longe=77)),
    )
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 1
    assert "RS · nova versão" in saida and "falha no envio; veja com `radar envios`" in saida
    assert "Localização: 3 medidos; 2 para a próxima rodada." in saida
    assert ISCA not in saida and "77" not in saida and "procura" not in saida
    assert notificador.assuntos and all(a not in saida for a in notificador.assuntos)


def test_falha_da_coleta_so_mostra_o_status(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    rede: Rede,  # noqa: F811
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    rede.lista = httpx.Response(404)
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 1 and "RS · falha (status 404); veja com `radar coletas`" in saida
    assert "O GitHub respondeu" not in saida


def test_cidade_sem_par_vira_so_a_quantidade() -> None:
    from radar.cli.registro_publico import linhas_da_coleta

    registro = RegistroColeta(AGORA, OrigemColeta.GITHUB, ResultadoColeta.FALHA, erro=ISCA, uf="RS")
    texto = "\n".join(linhas_da_coleta(RelatorioColeta(registro, 0, 0, {ISCA: 4})))
    assert "4 imóveis com cidade fora da lista do IBGE" in texto and ISCA not in texto


def test_erro_inesperado_mostra_so_o_tipo(
    fabrica: sessionmaker[Session],
    url_teste: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _configurar(url_teste, tmp_path, "RS")

    def quebrar(*_a: object, **_k: object) -> None:
        raise KeyError(ISCA)

    monkeypatch.setattr("radar.cli.main.executar_rodada_github", quebrar)
    codigo, saida = _ciclo(url_teste, tmp_path)
    assert codigo == 1 and "erro inesperado (KeyError)" in saida and ISCA not in saida


def test_registro_publico_recusa_a_fonte_caixa(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    codigo, saida = _ciclo(url_teste, tmp_path, RADAR_FONTE_LISTA="caixa")
    assert codigo == 1 and "RADAR_FONTE_LISTA=github" in saida
