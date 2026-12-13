# Plano 8: e-mail — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Todo dia de manhã o radar manda um e-mail com o que mudou desde o último envio. Ele traz os imóveis novos que cabem no caixa, as quedas de preço, os imóveis que saíram da lista, as red flags novas e os acompanhados em destaque, cada um com o link da página da Caixa. Também existe um envio sob demanda com o resultado da última verificação, e um link "Abrir o Radar" que tenta abrir a página da extensão.

**Architecture:** O `core` ganha a interface `Notificador` e a montagem do resumo (`resumo.py`: o que entra, em que ordem e com que texto), sem nada de SMTP. Os `adapters` ganham dois notificadores trocáveis: `NotificadorSmtp` (`smtplib`) e `NotificadorArquivo` (grava `.eml` em `dados/emails/`, para desenvolver sem mandar e-mail). A tabela `envios` registra cada envio (com o canal); o próximo resumo começa no último envio que deu certo no mesmo canal, pelos ids do histórico, e compara as red flags com as que aquele envio viu. O Agendador do Windows roda `radar email diario` às 07:00.

**Tech Stack:** o dos planos anteriores; `smtplib` e `email` da biblioteca padrão.

**Spec:** `docs/superpowers/specs/2026-12-12-radar-leiloes-design.md` (seções 2 "Critérios de sucesso", 7 "Aviso", 10 "Botão enviar por e-mail" e "E-mail diário"). **Depende dos planos 2 a 7.**

## Decisões deste plano (o usuário confirma ao revisar)

1. **Horário padrão 07:00**, escolhido no script de agendamento (`-Horario`).
2. **O resumo cobre desde o último envio diário que deu certo no canal configurado** (`arquivo` e `smtp` têm marcos separados); sem nenhum, as últimas 24 h. O marco é o maior id de `historico_imoveis` que aquele envio leu (não o horário: a coleta carimba o início e grava no fim), mais o conjunto de red flags (número, regra) que havia; "red flags novas" = as de agora menos as daquele envio. Um envio que falhou não avança esse marco, então nada se perde.
3. **Notificador por variável:** `RADAR_NOTIFICADOR=arquivo` (padrão) ou `smtp`. Com `arquivo`, o e-mail vira um `.eml` em `dados/emails/`, que abre no Outlook ou no navegador.
4. **SMTP por `.env`:** `RADAR_SMTP_HOST`, `RADAR_SMTP_PORTA` (587, STARTTLS; 465 usa SSL direto), `RADAR_SMTP_USUARIO`, `RADAR_SMTP_SENHA`, `RADAR_EMAIL_REMETENTE` e `RADAR_EMAIL_DESTINATARIO`. No Gmail ou no Outlook, a senha é uma "senha de app", que o usuário cria na conta dele.
5. **"Última verificação" = a última rodada do play:** as visitas seguidas, com no máximo 10 minutos entre uma e outra, terminando na visita mais recente.
6. **Link "Abrir o Radar":** primeiro testamos `http://radar.localhost/` com uma regra `declarativeNetRequest` da extensão, que redireciona para `radar.html`. Se o teste real falhar, `RADAR_LINK_RADAR` fica vazio e o e-mail diz "clique no ícone do Radar no Chrome". O link só funciona quando o navegador padrão é o Chrome com a extensão.

## Global Constraints

- Tudo dos planos anteriores continua valendo.
- A senha do SMTP nunca aparece em saída de comando, log, registro de envio nem mensagem de erro.
- O e-mail tem versão em texto e em HTML (`multipart/alternative`). Todo texto vindo do banco é escapado no HTML (`html.escape`).
- Cada imóvel no e-mail traz: número, cidade e bairro, preço (com "lance mínimo" no Leilão SFI), caixa necessário, o primeiro motivo de interesse ou de alerta, e o link da página da Caixa.
- Seções, nesta ordem, cada uma só se tiver itens: "Acompanhados", "Novos que cabem no caixa", "Quedas de preço", "Red flags novas", "Saíram da lista". Um imóvel acompanhado aparece só em "Acompanhados", com o que mudou nele. As seções não se repetem: cada imóvel aparece numa só e conta uma vez no assunto (quem ganhou red flag fica só em "Red flags novas"; quem voltou mais barato, só em "Novos").
- Horários no fuso de Brasília (`radar.core.edital.FUSO`), não no do computador.
- Se nada mudou, o corpo é uma linha: `"Nada mudou desde 11/12/2026 07:00."`, mais a linha da saúde do radar.
- Todo e-mail termina com a saúde do radar (`"Última coleta: 12/12/2026 06:00, sem mudança."`), ou começa com ela em destaque quando há problema (`"Atenção: a última coleta falhou (status 302); última coleta que deu certo: 11/12/2026 06:00."`, `"...; nenhuma coleta deu certo ainda."` ou, sem falha mas com a última coleta certa há mais de 26 h, `"Atenção: a última coleta que deu certo foi em 10/12/2026 06:00, há mais de 26 horas."`), e termina com os avisos: "Estudo e triagem, não assessoria jurídica nem financeira." e "Desconto sobre a avaliação do banco; confira o valor de mercado."
- Assunto do diário: `"Radar: 3 novos, 1 queda de preço"` (só as contagens que não são zero) ou `"Radar: nada mudou"`. Assunto sob demanda: `"Radar: resultado da verificação (5 imóveis)"`.

