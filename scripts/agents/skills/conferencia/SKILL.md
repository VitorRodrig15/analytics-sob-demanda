---
nome: conferencia
descricao: Depois que a LLM escreve a resposta final, confere se cada número do texto está no material que ela recebeu. Se não estiver, pede para refazer uma vez; se errar de novo, usa um texto padrão montado pelo código.
usado_por: execucao_resposta (no grafo, em no_execucao_resposta)
codigo: conferir.py
---

# Skill: conferência numérica

## Por que existe

A regra "nunca invente um número" está no prompt, mas prompt não garante.
Na avaliação, a LLM recebeu 4.786.465,60 e escreveu 4.786.645,60 (dois
dígitos trocados). Nada no fluxo percebia: só a avaliação, depois.

## Como confere

1. Extrai os números da resposta e do material enviado à LLM (pergunta,
   resultado já formatado, período, contexto do dicionário).
2. Normaliza os dois lados: 4.786.465,60, 4 786 465,60 e 4,786,465.60 viram
   o mesmo valor.
3. Todo número da resposta tem que existir no material. Inteiros até 31 são
   sempre aceitos: numeração de lista, dia e mês de uma data, "as 5
   regiões".

## O que acontece quando não confere

| Tentativa | Ação |
|---|---|
| 1ª resposta com número fora do material | Pede para refazer, dizendo quais números estavam errados |
| 2ª resposta ainda com número fora | Descarta o texto da LLM e usa o texto padrão, montado só com os valores formatados do resultado |

## Limites

- Confere números, não o sentido: "a receita caiu" quando subiu passa.
- Arredondar por conta própria ("4,79 milhões") conta como número fora do
  material. É de propósito: o valor exato está no resultado.

## Instrução para o agente

Atenção: a resposta anterior trazia números que não estão no material recebido: {numeros}. Reescreva usando somente os números que aparecem no material, copiados exatamente como estão.
