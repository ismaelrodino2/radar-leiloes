from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_documento,
    ler_configuracao,
    ultimas_analises,
)
from radar.adapters.ocr import OcrFalhou
from radar.core.achados import Fonte, Informativo, ResultadoRegra
from radar.core.analise import (
    AnaliseEdital,
    AnaliseFalhou,
    AnaliseMatricula,
    Onus,
    TextoOcr,
    TipoOnus,
)
from radar.core.anotacoes import Ocupacao
from radar.core.avaliado import ImovelAvaliado
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from radar.core.estado import EstadoImovel
from radar.core.regras import Regra
from radar.servicos.analise import analisar_pendentes
from radar.servicos.avaliacao import avaliar_com_estado
from radar.servicos.verificacao import registrar_visita
from tests.fabricas import AGORA, HORA, LINHA_OK, _preparar, visita
from tests.ia_exemplos import (
    EDITAL_OCUPADO,
    EDITAL_OCUPADO_LONGO,
    MATRICULA_COM_PENHORA,
    TRECHO_PENHORA,
)
from tests.paginas import LINKS_SFI, PAGINA_SEM_ONUS

NUMERO = "1000000000001"
OUTRO = "1000000000002"
LINHA_OUTRO = LINHA_OK.replace(NUMERO, OUTRO).replace("150.000,00", "120.000,00")
CERTIDAO = date(2026, 8, 28)


class OcrFalso:
    def __init__(self, texto: str) -> None:
        self.texto, self.chamadas = texto, 0
        self.lidos: list[Path] = []

    def ler_pdf(self, caminho: Path) -> TextoOcr:
        self.chamadas += 1
        self.lidos.append(caminho)
        return TextoOcr((self.texto,), 85.0)


class AnalisadorFalso:
    modelo = "dublê"

    def __init__(
        self,
        analise: AnaliseMatricula | None = None,
        erro: Exception | None = None,
        edital: AnaliseEdital | None = None,
    ) -> None:
        self.analise, self.erro, self.chamadas = analise, erro, 0
        self.edital = edital or AnaliseEdital(None, None, "dublê")
        self.textos_de_edital: list[str] = []

    def analisar_matricula(self, texto: str) -> AnaliseMatricula:
        self.chamadas += 1
        if self.erro:
            raise self.erro
        assert self.analise is not None
        return self.analise

    def analisar_edital(self, texto: str) -> AnaliseEdital:
        self.textos_de_edital.append(texto)
        return self.edital


def _analise(*onus: Onus) -> AnaliseMatricula:
    return AnaliseMatricula(tuple(onus), False, CERTIDAO, "dublê")


PENHORA = _analise(Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA))


def _gravar_doc(fabrica: sessionmaker[Session], numero: str = NUMERO, **campos: Any) -> None:
    base: dict[str, Any] = {
        "numero": numero,
        "tipo": TipoDocumento.MATRICULA,
        "url": "https://exemplo.test/d.pdf",
        "status": StatusDocumento.BAIXADO,
        "tentado_em": AGORA,
        "arquivo": f"caixa/matriculas/{numero}.pdf",
    }
    with fabrica.begin() as s:
        gravar_documento(s, RegistroDocumento(**{**base, **campos}))


def _preparar_com_matricula(
    fabrica: sessionmaker[Session], tmp_path: Path, linhas: list[str]
) -> None:
    """Coleta, configura e grava a matrícula baixada (com o PDF na pasta) de cada linha."""
    _preparar(fabrica, tmp_path, linhas)
    pasta = tmp_path / "caixa" / "matriculas"
    pasta.mkdir(parents=True, exist_ok=True)
    for linha in linhas:
        numero = linha.split(";")[0].strip()
        (pasta / f"{numero}.pdf").write_bytes(b"%PDF-1.4 exemplo")
        _gravar_doc(fabrica, numero)


def _avaliado(fabrica: sessionmaker[Session], numero: str = NUMERO) -> ImovelAvaliado:
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        [av] = avaliar_com_estado(s, configuracao, AGORA, [numero])
    return av


