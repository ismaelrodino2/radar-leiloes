from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    criar_anotacao,
    gravar_analise,
    gravar_configuracao,
    gravar_documento,
    gravar_texto_ocr,
    gravar_valor_mercado,
    marcar_acompanhado,
)
from radar.adapters.notificacao.arquivo import NotificadorArquivo
from radar.api.app import criar_app
from radar.core.analise import AnaliseMatricula, Onus, RegistroAnalise, TipoOnus
from radar.core.anotacoes import Ocupacao
from radar.core.configuracao import Configuracao
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from radar.core.estado import EstadoImovel
from radar.core.ordem import ORDEM_DOS_ESTADOS
from radar.core.regras import Regra
from tests.fabricas import (
    AGORA,
    AUTH,
    HORA,
    LINHA_OK,
    MUNICIPIOS_API,
    VISITA_JSON,
    _coletar_arquivo,
    _configurar,
    _preparar,
    custos,
    preferencias,
    regras,
)
from tests.ia_exemplos import MATRICULA_COM_CERTIDAO, TRECHO_PENHORA
from tests.paginas import LINKS_SFI, PAGINA_GRAVAME_COMPRADOR

FabricaSessao = sessionmaker[Session]
NUMERO = "1000000000001"
OUTRO = "1000000000002"
LINHA_OUTRO = LINHA_OK.replace(NUMERO, OUTRO).replace("150.000,00", "120.000,00")


