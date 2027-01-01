"""Monta as respostas de leitura da API a partir do que `servicos/avaliacao.py` devolve.

Dinheiro e percentual saem como texto com 2 casas ("18750.00"); a página só formata.
"""

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from decimal import Decimal
from pathlib import Path
from typing import Literal, cast

from radar.adapters.configuracao import resolver_estados, resolver_itbi
from radar.api.esquemas import (
    AchadoDetalheSaida,
    AnotacaoSaida,
    ConfiguracaoEntrada,
    ConfiguracaoSaida,
    CustosSaida,
    DetalheImovelSaida,
    EditalSaida,
    FaixaSaida,
    HistoricoSaida,
    ImovelSaida,
    ItbiMunicipioSaida,
    LocalizacaoConfigSaida,
    LocalizacaoSaida,
    MatriculaSaida,
    MotivoSemPonto,
    MunicipioSaida,
    ParcelaLocalizacaoSaida,
    ParcelaSaida,
    PontoSaida,
    PreferenciasSaida,
    RedFlagSaida,
    RegrasSaida,
)
from radar.core.achados import Achado
from radar.core.anotacoes import Anotacao
from radar.core.caixa import CaixaNecessario
from radar.core.configuracao import Configuracao
from radar.core.documentos import url_edital
from radar.core.funil import perto_de_passar
from radar.core.geocodificacao import chave_cidade
from radar.core.historico import RegistroHistorico
from radar.core.inicio import Novidade
from radar.core.localizacao import (
    ATRIBUICAO_MAPAS,
    PONTOS_PADRAO,
    ROTULO_FAIXA,
    ROTULO_SINAL,
    SINAL_DA_FAIXA,
    AvaliacaoLocalizacao,
    Faixa,
    ParametrosLocalizacao,
    aviso_calibracao,
    texto_precisao,
)
from radar.core.lote import DadosLote
from radar.core.municipios import UFS, Municipios
from radar.core.ordem import falta_caixa, quase_passou
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras, Regra
from radar.core.regras_localizacao import TEXTO_NAO_MEDIDO, link_google_maps
from radar.core.resumo import AVISO_TRIAGEM
from radar.servicos.avaliacao import DetalheImovel, ImovelAvaliado
from radar.servicos.documentos import url_da_matricula

# A entrada sai do preço do CSV e do percentual financiado que você escolheu.
ORIGEM_CSV_E_PREFERENCIA = "CSV + preferência"
ORIGEM_PARAMETRO = "parâmetro seu"
ORIGEM_LOTE_E_PREFERENCIA = "página do lote + preferência"
ORIGEM_REGRA = "regra conservadora"
ORIGEM_VENDEDOR_QUITA = "o vendedor quita, diz a página"


def texto_decimal(valor: Decimal) -> str:
    return f"{valor:.2f}"


def _texto_ou_none(valor: Decimal | None) -> str | None:
    return texto_decimal(valor) if valor is not None else None


def _red_flags(item: ImovelAvaliado, regras: ConfiguracaoRegras) -> list[RedFlagSaida]:
    return [
        RedFlagSaida(regra=a.regra, fonte=a.fonte, nota=a.nota)
        for a in item.red_flags(regras.ligadas)
    ]


