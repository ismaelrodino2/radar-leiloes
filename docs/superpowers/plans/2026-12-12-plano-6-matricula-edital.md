# Plano 6: matrícula e edital — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O servidor baixa a matrícula (PDF) de cada imóvel que passa na etapa 1 e marca "matrícula indisponível" quando a Caixa não tem o arquivo. Quando uma visita da extensão revela o código do edital, ele baixa o edital, extrai o texto e tira dele as datas do 1º e do 2º leilão, o site do leilão e o leiloeiro.

**Architecture:** O `core` ganha `documentos.py` (endereços e status) e `edital.py` (lê datas e site de um texto). Os `adapters` ganham `documentos_caixa.py` (download de PDF com as mesmas regras do CSV) e `pdf_texto.py` (texto do PDF com `pypdf`, sem OCR). Uma tabela `documentos` guarda cada tentativa. `servicos/documentos.py` baixa as matrículas pendentes (chamado no fim do `coletar`) e o edital (chamado em segundo plano depois de `POST /visitas`).

**Tech Stack:** o dos planos anteriores mais `pypdf` e `tzdata` (o `zoneinfo` do Python no Windows precisa dele).

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seções 4, 7 "Etapa 1" item 4, 8.2 "Leilão SFI", 8.3 "Matrícula indisponível", 11). Reconhecimento: `docs/produto/recon-caixa-2026-12-12.md` ("Links que a página de detalhe traz", "Edital em PDF", "Matrícula em PDF"). **Depende dos planos 2, 3 e 5.**

## Decisões deste plano (o usuário confirma ao revisar)

1. **Até 20 matrículas por execução**, com **5 s** entre downloads, no fim de cada `coletar` que deu certo, e também por `radar matriculas`.
2. **Retentativas:** erro de rede ou status 5xx tenta de novo depois de 24 h; "indisponível" (404) tenta de novo depois de 7 dias; matrícula baixada não é baixada de novo. Um 3xx (provável anti-robô) para a leva inteira na hora.
3. **"Matrícula indisponível" na etapa 1 só com 404.** Erro de rede não prova nada, então não gera achado. Um erro mais novo também não apaga um 404 já provado: a regra usa o último status conclusivo (baixado ou indisponível).
4. **Datas do edital no fuso `America/Sao_Paulo`.** O padrão das frases é confirmado olhando o primeiro edital real baixado (como o parser da página no plano 5).
5. **"Leilão encerrado, aguardando atualização da Caixa"** é um achado informativo: as duas datas já passaram e o imóvel continua no CSV. Só vale para imóvel em Leilão SFI ou Licitação Aberta e só com o edital do código lido na última visita `ok` (sem visita, o último edital baixado): um imóvel que passou para venda direta, ou que ganhou um código novo, não herda datas de um leilão antigo.
6. **A data da certidão da matrícula fica para o plano 9**, porque a matrícula é imagem e precisa de OCR.

## Global Constraints

- Tudo dos planos anteriores continua valendo.
- URLs (do reconhecimento): matrícula `https://venda-imoveis.caixa.gov.br/editais/matricula/<UF>/<número com zeros à esquerda até 13 dígitos>.pdf`; edital `https://venda-imoveis.caixa.gov.br/editais/<CÓDIGO>.PDF`.
- Downloads com o mesmo cliente do CSV: `criar_cliente()` (User-Agent identificável, timeout de 30 s, sem seguir redirecionamento).
- Um PDF só é gravado se a resposta for 200 e o corpo começar com `%PDF`. Limite de 30 MB por arquivo. Gravação atômica (temporário + `replace`).
- Arquivos: `dados/caixa/matriculas/<número>.pdf` e `dados/caixa/editais/<CÓDIGO>.pdf`. O banco guarda o caminho relativo a `dados/`.
- Só imóveis que passam na etapa 1 têm a matrícula baixada; nunca a lista inteira.
- Nunca chutar campo do edital: o que o texto não traz fica `None`, e a tela diz "não encontrado no edital".
- Exemplos de edital nos testes escritos à mão, com leiloeiro `LEILOEIRO EXEMPLO`, site `https://leiloeiro-exemplo.com.br` e datas inventadas.
- A tela e a CLI lembram, ao lado da matrícula: "Tire uma matrícula atualizada no cartório antes de arrematar."

## Review Focus