@pytest.fixture(autouse=True)
def _sem_rede_no_edital(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("radar.api.app.baixar_edital", lambda *a: None)


def _cliente(
    fabrica: FabricaSessao,
    dados_dir: Path = Path("dados-nao-usado"),
    confianca_minima: Decimal = Decimal("0.7"),
) -> TestClient:
    return TestClient(
        criar_app(
            fabrica,
            "segredo",
            dados_dir,
            NotificadorArquivo(dados_dir),
            None,
            MUNICIPIOS_API,
            confianca_minima=confianca_minima,
        )
    )


def _visitar(fabrica: FabricaSessao, numero: str = NUMERO, **campos: Any) -> dict[str, Any]:
    corpo = {**VISITA_JSON, "numero": numero, **campos}
    r = _cliente(fabrica).post("/visitas", headers=AUTH, json=corpo)
    assert r.status_code == 200, r.text
    resposta: dict[str, Any] = r.json()
    return resposta


def _gravar_doc(fabrica: FabricaSessao, **campos: Any) -> None:
    base: dict[str, Any] = {
        "numero": NUMERO,
        "tipo": TipoDocumento.MATRICULA,
        "url": "https://exemplo.test/d.pdf",
        "status": StatusDocumento.BAIXADO,
        "tentado_em": AGORA,
    }
    with fabrica.begin() as s:
        gravar_documento(s, RegistroDocumento(**{**base, **campos}))


def test_sem_configuracao_as_rotas_de_imoveis_dao_409(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    for caminho in ("/imoveis", f"/imoveis/{NUMERO}"):
        r = c.get(caminho, headers=AUTH)
        assert r.status_code == 409, caminho
        assert r.json() == {"detail": "rode `radar configurar` primeiro"}


def test_rotas_de_imoveis_exigem_token(fabrica: FabricaSessao) -> None:
    c = _cliente(fabrica)
    for caminho in ("/imoveis", f"/imoveis/{NUMERO}", f"/documentos/{NUMERO}/matricula"):
        assert c.get(caminho).status_code == 401, caminho


def test_lista_filtra_por_estado(fabrica: FabricaSessao, tmp_path: Path) -> None:
    fora = LINHA_OK.replace(NUMERO, OUTRO).replace("PORTO ALEGRE", "CANOAS")
    _preparar(fabrica, tmp_path, [LINHA_OK, fora])
    c = _cliente(fabrica)
    r = c.get("/imoveis", params={"estado": "cabe_no_caixa"}, headers=AUTH)
    assert [i["numero"] for i in r.json()] == [NUMERO]
    r = c.get("/imoveis", params={"estado": "fora_do_funil"}, headers=AUTH)
    assert [i["numero"] for i in r.json()] == [OUTRO]
    assert c.get("/imoveis", params={"estado": "inventado"}, headers=AUTH).status_code == 422


@pytest.mark.usefixtures("rs_com_mapa")
def test_item_da_lista_traz_os_campos_em_texto(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    [item] = _cliente(fabrica).get("/imoveis", headers=AUTH).json()
    assert item == {
        "uf": "RS",
        "numero": NUMERO,
        "cidade": "PORTO ALEGRE",
        "bairro": "SÃO JOÃO",
        "modalidade": "Venda Direta Online",
        "preco": "150000.00",
        "rotulo_preco": "preço",
        "fonte": "caixa",
        "site": "Caixa",
        "leilao_em": None,
        "lance_inicial": None,
        "caixa_necessario": "60300.00",
        "sobra": "700.00",
        "so_pela_folga": False,
        "desconto": "20.00",
        "desconto_real": None,
        "estado": "cabe_no_caixa",
        "motivos": [],
        "alertas": [],
        "red_flags": [],
        "informativos": [],
        "acompanhado": False,
        "verificacao_antiga": False,
        "dados_mudaram": False,
        "link": item["link"],
        "nota_localizacao": None,
        "localizacao_fraca": False,
        "nota_provisoria": False,
        "novidade": None,
        "queda_percentual": None,
        "fotos": [],
        "ponto": None,
        "precisao_ponto": None,
        "motivo_sem_ponto": "nao_medido",
        "passou_na_etapa1": True,
        "texto_precisao": None,
        "quase_passou": False,
        "falta_caixa": None,
        "novo_na_lista": False,
    }
    assert item["link"].startswith("https://venda-imoveis.caixa.gov.br/")


def test_lance_minimo_so_no_leilao_sfi(fabrica: FabricaSessao, tmp_path: Path) -> None:
    sfi = LINHA_OUTRO.replace("Venda Direta Online", "Leilão SFI")
    _preparar(fabrica, tmp_path, [LINHA_OK, sfi], caixa_disponivel=Decimal("200000"))
    itens = {i["numero"]: i for i in _cliente(fabrica).get("/imoveis", headers=AUTH).json()}
    assert itens[NUMERO]["rotulo_preco"] == "preço"
    assert itens[OUTRO]["rotulo_preco"] == "lance mínimo"


def test_item_de_quem_nao_passou_traz_os_motivos(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], caixa_disponivel=Decimal("1000"))
    [item] = _cliente(fabrica).get("/imoveis", headers=AUTH).json()
    assert item["estado"] == "fora_do_funil" and item["motivos"] == ["caixa"]


def test_ordem_dos_estados_poe_verificado_e_cabe_primeiro() -> None:
    assert ORDEM_DOS_ESTADOS == (
        EstadoImovel.VERIFICADO,
        EstadoImovel.CABE_NO_CAIXA,
        EstadoImovel.NAO_VERIFICADO,
        EstadoImovel.RED_FLAG,
        EstadoImovel.FORA_DO_FUNIL,
        EstadoImovel.SAIU_DA_LISTA,
    )
    assert set(ORDEM_DOS_ESTADOS) == set(EstadoImovel)


def test_lista_ordena_por_estado_e_depois_por_caixa(fabrica: FabricaSessao, tmp_path: Path) -> None:
    barato = LINHA_OK.replace(NUMERO, "1000000000003").replace("150.000,00", "110.000,00")
    fora = LINHA_OK.replace(NUMERO, "1000000000004").replace("PORTO ALEGRE", "CANOAS")
    _preparar(fabrica, tmp_path, [fora, LINHA_OK, barato], caixa_disponivel=Decimal("200000"))
    itens = _cliente(fabrica).get("/imoveis", headers=AUTH).json()
    assert [i["numero"] for i in itens] == ["1000000000003", NUMERO, "1000000000004"]
    assert [i["estado"] for i in itens] == ["cabe_no_caixa", "cabe_no_caixa", "fora_do_funil"]


def test_lista_poe_o_red_flag_depois_do_cabe(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], caixa_disponivel=Decimal("200000"))
    with fabrica.begin() as s:
        criar_anotacao(s, OUTRO, date(2026, 12, 12), "ocupado", Ocupacao.OCUPADO, AGORA)
    itens = _cliente(fabrica).get("/imoveis", headers=AUTH).json()
    assert [(i["numero"], i["estado"]) for i in itens] == [
        (NUMERO, "cabe_no_caixa"),
        (OUTRO, "red_flag"),
    ]


def test_filtros_de_cidade_e_acompanhados(fabrica: FabricaSessao, tmp_path: Path) -> None:
    canoas = LINHA_OUTRO.replace("PORTO ALEGRE", "CANOAS")
    _preparar(fabrica, tmp_path, [LINHA_OK, canoas], estados={"RS": frozenset()})
    with fabrica.begin() as s:
        marcar_acompanhado(s, OUTRO, True)
    c = _cliente(fabrica)

    def numeros(**params: str) -> list[str]:
        return [i["numero"] for i in c.get("/imoveis", params=params, headers=AUTH).json()]

    assert numeros(cidade="canoas") == [OUTRO]
    assert numeros(cidade="Porto Alegre") == [NUMERO]
    assert numeros(acompanhados="true") == [OUTRO]
    assert numeros(acompanhados="false") == [NUMERO]
    assert sorted(numeros()) == [NUMERO, OUTRO]


def test_valor_de_mercado_gera_desconto_real_sem_mexer_no_da_caixa(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        gravar_valor_mercado(s, NUMERO, Decimal("200000"), AGORA)
    [item] = _cliente(fabrica).get("/imoveis", headers=AUTH).json()
    assert item["desconto"] == "20.00" and item["desconto_real"] == "25.00"
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert d["valor_mercado"] == "200000.00" and "valor de mercado" not in d["pendencias"]


def test_alerta_de_regra_desligada_vem_da_anotacao(fabrica: FabricaSessao, tmp_path: Path) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(
            s,
            Configuracao(preferencias(), custos(), regras(ligadas=frozenset())),
            datetime.now(UTC),
        )
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA)
    with fabrica.begin() as s:
        criar_anotacao(s, NUMERO, date(2026, 12, 12), "morador lá", Ocupacao.OCUPADO, AGORA)
    [item] = _cliente(fabrica).get("/imoveis", headers=AUTH).json()
    assert item["alertas"] == ["ocupado"] and item["estado"] == "cabe_no_caixa"


def test_red_flag_da_anotacao_vem_com_regra_fonte_e_nota(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        criar_anotacao(s, NUMERO, date(2026, 12, 12), "morador lá", Ocupacao.OCUPADO, AGORA)
    c = _cliente(fabrica)
    [item] = c.get("/imoveis", headers=AUTH).json()
    esperado = [{"regra": "ocupado", "fonte": "anotação sua", "nota": "anotação de 12/12/2026"}]
    assert item["estado"] == "red_flag" and item["red_flags"] == esperado
    assert item["alertas"] == []
    assert c.get(f"/imoveis/{NUMERO}", headers=AUTH).json()["red_flags"] == esperado


def test_red_flag_da_visita_aparece_na_lista(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _visitar(
        fabrica,
        texto=PAGINA_GRAVAME_COMPRADOR,
        links=[{"texto": x.texto, "href": x.href} for x in LINKS_SFI],
    )
    [item] = _cliente(fabrica).get("/imoveis", headers=AUTH).json()
    assert item["estado"] == "red_flag"
    assert [(r["regra"], r["fonte"]) for r in item["red_flags"]] == [("gravame", "página da Caixa")]


def test_alerta_de_regra_desligada_vem_da_visita(fabrica: FabricaSessao, tmp_path: Path) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(
            s,
            Configuracao(preferencias(), custos(), regras(ligadas=frozenset())),
            datetime.now(UTC),
        )
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA)
    _visitar(
        fabrica,
        texto=PAGINA_GRAVAME_COMPRADOR,
        links=[{"texto": x.texto, "href": x.href} for x in LINKS_SFI],
    )
    [item] = _cliente(fabrica).get("/imoveis", headers=AUTH).json()
    assert "gravame" in item["alertas"]


def test_detalhe_tem_caixa_decomposto_e_pendencias(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert {
        "parcela": "Reserva para dívidas",
        "valor": "18750.00",
        "origem": "regra conservadora",
    } in d["caixa"]
    assert {"parcela": "Entrada", "valor": "30000.00", "origem": "CSV + preferência"} in d["caixa"]
    assert any(p["origem"] == "parâmetro seu" for p in d["caixa"])
    assert sum(Decimal(p["valor"]) for p in d["caixa"]) == Decimal(d["caixa_necessario"])
    assert "ocupação: confira" in d["pendencias"]
    assert "valor de mercado" in d["pendencias"]
    assert "matrícula atualizada no cartório" in d["pendencias"]
    assert d["motivos_de_interesse"][0] == "cabe no seu caixa com sobra de R$ 700,00"
    assert d["numero"] == NUMERO and d["estado"] == "cabe_no_caixa"
    assert d["pode_verificar"] is True


def test_detalhe_traz_financiamento_endereco_e_etapa1(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(
        fabrica,
        tmp_path,
        [LINHA_OK],
        percentual_financiado=Decimal("70"),
        caixa_disponivel=Decimal("100000"),
    )
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert d["passou_na_etapa1"] is True
    assert d["aceita_financiamento"] is True
    assert d["financiamento_preferido"] == "70.00"
    assert d["endereco"] == "RUA EXEMPLO, N. 10"


def test_detalhe_sem_financiar_nao_tem_percentual(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], financiar=False)
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert d["financiamento_preferido"] is None


def test_detalhe_de_quem_nao_passou_diz_que_nao_passou(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], caixa_disponivel=Decimal("1000"))
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert d["passou_na_etapa1"] is False


def test_detalhe_de_quem_nao_passou_nao_tem_motivos_de_interesse(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK], caixa_disponivel=Decimal("1000"))
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert d["estado"] == "fora_do_funil" and d["motivos_de_interesse"] == []
    assert d["pode_verificar"] is False


def test_detalhe_traz_achados_combinados_com_a_marca_de_ligada(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _visitar(fabrica, imagens=["https://venda-imoveis.caixa.gov.br/fotos/F1.jpg"])
    with fabrica.begin() as s:
        criar_anotacao(s, NUMERO, date(2026, 12, 12), "liguei", Ocupacao.DESOCUPADO, AGORA)
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    achados = {a["regra"]: a for a in d["achados"]}
    assert set(achados[next(iter(achados))]) == {"regra", "resultado", "fonte", "nota", "ligada"}
    assert achados["ocupado"]["resultado"] == "passou"
    assert achados["ocupado"]["fonte"] == "anotação sua" and achados["ocupado"]["ligada"] is True
    assert "ocupação: confira" not in d["pendencias"]
    assert d["fotos"] == ["https://venda-imoveis.caixa.gov.br/fotos/F1.jpg"]


def test_detalhe_de_quem_saiu_da_lista(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        criar_anotacao(s, NUMERO, date(2026, 12, 11), "olhei por fora", None, AGORA)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK.replace(NUMERO, "1000000000003")], AGORA + HORA)
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert d["estado"] == "saiu_da_lista" and d["pode_verificar"] is False
    assert [h["evento"] for h in d["historico"]] == ["entrou", "saiu"]
    assert d["historico"][0]["preco"] == "150000.00"
    assert [a["texto"] for a in d["anotacoes"]] == ["olhei por fora"]
    assert d["anotacoes"][0]["data"] == "2026-12-11" and d["anotacoes"][0]["ocupacao"] is None


def test_detalhe_de_numero_desconhecido_da_404(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).get("/imoveis/9999999999999", headers=AUTH)
    assert r.status_code == 404 and r.json() == {"detail": "imóvel desconhecido"}


def test_detalhe_traz_edital_do_leilao_atual_com_site_como_guardado(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    sfi = LINHA_OK.replace("Venda Direta Online", "Leilão SFI")
    _preparar(fabrica, tmp_path, [sfi])
    dados = {
        "data_1o_leilao": "2027-02-01T10:00:00-03:00",
        "data_2o_leilao": None,
        "site_leilao": "www.leiloeiro-exemplo.test/leilao",
        "leiloeiro": "LEILOEIRO EXEMPLO",
    }
    _gravar_doc(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL00000000CPAEX", dados=dados)
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert d["edital"] == {
        "codigo": "EL00000000CPAEX",
        "data_1o_leilao": "2027-02-01T10:00:00-03:00",
        "data_2o_leilao": None,
        "site": "www.leiloeiro-exemplo.test/leilao",
        "leiloeiro": "LEILOEIRO EXEMPLO",
        "url_caixa": "https://venda-imoveis.caixa.gov.br/editais/EL00000000CPAEX.PDF",
    }


def test_detalhe_sem_edital_tem_edital_nulo(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    assert _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()["edital"] is None


def test_detalhe_traz_a_matricula(fabrica: FabricaSessao, tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica, dados)
    m = c.get(f"/imoveis/{NUMERO}", headers=AUTH).json()["matricula"]
    assert m == {
        "status": None,
        "url": f"https://venda-imoveis.caixa.gov.br/editais/matricula/RS/{NUMERO.zfill(13)}.pdf",
        "disponivel_local": False,
        "data_certidao": None,
        "analisada_por": None,
        "confianca": None,
        "confianca_baixa": False,
        "motivos_confianca": [],
    }
    (dados / "caixa" / "matriculas").mkdir(parents=True)
    (dados / "caixa" / "matriculas" / f"{NUMERO}.pdf").write_bytes(b"%PDF-1.4 exemplo")
    _gravar_doc(fabrica, arquivo=f"caixa/matriculas/{NUMERO}.pdf")
    m = c.get(f"/imoveis/{NUMERO}", headers=AUTH).json()["matricula"]
    assert m["status"] == "baixado" and m["disponivel_local"] is True


def test_detalhe_mostra_a_pagina_e_a_matricula_lida_por_ia_lado_a_lado(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _visitar(fabrica, links=[{"texto": x.texto, "href": x.href} for x in LINKS_SFI])
    with fabrica.begin() as s:
        doc = gravar_documento(
            s,
            RegistroDocumento(
                numero=NUMERO,
                tipo=TipoDocumento.MATRICULA,
                url="https://exemplo.test/m.pdf",
                status=StatusDocumento.BAIXADO,
                tentado_em=AGORA,
            ),
        )
        gravar_texto_ocr(s, doc, MATRICULA_COM_CERTIDAO, 85.0)
        penhora = Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA)
        analise = AnaliseMatricula((penhora,), None, date(2026, 8, 28), "ollama:qwen3:8b")
        gravar_analise(
            s,
            RegistroAnalise(
                documento_id=doc,
                numero=NUMERO,
                tipo=TipoDocumento.MATRICULA,
                modelo="ollama:qwen3:8b",
                criada_em=AGORA,
                ok=True,
                analise=analise,
                texto=None,
                erro=None,
                duracao_ms=1000,
            ),
        )
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert d["estado"] == "red_flag"
    assert d["red_flags"] == [
        {"regra": "gravame", "fonte": "matrícula, lida por IA", "nota": "R-4: penhora"}
    ]
    gravame = [a for a in d["achados_por_fonte"] if a["regra"] == "gravame"]
    assert {(a["fonte"], a["resultado"]) for a in gravame} == {
        ("página da Caixa", "passou"),
        ("matrícula, lida por IA", "achou"),
    }
    assert all(a["ligada"] for a in gravame)
    # O resultado combinado por regra continua o mesmo: vale o mais grave.
    assert {a["regra"]: a["fonte"] for a in d["achados"]}["gravame"] == "matrícula, lida por IA"
    assert d["matricula"]["data_certidao"] == "2026-08-28"
    assert d["matricula"]["analisada_por"] == "ollama:qwen3:8b"


def _gravar_matricula_com_nota(fabrica: FabricaSessao, tmp_path: Path, nota: str | None) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        doc = gravar_documento(
            s,
            RegistroDocumento(
                numero=NUMERO,
                tipo=TipoDocumento.MATRICULA,
                url="https://exemplo.test/m.pdf",
                status=StatusDocumento.BAIXADO,
                tentado_em=AGORA,
            ),
        )
        gravar_texto_ocr(s, doc, MATRICULA_COM_CERTIDAO, 85.0)
        penhora = Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA)
        analise = AnaliseMatricula((penhora,), None, date(2026, 8, 28), "ollama:qwen3:8b")
        if nota is not None:
            analise = replace(
                analise, confianca=Decimal(nota), motivos_confianca=("OCR com confiança 50",)
            )
        gravar_analise(
            s,
            RegistroAnalise(
                doc,
                NUMERO,
                TipoDocumento.MATRICULA,
                "ollama:qwen3:8b",
                AGORA,
                True,
                analise,
                None,
                None,
                1000,
            ),
        )


def test_detalhe_traz_a_confianca_e_se_ela_e_baixa(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _gravar_matricula_com_nota(fabrica, tmp_path, "0.60")
    m = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()["matricula"]
    assert m["confianca"] == "0.60" and m["confianca_baixa"] is True
    assert m["motivos_confianca"] == ["OCR com confiança 50"]
    m = (
        _cliente(fabrica, confianca_minima=Decimal("0.6"))
        .get(f"/imoveis/{NUMERO}", headers=AUTH)
        .json()["matricula"]
    )
    assert m["confianca_baixa"] is False


def test_analise_sem_nota_nao_e_dada_como_baixa_nem_alta(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _gravar_matricula_com_nota(fabrica, tmp_path, None)
    m = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()["matricula"]
    assert m["analisada_por"] == "ollama:qwen3:8b"
    assert m["confianca"] is None and m["confianca_baixa"] is False


def test_matricula_local(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).get(f"/documentos/{NUMERO}/matricula", headers=AUTH)
    assert r.status_code == 404


def test_matricula_serve_o_pdf_guardado(fabrica: FabricaSessao, tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    (dados / "caixa" / "matriculas").mkdir(parents=True)
    (dados / "caixa" / "matriculas" / f"{NUMERO}.pdf").write_bytes(b"%PDF-1.4 exemplo")
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _gravar_doc(fabrica, arquivo=f"caixa/matriculas/{NUMERO}.pdf")
    r = _cliente(fabrica, dados).get(f"/documentos/{NUMERO}/matricula", headers=AUTH)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content == b"%PDF-1.4 exemplo"


def test_matricula_com_registro_mas_sem_arquivo_da_404(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _gravar_doc(fabrica, arquivo=f"caixa/matriculas/{NUMERO}.pdf")
    r = _cliente(fabrica, tmp_path / "dados").get(f"/documentos/{NUMERO}/matricula", headers=AUTH)
    assert r.status_code == 404


@pytest.mark.parametrize("caminho", ["../segredo.pdf", "caixa/matriculas/../../../segredo.pdf"])
def test_matricula_recusa_caminho_que_foge_da_pasta(
    fabrica: FabricaSessao, tmp_path: Path, caminho: str
) -> None:
    dados = tmp_path / "dados"
    dados.mkdir()
    (tmp_path / "segredo.pdf").write_bytes(b"%PDF-1.4 fora")
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _gravar_doc(fabrica, arquivo=caminho)
    c = _cliente(fabrica, dados)
    assert c.get(f"/documentos/{NUMERO}/matricula", headers=AUTH).status_code == 404
    assert (
        c.get(f"/imoveis/{NUMERO}", headers=AUTH).json()["matricula"]["disponivel_local"] is False
    )


def test_matricula_recusa_caminho_absoluto(fabrica: FabricaSessao, tmp_path: Path) -> None:
    dados = tmp_path / "dados"
    dados.mkdir()
    fora = tmp_path / "segredo.pdf"
    fora.write_bytes(b"%PDF-1.4 fora")
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _gravar_doc(fabrica, arquivo=str(fora))
    r = _cliente(fabrica, dados).get(f"/documentos/{NUMERO}/matricula", headers=AUTH)
    assert r.status_code == 404


def test_matricula_de_numero_desconhecido_da_404(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _configurar(fabrica)
    r = _cliente(fabrica, tmp_path).get("/documentos/9999999999999/matricula", headers=AUTH)
    assert r.status_code == 404


def _sem_ocupado() -> Configuracao:
    ligadas = frozenset(Regra) - {Regra.OCUPADO}
    return Configuracao(preferencias(), custos(), regras(ligadas=ligadas))


def test_lista_poe_o_verificado_antes_do_cabe_no_caixa(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    _configurar(fabrica)
    # o verificado é o mais caro: só a ordem por estado o põe na frente
    barato = LINHA_OK.replace(NUMERO, OUTRO).replace("150.000,00", "110.000,00")
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK, barato], AGORA)
    _visitar(fabrica, NUMERO, links=[{"texto": x.texto, "href": x.href} for x in LINKS_SFI])
    itens = _cliente(fabrica).get("/imoveis", headers=AUTH).json()
    assert [(i["numero"], i["estado"]) for i in itens] == [
        (NUMERO, "verificado"),
        (OUTRO, "cabe_no_caixa"),
    ]


def test_detalhe_mostra_achado_de_regra_desligada_com_ligada_falsa(
    fabrica: FabricaSessao, tmp_path: Path
) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(s, _sem_ocupado(), datetime.now(UTC))
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA)
    with fabrica.begin() as s:
        criar_anotacao(s, NUMERO, date(2026, 12, 12), "morador", Ocupacao.OCUPADO, AGORA)
    d = _cliente(fabrica).get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    ocupado = next(a for a in d["achados"] if a["regra"] == "ocupado")
    assert ocupado["resultado"] == "achou" and ocupado["ligada"] is False


# --- rotas de escrita ---


def _detalhe_apos(c: TestClient, metodo: str, caminho: str, **kw: Any) -> Any:
    return c.request(metodo, f"/imoveis/{NUMERO}{caminho}", headers=AUTH, **kw)


def test_valor_de_mercado_e_apagar(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    d = _detalhe_apos(c, "PUT", "/valor-mercado", json={"valor": "200000.00"}).json()
    assert d["desconto_real"] == "25.00" and d["desconto"] == "20.00"
    assert d["valor_mercado"] == "200000.00"
    assert "valor de mercado" not in d["pendencias"]
    d = _detalhe_apos(c, "PUT", "/valor-mercado", json={"valor": None}).json()
    assert d["desconto_real"] is None and "valor de mercado" in d["pendencias"]


@pytest.mark.parametrize("valor", ["0", "-5", "abc", "1e30"])
def test_valor_de_mercado_precisa_ser_positivo(
    fabrica: FabricaSessao, tmp_path: Path, valor: str
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _detalhe_apos(_cliente(fabrica), "PUT", "/valor-mercado", json={"valor": valor})
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == "valor"


@pytest.mark.parametrize("valor", ["250.000", "1.5555", 2.555])
def test_valor_de_mercado_com_mais_de_duas_casas_da_422(
    fabrica: FabricaSessao, tmp_path: Path, valor: object
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _detalhe_apos(_cliente(fabrica), "PUT", "/valor-mercado", json={"valor": valor})
    assert r.status_code == 422
    assert r.json()["detail"] == [
        {"campo": "valor", "mensagem": "use no máximo 2 casas decimais (centavos)"}
    ]


def test_acompanhar_e_deixar_de_acompanhar(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    assert _detalhe_apos(c, "POST", "/acompanhar", json={"acompanhado": True}).json()["acompanhado"]
    assert [i["numero"] for i in c.get("/imoveis?acompanhados=true", headers=AUTH).json()] == [
        NUMERO
    ]
    d = _detalhe_apos(c, "POST", "/acompanhar", json={"acompanhado": False}).json()
    assert d["acompanhado"] is False


def test_anotacao_ocupado_vira_red_flag(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    _visitar(fabrica)
    d = _detalhe_apos(
        c,
        "POST",
        "/anotacoes",
        json={
            "data": "2026-12-12",
            "texto": "vizinho disse que está ocupado",
            "ocupacao": "ocupado",
        },
    ).json()
    assert d["estado"] == "red_flag"
    [nota] = d["anotacoes"]
    assert nota["texto"] == "vizinho disse que está ocupado" and nota["ocupacao"] == "ocupado"


def test_anotacao_sem_ocupacao_e_texto_aparado(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    d = _detalhe_apos(
        _cliente(fabrica),
        "POST",
        "/anotacoes",
        json={"data": "2026-12-10", "texto": "  liguei para o leiloeiro \n", "ocupacao": None},
    ).json()
    assert [(n["data"], n["texto"], n["ocupacao"]) for n in d["anotacoes"]] == [
        ("2026-12-10", "liguei para o leiloeiro", None)
    ]


@pytest.mark.parametrize(
    ("corpo", "campo"),
    [
        ({"data": "2026-12-12", "texto": "", "ocupacao": None}, "texto"),
        ({"data": "2026-12-12", "texto": "   \n", "ocupacao": None}, "texto"),
        ({"data": "2026-12-12", "texto": "x" * 2001, "ocupacao": None}, "texto"),
        ({"data": "2026-12-12", "texto": "ok", "ocupacao": "talvez"}, "ocupacao"),
        ({"data": "12/12/2026", "texto": "ok", "ocupacao": None}, "data"),
        ({"data": "9999-12-31", "texto": "ok", "ocupacao": None}, "data"),
    ],
)
def test_anotacao_invalida_da_422(
    fabrica: FabricaSessao, tmp_path: Path, corpo: dict[str, Any], campo: str
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _detalhe_apos(_cliente(fabrica), "POST", "/anotacoes", json=corpo)
    assert r.status_code == 422
    assert r.json()["detail"][0]["campo"] == campo


def test_anotacao_com_2000_caracteres_vale(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _detalhe_apos(
        _cliente(fabrica),
        "POST",
        "/anotacoes",
        json={"data": "2026-12-12", "texto": "x" * 2000, "ocupacao": None},
    )
    assert r.status_code == 200


def test_data_de_hoje_no_horario_local_vale(
    fabrica: FabricaSessao, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 02:00 UTC de 13/12 ainda é 12/12 em São Paulo: a data local de ontem à noite não é futura.
    _preparar(fabrica, tmp_path, [LINHA_OK])
    monkeypatch.setattr(
        "radar.api.esquemas.agora_utc", lambda: datetime(2026, 12, 13, 2, 0, tzinfo=UTC)
    )
    corpo = {"data": "2026-12-12", "texto": "ok", "ocupacao": None}
    assert _detalhe_apos(_cliente(fabrica), "POST", "/anotacoes", json=corpo).status_code == 200
    corpo["data"] = "2026-12-13"
    assert _detalhe_apos(_cliente(fabrica), "POST", "/anotacoes", json=corpo).status_code == 422


@pytest.mark.parametrize(
    ("metodo", "caminho", "corpo"),
    [
        ("POST", "/acompanhar", {"acompanhado": True}),
        ("PUT", "/valor-mercado", {"valor": "1000"}),
        ("POST", "/anotacoes", {"data": "2026-12-12", "texto": "ok", "ocupacao": None}),
        ("POST", "/reverificar", None),
    ],
)
def test_rotas_de_escrita_de_numero_desconhecido_da_404(
    fabrica: FabricaSessao, tmp_path: Path, metodo: str, caminho: str, corpo: Any
) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).request(
        metodo, f"/imoveis/9999999999999{caminho}", headers=AUTH, json=corpo
    )
    assert r.status_code == 404


def test_rotas_de_escrita_sem_configuracao_da_409(fabrica: FabricaSessao) -> None:
    r = _cliente(fabrica).post(f"/imoveis/{NUMERO}/reverificar", headers=AUTH)
    assert r.status_code == 409


def test_rotas_de_escrita_exigem_token(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    assert c.post(f"/imoveis/{NUMERO}/reverificar").status_code == 401
    assert c.put(f"/imoveis/{NUMERO}/valor-mercado", json={"valor": None}).status_code == 401


def test_reverificar_poe_o_imovel_de_volta_na_fila(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    _visitar(fabrica)
    assert NUMERO not in [i["numero"] for i in c.get("/fila", headers=AUTH).json()]
    d = _detalhe_apos(c, "POST", "/reverificar").json()
    assert d["numero"] == NUMERO
    assert NUMERO in [i["numero"] for i in c.get("/fila", headers=AUTH).json()]


def test_lista_e_detalhe_trazem_a_uf(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    [item] = c.get("/imoveis", headers=AUTH).json()
    assert item["uf"] == "RS"
    assert c.get(f"/imoveis/{item['numero']}", headers=AUTH).json()["uf"] == "RS"


def test_lista_traz_novidade_e_fotos(fabrica: FabricaSessao, tmp_path: Path) -> None:
    _preparar(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO], datetime.now(UTC) - timedelta(minutes=5))
    foto = "https://venda-imoveis.caixa.gov.br/fotos/F1.jpg"
    _visitar(fabrica, imagens=[foto])
    cliente = _cliente(fabrica)
    itens = {i["numero"]: i for i in cliente.get("/imoveis", headers=AUTH).json()}
    assert itens[NUMERO]["novidade"] == "novo" and itens[NUMERO]["queda_percentual"] is None
    assert itens[NUMERO]["fotos"] == [foto]
    assert itens[OUTRO]["fotos"] == []
    d = cliente.get(f"/imoveis/{NUMERO}", headers=AUTH).json()
    assert d["fotos"] == [foto] and d["novidade"] == "novo"
