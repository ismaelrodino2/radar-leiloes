from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.modelos import AnaliseModelo
from radar.adapters.banco.repositorio import (
    analises_do_imovel,
    gravar_analise,
    gravar_documento,
    gravar_texto_ocr,
    ultimas_analises,
)
from radar.core.analise import (
    AnaliseEdital,
    AnaliseMatricula,
    Onus,
    RegistroAnalise,
    TipoOnus,
    UsoModelo,
)
from radar.core.anotacoes import Ocupacao
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from tests.adapters.banco import T1, _gravar
from tests.fabricas import imovel
from tests.ia_exemplos import EDITAL_OCUPADO, MATRICULA_COM_PENHORA, TRECHO_PENHORA

NUMERO = imovel().numero


def _documento(
    s: Session,
    tipo: TipoDocumento,
    texto: str | None = None,
    quando: datetime = T1,
    codigo: str | None = None,
) -> int:
    return gravar_documento(
        s,
        RegistroDocumento(
            numero=NUMERO,
            tipo=tipo,
            url="https://exemplo.test/d.pdf",
            status=StatusDocumento.BAIXADO,
            tentado_em=quando,
            texto=texto,
            codigo=codigo,
        ),
    )


def _registro(documento_id: int, tipo: TipoDocumento, **campos: Any) -> RegistroAnalise:
    base = RegistroAnalise(
        documento_id=documento_id,
        numero=NUMERO,
        tipo=tipo,
        modelo="ollama:qwen3:8b",
        criada_em=T1,
        ok=True,
        analise=None,
        texto=None,
        erro=None,
        duracao_ms=1234,
    )
    return replace(base, **campos)


def test_analises_voltam_do_banco_com_o_texto_do_documento(
    fabrica: sessionmaker[Session],
) -> None:
    _gravar(fabrica, "a", T1, [imovel()])
    matricula = AnaliseMatricula(
        (
            Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA),
            Onus(TipoOnus.HIPOTECA, None, True, "trecho de exemplo", "AV-9 cancelamento"),
        ),
        True,
        date(2026, 8, 28),
        "ollama:qwen3:8b",
    )
    edital = AnaliseEdital(Ocupacao.OCUPADO, EDITAL_OCUPADO[:60], "ollama:qwen3:8b")
    with fabrica.begin() as s:
        doc_m = _documento(s, TipoDocumento.MATRICULA)
        gravar_texto_ocr(s, doc_m, MATRICULA_COM_PENHORA, 80.5)
        doc_e = _documento(s, TipoDocumento.EDITAL, EDITAL_OCUPADO)
        primeira = gravar_analise(
            s, _registro(doc_m, TipoDocumento.MATRICULA, analise=matricula, confianca_ocr=80.5)
        )
        gravar_analise(
            s,
            _registro(
                doc_m,
                TipoDocumento.MATRICULA,
                ok=False,
                erro="Ollama fora do ar: rode `ollama serve`",
                criada_em=T1 + timedelta(hours=1),
            ),
        )
        gravar_analise(s, _registro(doc_e, TipoDocumento.EDITAL, analise=edital))
    assert isinstance(primeira, int)
    with fabrica() as s:
        ultimas = ultimas_analises(s)
        todas = analises_do_imovel(s, NUMERO)
    m = ultimas[NUMERO][TipoDocumento.MATRICULA]
    assert m.ok and m.analise == matricula and m.texto == MATRICULA_COM_PENHORA
    assert m.confianca_ocr == 80.5 and m.duracao_ms == 1234
    e = ultimas[NUMERO][TipoDocumento.EDITAL]
    assert e.analise == edital and e.texto == EDITAL_OCUPADO
    # Todas as tentativas, da mais nova para a mais velha, com o erro.
    assert [(a.tipo, a.ok, a.erro) for a in todas] == [
        (TipoDocumento.MATRICULA, False, "Ollama fora do ar: rode `ollama serve`"),
        (TipoDocumento.EDITAL, True, None),
        (TipoDocumento.MATRICULA, True, None),
    ]


def test_analise_de_matricula_antiga_nao_vale_depois_de_um_download_novo(
    fabrica: sessionmaker[Session],
) -> None:
    _gravar(fabrica, "a", T1, [imovel()])
    analise = AnaliseMatricula((), False, None, "ollama:qwen3:8b")
    with fabrica.begin() as s:
        velho = _documento(s, TipoDocumento.MATRICULA, MATRICULA_COM_PENHORA)
        gravar_analise(s, _registro(velho, TipoDocumento.MATRICULA, analise=analise))
    with fabrica() as s:
        assert TipoDocumento.MATRICULA in ultimas_analises(s)[NUMERO]
    with fabrica.begin() as s:
        _documento(s, TipoDocumento.MATRICULA, None, quando=T1 + timedelta(days=1))
    with fabrica() as s:
        assert ultimas_analises(s) == {}


