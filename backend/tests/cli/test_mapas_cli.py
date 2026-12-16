from pathlib import Path

import httpx
import pytest
from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError, InterfaceError
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.conexao import criar_engine
from radar.adapters.mapas.download import CopiaMapa, FonteMapa, criar_cliente_mapas
from radar.cli.main import app
from radar.cli.mapas import TIMEOUT_CARGA_S, texto_resumo_localizacao
from radar.servicos.localizacao import ResumoLocalizacao
from radar.servicos.mapas import CargaMapas, FonteCarregada
from tests.cli import AVISO, ENV, _arquivos, _invocar_banco, runner
from tests.fabricas import LINHA_OK, montar_csv
from tests.mapas_exemplo import CIDADE, GeocoderDuble, carregar_exemplo

ATRIBUICAO = "Mapas: © colaboradores do OpenStreetMap (ODbL), também no ponto do endereço"


def referencias(tmp_path: Path, opiniao_longe: str, opiniao_vila: str) -> Path:
    caminho = tmp_path / "referencias.toml"
    caminho.write_text(
        f'[[lugar]]\nnome = "Flores"\ncidade = "{CIDADE}"\nbairro = "CENTRO"\n'
        'endereco = "RUA DAS FLORES, N. 10"\nopiniao = "medio"\n\n'
        f'[[lugar]]\nnome = "Longe"\ncidade = "{CIDADE}"\nbairro = "CENTRO"\n'
        f'endereco = ""\nopiniao = "{opiniao_longe}"\nlat = -30.0\nlon = -50.99\n\n'
        f'[[lugar]]\nnome = "Dentro da vila"\ncidade = "{CIDADE}"\nbairro = "CENTRO"\n'
        f'endereco = ""\nopiniao = "{opiniao_vila}"\nlat = -29.999\nlon = -51.2\n',
        encoding="utf-8",
    )
    return caminho


