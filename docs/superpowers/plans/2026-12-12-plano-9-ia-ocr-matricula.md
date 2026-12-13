# Plano 9: IA I — OCR, `DocumentAnalyzer` e leitura da matrícula — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Para os imóveis que passam na etapa 1 e já têm a matrícula baixada, o radar faz OCR do PDF (Tesseract em português). Um modelo de linguagem local (Ollama) lê o texto e devolve, em formato estruturado, os ônus (e se foram cancelados), a fração ideal e a data da certidão. O edital também é lido, atrás de menções a ocupação. Esses achados alimentam as mesmas regras da etapa 2, com a fonte "matrícula, lida por IA" ou "edital, lido por IA".

**Architecture:** O `core` ganha os tipos da análise e a interface `DocumentAnalyzer` (Protocol, sem LangChain). Também ganha a conversão de análise em achados, com uma checagem determinística: um ônus cujo trecho citado não aparece no texto do OCR vira "não verificado", nunca red flag nem passou. E ganha a anonimização de CPF, CNPJ, RG e nomes, para tudo que sair da máquina. Os `adapters` ganham o OCR (`pypdfium2` para virar imagem e Tesseract por linha de comando) e `adapters/ia/`, o único lugar que importa LangChain. A tabela `analises` guarda cada análise. `radar ia analisar` processa poucos imóveis por vez.

**Tech Stack:** Tesseract OCR (com o idioma `por`), `pypdfium2`, LangChain (`langchain`, `langchain-ollama`, `langchain-anthropic`), Ollama.

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seções 2 "Anti-objetivos", 3, 8.3, 8.4 "Quando as regras discordam", 11, 12). Reconhecimento: "Matrícula em PDF". **Depende dos planos 3, 5, 6 e 7.**

## Decisões deste plano (o usuário confirma ao revisar)

1. **Modelo padrão: `ollama:qwen3:8b`** (`RADAR_MODELO_IA`). Ele cabe em 16 GB de RAM só com CPU, mas é lento. Na execução, confira se há um modelo mais novo do mesmo tamanho que seja melhor em português e em saída estruturada, e registre a escolha.
2. **API externa desligada por padrão** (`RADAR_IA_PERMITE_EXTERNO=false`). Ligada, o texto só sai da máquina depois de anonimizado. O reforço sugerido é `anthropic:claude-haiku-5-5` (o uso automático, com checagem de confiança, fica para o plano 10).
3. **Quais ônus viram red flag na regra `gravame`:** penhora, indisponibilidade, arrolamento, ação judicial (averbação premonitória ou citação), hipoteca e usufruto, quando não cancelados. A alienação fiduciária é normal em imóvel retomado pela Caixa: ela aparece como achado informativo, nunca como red flag.
4. **Ônus sem trecho que confere com o OCR → `nao_verificado`.** É a barreira contra o modelo inventar um ônus, ou inventar um cancelamento.
5. **Até 5 documentos (cada matrícula ou edital conta um) por execução** de `radar ia analisar` (`--limite`), porque o modelo local é lento. O texto do OCR fica guardado (`documentos.texto`) para não refazer o OCR.
6. **Tesseract instalado no Windows** (`winget install UB-Mannheim.TesseractOCR`, com o idioma português). Se o Controle de Aplicativo do Windows bloquear, a alternativa é rodar o Tesseract num container (`docker/ocr/`), trocando só `RADAR_OCR_COMANDO`.

## Global Constraints

- Tudo dos planos anteriores continua valendo.
- **LangChain só em `radar/adapters/ia/`.** Um teste falha se qualquer outro módulo importar `langchain*`.
- **IA só sobre imóveis que passaram na etapa 1**, nunca sobre a lista inteira.
- **Nada sai da máquina sem anonimizar:** um modelo cujo provedor não é `ollama` só recebe o texto de `anonimizar(...)`. Com `RADAR_IA_PERMITE_EXTERNO=false`, configurar um modelo externo é erro de configuração. O Ollama local recebe o texto completo.
- `LANGSMITH_TRACING` ligado durante `radar ia analisar` é erro ("o texto completo da matrícula sairia da máquina"). O tracing só entra no plano 10, com texto anonimizado.
- O modelo nunca é fonte de dado sem trecho: cada ônus traz o `trecho` copiado do texto, e a checagem é determinística, no `core`.
- Prompts escritos com palavras próprias, em português, no código do adapter. Nada de material do curso.
- Testes nunca chamam modelo de verdade nem Tesseract de verdade: usam dublês. Exemplos de matrícula são **sintéticos**, escritos à mão, com nomes como `FULANO DE TAL` e CPFs inválidos de exemplo (`000.000.000-00`). Matrículas reais e rotuladas ficam em `dados/`, fora do git.
- A tela continua mostrando a fonte de cada achado; "matrícula, lida por IA" vem acompanhada de "confira no PDF".

## Review Focus

1. **Modelo inventa um ônus ou um cancelamento** (trecho que não existe no OCR): o achado vira `nao_verificado`, com a nota "trecho não encontrado no texto da matrícula". Teste na Tarefa 2.
2. **OCR devolve texto quase vazio** (página em branco, PDF de baixa qualidade, menos de 500 caracteres): a análise não chama o modelo, fica registrada como erro "OCR sem texto suficiente" e a regra `gravame` não muda. Teste na Tarefa 4.
3. **Modelo devolve JSON fora do esquema, ou o Ollama está desligado:** a análise fica registrada como erro, com a mensagem ("Ollama fora do ar: rode `ollama serve`"), e os outros imóveis da leva continuam. Testes nas Tarefas 3 e 4.
4. **Matrícula com CPF, CNPJ e nomes antes de ir para um modelo externo:** nenhum CPF ou CNPJ passa e os nomes depois de marcadores ("proprietário", "adquirente", "casado com" etc.) viram `[NOME]`. Teste na Tarefa 2.
5. **Página diz "não há gravame", mas a matrícula lida por IA tem penhora não cancelada:** vale o mais grave (red flag), e o detalhe mostra as duas fontes. Teste na Tarefa 4.

