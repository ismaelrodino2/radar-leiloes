# Vários estados e cidades escolhidas: design

- **Data:** 13/12/2026
- **Status:** aprovado pelo autor em 13/12/2026, com as **[proposta]** como estão.
- **Parte de:** [design do produto](2026-12-12-radar-leiloes-design.md). Vem depois da [localização](2026-12-13-localizacao-design.md).
- **Entrada:** conversa de brainstorming de 13/12/2026 e a leitura do código na pasta principal (commit `484d9ae`).

Como nas outras specs, **[decisão do autor]** marca o que o autor decidiu na conversa e **[proposta]** marca o que foi preenchido no design e pode ser corrigido.

## 1. Intenção

Hoje o Radar só olha o RS. O autor quer olhar também outros estados: no caso dele, **SP, MG e RS**. E dentro de cada estado só algumas cidades, não todas. Outra pessoa pode querer outros estados e outras cidades **[decisão do autor]**.

O objetivo é achar oportunidade onde o usuário compraria de verdade, sem ter que ler a lista inteira de cada estado.

**Cada pessoa tem o próprio Radar** (a própria instalação, o próprio banco). Não existe login nem conta: a escolha de estados e cidades é só mais uma parte da configuração, que continua com uma linha só **[decisão do autor]**.

## 2. Objetivos, não objetivos e anti-objetivos

**Objetivos**
- Na configuração, o usuário marca **um ou mais estados** e, em cada um, **as cidades** que quer. Estado com a lista de cidades vazia quer dizer todas as cidades daquele estado.
- As cidades vêm da **lista oficial de municípios do IBGE**: o usuário escolhe um nome da lista do estado, sem poder digitar um nome que não existe **[decisão do autor]**.
- O `coletar` baixa o CSV da Caixa de **cada estado marcado**.
- Todo lugar que hoje guarda ou compara cidade só pelo nome passa a levar o estado junto: o filtro de cidade, o ITBI por cidade, os lugares evitados e a busca de município nos mapas.

**Não objetivos (fica para depois)**
- Mapas de SP, MG ou de qualquer estado fora o RS. A nota de localização desses estados fica "não verificado" até alguém fazer o levantamento de cada estado (ver `docs/` e a memória do projeto sobre expansão).
- Particularidades locais de cada estado (ITBI oficial de cada cidade, regras de leilão diferentes, enchente). Cada estado terá o seu levantamento, como o RS teve.
- Contas, login ou vários usuários no mesmo Radar.
- Outras fontes além da Caixa.

**Anti-objetivos (seria fracasso mesmo funcionando)**
- Um imóvel de um estado ser tratado como se fosse de outro, por ter uma cidade com o mesmo nome (há "Bom Jesus" no RS e em outros estados, "Triunfo" no RS e em PE).
- Uma falha no download de um estado marcar os imóveis de **outro** estado como "saíram da lista".
- A Caixa bloquear o Radar porque ele passou a baixar vários arquivos seguidos.
- Um imóvel de SP aparecer com nota de localização ruim ou zero só porque não há mapa de SP.
- Um erro de digitação fazer uma cidade sumir do radar sem ninguém avisar (é o motivo da lista do IBGE).

## 3. Restrições

- O `core` não importa banco, HTTP nem framework (regra do projeto). A lista de municípios chega ao `core` como dado.
- O download da Caixa tem rate limit e User-Agent identificável. Hoje: no mínimo 60 minutos entre tentativas, contando as que falharam. Baixar o mesmo arquivo duas vezes seguidas já devolveu HTTP 302.
- A página do Radar não calcula regra de negócio, só mostra o que a API devolve.
- Testes não acessam a Caixa nem o IBGE.
- O repositório é público. A lista de municípios do IBGE é dado público e pode ser versionada.

## 4. Abordagens consideradas

Como o usuário escolhe as cidades:

1. **Texto livre com o estado** ("Campinas – SP"). É o mais simples, mas um erro de digitação faz a cidade sumir em silêncio.
2. **Lista oficial de municípios do IBGE** (escolhida). O Radar guarda todos os municípios do Brasil, por estado, e o usuário escolhe da lista. Não tem como errar o nome, e dá para escolher uma cidade que hoje não tem imóvel na Caixa (para ser avisado quando aparecer um). Custa baixar a lista uma vez e casar o nome do IBGE com o jeito que a Caixa escreve.
3. **Só as cidades que já apareceram no CSV da Caixa.** Não precisa de dado novo, mas a lista fica vazia antes da primeira coleta de um estado novo, e uma cidade sem imóvel hoje não pode ser escolhida.

