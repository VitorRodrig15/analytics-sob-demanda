"""Skill resposta simples: resultado de um único número vira frase montada
pelo código, sem LLM. Regras em SKILL.md, na mesma pasta."""
import re
from decimal import Decimal

ROTULOS = {
    "receita": "Receita",
    "ticket_medio": "Ticket médio",
    "pedidos": "Pedidos",
    "pedidos_entregues": "Pedidos entregues",
    "clientes_unicos": "Clientes únicos",
    "vendedores_ativos": "Vendedores ativos",
    "nota_media": "Nota média de avaliação",
    "taxa_cancelamento": "Taxa de cancelamento",
    "frete_sobre_receita": "Frete sobre a receita",
}
EM_REAIS = re.compile(r"receita|ticket|faturamento|frete_total|frete_medio|valor")


def _rotulo(coluna: str) -> str:
    base = re.sub(r"(_pct|_percentual|_\d{4})+$", "", coluna.lower())
    return ROTULOS.get(base) or base.replace("_", " ").capitalize()


def montar_resposta_simples(ctx) -> str | None:
    """Devolve a resposta pronta, ou None quando o caso precisa da LLM."""
    from execucao_resposta import formatar_valor  # evita import circular

    resultado = ctx.resultado_execucao or {}
    linhas = resultado.get("linhas") or []
    if ctx.intencao != "dado" or len(linhas) != 1 or len(linhas[0]) != 1:
        return None
    coluna, valor = next(iter(linhas[0].items()))
    if isinstance(valor, bool) or not isinstance(valor, (int, float, Decimal)):
        return None

    texto = formatar_valor(valor)
    if coluna.lower().endswith("_pct"):
        texto += "%"
    elif EM_REAIS.search(coluna.lower()):
        texto = "R$ " + texto

    partes = [f"{_rotulo(coluna)}: {texto}."]
    if ctx.periodo:
        partes.append(
            f"Período considerado: {ctx.periodo['descricao']}, de "
            f"{ctx.periodo['inicio']} a {ctx.periodo['fim_inclusivo']}."
        )
        if ctx.periodo.get("aviso"):
            partes.append(f"Atenção: {ctx.periodo['aviso']}.")
    if getattr(ctx, "comparacao", None):
        partes.append(f"Períodos comparados: {ctx.comparacao['descricao']}.")
    # só a fonte principal (a mais parecida com a pergunta): os outros trechos
    # do RAG vêm junto, mas não foram usados no número
    fontes = [c.get("fonte") for c in ctx.contexto_rag if c.get("tipo") != "sql_example"]
    if fontes:
        partes.append(f"Fonte: {fontes[0]}.")
    return "\n".join(partes)