## Review Focus

1. **SMTP falha** (senha errada, sem internet, servidor recusa): o envio fica registrado com `ok = false` e o erro, o comando sai com código 1, e o próximo resumo cobre o mesmo período. Teste na Tarefa 2.
2. **Texto com `<`, `&` ou aspas vindo do CSV** (bairro, endereço): aparece escapado no HTML e intacto no texto puro. Teste na Tarefa 1.
3. **Rodar o diário duas vezes no mesmo dia:** o segundo e-mail cobre só o que mudou depois do primeiro. Teste na Tarefa 2.
4. **Nada mudou, mas a coleta está falhando há dias:** o e-mail de "nada mudou" mostra a falha em destaque. É o que permite perceber que o radar parou (critério de 30 dias). Teste na Tarefa 1.
5. **A senha não vaza:** `radar email teste` com SMTP recusando não imprime a senha, nem no erro. Teste na Tarefa 3.

---

## Estrutura de arquivos

```
backend/
  migrations/versions/0007_envios.py
  migrations/versions/0008_envios_marcos.py   # canal, historico_ate, red_flags
  scripts/agendar-email.ps1
  src/radar/
    core/avaliado.py                 # ImovelAvaliado (movido de servicos/avaliacao.py, que o reexporta)
    core/notificacao.py              # Mensagem, Notificador, ErroEnvio
    core/resumo.py                   # ItemResumo, ResumoDiario, montar_resumo, renderizar_resumo, renderizar_verificacao, ultima_rodada
    adapters/notificacao/{__init__.py, smtp.py, arquivo.py}
    adapters/ambiente.py             # (muda) SMTP, notificador e link do Radar
    adapters/banco/{modelos.py, repositorio.py}   # (muda) envios; consultas desde um horário
    servicos/email.py                # criar_notificador, enviar_resumo_diario, enviar_verificacao
    api/app.py                       # (muda) POST /email/verificacao
    cli/main.py                      # (muda) email diario, email teste, envios
  tests/core/test_resumo.py
  tests/adapters/test_notificacao.py
  tests/servicos/test_email.py
extension/
  public/manifest.json               # (muda) declarativeNetRequest, regra radar.localhost
  public/regras.json
  src/radar/telas/{Lista.tsx, Detalhe.tsx}   # (muda) botão "enviar por e-mail"
```

---

### Task 1: Resumo diário (core)

**Files:**
- Create: `backend/src/radar/core/{avaliado.py, notificacao.py, resumo.py}`; `ImovelAvaliado` sai de `servicos/avaliacao.py` (que o reexporta) porque o `core` não importa `servicos`
- Test: `backend/tests/core/test_resumo.py`