---

## Estrutura de arquivos

```
docker/ocr/Dockerfile                   # alternativa: tesseract-ocr + tesseract-ocr-por
backend/
  migrations/versions/0009_analises.py
  src/radar/
    core/analise.py                     # TipoOnus, Onus, AnaliseMatricula, AnaliseEdital, DocumentAnalyzer, TextoOcr, Ocr
    core/achados_ia.py                  # achados_da_matricula, achados_do_edital, ONUS_RED_FLAG
    core/anonimizar.py                  # anonimizar, TextoAnonimo
    core/achados.py                     # (muda) Informativo.ALIENACAO_FIDUCIARIA
    adapters/ocr.py                     # OcrTesseract, renderizar_paginas, OcrFalhou
    adapters/ia/{__init__.py, langchain_analyzer.py, prompts.py}
    adapters/ambiente.py                # (muda) modelo, permite externo, comando do OCR
    adapters/banco/{modelos.py, repositorio.py}   # (muda) analises; texto do OCR em documentos
    servicos/analise.py                 # ResumoAnalise, analisar_pendentes
    servicos/avaliacao.py               # (muda) achados da IA em achados_extra
    cli/main.py                         # (muda) ia analisar, ia ver
  tests/ia_exemplos.py                  # textos sintéticos de matrícula e edital
  tests/core/{test_achados_ia.py, test_anonimizar.py}
  tests/adapters/{test_ocr.py, test_langchain_analyzer.py, test_isolamento_langchain.py}
  tests/servicos/test_analise.py
```

---

### Task 1: OCR

**Files:**
- Create: `backend/src/radar/core/analise.py` (só `TextoOcr` e `Ocr` nesta tarefa), `backend/src/radar/adapters/ocr.py`, `docker/ocr/Dockerfile`
- Modify: `backend/src/radar/adapters/ambiente.py`, `.env.example`, `backend/pyproject.toml` (via `uv add pypdfium2 pillow`: o Pillow codifica o PNG da página; `pypdfium2` não tem tipos, então `[[tool.mypy.overrides]]` o ignora)
- Test: `backend/tests/adapters/test_ocr.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class TextoOcr`: `paginas: tuple[str, ...]`, `confianca_media: float | None` (0 a 100, média da confiança das palavras); propriedade `texto -> str` (páginas unidas por `"\n\n"`)
  - `class Ocr(Protocol)`: `def ler_pdf(self, caminho: Path) -> TextoOcr`
  - `Ambiente` ganha `ocr_comando: str = "tesseract"` (`RADAR_OCR_COMANDO`; pode ser `docker run --rm -i radar-ocr tesseract`), dividido com `shlex.split(posix=False)`
  - `renderizar_paginas(caminho: Path, dpi: int = 300) -> list[bytes]` (PNG por página, com `pypdfium2`)
  - `OcrTesseract(comando: Sequence[str], renderizar: Callable[[Path], list[bytes]] = renderizar_paginas, executar: Callable[..., subprocess.CompletedProcess[bytes]] = subprocess.run)` — por página, roda `[*comando, "stdin", "stdout", "-l", "por", "tsv"]` com o PNG no `stdin` e lê o TSV: o texto é refeito por linha (`block_num`, `par_num`, `line_num`), com uma linha em branco quando muda o bloco ou o parágrafo (revisão final, item 7), e a confiança é a média das palavras com `conf >= 0`
  - `class OcrFalhou(Exception)` — comando inexistente, código de saída diferente de zero (com o `stderr`) ou PDF ilegível

- [ ] **Step 1: Pedir ao usuário para instalar o Tesseract e confirmar**

```powershell
winget install UB-Mannheim.TesseractOCR
```
O idioma português precisa estar marcado no instalador. Depois: `tesseract --list-langs` mostra `por`.
Se o Windows bloquear o `tesseract.exe`, não contorne. Construa a imagem `docker build -t radar-ocr docker/ocr` e ponha `RADAR_OCR_COMANDO=docker run --rm -i radar-ocr tesseract` no `.env`. O `Dockerfile` é `debian:stable-slim` com `tesseract-ocr` e `tesseract-ocr-por` instalados por `apt-get` e `ENTRYPOINT []`.
Confirme também que `uv run python -c "import pypdfium2"` funciona; se a DLL for bloqueada, pare e avise o usuário.

- [ ] **Step 2: Escrever os testes que falham** (com dublês; nenhum Tesseract de verdade)

