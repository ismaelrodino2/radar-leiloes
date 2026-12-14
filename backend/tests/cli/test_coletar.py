import re
from pathlib import Path

import httpx
import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.download_caixa import criar_cliente
from radar.cli.main import app
from tests.cli import AVISO, ENV, _arquivos, _env, runner
from tests.fabricas import LINHA_OK, TOML_VALIDO, montar_csv


def _mock_caixa(monkeypatch: pytest.MonkeyPatch, resposta: httpx.Response) -> None:
    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(transport=httpx.MockTransport(lambda r: resposta)),
    )


def _configurar(url_teste: str, tmp_path: Path, *estados: str) -> None:
    """Grava no banco uma configuração com os estados dados (todas as cidades de cada um)."""
    linhas = "\n".join(f"{uf} = []" for uf in estados)
    toml = (
        TOML_VALIDO.replace('RS = ["Porto Alegre"]', linhas)
        .replace('"Porto Alegre - RS" = 3', "")
        .replace("[custos.itbi_por_cidade]", "")
    )
    config = tmp_path / "estados.toml"
    config.write_text(toml, encoding="utf-8")
    r = runner.invoke(app, ["configurar", "--arquivo", str(config)], env=_env(url_teste))
    assert r.exit_code == 0, r.output


def _caixa_por_estado(
    monkeypatch: pytest.MonkeyPatch, respostas: dict[str, httpx.Response]
) -> list[str]:
    pedidos: list[str] = []

    def atender(requisicao: httpx.Request) -> httpx.Response:
        uf = requisicao.url.path.rsplit("_", 1)[1].removesuffix(".csv")
        pedidos.append(uf)
        return respostas[uf]

    monkeypatch.setattr(
        "radar.cli.main.criar_cliente",
        lambda: criar_cliente(transport=httpx.MockTransport(atender)),
    )
    monkeypatch.setattr("radar.cli.main._esperar", lambda pausa: None)
    return pedidos


