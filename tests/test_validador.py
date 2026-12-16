# tests/test_validador.py
from validador import validar_sql


def test_aceita_select_simples_no_schema_dw():
    r = validar_sql("SELECT order_id FROM dw.orders LIMIT 10")
    assert r.ok is True


def test_aceita_with_select_no_schema_dw():
    r = validar_sql("WITH t AS (SELECT * FROM dw.orders) SELECT * FROM t")
    assert r.ok is True


def test_aceita_ponto_e_virgula_dentro_de_string_literal():
    # a regra antiga da E4 (tools.py) rejeitava isso por conter ";" no texto -
    # o sqlglot entende que e so um literal, nao um separador de statement
    sql = "SELECT * FROM dw.order_reviews WHERE review_comment_message = 'Otimo; recomendo'"
    r = validar_sql(sql)
    assert r.ok is True


def test_rejeita_insert():
    r = validar_sql("INSERT INTO dw.orders (order_id) VALUES ('x')")
    assert r.ok is False
    assert r.motivo


def test_rejeita_multiplas_instrucoes():
    r = validar_sql("SELECT * FROM dw.orders; DROP TABLE dw.orders")
    assert r.ok is False


def test_rejeita_tabela_fora_do_schema_dw():
    r = validar_sql("SELECT * FROM rag.chunks")
    assert r.ok is False


def test_rejeita_sql_sintaticamente_invalido_sem_lancar_excecao():
    r = validar_sql("SELECT FROM WHERE dw.orders")
    assert r.ok is False
    assert r.motivo


def test_rejeita_tabela_fora_do_schema_dw_escondida_atras_de_cte_de_escopo_diferente():
    # uma CTE chamada "orders", definida dentro de uma subquery (IN (...)),
    # nao pode "esconder" uma referencia de FROM orders no nivel de cima -
    # essa CTE tem escopo proprio, nao e visivel la fora. O FROM orders
    # externo e uma tabela de verdade, sem schema, e deve ser rejeitado.
    sql = (
        "SELECT * FROM orders WHERE order_id IN "
        "(WITH orders AS (SELECT 1 AS x) SELECT x FROM orders)"
    )
    r = validar_sql(sql)
    assert r.ok is False


def test_rejeita_delete_escondido_dentro_de_cte():
    # achado da revisao final: um DELETE/UPDATE/INSERT dentro de uma CTE,
    # com RETURNING, nao era pego porque o statement de topo e um
    # exp.Select normal - so o isinstance(corpo, exp.Select) passava.
    sql = "WITH x AS (DELETE FROM dw.orders RETURNING *) SELECT * FROM x"
    r = validar_sql(sql)
    assert r.ok is False
    assert r.motivo


def test_rejeita_update_escondido_dentro_de_cte():
    sql = "WITH x AS (UPDATE dw.orders SET price = 0 RETURNING *) SELECT * FROM x"
    r = validar_sql(sql)
    assert r.ok is False


def test_rejeita_insert_escondido_dentro_de_cte():
    sql = (
        "WITH x AS (INSERT INTO dw.orders (order_id) VALUES ('x') RETURNING *) "
        "SELECT * FROM x"
    )
    r = validar_sql(sql)
    assert r.ok is False


def test_rejeita_select_into():
    # SELECT ... INTO cria uma tabela nova - nao e uma leitura pura, mesmo
    # que o statement de topo seja um exp.Select.
    sql = "SELECT * INTO dw.copia FROM dw.orders"
    r = validar_sql(sql)
    assert r.ok is False
    assert r.motivo


def test_rejeita_consulta_sem_nenhuma_tabela_dw():
    # achado da revisao final: uma consulta sem nenhuma tabela real (so um
    # literal) passava pelo Validador e era narrada como "resultado real da
    # consulta ao banco" pelo Agente de Execucao/Resposta.
    r = validar_sql("SELECT 'Nao e possivel calcular essa metrica' AS mensagem")
    assert r.ok is False
    assert r.motivo


def test_rejeita_literal_numerico_sem_tabela():
    r = validar_sql("SELECT 5962902.01 AS receita")
    assert r.ok is False


