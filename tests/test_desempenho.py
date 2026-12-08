# tests/test_desempenho.py
# Reaproveitamento de objetos caros e medicao de tempo por etapa do grafo.
# Medido antes da mudanca: criar o cliente de embeddings custava ~360 ms a
# cada busca; compilar o grafo, ~50 ms a cada pergunta.
from unittest.mock import patch

import grafo
import search
import skills
from state import AgentContext


def test_cliente_de_embeddings_e_criado_uma_vez():
    search._embedder.cache_clear()
    with patch("search.NVIDIAEmbeddings") as construtor:
        construtor.return_value.embed_query.return_value = [0.1] * 1024
        search.retrieve("receita de 2017")
        search.retrieve("ticket medio")
    assert construtor.call_count == 1
    search._embedder.cache_clear()


def test_grafo_e_compilado_uma_vez():
    assert grafo._grafo_compilado() is grafo._grafo_compilado()


def test_skill_md_e_lido_uma_vez():
    skills._ler_skill.cache_clear()
    skills.instrucao("recorte", variante="total", lista="")
    skills.instrucao("recorte", variante="total", lista="")
    assert skills._ler_skill.cache_info().misses == 1


def test_no_medido_soma_o_tempo_da_etapa():
    ctx = AgentContext(pergunta="x")
    medido = grafo._medido("validador", lambda c: c)
    medido(ctx)
    medido(ctx)  # a mesma etapa pode rodar mais de uma vez no loop de correcao
    assert set(ctx.tempos) == {"validador"}
    assert ctx.tempos["validador"] >= 0


def test_run_grafo_registra_o_tempo_de_cada_etapa_percorrida():
    with patch("grafo.classificar_intencao", return_value="esclarecimento"), \
         patch("grafo.responder", return_value="Pode detalhar a pergunta?"):
        ctx = grafo.run_grafo("e ai, como estamos?")
    # memoria roda sempre (sem conversa, só repassa a pergunta)
    assert set(ctx.tempos) == {"memoria", "orquestrador", "execucao_resposta"}