def test_ultimas_analises_filtra_por_numero_e_traz_o_codigo_do_edital(
    fabrica: sessionmaker[Session],
) -> None:
    _gravar(fabrica, "a", T1, [imovel()])
    edital = AnaliseEdital(Ocupacao.OCUPADO, EDITAL_OCUPADO[:60], "ollama:qwen3:8b")
    with fabrica.begin() as s:
        doc = _documento(s, TipoDocumento.EDITAL, EDITAL_OCUPADO, codigo="EL00000000CPAEX")
        gravar_analise(s, _registro(doc, TipoDocumento.EDITAL, analise=edital))
    with fabrica() as s:
        assert ultimas_analises(s, ["9999999999999"]) == {}
        registro = ultimas_analises(s, [NUMERO])[NUMERO][TipoDocumento.EDITAL]
    assert registro.codigo == "EL00000000CPAEX"


def test_todos_os_campos_da_analise_sobrevivem_ao_banco(fabrica: sessionmaker[Session]) -> None:
    _gravar(fabrica, "a", T1, [imovel()])
    matricula = AnaliseMatricula(
        (
            Onus(TipoOnus.PENHORA, "R-4", True, TRECHO_PENHORA, "AV-5 cancelamento da penhora"),
            Onus(TipoOnus.OUTRO, None, False, "AV-3 CONSOLIDAÇÃO", None),
        ),
        True,
        date(2026, 8, 28),
        "ollama:qwen3:8b",
        "detém a fração ideal de 50% do imóvel",
        anonimizado=True,
        versao_prompt="2026-12-13",
        tamanho_texto=1234,
        confianca=Decimal("0.60"),
        motivos_confianca=("trecho do R-9 não encontrado", "modelo forte falhou: sem crédito"),
        escalou=False,
        usos=(UsoModelo("ollama:qwen3:8b", 1200, 80, 2.5), UsoModelo("anthropic:x", 900, 60, 1.25)),
        falhou_forte=True,
    )
    edital = AnaliseEdital(
        Ocupacao.DESOCUPADO,
        "encontra-se desocupado",
        "ollama:qwen3:8b",
        anonimizado=True,
        versao_prompt="2026-12-13",
        tamanho_texto=567,
    )
    with fabrica.begin() as s:
        doc_m = _documento(s, TipoDocumento.MATRICULA, MATRICULA_COM_PENHORA)
        doc_e = _documento(s, TipoDocumento.EDITAL, EDITAL_OCUPADO, codigo="EL00000000CPAEX")
        gravar_analise(s, _registro(doc_m, TipoDocumento.MATRICULA, analise=matricula))
        gravar_analise(s, _registro(doc_e, TipoDocumento.EDITAL, analise=edital))
    with fabrica() as s:
        lidas = ultimas_analises(s)[NUMERO]
        todas = analises_do_imovel(s, NUMERO)
    assert lidas[TipoDocumento.MATRICULA].analise == matricula
    assert lidas[TipoDocumento.EDITAL].analise == edital
    assert {a.tipo: a.analise for a in todas} == {
        TipoDocumento.MATRICULA: matricula,
        TipoDocumento.EDITAL: edital,
    }


def test_analise_gravada_sem_as_chaves_novas_volta_com_os_padroes(
    fabrica: sessionmaker[Session],
) -> None:
    _gravar(fabrica, "a", T1, [imovel()])
    matricula = AnaliseMatricula((), False, None, "ollama:qwen3:8b", anonimizado=True)
    with fabrica.begin() as s:
        doc = _documento(s, TipoDocumento.MATRICULA, MATRICULA_COM_PENHORA)
        id_analise = gravar_analise(s, _registro(doc, TipoDocumento.MATRICULA, analise=matricula))
        modelo = s.get(AnaliseModelo, id_analise)
        assert modelo is not None and modelo.resultado is not None
        novas = ("anonimizado", "versao_prompt", "tamanho_texto")
        assert all(chave in modelo.resultado for chave in novas)
        modelo.resultado = {k: v for k, v in modelo.resultado.items() if k not in novas}
    with fabrica() as s:
        lida = ultimas_analises(s)[NUMERO][TipoDocumento.MATRICULA].analise
    assert lida == AnaliseMatricula((), False, None, "ollama:qwen3:8b")


def test_analise_antiga_sem_confianca_nem_usos_volta_com_os_padroes(
    fabrica: sessionmaker[Session],
) -> None:
    _gravar(fabrica, "a", T1, [imovel()])
    matricula = AnaliseMatricula(
        (), False, None, "ollama:qwen3:8b", usos=(UsoModelo("m", 1, 2, 3.0),)
    )
    with fabrica.begin() as s:
        doc = _documento(s, TipoDocumento.MATRICULA, MATRICULA_COM_PENHORA)
        id_analise = gravar_analise(s, _registro(doc, TipoDocumento.MATRICULA, analise=matricula))
        modelo = s.get(AnaliseModelo, id_analise)
        assert modelo is not None and modelo.resultado is not None
        assert "usos" in modelo.resultado and modelo.confianca is None
        assert modelo.resultado["falhou_forte"] is False
        modelo.resultado = {
            k: v for k, v in modelo.resultado.items() if k not in ("usos", "falhou_forte")
        }
        modelo.motivos_confianca = None
    with fabrica() as s:
        lida = ultimas_analises(s)[NUMERO][TipoDocumento.MATRICULA].analise
    assert lida == AnaliseMatricula((), False, None, "ollama:qwen3:8b")
    assert isinstance(lida, AnaliseMatricula) and lida.confianca is None and lida.usos == ()
    assert lida.falhou_forte is False
