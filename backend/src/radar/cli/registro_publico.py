"""As linhas do `radar ciclo` quando o registro é público (GitHub Actions de repositório aberto).

Só estado, resultado e contagens da lista. Assunto e erro do e-mail, texto de erro e o que revela
as preferências ficam no banco, para ver no PC.
"""

from radar.cli.formato import ROTULO_RESULTADO
from radar.core.coleta import ResultadoColeta
from radar.core.notificacao import RegistroEnvio
from radar.servicos.coleta import RelatorioColeta
from radar.servicos.localizacao import ResumoLocalizacao
from radar.servicos.mega import RelatorioMega


def linhas_da_coleta(relatorio: RelatorioColeta) -> list[str]:
    registro = relatorio.registro
    linha = f"{registro.uf} · {ROTULO_RESULTADO[registro.resultado]}"
    if registro.resultado is ResultadoColeta.NOVA_VERSAO:
        linha += (
            f" · {registro.entraram} entraram, {registro.sairam} saíram, "
            f"{registro.alterados} mudaram"
        )
    elif registro.resultado is ResultadoColeta.FALHA:
        status = f" (status {registro.status_http})" if registro.status_http is not None else ""
        linha += f"{status}; veja com `radar coletas`"
    linhas = [linha]
    contagens = {
        "linhas ignoradas": relatorio.ignoradas,
        "números repetidos": relatorio.duplicados,
        "imóveis com cidade fora da lista do IBGE": sum(relatorio.cidades_sem_par.values()),
    }
    if any(contagens.values()):
        linhas.append("; ".join(f"{n} {nome}" for nome, n in contagens.items() if n) + ".")
    return linhas


def linhas_do_mega(relatorio: RelatorioMega) -> list[str]:
    """Vale também no PC: o texto de erro fica no banco, à vista em `radar coletas`."""
    linhas = [
        f"Mega · {linha}"
        for registro in relatorio.registros
        for linha in linhas_da_coleta(RelatorioColeta(registro, ignoradas=0, duplicados=0))
    ]
    if relatorio.abertos or relatorio.pendentes:
        linhas.append(
            f"Mega · {relatorio.abertos} páginas abertas, {relatorio.incompletos} que não deu para "
            f"ler; {relatorio.pendentes} para a próxima leitura."
        )
    return linhas


def linha_publica_do_mega(relatorio: RelatorioMega) -> str:
    """Sem contagem nem estado: os lotes lidos já passaram pelas preferências do usuário."""
    falha = next((r for r in relatorio.registros if r.resultado is ResultadoColeta.FALHA), None)
    if falha is None:
        return "Mega · lido"
    status = f" (status {falha.status_http})" if falha.status_http is not None else ""
    return f"Mega · falha{status}; veja com `radar coletas`"


def linha_do_email(email: RegistroEnvio) -> str:
    return "e-mail enviado" if email.ok else "falha no envio; veja com `radar envios`"


def linha_da_localizacao(resumo: ResumoLocalizacao) -> str:
    if resumo.faltam_fontes:
        return "Localização: faltam os mapas."
    return f"Localização: {resumo.medidos} medidos; {resumo.pendentes} para a próxima rodada."
