---
nome: consulta_pronta
descricao: Para pergunta simples (uma métrica do dicionário, um período, total), usa o SQL de referência da métrica com as datas trocadas pelo período da pergunta, sem chamar o Gerador de SQL.
usado_por: gerador_sql (no grafo, em no_gerador_sql)
codigo: montar.py
---

# Skill: consulta pronta

## Por que existe

O Gerador de SQL é a etapa mais lenta por vez (6s em média, até 39s) e a única
fonte dos filtros copiados e inventados que vimos na avaliação. Para uma
pergunta como "Qual foi a receita de 2017?", o dicionário já tem o SQL certo,
validado: só falta trocar as datas.

## Quando se aplica

Todas as condições abaixo:

| Condição | Quem decide |
|---|---|
| intenção `dado` ou `ambas`, sem impedimento | Orquestrador e skills de impedimento |
| período único resolvido | skill de período |
| recorte "total" (sem agrupamento) | skill de recorte |
| exatamente uma métrica reconhecida, e nenhuma outra palavra que indique filtro | este arquivo |
| o SQL de referência da métrica tem uma data de início e uma de fim, sem GROUP BY | este arquivo, lendo `knowledge/metricas.md` |

A métrica é reconhecida pelo nome ou pelos sinônimos do dicionário, mais
alguns gatilhos comuns ("quantos pedidos", "faturamento"). Depois de tirar a
métrica, o período e palavras neutras ("qual", "foi", "entregues"), não pode
sobrar nenhuma palavra: "receita **do Sudeste**" ou "receita **no boleto**"
vão para o Gerador, que sabe aplicar o filtro.

Ficam de fora a taxa de recompra e os dois churns (períodos encadeados no
SQL) e a margem (não tem SQL).

## Se algo der errado

O SQL montado passa pelo Validador como qualquer outro. Se for reprovado ou
der erro no banco, a nova tentativa vai para o Gerador normalmente.
