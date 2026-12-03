# tests/test_erro_conexao.py
"""Erro de conexão com o banco (senha errada, banco fora do ar) não é erro do
SQL: não volta ao Gerador e não mostra IP/porta ao gestor."""
import json
from unittest.mock import patch

import psycopg

import grafo
from execucao_resposta import executar_sql
from state import AgentContext
from tools import ERRO_CONEXAO, erro_de_conexao, tool_consulta_banco


def test_senha_errada_vira_mensagem_generica_sem_ip_nem_porta(monkeypatch):
    monkeypatch.setenv("AGENT_DB_PASSWORD", "senha_errada")
    resultado, erro = executar_sql("SELECT COUNT(*) FROM dw.orders")
    assert resultado is None
    assert erro == ERRO_CONEXAO
    assert "5432" not in erro and "agente_leitura" not in erro


def test_variavel_de_ambiente_ausente_tambem_e_erro_de_conexao(monkeypatch):
    monkeypatch.delenv("AGENT_DB_PASSWORD", raising=False)
    _, erro = executar_sql("SELECT 1 FROM dw.orders")
    assert erro == ERRO_CONEXAO


def test_erro_de_sql_continua_indo_para_o_gerador():
    _, erro = executar_sql("SELECT coluna_que_nao_existe FROM dw.orders")
    assert erro != ERRO_CONEXAO
    assert "coluna_que_nao_existe" in erro


def test_timeout_da_consulta_e_erro_do_sql():
    assert not erro_de_conexao(psycopg.errors.QueryCanceled("canceling statement due to statement timeout"))
    assert erro_de_conexao(psycopg.OperationalError("connection failed"))


def test_no_execucao_nao_volta_ao_gerador_quando_o_banco_cai():
    ctx = AgentContext(pergunta="Qual foi a receita de 2017?", intencao="dado",
                       sql_gerado="SELECT 1 FROM dw.orders", validacao_ok=True)
    with patch("grafo.executar_sql", return_value=(None, ERRO_CONEXAO)), \
         patch("grafo.responder") as llm:
        grafo.no_execucao_resposta(ctx, client=None)
    llm.assert_not_called()
    assert ctx.tentativas == 0
    assert ctx.resposta_final == ERRO_CONEXAO
    assert grafo._rotear_apos_execucao_resposta(ctx) == "fim"


def test_tool_do_legado_tambem_esconde_o_detalhe_da_conexao(monkeypatch):
    monkeypatch.setenv("AGENT_DB_PASSWORD", "senha_errada")
    saida = json.loads(tool_consulta_banco("SELECT COUNT(*) FROM dw.orders"))
    assert saida == {"erro": ERRO_CONEXAO}
