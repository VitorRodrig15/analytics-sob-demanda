# tests/test_skill_resposta_simples.py
# Skill resposta_simples: resultado de uma linha e uma coluna, em pergunta de
# dado, vira frase montada pelo codigo, sem chamar a LLM.
from decimal import Decimal
from unittest.mock import patch

import pytest

import grafo
from skills.periodo import resolver_periodo
from skills.resposta_simples import montar_resposta_simples
from state import AgentContext

RECEITA = {"fonte": "Receita", "tipo": "metric", "conteudo": "..."}
EXEMPLO = {"fonte": "Qual foi a receita total em 2017?", "tipo": "sql_example", "conteudo": "..."}


def _ctx(coluna, valor, intencao="dado", pergunta="Qual foi a receita de 2017?", linhas=None):
    return AgentContext(
        pergunta=pergunta, intencao=intencao, validacao_ok=True,
        periodo=resolver_periodo(pergunta), contexto_rag=[EXEMPLO, RECEITA],
        resultado_execucao={"colunas": [coluna], "linhas": linhas if linhas is not None else [{coluna: valor}]},
    )


@pytest.mark.parametrize("coluna, valor, trecho", [
    ("receita", Decimal("5962902.01"), "Receita: R$ 5.962.902,01"),
    ("ticket_medio", Decimal("136.75"), "Ticket médio: R$ 136,75"),
    ("pedidos_entregues", 6351, "Pedidos entregues: 6351"),
    ("clientes_unicos", 42136, "Clientes únicos: 42.136"),
    ("nota_media", Decimal("4.14"), "Nota média de avaliação: 4,14"),
    ("taxa_cancelamento_pct", Decimal("0.85"), "Taxa de cancelamento: 0,85%"),
    ("frete_sobre_receita_pct", Decimal("16.08"), "Frete sobre a receita: 16,08%"),
    ("vendedores_ativos_2017", 1690, "Vendedores ativos: 1690"),
])
def test_monta_a_frase_com_valor_formatado(coluna, valor, trecho):
    assert trecho in montar_resposta_simples(_ctx(coluna, valor))


def test_informa_periodo_e_fonte_sem_citar_exemplo():
    texto = montar_resposta_simples(_ctx("receita", Decimal("5962902.01")))
    assert "2017-01-01 a 2017-12-31" in texto
    assert "Fonte: Receita" in texto
    assert "Qual foi a receita total" not in texto


def test_periodo_padrao_e_avisado():
    ctx = _ctx("nota_media", Decimal("4.16"), pergunta="Qual a nota média de avaliação dos clientes?")
    assert "a pergunta não cita período" in montar_resposta_simples(ctx)


@pytest.mark.parametrize("ctx", [
    _ctx("ticket_medio", Decimal("136.75"), intencao="ambas"),            # precisa explicar o conceito
    _ctx("receita", None),                                               # valor nulo
    _ctx("receita", None, linhas=[]),                                     # sem linhas
    _ctx("regiao", "Sudeste"),                                            # texto, nao numero
    _ctx("receita", 1, linhas=[{"receita": 1}, {"receita": 2}]),          # mais de uma linha
])
def test_nao_se_aplica(ctx):
    assert montar_resposta_simples(ctx) is None


def test_mais_de_uma_coluna_nao_se_aplica():
    ctx = _ctx("receita", 1)
    ctx.resultado_execucao = {"colunas": ["a", "b"], "linhas": [{"a": 1, "b": 2}]}
    assert montar_resposta_simples(ctx) is None


def test_no_execucao_nao_chama_a_llm_quando_a_resposta_e_simples():
    ctx = _ctx("receita", Decimal("5962902.01"))
    with patch("grafo.responder") as mocked:
        grafo.no_execucao_resposta(ctx, client=None)
    mocked.assert_not_called()
    assert "R$ 5.962.902,01" in ctx.resposta_final
    assert any("skill resposta_simples" in h for h in ctx.historico)


def test_no_execucao_usa_a_llm_quando_nao_e_simples():
    ctx = _ctx("ticket_medio", Decimal("136.75"), intencao="ambas")
    with patch("grafo.responder", return_value="O ticket médio é R$ 136,75.") as mocked:
        grafo.no_execucao_resposta(ctx, client=None)
    mocked.assert_called_once()


def test_cita_so_a_fonte_principal():
    # o RAG traz 3 trechos; "Entregas no prazo" veio junto mas nao foi usada
    ctx = _ctx("pedidos", 6351, pergunta="Quantos pedidos foram entregues no último mês?")
    ctx.contexto_rag = [EXEMPLO, {"fonte": "Número de pedidos", "tipo": "metric"},
                        {"fonte": "Entregas no prazo", "tipo": "metric"}]
    texto = montar_resposta_simples(ctx)
    assert "Fonte: Número de pedidos." in texto
    assert "Entregas no prazo" not in texto


def test_resposta_simples_informa_os_periodos_comparados():
    from skills.periodo import resolver_comparacao
    from skills.resposta_simples import montar_resposta_simples
    from state import AgentContext
    ctx = AgentContext(pergunta="Quanto a receita cresceu de 2017 para 2018?", intencao="dado",
                       comparacao=resolver_comparacao("Quanto a receita cresceu de 2017 para 2018?"),
                       resultado_execucao={"colunas": ["crescimento_receita"],
                                           "linhas": [{"crescimento_receita": 4224668.99}], "total_retornado": 1})
    texto = montar_resposta_simples(ctx)
    assert "jan a ago de 2017 contra jan a ago de 2018" in texto
