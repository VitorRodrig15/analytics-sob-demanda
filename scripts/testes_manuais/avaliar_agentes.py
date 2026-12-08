"""Avaliação do sistema multiagente com LLM real.

Os testes do pytest conferem regras, rotas e execução, mas não dizem se a
resposta final está certa. Este script roda cada pergunta do dataset
(docs/avaliacao/dataset.jsonl) algumas vezes pelo grafo completo e confere
a resposta contra valores calculados direto no banco.

Cada item do dataset pode ter:
  intencao    lista de intenções aceitas
  valores     números que precisam aparecer na resposta (aceita 5.962.902,01)
  contem      expressões regulares que precisam aparecer
  nao_contem  expressões regulares que não podem aparecer
  estavel     true = o resultado do banco tem que ser igual em todas as
              execuções (detecta período ou recorte que muda sozinho)

Saídas em docs/avaliacao/execucoes/: um .jsonl com o AgentContext completo
de cada execução e um _resumo.json. O relatorio.md compara com a rodada
anterior.

Uso (dentro do container):
    docker compose exec app python scripts/testes_manuais/avaliar_agentes.py
    docker compose exec app python scripts/testes_manuais/avaliar_agentes.py --repeticoes 3 --so receita_2017
"""
import argparse
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PASTA = ROOT / "docs" / "avaliacao"
DATASET = PASTA / "dataset.jsonl"
EXECUCOES = PASTA / "execucoes"
RELATORIO = PASTA / "relatorio.md"


def normalizar(texto: str) -> str:
    """Deixa números comparáveis: '5.962.902,01' e '5 962 902,01' viram
    '5962902.01'. Também troca espaços especiais por espaço comum."""
    texto = texto.replace(" ", " ").replace(" ", " ")
    # formato americano (5,962,902.01): tira as vírgulas de milhar
    texto = re.sub(r"\b\d{1,3}(?:,\d{3})+\.\d+\b", lambda m: m.group().replace(",", ""), texto)
    texto = re.sub(r"(?<=\d)[. ](?=\d{3}(?!\d))", "", texto)
    return re.sub(r"(?<=\d),(?=\d)", ".", texto)


def numero_presente(valor: float, texto: str) -> bool:
    alvo = f"{valor:.2f}".rstrip("0").rstrip(".") if valor != int(valor) else str(int(valor))
    candidatos = {alvo, f"{valor:.2f}"}
    return any(re.search(rf"(?<![\d.]){re.escape(c)}(?![\d])", texto) for c in candidatos)


def verificar(item: dict, ctx: dict) -> list[str]:
    """Devolve a lista de falhas de uma execução (vazia = correta)."""
    falhas = []
    resposta = normalizar(ctx.get("resposta_final") or "")
    if item.get("intencao") and ctx.get("intencao") not in item["intencao"]:
        falhas.append(f"intencao {ctx.get('intencao')}")
    for valor in item.get("valores", []):
        if not numero_presente(valor, resposta):
            falhas.append(f"faltou o valor {valor}")
    for padrao in item.get("contem", []):
        if not re.search(padrao, resposta, re.IGNORECASE):
            falhas.append(f"faltou /{padrao}/")
    for padrao in item.get("nao_contem", []):
        if re.search(padrao, resposta, re.IGNORECASE):
            falhas.append(f"apareceu /{padrao}/")
    return falhas


def _como_o_gestor_ve(valor):
    """Arredonda números a 2 casas, como o agente de Resposta mostra: 4.16 e
    4.1561... são o mesmo valor para quem lê a resposta."""
    try:
        return f"{float(valor):.2f}" if isinstance(valor, (int, float, str)) and not isinstance(valor, bool) else valor
    except ValueError:
        return valor


def assinatura_resultado(ctx: dict, colunas: set | None = None) -> str:
    """Resultado como o gestor vê: números a 2 casas, sem depender da ordem das
    linhas e, com colunas, só com as colunas presentes em todas as execuções."""
    resultado = ctx.get("resultado_execucao") or {}
    linhas = [
        {k: _como_o_gestor_ve(v) for k, v in linha.items() if colunas is None or k in colunas}
        for linha in resultado.get("linhas") or []
    ]
    return json.dumps(sorted(json.dumps(l, sort_keys=True, default=str) for l in linhas))


