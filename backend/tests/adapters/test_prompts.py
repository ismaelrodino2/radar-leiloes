from radar.adapters.ia.prompts import PROMPT_MATRICULA


def test_fracao_do_terreno_do_condominio_nao_conta_como_fracao_ideal() -> None:
    # Toda unidade de condomínio tem "fração ideal de 0,00xx no terreno"; isso é imóvel inteiro.
    # Fração ideal, para a triagem, é vender só uma parte do imóvel (ex.: 50%).
    regra = next(linha for linha in PROMPT_MATRICULA.splitlines() if "fracao_ideal:" in linha)
    bloco = PROMPT_MATRICULA[PROMPT_MATRICULA.index(regra) :]
    assert "terreno" in bloco.split("- trecho_fracao")[0]
    assert "condomínio" in bloco.split("- trecho_fracao")[0]
