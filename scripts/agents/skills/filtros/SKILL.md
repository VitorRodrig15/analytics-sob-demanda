---
nome: filtros
descricao: Confere se o WHERE do SQL tem só os filtros que a pergunta ou a métrica pedem, e se a região citada na pergunta não ficou de fora. Filtro a mais ou região faltando reprova o SQL, e o loop de correção manda o Gerador refazer.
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

## Filtro faltando: região pedida e ausente no SQL

O contrário também acontece: em 08/12/2026, "Qual foi a receita de 2017 no
Sudeste?" veio sem `customer_region = 'Sudeste'`, e a resposta mostrou a
receita total de 2017 (5.962.902,01) como se fosse a do Sudeste
(3.836.545,92).

Quando a pergunta cita uma região (Norte, Nordeste, Centro-Oeste, Sul ou
Sudeste), o nome dela precisa aparecer como valor em algum lugar do SQL
(WHERE, CASE ou HAVING). Se não aparecer, o SQL é reprovado e o Gerador
refaz com o motivo.

Não conta como região pedida:

- "por região", "cada região", "entre as regiões" (é agrupamento: todas as
  regiões aparecem no resultado);
- nomes de estado com região dentro: Rio Grande do Sul, Rio Grande do Norte,
  Mato Grosso do Sul.

Conferido contra os 135 SQLs corretos gravados nas avaliações: nenhum seria
reprovado.

## Limites

- Não confere o sentido do filtro, só se ele foi pedido.
- O filtro faltando só é conferido para região. Estado, cidade, categoria e
  forma de pagamento citados na pergunta ainda dependem do Gerador.
- Uma métrica nova no dicionário passa a valer automaticamente, desde que o
  SQL de referência dela traga os filtros obrigatórios.

## Local do cliente por padrão

"Top 5 estados por receita" e "10 cidades com maior receita" saíam pelo
estado e pela cidade do vendedor (6 das 18 falhas da bateria de analistas em
16/12/2026). Quando a pergunta não fala em vendedor (vendedor, lojista, loja,
seller, origem ou churn, que é de vendedores no dicionário), o SQL que usa `seller_state`, `seller_city`, `seller_region`
ou `seller_zip_code_prefix` é reprovado, e o motivo indica a coluna do
cliente correspondente. É a mesma regra que o dicionário já tem para região.