O autor escolheu a **2** **[decisão do autor]**.

## 5. Como funciona

### 5.1 Lista de municípios **[proposta]**

- Um script (em `backend/scripts/`) baixa uma vez a lista da API de localidades do IBGE (`servicodados.ibge.gov.br/api/v1/localidades/municipios`) e grava um arquivo versionado no backend, com código IBGE (7 dígitos), nome e UF de cada município.
- O arquivo é lido por um adapter. O `core` recebe a lista pronta.
- Para casar com a Caixa, os nomes são comparados com a mesma normalização que o Radar já usa (sem acento, sem diferença de maiúsculas, sem apóstrofo), **sempre dentro do mesmo estado**.
- Quando uma cidade do CSV da Caixa não casa com nenhum município do estado, a coleta avisa (no relatório da coleta e no log), e o imóvel continua guardado. Quem constrói decide se precisa de uma pequena tabela de apelidos (ex.: grafias antigas) a partir do que aparecer nos CSVs reais.

### 5.2 Configuração

- O campo `cidades` (lista de nomes) dá lugar a **estados com cidades**: para cada UF marcada, a lista de municípios escolhidos, guardados pelo código IBGE **[proposta]**.
- Lista vazia num estado quer dizer todas as cidades dele **[decisão do autor]**.
- Pelo menos um estado tem que estar marcado. Sem estado, a configuração é recusada com erro de validação **[proposta]**.
- Os estados oferecidos são as 27 UFs, porque a Caixa publica um CSV por UF **[proposta]**.
- No `preferencias.toml` **[proposta]**:

  ```toml
  [preferencias.estados]
  RS = ["Porto Alegre", "Canoas"]
  SP = []          # vazio = todas as cidades de SP
  MG = ["Belo Horizonte"]
  ```

  O `configurar` troca cada nome pelo código IBGE e recusa, com mensagem clara, um nome que não existe naquele estado. O formato antigo (`cidades = [...]`) passa a dar erro que explica o novo.
- `GET /configuracao` devolve, para cada estado marcado, as cidades com código e nome. Uma rota nova devolve os municípios de uma UF, para a página sugerir enquanto o usuário digita **[proposta]**.
- **Migração:** a configuração gravada hoje vira `RS` com as cidades atuais. "Porto Alegre" vira Porto Alegre – RS. Se uma cidade gravada não casar com a lista do IBGE, a migração para com uma mensagem que diz qual é.

### 5.3 ITBI por cidade

- A chave passa a ser o município (código IBGE), não o nome. No TOML, a chave é `"Porto Alegre - RS" = 3` **[proposta]**.
- A migração põe RS nas chaves que já existem.

### 5.4 Coleta

- O `coletar` baixa um CSV por estado marcado, um depois do outro, com uma **pausa entre os downloads** (proposta: 60 segundos) **[proposta]**.
- O intervalo mínimo de 60 minutos passa a contar **por estado**: cada estado tem a própria última tentativa **[proposta]**.
- Cada estado tem **as próprias versões e o próprio registro de coleta**. A comparação "entrou / saiu / mudou" de um estado só olha os imóveis **daquele estado**. Uma falha em SP não mexe em nada do RS **[proposta]**.
- O `coletar --arquivo` descobre o estado pela coluna UF do próprio CSV. Um CSV com mais de uma UF é recusado **[proposta]**.
- Um estado desmarcado não é baixado. Os imóveis dele ficam no banco e não são marcados como "saíram". No funil, eles reprovam com o motivo "estado fora da lista" (5.5), do mesmo jeito que hoje um imóvel de uma cidade fora da lista reprova por cidade. Como ninguém baixa o estado, ele não gera "entraram", "saíram" nem queda de preço no e-mail. Se o estado for marcado de novo, a próxima coleta compara com o que estava guardado, como sempre **[proposta]**.
- **Bloqueio.** Se o download de um estado for bloqueado (HTTP 302, ou qualquer resposta que hoje já conta como bloqueio), a rodada **para ali**: os estados que faltam não são tentados e ficam registrados como adiados. O bloqueio provavelmente vale para o IP, e não só para o arquivo. Por isso a próxima tentativa de **qualquer** estado só sai depois de 60 minutos contados a partir do bloqueio. Uma falha que não é bloqueio (CSV inválido, erro de banco) não para os outros estados **[proposta]**.
- **Número do imóvel.** O número da Caixa continua sendo a chave do imóvel: a página de detalhe da Caixa usa só o número, o que indica que ele é único no Brasil. Por segurança, se chegar um número que já está guardado com outra UF, a coleta daquele estado falha com um erro claro e não grava nada, em vez de misturar os dois imóveis **[proposta]**.
- **Saúde do Radar.** O aviso de coleta parada e o e-mail diário passam a olhar **cada estado marcado**: o Radar só está saudável se todos os estados estão. O aviso diz qual estado está parado e desde quando. O comando `coletas` e a página mostram a UF de cada coleta **[proposta]**.
- O arquivo baixado passa a se chamar `Lista_imoveis_<UF>.csv`, e a URL é montada a partir da UF.

