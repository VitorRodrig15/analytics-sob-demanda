"""API REST que expõe o sistema multiagente.

/perguntar chama o grafo (run_grafo, de grafo.py) e devolve a resposta,
as fontes citadas e o histórico passo a passo dos agentes.

Uso (dentro do container):
    docker compose exec app uvicorn api:app --host 0.0.0.0 --port 8000 --app-dir scripts

Depois, com o container rodando, acessar http://localhost:8000/docs
"""
import logging

from pydantic import BaseModel

from fastapi import FastAPI, HTTPException

from grafo import run_grafo

logger = logging.getLogger("api")

app = FastAPI(
    title="Vortex Analytics Copilot - API",
    description=(
        "API REST do sistema multiagente da Vortex Marketplace para analise "
        "de dados sob demanda (Entregavel 6)."
    ),
    version="0.1.0",
)


class PerguntaRequest(BaseModel):
    pergunta: str


class Fonte(BaseModel):
    fonte: str
    tipo: str
    similaridade: float


class PerguntaResponse(BaseModel):
    resposta: str
    fontes: list[Fonte]
    tentativas: int
    historico: list[str]


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/perguntar", response_model=PerguntaResponse)
def perguntar(request: PerguntaRequest) -> PerguntaResponse:
    # run_grafo e sincrono: a requisicao fica esperando o grafo terminar.
    # Captura ampla de proposito: LLM e embeddings ja tiveram falha
    # transitoria real (instabilidade da API da NVIDIA) - sem isso, vira 500
    # cru sem explicacao. Aqui vira 503 com motivo, e o traceback fica logado.
    try:
        ctx = run_grafo(request.pergunta)
    except Exception:
        logger.exception("Falha ao rodar o grafo para a pergunta: %r", request.pergunta)
        raise HTTPException(
            status_code=503,
            detail=(
                "Nao foi possivel completar a consulta no momento - "
                "provavel instabilidade pontual da API da NVIDIA (LLM ou "
                "embeddings). Tente novamente em alguns instantes."
            ),
        )

    return PerguntaResponse(
        resposta=ctx.resposta_final,
        fontes=[Fonte(**f) for f in ctx.contexto_rag],
        tentativas=ctx.tentativas,
        historico=ctx.historico,
    )
