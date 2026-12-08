"""API REST que expõe o sistema multiagente.

/perguntar chama o grafo (run_grafo, de grafo.py) e devolve a resposta,
as fontes citadas e o histórico passo a passo dos agentes.

Memória de conversa: com conversa_id, /perguntar carrega os últimos turnos
da conversa (schema chat, conversas.py), passa para o grafo e grava o turno
novo. Sem conversa_id, cada pergunta é independente (como antes).
  POST   /conversas        cria uma conversa e devolve o id
  GET    /conversas        lista as conversas
  GET    /conversas/{id}   mostra a conversa com as mensagens
  DELETE /conversas/{id}   apaga a conversa e as mensagens

Uso (dentro do container):
    docker compose exec app uvicorn api:app --host 0.0.0.0 --port 8000 --app-dir scripts

Depois, com o container rodando, acessar http://localhost:8000/docs
"""
import logging
from datetime import datetime

from pydantic import BaseModel

from fastapi import FastAPI, HTTPException

import conversas
from grafo import run_grafo

# turnos anteriores que o grafo recebe: o suficiente para "E no Sudeste?" e
# "E em 2018?" encadeados, sem encher o prompt da LLM com a conversa toda
TURNOS_DE_CONTEXTO = 3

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
    conversa_id: str | None = None


class Fonte(BaseModel):
    fonte: str
    tipo: str
    similaridade: float


class PerguntaResponse(BaseModel):
    resposta: str
    fontes: list[Fonte]
    tentativas: int
    historico: list[str]
    pergunta_interpretada: str
    conversa_id: str | None = None


class Mensagem(BaseModel):
    pergunta: str
    pergunta_interpretada: str
    resposta: str | None
    intencao: str | None
    criada_em: datetime


class Conversa(BaseModel):
    id: str
    titulo: str | None
    criada_em: datetime
    atualizada_em: datetime
    mensagens: int | list[Mensagem] = 0


ERRO_BANCO = "Nao foi possivel acessar o historico de conversas agora. Tente novamente em instantes."


def _armazenamento(funcao, *args):
    """Chama conversas.py; falha de banco vira 503 sem expor host e senha."""
    try:
        return funcao(*args)
    except Exception:
        logger.exception("Falha no schema chat (%s)", funcao.__name__)
        raise HTTPException(status_code=503, detail=ERRO_BANCO)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/conversas", response_model=Conversa, status_code=201)
def criar_conversa() -> Conversa:
    return Conversa(**_armazenamento(conversas.criar_conversa))


@app.get("/conversas", response_model=list[Conversa])
def listar_conversas() -> list[Conversa]:
    return [Conversa(**c) for c in _armazenamento(conversas.listar_conversas)]


@app.get("/conversas/{conversa_id}", response_model=Conversa)
def obter_conversa(conversa_id: str) -> Conversa:
    conversa = _armazenamento(conversas.obter_conversa, conversa_id)
    if conversa is None:
        raise HTTPException(status_code=404, detail="Conversa nao encontrada")
    return Conversa(**conversa)


@app.delete("/conversas/{conversa_id}", status_code=204)
def apagar_conversa(conversa_id: str) -> None:
    if not _armazenamento(conversas.apagar_conversa, conversa_id):
        raise HTTPException(status_code=404, detail="Conversa nao encontrada")


@app.post("/perguntar", response_model=PerguntaResponse)
def perguntar(request: PerguntaRequest) -> PerguntaResponse:
    historico_conversa = None
    if request.conversa_id is not None:
        if _armazenamento(conversas.obter_conversa, request.conversa_id) is None:
            raise HTTPException(status_code=404, detail="Conversa nao encontrada")
        historico_conversa = _armazenamento(
            conversas.ultimas_mensagens, request.conversa_id, TURNOS_DE_CONTEXTO)

    # run_grafo e sincrono: a requisicao fica esperando o grafo terminar.
    # Captura ampla de proposito: LLM e embeddings ja tiveram falha
    # transitoria real (instabilidade da API da NVIDIA) - sem isso, vira 500
    # cru sem explicacao. Aqui vira 503 com motivo, e o traceback fica logado.
    try:
        ctx = run_grafo(request.pergunta, conversa=historico_conversa)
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

    if request.conversa_id is not None:
        _armazenamento(conversas.salvar_mensagem, request.conversa_id, request.pergunta,
                       ctx.pergunta, ctx.resposta_final, ctx.intencao)

    return PerguntaResponse(
        resposta=ctx.resposta_final,
        fontes=[Fonte(**f) for f in ctx.contexto_rag],
        tentativas=ctx.tentativas,
        historico=ctx.historico,
        pergunta_interpretada=ctx.pergunta,
        conversa_id=request.conversa_id,
    )
