"""Teste de conexão com a LLM via NVIDIA NIM.

Confirma que a chave da NVIDIA funciona pra chat, não só pra embeddings.

Nota histórica: o modelo original (GPT-OSS-20B) foi descontinuado pela
NVIDIA em 18/11/2026 e levava ~130-180s por chamada (fila/limite do tier
gratuito, não era o código). O modelo atual
(nvidia/nemotron-3-nano-omni-30b-a3b-reasoning) resolveu isso: poucos
segundos por chamada, mesmo canal de raciocínio separado
(reasoning_content). Ver addendum em docs/entregas/E5/README.md.

Uso (dentro do container):  docker compose exec app python scripts/legado/test_llm.py
"""
import os
import time

from openai import OpenAI

LLM_MODEL = os.getenv("LLM_MODEL", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning")
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")

PERGUNTAS_TESTE = [
    "Responda em uma frase: o que é um marketplace de e-commerce?",
    "Qual é a capital do Brasil?",
]


def main() -> None:
    client = OpenAI(base_url=NVIDIA_BASE_URL, api_key=os.environ["NVIDIA_API_KEY"])

    print(f"Modelo: {LLM_MODEL}")
    print(f"Endpoint: {NVIDIA_BASE_URL}\n")

    for pergunta in PERGUNTAS_TESTE:
        start = time.perf_counter()
        completion = client.chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "user", "content": pergunta}],
            temperature=0.2,
            max_tokens=500,  # folga para o reasoning + a resposta
        )
        elapsed = time.perf_counter() - start

        message = completion.choices[0].message
        reasoning = getattr(message, "reasoning_content", None)

        print(f"Pergunta: {pergunta}")
        if reasoning:
            print(f"  [raciocinio interno, {len(reasoning)} caracteres - nao mostrado ao usuario]")
        print(f"  Resposta: {message.content.strip()}")
        print(f"  Tempo: {elapsed:.1f}s | tokens: {completion.usage.total_tokens}\n")

    print("Conexao com a LLM confirmada.")


if __name__ == "__main__":
    main()
