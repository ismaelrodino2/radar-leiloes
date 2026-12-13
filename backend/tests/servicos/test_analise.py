from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    analises_do_imovel,
    criar_anotacao,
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
from radar.core.pagina import Link
from radar.core.regras import Regra
from radar.servicos.analise import analisar_pendentes
from radar.servicos.avaliacao import DetalheImovel, avaliar_com_estado, detalhar_imovel
from radar.servicos.verificacao import registrar_visita
from tests.fabricas import AGORA, HORA, LINHA_OK, _coletar_arquivo, _preparar, visita
from tests.ia_exemplos import (
    EDITAL_OCUPADO,
    EDITAL_OCUPADO_LONGO,
    MATRICULA_COM_CERTIDAO,
    MATRICULA_COM_PENHORA,
    MATRICULA_FRACAO_IDEAL,
    MATRICULA_PENHORA_COM_CNPJ,
    TRECHO_FRACAO,
    TRECHO_IMOVEL_INTEIRO,
    TRECHO_PENHORA,
    TRECHO_PENHORA_ANONIMIZADO,
)
from tests.paginas import LINKS_SFI, PAGINA_SEM_ONUS

NUMERO = "1000000000001"
OUTRO = "1000000000002"
LINHA_OUTRO = LINHA_OK.replace(NUMERO, OUTRO).replace("150.000,00", "120.000,00")
LINHA_LEILAO = LINHA_OK.replace("Venda Direta Online", "Leilão SFI")
CODIGO = "EL00000000CPAEX"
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
        self.confiancas_ocr: list[float | None] = []
        self.edital = edital or AnaliseEdital(None, None, "dublê")
        self.editais: list[tuple[str, str, str]] = []

    def analisar_matricula(
        self, texto: str, confianca_ocr: float | None = None
    ) -> AnaliseMatricula:
        self.chamadas += 1
        self.confiancas_ocr.append(confianca_ocr)
        if self.erro:
            raise self.erro
        assert self.analise is not None
        return self.analise

    def analisar_edital(self, texto: str, numero: str, endereco: str) -> AnaliseEdital:
        self.editais.append((texto, numero, endereco))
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
    fabrica: sessionmaker[Session], tmp_path: Path, linhas: list[str], **pref: Any
) -> None:
    """Coleta, configura e grava a matrícula baixada (com o PDF na pasta) de cada linha."""
    _preparar(fabrica, tmp_path, linhas, **pref)
    pasta = tmp_path / "caixa" / "matriculas"
    pasta.mkdir(parents=True, exist_ok=True)
    for linha in linhas:
        numero = linha.split(";")[0].strip()
        (pasta / f"{numero}.pdf").write_bytes(b"%PDF-1.4 exemplo")
        _gravar_doc(fabrica, numero)


def _erros(fabrica: sessionmaker[Session], numero: str = NUMERO) -> list[str | None]:
    with fabrica() as s:
        return [a.erro for a in analises_do_imovel(s, numero) if not a.ok]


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
        fabrica, OcrFalso(MATRICULA_COM_CERTIDAO), AnalisadorFalso(PENHORA), tmp_path, AGORA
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