def _colunas_comuns(execucoes: list[dict]) -> set:
    conjuntos = [set(linha) for c in execucoes
                 for linha in ((c.get("resultado_execucao") or {}).get("linhas") or [])[:1]]
    return set.intersection(*conjuntos) if conjuntos else set()


def carregar_dataset(so: list[str] | None) -> list[dict]:
    with DATASET.open(encoding="utf-8") as f:
        itens = [json.loads(linha) for linha in f if linha.strip()]
    return [i for i in itens if not so or i["id"] in so]


def rodar(pergunta: str) -> dict:
    from grafo import run_grafo  # import tardio: os testes usam só verificar()

    inicio = time.perf_counter()
    for tentativa in range(3):
        try:
            ctx = asdict(run_grafo(pergunta))
            ctx["duracao_s"] = round(time.perf_counter() - inicio, 1)
            return ctx
        except Exception as exc:  # limite de requisições ou instabilidade da API
            erro = f"{type(exc).__name__}: {exc}"
            time.sleep(10 * (tentativa + 1))
    return {"pergunta": pergunta, "erro_execucao_script": erro,
            "duracao_s": round(time.perf_counter() - inicio, 1)}


def resumir(itens: list[dict], execucoes: dict[str, list[dict]]) -> dict:
    resumo = {}
    for item in itens:
        rodadas = execucoes[item["id"]]
        validas = [c for c in rodadas if "erro_execucao_script" not in c]
        falhas = [verificar(item, c) for c in validas]
        corretas = sum(not f for f in falhas)
        estavel = None
        if item.get("estavel"):
            comuns = _colunas_comuns(validas)
            estavel = len({assinatura_resultado(c, comuns) for c in validas}) <= 1
            if not estavel:
                corretas = 0
        resumo[item["id"]] = {
            "corretas": corretas,
            "validas": len(validas),
            "erros_script": len(rodadas) - len(validas),
            "estavel": estavel,
            "falhas": sorted({f for lista in falhas for f in lista}),
            "tempo_medio_s": round(sum(c["duracao_s"] for c in validas) / len(validas), 1) if validas else None,
        }
    return resumo


def resumo_anterior(atual: Path) -> dict | None:
    anteriores = sorted(p for p in EXECUCOES.glob("*_resumo.json") if p != atual)
    return json.loads(anteriores[-1].read_text(encoding="utf-8")) if anteriores else None


ORDEM_ETAPAS = ["memoria", "orquestrador", "semantico_rag", "gerador_sql", "validador", "execucao_resposta"]


def tempos_por_etapa(execucoes: dict[str, list[dict]]) -> dict[str, tuple[float, int]]:
    """Tempo médio de cada etapa do grafo (ctx.tempos), só nas execuções em
    que ela rodou: {etapa: (media_s, execucoes)}."""
    soma, quantas = {}, {}
    for rodadas in execucoes.values():
        for ctx in rodadas:
            for etapa, segundos in (ctx.get("tempos") or {}).items():
                soma[etapa] = soma.get(etapa, 0) + segundos
                quantas[etapa] = quantas.get(etapa, 0) + 1
    return {e: (round(soma[e] / quantas[e], 2), quantas[e]) for e in soma}


