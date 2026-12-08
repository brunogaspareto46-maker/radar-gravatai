# Radar Gravataí: sem servidor e sem custo

O Radar roda **no GitHub**, de graça, a cada 5 minutos. Quando a Câmara, a Prefeitura ou o Diário
Oficial publicam algo novo, uma **IA open source** (gpt-oss ou Llama, pela Groq, no plano gratuito)
lê, resume, dá uma nota de 1 a 5 e manda o alerta no seu Telegram.

Você não instala nada e não contrata servidor. Só cria três contas gratuitas: GitHub, Groq e um bot no Telegram.

## O que ele monitora

| Fonte | O que pega | Frequência |
|---|---|---|
| Câmara · documentos | Tudo que é protocolado: projetos, pedidos de informação, requerimentos, pautas, pareceres, vetos | 5 min |
| Câmara · notícias | Notícias oficiais da Câmara | 5 min |
| Diário Oficial do Município | Cada edição nova, separada ato por ato (decretos, portarias, dispensas…), com os destaques | 5 min |
| Prefeitura · notícias | Notícias oficiais da Prefeitura | 5 min |
| YouTube da Câmara | Sessões, comissões e transmissões | 5 min |
| Sites locais | Giro de Gravataí e O Repórter (só o que for de Gravataí) | 5 min |
| Seguinte | Pelo Google Notícias (o site bloqueia leitura direta) | 30 min |
| **Cachoeirinha** · Câmara, Prefeitura e PNCP | Documentos e notícias da Câmara, notícias da Prefeitura, licitações e contratos. Só no chat da redação, nunca no canal público | 5 a 30 min |
| PNCP · licitações e contratos | Pregões, dispensas, inexigibilidades e contratos de Gravataí | 30 min |
| Google Notícias | O que a imprensa publicou sobre Gravataí | 30 min |

Cores dos alertas: 🔴 5 = furo em potencial · 🟠 4 = matéria forte · 🟡 3 = vale acompanhar ·
⚪ 2 = rotina. Na primeira rodada o Radar só **memoriza** o que já existe. Daí em diante, avisa só do que for novo.

---

## Passo a passo (uns 20 minutos, tudo pelo navegador)

### 1. Bot do Telegram
1. No Telegram, abra o **@BotFather**, mande `/newbot` e escolha um nome (ex.: "Radar Sob Vigia").
2. Guarde o **token** que ele te dá (algo como `123456:ABC...`).
3. Abra a conversa com o seu bot e mande um **"oi"**. Se quiser os alertas num grupo da equipe,
   adicione o bot ao grupo e mande um "oi" lá também.

### 2. Chave da IA gratuita (Groq)
1. Entre em **console.groq.com** e crie a conta (não pede cartão).
2. Vá em **API Keys → Create API Key** e guarde a chave (começa com `gsk_`).

### 3. Repositório no GitHub
1. Crie uma conta em **github.com**, se ainda não tiver.
2. Clique em **New repository**. Dê um nome neutro (ex.: `radar-gravatai`), marque **Public** e crie.
   *O repositório precisa ser público para o GitHub Actions ser ilimitado e grátis. O código fica visível,
   mas as chaves não: elas ficam guardadas como segredos, que ninguém consegue ver.*
3. Envie os arquivos desta pasta pro repositório. O jeito mais fácil é me pedir, que eu envio daqui;
   o GitHub abre uma janela pra você entrar na sua conta. Também dá pra arrastar a pasta em
   **Add file → Upload files**, desde que a pasta `.github` vá junto.

### 4. Guardar as chaves no GitHub
No repositório, vá em **Settings → Secrets and variables → Actions → New repository secret** e crie:

| Nome | Valor |
|---|---|
| `TELEGRAM_TOKEN` | o token do BotFather |
| `IA_API_KEY` | a chave da Groq |

### 5. Descobrir o ID do chat
1. Na aba **Actions** do repositório, se aparecer um aviso, clique em **"I understand my workflows, go ahead and enable them"**.
2. Clique em **Descobrir ID do chat do Telegram → Run workflow → Run workflow**.
3. Quando terminar (bolinha verde), clique nele, depois em **descobrir → Listar chats**. Aparece o
   número de cada chat (o de grupo começa com `-`).
4. Volte em **Settings → Secrets → New repository secret** e crie `TELEGRAM_CHAT_RADAR` com esse número.

### 6. Ligar
Em **Actions → Radar Gravataí → Run workflow**. Pronto: daí em diante ele roda sozinho a cada 5 minutos.
A primeira rodada só memoriza. Os alertas começam quando sair algo novo.

---

## Bom saber
- **Atrasos:** o agendador do GitHub às vezes atrasa alguns minutos, principalmente em horário de pico.
  Na prática, os alertas chegam de 5 a 15 minutos depois da publicação.
- **Limites gratuitos da Groq:** se um modelo bater o limite do dia, o Radar passa pro próximo da lista
  (`gpt-oss-120b` → `llama-3.3-70b` → `gpt-oss-20b` → `llama-3.1-8b`). Se todos baterem,
  o alerta sai mesmo assim, só sem a análise.
