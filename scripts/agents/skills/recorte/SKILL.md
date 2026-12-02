---
nome: recorte
descricao: Decide se a pergunta pede um único total ou um resultado separado por alguma dimensão (região, categoria, mês...), antes de o Gerador escrever o SQL.
usado_por: gerador_sql
codigo: resolver.py
---

# Skill: total vs grupo

## Por que existe

O Gerador recebe exemplos de SQL do dicionário e copiava o agrupamento
deles mesmo quando a pergunta não pedia. Na avaliação:

- "Qual a nota média de avaliação dos clientes?" veio por categoria, copiado
  do exemplo "Quais categorias têm a pior avaliação dos clientes?";
- "Quanto o frete representou sobre a receita em 2017?" veio por região em
  2 de 3 execuções;
- "Qual foi o churn do último trimestre?" veio por região.

Ler o recorte na pergunta é regra fixa, então é código que decide.

## Regras

| Na pergunta | Recorte |
|---|---|
| por região, em cada região | região |
| por estado, por UF | estado |
| por cidade | cidade |
| por categoria | categoria |
| por forma (ou tipo) de pagamento | forma de pagamento |
| por vendedor, cada vendedor | vendedor |
| por mês, mensal, mês a mês, ao longo dos meses, evolução | mês |
| por trimestre, trimestral, ao longo dos trimestres | trimestre |
| por ano, ano a ano, anual | ano |
| nenhum dos acima | total (uma linha só) |

"Último trimestre" e "último mês" são período, não recorte: quem trata é a
skill de período.

## Quando a skill não decide

Ranking, lista ou comparação mudam o formato do resultado, então a skill não
interfere: "quais", "quem", "liste", "top", "maior", "menor", "mais",
"menos", "compare", "em relação a", "versus".

## Instrução para o agente: total

A pergunta pede um único valor total, sem recorte. A consulta deve devolver uma linha só: não use GROUP BY, mesmo que o exemplo do dicionário agrupe (por região, categoria etc.). Use o exemplo só pela fórmula e pelos filtros.

## Instrução para o agente: grupo

A pergunta pede o resultado separado por: {lista}. Agrupe exatamente por isso (GROUP BY), sem acrescentar nem tirar dimensões, mesmo que o exemplo do dicionário agrupe de outro jeito.
