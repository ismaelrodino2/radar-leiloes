# Plano 7: página do Radar — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Uma página dentro da extensão (`radar.html`) com três telas. A lista mostra os imóveis por estado. O detalhe mostra o caixa decomposto, red flags, histórico, fotos, datas do leilão, matrícula, pendências e anotações. As configurações mexem em preferências, perfil, switches e custos, com um contador ao vivo. Também dá para acompanhar imóveis, anotar valor de mercado (o desconto real é recalculado) e anotar verificações com data.

**Architecture:** O servidor ganha anotações, "acompanhar" e valor de mercado no banco, e as regras novas no `core`: desconto real, ocupação vinda da anotação, pendências e motivos de interesse. A API ganha rotas de leitura (`/imoveis`, `/imoveis/{n}`, `/documentos/...`) e de escrita (`/configuracao`, anotações etc.). Ela só monta respostas a partir do `servicos/avaliacao.py`. A página é React com Tailwind e shadcn/ui, testada com Vitest e Testing Library, e conversa com a API pelo mesmo cliente com token do plano 5.

**Tech Stack:** o dos planos anteriores mais Tailwind CSS v4, shadcn/ui, `@testing-library/react`, `jsdom`.

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seções 8.2 "Desconto", 8.3 "Imóvel ocupado", 8.5 "Verificado nunca é perfeito", 10 "Página do Radar" e "Anotações e acompanhamento"). PRD: o cenário "e se eu tivesse R$ 30 mil?" (E02). **Depende dos planos 3, 5 e 6.**

## Decisões deste plano (o usuário confirma ao revisar)

1. **Design system: shadcn/ui no tema neutro padrão**, sem identidade visual própria por enquanto (spec, seção 17: o layout é decidido aqui). Vermelho é reservado para red flag, alerta e "cabe só pela folga".
2. **Navegação por hash** (`#/`, `#/imovel/<número>`, `#/configuracoes`) com um hook próprio, sem biblioteca de rotas.
3. **Contador ao vivo e cenários "e se":** `POST /configuracao/simular` recebe uma configuração, devolve quantos passam e não grava nada. A tela chama essa rota 300 ms depois da última mudança. Só o botão "Salvar" grava.
4. **Ocupação na anotação:** cada anotação pode marcar "ocupado" ou "desocupado". A mais recente que marcou algo vale para a regra `ocupado` (fonte "anotação sua").
5. **O PDF da matrícula abre pela API com o token** (`fetch` → `blob` → nova aba com URL de objeto), porque uma aba comum não consegue mandar o cabeçalho do token.
6. **O botão "enviar por e-mail" fica para o plano 8**, junto com o envio.

## Global Constraints

- Tudo dos planos anteriores continua valendo.
- A anotação aparece **ao lado** do dado da fonte, nunca no lugar dele. O valor de mercado anotado não muda `desconto` (da Caixa); ele gera um `desconto_real` à parte.
- `desconto_real = (1 − preço / valor_mercado) × 100`, com 2 casas e `ROUND_HALF_UP`; só existe com valor de mercado maior que zero.
- Todo texto de desconto sobre a avaliação leva "desconto sobre a avaliação do banco; confira o valor de mercado".
- Parcelas que vêm de parâmetro do usuário (ITBI, registro, comissão, manutenção) mostram o selo "parâmetro seu". A reserva de 10% mostra "regra conservadora".
- Leilão SFI: o preço é rotulado "lance mínimo", com o aviso de que o lance final pode ser maior.
- "Verificado pelo radar" nunca é chamado de "perfeito". O detalhe lista sempre o que continua com o usuário: ocupação (a menos que uma anotação diga "desocupado"), matrícula atualizada no cartório e valor de mercado (a menos que tenha sido anotado).
- Aviso permanente no rodapé de todas as telas: "Estudo e triagem, não assessoria jurídica nem financeira."
- A página nunca calcula regra de negócio: ela mostra o que a API devolve. Números de dinheiro chegam como texto e são só formatados (`Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" })`).
- Anotação: texto de 1 a 2.000 caracteres; data no formato ISO (`2026-12-12`), não futura.
- Dinheiro digitado na página (caixa, preços, manutenção e valor de mercado) só do jeito brasileiro: dígitos, ponto opcional de milhar em grupos de 3 e vírgula opcional com 1 ou 2 centavos (`30000`, `30.000`, `30.000,50`, `30000,5`). O resto (`2.5`, `30.00`, `1,234.56`) é recusado na própria página com "use vírgula para os centavos, ex.: 30.000,00"; para a API vai o valor canônico (`"30000.50"`) e ao lado do campo aparece "R$ 30.000,00". O leitor fica em `extension/src/radar/dinheiro.ts`. A API, por sua vez, recusa dinheiro com mais de 2 casas olhando o valor cru (`"250.000"` → `422`, nunca 250). Percentuais e área seguem com ponto na parte decimal.