1. **A Caixa responde 302 no meio da leva de matrículas:** a leva para na hora, o resumo diz "parou: possível bloqueio anti-robô" e as matrículas que faltaram ficam pendentes para a próxima execução. Teste na Tarefa 2.
2. **Resposta 200 que não é PDF** (página HTML de erro): status `erro`, nada gravado em `dados/`. Teste na Tarefa 1.
3. **Edital sem as datas no formato esperado, ou só com a data do 2º leilão:** os campos ausentes ficam `None`, sem erro, e o imóvel não vira "leilão encerrado". Teste na Tarefa 3.
4. **Duas visitas do mesmo imóvel com o mesmo código de edital:** o edital é baixado uma vez só, e o mesmo vale para imóveis diferentes que citam o mesmo código. Teste na Tarefa 4.
5. **PDF de edital corrompido ou protegido, onde o `pypdf` falha:** status `erro`, com a mensagem do problema, sem derrubar a API. Teste na Tarefa 4.

---

## Estrutura de arquivos

```
backend/
  migrations/versions/0005_documentos.py
  src/radar/
    core/documentos.py                 # TipoDocumento, StatusDocumento, url_matricula, url_edital, precisa_baixar
    core/edital.py                     # DadosEdital, ler_edital, leilao_encerrado
    core/achados.py                    # (muda) Informativo.LEILAO_ENCERRADO
    core/funil.py                      # (muda) aplicar_etapa1(..., status_matricula=None)
    adapters/documentos_caixa.py       # baixar_pdf, DocumentoIndisponivel
    adapters/pdf_texto.py              # extrair_texto_pdf, PdfIlegivel
    adapters/banco/{modelos.py, repositorio.py}   # (muda) DocumentoModelo e consultas
    servicos/documentos.py             # ResumoDocumentos, baixar_matriculas_pendentes, baixar_edital
    servicos/avaliacao.py              # (muda) status da matrícula e dados do edital no ImovelAvaliado
    api/app.py                         # (muda) edital em segundo plano depois do POST /visitas
    cli/main.py                        # (muda) matriculas, documentos; coletar chama as matrículas
  tests/editais.py                     # textos de edital escritos à mão
  tests/core/{test_documentos.py, test_edital.py}
  tests/adapters/{test_documentos_caixa.py, test_pdf_texto.py}
  tests/servicos/test_documentos.py
```

---

### Task 1: Endereços, status e download de PDF

**Files:**
- Create: `backend/src/radar/core/documentos.py`, `backend/src/radar/adapters/documentos_caixa.py`
- Test: `backend/tests/core/test_documentos.py`, `backend/tests/adapters/test_documentos_caixa.py`

**Interfaces:**
- Consumes: `criar_cliente`, `ErroDownload` (com `status_http`, plano 2)
- Produces:
  - `class TipoDocumento(StrEnum)`: `MATRICULA = "matricula"`, `EDITAL = "edital"`
  - `class StatusDocumento(StrEnum)`: `BAIXADO = "baixado"`, `INDISPONIVEL = "indisponivel"`, `ERRO = "erro"`
  - `url_matricula(uf: str, numero: str) -> str` e `url_edital(codigo: str) -> str`
  - `precisa_baixar(ultimo_status: StatusDocumento | None, ultima_tentativa: datetime | None, agora: datetime) -> bool` (regras da decisão 2)
  - `class DocumentoIndisponivel(Exception)` (404)
  - `baixar_pdf(cliente: httpx.Client, url: str, destino: Path) -> int` — devolve o tamanho em bytes; 404 → `DocumentoIndisponivel`; outro status ou corpo que não começa com `%PDF` → `ErroDownload` com `status_http`; mais de 30 MB → `ErroDownload("PDF maior que 30 MB")`; falha de rede → `ErroDownload` sem status

- [ ] **Step 1: Escrever os testes que falham**