### 5.5 Funil

- A regra de cidade passa a olhar **UF + município**: o imóvel passa se a UF dele está marcada e, quando a lista daquele estado não está vazia, se a cidade dele está na lista.
- Imóvel de estado não marcado reprova com motivo próprio ("estado fora da lista") **[proposta]**.

### 5.6 Localização e lugares evitados

- A busca de município nos mapas recebe a UF. Imóvel de um estado sem mapa carregado nunca é medido no mapa de outro estado: todos os sinais ficam "não verificado", nunca zero.
- `lugares_evitados` ganha a UF. As linhas que já existem recebem RS. Os botões "nunca mais esta cidade/este bairro" mandam a UF do imóvel.

### 5.7 Na página do Radar

Nas Configurações, o campo de texto "Cidades" dá lugar a:

```
Estados e cidades
[x] RS   Porto Alegre ×  Canoas ×   [digite uma cidade do RS…]
[x] SP   (todas as cidades)          [digite uma cidade de SP…]
[x] MG   Belo Horizonte ×            [digite uma cidade de MG…]
[ ] SC
…
```

- As cidades são escolhidas de uma lista que a API devolve, filtrada enquanto o usuário digita. Não existe campo livre.
- O ITBI por cidade usa a mesma escolha de cidade.
- Na lista de imóveis e no detalhe, a cidade aparece com a UF ("Campinas – SP").
- O e-mail diário também mostra a UF junto da cidade.

## 6. Encaixe no código **[proposta]**

- `core/preferencias.py`: `Preferencias.cidades` vira um mapa de UF para conjunto de códigos IBGE; `ParametrosCusto.itbi_por_cidade` passa a ser por município.
- `core/funil.py`: regra de cidade com UF e o motivo novo.
- `adapters/download_caixa.py`: URL por UF.
- `servicos/coleta.py` e `adapters/banco/repositorio.py`: versão, última tentativa e comparação por UF; `versoes_csv` e `coletas` ganham a coluna `uf`.
- `adapters/configuracao.py`, `api/esquemas.py` e `api/app.py`: formato novo, rota de municípios.
- `adapters/mapas/consultas.py` (`municipio_por_nome`) e `core/geocodificacao.py` (`chave_cidade`, que hoje corta o " - RS"): com UF.
- `lugares_evitados`: coluna `uf`.
- `core/estado.py` (`saude_do_radar`), `servicos/email.py` e o comando `coletas`: saúde e coletas por estado.
- Extensão: `telas/Configuracoes.tsx` e onde a cidade aparece.
- Migrações do Alembic para o que muda no banco (o plano 14 as divide em três, uma por etapa).

## 7. Deixado para quem constrói

- O nome e o formato exatos do arquivo de municípios.
- A tabela de apelidos Caixa → IBGE, se os CSVs reais mostrarem que precisa.
- O componente exato da página (combobox do shadcn/ui ou parecido), dentro do tema neutro.
- A ordem dos planos. A sugestão é: (1) municípios do IBGE e a configuração com UF, (2) coleta por estado, (3) funil, localização e lugares evitados com UF, (4) a tela.

## 8. Riscos

- **Nome diferente entre a Caixa e o IBGE.** Uma cidade escolhida pode nunca casar com o CSV. Mitigação: o aviso na coleta (5.1).
- **Bloqueio da Caixa** com vários downloads. Mitigação: a pausa entre estados e o intervalo por estado. Se mesmo assim der 302, aumentar a pausa.
- **Volume.** O CSV de SP é bem maior que o do RS. A coleta e a etapa 1 devem continuar rápidas, mas isso ainda não foi medido.