**Interfaces:**
- Consumes: `ImovelAvaliado` (planos 5 a 7, agora em `core/avaliado.py`), `QuedaPreco` (plano 4), `RegistroHistorico`, `RegistroColeta` (plano 2), `motivos_de_interesse` (plano 7)
- Produces:
  - `@dataclass(frozen=True) class Mensagem`: `assunto: str`, `texto: str`, `html: str`
  - `class Notificador(Protocol)`: `canal: str` (`"arquivo"` ou `"smtp"`) e `def enviar(self, mensagem: Mensagem) -> None` (falha → `ErroEnvio`, exceção do `core` com mensagem sem segredo)
  - `@dataclass(frozen=True) class ItemResumo`: `numero`, `cidade`, `bairro`, `preco: Decimal`, `rotulo_preco: str`, `caixa_necessario: Decimal`, `motivo: str`, `link: str`
  - `@dataclass(frozen=True) class SaudeRadar`: `texto: str`, `alerta: bool` (alerta vai para o topo, em negrito vermelho); `saude_do_radar(ultima: RegistroColeta | None, ultima_ok: RegistroColeta | None, agora: datetime) -> SaudeRadar` — falha diz quando foi a última coleta que deu certo; coleta certa com mais de 26 h também é alerta
  - `@dataclass(frozen=True) class ResumoDiario`: `desde: datetime`, `acompanhados`, `novos`, `quedas`, `red_flags`, `sairam` (todas `tuple[ItemResumo, ...]`), `saude: SaudeRadar`; propriedade `vazio -> bool`
  - `montar_resumo(avaliados: Sequence[ImovelAvaliado], entraram_desde: AbstractSet[str], quedas: Sequence[QuedaPreco], sairam: Sequence[RegistroHistorico], red_flags_novas: AbstractSet[tuple[str, Regra]], saude: SaudeRadar, desde: datetime, *, ligadas: AbstractSet[Regra]) -> ResumoDiario` — `red_flags_novas` são pares (número, regra); `ligadas` são as regras ligadas. O `motivo` de cada item vem do estado do imóvel, não da seção (o mesmo de `renderizar_verificacao`): `"red flag: <regra>"`, senão o primeiro motivo de interesse, senão `"alerta: <regra>"`, senão vazio. Em "Red flags novas" (e no acompanhado) vem `"red flag nova: <regra nova>"`, seguido de `"novo na lista"` e/ou da queda; em "Quedas de preço" vem antes a queda: `"caiu de R$ 150.000,00 para R$ 140.000,00; red flag: gravame"`. Várias quedas do mesmo imóvel viram uma, do primeiro preço da janela para o preço atual; se o preço atual não é menor, o imóvel não entra; `ROTULO_REGRA` mora em `core/textos.py`; quando a saúde é alerta (falha ou atraso), a linha "Atenção: ..." vai para o topo do texto e, no HTML, em negrito vermelho, e não se repete no fim; "novos" = entraram (ou voltaram) desde então e passam na etapa 1; "quedas" e "red flags" = só de quem passa ou é acompanhado; "saíram" = só de quem passava ou era acompanhado; acompanhados saem das outras seções e vão para "Acompanhados", com o motivo da mudança (`"caiu de R$ 150.000,00 para R$ 140.000,00"`, `"saiu da lista"`, `"red flag nova: gravame"`)
  - `renderizar_resumo(resumo: ResumoDiario, link_radar: str | None) -> Mensagem`
  - `renderizar_verificacao(avaliados: Sequence[ImovelAvaliado], link_radar: str | None, *, ligadas: AbstractSet[Regra], saude: SaudeRadar) -> Mensagem` (o motivo de cada item: `"red flag: <regra>"` (sem "nova"), senão o primeiro motivo de interesse, senão `"alerta: <regra>"`, senão o rótulo do estado)
  - `ultima_rodada(horarios: Sequence[datetime], intervalo: timedelta = timedelta(minutes=10)) -> tuple[datetime, datetime] | None` — início e fim da última sequência

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_nada_mudou_vira_uma_linha_com_saude():
    coleta = RegistroColeta(T1, OrigemColeta.DOWNLOAD, ResultadoColeta.FALHA, status_http=302)
    m = renderizar_resumo(montar_resumo([], set(), [], [], set(), coleta, DESDE, ligadas=LIGADAS), None)
    assert m.assunto == "Radar: nada mudou"
    assert "Nada mudou desde 11/12/2026 07:00." in m.texto
    assert "Atenção: a última coleta falhou (status 302)." in m.texto
    assert "Estudo e triagem, não assessoria jurídica nem financeira." in m.texto

def test_novos_e_quedas_com_contagem_no_assunto():
    novo = avaliado(numero="1"); caiu = avaliado(numero="2", preco=Decimal("140000.00"))
    queda = QuedaPreco(caiu.resultado.imovel, Decimal("150000.00"), T1)
    r = montar_resumo([novo, caiu], {"1"}, [queda], [], set(), None, DESDE, ligadas=LIGADAS)
    assert [i.numero for i in r.novos] == ["1"] and [i.numero for i in r.quedas] == ["2"]
    assert renderizar_resumo(r, None).assunto == "Radar: 1 novo, 1 queda de preço"