```python
TSV = ("level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
       "5\t1\t1\t1\t1\t1\t0\t0\t1\t1\t90\tMATRÍCULA\n"
       "5\t1\t1\t1\t1\t2\t0\t0\t1\t1\t80\tN.\n"
       "5\t1\t1\t1\t2\t1\t0\t0\t1\t1\t70\tR-1\n"
       "5\t1\t1\t1\t2\t2\t0\t0\t1\t1\t-1\t\n")

def test_le_tsv_por_linha_e_media_de_confianca(tmp_path):
    chamadas = []
    def executar(cmd, input, capture_output, check, timeout):
        chamadas.append(cmd); return subprocess.CompletedProcess(cmd, 0, TSV.encode("utf-8"), b"")
    ocr = OcrTesseract(["tesseract"], renderizar=lambda c: [b"png1", b"png2"], executar=executar)
    r = ocr.ler_pdf(tmp_path / "m.pdf")
    assert r.paginas == ("MATRÍCULA N.\nR-1", "MATRÍCULA N.\nR-1")
    assert r.confianca_media == pytest.approx(80.0)
    assert chamadas[0] == ["tesseract", "stdin", "stdout", "-l", "por", "tsv"]

def test_comando_inexistente(tmp_path):
    def executar(*a, **k): raise FileNotFoundError("tesseract")
    with pytest.raises(OcrFalhou, match="RADAR_OCR_COMANDO"):
        OcrTesseract(["tesseract"], renderizar=lambda c: [b"x"], executar=executar).ler_pdf(tmp_path / "m.pdf")

def test_saida_com_erro(tmp_path):
    def executar(cmd, **k): return subprocess.CompletedProcess(cmd, 1, b"", b"Error opening data file por.traineddata")
    with pytest.raises(OcrFalhou, match="por.traineddata"):
        OcrTesseract(["tesseract"], renderizar=lambda c: [b"x"], executar=executar).ler_pdf(tmp_path / "m.pdf")
```

- [ ] **Step 3: Rodar e ver falhar** — `uv run python -m pytest tests/adapters/test_ocr.py -v` → FAIL
- [ ] **Step 4: Implementar** (timeout de 120 s por página)
- [ ] **Step 5: Rodar e ver passar; verificação real com uma matrícula baixada**

Run: `uv run python -c "from pathlib import Path; from radar.adapters.ocr import OcrTesseract; ..."` sobre um PDF de `dados/caixa/matriculas/`.
Expected: texto legível com "MATRÍCULA", atos como "R-1" e "AV-2", e confiança média acima de 60. Não cole esse texto em nenhum arquivo versionado.

- [ ] **Step 6: Commit**

```bash
git add backend/src/radar backend/tests docker/ocr .env.example backend/pyproject.toml backend/uv.lock
git commit -m "feat(adapters): Tesseract OCR for scanned registry PDFs"
```

---

### Task 2: Análise, achados com checagem de trecho e anonimização (core)

**Files:**
- Create: `backend/src/radar/core/{achados_ia.py, anonimizar.py}`, `backend/tests/ia_exemplos.py`
- Modify: `backend/src/radar/core/analise.py`, `backend/src/radar/core/achados.py`
- Test: `backend/tests/core/{test_achados_ia.py, test_anonimizar.py}`

**Interfaces:**
- Produces (`core/analise.py`):
  - `class TipoOnus(StrEnum)`: `PENHORA`, `INDISPONIBILIDADE`, `ARROLAMENTO`, `ACAO_JUDICIAL`, `HIPOTECA`, `USUFRUTO`, `ALIENACAO_FIDUCIARIA`, `OUTRO` (valores em minúsculas)
  - `@dataclass(frozen=True) class Onus`: `tipo: TipoOnus`, `ato: str | None` (ex.: `"R-5"`, `"AV-7"`), `cancelado: bool`, `trecho: str`, `trecho_cancelamento: str | None = None` (trecho da averbação que cancelou o ônus; só vale com `cancelado=True`)
  - `@dataclass(frozen=True) class AnaliseMatricula`: `onus: tuple[Onus, ...]`, `fracao_ideal: bool | None`, `data_certidao: date | None`, `modelo: str`, `trecho_fracao: str | None = None` (R11, acrescentado na Tarefa 4)
  - `@dataclass(frozen=True) class AnaliseEdital`: `ocupacao: Ocupacao | None`, `trecho: str | None`, `modelo: str`
  - Revisão final (R15, item 15): as duas análises ganham `anonimizado: bool = False` (o modelo leu o texto anonimizado), `versao_prompt: str | None = None` e `tamanho_texto: int | None = None` (proveniência), guardados como chaves no JSON `resultado` (chave ausente → padrão; sem migração)
  - `class DocumentAnalyzer(Protocol)`: `modelo: str` (propriedade, para registrar quem leu; acrescentada na Tarefa 4), `def analisar_matricula(self, texto: str) -> AnaliseMatricula` e `def analisar_edital(self, texto: str, numero: str, endereco: str) -> AnaliseEdital` (R10: o edital pode ter vários lotes; o modelo responde sobre esse imóvel); falha → `AnaliseFalhou` (exceção do `core`)
