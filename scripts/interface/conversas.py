"""Armazenamento das conversas do chat (schema chat no Postgres).

Fica fora do fluxo dos agentes: a API carrega as últimas mensagens daqui,
passa para o grafo (run_grafo(..., conversa=...)) e grava o turno novo
depois da resposta. Os agentes só recebem a lista pronta.

Usa o usuário principal (DATABASE_URL), não o agente_leitura: o SQL gerado
pela LLM roda com agente_leitura e por isso não enxerga este schema.
"""
import os
import uuid
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

SCHEMA_SQL = Path(__file__).resolve().parents[2] / "sql" / "chat_schema.sql"
_schema_pronto = False


def _url() -> str:
    url = os.getenv("DATABASE_URL", "postgresql://analytics:analytics@localhost:5432/analytics")
    return url.replace("postgresql+psycopg://", "postgresql://")


def _conectar() -> psycopg.Connection:
    global _schema_pronto
    conn = psycopg.connect(_url(), row_factory=dict_row, autocommit=True)
    if not _schema_pronto:
        conn.execute(SCHEMA_SQL.read_text(encoding="utf-8"))
        _schema_pronto = True
    return conn


def id_valido(conversa_id: str) -> bool:
    try:
        uuid.UUID(str(conversa_id))
        return True
    except ValueError:
        return False


def criar_conversa(titulo: str | None = None) -> dict:
    with _conectar() as conn:
        return conn.execute(
            "INSERT INTO chat.conversas (titulo) VALUES (%s) "
            "RETURNING id::text, titulo, criada_em, atualizada_em",
            (titulo,),
        ).fetchone()


def listar_conversas(limite: int = 50) -> list[dict]:
    with _conectar() as conn:
        return conn.execute(
            "SELECT c.id::text, c.titulo, c.criada_em, c.atualizada_em, count(m.id) AS mensagens "
            "FROM chat.conversas c LEFT JOIN chat.mensagens m ON m.conversa_id = c.id "
            "GROUP BY c.id ORDER BY c.atualizada_em DESC LIMIT %s",
            (limite,),
        ).fetchall()


def obter_conversa(conversa_id: str) -> dict | None:
    """Conversa com todas as mensagens, ou None se não existir."""
    if not id_valido(conversa_id):
        return None
    with _conectar() as conn:
        conversa = conn.execute(
            "SELECT id::text, titulo, criada_em, atualizada_em FROM chat.conversas WHERE id = %s",
            (conversa_id,),
        ).fetchone()
        if conversa is None:
            return None
        conversa["mensagens"] = conn.execute(
            "SELECT pergunta, pergunta_interpretada, resposta, intencao, criada_em "
            "FROM chat.mensagens WHERE conversa_id = %s ORDER BY id",
            (conversa_id,),
        ).fetchall()
        return conversa


def ultimas_mensagens(conversa_id: str, n: int = 3) -> list[dict]:
    """Os últimos n turnos, do mais antigo para o mais novo (é o que o grafo recebe)."""
    with _conectar() as conn:
        linhas = conn.execute(
            "SELECT pergunta, pergunta_interpretada, resposta, intencao "
            "FROM chat.mensagens WHERE conversa_id = %s ORDER BY id DESC LIMIT %s",
            (conversa_id, n),
        ).fetchall()
    return list(reversed(linhas))


def salvar_mensagem(conversa_id: str, pergunta: str, pergunta_interpretada: str,
                    resposta: str | None, intencao: str | None) -> None:
    with _conectar() as conn:
        conn.execute(
            "INSERT INTO chat.mensagens (conversa_id, pergunta, pergunta_interpretada, resposta, intencao) "
            "VALUES (%s, %s, %s, %s, %s)",
            (conversa_id, pergunta, pergunta_interpretada, resposta, intencao),
        )
        # a primeira pergunta vira o título da conversa
        conn.execute(
            "UPDATE chat.conversas SET atualizada_em = now(), titulo = coalesce(titulo, left(%s, 80)) "
            "WHERE id = %s",
            (pergunta, conversa_id),
        )


def apagar_conversa(conversa_id: str) -> bool:
    """Apaga a conversa e as mensagens (ON DELETE CASCADE). False se não existia."""
    if not id_valido(conversa_id):
        return False
    with _conectar() as conn:
        return conn.execute("DELETE FROM chat.conversas WHERE id = %s", (conversa_id,)).rowcount > 0