def montar_item(
    item: ImovelAvaliado,
    regras: ConfiguracaoRegras,
    novidade: Novidade | None = None,
    fotos: Sequence[str] = (),
    novo_na_lista: bool = False,
    *,
    ufs_com_mapa: AbstractSet[str],
) -> ImovelSaida:
    resultado = item.resultado
    imovel = resultado.imovel
    lote = imovel.lote
    localizacao = resultado.localizacao
    return ImovelSaida(
        numero=imovel.numero,
        cidade=imovel.cidade,
        uf=imovel.uf,
        bairro=imovel.bairro,
        modalidade=imovel.modalidade.value,
        preco=texto_decimal(imovel.preco),
        rotulo_preco=imovel.rotulo_preco,
        fonte=imovel.fonte,
        site=imovel.fonte.site,
        leilao_em=lote.leilao_em.isoformat() if lote is not None and lote.leilao_em else None,
        lance_inicial=texto_decimal(lote.lance_inicial) if lote is not None else None,
        caixa_necessario=texto_decimal(resultado.caixa.total),
        sobra=texto_decimal(resultado.sobra),
        so_pela_folga=resultado.so_pela_folga,
        desconto=texto_decimal(imovel.desconto),
        desconto_real=_texto_ou_none(item.desconto_real),
        estado=item.estado,
        motivos=[m.value for m in resultado.motivos],
        alertas=[r.value for r in item.alertas(regras.ligadas)],
        red_flags=_red_flags(item, regras),
        informativos=[i.value for i in resultado.informativos],
        acompanhado=item.acompanhado,
        verificacao_antiga=item.verificacao_antiga,
        dados_mudaram=item.dados_mudaram,
        link=imovel.link,
        nota_localizacao=resultado.localizacao.nota if resultado.localizacao else None,
        localizacao_fraca=resultado.localizacao.fraca if resultado.localizacao else False,
        nota_provisoria=aviso_calibracao(resultado.localizacao) is not None,
        novidade=novidade.tipo if novidade is not None else None,
        queda_percentual=_texto_ou_none(novidade.queda_percentual if novidade else None),
        fotos=list(fotos),
        ponto=_ponto(localizacao),
        precisao_ponto=_precisao_ponto(localizacao),
        motivo_sem_ponto=_motivo_sem_ponto(
            localizacao, imovel.uf, ufs_com_mapa, perto_de_passar(resultado)
        ),
        passou_na_etapa1=resultado.passou,
        texto_precisao=texto_precisao(localizacao) if localizacao else None,
        quase_passou=quase_passou(item),
        falta_caixa=_texto_ou_none(falta_caixa(item)),
        novo_na_lista=novo_na_lista,
    )


def _ponto(localizacao: AvaliacaoLocalizacao | None) -> PontoSaida | None:
    if localizacao is None or localizacao.ponto is None:
        return None
    return PontoSaida(lat=localizacao.ponto.lat, lon=localizacao.ponto.lon)


def _precisao_ponto(
    localizacao: AvaliacaoLocalizacao | None,
) -> Literal["numero", "numero_vizinho", "rua"] | None:
    if localizacao is None or localizacao.ponto is None:
        return None
    return cast(Literal["numero", "numero_vizinho", "rua"], localizacao.precisao.value)


def _motivo_sem_ponto(
    localizacao: AvaliacaoLocalizacao | None,
    uf: str,
    ufs_com_mapa: AbstractSet[str],
    perto: bool,
) -> MotivoSemPonto | None:
    """Por que não há ponto. Estado sem mapa carregado nem foi procurado: não é "não achado".

    Sem medição válida (nunca medida, ou medida para outro endereço): "nao_medido", ou
    "longe_do_que_procura" quando o `localizar` não gasta consulta com ele (`perto_de_passar`).
    """
    if localizacao is not None and localizacao.ponto is not None:
        return None
    if uf.upper() not in ufs_com_mapa:
        return "sem_mapa_do_estado"
    if localizacao is not None:
        return "nao_achado"
    return "nao_medido" if perto else "longe_do_que_procura"


def _localizacao(item: ImovelAvaliado) -> LocalizacaoSaida:
    avaliacao = item.resultado.localizacao
    imovel = item.resultado.imovel
    return LocalizacaoSaida(
        nota=avaliacao.nota if avaliacao else None,
        fraca=avaliacao.fraca if avaliacao else False,
        parcial=avaliacao.parcial if avaliacao else False,
        precisao=avaliacao.precisao.value if avaliacao else None,
        texto_precisao=texto_precisao(avaliacao) if avaliacao else TEXTO_NAO_MEDIDO,
        parcelas=[
            ParcelaLocalizacaoSaida(
                sinal=p.sinal.value,
                faixa=p.faixa.value if p.faixa is not None else None,
                pontos=p.pontos,
                texto=p.texto,
            )
            for p in (avaliacao.parcelas if avaliacao else ())
        ],
        google_maps=link_google_maps(imovel),
        atribuicao=ATRIBUICAO_MAPAS,
        aviso=AVISO_TRIAGEM,
        aviso_calibracao=aviso_calibracao(avaliacao),
    )


