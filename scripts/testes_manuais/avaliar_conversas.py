"""Avaliação da memória de conversa com LLM real.

O avaliar_agentes.py confere perguntas soltas. Este script confere conversas:
cada item de docs/avaliacao/conversas.jsonl tem uma lista de turnos, e só o
último turno é conferido (os anteriores servem de contexto). Exemplo:

    "Qual foi a receita de 2017?"  ->  "E no Sudeste?"

A resposta do segundo turno precisa trazer a receita de 2017 no Sudeste.

Modos:
  padrão         passa a conversa inteira para o grafo, turno a turno, como a
                 API faz quando recebe um conversa_id
  --sem-memoria  manda só o último turno, sem contexto (linha de base: é o que
                 o sistema fazia antes da memória)

As checagens (intencao, valores, contem, nao_contem) são as mesmas do
avaliar_agentes.py. Saídas em docs/avaliacao/execucoes/conversas_*.jsonl e o
relatório em docs/avaliacao/relatorio_conversas.md.

Uso (dentro do container):
    docker compose exec app python scripts/testes_manuais/avaliar_conversas.py --sem-memoria
    docker compose exec app python scripts/testes_manuais/avaliar_conversas.py
"""
import argparse
import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime

from avaliar_agentes import EXECUCOES, PASTA, verificar

# --dataset analistas troca os dois: analistas.jsonl e relatorio_analistas.md
DATASET = PASTA / "conversas.jsonl"
RELATORIO = PASTA / "relatorio_conversas.md"


def carregar(so: list[str] | None) -> list[dict]:
    with DATASET.open(encoding="utf-8") as f:
        itens = [json.loads(linha) for linha in f if linha.strip()]
    return [i for i in itens if not so or i["id"] in so]


def _turno(pergunta: str, conversa: list[dict] | None) -> dict:
    from grafo import run_grafo  # import tardio: os testes usam só as funções puras

    for tentativa in range(3):
        try:
            if conversa is None:
                return asdict(run_grafo(pergunta))
            return asdict(run_grafo(pergunta, conversa=conversa))
        except Exception as exc:  # limite de requisições ou instabilidade da API
            erro = f"{type(exc).__name__}: {exc}"
            time.sleep(10 * (tentativa + 1))
    return {"pergunta": pergunta, "erro_execucao_script": erro}


def rodar_conversa(item: dict, com_memoria: bool) -> dict:
    """Roda a conversa e devolve o contexto do último turno."""
    inicio = time.perf_counter()
    turnos = item["turnos"]
    if not com_memoria:
        ctx = _turno(turnos[-1], None)
    else:
        conversa: list[dict] = []
        for pergunta in turnos:
            ctx = _turno(pergunta, conversa)
            if "erro_execucao_script" in ctx:
                break
            conversa.append({
                "pergunta": pergunta,
                "pergunta_interpretada": ctx.get("pergunta") or pergunta,
                "resposta": ctx.get("resposta_final") or "",
                "intencao": ctx.get("intencao"),
            })
    ctx["duracao_s"] = round(time.perf_counter() - inicio, 1)
    return ctx


def escrever_relatorio(nome: str, modo: str, resumo: dict) -> str:
    total = sum(r["corretas"] for r in resumo.values())
    validas = sum(r["validas"] for r in resumo.values())
    linhas = [
        f"## {modo} (`{nome}`)", "",
        f"**{total} de {validas}** respostas corretas no último turno.", "",
        "| Conversa | Corretas | Como o último turno foi entendido | Falhas |",
        "|---|---|---|---|",
    ]
    for id_, r in resumo.items():
        entendida = " / ".join(sorted(set(r["entendidas"])))
        linhas.append(f"| {id_} | {r['corretas']}/{r['validas']} | {entendida} | {'; '.join(r['falhas'])} |")
    secao = "\n".join(linhas) + "\n"

    # o relatório guarda a última rodada de cada modo, lado a lado
    secoes = {}
    if RELATORIO.exists():
        partes = RELATORIO.read_text(encoding="utf-8").split("\n## ")[1:]
        secoes = {p.split(" (", 1)[0]: "## " + p.rstrip() + "\n" for p in partes}
    secoes[modo] = secao
    ordem = ["Sem memória", "Com memória"]
    texto = "# Avaliação da memória de conversa\n\n" + "\n".join(
        secoes[m] for m in ordem if m in secoes)
    RELATORIO.write_text(texto, encoding="utf-8")
    return secao


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sem-memoria", action="store_true", help="linha de base: só o último turno")
    parser.add_argument("--repeticoes", type=int, default=3)
    parser.add_argument("--paralelo", type=int, default=2)
    parser.add_argument("--so", nargs="*")
    parser.add_argument("--dataset", default="conversas", help="nome do .jsonl em docs/avaliacao")
    args = parser.parse_args()

    global DATASET, RELATORIO
    DATASET = PASTA / f"{args.dataset}.jsonl"
    RELATORIO = PASTA / f"relatorio_{args.dataset}.md"

    itens = carregar(args.so)
    com_memoria = not args.sem_memoria
    modo = "Com memória" if com_memoria else "Sem memória"
    nome = f"{args.dataset}_" + ("memoria_" if com_memoria else "base_") + datetime.now().strftime("%Y-%m-%d_%H%M")
    EXECUCOES.mkdir(parents=True, exist_ok=True)

    tarefas = [(item, n) for item in itens for n in range(args.repeticoes)]
    resumo = {item["id"]: {"corretas": 0, "validas": 0, "falhas": set(), "entendidas": []} for item in itens}
    with ThreadPoolExecutor(args.paralelo) as pool, (EXECUCOES / f"{nome}.jsonl").open("w", encoding="utf-8") as f:
        for (item, n), ctx in zip(tarefas, pool.map(lambda t: rodar_conversa(t[0], com_memoria), tarefas)):
            ctx = {"id": item["id"], "repeticao": n + 1, **ctx}
            f.write(json.dumps(ctx, ensure_ascii=False, default=str) + "\n")
            f.flush()
            r = resumo[item["id"]]
            if "erro_execucao_script" in ctx:
                falhas = ["erro de API"]
            else:
                falhas = verificar(item, ctx)
                r["validas"] += 1
                r["corretas"] += not falhas
                r["falhas"].update(falhas)
                r["entendidas"].append(ctx.get("pergunta") or "")
            print(f"{'OK  ' if not falhas else 'ERRO'} {item['id']} #{n + 1} {ctx['duracao_s']}s "
                  f"[{ctx.get('pergunta')}] {'; '.join(falhas)}", flush=True)

    for r in resumo.values():
        r["falhas"] = sorted(r["falhas"])
    print("\n" + escrever_relatorio(nome, modo, resumo))


if __name__ == "__main__":
    main()
