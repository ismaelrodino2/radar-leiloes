from collections.abc import Mapping
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_configuracao,
    gravar_nova_versao,
    imoveis_ativos,
    numeros_fora_da_lista,
)
from radar.core.achados import Achado
from radar.core.avaliado import ImovelAvaliado
from radar.core.coleta import OrigemColeta, VersaoCsv
from radar.core.configuracao import Configuracao
from radar.core.estado import EstadoImovel, StatusVisita
from radar.core.funil import MotivoReprovacao, aplicar_etapa1
from radar.core.historico import comparar_listas
from radar.core.imovel import FonteImovel, Imovel, Modalidade
from radar.core.localizacao import (
    Medicao,
    Ponto,
    PrecisaoEndereco,
    SinaisCidade,
    SinaisLocalizacao,
)
from radar.core.lote import DadosLote
from radar.core.municipios import Municipio, Municipios
from radar.core.pagina import Link
from radar.core.preferencias import ParametrosCusto, Preferencias
from radar.core.regras import ConfiguracaoRegras, Perfil, aplicar_perfil
from radar.servicos.coleta import executar_coleta
from radar.servicos.localizacao import hash_endereco
from radar.servicos.verificacao import VisitaRecebida
from tests.municipios_exemplo import MUNICIPIOS_EXEMPLO
from tests.paginas import PAGINA_SEM_ONUS

PORTO_ALEGRE = Municipio("4314902", "Porto Alegre", "RS")
CANOAS = Municipio("4304606", "Canoas", "RS")
SAO_LEOPOLDO = Municipio("4318705", "São Leopoldo", "RS")

# A lista inventada mais as cidades que a configuração padrão dos testes usa.
MUNICIPIOS_API = Municipios(
    [
        *(m for uf in ("MG", "RS", "SP") for m in MUNICIPIOS_EXEMPLO.do_estado(uf)),
        PORTO_ALEGRE,
        CANOAS,
        SAO_LEOPOLDO,
    ]
)
# A lista inventada dos testes, mais as cidades que os testes antigos já usavam.
MUNICIPIOS_TESTE = Municipios(
    [
        *(m for uf in ("RS", "SP", "MG") for m in MUNICIPIOS_EXEMPLO.do_estado(uf)),
        PORTO_ALEGRE,
        CANOAS,
        SAO_LEOPOLDO,
    ]
)

_IMOVEL_PADRAO = Imovel(
    numero="1000000000001",
    uf="RS",
    cidade="PORTO ALEGRE",
    bairro="CENTRO",
    endereco="RUA EXEMPLO, N. 10",
    preco=Decimal("150000.00"),
    avaliacao=Decimal("187500.00"),
    desconto=Decimal("20.00"),
    aceita_financiamento=True,
    descricao=(
        "Apartamento, 50.00 de área total, 45.00 de área privativa, "
        "0.00 de área do terreno, 2 qto(s)."
    ),
    modalidade=Modalidade.VENDA_DIRETA_ONLINE,
    link="https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1000000000001",
)

_PREFERENCIAS_PADRAO = Preferencias(
    caixa_disponivel=Decimal("61000"),
    estados={"RS": frozenset({PORTO_ALEGRE})},
    preco_minimo=Decimal("100000"),
    preco_maximo=Decimal("200000"),
    desconto_minimo=Decimal("10"),
    financiar=True,
    percentual_financiado=Decimal("80"),
)

_CUSTOS_PADRAO = ParametrosCusto(
    itbi_percentual_padrao=Decimal("2"),
    itbi_por_municipio={PORTO_ALEGRE: Decimal("3")},
    registro_percentual=Decimal("1.5"),
    comissao_leiloeiro_percentual=Decimal("5"),
    manutencao_mensal=Decimal("400"),
)


def imovel(**campos: Any) -> Imovel:
    return replace(_IMOVEL_PADRAO, **campos)


def preferencias(**campos: Any) -> Preferencias:
    return replace(_PREFERENCIAS_PADRAO, **campos)