```python
# test_documentos.py
def test_url_da_matricula_completa_com_zeros():
    assert url_matricula("RS", "10000001") == "https://venda-imoveis.caixa.gov.br/editais/matricula/RS/0000010000001.pdf"

def test_url_do_edital():
    assert url_edital("EL00000000CPAEX") == "https://venda-imoveis.caixa.gov.br/editais/EL00000000CPAEX.PDF"

@pytest.mark.parametrize(("status", "horas", "esperado"), [
    (None, None, True), (StatusDocumento.BAIXADO, 1000, False),
    (StatusDocumento.ERRO, 23, False), (StatusDocumento.ERRO, 24, True),
    (StatusDocumento.INDISPONIVEL, 24 * 7 - 1, False), (StatusDocumento.INDISPONIVEL, 24 * 7, True),
])
def test_precisa_baixar(status, horas, esperado):
    ultima = None if horas is None else AGORA - timedelta(hours=horas)
    assert precisa_baixar(status, ultima, AGORA) is esperado

# test_documentos_caixa.py
PDF = b"%PDF-1.4\n%fake\n"

def test_grava_pdf(tmp_path):
    destino = tmp_path / "m" / "1.pdf"
    assert baixar_pdf(_cliente(200, PDF), URL, destino) == len(PDF)
    assert destino.read_bytes() == PDF

def test_404_e_indisponivel(tmp_path):
    with pytest.raises(DocumentoIndisponivel):
        baixar_pdf(_cliente(404, b""), URL, tmp_path / "1.pdf")

def test_html_com_200_nao_grava(tmp_path):
    destino = tmp_path / "1.pdf"
    with pytest.raises(ErroDownload) as erro:
        baixar_pdf(_cliente(200, b"<html>erro</html>"), URL, destino)
    assert erro.value.status_http == 200 and not destino.exists()

def test_redirecionamento_guarda_status(tmp_path):
    with pytest.raises(ErroDownload) as erro:
        baixar_pdf(_cliente(302, b""), URL, tmp_path / "1.pdf")
    assert erro.value.status_http == 302
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_documentos.py tests/adapters/test_documentos_caixa.py -v` → FAIL
- [ ] **Step 3: Implementar** (o limite de 30 MB vale para o `Content-Length`, quando vier, e para o corpo lido)
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar backend/tests
git commit -m "feat: document URLs, retry rule and validated PDF download"
```

---

### Task 2: Matrículas dos imóveis que passam

**Files:**
- Create: `backend/migrations/versions/0005_documentos.py`, `backend/src/radar/servicos/documentos.py`
- Modify: `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}`, `backend/src/radar/core/funil.py`, `backend/src/radar/servicos/avaliacao.py`, `backend/src/radar/cli/main.py`
- Test: `backend/tests/servicos/test_documentos.py`, `backend/tests/core/test_funil.py`, `backend/tests/cli/test_documentos_cli.py`

**Interfaces:**
- Consumes: Task 1; `avaliar_ativos` (plano 3)
- Produces:
  - Tabela `documentos`: `id` PK; `numero` FK `imoveis.numero`, com índice; `tipo` String(10); `codigo` String(40) nula (edital); `url` Text; `status` String(15); `arquivo` String(255) nula; `tamanho` Integer nula; `tentado_em` timestamptz; `status_http` Integer nula; `erro` Text nula; `texto` Text nula; `dados` JSON nula (edital)
  - `gravar_documento(sessao, documento: RegistroDocumento) -> int` e `RegistroDocumento` (dataclass do `core/documentos.py`, com os mesmos campos da tabela menos o `id`)
  - `ultimos_documentos(sessao, tipo: TipoDocumento) -> dict[str, RegistroDocumento]` (o mais recente de cada imóvel; para edital, um por imóvel)
  - `status_matriculas(sessao) -> dict[str, StatusDocumento]` (o último status conclusivo de cada imóvel; `erro` só se nunca houve resposta conclusiva)
  - `@dataclass(frozen=True) class ResumoDocumentos`: `baixados: int`, `indisponiveis: int`, `erros: int`, `pendentes: int`, `parou_por_bloqueio: bool`
  - `baixar_matriculas_pendentes(fabrica, cliente: httpx.Client, dados_dir: Path, agora: datetime, limite: int = 20, pausa_s: float = 5.0, dormir: Callable[[float], None] = time.sleep) -> ResumoDocumentos` — pega quem passa na etapa 1 calculada **sem** a regra da matrícula, aplica `precisa_baixar`, baixa em ordem de caixa necessário, grava cada tentativa e dorme `pausa_s` entre downloads (não depois do último); 3xx para tudo
  - `aplicar_etapa1(..., status_matricula: Mapping[str, StatusDocumento] | None = None)`: `INDISPONIVEL` → `Achado(MATRICULA_INDISPONIVEL, ACHOU, Fonte.DOWNLOAD)`; `BAIXADO` → `PASSOU`; outro valor ou ausente → nenhum achado
  - `avaliar_ativos` e `avaliar_com_estado` passam `status_matriculas(sessao)`
  - Comando `matriculas [--limite 20]` → `"Matrículas: 8 baixadas, 1 indisponível, 0 com erro; 2 pendentes." (singular e plural concordam: "1 baixada", "3 indisponíveis", "1 pendente")` (e `"Parou: possível bloqueio anti-robô."`, com código 1, quando for o caso). Os dois aceitam `--dados-dir` (como o `coletar`); o PDF vai para `<dados-dir>/caixa/matriculas/<número>.pdf` e o banco guarda `caixa/matriculas/<número>.pdf`. `coletar` sem `--arquivo`, depois de `nova_versao` ou `sem_mudanca` e se já há configuração, chama o mesmo serviço (com `pausa_inicial=True`: espera `pausa_s` antes do primeiro pedido, porque a Caixa acabou de responder ao download do CSV; `radar matriculas` sozinho não espera) e imprime a mesma linha (um 3xx imprime "Parou: ..." mas não muda o código de saída da coleta). `coletar --arquivo` promete não acessar a rede: não baixa nada e só avisa para rodar `radar matriculas`. A regra `matricula_indisponivel` agora vale também para quem não foi visitado, então `radar configuracao` deixa de marcá-la como "só nos imóveis visitados".

- [ ] **Step 1: Escrever os testes que falham**

```python
def _cliente_por_url(respostas: dict[str, httpx.Response]):
    return criar_cliente(transport=httpx.MockTransport(lambda r: respostas[str(r.url)]))

