---
nome: resposta_simples
descricao: Quando a pergunta é de dado e o resultado do banco é um único número (uma linha, uma coluna), monta a resposta final pelo código, com valor formatado, período e fonte, sem chamar a LLM.
usado_por: execucao_resposta (no grafo, em no_execucao_resposta)
codigo: montar.py
---

# Skill: resposta simples

## Por que existe

A medição por etapa mostrou que a redação final é a etapa que mais pesa no
tempo total (42%). Em 11 das 22 perguntas do dataset de avaliação o resultado
é um só número ("receita de 2017", "pedidos do último mês", "nota média"), e a
LLM gastava de 2 a 7 segundos para escrever uma frase que o código monta na
hora. Sem a LLM, também não há como copiar o número errado.

## Quando se aplica

| Condição | Por quê |
|---|---|
| intenção `dado` | em `ambas` a pergunta também pede a explicação do conceito, que precisa de redação |
| resultado com 1 linha e 1 coluna | é um único valor |
| valor numérico e não nulo | valor nulo ou texto precisa de explicação |

Fora disso, a resposta continua com a LLM (e a conferência numérica).

## Formato

```
Receita: R$ 5.962.902,01.
Período considerado: 2017, de 2017-01-01 a 2017-12-31.
Fonte: Receita.
```

O rótulo vem do nome da coluna do SQL. Colunas de valor em reais (receita,
ticket, frete total, faturamento) ganham "R$"; colunas terminadas em `_pct`
ganham "%". A fonte cita só a principal (a métrica ou regra mais parecida com
a pergunta), nunca o exemplo de SQL: os outros trechos do RAG vêm junto, mas
não entram no número.
