from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

from radar.core.imovel import FonteImovel

# Dias úteis sem lista nova a partir dos quais a fonte pode ter parado.
DIAS_UTEIS_LISTA_PARADA = 3


class OrigemColeta(StrEnum):
    DOWNLOAD = "download"
    ARQUIVO = "arquivo"
    GITHUB = "github"  # a cópia pública da lista; não acessa a Caixa


class ResultadoColeta(StrEnum):
    NOVA_VERSAO = "nova_versao"
    SEM_MUDANCA = "sem_mudanca"
    FALHA = "falha"


@dataclass(frozen=True)
class VersaoCsv:
    hash: str
    data_geracao: str | None
    arquivo: str
    criada_em: datetime
    uf: str
    fonte: FonteImovel = FonteImovel.CAIXA


@dataclass(frozen=True)
class RegistroColeta:
    iniciada_em: datetime
    origem: OrigemColeta
    resultado: ResultadoColeta
    status_http: int | None = None
    hash_csv: str | None = None
    entraram: int | None = None
    sairam: int | None = None
    alterados: int | None = None
    erro: str | None = None
    uf: str | None = None
    fonte: FonteImovel = FonteImovel.CAIXA


def foi_bloqueio(registro: RegistroColeta) -> bool:
    """Um download que a Caixa respondeu com redirecionamento (provável bloqueio anti-robô)."""
    return (
        registro.origem == OrigemColeta.DOWNLOAD
        and registro.status_http is not None
        and 300 <= registro.status_http < 400
    )


def proximo_download_liberado(
    ultima_do_estado: datetime | None,
    ultimo_bloqueio: datetime | None,
    agora: datetime,
    intervalo: timedelta,
) -> datetime | None:
    """Devolve quando o próximo download é liberado; None quer dizer "pode baixar agora".

    O intervalo conta a partir da última tentativa do estado e, valendo para todos os estados,
    a partir do último bloqueio; vale o mais tarde dos dois.
    """
    limites = [t + intervalo for t in (ultima_do_estado, ultimo_bloqueio) if t is not None]
    if not limites:
        return None
    liberado_em = max(limites)
    if agora >= liberado_em:
        return None
    return liberado_em


def _ler_data(texto: str | None) -> date | None:
    if texto is None:
        return None
    try:
        return datetime.strptime(texto.strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def lista_parada(data_geracao: str | None, hoje: date) -> bool:
    """True se já se passaram 3 dias úteis desde a geração da lista, contando hoje.

    A lista de um dia costuma sair no seguinte. Feriado conta como dia útil. Data ausente ou
    inválida dá False: sem data não se afirma que parou.
    """
    gerada = _ler_data(data_geracao)
    if gerada is None:
        return False
    uteis = 0
    dia = gerada
    while dia < hoje and uteis < DIAS_UTEIS_LISTA_PARADA:
        dia += timedelta(days=1)
        uteis += dia.weekday() < 5
    return uteis >= DIAS_UTEIS_LISTA_PARADA


# Abaixo disso, a lista pode mesmo encolher pela metade de um dia para o outro.
ATIVOS_PARA_DESCONFIAR = 20


def parece_cortada(novos: int, ativos: int) -> bool:
    """True se a lista nova tem menos da metade dos imóveis que o estado tem guardados."""
    return ativos >= ATIVOS_PARA_DESCONFIAR and novos * 2 < ativos


def data_geracao_anterior(nova: str | None, ultima: str | None) -> bool:
    """True só se as duas datas são dd/mm/aaaa válidas e a nova é anterior; na dúvida, False."""
    data_nova, data_ultima = _ler_data(nova), _ler_data(ultima)
    if data_nova is None or data_ultima is None:
        return False
    return data_nova < data_ultima
