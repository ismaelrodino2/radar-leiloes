"""Monta as respostas de leitura da API a partir do que `servicos/avaliacao.py` devolve.

Dinheiro e percentual saem como texto com 2 casas ("18750.00"); a página só formata.
"""

from decimal import Decimal
from pathlib import Path

from radar.api.esquemas import (
    AchadoDetalheSaida,
    AnotacaoSaida,
    DetalheImovelSaida,
    EditalSaida,
    HistoricoSaida,
    ImovelSaida,
    MatriculaSaida,
    ParcelaSaida,
)
from radar.core.achados import Achado
from radar.core.anotacoes import Anotacao
from radar.core.caixa import CaixaNecessario
from radar.core.documentos import url_matricula
from radar.core.estado import EstadoImovel
from radar.core.funil import alertas
from radar.core.historico import RegistroHistorico
from radar.core.imovel import Modalidade
from radar.core.regras import ConfiguracaoRegras, Regra
from radar.servicos.avaliacao import DetalheImovel, ImovelAvaliado

# Do que mais interessa para o que menos: quem foi verificado vem antes de quem só cabe no caixa,
# e os dois antes de quem tem pendência, red flag, ficou fora do funil ou saiu da lista.
ORDEM_DOS_ESTADOS: tuple[EstadoImovel, ...] = (
    EstadoImovel.VERIFICADO,
    EstadoImovel.CABE_NO_CAIXA,
    EstadoImovel.NAO_VERIFICADO,
    EstadoImovel.RED_FLAG,
    EstadoImovel.FORA_DO_FUNIL,
    EstadoImovel.SAIU_DA_LISTA,
)

ORIGEM_DADO = "dado do imóvel"
ORIGEM_PARAMETRO = "parâmetro seu"
ORIGEM_REGRA = "regra conservadora"


def texto_decimal(valor: Decimal) -> str:
    return f"{valor:.2f}"


def _texto_ou_none(valor: Decimal | None) -> str | None:
    return texto_decimal(valor) if valor is not None else None


def chave_de_ordem(item: ImovelAvaliado) -> tuple[int, Decimal, str]:
    return (
        ORDEM_DOS_ESTADOS.index(item.estado),
        item.resultado.caixa.total,
        item.resultado.imovel.numero,
    )


def _alertas(item: ImovelAvaliado, regras: ConfiguracaoRegras) -> list[str]:
    visita = (*item.achados_da_visita, *item.achados_do_usuario)
    return [r.value for r in alertas(item.resultado, regras.ligadas, visita)]


def montar_item(item: ImovelAvaliado, regras: ConfiguracaoRegras) -> ImovelSaida:
    resultado = item.resultado
    imovel = resultado.imovel
    return ImovelSaida(
        numero=imovel.numero,
        cidade=imovel.cidade,
        bairro=imovel.bairro,
        modalidade=imovel.modalidade.value,
        preco=texto_decimal(imovel.preco),
        rotulo_preco="lance mínimo" if imovel.modalidade is Modalidade.LEILAO_SFI else "preço",
        caixa_necessario=texto_decimal(resultado.caixa.total),
        sobra=texto_decimal(resultado.sobra),
        so_pela_folga=resultado.so_pela_folga,
        desconto=texto_decimal(imovel.desconto),
        desconto_real=_texto_ou_none(item.desconto_real),
        estado=item.estado,
        motivos=[m.value for m in resultado.motivos],
        alertas=_alertas(item, regras),
        informativos=[i.value for i in resultado.informativos],
        acompanhado=item.acompanhado,
        verificacao_antiga=item.verificacao_antiga,
        dados_mudaram=item.dados_mudaram,
        link=imovel.link,
    )


def parcelas(caixa: CaixaNecessario) -> list[ParcelaSaida]:
    linhas = (
        ("Entrada", caixa.entrada, ORIGEM_DADO),
        ("ITBI", caixa.itbi, ORIGEM_PARAMETRO),
        ("Registro", caixa.registro, ORIGEM_PARAMETRO),
        ("Comissão do leiloeiro", caixa.comissao, ORIGEM_PARAMETRO),
        ("Reserva para dívidas", caixa.reserva_dividas, ORIGEM_REGRA),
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


def _achados(achados: dict[Regra, Achado], regras: ConfiguracaoRegras) -> list[AchadoDetalheSaida]:
    return [
        AchadoDetalheSaida(
            regra=regra,
            resultado=achados[regra].resultado,
            fonte=achados[regra].fonte,
            nota=achados[regra].nota,
            ligada=regra in regras.ligadas,
        )
        for regra in Regra
        if regra in achados
    ]


def _edital(detalhe: DetalheImovel) -> EditalSaida | None:
    dados = detalhe.avaliado.edital
    if dados is None:
        return None
    primeiro, segundo = dados.data_1o_leilao, dados.data_2o_leilao
    return EditalSaida(
        codigo=detalhe.codigo_edital,
        data_1o_leilao=primeiro.isoformat() if primeiro is not None else None,
        data_2o_leilao=segundo.isoformat() if segundo is not None else None,
        site=dados.site_leilao,
        leiloeiro=dados.leiloeiro,
    )


def montar_detalhe(
    detalhe: DetalheImovel, regras: ConfiguracaoRegras, matricula_local: Path | None
) -> DetalheImovelSaida:
    item = detalhe.avaliado
    imovel = item.resultado.imovel
    status = item.status_matricula
    return DetalheImovelSaida(
        **montar_item(item, regras).model_dump(),
        caixa=parcelas(item.resultado.caixa),
        historico=[_historico(h) for h in detalhe.historico],
        achados=_achados(detalhe.achados, regras),
        pendencias=list(detalhe.pendencias),
        motivos_de_interesse=list(detalhe.motivos_de_interesse),
        fotos=list(detalhe.fotos),
        edital=_edital(detalhe),
        matricula=MatriculaSaida(
            status=status.value if status is not None else None,
            url_caixa=url_matricula(imovel.uf, imovel.numero),
            disponivel_local=matricula_local is not None,
        ),
        anotacoes=[_anotacao(a) for a in detalhe.anotacoes],
        valor_mercado=_texto_ou_none(item.valor_mercado),
    )
