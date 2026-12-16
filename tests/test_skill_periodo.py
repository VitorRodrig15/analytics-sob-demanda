# tests/test_skill_periodo.py
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import grafo
from execucao_resposta import _montar_user_content
from gerador_sql import gerar_sql
from skills import instrucao
from skills.periodo import resolver_periodo
from state import AgentContext


@pytest.mark.parametrize("pergunta, inicio, fim", [
    ("Qual foi a receita de 2017?", "2017-01-01", "2018-01-01"),
    ("Qual a receita de 2018?", "2018-01-01", "2018-09-01"),
    ("Qual foi a receita de agosto de 2018?", "2018-08-01", "2018-09-01"),
    ("Qual foi a receita de dezembro de 2017?", "2017-12-01", "2018-01-01"),
    ("Quantos pedidos foram entregues no último mês?", "2018-08-01", "2018-09-01"),
    ("E no mês passado?", "2018-08-01", "2018-09-01"),
    ("Qual foi a receita do último trimestre?", "2018-06-01", "2018-09-01"),
    ("receita dos últimos 3 meses", "2018-06-01", "2018-09-01"),
    ("receita do último semestre", "2018-03-01", "2018-09-01"),
    ("receita dos últimos 12 meses", "2017-09-01", "2018-09-01"),
    ("Qual a receita deste ano?", "2018-01-01", "2018-09-01"),
    ("Qual a receita do ano passado?", "2017-01-01", "2018-01-01"),
    ("Como evoluiu o número de pedidos mês a mês em 2018?", "2018-01-01", "2018-09-01"),
])
def test_resolve_periodos_da_pergunta(pergunta, inicio, fim):
    periodo = resolver_periodo(pergunta)
    assert (periodo["inicio"], periodo["fim"], periodo["origem"]) == (inicio, fim, "pergunta")


def test_sem_periodo_usa_o_padrao_dos_dados_confiaveis():
    periodo = resolver_periodo("Qual o ticket médio por forma de pagamento?")
    assert (periodo["inicio"], periodo["fim"], periodo["origem"]) == ("2017-01-01", "2018-09-01", "padrao")


def test_2016_avisa_volume_pequeno():
    assert "2016" in resolver_periodo("receita de 2016")["aviso"]


@pytest.mark.parametrize("pergunta", [
    "Como foi a receita de 2018 em relação a 2017?",
    "Compare a receita do último trimestre com o trimestre anterior",
    "Quantos pedidos tivemos na Black Friday de 2017?",
    "Qual a receita do dia 24/11/2017?",
    "receita de 2019",
])
def test_nao_decide_quando_ha_mais_de_um_periodo_ou_recorte_menor(pergunta):
    assert resolver_periodo(pergunta) is None


def test_instrucao_vem_do_skill_md_com_as_datas():
    texto = instrucao("periodo", **resolver_periodo("receita de 2017"))
    assert ">= '2017-01-01'" in texto and "< '2018-01-01'" in texto


class _ClienteFalso:
    def __init__(self):
        self.mensagens = None
        self.chat = SimpleNamespace(completions=self)

    def create(self, **kwargs):
        self.mensagens = kwargs["messages"]
        escolha = SimpleNamespace(message=SimpleNamespace(content="SELECT 1"), finish_reason="stop")
        return SimpleNamespace(choices=[escolha])


def test_gerador_recebe_o_periodo_resolvido():
    cliente = _ClienteFalso()
    gerar_sql("receita de 2017?", [], None, cliente, periodo=resolver_periodo("receita de 2017"))
    assert "'2017-01-01'" in cliente.mensagens[1]["content"]


def test_gerador_sem_periodo_nao_muda_a_mensagem():
    cliente = _ClienteFalso()
    gerar_sql("compare 2017 e 2018", [], None, cliente)
    assert "skill" not in cliente.mensagens[1]["content"].lower()


