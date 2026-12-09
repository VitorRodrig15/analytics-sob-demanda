# tests/test_skill_recorte.py
# Skill "total vs grupo": decide se a pergunta pede um total ou um resultado
# separado por alguma dimensao. Casos tirados das perguntas reais do
# dicionario (knowledge/exemplos_sql.json) e do dataset de avaliacao.
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import grafo
from gerador_sql import gerar_sql
from skills import instrucao
from skills.recorte import resolver_recorte
from state import AgentContext


class _ClienteFalso:
    def __init__(self):
        self.mensagens = None
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        self.mensagens = kwargs["messages"]
        escolha = SimpleNamespace(message=SimpleNamespace(content="SELECT 1"), finish_reason="stop")
        return SimpleNamespace(choices=[escolha])


@pytest.mark.parametrize("pergunta", [
    "Qual foi a receita total em 2017?",
    "Quantos pedidos foram entregues no último mês?",
    "Qual o ticket médio deste ano?",
    "Qual o tempo médio de entrega no último trimestre?",
    "Quantos pedidos tivemos na Black Friday de 2017?",
    "Qual a nota média de avaliação dos clientes?",
    "Quanto o frete representou sobre a receita em 2017?",
    "O que é churn de vendedores e qual foi o churn do último trimestre?",
])
def test_pergunta_de_total(pergunta):
    assert resolver_recorte(pergunta) == {"tipo": "total", "dimensoes": []}


@pytest.mark.parametrize("pergunta, dimensoes", [
    ("Qual o ticket médio por forma de pagamento?", ["forma de pagamento"]),
    ("Qual o percentual de entregas no prazo por região?", ["região"]),
    ("Qual o peso do frete sobre a receita em cada região?", ["região"]),
    ("Como evoluiu o número de pedidos mês a mês em 2018?", ["mês"]),
    ("Qual foi a evolução mensal da receita em 2017?", ["mês"]),
    ("Como a nota média de avaliação variou ao longo dos meses?", ["mês"]),
    ("O tempo de entrega melhorou ao longo dos trimestres?", ["trimestre"]),
    ("Como evoluiu a taxa de cancelamento por mês?", ["mês"]),
    ("Qual foi a taxa de churn de vendedores por região no último trimestre?", ["região"]),
    ("Qual a margem de contribuição por categoria?", ["categoria"]),
    ("Qual a receita por região do cliente em 2018?", ["região"]),
    ("receita por estado e por categoria", ["estado", "categoria"]),
])
def test_pergunta_com_recorte(pergunta, dimensoes):
    assert resolver_recorte(pergunta) == {"tipo": "grupo", "dimensoes": dimensoes}


@pytest.mark.parametrize("pergunta", [
    "Compare a receita do Sudeste com a do Nordeste em 2018.",
    "Como foi a receita de 2018 em relação a 2017?",
    "Quais são as 10 categorias com maior receita?",
    "Quem foram os 10 vendedores com maior receita em 2018?",
    "Quais estados têm mais atrasos nas entregas?",
    "Liste os pedidos entregues com nota de avaliação igual a 0.",
    "Qual o CNPJ dos vendedores com maior faturamento em 2018?",
])
def test_nao_decide_em_ranking_lista_ou_comparacao(pergunta):
    assert resolver_recorte(pergunta) is None


def test_instrucoes_vem_do_skill_md():
    assert "GROUP BY" in instrucao("recorte", variante="total", lista="")
    texto = instrucao("recorte", variante="grupo", lista="estado, categoria")
    assert "estado, categoria" in texto


def test_gerador_recebe_a_instrucao_de_recorte():
    cliente = _ClienteFalso()
    gerar_sql("qual a nota media?", [], None, cliente, recorte=resolver_recorte("qual a nota media?"))
    assert "GROUP BY" in cliente.mensagens[1]["content"]


def test_no_gerador_sql_resolve_e_guarda_o_recorte():
    # "do Sul" tira a pergunta da consulta pronta: o Gerador e chamado
    ctx = AgentContext(pergunta="Qual a nota média de avaliação dos clientes do Sul?", intencao="dado")
    with patch("grafo.gerar_sql", return_value="SELECT 1") as mocked:
        grafo.no_gerador_sql(ctx, client=None)
    assert ctx.recorte == {"tipo": "total", "dimensoes": []}
    assert mocked.call_args.kwargs["recorte"] == ctx.recorte
    assert any("skill recorte" in h for h in ctx.historico)


# "todos os meses" também é recorte (09/12/2026: "receita de todos os meses de
# 2017 e a soma deles" virou um total só, com GROUP BY proibido pela skill)
@pytest.mark.parametrize("pergunta, dimensao", [
    ("me traga dados da receita de todos os meses de 2017. e tambem a soma deles", "mês"),
    ("Receita de cada um dos meses de 2018", "mês"),
    ("Receita de todas as regiões em 2018", "região"),
    ("Pedidos de todos os estados em 2017", "estado"),
    ("Receita de todas as categorias em 2018", "categoria"),
])
def test_todos_os_e_recorte(pergunta, dimensao):
    assert resolver_recorte(pergunta) == {"tipo": "grupo", "dimensoes": [dimensao]}


def test_ultimos_meses_continua_sendo_periodo_e_nao_recorte():
    assert resolver_recorte("Qual a receita dos últimos 3 meses?") == {"tipo": "total", "dimensoes": []}


def test_liste_com_meses_e_recorte_e_sem_dimensao_nao_decide():
    assert resolver_recorte("Liste a receita de jan a dez de 2017 e some tudo") == {"tipo": "grupo", "dimensoes": ["mês"]}
    assert resolver_recorte("Liste os vendedores de São Paulo") is None
    assert resolver_recorte("Receita de janeiro a dezembro de 2017")["dimensoes"] == ["mês"]
