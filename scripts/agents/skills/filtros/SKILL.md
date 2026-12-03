---
nome: filtros
descricao: Confere se o WHERE do SQL tem só os filtros que a pergunta ou a métrica pedem. Filtro copiado de outro exemplo do dicionário reprova o SQL, e o loop de correção manda o Gerador refazer.
usado_por: validador (no grafo, em no_validador)
codigo: conferir_filtros.py
---

# Skill: filtros da métrica

## Por que existe

O RAG traz 3 trechos do dicionário, e às vezes um deles é um exemplo de outra
pergunta. O Gerador copiava o filtro desse exemplo:

- "Qual foi a receita do último trimestre?" ganhou
  `order_delivered_customer_date IS NOT NULL`, copiado do exemplo "Qual o
  tempo médio de entrega no último trimestre?" (trazido só por causa de
  "último trimestre"). A receita saiu 2.561.655,08 em vez de 2.562.607,96.
- "Qual a receita por região do cliente em 2018?" ganhou
  `customer_region IN ('Sudeste', 'Nordeste')`, copiado do exemplo de
  comparação. A resposta trouxe só duas regiões.

## Regras

Cada condição do WHERE (inclusive em CTE e subconsulta) é conferida:

| Condição | Passa quando |
|---|---|
| período (`order_purchase_timestamp`) e status (`order_status`) | sempre (o período já é conferido pela skill de período) |
| `payment_sequential = 1` | sempre (pagamento principal, regra da tabela de pagamentos) |
| com valor: `= 'Sudeste'`, `IN (...)`, `= 0`, `<= 2` | todo valor aparece na pergunta |
| sem valor: `IS NOT NULL`, coluna com coluna, subconsulta | a coluna aparece no WHERE do SQL de referência da **métrica** no contexto; sem métrica no contexto, vale o SQL dos exemplos |

Um valor "aparece na pergunta" quando todas as suas palavras estão nela
(`cama_mesa_banho` em "cama, mesa e banho", `sao paulo` em "São Paulo"). UF
aceita a sigla ou o nome do estado, e forma de pagamento aceita o nome em
português (`credit_card` em "cartão de crédito").

## Limites

- Não confere o sentido do filtro, só se ele foi pedido.
- Uma métrica nova no dicionário passa a valer automaticamente, desde que o
  SQL de referência dela traga os filtros obrigatórios.
