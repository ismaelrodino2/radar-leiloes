import ast
from pathlib import Path

import radar


def test_so_adapters_ia_importa_langchain() -> None:
    raiz = Path(radar.__file__).parent
    for arquivo in raiz.rglob("*.py"):
        if raiz / "adapters" / "ia" in arquivo.parents:
            continue
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            if isinstance(no, ast.Import):
                nomes = [a.name for a in no.names]
            elif isinstance(no, ast.ImportFrom):
                nomes = [no.module or ""]
            else:
                continue
            assert not any(n.startswith(("langchain", "langgraph", "langsmith")) for n in nomes), (
                arquivo
            )