def test_coletar_sem_configuracao(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pedidos = _caixa_por_estado(monkeypatch, {})
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 1 and "Nenhum estado escolhido" in r.output
    assert "radar configurar" in r.output and pedidos == []


def test_coletar_imprime_por_estado(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS", "SC", "SP")
    linha_sc = LINHA_OK.replace("1000000000001", "3000000000001").replace(";RS ;", ";SC ;")
    pedidos = _caixa_por_estado(
        monkeypatch,
        {
            "RS": httpx.Response(200, content=montar_csv(LINHA_OK)),
            "SC": httpx.Response(302, headers={"Location": "/x"}),
            "SP": httpx.Response(200, content=montar_csv(linha_sc)),
        },
    )
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert pedidos == ["RS", "SC"]
    assert r.exit_code == 1
    assert "RS · nova versão · 1 entraram, 0 saíram, 0 mudaram" in r.output
    assert "SC · falha" in r.output and "302" in r.output
    assert re.search(
        r"SP · pulado: a Caixa bloqueou o download de SC; tente depois das \d{2}:\d{2}", r.output
    )
    assert (tmp_path / "caixa" / "Lista_imoveis_RS.csv").exists()


def test_coletar_diz_por_que_adiou(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS", "SC")
    _caixa_por_estado(
        monkeypatch,
        {
            "RS": httpx.Response(200, content=montar_csv(LINHA_OK)),
            "SC": httpx.Response(302, headers={"Location": "/x"}),
        },
    )
    runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert re.search(
        r"RS · adiado: a Caixa bloqueou um download há pouco; tente depois das \d\d:\d\d", r.output
    )
    assert re.search(
        r"SC · adiado: a Caixa bloqueou um download há pouco; tente depois das \d\d:\d\d", r.output
    )
    assert "menos de" not in r.output


def test_coletar_avisa_cidade_fora_da_lista(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    csv_ = montar_csv(LINHA_OK.replace("PORTO ALEGRE", "CIDADE INVENTADA"))
    _caixa_por_estado(monkeypatch, {"RS": httpx.Response(200, content=csv_)})
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert "1 imóveis de RS com cidade fora da lista do IBGE: CIDADE INVENTADA (1)" in r.output


def test_coletar_arquivo_usa_uf_do_csv(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    sp = montar_csv(LINHA_OK.replace("1000000000001", "2000000000001").replace(";RS ;", ";SP ;"))
    arquivo = tmp_path / "sp.csv"
    arquivo.write_bytes(sp)
    r = runner.invoke(
        app,
        ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)],
        env=_env(url_teste),
    )
    assert r.exit_code == 0, r.output
    assert "SP · nova versão · 1 entraram" in r.output


def test_coletar_arquivo_e_funil_do_banco(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    arquivo, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = runner.invoke(
        app,
        ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)],
        env=_env(url_teste),
    )
    assert r.exit_code == 0, r.output
    assert "nova versão · 1 entraram, 0 saíram, 0 mudaram" in r.output
    r = runner.invoke(app, ["funil", "--config", str(config)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "1000000000001" in r.output and "1 de 1 imóveis passam" in r.output and AVISO in r.output
    assert "PORTO ALEGRE – RS" in r.output


def test_coletar_mesmo_arquivo_duas_vezes_diz_sem_mudanca(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    arquivo, _ = _arquivos(tmp_path, montar_csv(LINHA_OK))
    args = ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)]
    runner.invoke(app, args, env=_env(url_teste))
    r = runner.invoke(app, args, env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert "sem mudança (mesmo arquivo da última coleta)" in r.output


def test_coletar_mostra_repetidos(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    arquivo, _ = _arquivos(tmp_path, montar_csv(LINHA_OK, LINHA_OK))
    r = runner.invoke(
        app,
        ["coletar", "--arquivo", str(arquivo), "--dados-dir", str(tmp_path)],
        env=_env(url_teste),
    )
    assert r.exit_code == 0, r.output
    assert "1 números de imóvel repetidos no CSV; ficou a primeira linha." in r.output


def test_coletar_arquivo_inexistente_registra_falha(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    r = runner.invoke(
        app,
        ["coletar", "--arquivo", str(tmp_path / "nao_existe.csv"), "--dados-dir", str(tmp_path)],
        env=_env(url_teste),
    )
    assert r.exit_code == 1 and "falha" in r.output and "Traceback" not in r.output


def test_coletar_baixa_para_dados_dir(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    _mock_caixa(monkeypatch, httpx.Response(200, content=montar_csv(LINHA_OK)))
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0, r.output
    assert (tmp_path / "caixa" / "Lista_imoveis_RS.csv").exists()


def test_coletar_302_falha_e_depois_adia(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    _mock_caixa(monkeypatch, httpx.Response(302, headers={"Location": "/x"}))
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 1 and "falha" in r.output and "302" in r.output
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=_env(url_teste))
    assert r.exit_code == 0 and "adiado" in r.output
    assert "bloqueou" in r.output


def test_funil_com_banco_vazio(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    _, config = _arquivos(tmp_path, montar_csv(LINHA_OK))
    r = runner.invoke(app, ["funil", "--config", str(config)], env=_env(url_teste))
    assert r.exit_code == 1 and "radar coletar" in r.output


def test_banco_fora_do_ar_explica_o_que_fazer(tmp_path: Path) -> None:
    env = {**ENV, "RADAR_DATABASE_URL": "postgresql+pg8000://radar:x@127.0.0.1:1/radar"}
    r = runner.invoke(app, ["coletar", "--arquivo", str(tmp_path / "a.csv")], env=env)
    assert r.exit_code == 1 and "docker compose up -d" in r.output and "Traceback" not in r.output


LINHA_COM_HORARIO = re.compile(r"^\d{2}/\d{2}/\d{4} \d{2}:\d{2}")


def _toda_linha_tem_horario(saida: str) -> None:
    linhas = [linha for linha in saida.splitlines() if linha.strip()]
    assert linhas
    for linha in linhas:
        assert LINHA_COM_HORARIO.match(linha), f"linha sem horário: {linha!r}"


def test_coletar_302_em_terminal_estreito_nao_quebra_a_linha(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _configurar(url_teste, tmp_path, "RS")
    _mock_caixa(monkeypatch, httpx.Response(302, headers={"Location": "/x"}))
    env = {**_env(url_teste), "COLUMNS": "80"}
    r = runner.invoke(app, ["coletar", "--dados-dir", str(tmp_path)], env=env)
    assert r.exit_code == 1 and "302" in r.output
    _toda_linha_tem_horario(r.output)


def test_coletar_banco_fora_do_ar_comeca_com_horario(tmp_path: Path) -> None:
    env = {"COLUMNS": "80", "RADAR_DATABASE_URL": "postgresql+pg8000://radar:x@127.0.0.1:1/radar"}
    r = runner.invoke(app, ["coletar", "--arquivo", str(tmp_path / "a.csv")], env=env)
    assert r.exit_code == 1 and "docker compose up -d" in r.output and "Traceback" not in r.output
    _toda_linha_tem_horario(r.output)


def test_coletar_sem_database_url_aponta_o_env_example(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from radar.adapters import ambiente

    original = ambiente.carregar_ambiente
    monkeypatch.setattr(
        "radar.cli.main.carregar_ambiente", lambda: original(tmp_path / "sem-env" / ".env")
    )
    monkeypatch.delenv("RADAR_DATABASE_URL", raising=False)
    r = runner.invoke(app, ["coletar", "--arquivo", str(tmp_path / "a.csv")], env={"COLUMNS": "80"})
    assert r.exit_code == 1 and ".env.example" in r.output and "Traceback" not in r.output
    _toda_linha_tem_horario(r.output)


def test_coletar_sem_tabelas_manda_rodar_o_alembic(url_teste: str, tmp_path: Path) -> None:
    url_postgres = (
        make_url(url_teste).set(database="postgres").render_as_string(hide_password=False)
    )
    env = {"COLUMNS": "200", "RADAR_DATABASE_URL": url_postgres}
    r = runner.invoke(app, ["coletar", "--arquivo", str(tmp_path / "a.csv")], env=env)
    assert r.exit_code == 1 and "alembic upgrade head" in r.output and "Traceback" not in r.output