def parcelas(caixa: CaixaNecessario, lote: DadosLote | None = None) -> list[ParcelaSaida]:
    entrada = ORIGEM_CSV_E_PREFERENCIA if lote is None else ORIGEM_LOTE_E_PREFERENCIA
    quita = lote is not None and lote.vendedor_quita_dividas
    linhas = (
        ("Entrada", caixa.entrada, entrada),
        ("ITBI", caixa.itbi, ORIGEM_PARAMETRO),
        ("Registro", caixa.registro, ORIGEM_PARAMETRO),
        ("Comissão do leiloeiro", caixa.comissao, ORIGEM_PARAMETRO),
        (
            "Reserva para dívidas",
            caixa.reserva_dividas,
            ORIGEM_VENDEDOR_QUITA if quita else ORIGEM_REGRA,
        ),
        ("Manutenção (12 meses)", caixa.manutencao, ORIGEM_PARAMETRO),
    )
    return [ParcelaSaida(parcela=n, valor=texto_decimal(v), origem=o) for n, v, o in linhas]


def _historico(registro: RegistroHistorico) -> HistoricoSaida:
    return HistoricoSaida(
        evento=registro.evento.value,
        registrado_em=registro.registrado_em.isoformat(),
        preco=texto_decimal(registro.imovel.preco),
        desconto=texto_decimal(registro.imovel.desconto),
    )


def _anotacao(anotacao: Anotacao) -> AnotacaoSaida:
    return AnotacaoSaida(
        id=anotacao.id,
        data=anotacao.data.isoformat(),
        texto=anotacao.texto,
        ocupacao=anotacao.ocupacao,
        criada_em=anotacao.criada_em.isoformat(),
    )


def _achado(achado: Achado, regras: ConfiguracaoRegras) -> AchadoDetalheSaida:
    return AchadoDetalheSaida(
        regra=achado.regra,
        resultado=achado.resultado,
        fonte=achado.fonte,
        nota=achado.nota,
        ligada=achado.regra in regras.ligadas,
    )


def _achados(achados: dict[Regra, Achado], regras: ConfiguracaoRegras) -> list[AchadoDetalheSaida]:
    return [_achado(achados[regra], regras) for regra in Regra if regra in achados]


def _edital(detalhe: DetalheImovel) -> EditalSaida | None:
    dados = detalhe.avaliado.edital
    if dados is None:
        return None
    primeiro, segundo = dados.data_1o_leilao, dados.data_2o_leilao
    codigo = detalhe.codigo_edital
    return EditalSaida(
        codigo=codigo,
        data_1o_leilao=primeiro.isoformat() if primeiro is not None else None,
        data_2o_leilao=segundo.isoformat() if segundo is not None else None,
        site=dados.site_leilao,
        leiloeiro=dados.leiloeiro,
        url_caixa=url_edital(codigo) if codigo is not None else None,
    )


def montar_detalhe(
    detalhe: DetalheImovel,
    regras: ConfiguracaoRegras,
    matricula_local: Path | None,
    confianca_minima: Decimal = Decimal("0.7"),
    novidade: Novidade | None = None,
    *,
    preferencias: Preferencias,
    ufs_com_mapa: AbstractSet[str],
) -> DetalheImovelSaida:
    item = detalhe.avaliado
    imovel = item.resultado.imovel
    status = item.status_matricula
    return DetalheImovelSaida(
        **montar_item(
            item, regras, novidade, detalhe.fotos, ufs_com_mapa=ufs_com_mapa
        ).model_dump(),
        caixa=parcelas(item.resultado.caixa, imovel.lote),
        historico=[_historico(h) for h in detalhe.historico],
        achados=_achados(detalhe.achados, regras),
        achados_por_fonte=[_achado(a, regras) for a in item.achados_por_fonte],
        pendencias=list(detalhe.pendencias),
        motivos_de_interesse=list(detalhe.motivos_de_interesse),
        edital=_edital(detalhe),
        matricula=MatriculaSaida(
            status=status.value if status is not None else None,
            url=url_da_matricula(imovel),
            disponivel_local=matricula_local is not None,
            data_certidao=item.data_certidao.isoformat() if item.data_certidao else None,
            analisada_por=item.analisada_por,
            confianca=str(item.confianca) if item.confianca is not None else None,
            confianca_baixa=item.confianca is not None and item.confianca < confianca_minima,
            motivos_confianca=list(item.motivos_confianca),
        ),
        anotacoes=[_anotacao(a) for a in detalhe.anotacoes],
        valor_mercado=_texto_ou_none(item.valor_mercado),
        pode_verificar=item.pode_verificar,
        localizacao=_localizacao(item),
        endereco=imovel.endereco,
        aceita_financiamento=imovel.aceita_financiamento,
        financiamento_preferido=(
            texto_decimal(preferencias.percentual_financiado) if preferencias.financiar else None
        ),
    )


