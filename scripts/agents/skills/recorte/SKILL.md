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
| por região, em cada região, todas as regiões | região |
| por estado, por UF, todos os estados | estado |
| por cidade, todas as cidades | cidade |
| por categoria, todas as categorias | categoria |
| por forma (ou tipo) de pagamento | forma de pagamento |
| por vendedor, cada vendedor, todos os vendedores | vendedor |
| por mês, mensal, mês a mês, ao longo dos meses, cada mês, todos os meses, evolução | mês |
| por trimestre, trimestral, ao longo dos trimestres, todos os trimestres | trimestre |
| por ano, ano a ano, anual, todos os anos | ano |
| nenhum dos acima | total (uma linha só) |

"Último trimestre" e "último mês" são período, não recorte: quem trata é a
skill de período. Pelo mesmo motivo, "meses" sozinho não conta ("últimos 3
meses" é período); só "todos os meses" ou "cada um dos meses".

"Todos os meses" entrou em 09/12/2026: "me traga dados da receita de todos os
meses de 2017 e também a soma deles" caía em "total" e a instrução proibia o
GROUP BY, então a resposta veio com um número só.

"Jan a dez" (ou "janeiro a dezembro") também é por mês. "Liste" só deixa a
skill de fora quando a pergunta não cita nenhuma dimensão: "liste a receita de
jan a dez de 2017 e some tudo" é por mês; "liste os vendedores" não decide.

## Soma pedida junto com o recorte

Quando a pergunta pede a soma ou o total de um resultado agrupado, quem soma é
o código (`soma_das_linhas`, em execucao_resposta.py), não a LLM: a soma entra
no material da resposta e passa na skill de conferência. O Gerador é instruído
a não acrescentar linha de total no SQL; se acrescentar mesmo assim (linha de
total ou coluna com o total repetido), o código não soma de novo. Pedido de
soma inclui "soma", "somar", "somando", "some", "total" e "totalizar"; a
instrução pede para mostrar as linhas e a soma no final.

## Quando a skill não decide

Ranking, lista ou comparação mudam o formato do resultado, então a skill não
interfere: "quais", "quem", "liste", "top", "maior", "menor", "mais",
"menos", "compare", "em relação a", "versus".

## Instrução para o agente: total

A pergunta pede um único valor total, sem recorte. A consulta deve devolver uma linha só: não use GROUP BY, mesmo que o exemplo do dicionário agrupe (por região, categoria etc.). Use o exemplo só pela fórmula e pelos filtros.

## Instrução para o agente: grupo

A pergunta pede o resultado separado por: {lista}. Agrupe exatamente por isso (GROUP BY), sem acrescentar nem tirar dimensões, mesmo que o exemplo do dicionário agrupe de outro jeito. Não acrescente linha de total (UNION, ROLLUP, GROUPING SETS): se o gestor pedir a soma, o sistema calcula a partir das linhas.
