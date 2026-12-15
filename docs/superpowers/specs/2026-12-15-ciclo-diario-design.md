# Ciclo diário de coleta

Data: 2026-12-15. Status: proposta, aguardando aprovação.

## Intenção

O Radar só atualiza quando alguém roda `radar coletar`. O usuário quer que ele se atualize sozinho, em 3 a 4 estados, sem a Caixa bloquear o robô, e que avise por e-mail quando a atualização do dia terminar.

Hoje o `coletar` baixa todos os estados de uma vez, com 60 s de pausa. Em 15/12/2026 isso falhou: o MG veio, o RS logo em seguida levou HTTP 302 (anti-robô), e a tentativa seguinte, uma hora depois, também levou 302. Não sabemos a regra da Caixa; sabemos que pedir muito junto bloqueia.

## Objetivos

- Um estado por vez, com horas entre um download e outro.
- Um ciclo por dia, de madrugada: com 4 estados, de 0h às 6h, e o resumo por e-mail pronto de manhã.
- Se a Caixa bloquear, o programa não insiste na hora: tenta de novo na rodada seguinte.
- O e-mail sai uma vez por dia, quando todos os estados atualizaram.
- Se um estado não atualizou até o fim da janela, o e-mail sai assim mesmo e diz qual ficou de fora.

## Não objetivos

- Nada de processo que fica rodando e dormindo: quem acorda o programa é o agendador do Windows.
- Não muda a escolha dos estados (continua em `configurar`), o funil, o mapa nem o conteúdo do resumo, a não ser a linha de "ficaram de fora".
- O `radar coletar` continua como está (todos os estados de uma vez, para uso manual e para `--arquivo`).

## Anti-objetivos

- Repetir o e-mail no mesmo dia.
- Baixar o mesmo estado duas vezes no mesmo dia.
- Qualquer lance, habilitação, pagamento ou login (política do projeto).

## Abordagens consideradas

| | Como | Prós e contras |
|---|---|---|
| A | Um processo que dorme 2 h entre os estados | Frágil: o PC hiberna, o processo morre e ninguém percebe. |
| **B (escolhida)** | **O Agendador de Tarefas do Windows chama `radar ciclo` de 2 em 2 horas; cada chamada faz uma rodada curta** | Se o PC estava desligado, a rodada é só pulada e a próxima recupera. Sem processo novo para cuidar. Precisa do PC ligado de madrugada. |
| C | A própria API (já rodando em segundo plano) agenda | A API não está sempre de pé, e passaria a ter função de coletor. |

## Como funciona

### O comando `radar ciclo`

Uma chamada é uma rodada. Em ordem:

1. **Dia do ciclo:** o dia civil em America/Sao_Paulo.
2. **Pendentes:** os estados da configuração que ainda não têm coleta bem-sucedida hoje (download ou `--arquivo`, resultado diferente de falha). Ordem: o estado tentado há mais tempo (com sucesso ou não) vem primeiro; quem nunca foi tentado vem antes de todos. Assim um estado que falha sempre não toma todas as rodadas dos outros.
3. **Coleta de um estado:** o primeiro pendente, pelo mesmo caminho do `coletar` (`executar_coleta`, que já respeita o intervalo de 60 min e o bloqueio recente). Se for adiado ou bloqueado, a rodada termina sem erro de programa e diz quando tenta de novo.
4. **Depois de uma coleta que deu certo:** localização e matrículas, como o `coletar` faz hoje.
5. **E-mail:** se não há mais pendentes e ainda não saiu o diário de hoje, manda o resumo, mas só se houver novidade ou aviso de saúde (`enviar_resumo_se_houver_algo`); dia vazio e sem problema não manda e não registra nada, e a novidade entra no próximo resumo. Se a hora local já passou do limite (padrão 10h) e há pendentes, manda mesmo assim, com a linha "Ficaram de fora: SC, SP". Depois do envio, as próximas rodadas do dia não fazem nada.
6. Sem pendentes e com e-mail já enviado: não faz nada e sai com código 0.

O código de saída é 1 só quando a coleta falhou de fato ou foi bloqueada, como no `coletar`; "adiado" e "nada a fazer" saem com 0.

### O agendamento

Uma tarefa do Agendador do Windows com gatilhos às 0h, 2h, 4h, 6h, 8h e 10h (horário de São Paulo, convertido para o fuso do PC) e duas rodadas extras, às 12h e 14h, para repetir o que foi bloqueado ou um e-mail que falhou. Uma rodada adia se outro estado baixou há menos do intervalo mínimo (60 min): um download por vez. Quatro rodadas fecham o ciclo de quatro estados; as outras duas sobram para repetir o que foi bloqueado. "Iniciar assim que possível se uma execução foi perdida" ligado. Roda `backend\.venv\Scripts\python.exe -m radar ciclo` na pasta `backend`. Um script `scripts/agendar_ciclo.ps1` cria e remove a tarefa. Criar a tarefa mexe no PC do usuário: só com o OK dele, e cada passo é reversível pelo mesmo script.

### Peças

- `core/ciclo.py` (sem I/O): `pendentes(ufs, ultimas_atualizacoes, dia)` devolve os estados na ordem acima; `deve_enviar_email(pendentes, ja_enviou_hoje, hora_local, hora_limite)` decide o envio.
- `servicos/ciclo.py`: junta o banco, `executar_coleta`, localização, matrículas e o e-mail; relógio e notificador entram por parâmetro.
- `cli/main.py`: o comando `ciclo [--dados-dir]`.
- `servicos/email.py` e o modelo do resumo: a linha opcional "Ficaram de fora".
- `AGENTS.md` e `README`: documentar o comando e o agendamento.

## Decisões minhas (o usuário pode trocar)

- Janela de 0h a 10h, com limite de 10h para o e-mail sair incompleto.
- Uma coleta manual por `--arquivo` conta como estado atualizado no dia.
- A ordem é pela última tentativa, não pela última coleta que deu certo.
- A linha "Ficaram de fora" entra na linha de saúde que o resumo já tem.
- O horário vem do fuso de São Paulo, não do PC.

## Como saber que está certo

Testes com relógio e downloader de mentira, sem rede: escolha da ordem; estado já coletado hoje é pulado; bloqueio não derruba a rodada e o mesmo estado volta na seguinte; e-mail sai uma vez só; e-mail incompleto depois do limite diz quais faltam; `--arquivo` conta; nada a fazer sai com 0. Teste real: uma rodada de `radar ciclo` com `RADAR_NOTIFICADOR=arquivo`, conferindo o `.eml`.