- Produces (`core/achados_ia.py`):
  - `ONUS_RED_FLAG: frozenset[TipoOnus]` = penhora, indisponibilidade, arrolamento, ação judicial, hipoteca, usufruto
  - Revisão final: `texto_conferido(texto, anonimizado)` — com `anonimizado`, os trechos (ônus, cancelamento, fração, data, edital) são conferidos contra `anonimizar(texto).texto`, o texto que o modelo externo leu (R15); `data_confere(data, texto)` e `data_certidao_conferida(analise, texto)` — a data da certidão só vale se aparece no texto como dd/mm/aaaa, d/m/aaaa, dd.mm.aaaa ou "dd de <mês> de aaaa" (R12; senão a API, a CLI e a página não mostram a data); `problema_do_onus` e `problema_do_edital` dão a nota de cada leitura não verificada (a CLI `ia ver` usa as mesmas)
  - `trecho_confere(trecho: str, texto: str) -> bool` — compara com `normalizar_texto`, espaços colapsados e hifenização do OCR (`exe-\ncução`) reunida nos dois lados; trecho com menos de 10 caracteres não confere
  - `achados_da_matricula(analise: AnaliseMatricula, texto_ocr: str) -> tuple[tuple[Achado, ...], tuple[Informativo, ...]]` — regra `gravame`, fonte `MATRICULA_IA`: algum ônus de `ONUS_RED_FLAG`, não cancelado e com trecho que confere → `ACHOU` (nota `"R-5: penhora"`); algum com trecho que não confere → `NAO_VERIFICADO` (nota `"trecho não encontrado no texto da matrícula"`); um ônus só conta como cancelado se `cancelado=True` e `trecho_cancelamento` confere com o texto e fala em cancelamento (contém "cancel"), senão `NAO_VERIFICADO` (nota `"cancelamento não encontrado no texto da matrícula"`; um `ACHOU` de outro ônus ativo ainda vence); senão `PASSOU` (nota `"confira no PDF"`). Regra `fracao_ideal` (R11): `True` → `ACHOU` e `False` → `PASSOU` só se `trecho_fracao` confere com o texto; sem trecho ou com trecho que não confere → `NAO_VERIFICADO` (nota `"trecho não encontrado no texto da matrícula"`); `None` → nada. Alienação fiduciária não cancelada (e verificada como abaixo) → `Informativo.ALIENACAO_FIDUCIARIA = "alienação fiduciária na matrícula (comum em imóvel retomado pelo banco)"`. R13 (revisão final, `problema_do_onus`): o trecho do ônus precisa ter a palavra do tipo (penhor, indisponib, arrolament, hipotec, usufrut, "ação"/citaç/premonit, fiduci), senão `NAO_VERIFICADO` ("trecho não mostra o tipo do ônus"); "outro" ou alienação fiduciária cujo trecho tem a palavra de um ônus de red flag → `NAO_VERIFICADO` ("o trecho fala de um ônus que pesa (confira o tipo)"); o cancelamento também precisa citar o ato do ônus (mesma letra e número: R-4, R.4, R4, "registro 4", AV-4; `cancelamento_cita_o_ato`), e ônus cancelado sem `ato` não conta → `NAO_VERIFICADO` ("cancelamento não ligado ao ato")
  - `achados_do_edital(analise: AnaliseEdital, texto: str, numero: str) -> tuple[Achado, ...]` — regra `ocupado`, fonte `EDITAL_IA`: ocupado com trecho que confere → `ACHOU`; desocupado com trecho que confere → `PASSOU`; trecho que não confere → `NAO_VERIFICADO`; `None` → nada. R10 (edital de vários lotes): `ACHOU`/`PASSOU` só se, além disso, o número do imóvel (só os dígitos, sem pontuação nem zeros à esquerda) aparece no texto a até 2000 caracteres antes ou depois do trecho (`numero_perto_do_trecho`); senão `NAO_VERIFICADO` (nota `"não deu para ligar o trecho a este imóvel"`). R13: o trecho precisa dizer o que o modelo afirma (`ocupacao_confere`): ocupado só com `\bocupad` e sem `desocupad`; desocupado só com `desocupad`, `vago/vaga` ou `livre`; senão `NAO_VERIFICADO` ("o trecho não confirma a ocupação informada")
- Produces (`core/anonimizar.py`):
  - `@dataclass(frozen=True) class TextoAnonimo`: `texto: str`, `substituicoes: int`
  - `anonimizar(texto: str) -> TextoAnonimo` — CPF (11 dígitos, com pontos, hífen e espaços soltos entre os grupos, como o OCR produz) → `[CPF]`; CNPJ (14 dígitos, mesma tolerância; roda antes do CPF) → `[CNPJ]`; RG precedido de `RG` ou `identidade` → `[RG]`; nomes (uma ou mais palavras iniciadas em maiúscula, com acento, apóstrofo ou hífen, ligadas por de/da/do/dos/das/e; várias pessoas ligadas por "e" depois do mesmo marcador; uma quebra de linha simples é aceita, uma linha em branco para o nome) logo depois de `proprietári[oa]s?`, `adquirente`, `outorgante`, `outorgad[oa]`, `devedor[a]?`, `credor[a]?`, `vendedor[a]?`, `comprador[a]?` (também a forma `(a)`), `casad[oa] com`, `filh[oa] de`, `esp[oó]lio de` → `[NOME]`. Revisão final (R14): todo marcador aceita plural (`s`, `es`, `(s)`, `(es)`) e o feminino à parte (`(a)`); entram também exequente, executad[oa], fiduciante, devedor(es) fiduciante(s), credor(a) fiduciári[oa], transmitente, cedente, cessionári[oa], doador(a), donatári[oa], herdeir[oa], inventariante, usufrutuári[oa], cônjuge, esposa, marido, requerente, requerid[oa] e "em favor de" (os de várias palavras são tentados primeiro); qualquer espaço, inclusive quebra de linha, dentro do marcador e `\s*[:,]?\s*` depois dele ("Proprietário:FULANO"); CPF e CNPJ aceitam quebra de linha nas separações. Nome sem marcador antes não é trocado (o README e o `.env.example` dizem isso)

- [ ] **Step 1: Escrever `tests/ia_exemplos.py`**

Escreva à mão: `MATRICULA_COM_PENHORA` (abertura com área e endereço `RUA EXEMPLO`; R-1 de compra por `FULANO DE TAL`, CPF `000.000.000-00`; R-2 de alienação fiduciária à Caixa; AV-3 de consolidação; R-4 de penhora em ação de execução, não cancelada), `MATRICULA_PENHORA_CANCELADA` (a mesma, com AV-5 cancelando a R-4) e `EDITAL_OCUPADO` (uma frase dizendo que o imóvel está ocupado e que a desocupação é por conta do comprador).