def custos(**campos: Any) -> ParametrosCusto:
    return replace(_CUSTOS_PADRAO, **campos)


def regras(**campos: Any) -> ConfiguracaoRegras:
    return replace(aplicar_perfil(Perfil.CONSERVADOR), **campos)


def configuracao_teste() -> Configuracao:
    return Configuracao(preferencias(), custos(), regras())


def avaliado(
    *,
    passou: bool = True,
    acompanhado: bool = False,
    achados: tuple[Achado, ...] = (),
    estado: EstadoImovel | None = None,
    **campos: Any,
) -> ImovelAvaliado:
    """Um imóvel avaliado, com o estado coerente com `passou`; `campos` vão para `imovel(...)`."""
    [resultado] = aplicar_etapa1([imovel(**campos)], preferencias(), custos(), regras())
    if passou:
        assert resultado.passou, "os campos dados não passam na etapa 1; use passou=False"
    else:
        resultado = replace(resultado, motivos=(MotivoReprovacao.CIDADE,))
    resultado = replace(resultado, achados=(*resultado.achados, *achados))
    if estado is None:
        estado = EstadoImovel.CABE_NO_CAIXA if passou else EstadoImovel.FORA_DO_FUNIL
    return ImovelAvaliado(resultado, estado, None, False, acompanhado=acompanhado)


TITULO = " Lista de Imóveis da Caixa;;Data de geração:;11/12/2026;;;;;;;"
CABECALHO = (
    " N° do imóvel;UF;Cidade;Bairro;Endereço;Preço;Valor de avaliação;Desconto;"
    "Financiamento;Descrição;Modalidade de venda;Link de acesso"
)
LINHA_OK = (
    " 1000000000001 ;RS ;PORTO ALEGRE ;SÃO JOÃO ; RUA EXEMPLO, N. 10 ;150.000,00;"
    "187.500,00;20.00;Sim;Apartamento, 50.00 de área total, 1 vaga(s) de garagem.;"
    "Venda Direta Online;"
    "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1000000000001"
)


def montar_csv(*linhas: str) -> bytes:
    return "\n".join([TITULO, CABECALHO, "", *linhas, ""]).encode("iso-8859-1")


TOML_VALIDO = """\
[preferencias]
caixa_disponivel = 61000
preco_minimo = 100000
preco_maximo = 200000
desconto_minimo = 10
financiar = true
percentual_financiado = 80

[preferencias.estados]
RS = ["Porto Alegre"]

[custos]
itbi_percentual_padrao = 2
registro_percentual = 1.5
comissao_leiloeiro_percentual = 5
manutencao_mensal = 400

[custos.itbi_por_cidade]
"Porto Alegre - RS" = 3
"""


LINK_OK = "https://venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp?hdnimovel=1000000000001"
AUTH = {"Authorization": "Bearer segredo"}
AGORA = datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
HORA = timedelta(minutes=60)

VISITA_JSON: dict[str, Any] = {
    "numero": "1000000000001",
    "url_final": LINK_OK,
    "status": "ok",
    "texto": PAGINA_SEM_ONUS,
    "links": [{"texto": "Matrícula", "href": "https://venda-imoveis.caixa.gov.br/m.pdf"}],
    "imagens": ["https://venda-imoveis.caixa.gov.br/foto.jpg"],
    "erro": None,
}


def visita(**campos: Any) -> VisitaRecebida:
    base = VisitaRecebida(
        numero="1000000000001",
        url_final=LINK_OK,
        status=StatusVisita.OK,
        texto=PAGINA_SEM_ONUS,  # uma página de detalhe: sem ela, a visita vale como erro
        links=(Link("Matrícula", "https://venda-imoveis.caixa.gov.br/m.pdf"),),
        imagens=(),
        erro=None,
    )
    return replace(base, **campos)