def test_acompanhado_vai_para_o_destaque():
    caiu = avaliado(numero="2", acompanhado=True, preco=Decimal("140000.00"))
    r = montar_resumo([caiu], set(), [QuedaPreco(caiu.resultado.imovel, Decimal("150000.00"), T1)], [], set(), None, DESDE, ligadas=LIGADAS)
    assert r.quedas == () and r.acompanhados[0].motivo == "caiu de R$ 150.000,00 para R$ 140.000,00"

def test_quem_nao_passa_nao_entra():
    fora = avaliado(numero="3", passou=False)
    assert montar_resumo([fora], {"3"}, [], [], set(), None, DESDE, ligadas=LIGADAS).vazio

def test_html_escapa_texto_do_csv():
    novo = avaliado(numero="1", bairro="VILA <A> & CIA")
    m = renderizar_resumo(montar_resumo([novo], {"1"}, [], [], set(), None, DESDE, ligadas=LIGADAS), "http://radar.localhost/")
    assert "VILA &lt;A&gt; &amp; CIA" in m.html and "VILA <A> & CIA" in m.texto
    assert 'href="http://radar.localhost/"' in m.html

def test_sem_link_do_radar_explica_o_icone():
    m = renderizar_resumo(montar_resumo([], set(), [], [], set(), None, DESDE, ligadas=LIGADAS), None)
    assert "clique no ícone do Radar no Chrome" in m.texto

def test_ultima_rodada():
    hs = [T1, T1 + timedelta(minutes=5), T1 + HORA, T1 + HORA + timedelta(minutes=8)]
    assert ultima_rodada(hs) == (T1 + HORA, T1 + HORA + timedelta(minutes=8))
    assert ultima_rodada([]) is None