- [ ] **Step 2: Escrever os testes que falham**

```python
def _analise(*onus, fracao=None):
    return AnaliseMatricula(tuple(onus), fracao, None, "dublê")

TRECHO_PENHORA = "R-4 PENHORA"  # trecho que existe em MATRICULA_COM_PENHORA (ajuste ao texto escrito)

def test_penhora_ativa_com_trecho_e_red_flag():
    achados, _ = achados_da_matricula(_analise(Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA)), MATRICULA_COM_PENHORA)
    assert achados == (Achado(Regra.GRAVAME, ResultadoRegra.ACHOU, Fonte.MATRICULA_IA, "R-4: penhora"),)

def test_penhora_cancelada_passa():
    achados, _ = achados_da_matricula(_analise(Onus(TipoOnus.PENHORA, "R-4", True, TRECHO_PENHORA)), MATRICULA_PENHORA_CANCELADA)
    assert achados[0].resultado == ResultadoRegra.PASSOU

def test_trecho_inventado_nao_verificado():
    achados, _ = achados_da_matricula(_analise(Onus(TipoOnus.PENHORA, "R-9", False, "R-9 PENHORA EM FAVOR DE NINGUÉM")), MATRICULA_COM_PENHORA)
    assert achados[0].resultado == ResultadoRegra.NAO_VERIFICADO
    assert achados[0].nota == "trecho não encontrado no texto da matrícula"

def test_alienacao_fiduciaria_e_so_informativa():
    achados, info = achados_da_matricula(_analise(Onus(TipoOnus.ALIENACAO_FIDUCIARIA, "R-2", False, "R-2 ALIENAÇÃO FIDUCIÁRIA")), MATRICULA_COM_PENHORA)
    assert achados[0].resultado == ResultadoRegra.PASSOU and info == (Informativo.ALIENACAO_FIDUCIARIA,)

def test_anonimiza_cpf_cnpj_e_nomes():
    r = anonimizar("Proprietário: FULANO DE TAL, CPF 000.000.000-00, casado com BELTRANA DA SILVA. Credora: EMPRESA EXEMPLO LTDA, CNPJ 00.000.000/0001-00.")
    assert "000.000.000-00" not in r.texto and "00.000.000/0001-00" not in r.texto
    assert "FULANO" not in r.texto and "BELTRANA" not in r.texto
    assert r.texto.count("[NOME]") == 3 and r.substituicoes == 5

def test_nao_mexe_em_texto_sem_dado_pessoal():
    assert anonimizar("R-4 PENHORA, processo 123.").substituicoes == 0
```

Escreva os trechos dos testes a partir do texto sintético do Step 1, para que `trecho_confere` dê verdadeiro onde deve.

- [ ] **Step 3: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_achados_ia.py tests/core/test_anonimizar.py -v` → FAIL
- [ ] **Step 4: Implementar**
- [ ] **Step 5: Rodar e ver passar; commit**

```bash
git add backend/src/radar/core backend/tests
git commit -m "feat(core): document analysis types, grounded findings and personal-data masking"
```

---

### Task 3: `DocumentAnalyzer` com LangChain

**Files:**
- Create: `backend/src/radar/adapters/ia/{__init__.py, langchain_analyzer.py, prompts.py}`
- Modify: `backend/src/radar/adapters/ambiente.py`, `.env.example`, `backend/pyproject.toml` (via `uv add langchain langchain-ollama langchain-anthropic`)
- Test: `backend/tests/adapters/{test_langchain_analyzer.py, test_isolamento_langchain.py}`

**Interfaces:**
- Consumes: Task 2
- Produces:
  - `Ambiente` ganha `modelo_ia: str = "ollama:qwen3:8b"`, `ia_permite_externo: bool = False`, `ollama_url: str = "http://127.0.0.1:11434"` e `ollama_num_ctx: int = 16384` (`RADAR_OLLAMA_NUM_CTX`; acrescentado na Tarefa 4: o padrão do Ollama, 2048 tokens, cortaria a matrícula em silêncio)
  - `separar_modelo(texto: str) -> tuple[str, str]` → `("ollama", "qwen3:8b")` (o provedor é o que vem antes do primeiro `:`)
  - `LangChainAnalyzer(modelo: str, permite_externo: bool, criar_modelo: Callable[[str, str], Any] | None = None, ollama_url: str = "http://127.0.0.1:11434", ollama_num_ctx: int = 16384)` implementa `DocumentAnalyzer`. `criar_modelo(provedor, nome)` tem como padrão `init_chat_model(nome, model_provider=provedor)`, com `base_url` e `num_ctx` para o Ollama. O prompt do edital recebe o número e o endereço do imóvel (R10); o esquema da matrícula tem `trecho_fracao` (R11). Provedor diferente de `ollama`, ou Ollama com `ollama_url` fora de loopback (127.0.0.1, ::1, localhost), conta como externo e com `permite_externo=False` → `AnaliseFalhou("modelo externo bloqueado: ligue RADAR_IA_PERMITE_EXTERNO e o texto será anonimizado")`. Provedor externo → o texto passa por `anonimizar` antes do `invoke`.
  - Esquemas Pydantic privados (`_EsquemaMatricula`, `_EsquemaEdital`) usados com `.with_structured_output(...)`, convertidos para os dataclasses do `core`
  - Erros: conexão recusada → `AnaliseFalhou("Ollama fora do ar: rode `ollama serve`")`; erro de validação do esquema → `AnaliseFalhou("resposta do modelo fora do formato esperado")`
  - Revisão final (R17, item 10): `Ambiente.anthropic_api_key: SecretStr | None` lê `ANTHROPIC_API_KEY` (sem o prefixo `RADAR_`) e `Ambiente.ia_timeout_s: int = 600` lê `RADAR_IA_TIMEOUT_S`; `LangChainAnalyzer(..., api_key=None, timeout_s=600)` passa `api_key` a provedor que não é Ollama (quando existe) e o tempo limite ao cliente (`client_kwargs["timeout"]` no Ollama, `timeout` nos outros). Montar o modelo fica fora do `try` que traduz `ValidationError`/`OutputParserException`: erro de configuração vira "não deu para configurar o modelo …", nunca "fora do formato". Tempo esgotado (o erro ou a causa dele) → `AnaliseFalhou("o modelo não respondeu em N s")`. A chave nunca aparece em mensagem de erro

- [ ] **Step 1: Escrever os testes que falham**

```python
class ModeloFalso:
    def __init__(self, resposta=None, erro=None): self.resposta, self.erro, self.recebido = resposta, erro, []
    def with_structured_output(self, esquema): self.esquema = esquema; return self
    def invoke(self, mensagens):
        self.recebido.append(mensagens)
        if self.erro: raise self.erro
        return self.esquema.model_validate(self.resposta)

