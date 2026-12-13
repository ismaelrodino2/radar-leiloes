from datetime import timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.cli.main import app
from radar.core.estado import StatusVisita
from radar.servicos.verificacao import registrar_visita
from tests.cli import _env, runner
from tests.fabricas import AGORA, LINHA_OK, _preparar, visita

TEXTO = "Imóvel de exemplo.\n" + "RUA EXEMPLO. " * 100  # 1319 caracteres


def _gravar(fabrica: sessionmaker[Session], tmp_path: Path) -> tuple[int, int]:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    primeira = registrar_visita(fabrica, visita(texto=TEXTO), AGORA)
    segunda = registrar_visita(
        fabrica,
        visita(status=StatusVisita.ERRO, texto="", erro="tempo esgotado"),
        AGORA + timedelta(minutes=1),
    )
    return primeira, segunda


def test_visitas_lista_da_mais_recente_para_a_mais_antiga(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _gravar(fabrica, tmp_path)
    r = runner.invoke(app, ["visitas"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "1000000000001" in r.output
    assert r.output.index("erro") < r.output.index("ok")
    assert "1319" in r.output  # tamanho do texto da primeira visita
    assert "Estudo e triagem" in r.output


def test_visitas_respeita_o_limite(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _gravar(fabrica, tmp_path)
    r = runner.invoke(app, ["visitas", "--limite", "1"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "erro" in r.output and "1319" not in r.output


def test_visitas_sem_nenhuma(fabrica: sessionmaker[Session], url_teste: str) -> None:
    r = runner.invoke(app, ["visitas"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "Nenhuma visita no banco ainda." in r.output


def test_visitas_texto_imprime_o_texto_bruto(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    primeira, _ = _gravar(fabrica, tmp_path)
    r = runner.invoke(app, ["visitas", "texto", str(primeira)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert r.output == TEXTO + "\n"


def test_visitas_texto_id_desconhecido(fabrica: sessionmaker[Session], url_teste: str) -> None:
    r = runner.invoke(app, ["visitas", "texto", "999"], env=_env(url_teste))
    assert r.exit_code == 1 and "Visita 999 não encontrada no banco." in r.output
