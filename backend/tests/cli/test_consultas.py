from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import registrar_coleta
from radar.cli.main import app
from radar.core.coleta import OrigemColeta, RegistroColeta, ResultadoColeta
from tests.cli import AVISO, _env, runner
from tests.fabricas import LINHA_OK, montar_csv

AVISO_DESCONTO = "Desconto sobre a avaliação do banco; confira o valor de mercado."


def test_coletas_mostra_tentativas(fabrica: sessionmaker[Session], url_teste: str) -> None:
    agora = datetime.now(UTC)
    with fabrica.begin() as s:
        registrar_coleta(
            s,
            RegistroColeta(
                agora - timedelta(hours=2),
                OrigemColeta.DOWNLOAD,
                ResultadoColeta.FALHA,
                status_http=302,
                erro="status 302",
                uf="SC",
            ),
        )
        registrar_coleta(
            s,
            RegistroColeta(
                agora - timedelta(hours=1),
                OrigemColeta.DOWNLOAD,
                ResultadoColeta.NOVA_VERSAO,
                status_http=200,
                entraram=3,
                sairam=1,
                alterados=2,
                uf="RS",
            ),
        )
    r = runner.invoke(app, ["coletas"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "302" in r.output and "nova versão" in r.output and "falha" in r.output
    assert "Downloads nos últimos 7 dias: 2, bloqueados (3xx): 1" in r.output
    assert "None" not in r.output
    assert "UF" in r.output and "SC" in r.output and "RS" in r.output


def test_historico_mostra_a_queda_de_preco(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    barato = LINHA_OK.replace("150.000,00", "140.000,00")
    for i, linha in enumerate((LINHA_OK, barato)):
        arquivo = tmp_path / f"v{i}.csv"
        arquivo.write_bytes(montar_csv(linha))
        runner.invoke(
            app,
            ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)],
            env=_env(url_teste),
        )
    r = runner.invoke(app, ["historico", "1000000000001"], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "entrou" in r.output and "mudou" in r.output
    assert "R$ 150.000,00" in r.output and "R$ 140.000,00" in r.output
    assert AVISO in r.output and AVISO_DESCONTO in r.output


def test_historico_numero_desconhecido(fabrica: sessionmaker[Session], url_teste: str) -> None:
    r = runner.invoke(app, ["historico", "999"], env=_env(url_teste))
    assert r.exit_code == 1 and "Imóvel 999 não encontrado no banco." in r.output
