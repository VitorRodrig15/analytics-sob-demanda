# Analytics sob Demanda: Data Q&A Copilot

Sistema multi-agente de analytics conversacional com RAG, desenvolvido para o
**Plano de Treinamento Técnico Corporativo** da DELL ("Designing Multi-Agent
Systems", de Victor Dibia). Projeto: **Analytics sob Demanda (Business Data Q&A)**.

**Início:** 22/10/2026 · **Conclusão:** 10/12/2026 · **Status:** ✅ projeto concluído (E1 a E7 e apresentação final)

## Materiais do projeto

| Material | Para quem | Onde |
|---|---|---|
| Manual de uso (PDF, 22 páginas): como perguntar, métricas, mensagens do sistema e o fluxo dos agentes | Usuário final (gestor) | [`docs/manual/Manual_de_Uso_Assistente_de_Dados.pdf`](docs/manual/Manual_de_Uso_Assistente_de_Dados.pdf) |
| Apresentação final (18 slides em HTML): problema da Vortex, dados da empresa, fluxo dos agentes, demonstrações reais e resultados | Banca e gestores | [`apresentacao_final.zip`](docs/apresentacoes/apresentacao_final/apresentacao_final.zip) (baixe, descompacte e abra o HTML) |
| Relatórios de avaliação e datasets com valores conferidos no banco | Time técnico | [`docs/avaliacao/`](docs/avaliacao/) |
| Histórico das 7 entregas semanais | Time técnico | [`docs/entregas/`](docs/entregas/) |
| Passo a passo para rodar do zero | Quem for instalar | [Como rodar o projeto](#como-rodar-o-projeto) |

## Demonstração

Pergunta feita no chat (Chainlit), respondida pelo grafo multi-agente com as
fontes do dicionário semântico usadas na resposta:

![Demonstração do sistema multi-agente respondendo no chat](docs/assets/demo_multiagente.gif)

## O problema de negócio

A **Vortex Marketplace**, um marketplace B2C brasileiro fictício (8.000
vendedores, 120.000 pedidos/mês), depende hoje do time de BI para qualquer
análise fora dos dashboards prontos. O time recebe 60+ solicitações ad-hoc por
semana, com 15 dias de espera média, e diferentes analistas calculam métricas
como *ticket médio* e *churn* de formas divergentes.

O objetivo deste projeto é construir um **Copilot de Analytics** que permita a
um gestor de negócio perguntar em linguagem natural (ex.: *"qual a taxa de
churn de vendedores por região no último trimestre?"*) e receber uma resposta
correta, com a métrica calculada de forma consistente e a visualização certa —
sem escrever SQL.

## A solução: 5 agentes especializados + RAG

| Agente | Responsabilidade |
|---|---|
| **Orquestrador** | Recebe a pergunta, identifica a intenção e coordena o fluxo |
| **Semântico / RAG** | Busca no banco vetorial as definições oficiais de métricas, tabelas e exemplos de SQL |
| **Gerador de SQL** | Traduz a intenção + contexto do RAG em uma query SQL segura |
| **Validador e Segurança** | Garante que a query é somente leitura, usa só as tabelas de negócio, as datas e os filtros que a pergunta pediu |
| **Execução e Resposta** | Roda a query com um usuário só de leitura, formata os números e escreve a resposta |

O fluxo é um **workflow condicional com loop de correção**: se o SQL falhar na
validação ou na execução, o erro volta para o Gerador de SQL corrigir (até 3
tentativas), em vez de o sistema simplesmente falhar.

**Memória de conversa.** Antes do Orquestrador, o nó `memoria` lê os últimos 3
turnos da conversa e transforma continuações como "E no Sudeste?" numa pergunta
completa ("Qual foi a receita de 2017 no Sudeste?"). As conversas ficam no
schema `chat` do Postgres, fora dos agentes: a API carrega e grava, e o chat
permite começar uma conversa nova ou apagar a atual.

## Skills: regras fixas tiradas da LLM

Cada skill é uma pasta em `scripts/agents/skills/<nome>/` com um `SKILL.md`
(por que existe, regras e a instrução enviada ao agente) e o código que aplica
a regra sem chamar a LLM. Cada uma nasceu de um erro visto na avaliação com a
LLM real.

| Skill | Onde atua | O problema que resolve |
|---|---|---|
| `continuidade` | Memória (antes do Orquestrador) | "E no Sudeste?" chegava sozinho e virava pedido de esclarecimento; agora vira pergunta completa usando a conversa (região, período e recorte por regra; referências como "disso" pela LLM) |
| `periodo` | Gerador de SQL | A mesma pergunta dava valores diferentes porque a LLM escolhia as datas; agora o código fixa as datas (sem período citado: jan/2017 a ago/2018) |
| `recorte` | Gerador de SQL | Pedido de valor total voltava agrupado; o código decide entre total e "por grupo" (inclusive "todos os meses"), e a soma pedida junto é calculada pelo código |
| `consulta_pronta` | Gerador de SQL | Pergunta simples sobre uma métrica do dicionário usa o SQL já validado, sem LLM |
| `campo_existe` | Semântico / RAG | Dado que a base não tem (CNPJ, CPF, telefone...) era "inventado"; agora a resposta avisa e sugere o que existe |
| `metrica_indisponivel` | Semântico / RAG | Margem, lucro, CMV e ROI precisam de custo, que a base não tem; responde sem tentar SQL |
| checagem de período | Validador | Reprova o SQL que não usa as datas resolvidas pela skill `periodo` |
| `filtros` | Validador | Reprova filtro que a pergunta não pediu (ex.: região copiada de outro exemplo) e também região pedida que ficou fora do SQL (a resposta sairia como o total) |
| formatação | Resposta | Números chegam à LLM já no padrão brasileiro (R$, milhar, 2 casas) |
| `conferencia` | Resposta | Todo número do texto precisa estar no resultado do banco; se não estiver, a LLM refaz uma vez |
| `resposta_simples` | Resposta | Resultado de um valor só vira frase montada pelo código, sem LLM |

## Resultados da avaliação (E7)

A avaliação roda o grafo de verdade (LLM, embeddings e banco) sobre 22
perguntas com valores conferidos direto no banco
([`docs/avaliacao/dataset.jsonl`](docs/avaliacao/dataset.jsonl)), 3 vezes cada,
e confere valor, intenção, texto e estabilidade entre as execuções.

| | Antes das skills | Depois |
|---|---|---|
| Respostas corretas | 55 de 66 | **66 de 66** |
| Tempo médio por pergunta | 16,3s | **6,4s** |
| Tempo nas perguntas simples | 10,8s | **2,7s** |

**Nova rodada em 16/12/2026, no código atual** (depois da memória, das regras
novas e das correções da avaliação do supervisor): **66 de 66** de novo, com
tempo médio de 8,2s. Tempo médio por etapa: Orquestrador 1,65s · Semântico/RAG
0,66s · Gerador de SQL 2,99s · Validador 0,00s · Execução e Resposta 4,07s.
Relatório completo em [`docs/avaliacao/relatorio.md`](docs/avaliacao/relatorio.md).
Além disso, 335 testes automatizados (pytest, sem chamar a LLM) protegem as
regras, as rotas e as skills.

**Memória de conversa:** 9 conversas de 2 ou 3 turnos
([`docs/avaliacao/conversas.jsonl`](docs/avaliacao/conversas.jsonl)), 3 vezes
cada, conferindo a resposta do último turno.

| | Sem memória | Com memória |
|---|---|---|
| Respostas corretas no último turno | 6 de 27 | **27 de 27** |

As 6 que já acertavam sem memória são as trocas de assunto (o último turno já é
uma pergunta completa). Relatório em
[`docs/avaliacao/relatorio_conversas.md`](docs/avaliacao/relatorio_conversas.md).

**Bateria de analistas:** 30 perguntas no estilo de um time de BI (meses com
soma, recortes com total, cruzamentos, rankings, comparações e continuações),
com valores calculados direto no banco
([`docs/avaliacao/analistas.jsonl`](docs/avaliacao/analistas.jsonl)). A
primeira rodada deu **20 de 30** e expôs 4 falhas de regra fixa, corrigidas no
mesmo dia. É o teste mais próximo de perguntas novas: as regras não saíram
dele, ao contrário das 22 perguntas acima.

**Placar final em 16/12/2026:** 32 perguntas (as 30 mais 2 casos da avaliação
do supervisor: categorias com total, mais de 50 grupos, e as 10 cidades de
maior receita), 3 vezes cada, no código atual: **78 de 96 (81%)**. 24 das 32
perguntas acertaram as 3 vezes. As 18 falhas, por causa:

| Causa | Falhas | Perguntas |
|---|---|---|
| Estado ou cidade do vendedor no lugar do cliente (**corrigida**) | 6 | top 5 estados, top 10 cidades |
| Cruzamento de duas dimensões (região e mês) | 3 | receita por região e por mês |
| Pedidos sem o filtro de entregues (299 em vez de 283) | 2 | pedidos de SP por mês |
| Crescimento certo (141,13%), sem os valores dos dois anos | 2 | crescimento 2018 x 2017 |
| Mês a mês 2018 x 2017 montado errado pela LLM | 2 | cada mês de 2018 contra 2017 |
| Continuação "E só no Sudeste?" esgotou as tentativas | 2 | meses de 2018, depois o Sudeste |
| Linha de total com UNION (duas instruções, recusada) | 1 | faturamento mensal com total |

A causa maior foi corrigida no mesmo dia com uma regra fixa (skill `filtros`:
sem falar em vendedor, estado e cidade são do cliente). As duas perguntas
fizeram 6 de 6 na nova rodada, e o placar passa para **84 de 96 (88%)**; as 22
perguntas principais continuaram certas.

Nenhuma falha deu número errado como se fosse certo por causa de corte ou de
período: a soma das 73 categorias acertou 3 de 3. Relatório em
[`docs/avaliacao/relatorio_analistas.md`](docs/avaliacao/relatorio_analistas.md).
O que ficou em aberto está em [Limites e próximos passos](#limites-e-próximos-passos).

## Limites e próximos passos

O que a avaliação mostrou que ainda não está resolvido:

| Limite | Exemplo | Próximo passo |
|---|---|---|
| Agrupar por duas dimensões ao mesmo tempo | "Receita por região e por mês": o Gerador inventa colunas | Skill de recorte com mais de uma dimensão e exemplo de SQL no dicionário |
| Filtro de pedidos entregues | Às vezes esquecido, e o Validador não pega | Validador exigir o filtro nas métricas que pedem |
| Perguntas de CPF | Vão para "fora de escopo" em vez de "dado inexistente" | Ajustar o Orquestrador |
| Resultado grande | "Margem por categoria" às vezes estoura o limite de tokens; a resposta mostra só as 50 primeiras linhas (com aviso) | Resumir o resultado antes de enviar à LLM |
| Perguntas novas | A bateria de analistas, que não originou as regras, dá 88% (84 de 96) | Atacar as causas restantes da tabela acima |

Limites de desenho: os datasets de avaliação são pequenos (fecham os erros
conhecidos, não provam que não haverá novos); a memória usa só os últimos 3
turnos; perguntas complexas ainda dependem da LLM (cerca de 10 s); a primeira
chamada de embeddings após um tempo parado é mais lenta; não há login por
usuário nem gráficos na resposta.

## Stack técnico

| Camada | Tecnologia | Por quê (resumo — detalhes no [README da E1](docs/entregas/E1/README.md)) |
|---|---|---|
| Orquestração de agentes | **LangGraph** | Fluxo precisa ser controlado passo a passo, com loop de correção explícito — não autonomia aberta entre agentes |
| Dados + banco vetorial | **PostgreSQL + pgvector** | Dados de negócio e embeddings no mesmo banco, simplificando a infraestrutura |
| LLM | **nemotron-3-nano** (`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning`), via NVIDIA NIM | Substituiu o GPT-OSS-20B em 18/11, quando ele saiu do ar; respostas passaram de 130–180s para poucos segundos |
| Embeddings | **NVIDIA NIM** (`nemotron-3.5-embed-1b`, 1024 dim) | O modelo originalmente previsto foi descontinuado em 25/08/2026; este foi escolhido após teste comparativo — ver [E2](docs/entregas/E2/README.md) |
| API | **FastAPI** | Recebe a pergunta, orquestra os agentes, devolve a resposta |
| Interface | **Chainlit** | Chat para o gestor; fala com a API por HTTP e mostra as fontes usadas |
| Ambiente | **Docker** (PostgreSQL + Python) | Ambiente reprodutível, sem instalação manual |

## Dataset

**Olist Brazilian E-Commerce** (Kaggle), 2016–2018: 99.441 pedidos reais de um
marketplace brasileiro, em 9 tabelas relacionais. Simula bem o cenário da
Vortex. Detalhes da análise de qualidade e da limpeza em
[docs/entregas/E2](docs/entregas/E2/README.md).

> Os arquivos brutos **não estão neste repositório** (o Kaggle não permite
> redistribuição). Veja [Como rodar o projeto](#como-rodar-o-projeto) para
> baixá-los.

## Entregas semanais

O projeto segue um cronograma de 7 entregas evolutivas + apresentação final
(22/10 a 12/12). Cada entrega concluída tem uma pasta própria em
`docs/entregas/`, com o relatório da semana e as evidências (relatórios
gerados, exemplos de execução, prints de resultado).

| # | Entrega | Período | Status | Pasta |
|---|---|---|---|---|
| E1 | Planejamento e Design do Sistema | 22/10 – 24/10 | ✅ Concluída | [docs/entregas/E1](docs/entregas/E1/README.md) |
| E2 | Infraestrutura e Ingestão de Dados | 27/10 – 31/10 | ✅ Concluída | [docs/entregas/E2](docs/entregas/E2/README.md) |
| E3 | Pipeline RAG Funcional | 03/11 – 07/11 | ✅ Concluída | [docs/entregas/E3](docs/entregas/E3/README.md) |
| E4 | Primeiro Agente Funcional | 10/11 – 14/11 | ✅ Concluída | [docs/entregas/E4](docs/entregas/E4/README.md) |
| E5 | Sistema Multi-Agente Orquestrado | 17/11 – 21/11 | ✅ Concluída | [docs/entregas/E5](docs/entregas/E5/README.md) |
| E6 | API e Interface do Usuário | 24/11 – 28/11 | ✅ Concluída | [docs/entregas/E6](docs/entregas/E6/README.md) |
| E7 | Testes, Avaliação e Documentação | 01/12 – 05/12 | ✅ Concluída | [docs/avaliacao](docs/avaliacao/relatorio.md) |
| — | Apresentação Final | 08/12 – 12/12 | ✅ Concluída | [docs/apresentacoes/apresentacao_final](docs/apresentacoes/apresentacao_final/apresentacao_final.zip) |

## Estrutura do repositório

```
├── docker-compose.yml, Dockerfile   → ambiente (PostgreSQL + pgvector + Python)
├── requirements.txt                 → dependências Python
├── sql/                             → scripts SQL dos schemas dw (dados), rag (conhecimento) e chat (conversas)
├── knowledge/                       → dicionário semântico (métricas, regras, tabelas, exemplos de SQL)
├── scripts/                         → pipeline completo (ver subpastas abaixo)
│   ├── agents/                      → os 5 nós do grafo multiagente (E5): orquestrador, semântico/RAG,
│   │                                  gerador de SQL, validador, execução e resposta + grafo.py/grafo_routing.py
│   │   └── skills/                  → as 11 skills (SKILL.md + código de cada regra fixa)
│   ├── tools/                       → ferramentas usadas pelos agentes (busca vetorial, consulta ao banco)
│   ├── interface/                   → API REST (FastAPI), frontend (Chainlit) e conversas.py (memória, schema chat)
│   ├── ingestao/                    → carga do banco e pipeline de embeddings do RAG (E2/E3)
│   ├── legado/                      → agente da E4 (tool-calling livre), superado pelo grafo da E5
│   └── testes_manuais/              → scripts de avaliação que rodam a LLM de verdade (não são pytest)
├── tests/                           → testes automatizados (pytest), sem chamar a LLM
├── docs/                            → relatórios gerados pelos scripts + pasta entregas/ com o histórico semanal
│   ├── avaliacao/                   → datasets de avaliação (perguntas, conversas, analistas) e relatórios
│   ├── manual/                      → manual de uso em PDF (e o HTML de origem)
│   ├── apresentacoes/apresentacao_final/ → apresentação final (HTML, GIF e .zip para download)
│   └── assets/                      → GIF de demonstração
└── data/                            → dados brutos e processados (fora do Git, ver .gitignore)
```

## Como rodar o projeto

**1. Pré-requisitos:** Docker Desktop e uma chave de API da NVIDIA (gratuita em
[build.nvidia.com](https://build.nvidia.com)).

**2. Configurar o ambiente:**

```bash
copy .env.example .env
docker compose up -d --build
```

No `.env`, preencha **dois** valores:

| Variável | O que colocar |
|---|---|
| `NVIDIA_API_KEY` | a sua chave da NVIDIA |
| `AGENT_DB_PASSWORD` | uma senha qualquer, escolhida por você, para o usuário `agente_leitura` (o usuário só de leitura que os agentes usam para consultar o banco) |

Não é preciso editar `sql/agent_readonly_role.sql`: o passo 4 aplica a senha
do `.env` nesse usuário. Se mudar a senha depois, rode o passo 4 de novo.

**3. Baixar o dataset** (requer conta no Kaggle). Escolha um dos dois jeitos:

- pelo navegador: baixe o zip em
  [kaggle.com/datasets/olistbr/brazilian-ecommerce](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce)
  e extraia os 9 CSVs direto em `data/raw/olist/`;
- pelo Python da sua máquina (fora do Docker), com `pip install kagglehub`:

```python
import kagglehub
path = kagglehub.dataset_download("olistbr/brazilian-ecommerce")
print(path)  # pasta onde ficaram os CSVs
```

Depois copie os 9 CSVs dessa pasta para `data/raw/olist/`.

**4. Criar o schema `dw` e o usuário de leitura dos agentes**, já com a senha
do `.env` (o `rag_schema.sql` é aplicado sozinho pelo `embed_chunks.py` no
passo seguinte, mas o `dw` e o usuário não):

```bash
docker compose exec app python -c "
import os, psycopg
from psycopg import sql
url = os.environ['DATABASE_URL'].replace('+psycopg', '')
with psycopg.connect(url) as conn, conn.cursor() as cur:
    cur.execute(open('sql/dw_schema.sql').read())
    cur.execute(open('sql/agent_readonly_role.sql').read())
    cur.execute(sql.SQL('ALTER ROLE agente_leitura PASSWORD {}').format(sql.Literal(os.environ['AGENT_DB_PASSWORD'])))
"
```

**5. Rodar o pipeline completo**, na ordem (detalhes de cada passo nos READMEs
de cada entrega):

```bash
docker compose exec app python scripts/ingestao/profile_data.py        # E2 — perfil de qualidade
docker compose exec app python scripts/ingestao/load_dw.py              # E2 — limpeza e carga
docker compose exec app python scripts/ingestao/validate_knowledge.py   # E2 — valida os SQLs do dicionário
docker compose exec app python scripts/ingestao/build_chunks.py         # E2 — divide o dicionário em chunks
docker compose exec app python scripts/ingestao/embed_chunks.py         # E2 — gera os embeddings
docker compose exec app python scripts/ingestao/validate_ingestion.py   # E2 — valida a ingestão
docker compose exec app python scripts/agents/grafo.py "qual foi a receita de 2017?"  # E5 — pergunta ao sistema multi-agente (arquitetura final)
```

Opcional, só para comparar com as entregas anteriores: estes dois scripts
**não fazem parte da arquitetura final** (o grafo de `scripts/agents/` não usa
nenhum deles).

```bash
docker compose exec app python scripts/ingestao/rag_pipeline.py "qual o ticket médio?"  # E3 — pipeline RAG, sem agentes
docker compose exec app python scripts/legado/agent.py "qual foi a receita de 2017?"     # E4 — agente único com tool calling
```

**6. Subir a API e o chat (E6):**

```bash
docker compose exec app uvicorn api:app --host 0.0.0.0 --port 8000 --app-dir scripts/interface
docker compose exec -e DATABASE_URL= app chainlit run scripts/interface/chainlit_app.py --host 0.0.0.0 --port 8001
```

Os dois comandos ficam rodando: use um terminal para cada. Depois, abra
`http://localhost:8001` (chat) ou `http://localhost:8000/docs` (Swagger, para
testar a API pelo navegador). Para testar a API direto pelo terminal:

```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/perguntar -H "Content-Type: application/json" -d "{\"pergunta\": \"Qual foi a receita de 2017?\"}"
```

No PowerShell, o equivalente ao segundo comando é:

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/perguntar -ContentType "application/json" -Body '{"pergunta": "Qual foi a receita de 2017?"}'
```

**Conversa com memória.** Sem `conversa_id`, cada pergunta é tratada sozinha.
Para o sistema entender continuações, crie uma conversa e mande o id junto
(o schema `chat` é criado sozinho na primeira chamada):

```powershell
$conversa = Invoke-RestMethod -Method Post -Uri http://localhost:8000/conversas
$corpo = @{ pergunta = "Qual foi a receita de 2017?"; conversa_id = $conversa.id } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/perguntar -ContentType "application/json" -Body $corpo
$corpo = @{ pergunta = "E no Sudeste?"; conversa_id = $conversa.id } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/perguntar -ContentType "application/json" -Body $corpo
```

A segunda resposta traz `pergunta_interpretada`: "Qual foi a receita de 2017 no
Sudeste?". As outras rotas:

| Rota | O que faz |
|---|---|
| `POST /conversas` | cria uma conversa e devolve o `id` |
| `GET /conversas` | lista as conversas (mais recentes primeiro) |
| `GET /conversas/{id}` | mostra a conversa com todas as mensagens |
| `DELETE /conversas/{id}` | apaga a conversa e as mensagens |

No chat, cada aba aberta já começa uma conversa. Comandos: `/nova` começa outra
conversa (a anterior continua salva) e `/limpar` apaga a conversa atual e começa
outra. O botão de lápis no canto de cima faz o mesmo que `/nova`. Quando a pergunta é reescrita, a resposta mostra "Entendi como: ...".

**7. Testes e avaliação (E7):**

```bash
docker compose exec app python -m pytest                                   # 335 testes, sem LLM
docker compose exec app python scripts/testes_manuais/avaliar_agentes.py   # avaliação com a LLM real (3 execuções por pergunta)
docker compose exec app python scripts/testes_manuais/avaliar_conversas.py                 # memória: conversas com a LLM real
docker compose exec app python scripts/testes_manuais/avaliar_conversas.py --sem-memoria   # linha de base, só o último turno
```

> Com o GPT-OSS-20B, usado até a E3, cada chamada à LLM levava de 130 a 180
> segundos ([docs/entregas/E3](docs/entregas/E3/README.md)). Com o modelo
> atual, uma pergunta leva em média 6,4s no grafo completo.

## Atualizações

Melhorias feitas depois das entregas, a partir de revisões do projeto.

**16/12/2026: documentação e manutenção.** Fechando os pontos menores da avaliação: a E6 passou a "concluída", com o que ficou em aberto (início automático e CORS); os READMEs da E4 e da E5 apontam para a apresentação final, já que as apresentações de cada entrega não ficam no repositório; a E1 ganhou uma nota com o que mudou desde o diagrama (memória, sem gráfico, sem etapa de intenção analítica, modelo trocado); o `requirements.txt` fixa as versões que rodam hoje (`==`); e os testes passam também sem a variável `NVIDIA_API_KEY` (o `conftest.py` usa uma chave falsa, já que nenhum teste chama a LLM).

**16/12/2026: placar novo e local do cliente.** As 22 perguntas rodaram de novo no código atual (66 de 66) e a bateria de analistas ganhou placar final (78 de 96; ver [Resultados](#resultados-da-avaliação-e7)). A maior causa de falha, estado e cidade do vendedor no lugar do cliente, virou regra na skill `filtros`: sem falar em vendedor, o Validador recusa `seller_state`, `seller_city` e `seller_region` e indica a coluna do cliente. Placar da bateria: 84 de 96. Testes: 335.

**16/12/2026: correções da avaliação do supervisor.** A avaliação externa apontou respostas erradas sem aviso; quatro foram corrigidas:

- *Corte em 50 linhas.* A consulta vinha com `LIMIT 50`, e a soma pedida usava só essas linhas: "receita por categoria em 2018 e o total" (73 categorias) dava um total 36% abaixo do real. Agora a execução lê até 5.000 linhas, soma todas e só depois corta em 50 para a LLM, que avisa "50 de 73". Com o resultado acima de 5.000 linhas, a resposta diz que a soma não pôde ser calculada. Conferido com o modelo real: total de R$ 7.218.125,12, igual à receita de 2018.
- *Crescimento entre anos.* "Quanto a receita cresceu de 2017 para 2018?" comparava 2017 inteiro com jan a ago de 2018. A skill `periodo` agora corta os dois anos em jan a ago (`resolver_comparacao`), e o Validador recusa o SQL que não usar os mesmos meses.
- *Modelo reserva.* Se o modelo principal estiver indisponível (503, modelo retirado, timeout), a mesma chamada vai para `LLM_MODEL_RESERVA` (`scripts/agents/cliente_llm.py`). Conferido derrubando o modelo principal.
- *`/health` de verdade.* Antes respondia "ok" sem olhar o banco; agora consulta os dados (schema `dw`, role de leitura) e as conversas (schema `chat`) e responde 503 quando algum falha.

Junto veio um ajuste: uma coluna com o mesmo valor em todas as linhas (total da janela, `SUM() OVER ()`) aparece uma vez só, não ao lado de cada linha. Os testes foram de 315 para 332.

**08/12/2026: memória de conversa.** Antes, cada mensagem chegava sozinha aos
agentes: "E no Sudeste?" depois de "Qual foi a receita de 2017?" virava pedido
de esclarecimento.

| O que mudou | Onde |
|---|---|
| Conversas e mensagens guardadas no Postgres, num schema separado (`chat`). O usuário só de leitura dos agentes não enxerga esse schema | `sql/chat_schema.sql`, `scripts/interface/conversas.py` |
| Rotas para criar, listar, ver e apagar conversas; `/perguntar` aceita `conversa_id` e devolve `pergunta_interpretada`. Sem `conversa_id`, funciona como antes | `scripts/interface/api.py` |
| Novo primeiro nó do grafo, `memoria`, com a skill `continuidade`: transforma a continuação em pergunta completa antes do Orquestrador. Região, período e recorte por regra; referências ("disso") e troca de métrica pela LLM | `scripts/agents/grafo.py`, `scripts/agents/skills/continuidade/` |
| Chat com `/nova` e `/limpar`, e "Entendi como: ..." quando a pergunta foi reescrita | `scripts/interface/chainlit_app.py` |
| Avaliação de conversas: 6 de 27 sem memória, 27 de 27 com memória | `docs/avaliacao/conversas.jsonl`, `scripts/testes_manuais/avaliar_conversas.py` |
| O Gerador às vezes esquecia o filtro de região ("receita de 2017 no Sudeste" saiu com a receita total). A skill `filtros` passou a reprovar o SQL quando a região pedida não aparece nele, e o Gerador refaz | `scripts/agents/skills/filtros/` |
| Manual de uso para o usuário final, com o fluxo dos agentes documentado | `docs/manual/Manual_de_Uso_Assistente_de_Dados.pdf` |
| Apresentação final em HTML (problema, dados da Vortex, fluxo dos agentes, demonstrações reais e resultados); para baixar, use o `.zip` e abra o HTML no navegador | `docs/apresentacoes/apresentacao_final/apresentacao_final.zip` |

**09/12/2026: recorte "todos os meses" e soma.** "Me traga dados da receita de todos os meses de 2017 e também a soma deles" respondia só o total do ano: a skill `recorte` não reconhecia "todos os meses" e proibia o agrupamento. Agora reconhece "todos os/todas as" para mês, região, estado, cidade, categoria, vendedor, trimestre e ano, e a soma pedida junto é calculada pelo código (não pela LLM), sem somar de novo uma linha de total que venha do SQL.

**09/12/2026: bateria de analistas.** 30 perguntas no estilo de um time de analistas (meses com soma, outros recortes, cruzamentos, rankings, comparações, continuações), com valores esperados calculados direto no banco (`docs/avaliacao/analistas.jsonl`, gerado por `scripts/testes_manuais/montar_dataset_analistas.py`; rodar com `avaliar_conversas.py --dataset analistas`). A primeira rodada deu 20 de 30 e expôs 4 falhas de regra fixa, corrigidas: "somando" não era pedido de soma; "primeiro semestre de 2018" virava 2018 inteiro (agora a skill `periodo` entende semestre e trimestre numerados); "liste ... de jan a dez" saía como total; e a resposta dizia "não foram encontrados resultados para o Sudeste" quando o SQL filtrava a região mas o resultado não tinha coluna de região (agora o material avisa que o filtro foi aplicado). Ficam em aberto: cruzamento de duas dimensões (o Gerador inventa colunas), crescimento entre anos comparando 8 com 12 meses, estado do vendedor no lugar do cliente e, às vezes, o filtro de pedidos entregues esquecido.

**03/12/2026: revisão de instalação do zero.** O passo a passo deste README foi
refeito numa pasta nova, do clone até o chat respondendo, e estes pontos foram
ajustados:

| O que foi visto | O que mudou |
|---|---|
| A senha do usuário `agente_leitura` estava fixa em `sql/agent_readonly_role.sql`, e o README só pedia a chave da NVIDIA no `.env`: os agentes não conseguiam entrar no banco | O `.env` passa a ter a senha (`AGENT_DB_PASSWORD`) e o passo 4 aplica essa senha no banco; não é mais preciso editar o arquivo SQL |
| Qualquer erro na execução voltava ao Gerador de SQL, inclusive falha de conexão com o banco, gastando chamadas de LLM sem chance de dar certo | Falha de conexão (banco fora do ar, senha errada) encerra a pergunta com uma mensagem clara, sem nova tentativa; erro do próprio SQL continua voltando ao Gerador |
| A mensagem de erro do banco mostrava ao usuário o endereço e a porta do servidor | O usuário recebe uma mensagem genérica; o detalhe fica só no terminal da API |
| O agente legado da E4 às vezes respondia "(a LLM não retornou texto nesta rodada)": o limite de 1200 tokens acabava no raciocínio interno do modelo | O limite do legado e do pipeline RAG da E3 subiu para 4000, igual ao grafo; o Orquestrador passou de 150 para 600 tokens (o raciocínio dele chegou a usar 143 nas 22 perguntas da avaliação) |
| Não estava claro se a pasta `legado/` fazia parte da arquitetura final | O passo 5 separa os scripts da E3 e da E4 como opcionais: o grafo de `scripts/agents/` não usa nenhum deles |
| Faltavam comandos para testar a API sem o chat | O passo 6 traz exemplos com `curl` e PowerShell |

## Segurança e dados sensíveis

- A chave da API da NVIDIA fica só no `.env` local, **fora do Git** (veja
  `.env.example` para o modelo sem os valores).
- Os CSVs brutos do Olist (`data/raw/`) e os arquivos gerados (`data/processed/`)
  também ficam fora do Git — por licença do Kaggle e por serem reproduzíveis a
  partir do pipeline.
- Os agentes consultam o banco com o usuário `agente_leitura`, que só lê o
  schema `dw` (o próprio PostgreSQL recusa qualquer escrita) e tem limite de
  30 segundos por consulta.
- Se o banco estiver fora do ar ou a senha estiver errada, o gestor recebe
  só uma mensagem genérica e o Gerador de SQL não é chamado de novo (refazer o
  SQL não resolve falha de conexão). O detalhe técnico (endereço, porta,
  usuário) aparece apenas no terminal onde a API está rodando.
- Nenhum dado pessoal real está envolvido: o Olist já é um dataset público e
  anonimizado.
