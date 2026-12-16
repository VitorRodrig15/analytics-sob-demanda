"""Monta docs/avaliacao/analistas.jsonl: perguntas no estilo de um time de
analistas (meses com soma, outros recortes, cruzamentos, rankings,
comparações, continuações), com os valores esperados calculados aqui,
direto no banco, pelas fórmulas do dicionário (knowledge/metricas.md).

Os valores esperados não vêm do sistema que está sendo avaliado: cada
pergunta tem um SQL escrito à mão. O avaliar_conversas.py roda o dataset:

    docker compose exec app python scripts/testes_manuais/montar_dataset_analistas.py
    docker compose exec app python scripts/testes_manuais/avaliar_conversas.py --dataset analistas --repeticoes 1
"""
import json
import os
from decimal import Decimal
from pathlib import Path

import psycopg

SAIDA = Path(__file__).resolve().parents[2] / "docs" / "avaliacao" / "analistas.jsonl"

RECEITA = ("FROM dw.orders o JOIN dw.order_items oi ON oi.order_id = o.order_id "
           "JOIN dw.customers c ON c.customer_id = o.customer_id WHERE o.order_status = 'delivered' ")
PEDIDOS = ("FROM dw.orders o JOIN dw.customers c ON c.customer_id = o.customer_id "
           "WHERE o.order_status = 'delivered' ")


def periodo(inicio, fim):
    return f"AND o.order_purchase_timestamp >= '{inicio}' AND o.order_purchase_timestamp < '{fim}' "


A17, A18 = periodo("2017-01-01", "2018-01-01"), periodo("2018-01-01", "2018-09-01")
MES = "date_trunc('month', o.order_purchase_timestamp)"


def consultar(cur, sql):
    cur.execute(sql)
    return [tuple(float(v) if isinstance(v, Decimal) else v for v in linha) for linha in cur.fetchall()]


def valores(linhas, coluna=-1):
    return [linha[coluna] for linha in linhas]


def extremos(vals):
    """Primeiro, maior e último: suficiente para saber se a lista veio certa
    sem exigir que a resposta repita dezenas de números."""
    return sorted({vals[0], max(vals), vals[-1]}, key=vals.index)


