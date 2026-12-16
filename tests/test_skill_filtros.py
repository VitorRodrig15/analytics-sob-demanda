# tests/test_skill_filtros.py
# Skill filtros_da_metrica: o WHERE do SQL so pode ter filtros que a pergunta
# ou a metrica pedem. Casos reais da avaliacao:
#   - receita do ultimo trimestre com "order_delivered_customer_date IS NOT
#     NULL", copiado do exemplo de tempo de entrega;
#   - receita por regiao com "customer_region IN ('Sudeste', 'Nordeste')",
#     copiado do exemplo de comparacao.
import pytest

import grafo
from skills.filtros import conferir_filtros
from state import AgentContext
from validador import validar_sql

RECEITA = {"fonte": "Receita", "tipo": "metric", "conteudo": "Métrica: Receita\n```sql\nSELECT ROUND(SUM(oi.price), 2) AS receita\nFROM dw.orders o\nJOIN dw.order_items oi ON oi.order_id = o.order_id\nWHERE o.order_status = 'delivered'\n  AND o.order_purchase_timestamp >= '2018-01-01'\n  AND o.order_purchase_timestamp <  '2018-09-01';\n```"}
TEMPO_ENTREGA_EXEMPLO = {"fonte": "Qual o tempo médio de entrega no último trimestre?", "tipo": "sql_example", "conteudo": "SQL:\n```sql\nSELECT AVG(o.order_delivered_customer_date - o.order_purchase_timestamp)\nFROM dw.orders o\nWHERE o.order_status = 'delivered'\n  AND o.order_delivered_customer_date IS NOT NULL\n  AND o.order_purchase_timestamp >= '2018-06-01';\n```"}
TEMPO_ENTREGA_METRICA = {**TEMPO_ENTREGA_EXEMPLO, "fonte": "Tempo médio de entrega", "tipo": "metric"}

BASE = ("SELECT ROUND(SUM(oi.price), 2) AS receita FROM dw.orders o "
        "JOIN dw.order_items oi ON oi.order_id = o.order_id "
        "JOIN dw.customers c ON c.customer_id = o.customer_id "
        "WHERE o.order_status = 'delivered' AND o.order_purchase_timestamp >= '2018-06-01' "
        "AND o.order_purchase_timestamp < '2018-09-01'")


def test_sql_so_com_status_e_periodo_passa():
    assert conferir_filtros(BASE, "Qual foi a receita do último trimestre?", [RECEITA]) is None


def test_filtro_copiado_de_exemplo_e_reprovado():
    sql = BASE + " AND o.order_delivered_customer_date IS NOT NULL"
    motivo = conferir_filtros(sql, "Qual foi a receita do último trimestre?", [TEMPO_ENTREGA_EXEMPLO, RECEITA])
    assert "order_delivered_customer_date" in motivo


def test_filtro_que_a_metrica_exige_passa():
    sql = BASE + " AND o.order_delivered_customer_date IS NOT NULL"
    assert conferir_filtros(sql, "Qual o tempo médio de entrega?", [TEMPO_ENTREGA_METRICA]) is None


def test_sem_metrica_no_contexto_vale_o_sql_dos_exemplos():
    sql = BASE + " AND o.order_delivered_customer_date IS NOT NULL"
    assert conferir_filtros(sql, "Qual o tempo de entrega?", [TEMPO_ENTREGA_EXEMPLO]) is None


def test_valor_que_nao_esta_na_pergunta_e_reprovado():
    sql = BASE + " AND c.customer_region IN ('Sudeste', 'Nordeste')"
    motivo = conferir_filtros(sql, "Qual a receita por região do cliente em 2018?", [RECEITA])
    assert "customer_region" in motivo and "Sudeste" in motivo


@pytest.mark.parametrize("filtro, pergunta", [
    ("c.customer_region = 'Sudeste'", "Qual a receita do Sudeste em 2018?"),
    ("c.customer_region IN ('Sudeste', 'Nordeste')", "Compare a receita do Sudeste com a do Nordeste"),
    ("c.customer_state = 'SP'", "Qual a receita de SP?"),
    ("c.customer_state = 'SP'", "Qual a receita de São Paulo?"),
    ("c.customer_city = 'sao paulo'", "Qual a receita da cidade de São Paulo?"),
    ("p.product_category_name = 'cama_mesa_banho'", "Qual a receita de cama, mesa e banho?"),
    ("pg.payment_type = 'credit_card'", "Qual o ticket médio no cartão de crédito?"),
    ("pg.payment_type = 'boleto'", "Quantos pedidos foram pagos no boleto?"),
    ("r.review_score = 0", "Liste os pedidos entregues com nota de avaliação igual a 0."),
    ("r.review_score <= 2", "Quantas avaliações tiveram nota até 2?"),
])
def test_valor_citado_na_pergunta_passa(filtro, pergunta):
    assert conferir_filtros(BASE + " AND " + filtro, pergunta, [RECEITA]) is None


def test_payment_sequential_1_sempre_passa():
    sql = BASE + " AND pg.payment_sequential = 1"
    assert conferir_filtros(sql, "Qual o ticket médio por forma de pagamento?", [RECEITA]) is None


def test_status_e_extract_do_periodo_sempre_passam():
    sql = BASE + " AND o.order_status IN ('canceled', 'unavailable') AND EXTRACT(MONTH FROM o.order_purchase_timestamp) <= 8"
    assert conferir_filtros(sql, "Qual a taxa de cancelamento?", [RECEITA]) is None