## Review Focus

1. **Valor de mercado zero, negativo ou apagado:** zero e negativo → `422`; apagar (`null`) remove o desconto real e devolve a pendência "valor de mercado". Teste na Tarefa 1.
2. **Duas anotações de ocupação que se contradizem** ("ocupado" em 10/12 e "desocupado" em 12/12): vale a de data mais recente; com a mesma data, a criada por último. Teste na Tarefa 1.
3. **Configuração inválida enviada pela tela** (preço mínimo maior que o máximo, 120% financiado): `422` com o campo nomeado, e a tela mostra a mensagem ao lado do campo. Testes nas Tarefas 3 e 4.
4. **API fora do ar ou token errado ao abrir a página:** uma tela de erro com o que fazer (subir a API ou conferir o token nas opções), em vez de uma página em branco. Teste na Tarefa 4.
5. **Imóvel que saiu da lista aberto pelo detalhe** (link antigo, imóvel acompanhado): o detalhe abre com o estado "saiu da lista", o histórico e as anotações, sem erro. Teste na Tarefa 2.

---

## Estrutura de arquivos

```
backend/
  migrations/versions/0006_anotacoes.py
  src/radar/
    core/anotacoes.py                 # Ocupacao, Anotacao, achado_ocupacao, desconto_real
    core/pendencias.py                # pendencias, motivos_de_interesse
    core/estado.py                    # (muda) decidir_estado(..., achados_extra=())
    adapters/banco/{modelos.py, repositorio.py}   # (muda) anotações, acompanhado, valor de mercado
    servicos/avaliacao.py             # (muda) DetalheImovel, detalhar_imovel; anotações na avaliação
    api/{app.py, esquemas.py}         # (muda) rotas novas
  tests/core/{test_anotacoes.py, test_pendencias.py}
  tests/api/{test_imoveis.py, test_configuracao_api.py}
extension/
  radar.html
  components.json                     # shadcn
  src/abas.ts                         # chrome.tabs/runtime embrulhados (abrir aba, página do Radar, opções)
  src/api.ts                          # (muda) ErroApi(mensagem, status?, campos) e criarChamador
  src/radar/{main.tsx, iniciar.tsx, App.tsx, rotas.ts, api.ts (cliente tipado), formato.ts, dinheiro.ts, componentes.tsx, index.css}
  src/radar/telas/{Lista.tsx, Detalhe.tsx, Configuracoes.tsx, Erro.tsx}
  src/components/ui/                  # gerados pelo shadcn
  tests/radar/{formato.test.ts, dinheiro.test.ts, rotas.test.ts, api.test.ts, Lista.test.tsx, Detalhe.test.tsx, Configuracoes.test.tsx, App.test.tsx, iniciar.test.tsx}
  tests/radar/{setup.ts, dados.ts, apiFalsa.ts}   # matchers do jest-dom, dados fictícios, API falsa
  tests/{abas.test.ts, Popup.test.tsx}
```

---

### Task 1: Anotações, acompanhamento e valor de mercado (core e banco)

**Files:**
- Create: `backend/migrations/versions/0006_anotacoes.py`, `backend/src/radar/core/{anotacoes.py, pendencias.py}`
- Modify: `backend/src/radar/core/estado.py`, `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}`
- Test: `backend/tests/core/{test_anotacoes.py, test_pendencias.py, test_estado.py}`, `backend/tests/adapters/banco/test_anotacoes_banco.py`