RESPOSTA = {"onus": [{"tipo": "penhora", "ato": "R-4", "cancelado": False, "trecho": "R-4 PENHORA", "trecho_cancelamento": None}],
            "fracao_ideal": False, "data_certidao": "2026-08-28"}

def test_converte_para_o_core():
    falso = ModeloFalso(RESPOSTA)
    a = LangChainAnalyzer("ollama:qwen3:8b", False, criar_modelo=lambda p, n: falso).analisar_matricula(MATRICULA_COM_PENHORA)
    assert a == AnaliseMatricula((Onus(TipoOnus.PENHORA, "R-4", False, "R-4 PENHORA"),), False, date(2026, 8, 28), "ollama:qwen3:8b")

def test_ollama_recebe_texto_completo():
    falso = ModeloFalso(RESPOSTA)
    LangChainAnalyzer("ollama:qwen3:8b", False, criar_modelo=lambda p, n: falso).analisar_matricula(MATRICULA_COM_PENHORA)
    assert "000.000.000-00" in str(falso.recebido[0])

def test_externo_bloqueado_por_padrao():
    with pytest.raises(AnaliseFalhou, match="RADAR_IA_PERMITE_EXTERNO"):
        LangChainAnalyzer("anthropic:claude-haiku-5-5", False, criar_modelo=lambda p, n: ModeloFalso(RESPOSTA)).analisar_matricula("x")

def test_externo_recebe_texto_anonimizado():
    falso = ModeloFalso(RESPOSTA)
    LangChainAnalyzer("anthropic:claude-haiku-5-5", True, criar_modelo=lambda p, n: falso).analisar_matricula(MATRICULA_COM_PENHORA)
    assert "000.000.000-00" not in str(falso.recebido[0]) and "FULANO" not in str(falso.recebido[0])

def test_resposta_fora_do_esquema():
    falso = ModeloFalso({"onus": "muitos"})
    with pytest.raises(AnaliseFalhou, match="fora do formato"):
        LangChainAnalyzer("ollama:qwen3:8b", False, criar_modelo=lambda p, n: falso).analisar_matricula("x" * 600)

# test_isolamento_langchain.py
def test_so_adapters_ia_importa_langchain():
    raiz = Path(radar.__file__).parent
    for arquivo in raiz.rglob("*.py"):
        if raiz / "adapters" / "ia" in arquivo.parents:
            continue
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
            nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module or ""] if isinstance(no, ast.ImportFrom) else []
            assert not any(n.startswith(("langchain", "langgraph", "langsmith")) for n in nomes), arquivo
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/adapters/test_langchain_analyzer.py tests/adapters/test_isolamento_langchain.py -v` → FAIL
- [ ] **Step 3: Escrever os prompts e implementar**

`prompts.py`: um prompt de sistema para a matrícula. Ele explica o que é um ônus, pede para listar cada registro ou averbação de ônus com o número do ato, para dizer se uma averbação posterior o cancelou (e, se sim, copiar também o trecho dessa averbação em `trecho_cancelamento`), para copiar o trecho **exatamente como está no texto**, para não inventar nada e para devolver `null` no que não estiver no texto. Outro prompt para o edital, sobre ocupação. Tudo com palavras próprias.

- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar/adapters/ia backend/tests backend/src/radar/adapters/ambiente.py .env.example backend/pyproject.toml backend/uv.lock
git commit -m "feat(adapters): LangChain DocumentAnalyzer with local-first models and masking for external ones"
```

---

### Task 4: Análises no banco, nas regras e na CLI

**Files:**
- Create: `backend/migrations/versions/0009_analises.py`, `backend/src/radar/servicos/analise.py`
- Modify: `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}`, `backend/src/radar/core/avaliado.py`, `backend/src/radar/servicos/avaliacao.py`, `backend/src/radar/api/{esquemas.py, montagem.py}` (detalhe com `data_certidao`, `analisada_por` e `achados_por_fonte`), `backend/src/radar/cli/main.py`, `backend/src/radar/adapters/ia/langchain_analyzer.py` (`modelo` e `conferir()`), `extension/src/radar/{api.ts, formato.ts, telas/Detalhe.tsx}`
- Test: `backend/tests/servicos/test_analise.py`, `backend/tests/adapters/banco/test_analises_banco.py`, `backend/tests/api/test_imoveis.py`, `backend/tests/cli/test_ia_cli.py`, `backend/tests/servicos/test_email.py`, `extension/tests/radar/Detalhe.test.tsx`