def test_penhora_da_matricula_vence_a_pagina(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    r = analisar_pendentes(
        fabrica, OcrFalso(MATRICULA_COM_PENHORA), AnalisadorFalso(PENHORA), tmp_path, AGORA
    )
    assert (r.analisadas, r.erros, r.pendentes) == (1, 0, 0)
    av = _avaliado(fabrica)
    assert av.estado == EstadoImovel.RED_FLAG
    [flag] = av.red_flags(frozenset({Regra.GRAVAME}))
    assert flag.fonte == Fonte.MATRICULA_IA and flag.nota == "R-4: penhora"
    # As duas fontes ficam lado a lado: a página diz que passou, a matrícula lida por IA achou.
    gravame = {(a.fonte, a.resultado) for a in av.achados_por_fonte if a.regra == Regra.GRAVAME}
    assert (Fonte.PAGINA, ResultadoRegra.PASSOU) in gravame
    assert (Fonte.MATRICULA_IA, ResultadoRegra.ACHOU) in gravame
    assert av.data_certidao == CERTIDAO and av.analisada_por == "dublê"


def test_ocr_curto_nao_chama_o_modelo(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    analisador = AnalisadorFalso()
    r = analisar_pendentes(fabrica, OcrFalso("pouco texto"), analisador, tmp_path, AGORA)
    assert r.erros == 1 and analisador.chamadas == 0
    av = _avaliado(fabrica)
    assert av.estado == EstadoImovel.CABE_NO_CAIXA
    assert not [a for a in av.achados_por_fonte if a.fonte == Fonte.MATRICULA_IA]
    with fabrica() as s:
        assert ultimas_analises(s) == {}
    # O texto guardado não muda numa nova rodada: o documento deixa de ser pendente.
    r = analisar_pendentes(fabrica, OcrFalso("pouco texto"), analisador, tmp_path, AGORA + HORA)
    assert (r.analisadas, r.erros, r.pendentes) == (0, 0, 0)


def test_ocr_nao_e_refeito(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    fora = AnalisadorFalso(erro=AnaliseFalhou("Ollama fora do ar: rode `ollama serve`"))
    r = analisar_pendentes(fabrica, ocr, fora, tmp_path, AGORA)
    assert (r.analisadas, r.erros, r.pendentes) == (0, 1, 0)
    r = analisar_pendentes(fabrica, ocr, AnalisadorFalso(_analise()), tmp_path, AGORA + HORA)
    assert (r.analisadas, r.erros) == (1, 0)
    assert ocr.chamadas == 1
    assert ocr.lidos == [(tmp_path / "caixa" / "matriculas" / f"{NUMERO}.pdf").resolve()]
    with fabrica() as s:
        registro = ultimas_analises(s)[NUMERO][TipoDocumento.MATRICULA]
    assert registro.ok and registro.texto == MATRICULA_COM_PENHORA
    assert registro.analise == _analise() and registro.confianca_ocr == 85.0


def test_falha_num_imovel_nao_para_a_leva(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO])

    class OcrQueFalhaNoPrimeiro(OcrFalso):
        def ler_pdf(self, caminho: Path) -> TextoOcr:
            if self.chamadas == 0:
                self.chamadas += 1
                raise OcrFalhou("O OCR falhou (código 1): erro de exemplo")
            return super().ler_pdf(caminho)

    ocr = OcrQueFalhaNoPrimeiro(MATRICULA_COM_PENHORA)
    r = analisar_pendentes(fabrica, ocr, AnalisadorFalso(_analise()), tmp_path, AGORA)
    assert (r.analisadas, r.erros, r.pendentes) == (1, 1, 0)


def test_limite_deixa_o_resto_pendente(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO])
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    r = analisar_pendentes(fabrica, ocr, AnalisadorFalso(_analise()), tmp_path, AGORA, limite=1)
    assert (r.analisadas, r.erros, r.pendentes) == (1, 0, 1)
    r = analisar_pendentes(fabrica, ocr, AnalisadorFalso(_analise()), tmp_path, AGORA, limite=1)
    assert (r.analisadas, r.erros, r.pendentes) == (1, 0, 0)


def test_so_quem_passa_na_etapa_1(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    caro = LINHA_OK.replace("150.000,00", "900.000,00")
    _preparar_com_matricula(fabrica, tmp_path, [caro])
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    r = analisar_pendentes(fabrica, ocr, AnalisadorFalso(_analise()), tmp_path, AGORA)
    assert (r.analisadas, r.erros, r.pendentes) == (0, 0, 0) and ocr.chamadas == 0


def test_arquivo_que_sumiu_vira_erro(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    (tmp_path / "caixa" / "matriculas" / f"{NUMERO}.pdf").unlink()
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    r = analisar_pendentes(fabrica, ocr, AnalisadorFalso(_analise()), tmp_path, AGORA)
    assert r.erros == 1 and ocr.chamadas == 0


def test_alienacao_fiduciaria_vira_informativo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    trecho = "R-2 ALIENAÇÃO FIDUCIÁRIA. O adquirente deu o imóvel em alienação fiduciária"
    analise = _analise(Onus(TipoOnus.ALIENACAO_FIDUCIARIA, "R-2", False, trecho))
    analisar_pendentes(
        fabrica, OcrFalso(MATRICULA_COM_PENHORA), AnalisadorFalso(analise), tmp_path, AGORA
    )
    av = _avaliado(fabrica)
    assert Informativo.ALIENACAO_FIDUCIARIA in av.resultado.informativos
    assert av.estado == EstadoImovel.CABE_NO_CAIXA


def test_edital_baixado_e_lido_sem_ocr(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    _gravar_doc(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo="EL00000000CPAEX",
        arquivo="caixa/editais/EL00000000CPAEX.pdf",
        texto=EDITAL_OCUPADO_LONGO,
    )
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    ocupado = AnaliseEdital(Ocupacao.OCUPADO, EDITAL_OCUPADO[:60], "dublê")
    analisador = AnalisadorFalso(_analise(), edital=ocupado)
    r = analisar_pendentes(fabrica, ocr, analisador, tmp_path, AGORA)
    assert (r.analisadas, r.erros) == (2, 0)
    assert ocr.chamadas == 1  # só a matrícula: o edital já tem texto
    assert analisador.textos_de_edital == [EDITAL_OCUPADO_LONGO]
    av = _avaliado(fabrica)
    assert av.achados[Regra.OCUPADO].fonte == Fonte.EDITAL_IA
    assert av.achados[Regra.OCUPADO].resultado == ResultadoRegra.ACHOU