def test_baixa_so_quem_passa_com_pausa_entre_downloads(fabrica, tmp_path):
    fora = LINHA_OK.replace("1000000000001", "1000000000002").replace("PORTO ALEGRE", "CANOAS")
    outro = LINHA_OK.replace("1000000000001", "1000000000003")
    _preparar(fabrica, tmp_path, [LINHA_OK, fora, outro])
    pausas: list[float] = []
    cliente = _cliente_por_url({url_matricula("RS", n): httpx.Response(200, content=PDF)
                                for n in ("1000000000001", "1000000000003")})
    r = baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=pausas.append)
    assert (r.baixados, r.pendentes, r.parou_por_bloqueio) == (2, 0, False)
    assert pausas == [5.0]
    assert (tmp_path / "caixa" / "matriculas" / "1000000000001.pdf").exists()

def test_302_para_a_leva(fabrica, tmp_path):
    outro = LINHA_OK.replace("1000000000001", "1000000000003")
    _preparar(fabrica, tmp_path, [LINHA_OK, outro])
    cliente = criar_cliente(transport=httpx.MockTransport(lambda r: httpx.Response(302, headers={"Location": "/x"})))
    r = baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda s: None)
    assert r.parou_por_bloqueio and r.baixados == 0 and r.pendentes == 2

def test_404_vira_indisponivel_e_tira_no_conservador(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente = criar_cliente(transport=httpx.MockTransport(lambda r: httpx.Response(404)))
    assert baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda s: None).indisponiveis == 1
    with fabrica() as s:
        [r] = avaliar_ativos(s, ler_configuracao(s)).resultados
    assert Regra.MATRICULA_INDISPONIVEL in r.motivos