**Interfaces:**
- Consumes: Tasks 1 a 3; `ultimos_documentos`, `avaliar_ativos`, `avaliar_com_estado`
- Produces:
  - Tabela `analises`: `id` PK; `documento_id` FK `documentos.id`; `numero` FK com índice; `tipo` String(10); `modelo` String(80); `criada_em` timestamptz; `ok` Boolean; `resultado` JSON nula; `erro` Text nula; `duracao_ms` Integer; `confianca_ocr` Float nula. A migração também põe `confianca_ocr` Float nula em `documentos` (a confiança do OCR guardado)
  - Repositório: `gravar_texto_ocr(sessao, documento_id, texto, confianca)`, `gravar_analise(sessao, RegistroAnalise) -> int`, `ultimas_analises(sessao, numeros=None) -> dict[str, dict[TipoDocumento, RegistroAnalise]]` (só as `ok` de documento que ainda vale: a última matrícula baixada; no edital, o último download de cada código; com o texto e o código do documento; `numeros` filtra), `ultimas_analises_de_edital(sessao, numeros=None)` (por imóvel e código), `analises_do_imovel(sessao, numero)` (todas, da mais nova), `documentos_para_analise(sessao, numeros)` e `tentativas_de_analise(sessao)`
  - `RegistroAnalise` no `core/analise.py`: `documento_id`, `numero`, `tipo`, `modelo`, `criada_em`, `ok`, `analise: AnaliseMatricula | AnaliseEdital | None`, `texto: str | None`, `erro`, `duracao_ms`, `confianca_ocr: float | None = None`, `codigo: str | None = None` (código do edital)
  - `@dataclass(frozen=True) class ResumoAnalise`: `analisadas: int`, `erros: int`, `pendentes: int` (o que entra na próxima execução, inclusive o que deu erro agora e vai voltar)
  - `analisar_pendentes(fabrica, ocr: Ocr, analisador: DocumentAnalyzer, dados_dir: Path, agora: datetime, limite: int = 5, relogio: Callable[[], float] = time.monotonic) -> ResumoAnalise` — pendentes = passam na etapa 1 e têm a matrícula atual `baixada` sem análise `ok` desse documento; também o edital vigente (mesma regra das datas do leilão: modalidade de leilão e o código da última visita `ok`) `baixado` e sem análise `ok`; `analisar_edital` recebe o número e o endereço do imóvel. O OCR é guardado em `documentos.texto` e não é refeito. Texto com menos de 500 caracteres → análise com erro `"OCR sem texto suficiente"` (no edital, `"edital sem texto suficiente"`), sem chamar o modelo; esse documento sai da fila, porque o texto guardado não muda. `OcrFalhou`, `AnaliseFalhou` ou PDF sumido da pasta → análise com erro, a leva segue e o documento volta na próxima execução (depois dos nunca tentados). O edital usa o texto já extraído do PDF e só faz OCR se ele tiver menos de 500 caracteres (revisão final, item 8). R18 (revisão final): o modelo recebe do edital só as janelas de ±3000 caracteres em volta de cada ocorrência do número do imóvel (`recortar_edital` no `core/achados_ia.py`, mesma normalização do R10), unidas e em ordem; sem o número, o modelo não é chamado e a análise fica com o erro `"número do imóvel não aparece no edital"`, que tira o documento da fila como o texto curto; a conferência dos trechos usa o texto inteiro. Parâmetro extra `ao_registrar: Callable[[RegistroAnalise], None] | None = None`: a CLI mostra o número de cada imóvel lido.
  - `avaliar_com_estado` junta `achados_da_matricula` (da matrícula atual) e `achados_do_edital` (só a análise do edital vigente; outro código ou venda direta não conta) em `achados_extra`, e os informativos da matrícula em `resultado.informativos`. `codigos_de_edital_vigente(sessao, imoveis)` expõe a regra do edital vigente para o serviço
  - `ImovelAvaliado` ganha `achados_ia`, `data_certidao`, `analisada_por` e `achados_por_fonte` (cada achado com a sua fonte, na ordem das regras); `achados` (o combinado por regra) passa a incluir a IA
  - Revisão final (R16, `achados_ia_que_contam` no `core/achados_ia.py`, usado no estado e em `ImovelAvaliado.achados`): na regra `ocupado`, um `NAO_VERIFICADO` do edital lido por IA não entra na decisão do estado (fica só no detalhe por fonte, com a nota, e na pendência "ocupação: confira"); `ACHOU`/`PASSOU` do edital contam. Uma anotação de ocupação do usuário decide a regra contra qualquer leitura por IA (uma fonte que não é IA dizendo "ocupado" ainda vence a anotação "desocupado", R6). O `NAO_VERIFICADO` da IA no gravame continua contando. A pendência "ocupação: confira" só sai com a anotação "desocupado" do usuário (item 13). No e-mail, red flag que só a IA achou diz a fonte: "red flag nova: gravame (matrícula, lida por IA — confira no PDF)" (item 12; `ImovelAvaliado.fonte_so_da_ia`)
  - Detalhe da API ganha `matricula.data_certidao` (ISO ou `null`), `matricula.analisada_por` (nome do modelo) e `achados_por_fonte` (cada achado com a fonte, lado a lado; `achados` segue o combinado por regra). A página do Radar mostra `achados_por_fonte`, com "confira no PDF" ao lado de "matrícula, lida por IA"
  - Revisão final: `ia ver` mostra a versão do prompt ao lado do modelo, "texto anonimizado" quando foi o caso, a data da certidão com "(confira no PDF)" só se ela aparece no texto (senão "não encontrada no texto (o modelo disse …)") e "(leitura antiga: não vale mais)" na leitura de uma matrícula baixada de novo depois ou de um edital que não é o vigente (`documentos_que_valem` em `servicos/avaliacao.py`). `VERSAO_PROMPT` fica em `adapters/ia/prompts.py`
  - Comandos `ia analisar [--limite 5] [--dados-dir PASTA]` (recusa com `LANGSMITH_TRACING` ligado; recusa antes de ler qualquer documento um modelo externo ou Ollama remoto sem `RADAR_IA_PERMITE_EXTERNO`, via `LangChainAnalyzer.conferir()`; usa `RADAR_OLLAMA_URL`) → `"IA: 3 analisadas, 1 com erro; 4 pendentes."`; `ia ver NUMERO` → ônus com ato, tipo, cancelado e trecho, fração ideal, data da certidão e modelo

