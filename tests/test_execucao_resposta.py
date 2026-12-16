# tests/test_execucao_resposta.py
from execucao_resposta import _montar_user_content, executar_sql
from state import AgentContext


def test_montar_user_content_fora_de_escopo_nao_tenta_responder():
    ctx = AgentContext(
        pergunta="me passa a receita de um bolo de maracuja",
        intencao="fora_de_escopo",
    )
    conteudo = _montar_user_content(ctx)
    assert "não tem relação" in conteudo
    assert "não tente responder" in conteudo


def test_executar_sql_sucesso():
    resultado, erro = executar_sql("SELECT COUNT(*) AS total FROM dw.orders")
    assert erro is None
    assert resultado["total_retornado"] == 1
    assert resultado["linhas"][0]["total"] > 0


def test_executar_sql_erro_de_sintaxe_nao_derruba_processo():
    resultado, erro = executar_sql("SELECT coluna_que_nao_existe FROM dw.orders")
    assert resultado is None
    assert erro is not None

def _ctx_com_exemplo(**campos):
    return AgentContext(
        pergunta="o que e ticket medio e qual foi em 2018?",
        intencao="ambas",
        contexto_rag=[
            {"fonte": "Ticket medio", "tipo": "metric", "conteudo": "receita media por pedido"},
            {"fonte": "Ticket por forma de pagamento?", "tipo": "sql_example", "conteudo": "SELECT payment_type"},
        ],
        **campos,
    )

def test_montar_user_content_com_resultado_nao_mostra_exemplos_de_sql():
    # a LLM narrava o exemplo ("por forma de pagamento") em vez do resultado real
    ctx = _ctx_com_exemplo(resultado_execucao={"colunas": ["ticket_medio"], "linhas": [{"ticket_medio": 136.75}]})
    conteudo = _montar_user_content(ctx)
    assert "136,75" in conteudo
    assert "fonte: Ticket medio" in conteudo
    assert "forma de pagamento" not in conteudo
    assert "payment_type" not in conteudo
    assert len(ctx.contexto_rag) == 2  # o estado fica intacto (API mostra as fontes)

def test_montar_user_content_esgotado_nao_mostra_exemplos_de_sql():
    ctx = _ctx_com_exemplo(tentativas=3, erro_execucao="erro")
    conteudo = _montar_user_content(ctx)
    assert "fonte: Ticket medio" in conteudo
    assert "payment_type" not in conteudo

def test_montar_user_content_so_com_exemplos_omite_o_bloco_de_contexto():
    ctx = _ctx_com_exemplo(resultado_execucao={"colunas": ["a"], "linhas": [{"a": 1}]})
    ctx.contexto_rag = ctx.contexto_rag[1:]
    conteudo = _montar_user_content(ctx)
    assert "Contexto do dicionário" not in conteudo
    assert "payment_type" not in conteudo


def test_montar_user_content_tira_o_sql_de_referencia_da_metrica():
    # o SQL de referencia usa datas de 2018; a LLM achava que o resultado de
    # 2017 era de outro periodo e dizia que nao havia resultado
    ctx = AgentContext(
        pergunta="qual foi a receita de 2017?",
        intencao="dado",
        contexto_rag=[{
            "fonte": "Receita",
            "tipo": "metric",
            "conteudo": "soma dos itens\n\n```sql\nSELECT 1 WHERE d >= '2018-01-01'\n```\nobs final",
        }],
        resultado_execucao={"colunas": ["receita"], "linhas": [{"receita": 5962902.01}]},
    )
    conteudo = _montar_user_content(ctx)
    assert "soma dos itens" in conteudo
    assert "obs final" in conteudo
    assert "2018-01-01" not in conteudo
    assert "```" not in conteudo


# Numeros formatados em Python antes da LLM: ela trocava digitos
# (4.786.465,60 virou 4 786 645,60) e as vezes nao arredondava (4.1415201...).
from datetime import date, datetime
from decimal import Decimal

import pytest

from execucao_resposta import formatar_valor


@pytest.mark.parametrize("valor, esperado", [
    (Decimal("4786465.60"), "4.786.465,60"),
    (Decimal("4.1415201792019439"), "4,14"),
    (Decimal("0.85"), "0,85"),
    (Decimal("0.0012"), "0,0012"),
    (Decimal("-1234.5"), "-1.234,50"),
    (6351, "6351"),
    (42136, "42.136"),
    (2017, "2017"),
    (0, "0"),
    (1.5, "1,50"),
    (None, "sem valor"),
    ("credit_card", "credit_card"),
    (True, "True"),
    (date(2018, 8, 1), "2018-08-01"),
    (datetime(2018, 8, 1, 10, 30), "2018-08-01 10:30:00"),
])
def test_formatar_valor(valor, esperado):
    assert formatar_valor(valor) == esperado


def test_resultado_chega_formatado_para_a_llm():
    ctx = AgentContext(
        pergunta="receita por regiao", intencao="dado",
        resultado_execucao={"colunas": ["regiao", "receita"],
                            "linhas": [{"regiao": "Sudeste", "receita": Decimal("4786465.60")}]},
    )
    conteudo = _montar_user_content(ctx)
    assert "4.786.465,60" in conteudo
    assert "Decimal(" not in conteudo
    assert ctx.resultado_execucao["linhas"][0]["receita"] == Decimal("4786465.60")  # estado intacto


# soma pedida pelo gestor é calculada por código, não pela LLM
from decimal import Decimal

from execucao_resposta import soma_das_linhas

MESES = [{"mes": "2017-01", "receita": Decimal("120312.87")},
         {"mes": "2017-02", "receita": Decimal("247303.02")}]


