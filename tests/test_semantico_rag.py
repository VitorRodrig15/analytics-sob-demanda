# tests/test_semantico_rag.py
from unittest.mock import patch

import grafo
import search
from semantico_rag import buscar_contexto
from state import AgentContext

def test_buscar_contexto_parseia_json_da_tool():
    fake_json = '[{"fonte": "Ticket medio", "tipo": "metrica", "similaridade": 0.9, "conteudo": "..."}]'
    with patch("semantico_rag.tool_busca_vetorial", return_value=fake_json) as mocked:
        resultado = buscar_contexto("qual o ticket medio?", k=3)
    mocked.assert_called_once_with("qual o ticket medio?", 3, None)
    assert resultado == [{"fonte": "Ticket medio", "tipo": "metrica", "similaridade": 0.9, "conteudo": "..."}]

def test_buscar_contexto_repassa_tipo_a_excluir():
    with patch("semantico_rag.tool_busca_vetorial", return_value="[]") as mocked:
        buscar_contexto("o que e ticket medio?", excluir_tipo="sql_example")
    mocked.assert_called_once_with("o que e ticket medio?", 3, "sql_example")

def test_definicao_nao_busca_exemplos_de_sql():
    # um exemplo como "ticket medio por forma de pagamento" contaminava a
    # definicao geral da metrica
    ctx = AgentContext(pergunta="o que e ticket medio?", intencao="definicao")
    with patch("grafo.buscar_contexto", return_value=[]) as mocked:
        grafo.no_semantico_rag(ctx)
    mocked.assert_called_once_with("o que e ticket medio?", excluir_tipo="sql_example")

def test_dado_e_ambas_continuam_buscando_exemplos_de_sql():
    for intencao in ("dado", "ambas"):
        ctx = AgentContext(pergunta="x", intencao=intencao)
        with patch("grafo.buscar_contexto", return_value=[]) as mocked:
            grafo.no_semantico_rag(ctx)
        mocked.assert_called_once_with("x", excluir_tipo=None)

def test_retrieve_exclui_o_tipo_no_banco():
    with patch("search.NVIDIAEmbeddings") as emb:
        emb.return_value.embed_query.return_value = [0.1] * 1024
        todos = {c.doc_type for c in search.retrieve("x", k=100)}
        filtrados = {c.doc_type for c in search.retrieve("x", k=100, excluir_tipo="sql_example")}
    assert "sql_example" in todos
    assert filtrados == todos - {"sql_example"}
