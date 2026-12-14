"""Lista de municípios inventada, usada nos testes (nunca o arquivo real do IBGE)."""

import json

from radar.core.municipios import Municipio, Municipios

_ITENS = [
    Municipio("4399003", "Porto Inventado", "RS"),
    Municipio("4399002", "Sant'Ana do Exemplo", "RS"),
    Municipio("4399001", "Vila Aurora", "RS"),
    Municipio("3199001", "São Teste", "MG"),
    Municipio("3599002", "Serra Inventada", "SP"),
    Municipio("3599001", "Vila Aurora", "SP"),
]

MUNICIPIOS_EXEMPLO = Municipios(_ITENS)

MUNICIPIOS_EXEMPLO_JSON = json.dumps(
    [
        {"codigo": m.codigo, "nome": m.nome, "uf": m.uf}
        for m in sorted(_ITENS, key=lambda m: (m.uf, m.nome))
    ],
    ensure_ascii=False,
    indent=2,
)