def test_baixada_nao_baixa_de_novo(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente = _cliente_por_url({url_matricula("RS", "1000000000001"): httpx.Response(200, content=PDF)})
    baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA, dormir=lambda s: None)
    r = baixar_matriculas_pendentes(fabrica, cliente, tmp_path, AGORA + timedelta(days=30), dormir=lambda s: None)
    assert r.baixados == 0
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/servicos/test_documentos.py -v` → FAIL
- [ ] **Step 3: Implementar (migração `0005`, revisada)**
- [ ] **Step 4: Rodar tudo e ver passar; commit**

```bash
git add backend/migrations backend/src/radar backend/tests
git commit -m "feat: download registry PDFs for stage 1 passers; unavailable registry rule"
```

---

### Task 3: Leitura do edital (core), escrita a partir de um edital real

**Files:**
- Create: `backend/src/radar/core/edital.py`, `backend/src/radar/adapters/pdf_texto.py`, `backend/tests/editais.py`
- Modify: `backend/src/radar/core/achados.py`, `backend/pyproject.toml` (via `uv add pypdf tzdata`)
- Test: `backend/tests/core/test_edital.py`, `backend/tests/adapters/test_pdf_texto.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class DadosEdital`: `data_1o_leilao: datetime | None`, `data_2o_leilao: datetime | None`, `site_leilao: str | None`, `leiloeiro: str | None`
  - `ler_edital(texto: str) -> DadosEdital` (datas com `ZoneInfo("America/Sao_Paulo")`)
  - `leilao_encerrado(dados: DadosEdital, agora: datetime) -> bool` — só com as duas datas presentes e já passadas
  - `Informativo.LEILAO_ENCERRADO = "leilão encerrado, aguardando atualização da Caixa"`
  - `class PdfIlegivel(Exception)`; `extrair_texto_pdf(caminho: Path) -> str` — junta o texto de todas as páginas; arquivo que não abre, erro do `pypdf` ou texto vazio → `PdfIlegivel` com o motivo

- [ ] **Step 1: Estudar um edital real**

Usamos **um** edital real de Leilão SFI que o controlador baixou uma vez (ele fica em `dados/caixa/editais/`, fora do git; nenhum download novo nesta tarefa). O texto foi extraído com `pypdf` num script fora do repositório. O que se viu:

- o mesmo dado aparece em três lugares: um resumo no começo (o número do leilão com o ordinal, um rótulo de data e horário, a data por extenso "dd de mês de aaaa" e o horário `HH:MMh`), uma seção numerada no começo do corpo (um item para cada leilão, data dd/mm/aaaa e horário `HH:MMh`) e uma frase no fim do corpo que repete as duas datas, com a do 2º leilão na linha de baixo do rótulo;
- o ordinal vem como `º` e às vezes como `°` (sinal de grau); os rótulos vêm em maiúsculas ou não, com acento;
- o site vem depois de rótulos sobre o local da sessão e sobre o site do leiloeiro, escrito como `www.…` (sem `https://`); o e-mail do leiloeiro usa o mesmo domínio, o site do banco aparece com outros rótulos, e há frases que citam o site do leiloeiro sem endereço (às vezes com um número de item);
- o nome do leiloeiro vem depois de um rótulo "leiloeiro oficial" com dois-pontos, até o fim da linha; as mesmas palavras sem dois-pontos aparecem no meio de frases;
- uma data de homologação aparece perto da menção aos dois leilões, sem horário; a tabela de imóveis do anexo repete o número do leilão como cabeçalho de coluna de valor.

`tests/editais.py` traz, escritos **à mão** com essa estrutura, `EDITAL_COMPLETO` (as duas datas, site `https://leiloeiro-exemplo.com.br` e `LEILOEIRO EXEMPLO`) e `EDITAL_SO_2O_LEILAO`. Não copie trechos do edital real para o repositório.

**Regras do parser (`ler_edital`):** um campo só é preenchido quando todas as passagens que o trazem concordam; se discordam, fica `None`. Data sem horário fica `None` (meia-noite faria o radar dar o leilão por encerrado antes de ele acontecer). Datas e horas inválidas ficam `None`. O site fica como o edital escreve, sem completar `https://` (para comparar as passagens, ignora esquema, `www.` e `/` final). O nome do leiloeiro só vale depois do rótulo com dois-pontos e só com letras, espaços e `.'-`.

- [ ] **Step 2: Escrever os testes que falham**

