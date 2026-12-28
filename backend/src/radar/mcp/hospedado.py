"""O servidor MCP publicado: `backend/src/radar/mcp/hospedado.py:mcp` na hospedagem.

O login é da hospedagem: nunca publique com ele desligado. `RADAR_DATABASE_URL` é a do usuário só
de leitura (`radar leitor`). Importar não abre conexão, e o processo é congelado entre chamadas:
por isso, uma conexão nova por consulta.
"""

from radar.adapters.ambiente import carregar_ambiente
from radar.adapters.banco.conexao import criar_engine, criar_fabrica
from radar.mcp.servidor import criar_servidor

_engine = criar_engine(carregar_ambiente(None).database_url, somente_leitura=True, sem_pool=True)
mcp = criar_servidor(criar_fabrica(_engine))