def test_soma_das_linhas_quando_a_pergunta_pede():
    texto = soma_das_linhas("receita de todos os meses de 2017 e a soma deles", MESES)
    assert "receita = 367.615,89" in texto and "2 linhas" in texto


def test_sem_pedido_de_soma_nao_soma():
    assert soma_das_linhas("receita de todos os meses de 2017", MESES) is None


def test_uma_linha_so_nao_soma():
    assert soma_das_linhas("qual a soma da receita?", MESES[:1]) is None


def test_coluna_de_grupo_numerica_nao_e_somada_e_contagem_fica_inteira():
    linhas = [{"mes": 1, "pedidos": 10}, {"mes": 2, "pedidos": 20000}]
    texto = soma_das_linhas("total de pedidos por mês", linhas)
    assert "pedidos = 20.010" in texto and "mes =" not in texto


def test_soma_entra_no_material_e_passa_na_conferencia():
    from execucao_resposta import material_da_resposta
    from skills.conferencia import conferir
    from state import AgentContext
    ctx = AgentContext(pergunta="receita de todos os meses de 2017 e a soma deles", intencao="dado",
                       resultado_execucao={"colunas": ["mes", "receita"], "linhas": MESES, "total_retornado": 2})
    assert conferir("A soma dos meses foi 367.615,89.", material_da_resposta(ctx)) == []


def test_linha_de_total_vinda_do_sql_nao_e_somada_de_novo():
    # 09/12: o Gerador fez UNION com uma linha TOTAL e a soma saiu dobrada
    linhas = MESES + [{"mes": "2017-03", "receita": Decimal("100")},
                      {"mes": None, "receita": Decimal("367715.89")}]
    assert soma_das_linhas("receita de todos os meses e a soma deles", linhas) is None


def test_coluna_com_total_repetido_em_todas_as_linhas_nao_e_somada():
    # o Gerador às vezes traz SUM(...) OVER () como coluna extra
    linhas = [dict(l, total_2017=Decimal("367615.89")) for l in MESES]
    texto = soma_das_linhas("receita de todos os meses e a soma deles", linhas)
    assert "receita = 367.615,89" in texto and "total_2017" not in texto


def test_somando_tambem_pede_soma():
    assert soma_das_linhas("Receita mensal de 2017, somando tudo no final", MESES)


def test_aviso_de_filtro_de_regiao_quando_o_sql_filtrou():
    from execucao_resposta import filtro_de_regiao_aplicado
    sql = "SELECT mes, receita FROM x WHERE c.customer_region = 'Sudeste' GROUP BY 1"
    aviso = filtro_de_regiao_aplicado("Receita por mês do Sudeste em 2018", sql)
    assert "região Sudeste" in aviso
    assert filtro_de_regiao_aplicado("Receita por mês em 2018", sql) is None
    assert filtro_de_regiao_aplicado("Receita do Sudeste", "SELECT 1") is None


def test_aviso_de_regiao_entra_no_material():
    from state import AgentContext
    ctx = AgentContext(pergunta="Receita por mês do Sudeste em 2018", intencao="dado",
                       sql_gerado="SELECT 1 WHERE c.customer_region = 'Sudeste'",
                       resultado_execucao={"colunas": ["mes", "receita"], "linhas": MESES, "total_retornado": 2})
    assert "já filtrou a região Sudeste" in _montar_user_content(ctx)


# resultado com mais de 50 linhas: a LLM recebe 50, mas a contagem e a soma
# usam o resultado inteiro (avaliação de 16/12/2026: 73 categorias, total 36% abaixo)
def test_executar_sql_corta_em_50_mas_conta_e_soma_tudo():
    sql = "SELECT n AS dia, n * 10 AS receita FROM generate_series(1, 73) AS n"
    resultado, erro = executar_sql(sql)
    assert erro is None
    assert len(resultado["linhas"]) == 50
    assert resultado["truncado"] is True
    assert resultado["total_linhas"] == 73
    assert resultado["somas"] == {"receita": 10 * 73 * 74 // 2}


def test_executar_sql_sem_corte_nao_marca_truncado():
    resultado, _ = executar_sql("SELECT n FROM generate_series(1, 10) AS n")
    assert resultado["truncado"] is False and "somas" not in resultado


def test_soma_de_resultado_cortado_usa_o_total_completo():
    resultado = {"linhas": MESES, "truncado": True, "total_linhas": 73,
                 "somas": {"receita": Decimal("7218125.12")}}
    texto = soma_das_linhas("receita por categoria e o total", MESES, resultado)
    assert "73 linhas" in texto and "receita = 7.218.125,12" in texto


def test_soma_acima_do_limite_de_leitura_nao_informa_total():
    resultado = {"linhas": MESES, "truncado": True, "acima_do_limite_de_leitura": True}
    texto = soma_das_linhas("receita por cliente e o total", MESES, resultado)
    assert "Não informe nenhum total" in texto


def test_aviso_de_corte_entra_no_material():
    ctx = AgentContext(pergunta="receita por categoria em 2018", intencao="dado",
                       resultado_execucao={"colunas": ["mes", "receita"], "linhas": MESES,
                                           "total_retornado": 2, "truncado": True, "total_linhas": 73})
    assert "mostrando 2 de 73 linhas" in _montar_user_content(ctx)


def test_coluna_repetida_sai_das_linhas_e_aparece_uma_vez():
    linhas = [dict(l, total_receita=Decimal("367615.89")) for l in MESES]
    ctx = AgentContext(pergunta="receita por mês de 2017", intencao="dado",
                       resultado_execucao={"colunas": ["mes", "receita", "total_receita"],
                                           "linhas": linhas, "total_retornado": 2})
    conteudo = _montar_user_content(ctx)
    assert conteudo.count("367.615,89") == 1 and "mostre uma vez só" in conteudo