def _configurar(fabrica: sessionmaker[Session], **pref: Any) -> None:
    with fabrica.begin() as s:
        gravar_configuracao(
            s, Configuracao(preferencias(**pref), custos(), regras()), datetime.now(UTC)
        )


def _coletar_arquivo(
    fabrica: sessionmaker[Session], pasta: Path, linhas: list[str], agora: datetime
) -> None:
    executar_coleta(
        fabrica,
        lambda: montar_csv(*linhas),
        OrigemColeta.ARQUIVO,
        pasta,
        agora,
        HORA,
        None,
        MUNICIPIOS_EXEMPLO,
    )


def _preparar(
    fabrica: sessionmaker[Session],
    pasta: Path,
    linhas: list[str],
    agora: datetime = AGORA,
    **pref: Any,
) -> None:
    """Grava a configuração (Conservador) e coleta as linhas como arquivo."""
    _configurar(fabrica, **pref)
    _coletar_arquivo(fabrica, pasta, linhas, agora)


# Medição inventada com nota -3, completa e pelo número: comércio +1, renda -1, vila -2,
# enchente -1, setor 0 e cidade 0.
MEDICAO_FRACA = Medicao(
    PrecisaoEndereco.NUMERO,
    Ponto(-51.2, -30.0),
    SinaisLocalizacao(
        comercio=42,
        renda_relativa=Decimal("0.7"),
        distancia_vila_m=80,
        enchente=True,
        urbano=True,
        cidade=SinaisCidade(Decimal(0), Decimal(5), Decimal(1)),
    ),
)

# O hash do endereço de LINHA_OK: a medição só vale para o endereço que foi medido.
HASH_LINHA_OK = hash_endereco(replace(_IMOVEL_PADRAO, bairro="SÃO JOÃO"))


def lote_mega(campos_lote: Mapping[str, Any] | None = None, **campos: Any) -> Imovel:
    """Um apartamento desocupado do Mega que passa no funil com a configuração dos testes."""
    lote = DadosLote(
        tipo="Apartamento",
        lance_inicial=Decimal("117800.00"),
        valor_alvo=Decimal("147250.00"),
        leilao_em=datetime(2027, 1, 12, 14, 50, tzinfo=UTC),
        ocupado=False,
        vendedor_quita_dividas=True,
        financiamento_minimo=Decimal("60000.00"),
        area_privativa=Decimal("38.17"),
        vagas=1,
        link_matricula="https://cdn1.megaleiloes.com.br/batches/1/megaleiloes_matricula_X1.pdf",
    )
    padrao: dict[str, Any] = {
        "numero": "MEGA-1",
        "preco": Decimal("147250.00"),
        "avaliacao": Decimal("155000.00"),
        "desconto": Decimal("15.00"),
        "descricao": "Apartamento 38 m² (01 vaga) - Centro",
        "modalidade": Modalidade.LEILAO_CONDICIONADO,
        "link": "https://www.megaleiloes.com.br/imoveis/apartamentos/rs/porto-alegre/teste-x1",
        "fonte": FonteImovel.MEGA,
    }
    return replace(
        _IMOVEL_PADRAO, **{**padrao, "lote": replace(lote, **(campos_lote or {})), **campos}
    )


def gravar_do_mega(
    fabrica: sessionmaker[Session], quando: datetime, *numeros: str, **campos: Any
) -> Imovel:
    """Grava a lista do Mega no RS com estes lotes (nenhum = lista vazia); devolve o modelo."""
    lotes = [lote_mega(numero=n, **campos) for n in numeros]
    versao = VersaoCsv("m" * 64, None, "mega/x.json", quando, "RS", FonteImovel.MEGA)
    with fabrica.begin() as s:
        diferencas = comparar_listas(
            imoveis_ativos(s, "RS", FonteImovel.MEGA),
            numeros_fora_da_lista(s, "RS", FonteImovel.MEGA),
            lotes,
        )
        gravar_nova_versao(s, versao, diferencas)
    return lotes[0] if lotes else lote_mega()