def test_data_da_certidao_que_nao_esta_no_texto_nao_aparece(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    analisar_pendentes(
        fabrica, OcrFalso(MATRICULA_COM_PENHORA), AnalisadorFalso(PENHORA), tmp_path, AGORA
    )
    av = _avaliado(fabrica)
    assert av.data_certidao is None and av.analisada_por == "dublê"


def test_leitura_externa_confere_o_trecho_no_texto_anonimizado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    onus = Onus(TipoOnus.PENHORA, "R-7", False, TRECHO_PENHORA_ANONIMIZADO)
    externa = AnaliseMatricula((onus,), None, None, "anthropic:x", anonimizado=True)
    analisar_pendentes(
        fabrica, OcrFalso(MATRICULA_PENHORA_COM_CNPJ), AnalisadorFalso(externa), tmp_path, AGORA
    )
    av = _avaliado(fabrica)
    assert av.estado == EstadoImovel.RED_FLAG
    [flag] = av.red_flags(frozenset({Regra.GRAVAME}))
    assert flag.fonte == Fonte.MATRICULA_IA and flag.nota == "R-7: penhora"


def test_ocr_curto_nao_chama_o_modelo(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    analisador = AnalisadorFalso()
    r = analisar_pendentes(fabrica, OcrFalso("pouco texto"), analisador, tmp_path, AGORA)
    assert r.erros == 1 and analisador.chamadas == 0
    assert _erros(fabrica) == ["OCR sem texto suficiente"]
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
    # O documento com erro volta na próxima execução: continua pendente.
    assert (r.analisadas, r.erros, r.pendentes) == (0, 1, 1)
    assert _erros(fabrica) == ["Ollama fora do ar: rode `ollama serve`"]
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
    assert (r.analisadas, r.erros, r.pendentes) == (1, 1, 1)
    erros = _erros(fabrica, OUTRO) + _erros(fabrica, NUMERO)
    assert erros == ["O OCR falhou (código 1): erro de exemplo"]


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
    [erro] = _erros(fabrica)
    assert erro is not None and erro.startswith("PDF não encontrado na pasta de dados")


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


DADOS_EDITAL = {
    "data_1o_leilao": "2027-02-01T10:00:00-03:00",
    "data_2o_leilao": None,
    "site_leilao": None,
    "leiloeiro": None,
}
OCUPADO = AnaliseEdital(Ocupacao.OCUPADO, EDITAL_OCUPADO[:60], "dublê")


def _preparar_leilao_com_edital(
    fabrica: sessionmaker[Session], tmp_path: Path, codigo: str = CODIGO
) -> None:
    # No leilão entra a comissão do leiloeiro: um caixa maior para passar na etapa 1.
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_LEILAO], caixa_disponivel=Decimal("80000"))
    _gravar_doc(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo=codigo,
        arquivo=f"caixa/editais/{codigo}.pdf",
        texto=EDITAL_OCUPADO_LONGO,
        dados=DADOS_EDITAL,
    )


def _ocupado_por_ia(fabrica: sessionmaker[Session]) -> bool:
    return any(a.fonte == Fonte.EDITAL_IA for a in _avaliado(fabrica).achados_por_fonte)


def test_edital_vigente_e_lido_sem_ocr_e_sobre_o_imovel(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_leilao_com_edital(fabrica, tmp_path)
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    analisador = AnalisadorFalso(_analise(), edital=OCUPADO)
    r = analisar_pendentes(fabrica, ocr, analisador, tmp_path, AGORA)
    assert (r.analisadas, r.erros) == (2, 0)
    assert ocr.chamadas == 1  # só a matrícula: o edital já tem texto
    # O edital pode ter vários lotes: o modelo recebe o número e o endereço do imóvel.
    assert analisador.editais == [(EDITAL_OCUPADO_LONGO, NUMERO, "RUA EXEMPLO, N. 10")]
    av = _avaliado(fabrica)
    assert av.achados[Regra.OCUPADO].fonte == Fonte.EDITAL_IA
    assert av.achados[Regra.OCUPADO].resultado == ResultadoRegra.ACHOU


def test_edital_deixa_de_valer_quando_a_modalidade_vira_venda_direta(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_leilao_com_edital(fabrica, tmp_path)
    analisar_pendentes(
        fabrica,
        OcrFalso(MATRICULA_COM_PENHORA),
        AnalisadorFalso(_analise(), edital=OCUPADO),
        tmp_path,
        AGORA,
    )
    assert _ocupado_por_ia(fabrica), _erros(fabrica)
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK], AGORA + HORA)
    assert not _ocupado_por_ia(fabrica)


