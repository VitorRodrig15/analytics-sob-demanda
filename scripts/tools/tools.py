"""Tools (functions) que o agente usa: busca no dicionário semântico e consulta no banco.

Uso (de outro script):
    from tools import TOOLS, execute_tool
    resultado_json = execute_tool("busca_vetorial", {"pergunta": "..."})
"""
import json
import logging
import os
import re
import time
from urllib.parse import urlsplit, urlunsplit

import psycopg

from search import retrieve

logger = logging.getLogger(__name__)

MAX_ROWS = 50         # nenhuma consulta devolve mais que isso pro agente
STATEMENT_CHARS = 4000  # limite de tamanho do SQL que aceitamos ler

# Bloqueia aqui mesmo antes de chegar no banco. A trava que importa de
# verdade é a role agente_leitura (read-only), isso aqui é só uma camada a mais.
FORBIDDEN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|GRANT|REVOKE|CREATE|CALL|COPY)\b",
    re.IGNORECASE,
)

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "busca_vetorial",
            "description": (
                "Busca no dicionário semântico (métricas, regras de negócio, "
                "descrições de tabela e exemplos de SQL validados) os trechos "
                "mais relevantes para uma pergunta. Use sempre antes de "
                "escrever uma consulta SQL, para saber a fórmula e as regras "
                "corretas - nunca invente uma fórmula de memória."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "pergunta": {"type": "string", "description": "A pergunta ou termo a buscar"},
                    "k": {"type": "integer", "description": "Quantos resultados trazer (padrão 3)"},
                },
                "required": ["pergunta"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "consulta_banco",
            "description": (
                "Executa uma consulta SELECT de leitura no schema dw (dados "
                "de negócio: pedidos, clientes, vendedores, produtos, "
                "pagamentos, avaliações). Use só depois de buscar a fórmula "
                "e as regras no busca_vetorial. Só SELECT é permitido; "
                "qualquer outro comando é recusado pelo banco."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {"type": "string", "description": "A consulta SELECT completa, no schema dw"},
                },
                "required": ["sql"],
            },
        },
    },
]


def agent_database_url() -> str:
    """Connection string do usuario agente_leitura (reusa host/porta/banco de DATABASE_URL)."""
    base = os.getenv("DATABASE_URL", "postgresql://analytics:analytics@localhost:5432/analytics")
    base = base.replace("postgresql+psycopg://", "postgresql://")
    parts = urlsplit(base)
    user = os.environ["AGENT_DB_USER"]
    password = os.environ["AGENT_DB_PASSWORD"]
    netloc = f"{user}:{password}@{parts.hostname}:{parts.port or 5432}"
    return urlunsplit((parts.scheme, netloc, parts.path, "", ""))


# Mensagem mostrada no lugar do erro cru de conexao: o texto do psycopg traz
# IP, porta e usuario do banco, que nao devem chegar ao gestor (vao so pro log).
ERRO_CONEXAO = (
    "Não foi possível acessar o banco de dados agora. "
    "Tente de novo em alguns minutos."
)


def erro_de_conexao(exc: Exception) -> bool:
    """True quando a falha e de infraestrutura (banco fora do ar, senha
    errada, rede), e nao do SQL: refazer o SQL nao resolve esse tipo de erro.
    O timeout da consulta (QueryCanceled) continua sendo erro do SQL."""
    if isinstance(exc, KeyError):  # AGENT_DB_USER / AGENT_DB_PASSWORD ausentes no .env
        return True
    return isinstance(exc, psycopg.OperationalError) and not isinstance(
        exc, psycopg.errors.QueryCanceled
    )


def tool_busca_vetorial(pergunta: str, k: int = 3, excluir_tipo: str | None = None) -> str:
    # a API da NVIDIA as vezes devolve um 500 passageiro; 1 retentativa resolve
    try:
        chunks = retrieve(pergunta, k=k, excluir_tipo=excluir_tipo)
    except Exception:
        time.sleep(2)
        chunks = retrieve(pergunta, k=k, excluir_tipo=excluir_tipo)
    return json.dumps(
        [{"fonte": c.title, "tipo": c.doc_type, "similaridade": round(c.similarity, 3),
          "conteudo": c.content} for c in chunks],
        ensure_ascii=False,
    )


def tool_consulta_banco(sql: str) -> str:
    sql = sql.strip().rstrip(";")

    if len(sql) > STATEMENT_CHARS:
        return json.dumps({"erro": "consulta muito longa"})
    if ";" in sql:
        return json.dumps({"erro": "apenas uma instrução por chamada"})
    if not re.match(r"^\s*(SELECT|WITH)\b", sql, re.IGNORECASE):
        return json.dumps({"erro": "só consultas SELECT (ou WITH ... SELECT) são permitidas"})
    if FORBIDDEN.search(sql):
        return json.dumps({"erro": "comando não permitido - só leitura"})
    if not re.search(r"\bdw\.\w+", sql):
        return json.dumps({"erro": "a consulta precisa referenciar uma tabela do schema dw (ex.: dw.orders)"})

    try:
        with psycopg.connect(agent_database_url()) as conn:
            conn.read_only = True
            with conn.cursor() as cur:
                cur.execute(f"SELECT * FROM ({sql}) AS consulta LIMIT {MAX_ROWS}")
                columns = [d.name for d in cur.description]
                rows = cur.fetchall()
    except (psycopg.Error, KeyError) as exc:
        if erro_de_conexao(exc):
            logger.error("tool_consulta_banco: falha de conexao com o banco: %s", exc)
            return json.dumps({"erro": ERRO_CONEXAO}, ensure_ascii=False)
        # erro do SQL: devolve pro agente corrigir sozinho, sem derrubar o script
        return json.dumps({"erro": str(exc).splitlines()[0]})

    return json.dumps(
        {"colunas": columns, "linhas": [dict(zip(columns, row)) for row in rows],
         "total_retornado": len(rows)},
        ensure_ascii=False, default=str,
    )


def execute_tool(name: str, arguments: dict) -> str:
    """Despacha para a função certa a partir do nome que a LLM pediu.

    Qualquer exceção vira um JSON de erro, nunca derruba o processo.
    """
    try:
        if name == "busca_vetorial":
            return tool_busca_vetorial(arguments["pergunta"], arguments.get("k", 3))
        if name == "consulta_banco":
            return tool_consulta_banco(arguments["sql"])
        return json.dumps({"erro": f"ferramenta desconhecida: {name}"})
    except Exception as exc:
        return json.dumps({"erro": f"falha ao executar {name}: {exc}"})