def escrever_relatorio(nome: str, resumo: dict, anterior: dict | None, etapas: dict | None = None) -> str:
    total = sum(r["corretas"] for r in resumo.values())
    validas = sum(r["validas"] for r in resumo.values())
    linhas = [
        "# Avaliação dos agentes", "",
        f"Execução `{nome}`: **{total} de {validas}** respostas corretas.", "",
    ]
    if anterior:
        ant = anterior["resumo"]
        linhas += [f"Comparação com `{anterior['nome']}`: "
                   f"{sum(r['corretas'] for r in ant.values())} de "
                   f"{sum(r['validas'] for r in ant.values())}.", ""]
    linhas += ["| Pergunta | Corretas | Antes | Tempo médio | Falhas |", "|---|---|---|---|---|"]
    for id_, r in resumo.items():
        antes = ""
        if anterior and id_ in anterior["resumo"]:
            a = anterior["resumo"][id_]
            antes = f"{a['corretas']}/{a['validas']}"
        falhas = "; ".join(r["falhas"])
        if r["estavel"] is False:
            falhas = "resultado mudou entre execuções; " + falhas
        if r["erros_script"]:
            falhas += f" ({r['erros_script']} execução(ões) falharam na API)"
        linhas.append(f"| {id_} | {r['corretas']}/{r['validas']} | {antes} | {r['tempo_medio_s']}s | {falhas} |")
    if etapas:
        linhas += ["", "## Tempo médio por etapa", "",
                   "| Etapa | Tempo médio | Execuções em que rodou |", "|---|---|---|"]
        for etapa in sorted(etapas, key=lambda e: ORDEM_ETAPAS.index(e) if e in ORDEM_ETAPAS else 99):
            media, quantas = etapas[etapa]
            linhas.append(f"| {etapa} | {media}s | {quantas} |")
    texto = "\n".join(linhas) + "\n"
    RELATORIO.write_text(texto, encoding="utf-8")
    return texto


def reavaliar(nome: str, itens: list[dict]) -> None:
    """Reconfere uma execução já gravada com as checagens atuais. Serve para
    comparar rodadas de forma justa quando uma checagem do dataset muda."""
    execucoes = {item["id"]: [] for item in itens}
    with (EXECUCOES / f"{nome}.jsonl").open(encoding="utf-8") as f:
        for linha in f:
            ctx = json.loads(linha)
            if ctx["id"] in execucoes:
                execucoes[ctx["id"]].append(ctx)
    resumo = resumir(itens, execucoes)
    caminho = EXECUCOES / f"{nome}_resumo.json"
    caminho.write_text(json.dumps({"nome": nome, "resumo": resumo}, ensure_ascii=False, indent=1), encoding="utf-8")
    anteriores = sorted(p for p in EXECUCOES.glob("*_resumo.json") if p.name < caminho.name)
    anterior = json.loads(anteriores[-1].read_text(encoding="utf-8")) if anteriores else None
    print(escrever_relatorio(nome, resumo, anterior, tempos_por_etapa(execucoes)))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeticoes", type=int, default=3)
    parser.add_argument("--paralelo", type=int, default=2, help="perguntas ao mesmo tempo (limite da API)")
    parser.add_argument("--so", nargs="*", help="ids do dataset a rodar")
    parser.add_argument("--reavaliar", help="nome de uma execução gravada (ex.: 2026-12-02_1856): "
                        "reconfere com o dataset atual, sem chamar a LLM")
    args = parser.parse_args()

    itens = carregar_dataset(args.so)
    if args.reavaliar:
        reavaliar(args.reavaliar, itens)
        return
    nome = datetime.now().strftime("%Y-%m-%d_%H%M")
    EXECUCOES.mkdir(parents=True, exist_ok=True)
    arquivo = EXECUCOES / f"{nome}.jsonl"

    tarefas = [(item, n) for item in itens for n in range(args.repeticoes)]
    execucoes = {item["id"]: [] for item in itens}
    with ThreadPoolExecutor(args.paralelo) as pool, arquivo.open("w", encoding="utf-8") as f:
        for (item, n), ctx in zip(tarefas, pool.map(lambda t: rodar(t[0]["pergunta"]), tarefas)):
            ctx = {"id": item["id"], "repeticao": n + 1, **ctx}
            execucoes[item["id"]].append(ctx)
            f.write(json.dumps(ctx, ensure_ascii=False, default=str) + "\n")
            f.flush()
            falhas = verificar(item, ctx) if "erro_execucao_script" not in ctx else ["erro de API"]
            print(f"{'OK  ' if not falhas else 'ERRO'} {item['id']} #{n + 1} {ctx['duracao_s']}s {'; '.join(falhas)}", flush=True)

    resumo = resumir(itens, execucoes)
    caminho_resumo = EXECUCOES / f"{nome}_resumo.json"
    caminho_resumo.write_text(json.dumps({"nome": nome, "resumo": resumo}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n" + escrever_relatorio(nome, resumo, resumo_anterior(caminho_resumo), tempos_por_etapa(execucoes)))


if __name__ == "__main__":
    main()