def test_filtro_em_subconsulta_tambem_e_conferido():
    sql = ("WITH base AS (SELECT o.order_id FROM dw.orders o WHERE o.order_status = 'delivered' "
           "AND o.order_delivered_customer_date IS NOT NULL) SELECT COUNT(*) FROM base")
    assert "order_delivered_customer_date" in conferir_filtros(sql, "Quantos pedidos?", [RECEITA])


def test_validador_usa_a_skill_quando_recebe_a_pergunta():
    sql = BASE + " AND c.customer_region IN ('Sudeste', 'Nordeste')"
    assert validar_sql(sql).ok is True
    r = validar_sql(sql, pergunta="Qual a receita por região?", contexto_rag=[RECEITA])
    assert r.ok is False and "customer_region" in r.motivo


def test_no_validador_passa_pergunta_e_contexto():
    ctx = AgentContext(pergunta="Qual a receita por região?", contexto_rag=[RECEITA],
                       sql_gerado=BASE + " AND c.customer_region IN ('Sudeste', 'Nordeste')")
    grafo.no_validador(ctx)
    assert ctx.validacao_ok is False and "customer_region" in ctx.motivo_rejeicao


# --- filtro faltando: a pergunta cita uma região e o SQL não filtra por ela ---
# Visto em 08/12: "Qual foi a receita de 2017 no Sudeste?" veio sem o filtro de
# região e a resposta mostrou a receita total de 2017 (5.962.902,01).
from skills.filtros.conferir_filtros import filtro_faltando, regioes_da_pergunta

SEM_REGIAO = """SELECT ROUND(SUM(oi.price), 2) AS receita
FROM dw.orders o JOIN dw.order_items oi ON oi.order_id = o.order_id
WHERE o.order_status = 'delivered'
  AND o.order_purchase_timestamp >= '2017-01-01' AND o.order_purchase_timestamp < '2018-01-01'"""

COM_REGIAO = """SELECT SUM(oi.price) AS receita
FROM dw.orders o JOIN dw.customers c ON c.customer_id = o.customer_id
JOIN dw.order_items oi ON oi.order_id = o.order_id
WHERE o.order_status = 'delivered' AND c.customer_region = 'Sudeste'
  AND o.order_purchase_timestamp >= '2017-01-01' AND o.order_purchase_timestamp < '2018-01-01'"""


def test_regiao_pedida_e_ausente_no_sql_e_reprovada():
    motivo = conferir_filtros(SEM_REGIAO, "Qual foi a receita de 2017 no Sudeste?", [])
    assert motivo and "'Sudeste'" in motivo and "total" in motivo


def test_regiao_pedida_e_presente_no_sql_passa():
    assert conferir_filtros(COM_REGIAO, "Qual foi a receita de 2017 no Sudeste?", []) is None


def test_regiao_em_case_when_tambem_conta():
    sql = """SELECT SUM(CASE WHEN c.customer_region = 'Sudeste' THEN oi.price END) AS sudeste,
                    SUM(CASE WHEN c.customer_region = 'Nordeste' THEN oi.price END) AS nordeste
             FROM dw.orders o JOIN dw.customers c ON c.customer_id = o.customer_id
             JOIN dw.order_items oi ON oi.order_id = o.order_id WHERE o.order_status = 'delivered'"""
    assert filtro_faltando(sql, "Compare a receita do Sudeste com a do Nordeste em 2018.") is None


def test_validador_reprova_e_manda_o_gerador_refazer():
    resultado = validar_sql(SEM_REGIAO, pergunta="Qual foi a receita de 2017 no Sudeste?", contexto_rag=[])
    assert resultado.ok is False and "Sudeste" in resultado.motivo


@pytest.mark.parametrize("pergunta, esperado", [
    ("Qual foi a receita de 2017 no Sudeste?", ["Sudeste"]),
    ("Qual a receita da região Centro-Oeste?", ["Centro-Oeste"]),
    ("Qual a receita do Sul e do Norte?", ["Norte", "Sul"]),
    ("Qual a receita por região do cliente em 2018?", []),   # agrupamento, não filtro
    ("Quantos pedidos no Rio Grande do Sul?", []),           # estado, não a região Sul
    ("Qual o ticket médio em Mato Grosso do Sul?", []),
    ("Qual foi a receita de 2017?", []),
])
def test_regioes_da_pergunta(pergunta, esperado):
    assert regioes_da_pergunta(pergunta) == esperado


# local do vendedor só quando a pergunta fala em vendedor (16/12/2026)
SQL_UF_VENDEDOR = ("SELECT s.seller_state, SUM(oi.price) FROM dw.orders o JOIN dw.order_items oi "
                   "ON oi.order_id = o.order_id JOIN dw.sellers s ON s.seller_id = oi.seller_id "
                   "WHERE o.order_status = 'delivered' GROUP BY 1 ORDER BY 2 DESC LIMIT 5")


def test_estado_sem_falar_em_vendedor_usa_o_cliente():
    motivo = conferir_filtros(SQL_UF_VENDEDOR, "Top 5 estados por receita em 2018", [])
    assert motivo and "c.customer_state no lugar de seller_state" in motivo


def test_cidade_do_vendedor_tambem_e_reprovada():
    sql = SQL_UF_VENDEDOR.replace("seller_state", "seller_city")
    assert "c.customer_city" in conferir_filtros(sql, "Quais as 10 cidades com maior receita?", [])


def test_pergunta_sobre_vendedor_pode_usar_o_local_do_vendedor():
    assert conferir_filtros(SQL_UF_VENDEDOR, "Top 5 estados dos vendedores por receita", []) is None
