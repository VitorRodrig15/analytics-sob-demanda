"""Módulo de recuperação (retrieval) + CLI de busca.

Dada uma pergunta em linguagem natural, retrieve() devolve os K chunks
mais relevantes de rag.documents, cada um com o score de similaridade de
cosseno. O resto do arquivo é um CLI pra testar uma busca na mão, sem
rodar o pipeline inteiro nem esperar a LLM.

Uso como módulo (de outro script em scripts/):
    from search import retrieve
    chunks = retrieve("qual o ticket medio?", k=3)

Uso como CLI (dentro do container):
    docker compose exec app python scripts/tools/search.py "qual o ticket medio por regiao?"
    docker compose exec app python scripts/tools/search.py "pergunta" --k 5 --tipo sql_example
"""
import argparse
import os
import warnings
from dataclasses import dataclass
from functools import lru_cache

import psycopg
from langchain_nvidia_ai_endpoints import NVIDIAEmbeddings

warnings.filterwarnings("ignore")

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nvidia/nemotron-3.5-embed-1b")
EMBEDDING_DIM = int(os.getenv("EMBEDDING_DIM", "1024"))
DOC_TYPES = ["metric", "business_rule", "table_schema", "sql_example"]

SEARCH_SQL = """
    SELECT id, doc_type, title, content, 1 - (embedding <=> %(q)s::vector) AS similaridade
    FROM rag.documents
    WHERE (%(tipo)s::text IS NULL OR doc_type = %(tipo)s)
      AND (%(excluir_tipo)s::text IS NULL OR doc_type <> %(excluir_tipo)s)
    ORDER BY embedding <=> %(q)s::vector
    LIMIT %(k)s
"""


@dataclass
class RetrievedChunk:
    """Um chunk encontrado na busca, com o score de similaridade da pergunta."""
    id: str
    doc_type: str
    title: str
    content: str
    similarity: float


def database_url() -> str:
    url = os.getenv("DATABASE_URL", "postgresql://analytics:analytics@localhost:5432/analytics")
    return url.replace("postgresql+psycopg://", "postgresql://")


def to_pgvector(values: list[float]) -> str:
    return "[" + ",".join(f"{v:.7f}" for v in values) + "]"


@lru_cache(maxsize=1)
def _embedder() -> NVIDIAEmbeddings:
    """Cliente de embeddings criado uma vez por processo: criar um novo a cada
    busca custava ~360 ms (medido), sem nenhum ganho."""
    return NVIDIAEmbeddings(model=EMBEDDING_MODEL, api_key=os.environ["NVIDIA_API_KEY"],
                            dimensions=EMBEDDING_DIM, truncate="END")


def retrieve(pergunta: str, k: int = 3, tipo: str | None = None,
             excluir_tipo: str | None = None) -> list[RetrievedChunk]:
    """Busca os k chunks mais parecidos com a pergunta em rag.documents, por
    similaridade de cosseno.

    tipo filtra por doc_type (metric, business_rule, table_schema, sql_example);
    None busca em todos os tipos. excluir_tipo tira um doc_type da busca.
    Conexao somente leitura.
    """
    vector = to_pgvector(_embedder().embed_query(pergunta))

    with psycopg.connect(database_url()) as conn:
        conn.read_only = True
        rows = conn.execute(SEARCH_SQL, {"q": vector, "tipo": tipo, "excluir_tipo": excluir_tipo,
                                         "k": k}).fetchall()

    return [RetrievedChunk(id=r[0], doc_type=r[1], title=r[2], content=r[3], similarity=r[4])
            for r in rows]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pergunta")
    parser.add_argument("--k", type=int, default=3, help="quantidade de chunks (padrao 3)")
    parser.add_argument("--tipo", choices=DOC_TYPES, help="filtrar por tipo de chunk")
    parser.add_argument("--conteudo", action="store_true", help="mostrar o conteudo do 1o chunk")
    args = parser.parse_args()

    chunks = retrieve(args.pergunta, k=args.k, tipo=args.tipo)

    print(f'\nPergunta: "{args.pergunta}"\n')
    print(f"{'#':<3}{'similaridade':<14}{'tipo':<15}titulo")
    for i, chunk in enumerate(chunks, 1):
        print(f"{i:<3}{chunk.similarity:<14.3f}{chunk.doc_type:<15}{chunk.title}")
    if args.conteudo and chunks:
        print(f"\n--- Conteudo entregue ao agente ({chunks[0].id}) ---\n{chunks[0].content}")


if __name__ == "__main__":
    main()
