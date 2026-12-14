from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    criar_anotacao,
    evitar_lugar,
    gravar_configuracao,
    gravar_documento,
    gravar_medicao,
    gravar_valor_mercado,
    gravar_visita,
    marcar_acompanhado,
)
from radar.core.achados import Achado, Fonte, Informativo, ResultadoRegra
from radar.core.anotacoes import Ocupacao
from radar.core.coleta import OrigemColeta
from radar.core.configuracao import Configuracao
from radar.core.documentos import RegistroDocumento, StatusDocumento, TipoDocumento
from radar.core.edital import DadosEdital
from radar.core.estado import EstadoImovel, StatusVisita, Verificacao
from radar.core.funil import aplicar_etapa1
from radar.core.localizacao import (
    ParametrosLocalizacao,
)
from radar.core.pagina import LeituraPagina
from radar.core.regras import Perfil, Regra, aplicar_perfil
from radar.servicos.avaliacao import (
    ImovelAvaliado,
    avaliar_ativos,
    avaliar_com_estado,
    detalhar_imovel,
)
from radar.servicos.coleta import executar_coleta
from tests.fabricas import (
    HASH_LINHA_OK,
    LINHA_OK,
    MEDICAO_FRACA,
    custos,
    imovel,
    montar_csv,
    preferencias,
    regras,
    visita,
)
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO

AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)