**Interfaces:**
- Consumes: `Achado`, `Regra`, `Fonte`, `decidir_estado` (planos 3 e 5)
- Produces:
  - `class Ocupacao(StrEnum)`: `OCUPADO = "ocupado"`, `DESOCUPADO = "desocupado"`
  - `@dataclass(frozen=True) class Anotacao`: `id: int`, `data: date`, `texto: str`, `ocupacao: Ocupacao | None`, `criada_em: datetime`
  - `achado_ocupacao(anotacoes: Sequence[Anotacao]) -> Achado | None` — a mais recente com `ocupacao` (por `data`, depois `criada_em`): ocupado → `ACHOU`, desocupado → `PASSOU`, com fonte `ANOTACAO` e nota `"anotação de 12/12/2026"`
  - `desconto_real(preco: Decimal, valor_mercado: Decimal | None) -> Decimal | None`
  - `pendencias(ocupacao: Achado | None, valor_mercado: Decimal | None) -> tuple[str, ...]` — sempre `"matrícula atualizada no cartório"`; `"ocupação: confira"` se o achado de ocupação não for "passou" (o detalhe passa o achado **combinado** de fontes e anotações: "desocupado" anotado não tira a pendência se uma fonte diz ocupado); `"valor de mercado"` se não houver valor anotado
  - `motivos_de_interesse(resultado: ResultadoEtapa1) -> tuple[str, ...]` — ex.: `"cabe no seu caixa com sobra de R$ 700,00"` (com `so_pela_folga`, `"cabe só pela folga do perfil (faltam R$ 500,00 do seu caixa)"`, sem sinal de menos), `"desconto de 20,00% sobre a avaliação do banco; confira o valor de mercado"`, `"aceita financiamento"` (texto pronto; formatação brasileira feita no `core` com uma função própria, sem `locale`)
  - `decidir_estado(..., achados_extra: Sequence[Achado] = ())` — um extra com regra ligada e `ACHOU` dá `RED_FLAG` mesmo sem visita
  - Tabela `anotacoes`: `id` PK, `numero` FK com índice, `data` Date, `texto` Text, `ocupacao` String(12) nula, `criada_em` timestamptz. `imoveis` ganha `acompanhado` Boolean (padrão `false`), `valor_mercado` Numeric nula e `valor_mercado_em` timestamptz nula
  - Repositório: `anotacoes_do_imovel(sessao, numero) -> list[Anotacao]`, `anotacoes_de_todos(sessao) -> dict[str, list[Anotacao]]`, `criar_anotacao(sessao, numero, data, texto, ocupacao, agora) -> Anotacao`, `marcar_acompanhado(sessao, numero, acompanhado: bool) -> None`, `gravar_valor_mercado(sessao, numero, valor: Decimal | None, agora) -> None`, `pedir_reverificacao(sessao, numero, agora) -> None`. Número desconhecido → `ImovelDesconhecido`, que já existia em `servicos/verificacao.py` (plano 5) e foi movida para o repositório; `servicos/verificacao.py` a reexporta, então os imports antigos e o `except` da API continuam valendo.

- [ ] **Step 1: Escrever os testes que falham**