def test_visita_com_edital_novo_ignora_a_analise_do_antigo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_leilao_com_edital(fabrica, tmp_path)
    analisar_pendentes(
        fabrica,
        OcrFalso(MATRICULA_COM_PENHORA),
        AnalisadorFalso(_analise(), edital=OCUPADO),
        tmp_path,
        AGORA,
    )
    assert _ocupado_por_ia(fabrica), _erros(fabrica)
    novo = "https://venda-imoveis.caixa.gov.br/editais/EL00000000CPAEY.PDF"
    links = tuple(Link(x.texto, novo) if x.href.endswith(f"{CODIGO}.PDF") else x for x in LINKS_SFI)
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=links), AGORA + HORA)
    assert not _ocupado_por_ia(fabrica)


def test_so_o_edital_vigente_entra_na_fila(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    _preparar_leilao_com_edital(fabrica, tmp_path)
    # A última visita leu outro código: o edital guardado não é o vigente.
    novo = "https://venda-imoveis.caixa.gov.br/editais/EL00000000CPAEY.PDF"
    links = tuple(Link(x.texto, novo) if x.href.endswith(f"{CODIGO}.PDF") else x for x in LINKS_SFI)
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=links), AGORA)
    analisador = AnalisadorFalso(_analise(), edital=OCUPADO)
    r = analisar_pendentes(fabrica, OcrFalso(MATRICULA_COM_PENHORA), analisador, tmp_path, AGORA)
    assert (r.analisadas, r.erros, r.pendentes) == (1, 0, 0)
    assert analisador.editais == []


