# Avaliação da memória de conversa

## Com memória (`analistas_memoria_2026-12-16_1940`)

**78 de 96** respostas corretas no último turno.

| Conversa | Corretas | Como o último turno foi entendido | Falhas |
|---|---|---|---|
| a1_receita_meses_2018_soma | 3/3 | Me traga a receita de todos os meses de 2018 e a soma deles |  |
| a2_pedidos_cada_mes_2017_total | 3/3 | Quero o número de pedidos entregues de cada mês de 2017 e o total do ano |  |
| a3_receita_primeiro_semestre_total | 3/3 | Receita mês a mês no primeiro semestre de 2018, com o total |  |
| a4_ticket_por_mes_2017 | 3/3 | Mostre o ticket médio por mês em 2017 |  |
| a5_clientes_cada_mes_2018 | 3/3 | Quantos clientes únicos compraram em cada mês de 2018? |  |
| a6_nota_mes_a_mes_2018 | 3/3 | Qual a nota média de avaliação mês a mês em 2018? |  |
| b1_receita_todas_regioes_2017_total | 3/3 | Receita de todas as regiões em 2017 e o total |  |
| b2_pedidos_cada_estado_2018_soma | 3/3 | Quantos pedidos foram entregues em cada estado em 2018? Traga também a soma |  |
| b3_receita_trimestres_2017_soma | 3/3 | Receita por trimestre em 2017 e a soma dos trimestres |  |
| b4_receita_por_ano_total | 3/3 | Receita por ano, de 2017 e 2018, e o total |  |
| b5_pedidos_forma_pagamento_2018_total | 3/3 | Número de pedidos por forma de pagamento em 2018 e o total |  |
| c1_receita_mes_sudeste_2018 | 3/3 | Receita por mês do Sudeste em 2018 |  |
| c2_receita_regiao_e_mes_trimestre | 0/3 | Receita por região e por mês no último trimestre | faltou o valor 14665.92; faltou o valor 563581.51; faltou o valor 593259.69 |
| c3_pedidos_sp_por_mes_2017 | 1/3 | Quantos pedidos de São Paulo (SP) por mês em 2017? | faltou o valor 2295; faltou o valor 283; faltou o valor 2899 |
| d1_top3_meses_receita_2017 | 3/3 | Quais os 3 meses de maior receita em 2017? |  |
| d2_top5_estados_receita_2018 | 0/3 | Top 5 estados por receita em 2018 | faltou o valor 2919328.17; faltou o valor 375581.14; faltou o valor 376623.19; faltou o valor 840172.2; faltou o valor 874934.14 |
| d3_mes_menos_pedidos_2018 | 3/3 | Qual mês de 2018 teve o menor número de pedidos? |  |
| e1_crescimento_2018_vs_2017 | 1/3 | Qual foi o crescimento da receita de 2018 em relação a 2017? | faltou o valor 2993456.13; faltou o valor 7218125.12 |
| e2_media_mensal_2017 | 3/3 | Qual a média mensal de receita em 2017? |  |
| e3_participacao_regioes_2018 | 3/3 | Qual a participação de cada região na receita de 2018, em percentual? |  |
| e4_cada_mes_2018_vs_2017 | 1/3 | Compare a receita de cada mês de 2018 com o mesmo mês de 2017 | faltou o valor 111798.36; faltou o valor 554699.7; faltou o valor 838576.64; faltou o valor 924645.0 |
| f1_cancelamento_por_mes_2018 | 3/3 | Taxa de cancelamento por mês em 2018 |  |
| f2_prazo_cada_mes_2018 | 3/3 | Percentual de entregas no prazo em cada mês de 2018 |  |
| g1_faturamento_mensal_total_geral | 2/3 | Faturamento mensal de 2017 + total geral | faltou o valor 111798.36; faltou o valor 5962902.01; faltou o valor 726033.19; faltou o valor 987765.37 |
| g2_liste_jan_a_dez_some | 3/3 | Liste a receita de jan a dez de 2017 e some tudo |  |
| g3_quanto_vendemos_cada_mes | 3/3 | Quanto vendemos em cada mês de 2017? E qual o total? |  |
| g4_receita_mensal_somando | 3/3 | Receita mensal de 2017, somando tudo no final |  |
| h1_meses_e_depois_outro_ano | 3/3 | Qual foi a receita de todos os meses em 2018? |  |
| h2_regioes_e_depois_a_soma | 3/3 | Qual é a soma da receita por região em 2018? |  |
| h3_meses_e_depois_regiao | 1/3 | Receita de todos os meses de 2018 só no Sudeste? | faltou o valor 593259.69; faltou o valor 619518.78; faltou o valor 669161.65 |
| i1_categorias_2018_e_total | 3/3 | Qual a receita por categoria em 2018 e o total? |  |
| i2_top10_cidades_2018 | 0/3 | Quais as 10 cidades com maior receita em 2018? | faltou o valor 1103641.29; faltou o valor 67902.78 |

## Depois da regra de local do cliente (16/12/2026)

As duas perguntas que falhavam por usar o estado e a cidade do vendedor
(skill `filtros`, seção "Local do cliente por padrão") rodaram de novo, 3
vezes cada:

| Conversa | Antes | Depois |
|---|---|---|
| d2_top5_estados_receita_2018 | 0/3 | 3/3 |
| i2_top10_cidades_2018 | 0/3 | 3/3 |

Com elas, a bateria passa de 78 para **84 de 96 (88%)**. As 22 perguntas do
dataset principal continuaram certas depois da regra (22 de 22, uma rodada).