```python
# test_anotacoes.py
def _anot(dia, ocupacao, criada=T1, i=1):
    return Anotacao(i, date(2026, 12, dia), "x", ocupacao, criada)

def test_vale_a_anotacao_mais_recente():
    a = achado_ocupacao([_anot(10, Ocupacao.OCUPADO), _anot(12, Ocupacao.DESOCUPADO), _anot(11, None)])
    assert a == Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.ANOTACAO, "anotação de 12/12/2026")

def test_mesma_data_vale_a_criada_por_ultimo():
    a = achado_ocupacao([_anot(12, Ocupacao.DESOCUPADO, T1, 1), _anot(12, Ocupacao.OCUPADO, T1 + HORA, 2)])
    assert a.resultado == ResultadoRegra.ACHOU

def test_desconto_real():
    assert desconto_real(Decimal("150000"), Decimal("200000")) == Decimal("25.00")
    assert desconto_real(Decimal("150000"), None) is None

# test_pendencias.py
def test_pendencias_somem_com_anotacao():
    assert pendencias(None, None) == ("matrícula atualizada no cartório", "ocupação: confira", "valor de mercado")
    desocupado = Achado(Regra.OCUPADO, ResultadoRegra.PASSOU, Fonte.ANOTACAO)
    assert pendencias(desocupado, Decimal("1")) == ("matrícula atualizada no cartório",)

# test_estado.py (acrescentar)
def test_anotacao_ocupado_tira_mesmo_sem_visita():
    passou = aplicar_etapa1([imovel()], preferencias(), custos(), regras())[0]
    ocupado = Achado(Regra.OCUPADO, ResultadoRegra.ACHOU, Fonte.ANOTACAO)
    assert decidir_estado(passou, False, None, regras(), achados_extra=[ocupado]) == EstadoImovel.RED_FLAG

# test_anotacoes_banco.py
def test_anotacao_e_valor_de_mercado(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    with fabrica.begin() as s:
        criar_anotacao(s, "1000000000001", date(2026, 12, 12), "liguei, está desocupado", Ocupacao.DESOCUPADO, T1)
        gravar_valor_mercado(s, "1000000000001", Decimal("200000"), T1)
        marcar_acompanhado(s, "1000000000001", True)
    with fabrica() as s:
        [a] = anotacoes_do_imovel(s, "1000000000001")
        assert a.ocupacao == Ocupacao.DESOCUPADO

def test_numero_desconhecido(fabrica):
    with pytest.raises(ImovelDesconhecido), fabrica.begin() as s:
        marcar_acompanhado(s, "999", True)
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core tests/adapters/banco -v` → FAIL
- [ ] **Step 3: Implementar (migração `0006`, revisada)**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/migrations backend/src/radar backend/tests
git commit -m "feat: notes with occupancy, watched properties, market value and pending checks"
```

---

### Task 2: Rotas de leitura da API

**Files:**
- Modify: `backend/src/radar/servicos/{avaliacao.py, documentos.py}`, `backend/src/radar/adapters/banco/repositorio.py`, `backend/src/radar/api/{app.py, esquemas.py}`
- Create: `backend/src/radar/api/montagem.py` (monta as respostas; `ORDEM_DOS_ESTADOS`)
- Test: `backend/tests/api/test_imoveis.py`, `backend/tests/servicos/test_avaliacao.py`

**Interfaces:**
- Consumes: `avaliar_com_estado` (planos 5 e 6), Task 1
- Produces:
  - `avaliar_com_estado` passa a usar as anotações (`achado_ocupacao` entra em `achados_extra`) e acrescenta a `ImovelAvaliado`: `acompanhado: bool`, `valor_mercado: Decimal | None`, `desconto_real: Decimal | None`, `achado_ocupacao: Achado | None` e `codigo_edital: str | None` (código do edital vigente)
  - `@dataclass(frozen=True) class DetalheImovel`: `avaliado: ImovelAvaliado`, `historico: list[RegistroHistorico]`, `anotacoes: list[Anotacao]`, `pendencias: tuple[str, ...]`, `motivos_de_interesse: tuple[str, ...]`, `achados: dict[Regra, Achado]` (combinados), `fotos: tuple[str, ...]`, `codigo_edital: str | None`
  - `detalhar_imovel(sessao, configuracao, numero: str, agora: datetime) -> DetalheImovel | None`
  - `GET /imoveis?estado=<EstadoImovel>&cidade=<texto>&acompanhados=<bool>` → lista; cada item: `numero`, `cidade`, `bairro`, `modalidade`, `preco`, `rotulo_preco` (`"lance mínimo"` ou `"preço"`), `caixa_necessario`, `sobra`, `so_pela_folga`, `desconto`, `desconto_real`, `estado`, `motivos`, `alertas`, `red_flags`, `informativos`, `acompanhado`, `verificacao_antiga`, `dados_mudaram`, `link`; dinheiro e percentuais em texto com 2 casas; `alertas` (regras **desligadas** que acharam problema, como texto) e `red_flags` (regras **ligadas** que acharam problema, `{regra, fonte, nota}`) combinam etapa 1, visita e a anotação de ocupação pelos métodos `ImovelAvaliado.alertas(ligadas)` e `ImovelAvaliado.red_flags(ligadas)` (o mais grave vence: anotação "desocupado" nunca apaga o "ocupado" de uma fonte); o CLI (`radar funil`: alertas e "red flag: regra" no Estado) e o MCP (`alertas` e `red_flags`) usam os mesmos métodos; ordenado pela constante `ORDEM_DOS_ESTADOS` (verificado, cabe, não verificado, red flag, fora do funil, saiu da lista) e depois por caixa necessário
  - `GET /imoveis/{numero}` → o item acima mais `caixa` (lista de `{parcela, valor, origem}` com `origem` em `"CSV + preferência"` (a entrada: preço do CSV com o seu percentual financiado), `"parâmetro seu"` ou `"regra conservadora"`), `historico`, `achados` (`{regra, resultado, fonte, nota, ligada}`), `pendencias`, `motivos_de_interesse`, `fotos`, `edital` (`{codigo, data_1o_leilao, data_2o_leilao, site, leiloeiro, url_caixa}`, datas em ISO ou `null`, `site` exatamente como guardado, sem acrescentar `https://`, `url_caixa` = `url_edital(codigo)` do PDF no site da Caixa, ou `null` sem código; `null` fora de leilão ou sem edital do leilão atual), `matricula` (`{status, url_caixa, disponivel_local}`), `anotacoes`, `valor_mercado`, `pode_verificar` (a fila visitaria o imóvel: ativo, passa na etapa 1 e tem página na Caixa; mesma função `pode_entrar_na_fila` de `core/fila.py` que a fila usa); número desconhecido → `404`
  - `GET /documentos/{numero}/matricula` → o PDF local (`application/pdf`); só o caminho guardado para esse número, resolvido dentro de `dados_dir` (caminho que foge da pasta → `404`); sem arquivo → `404`
  - Sem configuração no banco, as rotas de imóveis devolvem `409 {"detail": "rode `radar configurar` primeiro"}`

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_lista_filtra_por_estado(fabrica, tmp_path):
    fora = LINHA_OK.replace("1000000000001", "1000000000002").replace("PORTO ALEGRE", "CANOAS")
    _preparar(fabrica, tmp_path, [LINHA_OK, fora])
    r = _cliente(fabrica).get("/imoveis", params={"estado": "cabe_no_caixa"}, headers=AUTH)
    assert [i["numero"] for i in r.json()] == ["1000000000001"]

