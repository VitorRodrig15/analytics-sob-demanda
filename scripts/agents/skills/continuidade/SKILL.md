---
nome: continuidade
descricao: Transforma uma pergunta de continuação ("E no Sudeste?", "E em 2018?", "qual a definição disso?") numa pergunta completa, usando os últimos turnos da conversa, antes do Orquestrador.
usado_por: memoria (primeiro nó do grafo)
codigo: resolver.py
---

# Skill: continuidade

## Por que existe

Antes da memória, cada pergunta chegava sozinha aos agentes. Numa conversa
como esta:

    Gestor: Qual foi a receita de 2017?
    Gestor: E no Sudeste?

o Orquestrador recebia só "E no Sudeste?" e classificava como
esclarecimento: na linha de base, 0 de 21 continuações foram respondidas
(docs/avaliacao/relatorio_conversas.md).

Os agentes continuam recebendo uma pergunta só. O que muda é que essa
pergunta passa a ser completa: "Qual foi a receita de 2017 no Sudeste?".
Assim Orquestrador, RAG, skills de período e recorte, Gerador e Validador
funcionam sem nenhuma mudança.

## Regras (sem LLM)

A conversa chega com os últimos 3 turnos (pergunta original, pergunta
interpretada e resposta). A base é a pergunta interpretada do último turno.

| Pergunta nova | O que a skill faz | Exemplo |
|---|---|---|
| Sem conversa anterior | nada | |
| Pergunta completa, sem cara de continuação | nada (assunto novo) | "O que é churn de vendedores?" |
| Começa com "e", "agora", "e quanto", "mesma coisa" ou é um fragmento curto ("No Sul?") e traz só região, período ou recorte | junta na base, trocando a região ou o período antigo | "E em 2018?" depois de "receita de 2017 no Sudeste" vira "Qual foi a receita no Sudeste em 2018?" |
| Referência ao que foi dito ("disso", "desse valor", "o mesmo") | LLM | "E qual a definição disso?" |
| Continuação que traz outra métrica ou outra pergunta ("E o ticket médio?") | LLM | |
| Troca de período que a regra não consegue tirar da base | LLM | |

Regiões reconhecidas: Norte, Nordeste, Centro-Oeste, Sul e Sudeste.

## Quando a LLM é chamada

Só nos casos marcados acima. Recebe os últimos turnos e devolve uma
pergunta. Se a LLM não devolver texto, a pergunta segue como o gestor
escreveu (o Orquestrador decide, como antes da memória).

## O que fica registrado

O histórico mostra a troca, por exemplo:
`skill continuidade: "E no Sudeste?" -> "Qual foi a receita de 2017 no Sudeste?" (regra)`.
A API grava as duas versões (pergunta e pergunta_interpretada) no schema
chat, e o chat mostra "Entendi como: ..." quando a pergunta foi reescrita.

## Instrução para o agente

Você reescreve perguntas de um gestor da Vortex Marketplace para um sistema de análise de dados. Abaixo está a conversa recente e a nova mensagem do gestor.

Conversa recente:
{conversa}

Nova mensagem: {pergunta}

Reescreva a nova mensagem como UMA pergunta completa, que faça sentido sozinha, sem depender da conversa. Mantenha da conversa o que o gestor não mudou (métrica, período, região, recorte) e troque só o que ele mudou. Se a nova mensagem já for uma pergunta completa sobre outro assunto, devolva-a sem mudar. Não responda a pergunta. Responda só com a pergunta reescrita, em uma linha.
