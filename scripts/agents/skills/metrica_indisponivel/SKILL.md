---
nome: metrica_indisponivel
descricao: Reconhece pedidos de métricas que o dicionário marca como não calculáveis (margem, lucro, CMV, ROI, CAC, estoque, metas) e responde sem gerar SQL, oferecendo uma métrica disponível.
usado_por: semantico_rag (detecção) e execucao_resposta (resposta)
codigo: resolver.py
---

# Skill: métrica indisponível

## Por que existe

A regra "Métricas indisponíveis" do dicionário (`knowledge/regras_negocio.md`)
já dizia para não responder margem e lucro, mas o Gerador tentava assim mesmo:
escrevia SELECT com um texto fixo ou com colunas de custo inventadas, era
reprovado e repetia. Na avaliação, "Qual foi a margem de lucro por categoria?"
levou de 72 a 101 segundos para chegar à mesma resposta.

## Regras

O dataset não tem custo de produto, comissão, despesas, estoque, marketing nem
metas. São bloqueadas as perguntas de dado sobre:

| Na pergunta | Por quê |
|---|---|
| margem, margem de contribuição, lucro, lucratividade, rentabilidade | sem custo de produto, comissões e despesas |
| CMV, custo do produto, despesas, comissão | sem custos |
| ROI, CAC, marketing, campanhas | sem dados de investimento em marketing |
| estoque | sem dados de estoque |
| meta, metas | sem metas cadastradas |

"Custo de frete" é métrica disponível (percentual do frete sobre a receita) e
não é bloqueado. Pergunta só de definição ("o que é margem de contribuição?")
continua sendo explicada pelo dicionário.

## Instrução para o agente

A métrica pedida ({pedido}) não pode ser calculada com os dados da Vortex Marketplace: {motivo}. Explique isso ao gestor em poucas frases, citando a fonte do dicionário quando houver, sem estimar nem inventar valor, e ofereça uma métrica disponível no lugar: {alternativas}.