def test_avalia_so_os_ativos(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    executar_coleta(
        fabrica,
        lambda: montar_csv(LINHA_OK),
        OrigemColeta.ARQUIVO,
        tmp_path,
        AGORA,
        HORA,
        None,
        MUNICIPIOS_EXEMPLO,
    )
    with fabrica() as s:
        av = avaliar_ativos(s, Configuracao(preferencias(), custos(), regras()))
    assert av is not None and av.data_geracao == "11/12/2026"
    assert [r.imovel.numero for r in av.resultados] == ["1000000000001"]


def test_sem_coleta_devolve_none(fabrica: sessionmaker[Session]) -> None:
    with fabrica() as s:
        assert avaliar_ativos(s, Configuracao(preferencias(), custos(), regras())) is None


SP = ZoneInfo("America/Sao_Paulo")


LINHA_LEILAO = LINHA_OK.replace("Venda Direta Online", "Leilão SFI")


def _coletar(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    executar_coleta(
        fabrica,
        lambda: montar_csv(LINHA_LEILAO),
        OrigemColeta.ARQUIVO,
        tmp_path,
        AGORA,
        HORA,
        None,
        MUNICIPIOS_EXEMPLO,
    )


def _gravar(fabrica: sessionmaker[Session], **campos: Any) -> None:
    base: dict[str, Any] = {
        "numero": "1000000000001",
        "tipo": TipoDocumento.MATRICULA,
        "url": "https://exemplo.test/d.pdf",
        "status": StatusDocumento.BAIXADO,
        "tentado_em": AGORA,
    }
    with fabrica.begin() as s:
        gravar_documento(s, RegistroDocumento(**{**base, **campos}))


def _avaliar(fabrica: sessionmaker[Session], agora: datetime = AGORA) -> Any:
    with fabrica() as s:
        [a] = avaliar_com_estado(s, Configuracao(preferencias(), custos(), regras()), agora)
    return a


def test_sem_documentos_nao_ha_status_nem_edital(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    a = _avaliar(fabrica)
    assert a.status_matricula is None and a.edital is None


def test_avaliado_traz_status_da_matricula_e_dados_do_edital(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    _gravar(fabrica, status=StatusDocumento.INDISPONIVEL)
    dados = DadosEdital(
        datetime(2027, 1, 15, 10, 0, tzinfo=SP), None, "www.leiloeiro-exemplo.com.br", None
    )
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    a = _avaliar(fabrica)
    assert a.status_matricula is StatusDocumento.INDISPONIVEL
    assert a.edital == dados
    assert Informativo.LEILAO_ENCERRADO not in a.resultado.informativos


def test_leilao_encerrado_entra_nos_informativos(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    dados = DadosEdital(
        datetime(2026, 11, 1, 10, 0, tzinfo=SP),
        datetime(2026, 11, 15, 10, 0, tzinfo=SP),
        None,
        None,
    )
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    a = _avaliar(fabrica)
    assert Informativo.LEILAO_ENCERRADO in a.resultado.informativos
    # antes da 2ª data, o leilão ainda não acabou
    assert (
        Informativo.LEILAO_ENCERRADO
        not in _avaliar(fabrica, datetime(2026, 11, 10, tzinfo=UTC)).resultado.informativos
    )


def test_edital_com_erro_nao_conta_como_dados(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, status=StatusDocumento.ERRO, erro="x")
    assert _avaliar(fabrica).edital is None


def test_quem_saiu_da_lista_nao_recebe_leilao_encerrado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    outra = LINHA_LEILAO.replace("1000000000001", "1000000000002")
    _coletar(fabrica, tmp_path)
    executar_coleta(
        fabrica,
        lambda: montar_csv(outra),
        OrigemColeta.ARQUIVO,
        tmp_path,
        AGORA + 2 * HORA,
        HORA,
        None,
        MUNICIPIOS_EXEMPLO,
    )
    dados = DadosEdital(
        datetime(2026, 11, 1, 10, 0, tzinfo=SP),
        datetime(2026, 11, 15, 10, 0, tzinfo=SP),
        None,
        None,
    )
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    with fabrica() as s:
        [a, b] = avaliar_com_estado(
            s, Configuracao(preferencias(), custos(), regras()), AGORA + 3 * HORA
        )
    assert a.resultado.imovel.numero == "1000000000001"
    assert a.edital == dados  # os dados continuam à mostra
    assert Informativo.LEILAO_ENCERRADO not in a.resultado.informativos
    assert b.edital is None


def test_erro_novo_nao_esconde_os_dados_do_ultimo_edital_baixado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    dados = DadosEdital(datetime(2027, 1, 15, 10, 0, tzinfo=SP), None, None, "LEILOEIRO EXEMPLO")
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, codigo="EL1", dados=dados.para_json())
    _gravar(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        status=StatusDocumento.ERRO,
        erro="x",
        tentado_em=AGORA + timedelta(hours=30),
    )
    assert _avaliar(fabrica).edital == dados


def _visitar(fabrica: sessionmaker[Session], codigo: str | None, quando: datetime) -> None:
    leitura = LeituraPagina((), codigo, False, None, ())
    with fabrica.begin() as s:
        gravar_visita(s, visita(), quando, leitura)


def _gravar_edital_encerrado(fabrica: sessionmaker[Session], codigo: str) -> DadosEdital:
    dados = DadosEdital(
        datetime(2026, 11, 1, 10, 0, tzinfo=SP),
        datetime(2026, 11, 15, 10, 0, tzinfo=SP),
        None,
        None,
    )
    _gravar(fabrica, tipo=TipoDocumento.EDITAL, codigo=codigo, dados=dados.para_json())
    return dados


def test_imovel_que_virou_venda_direta_nao_recebe_dados_nem_rotulo_do_leilao_velho(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    _gravar_edital_encerrado(fabrica, "EL1")
    assert Informativo.LEILAO_ENCERRADO in _avaliar(fabrica).resultado.informativos
    executar_coleta(
        fabrica,
        lambda: montar_csv(LINHA_OK),
        OrigemColeta.ARQUIVO,
        tmp_path,
        AGORA + 2 * HORA,
        HORA,
        None,
        MUNICIPIOS_EXEMPLO,
    )
    a = _avaliar(fabrica, AGORA + 3 * HORA)
    assert Informativo.LEILAO_ENCERRADO not in a.resultado.informativos
    assert a.edital is None


def test_codigo_novo_na_ultima_visita_ignora_o_edital_do_codigo_antigo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    dados = _gravar_edital_encerrado(fabrica, "EL1")
    _visitar(fabrica, "EL1", AGORA)
    a = _avaliar(fabrica, AGORA + HORA)
    assert a.edital == dados and Informativo.LEILAO_ENCERRADO in a.resultado.informativos
    _visitar(fabrica, "EL2", AGORA + HORA)  # novo leilão; o edital novo ainda não foi baixado
    a = _avaliar(fabrica, AGORA + 2 * HORA)
    assert a.edital is None
    assert Informativo.LEILAO_ENCERRADO not in a.resultado.informativos


def test_visita_sem_codigo_nao_usa_edital_antigo(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    _gravar_edital_encerrado(fabrica, "EL1")
    _visitar(fabrica, None, AGORA)
    assert _avaliar(fabrica, AGORA + HORA).edital is None


def test_com_dois_editais_vale_o_do_codigo_da_ultima_visita(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    antigo = _gravar_edital_encerrado(fabrica, "EL1")
    novo = DadosEdital(datetime(2027, 3, 1, 10, 0, tzinfo=SP), None, None, "LEILOEIRO EXEMPLO")
    _gravar(
        fabrica,
        tipo=TipoDocumento.EDITAL,
        codigo="EL2",
        dados=novo.para_json(),
        tentado_em=AGORA + HORA,
    )
    _visitar(fabrica, "EL1", AGORA)
    assert _avaliar(fabrica, AGORA + 2 * HORA).edital == antigo
    _visitar(fabrica, "EL2", AGORA + HORA)
    assert _avaliar(fabrica, AGORA + 2 * HORA).edital == novo


def test_avaliado_sem_anotacoes_tem_os_padroes(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    a = _avaliar(fabrica)
    assert a.acompanhado is False and a.valor_mercado is None and a.desconto_real is None
    assert a.achado_ocupacao is None


def test_avaliado_traz_acompanhado_valor_de_mercado_e_desconto_real(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    with fabrica.begin() as s:
        marcar_acompanhado(s, "1000000000001", True)
        gravar_valor_mercado(s, "1000000000001", Decimal("200000"), AGORA)
    a = _avaliar(fabrica)
    assert a.acompanhado is True and a.valor_mercado == Decimal("200000")
    assert a.desconto_real == Decimal("25.00")


FOLGADA = Configuracao(preferencias(caixa_disponivel=Decimal(100000)), custos(), regras())


def _avaliar_folgado(fabrica: sessionmaker[Session]) -> Any:
    with fabrica() as s:
        [a] = avaliar_com_estado(s, FOLGADA, AGORA)
    return a


def test_anotacao_de_ocupado_vira_red_flag_mesmo_sem_visita(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    assert _avaliar_folgado(fabrica).estado is EstadoImovel.CABE_NO_CAIXA
    with fabrica.begin() as s:
        criar_anotacao(
            s, "1000000000001", date(2026, 12, 12), "morador lá", Ocupacao.OCUPADO, AGORA
        )
    a = _avaliar_folgado(fabrica)
    assert a.estado is EstadoImovel.RED_FLAG and a.achado_ocupacao is not None


def _detalhar(fabrica: sessionmaker[Session], numero: str = "1000000000001") -> Any:
    with fabrica() as s:
        return detalhar_imovel(s, FOLGADA, numero, AGORA)


def test_detalhe_de_numero_desconhecido_e_none(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    assert _detalhar(fabrica, "9999999999999") is None


def test_detalhe_sem_coleta_e_none(fabrica: sessionmaker[Session]) -> None:
    assert _detalhar(fabrica) is None


def test_detalhe_reune_pendencias_motivos_historico_anotacoes_e_edital(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    _gravar_edital_encerrado(fabrica, "EL1")
    _visitar(fabrica, "EL1", AGORA)
    with fabrica.begin() as s:
        criar_anotacao(s, "1000000000001", date(2026, 12, 12), "liguei", Ocupacao.DESOCUPADO, AGORA)
    d = _detalhar(fabrica)
    assert d.avaliado.resultado.imovel.numero == "1000000000001"
    assert d.pendencias == ("matrícula atualizada no cartório", "valor de mercado")
    assert d.motivos_de_interesse[0].startswith("cabe no seu caixa")
    assert [h.evento.value for h in d.historico] == ["entrou"]
    assert [a.texto for a in d.anotacoes] == ["liguei"]
    assert d.codigo_edital == "EL1" and d.avaliado.edital is not None
    assert (
        d.achados[next(r for r in d.achados if r.value == "ocupado")].fonte.value == "anotação sua"
    )
    assert d.fotos == ()


def test_detalhe_de_quem_saiu_da_lista_nao_tem_motivos_de_interesse(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    executar_coleta(
        fabrica,
        lambda: montar_csv(LINHA_LEILAO.replace("1000000000001", "1000000000002")),
        OrigemColeta.ARQUIVO,
        tmp_path,
        AGORA + HORA,
        HORA,
        None,
        MUNICIPIOS_EXEMPLO,
    )
    d = _detalhar(fabrica)
    assert d.avaliado.estado is EstadoImovel.SAIU_DA_LISTA
    assert d.motivos_de_interesse == () and len(d.historico) == 2


OCUPADO_DA_PAGINA = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.PAGINA, "nota da página")
DESOCUPADO_ANOTADO = Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.ANOTACAO, "anotação")
OCUPADO_ANOTADO = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.ANOTACAO, "anotação")


def _avaliado(
    *visita: Achado, anotacao: Achado | None = None, descricao: str | None = None
) -> ImovelAvaliado:
    im = imovel() if descricao is None else imovel(descricao=descricao)
    [r] = aplicar_etapa1([im], preferencias(caixa_disponivel=Decimal(100000)), custos(), regras())
    verificacao = Verificacao(AGORA, StatusVisita.OK, visita) if visita else None
    return ImovelAvaliado(r, EstadoImovel.RED_FLAG, verificacao, False, achado_ocupacao=anotacao)


def test_red_flag_da_fonte_nao_some_com_anotacao_de_desocupado() -> None:
    a = _avaliado(OCUPADO_DA_PAGINA, anotacao=DESOCUPADO_ANOTADO)
    assert a.red_flags(frozenset({Regra.OCUPADO})) == (OCUPADO_DA_PAGINA,)
    assert a.alertas(frozenset({Regra.OCUPADO})) == ()


def test_red_flag_da_anotacao_e_alerta_quando_a_regra_esta_desligada() -> None:
    a = _avaliado(anotacao=OCUPADO_ANOTADO)
    assert a.red_flags(frozenset({Regra.OCUPADO})) == (OCUPADO_ANOTADO,)
    assert a.red_flags(frozenset()) == ()
    assert a.alertas(frozenset()) == (Regra.OCUPADO,)


def test_red_flags_e_alertas_juntam_etapa_1_visita_e_anotacao_na_ordem_das_regras() -> None:
    gravame = Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.PAGINA)
    a = _avaliado(
        gravame,
        anotacao=OCUPADO_ANOTADO,
        descricao="Apartamento, fração ideal de 50%, 45.00 de área privativa.",
    )
    fracao = a.achados[Regra.FRACAO_IDEAL]
    assert a.red_flags(frozenset({Regra.OCUPADO, Regra.FRACAO_IDEAL})) == (
        fracao,
        OCUPADO_ANOTADO,
    )
    assert a.alertas(frozenset({Regra.OCUPADO, Regra.FRACAO_IDEAL})) == (Regra.GRAVAME,)


def test_desocupado_anotado_nao_tira_a_pendencia_de_ocupacao_se_a_fonte_diz_ocupado(
    fabrica: sessionmaker[Session], tmp_path: Path
) -> None:
    _coletar(fabrica, tmp_path)
    leitura = LeituraPagina((OCUPADO_DA_PAGINA,), None, False, None, ())
    with fabrica.begin() as s:
        gravar_visita(s, visita(), AGORA, leitura)
        criar_anotacao(s, "1000000000001", date(2026, 12, 12), "liguei", Ocupacao.DESOCUPADO, AGORA)
    d = _detalhar(fabrica)
    assert d.avaliado.estado is EstadoImovel.RED_FLAG
    assert "ocupação: confira" in d.pendencias


# Localização (plano 12).


def _configurar_e_coletar(fabrica: sessionmaker[Session], tmp_path: Path) -> Configuracao:
    configuracao = Configuracao(preferencias(), custos(), aplicar_perfil(Perfil.CONSERVADOR))
    with fabrica.begin() as s:
        gravar_configuracao(s, configuracao, AGORA)
    executar_coleta(
        fabrica,
        lambda: montar_csv(LINHA_OK),
        OrigemColeta.ARQUIVO,
        tmp_path,
        AGORA,
        HORA,
        None,
        MUNICIPIOS_EXEMPLO,
    )
    return configuracao


def test_lugar_evitado_tira_do_funil(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    configuracao = _configurar_e_coletar(fabrica, tmp_path)
    with fabrica.begin() as s:
        evitar_lugar(s, "RS", "Porto Alegre", "São João", AGORA)
    with fabrica() as s:
        [av] = avaliar_com_estado(s, configuracao, AGORA)
        ativos = avaliar_ativos(s, configuracao)
    assert av.estado is EstadoImovel.FORA_DO_FUNIL
    assert av.resultado.motivos == (Regra.LUGAR_EVITADO,)
    assert ativos is not None and not ativos.resultados[0].passou


def test_nota_fraca_gravada_vira_alerta(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    configuracao = _configurar_e_coletar(fabrica, tmp_path)
    with fabrica.begin() as s:
        gravar_medicao(s, "1000000000001", MEDICAO_FRACA, HASH_LINHA_OK, "v1", AGORA)
    with fabrica() as s:
        [av] = avaliar_com_estado(s, configuracao, AGORA)
    assert av.estado is EstadoImovel.CABE_NO_CAIXA
    assert av.resultado.localizacao is not None and av.resultado.localizacao.nota == -3
    assert av.alertas(configuracao.regras.ligadas) == (Regra.LOCALIZACAO_FRACA,)


def test_parametros_da_configuracao_valem(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    configuracao = replace(
        _configurar_e_coletar(fabrica, tmp_path), localizacao=ParametrosLocalizacao(limite=-4)
    )
    with fabrica.begin() as s:
        gravar_medicao(s, "1000000000001", MEDICAO_FRACA, HASH_LINHA_OK, "v1", AGORA)
    with fabrica() as s:
        [av] = avaliar_com_estado(s, configuracao, AGORA)
    assert av.alertas(configuracao.regras.ligadas) == ()


def test_medicao_de_outro_endereco_nao_vale(fabrica: sessionmaker[Session], tmp_path: Path) -> None:
    # A Caixa corrigiu o endereço e a medição nova ainda não foi feita: na dúvida, o radar mostra.
    configuracao = _configurar_e_coletar(fabrica, tmp_path)
    with fabrica.begin() as s:
        gravar_medicao(s, "1000000000001", MEDICAO_FRACA, "hash-do-endereco-antigo", "v1", AGORA)
    with fabrica() as s:
        [av] = avaliar_com_estado(s, configuracao, AGORA)
    assert av.resultado.localizacao is None
    assert av.alertas(configuracao.regras.ligadas) == ()