def test_detalhe_tem_caixa_decomposto_e_pendencias(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    d = _cliente(fabrica).get("/imoveis/1000000000001", headers=AUTH).json()
    assert {"parcela": "Reserva para dívidas", "valor": "18750.00", "origem": "regra conservadora"} in d["caixa"]
    assert any(p["origem"] == "parâmetro seu" for p in d["caixa"])
    assert "ocupação: confira" in d["pendencias"]

def test_detalhe_de_quem_saiu_da_lista(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    _coletar_arquivo(fabrica, tmp_path, [LINHA_OK.replace("1000000000001", "1000000000003")], AGORA + HORA)
    d = _cliente(fabrica).get("/imoveis/1000000000001", headers=AUTH).json()
    assert d["estado"] == "saiu_da_lista" and [h["evento"] for h in d["historico"]] == ["entrou", "saiu"]

def test_matricula_local(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    assert _cliente(fabrica).get("/documentos/1000000000001/matricula", headers=AUTH).status_code == 404
```

`criar_app(fabrica, token, dados_dir)` já recebe `dados_dir` desde o plano 6; nenhuma mudança de assinatura.

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/api -v` → FAIL
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar backend/tests
git commit -m "feat(api): property list, property detail and local registry PDF routes"
```

---

### Task 3: Rotas de escrita da API

**Files:**
- Modify: `backend/src/radar/api/{app.py, esquemas.py}`, `backend/src/radar/servicos/avaliacao.py`
- Test: `backend/tests/api/test_configuracao_api.py`, `backend/tests/api/test_imoveis.py`

**Interfaces:**
- Consumes: `ler_configuracao`, `gravar_configuracao`, `aplicar_perfil` (plano 3); repositório da Task 1
- Produces:
  - `GET /configuracao` → `{preferencias, custos, regras: {perfil, alterado, ligadas, folga_caixa_percentual, area_minima_m2}}`
  - `PUT /configuracao` (mesmo formato) → grava; validação com as mesmas regras do TOML (reaproveite os modelos Pydantic de `adapters/configuracao.py`, movendo-os para um lugar comum se preciso); erro → `422` com `detail` listando `campo` e `mensagem`
  - `POST /configuracao/perfil {"perfil": "agressivo"}` → aplica e devolve a configuração
  - `POST /configuracao/simular` (mesmo formato do PUT) → `{"passam": int, "total": int}`, sem gravar
  - `POST /imoveis/{n}/acompanhar {"acompanhado": bool}`; `PUT /imoveis/{n}/valor-mercado {"valor": "200000.00" | null}` (`valor` > 0); `POST /imoveis/{n}/anotacoes {"data", "texto", "ocupacao"}`; `POST /imoveis/{n}/reverificar` — todas devolvem o detalhe atualizado; número desconhecido → `404`
  - Implementação: os modelos Pydantic de `adapters/configuracao.py` viraram públicos (`ModeloPreferencias`, `ModeloCustos`) e a API os reaproveita; o TOML segue igual. Números saem como texto com 2 casas. `PUT /configuracao` e `simular` não exigem configuração salva (o corpo traz tudo; o PUT cria); `perfil` e as rotas de imóvel dão `409` sem configuração. `simular` conta, entre os imóveis ativos, quantos passam na etapa 1.
  - **Formato do `422` em todas as rotas:** `detail` é uma lista de `{campo, mensagem}`; `campo` é o caminho com pontos sem `body`/`query` (`preferencias.percentual_financiado`, `texto`, `valor`; erro do objeto inteiro, como faixa de preço invertida, nomeia a tabela: `preferencias`). A `mensagem` sai em português (`MENSAGENS_DE_VALIDACAO` em `api/app.py`, pelo tipo do erro do Pydantic: "campo obrigatório", "deve ser no máximo 100", "número inválido"...); JSON malformado dá `{"campo": "corpo", "mensagem": "JSON inválido"}`; dinheiro com mais de 2 casas (`"250.000"`, mesmo como texto) dá "use no máximo 2 casas decimais (centavos)".
  - Anotação: texto aparado, 1 a 2.000 caracteres (só espaços é `422`); data ISO que não seja futura no dia local de São Paulo; `ocupacao` nula, `ocupado` ou `desocupado`. Valor de mercado: maior que zero, até 14 dígitos e 2 casas, ou `null` para apagar.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_simular_nao_grava(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    cfg = c.get("/configuracao", headers=AUTH).json()
    cfg["preferencias"]["caixa_disponivel"] = "1000"
    assert c.post("/configuracao/simular", json=cfg, headers=AUTH).json() == {"passam": 0, "total": 1}
    assert c.get("/configuracao", headers=AUTH).json()["preferencias"]["caixa_disponivel"] != "1000"

def test_configuracao_invalida_nomeia_o_campo(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    cfg = c.get("/configuracao", headers=AUTH).json()
    cfg["preferencias"]["percentual_financiado"] = "120"
    r = c.put("/configuracao", json=cfg, headers=AUTH)
    assert r.status_code == 422 and "percentual_financiado" in r.text

@pytest.mark.parametrize("valor", ["0", "-5"])
def test_valor_de_mercado_precisa_ser_positivo(fabrica, tmp_path, valor):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).put("/imoveis/1000000000001/valor-mercado", json={"valor": valor}, headers=AUTH)
    assert r.status_code == 422

def test_valor_de_mercado_e_apagar(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    c = _cliente(fabrica)
    d = c.put("/imoveis/1000000000001/valor-mercado", json={"valor": "200000.00"}, headers=AUTH).json()
    assert d["desconto_real"] == "25.00" and d["desconto"] == "20.00"
    d = c.put("/imoveis/1000000000001/valor-mercado", json={"valor": None}, headers=AUTH).json()
    assert d["desconto_real"] is None and "valor de mercado" in d["pendencias"]

def test_anotacao_ocupado_vira_red_flag(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    d = _cliente(fabrica).post("/imoveis/1000000000001/anotacoes", headers=AUTH,
                               json={"data": "2026-12-12", "texto": "vizinho disse que está ocupado", "ocupacao": "ocupado"}).json()
    assert d["estado"] == "red_flag"
```

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/api -v` → FAIL
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar backend/tests
git commit -m "feat(api): configuration, simulation, watch, market value, notes and re-verify routes"
```

---

### Task 4: A página do Radar na extensão

**Files:** os de `extension/` na estrutura acima; `extension/public/manifest.json` fica como está (nenhuma permissão nova: `chrome.tabs.create` não pede permissão); modifique `extension/vite.config.ts` (entrada `radar.html`, plugin do Tailwind, alias `@` e os projetos do Vitest), `extension/tsconfig.json` (`paths` `@/*` e tipos `vite/client`), `extension/src/popup/Popup.tsx` (botão "abrir o Radar")

**Interfaces:**
- Consumes: as rotas das Tarefas 2 e 3; `criarApiRadar` e `ErroApi` (plano 5), estendidos
- Produces (TypeScript):
  - `src/api.ts`: `ErroApi` ganha `status` (indefinido quando o servidor nem respondeu) e `campos: ErroCampo[]` (`{campo, mensagem}` do 422); `criarChamador(baseUrl, token, buscar)` é o `fetch` com token que os dois clientes usam
  - `src/radar/api.ts`: tipos `ItemImovel`, `DetalheImovel`, `Configuracao`, `Simulacao` espelhando o JSON; `criarApiPagina(baseUrl, token, buscar?, ambiente?)` devolve um `ApiPagina` com `listarImoveis(filtro)`, `detalhar(numero)`, `lerConfiguracao()`, `salvarConfiguracao(c)`, `aplicarPerfil(p)`, `simular(c)`, `acompanhar(n, bool)`, `gravarValorMercado(n, valor | null)`, `anotar(n, {data, texto, ocupacao})`, `reverificar(n)`, `abrirMatricula(n)` (busca o PDF, cria a URL de objeto e abre com `chrome.tabs.create`; `ambiente` troca aba e URL de objeto nos testes)
  - `src/radar/formato.ts`: `formatarReais("150000.00") → "R$ 150.000,00"`, `formatarPercentual("20.00") → "20,00%"`, `formatarData("2026-12-12") → "12/12/2026"` (data e hora ISO, como as do edital, viram `"01/02/2027 10:00"` no horário de Brasília), `linkSeguro(texto) → string | null`, `rotuloEstado(estado) → "Cabe no caixa" | "Verificado pelo radar" | "Red flag" | "Não verificado" | "Fora do funil" | "Saiu da lista"`
  - `src/radar/rotas.ts`: `type Rota = { tela: "lista" } | { tela: "imovel"; numero: string } | { tela: "configuracoes" }`; `lerRota(hash: string): Rota` (escape inválido como `#/imovel/%` volta para a lista); `hashDe(rota)`; `useRota(): Rota`
  - Telas: `Lista` (abas por estado, filtro "só acompanhados", tabela com preço/rótulo, caixa necessário, sobra em vermelho quando `so_pela_folga`, desconto com o aviso, estado e motivo; clique abre o detalhe); `Detalhe` (motivos de interesse, caixa decomposto com selos de origem, achados agrupados por regra com fonte e nota, alertas em vermelho, histórico de preço, fotos, datas do leilão, links para a página da Caixa, a matrícula (no site da Caixa e, se guardada, aberta pela API) o PDF do edital no site da Caixa (`edital.url_caixa`, link "edital (PDF da Caixa)") e o site do leilão; todo endereço vindo da API passa por `linkSeguro` (só `http:`/`https:`, "https://" quando não tem esquema; o resto vira texto sem link), pendências, anotações com formulário, valor de mercado, "acompanhar" e "verificar de novo" (só com `pode_verificar`)); `Configuracoes` (formulário com preferências, custos, perfil e um switch por regra, contador "N de M imóveis passam" via `simular` com espera de 300 ms, "Salvar" e erros ao lado de cada campo, sem repetir o mesmo erro do salvar e da simulação; uma linha avisa que aplicar um perfil grava na hora e troca regras, folga e área); `Erro` (API fora do ar ou token recusado, com o que fazer e link para as opções; `404` vira "Imóvel não encontrado" com link de volta para a lista). A `Lista` volta ao "Carregando..." ao trocar de aba ou de filtro.
  - Rodapé fixo: "Estudo e triagem, não assessoria jurídica nem financeira."

- [ ] **Step 1: Instalar Tailwind, shadcn/ui e as bibliotecas de teste**

Em `extension/`: `npm install -D tailwindcss @tailwindcss/vite @testing-library/react @testing-library/dom @testing-library/jest-dom @testing-library/user-event jsdom`. O `npx shadcn@latest init` ficou parado numa pergunta interativa neste projeto (Vite sem template), então o `components.json` foi escrito à mão (estilo `new-york`, `baseColor` neutro, CSS em `src/radar/index.css`, alias `@/components`) e o tema neutro do shadcn para Tailwind v4 foi copiado para `src/radar/index.css`. Depois: `npx shadcn@latest add -y -o button card table badge input label switch tabs textarea` e `npm install class-variance-authority` (o `add` instala `radix-ui` e o pacote `cn`; `src/lib/utils.ts` só reexporta o `cn`, para o alias `utils` do `components.json` apontar para um módulo que existe). Sem `select`: a ocupação da anotação usa um `<select>` nativo e o perfil usa botões. Vitest com `test.projects`: `.ts` em `node`, `.tsx` em `jsdom` com `tests/radar/setup.ts`.

- [ ] **Step 2: Escrever os testes que falham**

```ts
// formato.test.ts
it("formata dinheiro e percentual", () => {
  expect(formatarReais("150000.00")).toBe("R$ 150.000,00")
  expect(formatarPercentual("20.00")).toBe("20,00%")
})
// rotas.test.ts
it("lê as rotas", () => {
  expect(lerRota("#/imovel/1000000000001")).toEqual({ tela: "imovel", numero: "1000000000001" })
  expect(lerRota("#/configuracoes")).toEqual({ tela: "configuracoes" })
  expect(lerRota("#/qualquer")).toEqual({ tela: "lista" })
})
// Lista.test.tsx — API falsa injetada por prop/contexto
it("mostra a sobra em vermelho quando cabe só pela folga", async () => {
  render(<Lista api={apiFalsa({ imoveis: [ITEM_FOLGA] })} />)
  expect(await screen.findByText("cabe só pela folga")).toHaveClass("text-destructive")
})
// Detalhe.test.tsx
it("mostra caixa decomposto, selos e pendências", async () => {
  render(<Detalhe numero="1000000000001" api={apiFalsa({ detalhe: DETALHE })} />)
  expect(await screen.findByText("regra conservadora")).toBeInTheDocument()
  expect(screen.getAllByText("parâmetro seu").length).toBeGreaterThan(0)
  expect(screen.getByText("ocupação: confira")).toBeInTheDocument()
  expect(screen.queryByText(/perfeito/i)).toBeNull()
})
// Configuracoes.test.tsx
it("contador ao vivo simula sem salvar", async () => {
  const api = apiFalsa({ configuracao: CONFIG, simulacao: { passam: 3, total: 10 } })
  render(<Configuracoes api={api} esperaMs={0} />)
  await userEvent.clear(await screen.findByLabelText("Caixa disponível"))
  await userEvent.type(screen.getByLabelText("Caixa disponível"), "30000")
  expect(await screen.findByText("3 de 10 imóveis passam")).toBeInTheDocument()
  expect(api.salvarConfiguracao).not.toHaveBeenCalled()
})
it("mostra o erro ao lado do campo", async () => {
  const api = apiFalsa({ configuracao: CONFIG, erroSalvar: { campo: "preferencias.percentual_financiado", mensagem: "Input should be less than or equal to 100" } })
  render(<Configuracoes api={api} esperaMs={0} />)
  await userEvent.click(await screen.findByRole("button", { name: "Salvar" }))
  expect(await screen.findByText(/less than or equal to 100/)).toBeInTheDocument()
})
// App.test.tsx
it("API fora do ar mostra a tela de erro", async () => {
  render(<App api={apiFalsa({ falha: new ErroApi("servidor do radar fora do ar") })} />)
  expect(await screen.findByText(/servidor do radar fora do ar/)).toBeInTheDocument()
  expect(screen.getByText("Estudo e triagem, não assessoria jurídica nem financeira.")).toBeInTheDocument()
})
```

- [ ] **Step 3: Rodar e ver falhar** — `npm test` → FAIL
- [ ] **Step 4: Implementar as telas**
- [ ] **Step 5: Rodar e ver passar** — `npm test && npm run typecheck && npm run lint && npm run build` → tudo passa; `dist/radar.html` existe
- [ ] **Step 6: Commit**

```bash
git add extension
git commit -m "feat(extension): Radar page with property list, detail, settings and notes"
```

---

### Task 5: Uso real e documentação

**Files:**
- Modify: `extension/README.md`, `AGENTS.md`

- [ ] **Step 1: Verificação real (com o usuário)**

O passeio no Chrome é um passo do usuário, listado em `docs/pendencias-usuario.md`; o lado da API já foi conferido contra os dados reais (lista, detalhe, simulação e token).

O usuário recarrega a extensão em `chrome://extensions` e clica em "abrir o Radar" no popup. Roteiro (esperado entre parênteses):
1. Lista (os mesmos imóveis do `radar funil`, com os estados do plano 5).
2. Detalhe de um imóvel verificado (caixa decomposto igual ao da CLI; pendências; matrícula abre num PDF).
3. Anotar "desocupado" com a data de hoje (a pendência de ocupação some).
4. Valor de mercado 10% acima da avaliação (o desconto real aparece ao lado do desconto da Caixa).
5. Configurações: caixa de R$ 30.000 sem salvar (o contador muda; a lista não muda).

- [ ] **Step 2: Documentar e commitar**

`extension/README.md`: as três telas e o que cada uma faz. `AGENTS.md`: o design system (shadcn/ui, tema neutro, vermelho só para risco) e a regra "a página não calcula regra de negócio".
```bash
git add extension/README.md AGENTS.md
git commit -m "docs: Radar page usage and UI conventions"
```

---

## Fora deste plano

- Botão "enviar por e-mail" e o link "Abrir o Radar" vindo do e-mail: plano 8.
- Achados lidos por IA na matrícula e no edital: plano 9 (o detalhe já mostra a fonte de cada achado).
