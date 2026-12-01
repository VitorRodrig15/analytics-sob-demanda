"""Frontend do chat, feito com Chainlit.

Não chama o grafo diretamente - consome a API FastAPI (scripts/interface/api.py)
via HTTP, igual qualquer outro cliente (curl, Postman, etc). Mantém
frontend e backend desacoplados.

Uso (dentro do container, com a API ja rodando na porta 8000):
    docker compose exec app chainlit run chainlit_app.py --host 0.0.0.0 --port 8001 -w --app-dir scripts

Depois, acessar http://localhost:8001
"""
import os

import httpx

import chainlit as cl

API_URL = os.getenv("API_URL", "http://localhost:8000")

# generoso: /perguntar e sincrono e pode esperar o grafo rodar ate
# MAX_TENTATIVAS=3 voltas do loop de correcao
TIMEOUT_SEGUNDOS = 120.0


@cl.on_message
async def ao_receber_mensagem(mensagem: cl.Message) -> None:
    resposta_msg = cl.Message(content="")
    await resposta_msg.send()

    resposta_msg.content = "_Consultando o sistema multiagente..._"
    await resposta_msg.update()

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SEGUNDOS) as client:
            r = await client.post(
                f"{API_URL}/perguntar", json={"pergunta": mensagem.content}
            )
            r.raise_for_status()
            dados = r.json()
    except httpx.TimeoutException:
        resposta_msg.content = (
            "A API demorou demais para responder (timeout). "
            "Tente novamente - pode ter sido uma instabilidade pontual "
            "do modelo de embeddings."
        )
        await resposta_msg.update()
        return
    except httpx.HTTPStatusError as exc:
        # a API devolve {"detail": "..."} com um motivo legivel quando o grafo falha
        try:
            detalhe = exc.response.json().get("detail")
        except Exception:
            detalhe = None
        resposta_msg.content = detalhe or (
            f"A API respondeu com erro ({exc.response.status_code}) "
            "ao processar a pergunta."
        )
        await resposta_msg.update()
        return
    except httpx.HTTPError as exc:
        resposta_msg.content = f"Não foi possível conectar à API ({API_URL}): {exc}"
        await resposta_msg.update()
        return

    # a resposta ja vem formatada em Markdown; o Chainlit renderiza nativamente
    resposta_msg.content = dados["resposta"]

    if dados.get("fontes"):
        elementos = [
            cl.Text(
                name=f"Fonte {i + 1}: {f['fonte']}",
                content=f"Tipo: {f['tipo']}\nSimilaridade: {f['similaridade']}",
                display="inline",
            )
            for i, f in enumerate(dados["fontes"])
        ]
        resposta_msg.elements = elementos

    await resposta_msg.update()
