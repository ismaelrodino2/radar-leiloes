# Avaliação da leitura por IA (`ia avaliar`)

O comando `ia avaliar` compara modelos na leitura de matrículas que você mesmo leu e rotulou. Ele mede acerto, tempo e custo, e é assim que se escolhe o modelo padrão e o limiar de confiança (`RADAR_IA_CONFIANCA_MINIMA`).

Os PDFs e os rótulos ficam em `dados/avaliacao/`, que o git ignora: matrícula real nunca entra no repositório.

## 1. Separar as matrículas

Escolha de 5 a 10 matrículas já baixadas pelo radar e copie os PDFs para `dados/avaliacao/matriculas/`.

## 2. Escrever os rótulos

Crie `dados/avaliacao/rotulos.json`. Abra cada PDF, leia e anote o que está escrito de verdade. Exemplo com dados inventados:

```json
[
  {
    "arquivo": "matriculas/exemplo-1.pdf",
    "onus": [
      {"tipo": "penhora", "cancelado": false},
      {"tipo": "alienacao_fiduciaria", "cancelado": true}
    ],
    "fracao_ideal": false,
    "data_certidao": "2026-08-28"
  }
]
```

- `arquivo`: caminho do PDF, relativo a `dados/avaliacao/`.
- Tipos de ônus: `penhora`, `indisponibilidade`, `arrolamento`, `acao_judicial`, `hipoteca`, `usufruto`, `alienacao_fiduciaria` e `outro`.
- `cancelado`: `true` se o ônus já foi cancelado na própria matrícula.
- Se não souber `fracao_ideal` ou `data_certidao`, escreva `null`. Aquele campo então não conta na nota daquele documento.

## 3. Rodar com o modelo local

```powershell
cd backend; uv run python -m radar ia avaliar --modelos "ollama:qwen3:8b"
```

- Sai uma tabela com acerto, tempo e custo, e um relatório em `dados/avaliacao/relatorios/AAAAMMDD-HHMMSS.csv`. O modelo local é lento, então a avaliação demora.
- A coluna "Escaladas" fica sempre em 0, porque na avaliação cada modelo lê sozinho, sem o fluxo de escalada.
- Para usar outro arquivo de rótulos, passe `--rotulos CAMINHO`.

## 4. Comparar com um modelo de API (opcional)

1. No `.env`, ligue `RADAR_IA_PERMITE_EXTERNO=true` e preencha a chave do provedor: `OPENAI_API_KEY` para `openai:...` ou `ANTHROPIC_API_KEY` para `anthropic:...`.
2. Confira os preços do dia na página do provedor e ajuste `backend/precos_modelos.toml` (dólares por milhão de tokens). Sem o preço de um modelo de API, o comando para antes de começar. Os modelos `ollama:` não pedem preço.
3. Rode com os dois modelos:

   ```powershell
   uv run python -m radar ia avaliar --modelos "ollama:qwen3:8b,openai:gpt-5.4-mini"
   ```

Com um modelo de API na lista, todos os modelos leem o mesmo texto anonimizado, para a comparação ser justa. Um documento em que ainda sobre CPF ou CNPJ depois da anonimização sai da avaliação, com aviso.

## 5. LangSmith (opcional)

Com `LANGSMITH_API_KEY` no `.env`, acrescente `--langsmith` para enviar o dataset e as métricas. Sobem só o texto anonimizado, o rótulo e as métricas. Sem a chave, aparece "LangSmith indisponível; resultados só locais", e o relatório sai igual.

Antes de usar o `--langsmith`, confira o mascaramento numa matrícula sua. O dataset fica num serviço de terceiros, e um nome sem uma palavra-marca antes dele (proprietário, adquirente etc.) pode passar sem máscara. Se encontrar um nome solto, não use o `--langsmith`.

O tracing do LangSmith (`LANGSMITH_TRACING` ou `LANGCHAIN_TRACING_V2`) faz o comando parar com erro, porque mandaria o texto completo da matrícula para fora da máquina.

## 6. Usar o resultado

Com a tabela em mãos, escolha `RADAR_IA_CONFIANCA_MINIMA` e o modelo padrão. Depois registre os números na seção 5 do [`README.md`](../README.md). Lá entram só números, nunca texto de matrícula.

Este guia é estudo e triagem, não assessoria jurídica nem financeira.
