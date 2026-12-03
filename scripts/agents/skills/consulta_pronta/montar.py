"""Skill consulta pronta: pergunta simples usa o SQL de referência do
dicionário com o período da pergunta, sem o Gerador. Regras em SKILL.md."""
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

METRICAS_MD = Path(__file__).resolve().parents[4] / "knowledge" / "metricas.md"
INICIO_REF, FIM_REF = "'2018-01-01'", "'2018-09-01'"

# gatilhos comuns que não estão nos sinônimos do dicionário
GATILHOS_EXTRAS = {
    "Receita": ["receita", "faturamento", "faturamos", "vendemos"],
    "Número de pedidos": ["pedidos"],
    "Clientes únicos": ["clientes unicos"],
}

NEUTRAS = set("""
qual quais foi foram e o a os as de do da dos das em no na nos nas um uma ao
quanto quantos quantas total totais valor nosso nossa nossos tivemos tiveram teve
temos houve ha estavam estava sao era me diga informe entregues compraram clientes
""".split())

PERIODO = set("""
ultimo ultimos ultima mes meses trimestre semestre ano anos passado este deste neste
nesse desse atual 2016 2017 2018 12 3 6 tres seis janeiro fevereiro marco abril maio
junho julho agosto setembro outubro novembro dezembro
""".split())


def _palavras(texto: str) -> set[str]:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return set(re.findall(r"[a-z0-9]+", texto))


@lru_cache(maxsize=1)
def _metricas() -> dict[str, dict]:
    """{nome: {"gatilhos": [conjuntos de palavras], "sql": str | None}} lido do
    dicionário. sql é None quando a métrica não serve para consulta pronta."""
    texto = METRICAS_MD.read_text(encoding="utf-8")
    metricas = {}
    for secao in re.split(r"^## ", texto, flags=re.MULTILINE)[1:]:
        nome = secao.split("\n", 1)[0].strip()
        sinonimos = re.search(r"\*\*Sinônimos:\*\*\s*(.+)", secao)
        termos = [nome] + (sinonimos.group(1).split(",") if sinonimos else []) + GATILHOS_EXTRAS.get(nome, [])
        gatilhos = [p - NEUTRAS for p in (_palavras(re.sub(r"\(.*?\)", "", t)) for t in termos)]
        blocos = re.findall(r"```sql\n(.*?)```", secao, re.DOTALL)
        sql = blocos[0].strip().rstrip(";") if blocos else None
        if sql and not (sql.count(INICIO_REF) == 1 and sql.count(FIM_REF) == 1
                        and "group by" not in sql.lower()):
            sql = None
        metricas[nome] = {"gatilhos": [g for g in gatilhos if g], "sql": sql}
    return metricas


def reconhecer_metrica(pergunta: str) -> str | None:
    """A métrica da pergunta, se for exatamente uma e não sobrar nenhuma
    palavra que indique outro filtro."""
    palavras = _palavras(pergunta)
    melhores, maior = [], 0
    for nome, dados in _metricas().items():
        for gatilho in dados["gatilhos"]:
            if gatilho <= palavras:
                if len(gatilho) > maior:
                    melhores, maior = [(nome, gatilho)], len(gatilho)
                elif len(gatilho) == maior:
                    melhores.append((nome, gatilho))
    if len({nome for nome, _ in melhores}) != 1:
        return None
    nome, gatilho = melhores[0]
    if palavras - gatilho - NEUTRAS - PERIODO:
        return None
    return nome


def montar_consulta(ctx) -> dict | None:
    """{"metrica", "sql"} quando a pergunta é o caso simples; None caso
    contrário (o Gerador de SQL assume)."""
    if ctx.intencao not in ("dado", "ambas") or ctx.impedimento:
        return None
    if not ctx.periodo or not ctx.recorte or ctx.recorte["tipo"] != "total":
        return None
    nome = reconhecer_metrica(ctx.pergunta)
    sql = _metricas()[nome]["sql"] if nome else None
    if not sql:
        return None
    sql = sql.replace(INICIO_REF, f"'{ctx.periodo['inicio']}'").replace(FIM_REF, f"'{ctx.periodo['fim']}'")
    return {"metrica": nome, "sql": sql}