```

`avaliado(**campos)` é uma fábrica nova em `tests/fabricas.py` que monta um `ImovelAvaliado` (com `aplicar_etapa1` sobre `imovel(...)` e o estado coerente com `passou`; aceita também `acompanhado`, `achados` e `estado`). Os testes de verdade, com mais casos (ordem das seções, red flag, saiu da lista, verificação), estão em `tests/core/test_resumo.py`; o horário sai no fuso de Brasília (`FUSO`).

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/core/test_resumo.py -v` → FAIL
- [ ] **Step 3: Implementar**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/src/radar/core backend/tests
git commit -m "feat(core): daily digest rules, rendering and notifier interface"
```

---

### Task 2: Notificadores, registro de envios e serviço

**Files:**
- Create: `backend/migrations/versions/0007_envios.py`, `backend/src/radar/adapters/notificacao/{__init__.py, smtp.py, arquivo.py}`, `backend/src/radar/servicos/email.py`
- Modify: `backend/src/radar/adapters/ambiente.py`, `backend/src/radar/adapters/banco/{modelos.py, repositorio.py}`, `.env.example`
- Test: `backend/tests/adapters/test_notificacao.py`, `backend/tests/servicos/test_email.py`

**Interfaces:**
- Consumes: Task 1; `avaliar_com_estado`, `quedas_de_preco`, `sairam_desde`, `ultimas_coletas`
- Produces:
  - `Ambiente` ganha `notificador: Literal["arquivo", "smtp"] = "arquivo"`, `smtp_host`, `smtp_porta: int = 587`, `smtp_usuario`, `smtp_senha: SecretStr | None`, `email_remetente`, `email_destinatario` (todos opcionais), e `link_radar: str = "http://radar.localhost/"` (vazio = sem link)
  - `NotificadorSmtp(host, porta, usuario, senha: SecretStr, remetente, destinatario, fabrica_smtp=smtplib.SMTP, fabrica_smtp_ssl=smtplib.SMTP_SSL)`; porta 465 → SSL direto, senão `starttls()`, os dois com `context=ssl.create_default_context()` (confere o certificado); qualquer `smtplib.SMTPException`, `OSError` ou `ValueError` (inclui `UnicodeError`) → `ErroEnvio` com o tipo do erro e o código SMTP, sem a senha
  - `NotificadorArquivo(pasta: Path)` grava `<AAAAMMDD-HHMMSS>-<assunto sem acento>.eml` e guarda o caminho completo em `ultimo_arquivo`
  - `criar_notificador(ambiente: Ambiente, dados_dir: Path) -> Notificador` — `smtp` sem algum campo obrigatório → `AmbienteInvalido` que nomeia as variáveis faltando
  - Tabela `envios`: `id` PK, `tipo` String(15) (`diario` ou `verificacao`), `enviado_em` timestamptz, `ok` Boolean, `assunto` Text, `erro` Text nula; a migração `0008` acrescenta `canal` String(10), `historico_ate` Integer e `red_flags` JSON (lista de `[número, regra]`), todos nulos (envios antigos ficam sem marco)
  - Repositório: `registrar_envio(sessao, registro: RegistroEnvio) -> None`, `ultimo_envio_ok(sessao, tipo, canal) -> RegistroEnvio | None`, `ultimos_envios(sessao, limite=20) -> list[RegistroEnvio]`, `maior_id_do_historico(sessao) -> int`, `entraram_desde`/`quedas_de_preco`/`sairam_desde(sessao, desde=None, *, apos_id=None, ate_id=None)` (janela por horário e/ou por ids), `horarios_das_visitas(sessao, desde) -> list[datetime]`. O serviço lê `maior_id_do_historico` antes das consultas e o grava no envio; com marco, consulta `apos_id < id <= ate_id`; sem marco, as últimas 24 h até `ate_id`. As red flags novas vêm de `red_flags_atuais(avaliados, ligadas)` (core: pares (número, regra) dos imóveis em estado red flag) menos as do marco; sem marco, todas são novas. Saídas repetidas do mesmo imóvel na janela são reduzidas a uma (a mais recente) antes de `montar_resumo`; as quedas repetidas, `montar_resumo` junta (primeiro preço da janela → preço atual). A saúde vem de `ultimas_coletas(1)` e `ultima_coleta_ok(sessao)`
  - `RegistroEnvio(tipo, enviado_em, ok, assunto, erro=None, canal=None, historico_ate=None, red_flags=None)` no `core/notificacao.py`
  - `enviar_resumo_diario(fabrica, notificador: Notificador, agora: datetime, link_radar: str | None) -> RegistroEnvio`
  - `enviar_verificacao(fabrica, notificador: Notificador, agora: datetime, link_radar: str | None) -> RegistroEnvio` — sem visitas → `RegistroEnvio(ok=False, erro="nenhuma verificação para enviar")`, sem enviar

- [ ] **Step 1: Escrever os testes que falham**

```python
# test_notificacao.py
class SmtpFalso:
    instancias: list["SmtpFalso"] = []
    def __init__(self, host, porta, timeout=30): self.chamadas = [("conectar", host, porta)]; SmtpFalso.instancias.append(self)
    def __enter__(self): return self
    def __exit__(self, *a): return False
    def starttls(self): self.chamadas.append(("starttls",))
    def login(self, u, s): self.chamadas.append(("login", u))
    def send_message(self, m): self.chamadas.append(("enviar", m["Subject"], m["To"]))

def test_smtp_usa_starttls_e_manda(tmp_path):
    n = NotificadorSmtp("smtp.exemplo", 587, "eu", SecretStr("segredo"), "eu@exemplo", "eu@exemplo", fabrica_smtp=SmtpFalso)
    n.enviar(Mensagem("Radar: nada mudou", "texto", "<p>html</p>"))
    assert SmtpFalso.instancias[-1].chamadas == [("conectar", "smtp.exemplo", 587), ("starttls",), ("login", "eu"),
                                                ("enviar", "Radar: nada mudou", "eu@exemplo")]

def test_falha_de_login_nao_mostra_a_senha():
    class Recusa(SmtpFalso):
        def login(self, u, s): raise smtplib.SMTPAuthenticationError(535, b"bad credentials")
    n = NotificadorSmtp("h", 587, "eu", SecretStr("segredo"), "a@b", "a@b", fabrica_smtp=Recusa)
    with pytest.raises(ErroEnvio) as erro:
        n.enviar(Mensagem("a", "b", "c"))
    assert "535" in str(erro.value) and "segredo" not in str(erro.value)

def test_arquivo_grava_eml(tmp_path):
    NotificadorArquivo(tmp_path).enviar(Mensagem("Radar: nada mudou", "texto", "<p>x</p>"))
    [eml] = tmp_path.glob("*.eml")
    assert "Radar: nada mudou" in eml.read_text(encoding="utf-8")