def test_edital_de_venda_direta_nao_entra_na_fila(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    _gravar_doc(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo=CODIGO,
        texto=EDITAL_OCUPADO_LONGO,
        dados=DADOS_EDITAL,
    )
    analisador = AnalisadorFalso(_analise(), edital=OCUPADO)
    analisar_pendentes(fabrica, OcrFalso(MATRICULA_COM_PENHORA), analisador, tmp_path, AGORA)
    assert analisador.editais == []


def test_edital_sem_codigo_nao_entra_na_fila_sem_edital_vigente(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    _gravar_doc(fabrica, tipo=TipoDocumento.EDITAL, codigo=None, texto=EDITAL_OCUPADO_LONGO)
    analisador = AnalisadorFalso(_analise(), edital=OCUPADO)
    r = analisar_pendentes(fabrica, OcrFalso(MATRICULA_COM_PENHORA), analisador, tmp_path, AGORA)
    assert (r.analisadas, r.pendentes) == (1, 0) and analisador.editais == []


def _fracao_lida_do_banco(
    fabrica: sessionmaker[Session], tmp_path: Path, texto: str, fracao: bool, trecho: str
) -> ResultadoRegra:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    analise = AnaliseMatricula((), fracao, CERTIDAO, "dublê", trecho)
    analisar_pendentes(fabrica, OcrFalso(texto), AnalisadorFalso(analise), tmp_path, AGORA)
    [achado] = [
        a
        for a in _avaliado(fabrica).achados_por_fonte
        if a.regra == Regra.FRACAO_IDEAL and a.fonte == Fonte.MATRICULA_IA
    ]
    return achado.resultado


def test_fracao_ideal_com_trecho_vira_achou_depois_do_banco(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    resultado = _fracao_lida_do_banco(
        fabrica, tmp_path, MATRICULA_FRACAO_IDEAL, True, TRECHO_FRACAO
    )
    assert resultado == ResultadoRegra.ACHOU


def test_imovel_inteiro_com_trecho_passa_depois_do_banco(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    resultado = _fracao_lida_do_banco(
        fabrica, tmp_path, MATRICULA_COM_PENHORA, False, TRECHO_IMOVEL_INTEIRO
    )
    assert resultado == ResultadoRegra.PASSOU


# R16: a leitura da ocupação pela IA e a anotação do usuário.
DESOCUPADO_IA = AnaliseEdital(
    Ocupacao.DESOCUPADO, "O imóvel do lote encontra-se desocupado", "dublê"
)
OCUPACAO_INVENTADA = AnaliseEdital(Ocupacao.OCUPADO, "o imóvel segue ocupado pelo antigo", "dublê")


def _leilao_visitado_e_lido(
    fabrica: sessionmaker[Session], tmp_path: Path, edital: AnaliseEdital, texto: str
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_LEILAO], caixa_disponivel=Decimal("80000"))
    _gravar_doc(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo=CODIGO,
        arquivo=f"caixa/editais/{CODIGO}.pdf",
        texto=texto,
        dados=DADOS_EDITAL,
    )
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    analisar_pendentes(
        fabrica,
        OcrFalso(MATRICULA_COM_PENHORA),
        # Matrícula sem ônus nem fração: só a ocupação decide entre verificado e o resto.
        AnalisadorFalso(AnaliseMatricula((), None, None, "dublê"), edital=edital),
        tmp_path,
        AGORA,
    )


def _anotar(fabrica: sessionmaker[Session], ocupacao: Ocupacao) -> None:
    with fabrica.begin() as s:
        criar_anotacao(s, NUMERO, date(2026, 12, 12), "liguei para conferir", ocupacao, AGORA)


def _detalhe(fabrica: sessionmaker[Session]) -> DetalheImovel:
    with fabrica() as s:
        configuracao = ler_configuracao(s)
        assert configuracao is not None
        detalhe = detalhar_imovel(s, configuracao, NUMERO, AGORA)
    assert detalhe is not None
    return detalhe


EDITAL_DESOCUPADO_LONGO = EDITAL_OCUPADO_LONGO.replace(
    EDITAL_OCUPADO, "O imóvel do lote encontra-se desocupado, segundo a vistoria."
)


def test_ocupacao_nao_verificada_pela_ia_nao_rebaixa_o_estado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _leilao_visitado_e_lido(fabrica, tmp_path, OCUPACAO_INVENTADA, EDITAL_OCUPADO_LONGO)
    detalhe = _detalhe(fabrica)
    assert detalhe.avaliado.estado == EstadoImovel.VERIFICADO
    # O detalhe mostra a leitura, com a nota, e a pendência continua.
    [lido] = [a for a in detalhe.avaliado.achados_por_fonte if a.fonte == Fonte.EDITAL_IA]
    assert lido.resultado == ResultadoRegra.NAO_VERIFICADO
    assert "ocupação: confira" in detalhe.pendencias


def test_anotacao_desocupado_decide_contra_a_ia_que_leu_ocupado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _leilao_visitado_e_lido(fabrica, tmp_path, OCUPADO, EDITAL_OCUPADO_LONGO)
    assert _avaliado(fabrica).estado == EstadoImovel.RED_FLAG
    _anotar(fabrica, Ocupacao.DESOCUPADO)
    detalhe = _detalhe(fabrica)
    assert detalhe.avaliado.estado == EstadoImovel.VERIFICADO
    assert detalhe.achados[Regra.OCUPADO].fonte == Fonte.ANOTACAO
    assert "ocupação: confira" not in detalhe.pendencias
    # A leitura da IA continua à vista, ao lado da anotação.
    fontes = {a.fonte for a in detalhe.avaliado.achados_por_fonte if a.regra == Regra.OCUPADO}
    assert fontes == {Fonte.EDITAL_IA, Fonte.ANOTACAO}


def test_anotacao_ocupado_decide_contra_a_ia_que_leu_desocupado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _leilao_visitado_e_lido(fabrica, tmp_path, DESOCUPADO_IA, EDITAL_DESOCUPADO_LONGO)
    _anotar(fabrica, Ocupacao.OCUPADO)
    assert _avaliado(fabrica).estado == EstadoImovel.RED_FLAG


def test_desocupado_lido_pela_ia_nao_tira_a_pendencia_de_ocupacao(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _leilao_visitado_e_lido(fabrica, tmp_path, DESOCUPADO_IA, EDITAL_DESOCUPADO_LONGO)
    detalhe = _detalhe(fabrica)
    assert detalhe.achados[Regra.OCUPADO].resultado == ResultadoRegra.PASSOU
    assert detalhe.avaliado.estado == EstadoImovel.VERIFICADO
    assert "ocupação: confira" in detalhe.pendencias


def test_edital_com_pouco_texto_no_pdf_passa_pelo_ocr(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_LEILAO], caixa_disponivel=Decimal("80000"))
    pasta = tmp_path / "caixa" / "editais"
    pasta.mkdir(parents=True)
    (pasta / f"{CODIGO}.pdf").write_bytes(b"%PDF-1.4 exemplo")
    _gravar_doc(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo=CODIGO,
        arquivo=f"caixa/editais/{CODIGO}.pdf",
        texto="EDITAL Nº 0000/0000 (página escaneada, quase sem texto)",
        dados=DADOS_EDITAL,
    )
    ocr = OcrFalso(EDITAL_OCUPADO_LONGO)
    analisador = AnalisadorFalso(_analise(), edital=OCUPADO)
    r = analisar_pendentes(fabrica, ocr, analisador, tmp_path, AGORA)
    assert (r.analisadas, r.erros) == (2, 0), _erros(fabrica)
    assert ocr.chamadas == 2
    assert [texto for texto, _, _ in analisador.editais] == [EDITAL_OCUPADO_LONGO]


def test_edital_sem_o_numero_do_imovel_nao_vai_ao_modelo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_LEILAO], caixa_disponivel=Decimal("80000"))
    _gravar_doc(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo=CODIGO,
        texto=EDITAL_OCUPADO_LONGO.replace("0.1000.0000000-01", "0.1000.0000000-09"),
        dados=DADOS_EDITAL,
    )
    analisador = AnalisadorFalso(_analise(), edital=OCUPADO)
    r = analisar_pendentes(fabrica, OcrFalso(MATRICULA_COM_PENHORA), analisador, tmp_path, AGORA)
    assert (r.analisadas, r.erros, r.pendentes) == (1, 1, 0)
    assert analisador.editais == []
    assert _erros(fabrica) == ["número do imóvel não aparece no edital"]


def test_edital_longo_vai_ao_modelo_recortado_e_confere_no_texto_inteiro(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_LEILAO], caixa_disponivel=Decimal("80000"))
    longo = "ABERTURA DO EDITAL. " * 400 + EDITAL_OCUPADO_LONGO + " ANEXO SEM IMÓVEL." * 400
    _gravar_doc(fabrica, tipo=TipoDocumento.EDITAL, codigo=CODIGO, texto=longo, dados=DADOS_EDITAL)
    analisador = AnalisadorFalso(_analise(), edital=OCUPADO)
    analisar_pendentes(fabrica, OcrFalso(MATRICULA_COM_PENHORA), analisador, tmp_path, AGORA)
    [(recebido, _, _)] = analisador.editais
    assert EDITAL_OCUPADO_LONGO in recebido and len(recebido) < len(longo)
    assert _ocupado_por_ia(fabrica)
    assert _avaliado(fabrica).achados[Regra.OCUPADO].resultado == ResultadoRegra.ACHOU