- [ ] **Step 1: Escrever os testes que falham**

```python
class OcrFalso:
    def __init__(self, texto): self.texto, self.chamadas = texto, 0
    def ler_pdf(self, caminho): self.chamadas += 1; return TextoOcr((self.texto,), 85.0)

class AnalisadorFalso:
    def __init__(self, analise=None, erro=None): self.analise, self.erro, self.chamadas = analise, erro, 0
    def analisar_matricula(self, texto):
        self.chamadas += 1
        if self.erro: raise self.erro
        return self.analise
    def analisar_edital(self, texto, numero, endereco): return AnaliseEdital(None, None, "dublê")

def test_penhora_da_matricula_vence_a_pagina(fabrica, tmp_path):
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])          # coleta, configura e grava a matrícula baixada
    registrar_visita(fabrica, visita(texto=PAGINA_SEM_ONUS, links=LINKS_SFI), AGORA)
    penhora = AnaliseMatricula((Onus(TipoOnus.PENHORA, "R-4", False, TRECHO_PENHORA),), False, None, "dublê")
    r = analisar_pendentes(fabrica, OcrFalso(MATRICULA_COM_PENHORA), AnalisadorFalso(penhora), tmp_path, AGORA)
    assert r.analisadas == 1
    with fabrica() as s:
        [av] = [a for a in avaliar_com_estado(s, ler_configuracao(s), AGORA) if a.resultado.passou]
    assert av.estado == EstadoImovel.RED_FLAG

def test_ocr_curto_nao_chama_o_modelo(fabrica, tmp_path):
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    analisador = AnalisadorFalso()
    r = analisar_pendentes(fabrica, OcrFalso("pouco texto"), analisador, tmp_path, AGORA)
    assert r.erros == 1 and analisador.chamadas == 0

def test_ocr_nao_e_refeito(fabrica, tmp_path):
    _preparar_com_matricula(fabrica, tmp_path, [LINHA_OK])
    ocr = OcrFalso(MATRICULA_COM_PENHORA)
    analisar_pendentes(fabrica, ocr, AnalisadorFalso(erro=AnaliseFalhou("Ollama fora do ar: rode `ollama serve`")), tmp_path, AGORA)
    analisar_pendentes(fabrica, ocr, AnalisadorFalso(_analise()), tmp_path, AGORA + HORA)
    assert ocr.chamadas == 1

def test_ia_analisar_recusa_tracing(url_teste, monkeypatch):
    r = runner.invoke(app, ["ia", "analisar"], env={**_env(url_teste), "LANGSMITH_TRACING": "true"})
    assert r.exit_code == 1 and "sairia da máquina" in r.output
```

```ts
it("mostra a fonte da IA e a data da certidão", async () => {
  render(<Detalhe numero="1" api={apiFalsa({ detalhe: DETALHE_COM_IA })} />)
  expect(await screen.findByText(/matrícula, lida por IA/)).toBeInTheDocument()
  expect(screen.getByText(/certidão de 28\/08\/2026/)).toBeInTheDocument()
  expect(screen.getByText(/confira no PDF/)).toBeInTheDocument()
})
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/servicos/test_analise.py tests/cli/test_ia_cli.py -v` e `npm test` → FAIL
- [ ] **Step 3: Implementar (migração `0009`, revisada)**
- [ ] **Step 4: Rodar tudo e ver passar** — backend e extensão, com lint e tipos
- [ ] **Step 5: Verificação real (com o usuário)**

1. O usuário instala o Ollama (`winget install Ollama.Ollama`) e baixa o modelo (`ollama pull qwen3:8b`, ou o escolhido na decisão 1).
2. `uv run python -m radar ia analisar --limite 1` → uma análise, com o tempo gasto.
3. `uv run python -m radar ia ver <número>` → o usuário abre o PDF da matrícula e confere ônus, cancelamentos e data da certidão. Erros do modelo vão para o resumo da tarefa: eles serão a base das avaliações do plano 10.

- [ ] **Step 6: Documentar e commitar**

`backend/README.md`: Tesseract, Ollama, `ia analisar`, `ia ver`, as variáveis novas, a regra de privacidade (externo só anonimizado) e o lembrete de que a leitura por IA é triagem e deve ser conferida no PDF. `AGENTS.md`: comandos novos e, em "Armadilhas", o OCR guardado e o tempo do modelo local.
```bash
git add backend/migrations backend/src/radar backend/tests extension backend/README.md AGENTS.md
git commit -m "feat: AI registry and notice analysis feeding stage 2 rules"
```

---

## Fora deste plano

- Fluxo com LangGraph, checagem de confiança e modelo mais forte quando a confiança é baixa: plano 10.
- Comparação entre Ollama e API e avaliações no LangSmith: plano 10.