- **Canal público (opcional):** crie o segredo `TELEGRAM_CHAT_PUBLICO` com o ID do canal (começa com -100). Ele recebe só título, resumo e link das notícias com nota 3+, sem ângulo nem manchete.
- **Fonte fora do ar:** se uma fonte falhar 3 vezes seguidas, o Radar avisa no Telegram e avisa de novo quando ela voltar.
- **Histórico:** cada rodada aparece na aba **Actions**. Se der erro, abra a rodada vermelha pra ver o motivo.
- **Agendamento:** o GitHub desliga agendamentos de repositórios parados há 60 dias. O Radar faz
  um commit automático por mês pra isso não acontecer.

## Ajustes (opcionais)
Em **Settings → Secrets and variables → Actions → aba Variables → New repository variable**:

| Variável | Exemplo | Para quê |
|---|---|---|
| `RELEVANCIA_MINIMA` | `3` | Receber menos alertas (padrão: 2) |
| `PUBLICO_RELEVANCIA_MINIMA` | `4` | Nota mínima para ir ao canal público (padrão: 3) |
| `PUBLICO_ASSINATURA` | `📡 Sob Vigia · @sobvigia` | Assinatura no fim de cada post do canal público |
| `FONTES_DESLIGADAS` | `google_noticias,youtube` | Desligar fontes |
| `GOOGLE_NEWS_BUSCAS` | `Gravataí,Câmara de Gravataí` | Buscas na imprensa |
| `SITES_LOCAIS` | `https://girodegravatai.com.br/feed/,https://outro.site/feed/` | Sites locais acompanhados (lista completa, separada por vírgula) |
| `IA_MODELOS` | `llama-3.3-70b-versatile` | Escolher os modelos da Groq |
| `IA_API_URL` | `https://openrouter.ai/api/v1` | Usar outro serviço gratuito compatível (a chave vai em `IA_API_KEY`) |

## Vigia de Compras
Um segundo robô, que roda a cada 3 horas e procura **indícios** nas compras das Prefeituras de Gravataí e
Cachoeirinha. Os alertas (🚩) vão só para o chat da redação, nunca para o canal público.

| Frente | Fonte | O que checa |
|---|---|---|
| Compras novas | PNCP (tempo real) | Preço estimado de cada item contra o que órgãos do RS pagaram; quando sai o resultado, preço homologado e empresa vencedora |
| Compras concluídas | LicitaCon, do TCE-RS (semanas de atraso) | Preço homologado, concorrente único, concorrentes com sócio ou endereço em comum, várias dispensas para a mesma empresa (fracionamento), dispensas emergenciais grandes |
| Empresas vencedoras | Receita Federal (BrasilAPI) e, com chave, Portal da Transparência | Empresa recém-aberta, capital social minúsculo perto do contrato, MEI com contrato grande, situação irregular, empresa punida |

**Preço de referência:** todo dia o Vigia monta um índice com os preços homologados de todos os órgãos do
RS no ano atual e no anterior (dados abertos do TCE-RS). Para cada item caro, ele acha compras parecidas,
pede à IA para confirmar que é o mesmo produto e compara com a mediana. Alerta quando o preço passa de 1,5x
a mediana em pelo menos 5 compras e a diferença passa de R$ 2 mil no item.

**Opcional, empresas punidas:** cadastre o e-mail em https://portaldatransparencia.gov.br/api-de-dados/cadastrar-email,
receba a chave e crie o segredo `TRANSPARENCIA_CHAVE`.

**Ajustes (aba Variables):** `COMPRAS_FATOR_ALERTA` (padrão `1.5`) e `COMPRAS_LIMITE_DISPENSA`
(limite da dispensa por valor do ano, padrão `62725.59`: atualize quando sair o decreto do ano).

Preço varia com quantidade, marca, frete e prazo. Todo 🚩 é ponto de partida para apurar, nunca matéria pronta.

## Estrutura do código
```
.github/workflows/radar.yml          agendamento no GitHub (a cada 5 min)
.github/workflows/vigia-compras.yml  Vigia de Compras (a cada 3 horas)
app/compras/                         índice de preços, PNCP, TCE-RS e checagem de empresas
.github/workflows/descobrir-chat.yml mostra o ID do chat do Telegram
app/radar_uma_vez.py                 uma rodada do Radar
app/radar/                           coletores de cada fonte
app/ia.py                            instruções da IA
app/llm_api.py                       conexão com a IA gratuita (Groq ou compatível)
app/estado.py                        memória do que já foi visto
```

### Bot só para o Vigia (opcional)
Crie outro bot no @BotFather, mande "oi" para ele e crie dois segredos: `VIGIA_TELEGRAM_TOKEN` (o token do
bot novo) e `VIGIA_TELEGRAM_CHAT` (o ID do seu chat; para conversa privada é o mesmo número do
`TELEGRAM_CHAT_RADAR`). Sem esses segredos, o Vigia usa o bot do Radar.
