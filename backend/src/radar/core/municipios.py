"""Estados e municípios do IBGE: a lista oficial e a busca por nome dentro da UF."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from radar.core.geocodificacao import chave_cidade

# Sigla -> código IBGE da UF (2 dígitos), em ordem alfabética de sigla.
UFS: Mapping[str, str] = MappingProxyType(
    {
        "AC": "12",
        "AL": "27",
        "AM": "13",
        "AP": "16",
        "BA": "29",
        "CE": "23",
        "DF": "53",
        "ES": "32",
        "GO": "52",
        "MA": "21",
        "MG": "31",
        "MS": "50",
        "MT": "51",
        "PA": "15",
        "PB": "25",
        "PE": "26",
        "PI": "22",
        "PR": "41",
        "RJ": "33",
        "RN": "24",
        "RO": "11",
        "RR": "14",
        "RS": "43",
        "SC": "42",
        "SE": "28",
        "SP": "35",
        "TO": "17",
    }
)


# Sigla -> nome do estado (o geocodificador pede o nome).
NOMES_UF: Mapping[str, str] = MappingProxyType(
    {
        "AC": "Acre",
        "AL": "Alagoas",
        "AM": "Amazonas",
        "AP": "Amapá",
        "BA": "Bahia",
        "CE": "Ceará",
        "DF": "Distrito Federal",
        "ES": "Espírito Santo",
        "GO": "Goiás",
        "MA": "Maranhão",
        "MG": "Minas Gerais",
        "MS": "Mato Grosso do Sul",
        "MT": "Mato Grosso",
        "PA": "Pará",
        "PB": "Paraíba",
        "PE": "Pernambuco",
        "PI": "Piauí",
        "PR": "Paraná",
        "RJ": "Rio de Janeiro",
        "RN": "Rio Grande do Norte",
        "RO": "Rondônia",
        "RR": "Roraima",
        "RS": "Rio Grande do Sul",
        "SC": "Santa Catarina",
        "SE": "Sergipe",
        "SP": "São Paulo",
        "TO": "Tocantins",
    }
)


@dataclass(frozen=True, order=True)
class Municipio:
    codigo: str  # 7 dígitos do IBGE
    nome: str
    uf: str

    def __str__(self) -> str:
        return f"{self.nome} – {self.uf}"


class Municipios:
    """A lista de municípios, com busca por código e por nome (sempre dentro de uma UF)."""

    def __init__(self, itens: Iterable[Municipio]) -> None:
        self._por_codigo: dict[str, Municipio] = {}
        self._por_uf: dict[str, list[Municipio]] = {}
        self._por_nome: dict[tuple[str, str], Municipio] = {}
        for item in itens:
            self._por_codigo[item.codigo] = item
            self._por_uf.setdefault(item.uf, []).append(item)
        for lista in self._por_uf.values():
            lista.sort(key=lambda m: (chave_cidade(m.nome), m.codigo))
            for municipio in lista:
                self._por_nome.setdefault((municipio.uf, chave_cidade(municipio.nome)), municipio)

    def do_estado(self, uf: str) -> list[Municipio]:
        return list(self._por_uf.get(uf, []))

    def por_codigo(self, codigo: str) -> Municipio | None:
        return self._por_codigo.get(codigo)

    def por_nome(self, uf: str, nome: str) -> Municipio | None:
        return self._por_nome.get((uf, chave_cidade(nome)))
