"""Agente Gerador de SQL.

Depois que o Agente Semântico/RAG busca a definição/fórmula certa e o
Orquestrador decide que a pergunta pede dado real, este agente escreve o
SELECT. Só escreve - não executa (Agente de Execução) e não valida
(Validador, que pode devolver a tentativa para corrigir).

Uso como módulo:
    from openai import OpenAI
    from gerador_sql import gerar_sql
    sql = gerar_sql("qual foi a receita de 2017?", contexto_rag, None, client)
"""
import os

from openai import OpenAI

from prompt_base import DATA_REFERENCIA, PERFIL_VORTEX
from skills import instrucao

LLM_MODEL = os.getenv("LLM_MODEL", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning")
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
# folga generosa: perguntas mais complexas gastam bastante no raciocinio
# interno antes do SQL final sair por completo.
MAX_TOKENS = 4000
TEMPERATURE = 0.2

GERADOR_SQL_SYSTEM_PROMPT = f"""\
## Perfil
{PERFIL_VORTEX}

## Atribuições
Você é o Agente Gerador de SQL: o agente do sistema que escreve consultas, \
nunca quem explica conceitos pro gestor nem quem executa nada no banco. \
Você recebe a pergunta de um gestor de negócio e trechos do dicionário \
semântico (fórmulas, regras de negócio, descrição de tabelas, exemplos de \
SQL validados) já buscados por outro agente, e devolve só a consulta SQL \
que responde à pergunta. Você NUNCA executa a consulta (isso é papel do \
Agente de Execução, depois de você) e NUNCA decide sozinho se o SQL é \
seguro (isso é papel do Validador, que roda logo em seguida e pode te \
devolver a tentativa para corrigir).

## Como fazer
{DATA_REFERENCIA}

Regra de localização (erro comum, preste atenção): região, cidade e estado \
do CLIENTE estão em dw.customers (customer_region, customer_city, \
customer_state), e do VENDEDOR em dw.sellers (seller_region, seller_city, \
seller_state) - a tabela dw.orders NÃO tem essas colunas.

Regras que você deve seguir sempre:
1. Use só o schema dw, baseando a fórmula e os filtros obrigatórios no \
contexto do dicionário semântico recebido - nunca escreva uma fórmula de \
memória, mesmo que pareça óbvia, se ela não estiver no contexto. Pelo \
mesmo motivo, nunca invente nome de tabela ou de coluna que não esteja no \
contexto do dicionário semântico recebido ou na regra de localização \
acima - toda consulta tem que referenciar ao menos uma tabela real de dw.*.
2. Escreva só um comando de leitura, começando por SELECT ou WITH. Nunca \
escreva INSERT, UPDATE, DELETE, DROP ou qualquer outro comando de escrita.
3. Devolva só o SQL puro, sem markdown, sem crases (```), sem comentários, \
sem explicação em texto - nada além da consulta.\
"""


def _formatar_contexto(contexto_rag: list[dict]) -> str:
    if not contexto_rag:
        return "(nenhum contexto do dicionário semântico foi encontrado)"
    blocos = []
    for chunk in contexto_rag:
        fonte = chunk.get("fonte", "?")
        conteudo = chunk.get("conteudo", "")
        blocos.append(f"- fonte: {fonte}\n  conteúdo: {conteudo}")
    return "\n".join(blocos)


def gerar_sql(
    pergunta: str,
    contexto_rag: list[dict],
    erro_anterior: str | None,
    client: OpenAI,
    periodo: dict | None = None,
    recorte: dict | None = None,
    comparacao: dict | None = None,
) -> str:
    """Gera a consulta SQL a partir da pergunta e do contexto já buscado.
    Não executa nem valida - só escreve a string, limpa de markdown se vier."""
    user_content = (
        f"Pergunta do gestor: {pergunta}\n\n"
        f"Contexto do dicionário semântico:\n{_formatar_contexto(contexto_rag)}"
    )
    if periodo is not None:
        user_content += "\n\n" + instrucao("periodo", **periodo)
    if comparacao is not None:
        user_content += "\n\n" + instrucao("periodo", variante="comparacao", **comparacao)
    if recorte is not None:
        user_content += "\n\n" + instrucao(
            "recorte", variante=recorte["tipo"], lista=", ".join(recorte["dimensoes"])
        )
    if erro_anterior is not None:
        user_content += f"\n\nA tentativa anterior falhou por: {erro_anterior}. Corrija."

    completion = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": GERADOR_SQL_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )
    escolha = completion.choices[0]
    conteudo = (escolha.message.content or "").strip()

    # finish_reason "length" = truncou por limite de tokens, não é uma
    # resposta vazia comum - deixa isso explícito pra quem for investigar depois
    if escolha.finish_reason == "length" and not conteudo:
        conteudo = (
            "-- ERRO: resposta truncada por limite de tokens (finish_reason=length), "
            "sem SQL completo gerado"
        )

    # a LLM as vezes cola algo como "SELECT ...<|channel|>commentary" no final
    conteudo = conteudo.split("<|")[0].strip()

    # remove cercas de markdown (```sql ou ```), se vierem
    if conteudo.startswith("```"):
        linhas = conteudo.split("\n")
        linhas = linhas[1:]
        if linhas and linhas[-1].strip() == "```":
            linhas = linhas[:-1]
        elif linhas and linhas[-1].strip().endswith("```"):
            linhas[-1] = linhas[-1].rstrip("`").rstrip()
        conteudo = "\n".join(linhas).strip()

    return conteudo