# test_email.py
class NotificadorFalso:
    def __init__(self, falhar=False): self.enviadas: list[Mensagem] = []; self.falhar = falhar
    def enviar(self, m):
        if self.falhar: raise ErroEnvio("SMTPServerDisconnected")
        self.enviadas.append(m)

def test_falha_nao_avanca_o_marco(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = enviar_resumo_diario(fabrica, NotificadorFalso(falhar=True), AGORA, None)
    assert not r.ok
    ok = NotificadorFalso()
    enviar_resumo_diario(fabrica, ok, AGORA + HORA, None)
    assert "Novos que cabem no caixa" in ok.enviadas[0].texto  # o novo da coleta ainda aparece

def test_segundo_envio_do_dia_cobre_so_o_que_mudou_depois(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    enviar_resumo_diario(fabrica, n, AGORA + HORA, None)
    enviar_resumo_diario(fabrica, n, AGORA + 2 * HORA, None)
    assert n.enviadas[1].assunto == "Radar: nada mudou"

def test_verificacao_sem_visitas(fabrica, tmp_path):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    n = NotificadorFalso()
    assert enviar_verificacao(fabrica, n, AGORA, None).erro == "nenhuma verificação para enviar" and n.enviadas == []
```

O `_preparar` coleta em `AGORA`; por isso o primeiro resumo (sem envio anterior, últimas 24 h) vê o imóvel novo.

- [ ] **Step 2: Rodar e ver falhar** — `uv run python -m pytest tests/adapters/test_notificacao.py tests/servicos/test_email.py -v` → FAIL
- [ ] **Step 3: Implementar (migração `0007`, revisada; `.env.example` com as variáveis novas e um comentário sobre a senha de app)**
- [ ] **Step 4: Rodar e ver passar; commit**

```bash
git add backend/migrations backend/src/radar backend/tests .env.example
git commit -m "feat: SMTP and file notifiers, send log and daily/on-demand email services"
```

---

### Task 3: Comandos, rota, botão e agendamento

**Files:**
- Create: `backend/scripts/agendar-email.ps1`
- Modify: `backend/src/radar/cli/main.py`, `backend/src/radar/api/app.py`, `extension/src/radar/api.ts`, `extension/src/radar/telas/{Lista.tsx, Detalhe.tsx}`
- Test: `backend/tests/cli/test_email_cli.py`, `backend/tests/api/test_email_api.py`, `extension/tests/radar/Lista.test.tsx`

**Interfaces:**
- Consumes: Task 2
- Produces:
  - `email diario` e `email teste` aceitam `--dados-dir` (padrão: `RADAR_DADOS_DIR`, senão `DADOS_PADRAO`, como `radar api`), usado pelo `NotificadorArquivo`
  - `email diario` → envia e imprime `"12/12/2026 07:00 · e-mail enviado: Radar: 1 novo"` (SMTP) ou `"12/12/2026 07:00 · e-mail gravado em <pasta de dados>\emails\<arquivo>.eml · Radar: 1 novo"` (arquivo), código 0; ou `"... · falha no envio: <erro>"` (código 1)
  - `email teste` → manda `Mensagem("Radar: teste de envio", ...)` e diz onde foi parar (`"enviado para <destinatário>"` ou `"gravado em <caminho completo do .eml>"`)
  - `envios [--limite 20]` → tabela com horário, tipo, canal, ok e assunto ou erro
  - `POST /email/verificacao` → `{"ok": bool, "assunto": str | null, "erro": str | null}`
  - Botão "enviar por e-mail" na barra da Lista e do Detalhe; mostra "e-mail enviado" ou o erro
  - `agendar-email.ps1 [-Horario '07:00']`: igual ao `agendar-coleta.ps1` do plano 2 (mesmo `uv`, `PYTHONUTF8=1`, log em `dados\logs\email.log`, `-StartWhenAvailable`), com uma tarefa `'radar-leiloes email'` e um gatilho diário

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_email_teste_com_smtp_recusando_nao_mostra_senha(url_teste, monkeypatch):
    env = {**_env(url_teste), "RADAR_NOTIFICADOR": "smtp", "RADAR_SMTP_HOST": "127.0.0.1", "RADAR_SMTP_PORTA": "1",
           "RADAR_SMTP_USUARIO": "eu", "RADAR_SMTP_SENHA": "segredo-123", "RADAR_EMAIL_REMETENTE": "a@b",
           "RADAR_EMAIL_DESTINATARIO": "a@b"}
    r = runner.invoke(app, ["email", "teste"], env=env)
    assert r.exit_code == 1 and "segredo-123" not in r.output

def test_email_diario_com_arquivo(fabrica, url_teste, tmp_path):
    env = {**_env(url_teste), "RADAR_NOTIFICADOR": "arquivo"}
    r = runner.invoke(app, ["email", "diario", "--dados-dir", str(tmp_path)], env=env)
    assert r.exit_code == 0 and list((tmp_path / "emails").glob("*.eml"))

def test_rota_de_verificacao(fabrica, tmp_path, monkeypatch):
    _preparar(fabrica, tmp_path, [LINHA_OK])
    r = _cliente(fabrica).post("/email/verificacao", headers=AUTH)
    assert r.json() == {"ok": False, "assunto": None, "erro": "nenhuma verificação para enviar"}
```

```ts
it("botão enviar por e-mail mostra o resultado", async () => {
  const api = apiFalsa({ imoveis: [], email: { ok: true, assunto: "Radar: resultado da verificação (5 imóveis)", erro: null } })
  render(<Lista api={api} />)
  await userEvent.click(await screen.findByRole("button", { name: "enviar por e-mail" }))
  expect(await screen.findByText("e-mail enviado")).toBeInTheDocument()
})
```

A API precisa do notificador: `criar_app(fabrica, token, dados_dir, notificador, link_radar)`. Atualize quem chama.

- [ ] **Step 2: Rodar e ver falhar** — backend `pytest tests/cli/test_email_cli.py tests/api/test_email_api.py` e extensão `npm test` → FAIL
- [ ] **Step 3: Implementar os comandos, a rota, o botão e o script**
- [ ] **Step 4: Rodar tudo e ver passar; commit**

```bash
git add backend/src/radar backend/tests backend/scripts/agendar-email.ps1 extension
git commit -m "feat: email commands, on-demand verification email route and button, email schedule script"
```

---

### Task 4: Link "Abrir o Radar" e verificação real

**Files:**
- Create: `extension/public/regras.json`
- Modify: `extension/public/manifest.json`, `backend/README.md`, `extension/README.md`, `AGENTS.md`

- [ ] **Step 1: Regra de redirecionamento**

`manifest.json`: permissão `declarativeNetRequest`; `host_permissions` ganha `http://radar.localhost/*`; `web_accessible_resources` só com `radar.html` para `http://radar.localhost/*` (os arquivos que ela carrega vêm da própria extensão); `declarative_net_request.rule_resources` apontando para `regras.json`. `regras.json`: uma regra `redirect` com `extensionPath: "/radar.html"` para `urlFilter: "|http://radar.localhost/"`, `resourceTypes: ["main_frame"]`.

- [ ] **Step 2: Teste real do link (com o usuário)**

O usuário recarrega a extensão e digita `http://radar.localhost/` na barra do Chrome. Esperado: abre a página do Radar.
- Funcionou: deixe `RADAR_LINK_RADAR` no padrão.
- Não funcionou: tire a regra e a permissão do manifesto, ponha `RADAR_LINK_RADAR=` (vazio) no `.env.example`, e registre o motivo em "Armadilhas" no `AGENTS.md`.

- [ ] **Step 3: Teste real do e-mail (com o usuário)**

1. Com `RADAR_NOTIFICADOR=arquivo`: `uv run python -m radar email diario` e abrir o `.eml` (as seções e os links da Caixa batem com a página do Radar).
2. O usuário configura o SMTP no `.env` (com senha de app) e roda `uv run python -m radar email teste` (o e-mail chega, inclusive no celular).
3. O usuário roda `powershell -ExecutionPolicy Bypass -File backend\scripts\agendar-email.ps1`. No dia seguinte, `radar envios` mostra o envio das 07:00.

- [ ] **Step 4: Documentar e commitar**

`backend/README.md`: configuração do e-mail, senha de app, `email diario`, `email teste`, `envios` e agendamento. `extension/README.md`: o link `radar.localhost`. `AGENTS.md`: comandos novos e a regra "a notificação fica atrás de `Notificador`".
```bash
git add extension/public backend/README.md extension/README.md AGENTS.md .env.example
git commit -m "feat(extension): radar.localhost link to the Radar page; email docs"
```

---

## Fora deste plano

- Push no navegador e WhatsApp pela API oficial da Meta: spec, seção 16.
- Sugestão do melhor horário de coleta a partir do registro das coletas: spec, seção 13 ("mais tarde").