```python
SP = ZoneInfo("America/Sao_Paulo")

def test_le_edital_completo():
    d = ler_edital(EDITAL_COMPLETO)
    assert d == DadosEdital(datetime(2027, 1, 15, 10, 0, tzinfo=SP), datetime(2027, 1, 29, 10, 0, tzinfo=SP),
                            "https://leiloeiro-exemplo.com.br", "LEILOEIRO EXEMPLO")

def test_campo_ausente_fica_none():
    d = ler_edital(EDITAL_SO_2O_LEILAO)
    assert d.data_1o_leilao is None and d.data_2o_leilao is not None

def test_leilao_encerrado():
    d = ler_edital(EDITAL_COMPLETO)
    assert leilao_encerrado(d, datetime(2027, 2, 1, tzinfo=SP))
    assert not leilao_encerrado(d, datetime(2027, 1, 20, tzinfo=SP))
    assert not leilao_encerrado(ler_edital(EDITAL_SO_2O_LEILAO), datetime(2030, 1, 1, tzinfo=SP))

def test_texto_sem_nada_reconhecivel():
    assert ler_edital("Documento qualquer.") == DadosEdital(None, None, None, None)

# test_pdf_texto.py
def test_extrai_texto(tmp_path):
    caminho = tmp_path / "e.pdf"; caminho.write_bytes(PDF_COM_TEXTO)
    assert "1º LEILÃO" in extrair_texto_pdf(caminho)

def test_pdf_corrompido(tmp_path):
    caminho = tmp_path / "e.pdf"; caminho.write_bytes(b"%PDF-1.4 lixo")
    with pytest.raises(PdfIlegivel):
        extrair_texto_pdf(caminho)
```

`PDF_COM_TEXTO` é um PDF mínimo (uma página, uma fonte padrão Helvetica, um texto `"1º LEILÃO: 15/01/2027"` com a codificação WinAnsi) montado em bytes por `montar_pdf` em `tests/editais.py`, que calcula os offsets da tabela xref; `PDF_SEM_TEXTO` é a mesma página sem texto. O `pypdf` em modo estrito abre os dois sem aviso.

Além dos testes acima: formatos de data e hora (`10h30`, `9h`, `14:00 horas`, mês por extenso, data na linha de baixo do rótulo), data duvidosa (sem horário, inválida, duas datas diferentes) fica `None`, site escrito de jeitos diferentes, sites diferentes, e-mail e número de item que não são site, leiloeiro sem dois-pontos ou com nome estranho, o valor de `Informativo.LEILAO_ENCERRADO`, `leilao_encerrado` com só a data do 1º leilão (falso), e no `test_pdf_texto.py` o arquivo ausente e o PDF sem texto (`PdfIlegivel`) e o PDF corrompido sem nenhum aviso do `pypdf` no log (o adapter sobe o logger `pypdf` para `ERROR`; o motivo vai na exceção).

