"""Skill métrica indisponível: reconhece métricas que não dá para calcular.
Regras em SKILL.md, na mesma pasta. Função pura, sem LLM e sem banco.
"""
import re
import unicodedata

ALTERNATIVAS = "receita, ticket médio ou percentual do frete sobre a receita"

# (padrão na pergunta normalizada, pedido, motivo)
METRICAS = [
    (r"\bmargem\b|\blucro\b|\blucratividade\b|\brentabilidade\b", "margem / lucro",
     "o dataset não tem custo dos produtos, comissões nem despesas"),
    (r"\bcmv\b|custo d[oa]s? produtos?|\bdespesas?\b|\bcomiss(ao|oes)\b", "custo",
     "o dataset não tem custos"),
    (r"\broi\b|\bcac\b|\bmarketing\b|\bcampanhas?\b", "ROI / CAC / marketing",
     "o dataset não tem dados de investimento em marketing"),
    (r"\bestoques?\b", "estoque", "o dataset não tem dados de estoque"),
    (r"\bmetas?\b", "metas", "o dataset não tem metas cadastradas"),
]


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return texto.lower()


def resolver_metrica(pergunta: str) -> dict | None:
    """Devolve {skill, pedido, motivo, alternativas} quando a pergunta pede uma
    métrica indisponível; None caso contrário."""
    texto = _normalizar(pergunta)
    for padrao, pedido, motivo in METRICAS:
        if re.search(padrao, texto):
            return {"skill": "metrica_indisponivel", "pedido": pedido, "motivo": motivo,
                    "alternativas": ALTERNATIVAS}
    return None