def _faixa(faixa: Faixa) -> FaixaSaida:
    sinal = SINAL_DA_FAIXA[faixa]
    return FaixaSaida(
        faixa=faixa.value,
        sinal=sinal.value,
        rotulo_sinal=ROTULO_SINAL[sinal],
        rotulo=ROTULO_FAIXA[faixa],
        padrao=PONTOS_PADRAO[faixa],
    )


def montar_configuracao(configuracao: Configuracao) -> ConfiguracaoSaida:
    pref, custos, regras = configuracao.preferencias, configuracao.custos, configuracao.regras
    return ConfiguracaoSaida(
        preferencias=PreferenciasSaida(
            caixa_disponivel=texto_decimal(pref.caixa_disponivel),
            estados={
                uf: [
                    MunicipioSaida(codigo=m.codigo, nome=m.nome)
                    for m in sorted(escolhidas, key=lambda m: (chave_cidade(m.nome), m.codigo))
                ]
                for uf, escolhidas in sorted(pref.estados.items())
            },
            ufs_disponiveis=list(UFS),
            preco_minimo=texto_decimal(pref.preco_minimo),
            preco_maximo=texto_decimal(pref.preco_maximo),
            desconto_minimo=texto_decimal(pref.desconto_minimo),
            financiar=pref.financiar,
            percentual_financiado=texto_decimal(pref.percentual_financiado),
        ),
        custos=CustosSaida(
            itbi_percentual_padrao=texto_decimal(custos.itbi_percentual_padrao),
            itbi_por_municipio=[
                ItbiMunicipioSaida(
                    codigo=m.codigo, nome=m.nome, uf=m.uf, percentual=texto_decimal(v)
                )
                for m, v in sorted(
                    custos.itbi_por_municipio.items(),
                    key=lambda item: (item[0].uf, chave_cidade(item[0].nome), item[0].codigo),
                )
            ],
            registro_percentual=texto_decimal(custos.registro_percentual),
            comissao_leiloeiro_percentual=texto_decimal(custos.comissao_leiloeiro_percentual),
            manutencao_mensal=texto_decimal(custos.manutencao_mensal),
        ),
        regras=RegrasSaida(
            perfil=regras.perfil,
            alterado=regras.alterado,
            ligadas=sorted(regras.ligadas),
            folga_caixa_percentual=texto_decimal(regras.folga_caixa_percentual),
            area_minima_m2=texto_decimal(regras.area_minima_m2),
        ),
        localizacao=LocalizacaoConfigSaida(
            limite=configuracao.localizacao.limite,
            pontos={f.value: p for f, p in configuracao.localizacao.pontos.items()},
            faixas=[_faixa(f) for f in Faixa],
        ),
    )


def configuracao_de(
    entrada: ConfiguracaoEntrada, atual: ParametrosLocalizacao, municipios: Municipios
) -> Configuracao:
    """A configuração enviada; sem `localizacao` no corpo, vale `atual` (a gravada).

    Os códigos do IBGE viram municípios; o que a lista não conhece levanta `ItemInvalido`.
    """
    pref, custos, regras = entrada.preferencias, entrada.custos, entrada.regras
    estados = resolver_estados(pref.estados, municipios)
    itbi = resolver_itbi(custos.itbi_por_municipio, municipios)
    return Configuracao(
        preferencias=Preferencias(
            caixa_disponivel=pref.caixa_disponivel,
            estados=estados,
            preco_minimo=pref.preco_minimo,
            preco_maximo=pref.preco_maximo,
            desconto_minimo=pref.desconto_minimo,
            financiar=pref.financiar,
            percentual_financiado=pref.percentual_financiado,
        ),
        custos=ParametrosCusto(
            itbi_percentual_padrao=custos.itbi_percentual_padrao,
            itbi_por_municipio=itbi,
            registro_percentual=custos.registro_percentual,
            comissao_leiloeiro_percentual=custos.comissao_leiloeiro_percentual,
            manutencao_mensal=custos.manutencao_mensal,
        ),
        regras=ConfiguracaoRegras(
            perfil=regras.perfil,
            ligadas=frozenset(regras.ligadas),
            folga_caixa_percentual=regras.folga_caixa_percentual,
            area_minima_m2=regras.area_minima_m2,
        ),
        localizacao=(
            entrada.localizacao.parametros() if entrada.localizacao is not None else atual
        ),
    )