- [ ] **Step 3: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_edital.py tests/adapters/test_pdf_texto.py -v` → FAIL
- [ ] **Step 4: Implementar `ler_edital` com os padrões vistos no Step 1, e `extrair_texto_pdf`**
- [ ] **Step 5: Rodar e ver passar; commit**

```bash
git add backend/src/radar backend/tests backend/pyproject.toml backend/uv.lock
git commit -m "feat: auction notice text extraction and date/site parser"
```

---

### Task 4: Edital depois da visita, e dados na avaliação

**Files:**
- Modify: `backend/src/radar/servicos/{documentos.py, avaliacao.py}`, `backend/src/radar/api/app.py`, `backend/src/radar/cli/main.py`, `backend/README.md`, `AGENTS.md`
- Test: `backend/tests/servicos/test_documentos.py`, `backend/tests/api/test_app.py`, `backend/tests/cli/test_documentos_cli.py`

**Interfaces:**
- Consumes: Tasks 1 a 3; `registrar_visita` (plano 5)
- Produces:
  - `baixar_edital(fabrica, cliente: httpx.Client, dados_dir: Path, numero: str, codigo: str, agora: datetime) -> StatusDocumento` — se a última tentativa do número foi para o mesmo código e não precisa de nova tentativa (`baixado`; ou erro/indisponível recente, pela mesma regra das matrículas), não faz pedido e devolve o status que já existe; se outro imóvel já baixou o mesmo código (e o arquivo ainda está na pasta), reaproveita: sem pedido, grava para este imóvel uma linha `baixado` com o mesmo arquivo, tamanho, texto e dados; se algum pedido de edital recebeu 3xx nas últimas 24 h, não pede nada e grava uma linha `erro` com `status_http` vazio e a mensagem "pausado: possível bloqueio anti-robô…" (volta depois de 24 h, como todo erro); senão baixa, extrai o texto, roda `ler_edital` e grava `texto` e `dados`. `PdfIlegivel` → `ERRO` com a mensagem. Antes de montar a URL, valida o código (só letras e dígitos, de 1 a 40 caracteres); código inválido não gera pedido e grava `ERRO` com a explicação. Nunca levanta: erro de download ou de PDF vira linha `erro`.
  - `POST /visitas`: só quando a visita foi guardada como `ok` (página de detalhe) e a leitura tem `codigo_edital`, agenda `baixar_edital` em `BackgroundTasks`; a tarefa abre o próprio cliente (`with criar_cliente() as cliente`) e registra no log qualquer falha inesperada. A resposta não espera o download. `criar_app(fabrica, token, dados_dir)` recebe a pasta de dados: a variável opcional `RADAR_DADOS_DIR` (padrão: a pasta `dados/` da CLI; `/dados` no `compose.yaml`) a define.
  - `ImovelAvaliado` ganha `status_matricula: StatusDocumento | None` e `edital: DadosEdital | None`; `leilao_encerrado` entra em `resultado.informativos` quando for o caso. `edital` e o informativo seguem a regra do item 5 das Decisões (modalidade de leilão e código da última visita `ok`); `dados_dos_editais` devolve os dados por imóvel e por código, e `codigos_de_edital_visitados` traz o código da última visita `ok`. A tabela do `funil` rotula esse informativo como `encerrado?`; há um rótulo para cada `Informativo` (mapa `ROTULO_INFORMATIVO`, com teste).
  - Comando `documentos NUMERO`: matrícula (status, arquivo, data da tentativa, lembrete do cartório) e edital (código, status, datas do 1º e 2º leilão, site e leiloeiro, com "não encontrado no edital" no que for `None`). O lembrete do cartório também aparece no resumo do `matriculas`. O rodapé `NAO_VERIFICADO` separa as duas checagens: a matrícula em PDF é baixada de quem passa na etapa 1 (404 = indisponível); gravame, condomínio/tributos e o link da matrícula na página só valem nos imóveis visitados.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_edital_baixado_uma_vez(fabrica, tmp_path, monkeypatch):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    pedidos: list[str] = []
    def responder(r): pedidos.append(str(r.url)); return httpx.Response(200, content=PDF_COM_TEXTO)
    cliente = criar_cliente(transport=httpx.MockTransport(responder))
    for _ in range(2):
        assert baixar_edital(fabrica, cliente, tmp_path, "1000000000001", "EL00000000CPAEX", AGORA) == StatusDocumento.BAIXADO
    assert pedidos == [url_edital("EL00000000CPAEX")]

def test_edital_corrompido_vira_erro(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    cliente = criar_cliente(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"%PDF-1.4 lixo")))
    assert baixar_edital(fabrica, cliente, tmp_path, "1000000000001", "EL1", AGORA) == StatusDocumento.ERRO

def test_post_visita_com_codigo_agenda_o_edital(fabrica, tmp_path, monkeypatch):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    chamadas: list[tuple[str, str]] = []
    monkeypatch.setattr("radar.api.app.baixar_edital", lambda f, c, d, n, cod, a: chamadas.append((n, cod)))
    _cliente(fabrica).post("/visitas", headers=AUTH, json={**VISITA_JSON, "links": LINKS_SFI_JSON})
    assert chamadas == [("1000000000001", "EL00000000CPAEX")]
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/servicos/test_documentos.py tests/api -v` → FAIL
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar tudo e ver passar**

Run: `uv run python -m pytest && uv run ruff check . && uv run ruff format --check . && uv run python -m mypy src tests` → tudo passa.

- [ ] **Step 5: Verificação real**

1. `uv run python -m radar matriculas` → baixa as matrículas de quem passa (até 20), com 5 s entre elas.
2. Abra um dos PDFs em `dados/caixa/matriculas/` e confira que é a matrícula do imóvel certo.
3. `uv run python -m radar documentos <número de Leilão SFI já visitado>` → datas, site e leiloeiro, ou "não encontrado no edital".

- [ ] **Step 6: Documentar e commitar**

`backend/README.md`: `matriculas`, `documentos`, onde ficam os PDFs, e o lembrete do cartório. `AGENTS.md`: os comandos novos e, em "Armadilhas", que o `zoneinfo` no Windows precisa do pacote `tzdata`.
```bash
git add backend/src/radar backend/tests backend/README.md AGENTS.md
git commit -m "feat: auction notice download after visits; registry and notice data in evaluations"
```

---

## Fora deste plano

- Mostrar o PDF da matrícula e as datas na página do Radar: plano 7.
- OCR da matrícula, data da certidão e ônus lidos por IA: plano 9.
