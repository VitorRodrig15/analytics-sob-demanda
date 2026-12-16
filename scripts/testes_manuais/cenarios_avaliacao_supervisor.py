"""Cenários da avaliação de 16/12/2026 que falhavam, rodados com a LLM real.

Uso (dentro do container):
    python scripts/testes_manuais/cenarios_avaliacao_supervisor.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agents"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from grafo import run_grafo  # noqa: E402

PERGUNTAS = [
    "Qual a receita por categoria em 2018 e o total?",
    "Quanto a receita cresceu de 2017 para 2018?",
]

for pergunta in PERGUNTAS:
    inicio = time.time()
    ctx = run_grafo(pergunta)
    r = ctx.resultado_execucao or {}
    print("=" * 80)
    print(pergunta, f"({time.time() - inicio:.0f} s, tentativas {ctx.tentativas})")
    print("linhas:", r.get("total_linhas"), "| truncado:", r.get("truncado"), "| somas:", r.get("somas"))
    print("comparacao:", bool(ctx.comparacao))
    print("SQL:", (ctx.sql_gerado or "")[:900])
    print("--- resposta ---")
    print(ctx.resposta_final)
