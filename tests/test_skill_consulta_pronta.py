# tests/test_skill_consulta_pronta.py
# Skill consulta_pronta: pergunta simples (uma metrica, um periodo, total) usa
# o SQL de referencia do dicionario com as datas trocadas, sem chamar o
# Gerador. Qualquer palavra que indique outro filtro manda para o Gerador.
from unittest.mock import patch

import pytest

import grafo
from skills.consulta_pronta import montar_consulta, reconhecer_metrica
from skills.periodo import resolver_periodo
from skills.recorte import resolver_recorte
from state import AgentContext
from validador import validar_sql


@pytest.mark.parametrize("pergunta, metrica", [
    ("Qual foi a receita de 2017?", "Receita"),
    ("Qual a receita deste ano?", "Receita"),
    ("Quanto foi o faturamento do último trimestre?", "Receita"),
    ("Quantos pedidos foram entregues no último mês?", "Número de pedidos"),
    ("Qual o ticket médio de 2018?", "Ticket médio"),
    ("Quantos clientes únicos compraram em 2017?", "Clientes únicos"),
    ("Quantos vendedores estavam ativos em 2017?", "Vendedores ativos"),
    ("Qual a nota média de avaliação em 2018?", "Nota média de avaliação"),
    ("Qual a taxa de cancelamento em 2018?", "Taxa de cancelamento"),
    ("Qual o tempo médio de entrega no último trimestre?", "Tempo médio de entrega"),
    ("Qual a nota média de avaliação dos clientes?", "Nota média de avaliação"),
])
def test_reconhece_a_metrica(pergunta, metrica):
    assert reconhecer_metrica(pergunta) == metrica


@pytest.mark.parametrize("pergunta", [
    "Qual a receita do Sudeste em 2018?",               # filtro de regiao
    "Qual a receita de cama mesa e banho em 2018?",      # filtro de categoria
    "Qual a receita por vendedor em 2018?",              # outra metrica parecida
    "Qual a taxa de recompra em 2018?",                  # metrica com periodos encadeados
    "Qual foi o churn do último trimestre?",             # idem
    "Me explica a receita e o frete de 2018",            # duas metricas
    "Qual a receita no boleto em 2018?",                 # filtro de pagamento
])
def test_nao_reconhece_quando_sobra_filtro_ou_metrica_complexa(pergunta):
    assert montar_consulta(_ctx(pergunta)) is None


def _ctx(pergunta, intencao="dado"):
    return AgentContext(pergunta=pergunta, intencao=intencao,
                        periodo=resolver_periodo(pergunta), recorte=resolver_recorte(pergunta))


def test_monta_o_sql_de_referencia_com_o_periodo_da_pergunta():
    ctx = _ctx("Qual foi a receita de 2017?")
    sql = montar_consulta(ctx)["sql"]
    assert "SUM(oi.price)" in sql and "'delivered'" in sql
    assert ">= '2017-01-01'" in sql and "<  '2018-01-01'" in sql
    assert "2018-09-01" not in sql


def test_sql_montado_passa_no_validador_com_todas_as_checagens():
    for pergunta in ["Qual foi a receita de 2017?", "Qual a taxa de cancelamento em 2018?",
                     "Qual o tempo médio de entrega no último trimestre?",
                     "Quantos pedidos foram entregues no último mês?"]:
        ctx = _ctx(pergunta)
        pronta = montar_consulta(ctx)
        r = validar_sql(pronta["sql"], periodo=ctx.periodo, pergunta=pergunta,
                        contexto_rag=[{"fonte": pronta["metrica"], "tipo": "metric",
                                       "conteudo": "```sql\n" + pronta["sql"] + "\n```"}])
        assert r.ok, (pergunta, r.motivo)


@pytest.mark.parametrize("ctx", [
    _ctx("Qual a receita por região em 2018?"),                 # recorte grupo
    _ctx("Como foi a receita de 2018 em relação a 2017?"),      # sem periodo unico
    _ctx("O que é receita?", intencao="definicao"),
])
def test_nao_se_aplica_fora_do_caso_simples(ctx):
    assert montar_consulta(ctx) is None


def test_no_gerador_usa_a_consulta_pronta_sem_chamar_a_llm():
    ctx = AgentContext(pergunta="Qual foi a receita de 2017?", intencao="dado")
    with patch("grafo.gerar_sql") as mocked:
        grafo.no_gerador_sql(ctx, client=None)
    mocked.assert_not_called()
    assert "'2017-01-01'" in ctx.sql_gerado
    assert any("skill consulta_pronta: Receita" in h for h in ctx.historico)


def test_correcao_depois_de_erro_volta_para_o_gerador():
    ctx = AgentContext(pergunta="Qual foi a receita de 2017?", intencao="dado",
                       motivo_rejeicao="qualquer", tentativas=1)
    with patch("grafo.gerar_sql", return_value="SELECT 1") as mocked:
        grafo.no_gerador_sql(ctx, client=None)
    mocked.assert_called_once()
