"""Frontend do chat, feito com Chainlit.

Não chama o grafo diretamente - consome a API FastAPI (scripts/interface/api.py)
via HTTP, igual qualquer outro cliente (curl, Postman, etc). Mantém
frontend e backend desacoplados.

Uso (dentro do container, com a API ja rodando na porta 8000):
    docker compose exec app chainlit run chainlit_app.py --host 0.0.0.0 --port 8001 -w --app-dir scripts

Depois, acessar http://localhost:8001

Memória de conversa: ao abrir o chat, cria uma conversa na API (POST
/conversas) e manda o conversa_id em cada pergunta, para o sistema entender
continuações como "E no Sudeste?". Comandos no chat:
    /nova     começa outra conversa (a anterior continua salva)
    /limpar   apaga a conversa atual e começa outra
"""
import os
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx

import chainlit as cl

API_URL = os.getenv("API_URL", "http://localhost:8000")

# generoso: /perguntar e sincrono e pode esperar o grafo rodar ate
# MAX_TENTATIVAS=3 voltas do loop de correcao
TIMEOUT_SEGUNDOS = 120.0

BOAS_VINDAS = (
    "Olá, {saudacao}! Sou o Assistente de Dados da Vortex Marketplace e estou aqui para "
    "ajudar você a consultar indicadores e informações do negócio. Como posso ajudar?\n\n"
    "Para começar uma nova conversa, use `/nova`. Para apagar esta conversa, use `/limpar`."
)


def _saudacao() -> str:
    """Bom dia, boa tarde ou boa noite pelo horário de Brasília (o container roda em UTC)."""
    hora = datetime.now(ZoneInfo("America/Sao_Paulo")).hour
    if 5 <= hora < 12:
        return "bom dia"
    return "boa tarde" if 12 <= hora < 18 else "boa noite"


async def _nova_conversa() -> str | None:
    """Cria uma conversa na API e guarda o id na sessão do chat. Se a API
    não conseguir, o chat segue sem memória (cada pergunta sozinha)."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            r = await client.post(f"{API_URL}/conversas")
            r.raise_for_status()
            conversa_id = r.json()["id"]
    except httpx.HTTPError:
        conversa_id = None
    cl.user_session.set("conversa_id", conversa_id)
    return conversa_id


async def _apagar_conversa(conversa_id: str | None) -> None:
    if not conversa_id:
        return
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            await client.delete(f"{API_URL}/conversas/{conversa_id}")
    except httpx.HTTPError:
        pass


async def _comando(texto: str) -> bool:
    """Trata /nova e /limpar. True se a mensagem era um comando."""
    comando = texto.strip().lower()
    if comando not in ("/nova", "/limpar"):
        return False
    if comando == "/limpar":
        await _apagar_conversa(cl.user_session.get("conversa_id"))
        aviso = "Conversa apagada. Comecei uma nova: pode perguntar."
    else:
        aviso = "Comecei uma nova conversa: as perguntas anteriores não entram mais no contexto."
    if await _nova_conversa() is None:
        aviso += " (Não consegui salvar a conversa: cada pergunta vai ser tratada sozinha.)"
    await cl.Message(content=aviso).send()
    return True


@cl.on_chat_start
async def ao_abrir_chat() -> None:
    # roda ao abrir a página e também no botão de nova conversa do Chainlit
    # (o lápis no canto de cima): os dois começam uma conversa nova, e a
    # anterior continua salva na API, como no /nova
    if await _nova_conversa() is None:
        await cl.Message(content="Não consegui criar a conversa na API: cada pergunta vai ser "
                                 "tratada sozinha, sem memória.").send()
    else:
        await cl.Message(content=BOAS_VINDAS.format(saudacao=_saudacao())).send()


@cl.on_message
async def ao_receber_mensagem(mensagem: cl.Message) -> None:
    if await _comando(mensagem.content):
        return

    resposta_msg = cl.Message(content="")
    await resposta_msg.send()

    resposta_msg.content = "_Consultando o sistema multiagente..._"
    await resposta_msg.update()

    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SEGUNDOS) as client:
            corpo = {"pergunta": mensagem.content, "conversa_id": cl.user_session.get("conversa_id")}
            r = await client.post(f"{API_URL}/perguntar", json=corpo)
            if r.status_code == 404 and corpo["conversa_id"]:
                # a conversa foi apagada por fora (outra aba, API): começa outra
                corpo["conversa_id"] = await _nova_conversa()
                r = await client.post(f"{API_URL}/perguntar", json=corpo)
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
    # mostra como a continuação foi entendida, para o gestor conferir
    interpretada = dados.get("pergunta_interpretada")
    if interpretada and interpretada.strip() != mensagem.content.strip():
        resposta_msg.content = f"_Entendi como: {interpretada}_\n\n{dados['resposta']}"

    if dados.get("fontes"):
        # "side" deixa a fonte so como um link pequeno, que abre o detalhe
        # num painel lateral - "inline" renderizava o card inteiro dentro da
        # mensagem, maior que a propria resposta do multiagente
        elementos = [
            cl.Text(
                name=f"Fonte {i + 1}: {f['fonte']}",
                content=f"Tipo: {f['tipo']}\nSimilaridade: {f['similaridade']}",
                display="side",
            )
            for i, f in enumerate(dados["fontes"])
        ]
        resposta_msg.elements = elementos

    await resposta_msg.update()