def montar(cur) -> list[dict]:
    itens = []

    def item(id_, turnos, vals, intencao=("dado", "ambas"), grupo=""):
        itens.append({"id": id_, "grupo": grupo, "turnos": turnos if isinstance(turnos, list) else [turnos],
                      "intencao": list(intencao), "valores": [round(v, 2) for v in vals]})

    # ---------- A. meses com soma (variações da pergunta original) ----------
    r18 = valores(consultar(cur, f"SELECT {MES}, ROUND(SUM(oi.price),2) {RECEITA}{A18} GROUP BY 1 ORDER BY 1"))
    item("a1_receita_meses_2018_soma", "Me traga a receita de todos os meses de 2018 e a soma deles",
         extremos(r18) + [sum(r18)], grupo="A meses + soma")
    p17 = valores(consultar(cur, f"SELECT {MES}, COUNT(*) {PEDIDOS}{A17} GROUP BY 1 ORDER BY 1"))
    item("a2_pedidos_cada_mes_2017_total", "Quero o número de pedidos entregues de cada mês de 2017 e o total do ano",
         extremos(p17) + [sum(p17)], grupo="A meses + soma")
    s1 = valores(consultar(cur, f"SELECT {MES}, ROUND(SUM(oi.price),2) {RECEITA}"
                                f"{periodo('2018-01-01', '2018-07-01')} GROUP BY 1 ORDER BY 1"))
    item("a3_receita_primeiro_semestre_total", "Receita mês a mês no primeiro semestre de 2018, com o total",
         extremos(s1) + [sum(s1)], grupo="A meses + soma")
    t17 = valores(consultar(cur, f"SELECT {MES}, ROUND(SUM(oi.price)/COUNT(DISTINCT o.order_id),2) {RECEITA}{A17} "
                                 "GROUP BY 1 ORDER BY 1"))
    item("a4_ticket_por_mes_2017", "Mostre o ticket médio por mês em 2017", extremos(t17), grupo="A meses + soma")
    c18 = valores(consultar(cur, f"SELECT {MES}, COUNT(DISTINCT c.customer_unique_id) {PEDIDOS}{A18} GROUP BY 1 ORDER BY 1"))
    item("a5_clientes_cada_mes_2018", "Quantos clientes únicos compraram em cada mês de 2018?", extremos(c18),
         grupo="A meses + soma")
    n18 = valores(consultar(cur, f"SELECT {MES}, ROUND(AVG(r.review_score),2) FROM dw.orders o "
                                 "JOIN dw.order_reviews r ON r.order_id = o.order_id WHERE o.order_status = 'delivered' "
                                 f"{A18} GROUP BY 1 ORDER BY 1"))
    item("a6_nota_mes_a_mes_2018", "Qual a nota média de avaliação mês a mês em 2018?", extremos(n18),
         grupo="A meses + soma")

    # ---------- B. outros recortes com total ----------
    reg17 = valores(consultar(cur, f"SELECT c.customer_region, ROUND(SUM(oi.price),2) {RECEITA}{A17} GROUP BY 1 ORDER BY 2 DESC"))
    item("b1_receita_todas_regioes_2017_total", "Receita de todas as regiões em 2017 e o total",
         reg17[:2] + [sum(reg17)], grupo="B recortes + total")
    uf18 = consultar(cur, f"SELECT c.customer_state, COUNT(*) {PEDIDOS}{A18} GROUP BY 1 ORDER BY 2 DESC")
    item("b2_pedidos_cada_estado_2018_soma", "Quantos pedidos foram entregues em cada estado em 2018? Traga também a soma",
         valores(uf18)[:2] + [sum(valores(uf18))], grupo="B recortes + total")
    tri17 = valores(consultar(cur, f"SELECT date_trunc('quarter', o.order_purchase_timestamp), ROUND(SUM(oi.price),2) "
                                   f"{RECEITA}{A17} GROUP BY 1 ORDER BY 1"))
    item("b3_receita_trimestres_2017_soma", "Receita por trimestre em 2017 e a soma dos trimestres",
         tri17 + [sum(tri17)], grupo="B recortes + total")
    item("b4_receita_por_ano_total", "Receita por ano, de 2017 e 2018, e o total",
         [5962902.01, 7218125.12, 5962902.01 + 7218125.12], grupo="B recortes + total")
    pag = valores(consultar(cur, "SELECT p.payment_type, COUNT(DISTINCT o.order_id) FROM dw.orders o "
                                 "JOIN dw.order_payments p ON p.order_id = o.order_id AND p.payment_sequential = 1 "
                                 f"WHERE o.order_status = 'delivered' {A18} GROUP BY 1 ORDER BY 2 DESC"))
    item("b5_pedidos_forma_pagamento_2018_total", "Número de pedidos por forma de pagamento em 2018 e o total",
         pag[:2] + [sum(pag)], grupo="B recortes + total")

    # ---------- C. cruzamentos ----------
    se18 = valores(consultar(cur, f"SELECT {MES}, ROUND(SUM(oi.price),2) {RECEITA}{A18} "
                                  "AND c.customer_region = 'Sudeste' GROUP BY 1 ORDER BY 1"))
    item("c1_receita_mes_sudeste_2018", "Receita por mês do Sudeste em 2018", extremos(se18), grupo="C cruzamentos")
    cruz = consultar(cur, f"SELECT c.customer_region, {MES}, ROUND(SUM(oi.price),2) {RECEITA}"
                          f"{periodo('2018-06-01', '2018-09-01')} GROUP BY 1, 2 ORDER BY 3 DESC")
    item("c2_receita_regiao_e_mes_trimestre", "Receita por região e por mês no último trimestre",
         valores(cruz)[:2] + [valores(cruz)[-1]], grupo="C cruzamentos")
    sp17 = valores(consultar(cur, f"SELECT {MES}, COUNT(*) {PEDIDOS}{A17} AND c.customer_state = 'SP' GROUP BY 1 ORDER BY 1"))
    item("c3_pedidos_sp_por_mes_2017", "Quantos pedidos de São Paulo (SP) por mês em 2017?", extremos(sp17),
         grupo="C cruzamentos")

    # ---------- D. rankings ----------
    top3 = consultar(cur, f"SELECT {MES}, ROUND(SUM(oi.price),2) {RECEITA}{A17} GROUP BY 1 ORDER BY 2 DESC LIMIT 3")
    item("d1_top3_meses_receita_2017", "Quais os 3 meses de maior receita em 2017?", valores(top3), grupo="D rankings")
    top5 = consultar(cur, f"SELECT c.customer_state, ROUND(SUM(oi.price),2) {RECEITA}{A18} GROUP BY 1 ORDER BY 2 DESC LIMIT 5")
    item("d2_top5_estados_receita_2018", "Top 5 estados por receita em 2018", valores(top5), grupo="D rankings")
    menor = consultar(cur, f"SELECT {MES}, COUNT(*) {PEDIDOS}{A18} GROUP BY 1 ORDER BY 2 ASC LIMIT 1")
    item("d3_mes_menos_pedidos_2018", "Qual mês de 2018 teve o menor número de pedidos?", valores(menor),
         grupo="D rankings")

    # ---------- E. comparações, médias e participação ----------
    jan_ago17 = consultar(cur, f"SELECT ROUND(SUM(oi.price),2) {RECEITA}{periodo('2017-01-01', '2017-09-01')}")[0][0]
    item("e1_crescimento_2018_vs_2017", "Qual foi o crescimento da receita de 2018 em relação a 2017?",
         [jan_ago17, 7218125.12, 100 * (7218125.12 / jan_ago17 - 1)], grupo="E comparações")
    item("e2_media_mensal_2017", "Qual a média mensal de receita em 2017?", [5962902.01 / 12], grupo="E comparações")
    reg18 = valores(consultar(cur, f"SELECT c.customer_region, ROUND(SUM(oi.price),2) {RECEITA}{A18} GROUP BY 1 ORDER BY 2 DESC"))
    item("e3_participacao_regioes_2018", "Qual a participação de cada região na receita de 2018, em percentual?",
         [100 * reg18[0] / sum(reg18), 100 * reg18[-1] / sum(reg18)], grupo="E comparações")
    mes18 = consultar(cur, f"SELECT EXTRACT(MONTH FROM o.order_purchase_timestamp), ROUND(SUM(oi.price),2) {RECEITA}{A18} "
                           "GROUP BY 1 ORDER BY 1")
    mes17 = dict(consultar(cur, f"SELECT EXTRACT(MONTH FROM o.order_purchase_timestamp), ROUND(SUM(oi.price),2) "
                                f"{RECEITA}{periodo('2017-01-01', '2017-09-01')} GROUP BY 1"))
    item("e4_cada_mes_2018_vs_2017", "Compare a receita de cada mês de 2018 com o mesmo mês de 2017",
         [mes18[0][1], mes17[mes18[0][0]], mes18[-1][1], mes17[mes18[-1][0]]], grupo="E comparações")

    # ---------- F. outras métricas por mês ----------
    canc = valores(consultar(cur, f"SELECT {MES}, ROUND(100.0 * COUNT(*) FILTER (WHERE o.order_status IN "
                                  f"('canceled','unavailable')) / COUNT(*), 2) FROM dw.orders o WHERE true {A18} "
                                  "GROUP BY 1 ORDER BY 1"))
    item("f1_cancelamento_por_mes_2018", "Taxa de cancelamento por mês em 2018", extremos(canc), grupo="F outras métricas")
    prazo = valores(consultar(cur, f"SELECT {MES}, ROUND(100.0 * AVG((o.order_delivered_customer_date::date <= "
                                   "o.order_estimated_delivery_date::date)::int), 2) FROM dw.orders o "
                                   "WHERE o.order_status = 'delivered' AND o.order_delivered_customer_date IS NOT NULL "
                                   f"{A18} GROUP BY 1 ORDER BY 1"))
    item("f2_prazo_cada_mes_2018", "Percentual de entregas no prazo em cada mês de 2018", extremos(prazo),
         grupo="F outras métricas")

    # ---------- G. outras formas de escrever a pergunta original ----------
    r17 = valores(consultar(cur, f"SELECT {MES}, ROUND(SUM(oi.price),2) {RECEITA}{A17} GROUP BY 1 ORDER BY 1"))
    for id_, pergunta in [
        ("g1_faturamento_mensal_total_geral", "Faturamento mensal de 2017 + total geral"),
        ("g2_liste_jan_a_dez_some", "Liste a receita de jan a dez de 2017 e some tudo"),
        ("g3_quanto_vendemos_cada_mes", "Quanto vendemos em cada mês de 2017? E qual o total?"),
        ("g4_receita_mensal_somando", "Receita mensal de 2017, somando tudo no final"),
    ]:
        item(id_, pergunta, extremos(r17) + [sum(r17)], grupo="G outras formas")

    # ---------- H. continuações de conversa ----------
    item("h1_meses_e_depois_outro_ano", ["Qual foi a receita de todos os meses de 2017?", "E em 2018?"],
         extremos(r18), grupo="H conversa")
    item("h2_regioes_e_depois_a_soma", ["Qual a receita por região em 2018?", "E a soma delas?"],
         [7218125.12], grupo="H conversa")
    item("h3_meses_e_depois_regiao", ["Receita de todos os meses de 2018", "E só no Sudeste?"],
         extremos(se18), grupo="H conversa")
    # ---------- I. casos da avaliação do supervisor (16/12/2026) ----------
    # mais de 50 grupos com total: antes o total saía só das 50 primeiras linhas
    cat18 = valores(consultar(cur, f"SELECT p.product_category_name, ROUND(SUM(oi.price),2) {RECEITA}"
                                   f"{A18} GROUP BY 1 ORDER BY 2 DESC".replace(
        "JOIN dw.customers c", "JOIN dw.products p ON p.product_id = oi.product_id JOIN dw.customers c")))
    item("i1_categorias_2018_e_total", "Qual a receita por categoria em 2018 e o total?",
         [cat18[0], 7218125.12], grupo="I avaliação do supervisor")
    top10 = valores(consultar(cur, f"SELECT c.customer_city, ROUND(SUM(oi.price),2) {RECEITA}{A18} "
                                   "GROUP BY 1 ORDER BY 2 DESC LIMIT 10"))
    item("i2_top10_cidades_2018", "Quais as 10 cidades com maior receita em 2018?",
         [top10[0], top10[-1]], grupo="I avaliação do supervisor")
    return itens


def main() -> None:
    url = os.getenv("DATABASE_URL", "postgresql://analytics:analytics@localhost:5432/analytics")
    with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://")) as conn, conn.cursor() as cur:
        itens = montar(cur)
    with SAIDA.open("w", encoding="utf-8") as f:
        for item in itens:
            f.write(json.dumps(item, ensure_ascii=False) + "\n")
    print(f"{len(itens)} perguntas em {SAIDA}")
    for item in itens:
        print(f"  {item['id']}: {item['valores']}")


if __name__ == "__main__":
    main()
