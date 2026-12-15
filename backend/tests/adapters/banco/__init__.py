from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from radar.adapters.banco.repositorio import (
    gravar_nova_versao,
    imoveis_ativos,
    numeros_fora_da_lista,
)
from radar.core.coleta import VersaoCsv
from radar.core.historico import comparar_listas
from radar.core.imovel import Imovel

T1 = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)


def _versao(letra: str, quando: datetime) -> VersaoCsv:
    return VersaoCsv(
        hash=letra * 64,
        data_geracao="11/12/2026",
        arquivo=f"caixa/versoes/{letra * 64}.csv",
        criada_em=quando,
        uf="RS",
    )


def _gravar(
    fabrica: sessionmaker[Session], letra: str, quando: datetime, atuais: list[Imovel]
) -> None:
    with fabrica.begin() as s:
        dif = comparar_listas(imoveis_ativos(s), numeros_fora_da_lista(s, "RS"), atuais)
        gravar_nova_versao(s, _versao(letra, quando), dif)