def test_aceita_union_de_selects_no_schema_dw():
    sql = (
        "SELECT order_id FROM dw.orders UNION SELECT order_id FROM dw.order_items"
    )
    r = validar_sql(sql)
    assert r.ok is True


def test_aceita_except_de_selects_no_schema_dw():
    sql = (
        "SELECT order_id FROM dw.orders EXCEPT SELECT order_id FROM dw.order_items"
    )
    r = validar_sql(sql)
    assert r.ok is True


def test_rejeita_union_com_tabela_fora_do_schema_dw():
    sql = "SELECT order_id FROM dw.orders UNION SELECT chunk_id FROM rag.chunks"
    r = validar_sql(sql)
    assert r.ok is False


# Checagem de periodo (skill de periodo): o Gerador as vezes ignorava a data
# resolvida e a resposta informava um periodo diferente do consultado.
PERIODO_2017 = {"inicio": "2017-01-01", "fim": "2018-01-01"}
SQL_2017 = ("SELECT SUM(oi.price) FROM dw.orders o JOIN dw.order_items oi ON oi.order_id = o.order_id "
            "WHERE o.order_purchase_timestamp >= '2017-01-01' AND o.order_purchase_timestamp < '2018-01-01'")


def test_aceita_sql_com_o_periodo_resolvido():
    assert validar_sql(SQL_2017, periodo=PERIODO_2017).ok is True


def test_rejeita_sql_com_outro_periodo():
    r = validar_sql(SQL_2017.replace("2017-01-01", "2018-01-01").replace("< '2018-01-01'", "< '2018-09-01'"),
                    periodo=PERIODO_2017)
    assert r.ok is False
    assert "'2017-01-01'" in r.motivo and "'2018-01-01'" in r.motivo


def test_rejeita_sql_sem_o_inicio_do_periodo():
    sql = "SELECT SUM(oi.price) FROM dw.order_items oi JOIN dw.orders o ON o.order_id = oi.order_id WHERE o.order_purchase_timestamp < '2018-01-01'"
    assert validar_sql(sql, periodo=PERIODO_2017).ok is False


def test_sem_periodo_resolvido_nao_confere_datas():
    assert validar_sql("SELECT COUNT(*) FROM dw.orders WHERE order_purchase_timestamp >= '2010-01-01'").ok is True


def test_regra_de_seguranca_vem_antes_do_periodo():
    r = validar_sql("DELETE FROM dw.orders", periodo=PERIODO_2017)
    assert r.ok is False and "periodo" not in r.motivo.lower()


def test_comparacao_entre_anos_exige_os_mesmos_meses():
    from skills.periodo import resolver_comparacao
    c = resolver_comparacao("Quanto a receita cresceu de 2017 para 2018?")
    desigual = ("SELECT SUM(p.payment_value) FILTER (WHERE o.order_purchase_timestamp >= '2017-01-01' "
                "AND o.order_purchase_timestamp < '2018-01-01') AS r2017, SUM(p.payment_value) FILTER "
                "(WHERE o.order_purchase_timestamp >= '2018-01-01' AND o.order_purchase_timestamp < '2018-09-01') "
                "AS r2018 FROM dw.orders o JOIN dw.order_payments p ON p.order_id = o.order_id")
    r = validar_sql(desigual, comparacao=c)
    assert not r.ok and "mesmos meses" in r.motivo
    igual = desigual.replace("< '2018-01-01'", "< '2017-09-01'")
    assert validar_sql(igual, comparacao=c).ok


def test_comparacao_aceita_extract_month_ate_agosto():
    from skills.periodo import resolver_comparacao
    c = resolver_comparacao("Quanto a receita cresceu de 2017 para 2018?")
    sql = ("SELECT SUM(CASE WHEN EXTRACT(YEAR FROM o.order_purchase_timestamp) = 2018 THEN oi.price END) "
           "FROM dw.orders o JOIN dw.order_items oi ON oi.order_id = o.order_id "
           "WHERE EXTRACT(MONTH FROM o.order_purchase_timestamp) <= 8 "
           "AND o.order_purchase_timestamp >= '2017-01-01' AND o.order_purchase_timestamp < '2018-09-01'")
    assert validar_sql(sql, comparacao=c).ok