def test_a_confianca_do_ocr_do_documento_vai_para_o_analisador(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    analisador = AnalisadorFalso(PENHORA)
    analisar_pendentes(fabrica, OcrFalso(MATRICULA_COM_PENHORA), analisador, tmp_path, AGORA)
    assert analisador.confiancas_ocr == [85.0]


def _baixa(
    escalou: bool = False, confianca: str | None = "0.50", falhou_forte: bool = False
) -> AnaliseMatricula:
    nota = Decimal(confianca) if confianca is not None else None
    return replace(PENHORA, confianca=nota, escalou=escalou, falhou_forte=falhou_forte)


LIMIAR = Decimal("0.7")


def test_confianca_baixa_volta_para_a_fila_so_com_forte_configurado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    analisar_pendentes(fabrica, ocr, AnalisadorFalso(_baixa()), tmp_path, AGORA)
    # Sem modelo forte, reler não adiantaria: a análise fica como está.
    r = analisar_pendentes(fabrica, ocr, AnalisadorFalso(_baixa()), tmp_path, AGORA + HORA)
    assert (r.analisadas, r.pendentes) == (0, 0)
    # Com modelo forte, o documento volta; depois de escalar, não volta mais.
    r = analisar_pendentes(
        fabrica,
        ocr,
        AnalisadorFalso(_baixa(escalou=True)),
        tmp_path,
        AGORA + 2 * HORA,
        reler_abaixo_de=LIMIAR,
    )
    assert (r.analisadas, r.pendentes) == (1, 0)
    analisador = AnalisadorFalso(_baixa())
    r = analisar_pendentes(
        fabrica, ocr, analisador, tmp_path, AGORA + 3 * HORA, reler_abaixo_de=LIMIAR
    )
    assert (r.analisadas, analisador.chamadas) == (0, 0)


def test_analise_antiga_sem_nota_tambem_volta_com_forte(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    analisar_pendentes(fabrica, ocr, AnalisadorFalso(_baixa(confianca=None)), tmp_path, AGORA)
    r = analisar_pendentes(
        fabrica,
        ocr,
        AnalisadorFalso(_baixa(escalou=True)),
        tmp_path,
        AGORA + HORA,
        reler_abaixo_de=LIMIAR,
    )
    assert r.analisadas == 1


def test_confianca_no_limiar_ou_acima_nao_volta(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    analisar_pendentes(fabrica, ocr, AnalisadorFalso(_baixa(confianca="0.70")), tmp_path, AGORA)
    r = analisar_pendentes(
        fabrica, ocr, AnalisadorFalso(PENHORA), tmp_path, AGORA + HORA, reler_abaixo_de=LIMIAR
    )
    assert (r.analisadas, r.pendentes) == (0, 0)


def test_documento_a_reler_vai_depois_dos_nunca_analisados(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    analisar_pendentes(fabrica, ocr, AnalisadorFalso(_baixa()), tmp_path, AGORA)
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK, LINHA_OUTRO])
    analisador = AnalisadorFalso(_baixa(escalou=True))
    r = analisar_pendentes(
        fabrica, ocr, analisador, tmp_path, AGORA + HORA, limite=1, reler_abaixo_de=LIMIAR
    )
    assert (r.analisadas, r.pendentes) == (1, 1)
    with fabrica() as s:
        assert [a.ok for a in analises_do_imovel(s, OUTRO)] == [True]
        assert len(analises_do_imovel(s, NUMERO)) == 1


def test_forte_que_falha_volta_para_a_fila_no_maximo_duas_vezes(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    analisar_pendentes(fabrica, ocr, AnalisadorFalso(_baixa()), tmp_path, AGORA)
    falhou = AnalisadorFalso(_baixa(falhou_forte=True))
    # 1ª falha do forte: o documento volta para mais uma tentativa.
    r = analisar_pendentes(fabrica, ocr, falhou, tmp_path, AGORA + HORA, reler_abaixo_de=LIMIAR)
    assert (r.analisadas, r.pendentes) == (1, 1)
    # 2ª falha: não volta mais (sem laço gastando tempo e API).
    r = analisar_pendentes(fabrica, ocr, falhou, tmp_path, AGORA + 2 * HORA, reler_abaixo_de=LIMIAR)
    assert (r.analisadas, r.pendentes) == (1, 0)
    r = analisar_pendentes(fabrica, ocr, falhou, tmp_path, AGORA + 3 * HORA, reler_abaixo_de=LIMIAR)
    assert (r.analisadas, falhou.chamadas) == (0, 2)
