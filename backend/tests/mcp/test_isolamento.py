import ast
from pathlib import Path

import radar.mcp

PROIBIDOS = {
    "radar.servicos.coleta",
    "radar.servicos.verificacao",
    "radar.adapters.download_caixa",
    "radar.cli",
}


def _modulo_proibido(nome: str) -> bool:
    return any(nome == p or nome.startswith(p + ".") for p in PROIBIDOS)


def test_mcp_nao_importa_nada_que_escreve() -> None:
    arquivos = list(Path(radar.mcp.__file__).parent.glob("*.py"))
    assert len(arquivos) >= 2
    for arquivo in arquivos:
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.ImportFrom) and no.module:
                assert not _modulo_proibido(no.module), arquivo
                assert not any(a.name.startswith(("gravar_", "registrar_")) for a in no.names), (
                    arquivo
                )
            if isinstance(no, ast.Import):
                assert not any(_modulo_proibido(a.name) for a in no.names), arquivo


def test_mcp_nao_imprime_nem_usa_rich() -> None:
    for arquivo in Path(radar.mcp.__file__).parent.glob("*.py"):
        arvore = ast.parse(arquivo.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if isinstance(no, ast.Call) and isinstance(no.func, ast.Name):
                assert no.func.id != "print", arquivo
            if isinstance(no, ast.ImportFrom) and no.module:
                assert no.module.split(".")[0] != "rich", arquivo
            if isinstance(no, ast.Import):
                assert not any(a.name.split(".")[0] == "rich" for a in no.names), arquivo
