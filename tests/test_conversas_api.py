# tests/test_conversas_api.py
# Rotas de conversa da API, com o armazenamento (conversas.py) e o grafo
# substituídos por versões em memória: não precisa de banco nem de LLM.
import uuid
from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

import api
from state import AgentContext


class ArmazenamentoFalso:
    def __init__(self):
        self.conversas, self.mensagens = {}, {}

    def criar_conversa(self, titulo=None):
        agora = datetime.now(timezone.utc)
        c = {"id": str(uuid.uuid4()), "titulo": titulo, "criada_em": agora, "atualizada_em": agora}
        self.conversas[c["id"]] = c
        self.mensagens[c["id"]] = []
        return dict(c)

    def listar_conversas(self, limite=50):
        return [dict(c, mensagens=len(self.mensagens[c["id"]])) for c in self.conversas.values()]

    def obter_conversa(self, conversa_id):
        if conversa_id not in self.conversas:
            return None
        return dict(self.conversas[conversa_id], mensagens=list(self.mensagens[conversa_id]))

    def ultimas_mensagens(self, conversa_id, n=3):
        return self.mensagens[conversa_id][-n:]

    def salvar_mensagem(self, conversa_id, pergunta, interpretada, resposta, intencao):
        self.mensagens[conversa_id].append({
            "pergunta": pergunta, "pergunta_interpretada": interpretada, "resposta": resposta,
            "intencao": intencao, "criada_em": datetime.now(timezone.utc)})

    def apagar_conversa(self, conversa_id):
        self.mensagens.pop(conversa_id, None)
        return self.conversas.pop(conversa_id, None) is not None


@pytest.fixture
def cliente():
    falso = ArmazenamentoFalso()
    recebido = []

    def grafo_falso(pergunta, conversa=None):
        recebido.append(conversa)
        interpretada = "Qual foi a receita de 2017 no Sudeste?" if pergunta == "E no Sudeste?" else pergunta
        return AgentContext(pergunta=interpretada, intencao="dado", resposta_final="R$ 1,00")

    with patch.object(api, "conversas", falso), patch.object(api, "run_grafo", grafo_falso):
        yield TestClient(api.app), falso, recebido


def test_criar_listar_e_apagar_conversa(cliente):
    http, _, _ = cliente
    criada = http.post("/conversas")
    assert criada.status_code == 201
    id_ = criada.json()["id"]
    assert [c["id"] for c in http.get("/conversas").json()] == [id_]
    assert http.delete(f"/conversas/{id_}").status_code == 204
    assert http.get(f"/conversas/{id_}").status_code == 404
    assert http.delete(f"/conversas/{id_}").status_code == 404


def test_perguntar_com_conversa_envia_o_historico_e_grava_o_turno(cliente):
    http, falso, recebido = cliente
    id_ = http.post("/conversas").json()["id"]
    http.post("/perguntar", json={"pergunta": "Qual foi a receita de 2017?", "conversa_id": id_})
    r = http.post("/perguntar", json={"pergunta": "E no Sudeste?", "conversa_id": id_}).json()

    assert r["pergunta_interpretada"] == "Qual foi a receita de 2017 no Sudeste?"
    assert r["conversa_id"] == id_
    assert recebido[0] == []  # primeiro turno: conversa vazia
    assert recebido[1][0]["pergunta"] == "Qual foi a receita de 2017?"
    mensagens = http.get(f"/conversas/{id_}").json()["mensagens"]
    assert [m["pergunta"] for m in mensagens] == ["Qual foi a receita de 2017?", "E no Sudeste?"]
    assert mensagens[1]["pergunta_interpretada"] == "Qual foi a receita de 2017 no Sudeste?"


def test_perguntar_sem_conversa_continua_independente(cliente):
    http, falso, recebido = cliente
    r = http.post("/perguntar", json={"pergunta": "Qual foi a receita de 2017?"})
    assert r.status_code == 200 and r.json()["conversa_id"] is None
    assert recebido == [None]
    assert falso.conversas == {}


def test_perguntar_com_conversa_inexistente_da_404(cliente):
    http, _, _ = cliente
    r = http.post("/perguntar", json={"pergunta": "oi", "conversa_id": str(uuid.uuid4())})
    assert r.status_code == 404


def test_falha_no_banco_de_conversas_vira_503_sem_detalhe(cliente):
    http, falso, _ = cliente

    def quebrado(*_):
        raise RuntimeError("connection to server at 172.18.0.2 port 5432 failed")

    falso.criar_conversa = quebrado
    r = http.post("/conversas")
    assert r.status_code == 503
    assert "172.18" not in r.text


# /health confere o banco de verdade (avaliação de 16/12/2026)
def test_health_com_banco_no_ar():
    r = TestClient(api.app).get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "dados": "ok", "conversas": "ok"}


def test_health_sem_banco_responde_503():
    with patch("api._checar_dados", side_effect=OSError("sem conexão")):
        r = TestClient(api.app).get("/health")
    assert r.status_code == 503
    assert r.json()["status"] == "degradado" and r.json()["dados"] == "indisponivel"