def test_calibrar_ok(mapas_vazios: Engine, url_teste: str, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    r = _invocar_banco(
        url_teste, "mapas", "calibrar", "--arquivo", referencias(tmp_path, "bom", "ruim")
    )
    assert r.exit_code == 0, r.output
    assert "Flores (medio): nota -2" in r.output
    assert "-2  Vila a 89 m (IBGE 2022)" in r.output
    assert "Endereço achado pelo número." in r.output
    assert "Longe (bom): nota 1" in r.output
    assert "Dentro da vila (ruim): nota -3" in r.output
    assert "Calibração ok" in r.output
    assert ATRIBUICAO in r.output
    assert AVISO in r.output


def test_calibrar_mostra_os_problemas(mapas_vazios: Engine, url_teste: str, tmp_path: Path) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    r = _invocar_banco(
        url_teste, "mapas", "calibrar", "--arquivo", referencias(tmp_path, "ruim", "bom")
    )
    assert r.exit_code == 0, r.output
    assert "Dentro da vila (bom) ficou fraca: nota -3" in r.output
    assert "Dentro da vila (bom, nota -3) não ficou acima de Longe (ruim, nota 1)" in r.output
    assert "Calibração ok" not in r.output


def test_calibrar_sem_mapas(mapas_vazios: Engine, url_teste: str, tmp_path: Path) -> None:
    r = _invocar_banco(
        url_teste, "mapas", "calibrar", "--arquivo", referencias(tmp_path, "bom", "ruim")
    )
    assert r.exit_code == 1
    assert "Mapas não carregados" in r.output


def test_calibrar_com_arquivo_invalido(
    mapas_vazios: Engine, url_teste: str, tmp_path: Path
) -> None:
    r = _invocar_banco(url_teste, "mapas", "calibrar", "--arquivo", tmp_path / "nada.toml")
    assert r.exit_code == 1
    assert "não achei" in r.output


LINHA_FLORES = (
    LINHA_OK.replace("PORTO ALEGRE", CIDADE)
    .replace("SÃO JOÃO", "CENTRO")
    .replace("RUA EXEMPLO, N. 10", "RUA DAS FLORES, N. 10")
)


def test_localizar(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, url_teste: str, tmp_path: Path
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    arquivo, _ = _arquivos(tmp_path, montar_csv(LINHA_FLORES))
    r = _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    assert r.exit_code == 0, r.output
    assert "Localização: 1 medido (1 pelo número); 0 já medidos." in r.output
    r = _invocar_banco(url_teste, "localizar")
    assert r.exit_code == 0, r.output
    assert "Localização: 0 medidos; 1 já medido." in r.output
    r = _invocar_banco(url_teste, "localizar", "--todos")
    assert "Localização: 1 medido (1 pelo número); 0 já medidos." in r.output


def test_localizar_sem_mapas(
    fabrica: sessionmaker[Session], mapas_vazios: Engine, url_teste: str, tmp_path: Path
) -> None:
    arquivo, _ = _arquivos(tmp_path, montar_csv(LINHA_FLORES))
    r = _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    assert r.exit_code == 0, r.output
    assert (
        "Localização: faltam os mapas (municipios): rode `radar mapas baixar` "
        "e `radar mapas carregar`."
    ) in r.output


def _fontes_falsas(monkeypatch: pytest.MonkeyPatch, resposta: httpx.Response) -> None:
    fonte = FonteMapa("setores", "https://exemplo.test/s.gpkg", "s.gpkg", None)
    monkeypatch.setattr("radar.cli.mapas.fontes_para", lambda ufs: (fonte,))
    monkeypatch.setattr(
        "radar.cli.mapas.criar_cliente_mapas",
        lambda: criar_cliente_mapas(transport=httpx.MockTransport(lambda r: resposta)),
    )


def test_baixar(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _fontes_falsas(monkeypatch, httpx.Response(200, content=b"mapa"))
    r = runner.invoke(
        app, ["mapas", "baixar", "--uf", "rs", "--uf", "SP", "--dados-dir", str(tmp_path)], env=ENV
    )
    assert r.exit_code == 0, r.output
    assert "mapas públicos de RS, SP" in r.output
    assert "setores: baixado (s.gpkg)" in r.output
    assert (tmp_path / "mapas" / "s.gpkg").read_bytes() == b"mapa"


def test_baixar_com_erro_sai_com_um(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    _fontes_falsas(monkeypatch, httpx.Response(404))
    r = runner.invoke(app, ["mapas", "baixar", "--uf", "RS", "--dados-dir", str(tmp_path)], env=ENV)
    assert r.exit_code == 1
    assert "setores: erro (o servidor respondeu 404)" in r.output


def test_baixar_com_o_ibge_fora_usa_a_copia(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    copia = CopiaMapa("https://copia.test/s.gpkg", "s_ipea.gpkg")
    fontes = (
        FonteMapa("setores", "https://ibge.test/s.gpkg", "s.gpkg", None, copia),
        FonteMapa(
            "dicionario", "https://ibge.test/d.xlsx", "d.xlsx", None, sem_copia="não faz falta"
        ),
    )

    def responder(pedido: httpx.Request) -> httpx.Response:
        if pedido.url.host == "ibge.test":
            raise httpx.ConnectTimeout("sem resposta", request=pedido)
        return httpx.Response(200, content=b"copia")

    monkeypatch.setattr("radar.cli.mapas.fontes_para", lambda ufs: fontes)
    monkeypatch.setattr("radar.adapters.mapas.download.time.sleep", lambda s: None)
    monkeypatch.setattr(
        "radar.cli.mapas.criar_cliente_mapas",
        lambda: criar_cliente_mapas(transport=httpx.MockTransport(responder)),
    )
    r = runner.invoke(app, ["mapas", "baixar", "--uf", "RS", "--dados-dir", str(tmp_path)], env=ENV)
    assert r.exit_code == 0, r.output
    assert "setores: baixado da cópia do IPEA (IBGE: sem resposta. Cópia: s_ipea.gpkg)" in r.output
    assert "dicionario: sem cópia (não faz falta)" in r.output
    assert "IBGE volta" in r.output


def test_carregar_mostra_as_linhas(
    monkeypatch: pytest.MonkeyPatch, url_teste: str, tmp_path: Path
) -> None:
    chamadas: list[dict[str, object]] = []

    def falso(
        engine: object, pasta: Path, agora: object, ufs: list[str], **opcoes: object
    ) -> CargaMapas:
        chamadas.append({"pasta": pasta, "ufs": ufs, **opcoes})
        return CargaMapas(
            {
                "RS": {
                    "setores": FonteCarregada(12345, "IPEA: 43census_tract_2022.gpkg"),
                    "comercio": FonteCarregada(7, "sul-latest.osm.pbf"),
                }
            }
        )

    monkeypatch.setattr("radar.cli.mapas.carregar_mapas", falso)
    timeouts: list[float] = []

    def engine(url: str, timeout_s: float = 5) -> object:
        timeouts.append(timeout_s)
        return criar_engine(url, timeout_s=timeout_s)

    monkeypatch.setattr("radar.cli.mapas.criar_engine", engine)
    r = _invocar_banco(
        url_teste,
        "mapas",
        "carregar",
        "--uf",
        "RS",
        "--so",
        "setores",
        "--so",
        "comercio",
        "--dados-dir",
        tmp_path,
    )
    assert r.exit_code == 0, r.output
    assert "RS setores: 12.345 linhas (IPEA: 43census_tract_2022.gpkg)" in r.output
    assert "RS comercio: 7 linhas (sul-latest.osm.pbf)" in r.output
    assert "cópia do IPEA" in r.output
    assert "radar localizar" in r.output
    assert chamadas[0]["pasta"] == tmp_path / "mapas"
    assert chamadas[0]["ufs"] == ["RS"]
    assert chamadas[0]["so"] == ["setores", "comercio"]
    assert "docker run" in str(chamadas[0]["comando"])
    assert timeouts == [TIMEOUT_CARGA_S]


def test_carregar_sem_arquivos(mapas_vazios: Engine, url_teste: str, tmp_path: Path) -> None:
    r = _invocar_banco(
        url_teste, "mapas", "carregar", "--uf", "RS", "--so", "setores", "--dados-dir", tmp_path
    )
    assert r.exit_code == 1
    assert "RS parou em setores" in r.output
    assert "rode `radar mapas baixar`" in r.output


def test_carregar_fonte_desconhecida(url_teste: str, tmp_path: Path) -> None:
    r = _invocar_banco(url_teste, "mapas", "carregar", "--so", "praias", "--dados-dir", tmp_path)
    assert r.exit_code == 1
    assert "praias" in r.output


def _carga_que_falha(erro: Exception) -> object:
    def falso(engine: object, pasta: Path, agora: object, *args: object, **opcoes: object) -> None:
        raise erro

    return falso


def test_carregar_mostra_o_motivo_quando_o_banco_recusa(
    monkeypatch: pytest.MonkeyPatch, url_teste: str, tmp_path: Path
) -> None:
    # O pg8000 traz o erro do Postgres como dicionário: M é a mensagem e D o detalhe.
    motivo = {
        "C": "23505",
        "M": 'duplicate key value violates unique constraint "setores_pkey"',
        "D": "Key (codigo)=(431490205001131) already exists.",
    }
    erro = IntegrityError("INSERT INTO mapas.setores ...", {}, Exception(motivo))
    monkeypatch.setattr("radar.cli.mapas.carregar_mapas", _carga_que_falha(erro))
    r = _invocar_banco(url_teste, "mapas", "carregar", "--uf", "RS", "--dados-dir", tmp_path)
    assert r.exit_code == 1
    assert "Não consegui falar com o banco" not in r.output
    assert "O banco recusou a carga" in r.output
    assert "setores_pkey" in r.output
    assert "431490205001131" in r.output


def test_carregar_sem_banco_no_ar(
    monkeypatch: pytest.MonkeyPatch, url_teste: str, tmp_path: Path
) -> None:
    erro = InterfaceError("SELECT 1", {}, Exception("Can't create a connection"))
    monkeypatch.setattr("radar.cli.mapas.carregar_mapas", _carga_que_falha(erro))
    r = _invocar_banco(url_teste, "mapas", "carregar", "--uf", "RS", "--dados-dir", tmp_path)
    assert r.exit_code == 1
    assert "Não consegui falar com o banco" in r.output


def test_carregar_sem_estado_escolhido(
    fabrica: sessionmaker[Session], url_teste: str, tmp_path: Path
) -> None:
    r = _invocar_banco(url_teste, "mapas", "carregar", "--dados-dir", tmp_path)
    assert r.exit_code == 1
    assert "Nenhum estado escolhido" in r.output


def test_estado_desconhecido(url_teste: str, tmp_path: Path) -> None:
    r = _invocar_banco(url_teste, "mapas", "baixar", "--uf", "XX", "--dados-dir", tmp_path)
    assert r.exit_code == 1
    assert "estado desconhecido: XX" in r.output


def test_localizar_com_o_nominatim_fora_avisa_o_que_ficou(
    fabrica: sessionmaker[Session],
    mapas_vazios: Engine,
    url_teste: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    carregar_exemplo(mapas_vazios, tmp_path)
    arquivo, _ = _arquivos(tmp_path, montar_csv(LINHA_FLORES))
    monkeypatch.setattr(
        "radar.cli.mapas.criar_geocodificador", lambda _ambiente: GeocoderDuble(falhar=True)
    )
    r = _invocar_banco(url_teste, "coletar", "--arquivo", arquivo, "--dados-dir", tmp_path)
    assert r.exit_code == 0, r.output
    assert (
        "Localização: 0 medidos; 0 já medidos. 1 endereço ficou para a próxima rodada "
        "(o Nominatim respondeu 429)."
    ) in r.output


def test_resumo_diz_quantos_ficaram_de_fora_por_estar_longe() -> None:
    texto = texto_resumo_localizacao(ResumoLocalizacao(0, 0, longe=4302))
    assert "4.302 imóveis longe do que você procura, sem procurar no mapa" in texto
