---
nome: periodo
descricao: Converte o período citado na pergunta ("2017", "último trimestre", "agosto de 2018") em datas exatas antes de o Gerador escrever o SQL. Sem período na pergunta, aplica o padrão dos dados confiáveis.
usado_por: gerador_sql (filtro) e execucao_resposta (informa o período ao gestor)
codigo: resolver.py
---

# Skill: período

## Por que existe

Deixar a LLM interpretar datas gerava números diferentes para a mesma
pergunta: "ticket médio por forma de pagamento" saiu 142,44 numa execução e
141,79 em outra, porque cada vez a LLM escolheu um intervalo. Datas são
regra de negócio fixa, então quem decide é código, não a LLM.

## Regras

A data de referência ("hoje") é 2018-08-31. Intervalos são fechados no
início e abertos no fim.

| Na pergunta | Início | Fim (aberto) |
|---|---|---|
| último mês, mês passado | 2018-08-01 | 2018-09-01 |
| último trimestre, últimos 3 meses | 2018-06-01 | 2018-09-01 |
| último semestre, últimos 6 meses | 2018-03-01 | 2018-09-01 |
| últimos 12 meses | 2017-09-01 | 2018-09-01 |
| este ano, ano atual | 2018-01-01 | 2018-09-01 |
| ano passado, 2017 | 2017-01-01 | 2018-01-01 |
| 2018 | 2018-01-01 | 2018-09-01 |
| 2016 | 2016-01-01 | 2017-01-01 (com aviso de volume pequeno) |
| nome do mês + ano | primeiro dia do mês | primeiro dia do mês seguinte |
| 1º/2º semestre de ANO ("primeiro semestre de 2018") | jan ou jul | jul ou jan seguinte (2018: no máximo 2018-09-01) |
| 1º a 4º trimestre de ANO ("terceiro trimestre de 2017") | primeiro mês do trimestre | mês seguinte ao fim do trimestre (2018: no máximo 2018-09-01; 4º tri de 2018 não decide) |
| nenhum período | 2017-01-01 | 2018-09-01 (padrão) |

## Quando a skill não decide

Ela devolve nada e deixa o Gerador seguir as regras do dicionário quando:

- há mais de um período ("2018 em relação a 2017");
- há um segundo período relativo ("trimestre anterior", "mês anterior");
- o recorte é menor que um mês ("Black Friday", "dia 24/11", "semana");
- o ano está fora dos dados (antes de 2016 ou depois de 2018).

## Instrução para o agente

Período já resolvido pela skill de período: {descricao}. Filtre o.order_purchase_timestamp >= '{inicio}' AND o.order_purchase_timestamp < '{fim}' e não use nenhum outro intervalo de datas.

## Comparação entre 2017 e 2018

Quando a pergunta compara os dois anos ("quanto a receita cresceu de 2017
para 2018", "compare 2017 com 2018") sem citar meses, `resolver_comparacao`
corta os dois anos nos mesmos meses, jan a ago, porque os dados de 2018 vão
só até agosto. Comparar 2017 inteiro com 8 meses de 2018 dava um crescimento
falso (avaliação de 16/12/2026). O Validador recusa o SQL que não usar as
quatro datas. Com meses, semestre ou trimestre citados, a skill não decide.

## Instrução para o agente: comparacao

Comparação entre anos resolvida pela skill de período: {descricao}. Calcule {ano_a} com o.order_purchase_timestamp >= '{inicio_a}' AND o.order_purchase_timestamp < '{fim_a}' e {ano_b} com o.order_purchase_timestamp >= '{inicio_b}' AND o.order_purchase_timestamp < '{fim_b}'. Nunca compare o ano inteiro de {ano_a} com o ano parcial de {ano_b}.