def test_no_gerador_sql_resolve_e_guarda_o_periodo():
    # "do Sudeste" tira a pergunta da consulta pronta: o Gerador e chamado
    ctx = AgentContext(pergunta="Qual foi a receita do Sudeste em 2017?", intencao="dado")
    with patch("grafo.gerar_sql", return_value="SELECT 1") as mocked:
        grafo.no_gerador_sql(ctx, client=None)
    assert ctx.periodo["inicio"] == "2017-01-01"
    assert mocked.call_args.kwargs["periodo"] == ctx.periodo
    assert any("periodo" in h for h in ctx.historico)


def test_resposta_informa_o_periodo_considerado():
    ctx = AgentContext(
        pergunta="qual o ticket medio por forma de pagamento?", intencao="dado",
        periodo=resolver_periodo("qual o ticket medio por forma de pagamento?"),
        resultado_execucao={"colunas": ["a"], "linhas": [{"a": 1}]},
    )
    conteudo = _montar_user_content(ctx)
    assert "2017-01-01" in conteudo and "2018-08-31" in conteudo
    assert "padrão" in conteudo


def test_no_validador_rejeita_sql_fora_do_periodo_da_skill():
    ctx = AgentContext(pergunta="receita de 2017", periodo=resolver_periodo("receita de 2017"),
                       sql_gerado="SELECT COUNT(*) FROM dw.orders o WHERE o.order_purchase_timestamp >= '2018-01-01'")
    grafo.no_validador(ctx)
    assert ctx.validacao_ok is False
    assert ctx.tentativas == 1
    assert "'2017-01-01'" in ctx.motivo_rejeicao


# semestre e trimestre numerados (09/12/2026: "primeiro semestre de 2018"
# virava 2018 inteiro e o Validador rejeitava o SQL certo)
@pytest.mark.parametrize("pergunta, inicio, fim", [
    ("Receita mês a mês no primeiro semestre de 2018, com o total", "2018-01-01", "2018-07-01"),
    ("Receita do 2º semestre de 2017", "2017-07-01", "2018-01-01"),
    ("Pedidos do 1º trimestre de 2017", "2017-01-01", "2017-04-01"),
    ("Pedidos do quarto trimestre de 2017", "2017-10-01", "2018-01-01"),
    ("Receita do terceiro trimestre de 2018", "2018-07-01", "2018-09-01"),
    ("Receita do segundo semestre de 2018", "2018-07-01", "2018-09-01"),
])
def test_semestre_e_trimestre_numerados(pergunta, inicio, fim):
    periodo = resolver_periodo(pergunta)
    assert (periodo["inicio"], periodo["fim"]) == (inicio, fim)


def test_trimestre_sem_dados_nao_decide():
    assert resolver_periodo("Receita do 4º trimestre de 2018") is None


def test_ultimo_semestre_continua_relativo():
    assert resolver_periodo("Receita do último semestre")["inicio"] == "2018-03-01"


# comparação 2017 x 2018 nos mesmos meses (avaliação de 16/12/2026)
from skills.periodo import resolver_comparacao


def test_crescimento_de_2017_para_2018_usa_jan_a_ago_nos_dois_anos():
    c = resolver_comparacao("Quanto a receita cresceu de 2017 para 2018?")
    assert (c["inicio_a"], c["fim_a"], c["inicio_b"], c["fim_b"]) == (
        "2017-01-01", "2017-09-01", "2018-01-01", "2018-09-01")


def test_outras_formas_de_comparar():
    assert resolver_comparacao("Compare o ticket médio de 2017 com 2018")
    assert resolver_comparacao("variação de pedidos entre 2017 e 2018")


def test_comparacao_nao_decide_com_meses_ou_um_ano_so():
    assert resolver_comparacao("Receita de 2017 e 2018 por mês") is None
    assert resolver_comparacao("compare março de 2017 com março de 2018") is None
    assert resolver_comparacao("Quanto a receita cresceu em 2018?") is None
    assert resolver_comparacao("crescimento de 2016 para 2017") is None
