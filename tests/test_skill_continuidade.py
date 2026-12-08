# tests/test_skill_continuidade.py
# Skill continuidade: "E no Sudeste?" vira pergunta completa usando a conversa.
# Na linha de base (sem memória), 0 de 21 continuações foram respondidas.
from unittest.mock import MagicMock, patch

import pytest

import grafo
from skills.continuidade import analisar, reescrever_com_llm, resolver_continuidade
from state import AgentContext


def conversa(*perguntas):
    return [{"pergunta": p, "pergunta_interpretada": p, "resposta": "R$ 1,00"} for p in perguntas]


@pytest.mark.parametrize("anterior, pergunta, esperada", [
    ("Qual foi a receita de 2017?", "E no Sudeste?", "Qual foi a receita de 2017 no Sudeste?"),
    ("Qual foi a receita de 2017?", "E em 2018?", "Qual foi a receita em 2018?"),
    ("Qual foi a receita de 2017 no Sudeste?", "E em 2018?", "Qual foi a receita no Sudeste em 2018?"),
    ("Qual foi a receita de 2017 no Sudeste?", "E no Sul?", "Qual foi a receita de 2017 no Sul?"),
    ("Qual a nota média de avaliação em 2018?", "E em 2017?", "Qual a nota média de avaliação em 2017?"),
    ("Qual a receita por região do cliente em 2018?", "E em 2017?",
     "Qual a receita por região do cliente em 2017?"),
    ("Qual foi a receita do último mês?", "E em agosto de 2018?", "Qual foi a receita em agosto de 2018?"),
    ("Qual foi a receita de 2017?", "No último trimestre?", "Qual foi a receita no último trimestre?"),
    ("Qual foi a receita de 2017?", "Agora por categoria", "Qual foi a receita de 2017 por categoria?"),
])
def test_regra_troca_regiao_periodo_ou_recorte(anterior, pergunta, esperada):
    assert analisar(pergunta, conversa(anterior)) == {"tipo": "regra", "pergunta": esperada}


def test_usa_a_pergunta_interpretada_do_ultimo_turno():
    turnos = [{"pergunta": "E no Sudeste?", "pergunta_interpretada": "Qual foi a receita de 2017 no Sudeste?",
               "resposta": ""}]
    assert analisar("E em 2018?", turnos)["pergunta"] == "Qual foi a receita no Sudeste em 2018?"


def test_sem_conversa_nao_muda_nada():
    assert analisar("E no Sudeste?", [])["tipo"] == "sem_conversa"
    assert analisar("E no Sudeste?", None)["tipo"] == "sem_conversa"


@pytest.mark.parametrize("pergunta", [
    "O que é churn de vendedores?",
    "Quantos clientes únicos compraram em 2018?",
    "Como está a receita?",  # "está" não é referência ("esta")
])
def test_pergunta_completa_e_assunto_novo(pergunta):
    assert analisar(pergunta, conversa("Qual foi a receita de 2017?"))["tipo"] == "nova"


@pytest.mark.parametrize("pergunta", [
    "E qual a definição disso?",   # referência: só a LLM sabe o que é "isso"
    "E o ticket médio?",           # outra métrica: a LLM decide o que manter
    "E quanto foi no Sudeste?",    # outra pergunta dentro da continuação
])
def test_casos_que_vao_para_a_llm(pergunta):
    assert analisar(pergunta, conversa("Qual foi a receita de 2017?"))["tipo"] == "llm"


def test_desse_ano_e_periodo_nao_referencia():
    resultado = analisar("E no Sul desse ano?", conversa("Qual foi a receita de 2017?"))
    assert resultado["tipo"] != "nova"
    assert "isso" not in (resultado["pergunta"] or "")


def _cliente(texto):
    client = MagicMock()
    client.chat.completions.create.return_value.choices = [MagicMock(message=MagicMock(content=texto))]
    return client


def test_llm_recebe_a_conversa_e_devolve_uma_linha():
    client = _cliente('"Qual é a definição de ticket médio?"\n<|channel|>x')
    nova = reescrever_com_llm("E qual a definição disso?", conversa("Qual foi o ticket médio em 2018?"), client)
    assert nova == "Qual é a definição de ticket médio?"
    prompt = client.chat.completions.create.call_args.kwargs["messages"][0]["content"]
    assert "Gestor: Qual foi o ticket médio em 2018?" in prompt
    assert "Nova mensagem: E qual a definição disso?" in prompt


def test_llm_sem_texto_mantem_a_pergunta():
    client = _cliente("")
    assert resolver_continuidade("E qual a definição disso?", conversa("Qual foi o ticket médio?"), client) is None


def test_regra_nao_chama_a_llm():
    client = _cliente("nao deveria ser usado")
    r = resolver_continuidade("E no Sudeste?", conversa("Qual foi a receita de 2017?"), client)
    assert r == {"pergunta": "Qual foi a receita de 2017 no Sudeste?", "origem": "regra"}
    client.chat.completions.create.assert_not_called()


def test_no_memoria_reescreve_e_guarda_a_original():
    ctx = AgentContext(pergunta="E no Sudeste?", conversa=conversa("Qual foi a receita de 2017?"))
    ctx = grafo.no_memoria(ctx, client=None)
    assert ctx.pergunta == "Qual foi a receita de 2017 no Sudeste?"
    assert ctx.pergunta_original == "E no Sudeste?"
    assert "(regra)" in ctx.historico[-1]


def test_no_memoria_sem_conversa_nao_registra_nada():
    ctx = grafo.no_memoria(AgentContext(pergunta="Qual foi a receita de 2017?"), client=None)
    assert ctx.pergunta_original is None and ctx.historico == []


def test_no_memoria_com_llm_fora_do_ar_mantem_a_pergunta():
    client = MagicMock()
    client.chat.completions.create.side_effect = RuntimeError("API fora")
    ctx = AgentContext(pergunta="E qual a definição disso?", conversa=conversa("Qual foi o ticket médio?"))
    ctx = grafo.no_memoria(ctx, client)
    assert ctx.pergunta == "E qual a definição disso?"
    assert "falhou" in ctx.historico[-1]


def test_run_grafo_passa_a_pergunta_completa_ao_orquestrador():
    with patch("grafo.classificar_intencao", return_value="esclarecimento") as classificar, \
         patch("grafo.responder", return_value="ok"):
        ctx = grafo.run_grafo("E no Sudeste?", conversa=conversa("Qual foi a receita de 2017?"))
    assert classificar.call_args.args[0] == "Qual foi a receita de 2017 no Sudeste?"
    assert ctx.pergunta_original == "E no Sudeste?"
