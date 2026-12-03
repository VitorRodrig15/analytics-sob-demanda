# tests/test_skill_impedimentos.py
# Skills que reconhecem perguntas impossiveis antes do SQL:
#   campo_existe         - dado que nao existe na base (CNPJ, telefone...)
#   metrica_indisponivel - metrica que nao da para calcular (margem, lucro...)
from unittest.mock import patch

import pytest

import grafo
from execucao_resposta import _montar_user_content
from grafo_routing import rotear_apos_semantico
from skills.campo_existe import resolver_campo
from skills.metrica_indisponivel import resolver_metrica
from state import AgentContext


@pytest.mark.parametrize("pergunta, pedido", [
    ("Qual o CNPJ dos vendedores com maior faturamento em 2018?", "CNPJ"),
    ("Me passa o CPF dos clientes que mais compraram", "CPF"),
    ("Qual o telefone dos vendedores do Sul?", "telefone"),
    ("Liste o e-mail dos clientes de SP", "e-mail"),
    ("Quais são os nomes dos clientes que mais compraram em 2018?", "nome"),
    ("Qual o nome do vendedor com maior receita?", "nome"),
    ("Qual o endereço dos vendedores?", "endereço"),
    ("Qual a idade média dos clientes?", "idade"),
])
def test_campo_inexistente_e_reconhecido(pergunta, pedido):
    impedimento = resolver_campo(pergunta)
    assert impedimento["pedido"] == pedido and impedimento["skill"] == "campo_existe"


@pytest.mark.parametrize("pergunta", [
    "Qual a receita por categoria em 2018?",
    "Qual o nome da categoria com mais pedidos?",
    "Quantos clientes únicos compraram em 2017?",
    "Qual a receita por cidade do vendedor?",
    "Qual o peso do frete sobre a receita em cada região?",
])
def test_campo_existente_nao_e_bloqueado(pergunta):
    assert resolver_campo(pergunta) is None


@pytest.mark.parametrize("pergunta", [
    "Qual foi a margem de lucro por categoria?",
    "Qual a margem de contribuição por categoria?",
    "Qual foi o lucro de 2018?",
    "Qual o CMV do último trimestre?",
    "Qual o ROI das campanhas de marketing?",
    "Qual o CAC em 2018?",
    "Quanto temos em estoque?",
    "Qual a rentabilidade por vendedor?",
    "Batemos a meta de vendas de agosto?",
])
def test_metrica_indisponivel_e_reconhecida(pergunta):
    assert resolver_metrica(pergunta)["skill"] == "metrica_indisponivel"


@pytest.mark.parametrize("pergunta", [
    "Qual a receita de 2017?",
    "Qual o custo de frete relativo por região?",
    "Qual o percentual do frete sobre a receita?",
    "Qual o ticket médio deste ano?",
    "Qual a metade dos pedidos entregues?",
])
def test_metrica_disponivel_nao_e_bloqueada(pergunta):
    assert resolver_metrica(pergunta) is None


def test_impedimento_pula_o_sql():
    ctx = AgentContext(pergunta="x", intencao="dado", impedimento={"skill": "campo_existe"})
    assert rotear_apos_semantico(ctx) == "impedimento"


def test_sem_impedimento_segue_para_o_sql():
    assert rotear_apos_semantico(AgentContext(pergunta="x", intencao="dado")) == "gerar_sql"


def test_no_semantico_rag_detecta_o_impedimento_em_pergunta_de_dado():
    ctx = AgentContext(pergunta="Qual foi a margem de lucro por categoria?", intencao="dado")
    with patch("grafo.buscar_contexto", return_value=[]):
        grafo.no_semantico_rag(ctx)
    assert ctx.impedimento["skill"] == "metrica_indisponivel"
    assert any("skill metrica_indisponivel" in h for h in ctx.historico)


def test_definicao_de_metrica_indisponivel_continua_explicando():
    ctx = AgentContext(pergunta="O que é margem de contribuição?", intencao="definicao")
    with patch("grafo.buscar_contexto", return_value=[]):
        grafo.no_semantico_rag(ctx)
    assert ctx.impedimento is None


def test_resposta_explica_o_impedimento_e_oferece_alternativa():
    ctx = AgentContext(pergunta="Qual o CNPJ dos vendedores?", intencao="dado",
                       impedimento=resolver_campo("Qual o CNPJ dos vendedores?"))
    conteudo = _montar_user_content(ctx)
    assert "CNPJ" in conteudo and "não existe" in conteudo
    assert "seller_id" in conteudo
