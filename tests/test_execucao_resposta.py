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
