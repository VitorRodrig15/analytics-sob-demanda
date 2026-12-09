"""Skill total vs grupo: lê na pergunta se ela pede um total ou um recorte.

As regras estão documentadas em SKILL.md, na mesma pasta. Função pura, sem
LLM e sem banco.
"""
import re
import unicodedata

# (padrão na pergunta normalizada, nome da dimensão), na ordem em que
# aparecem na resposta
DIMENSOES = [
    # "todos os/todas as <dimensão>" também é recorte: "receita de todos os
    # meses de 2017" virava um total só (visto em 09/12/2026)
    (r"por regiao|cada regiao|por regioes|todas as regioes", "região"),
    (r"por estado|cada estado|por uf\b|todos os estados", "estado"),
    (r"por cidade|cada cidade|todas as cidades", "cidade"),
    (r"por categoria|cada categoria|todas as categorias", "categoria"),
    (r"(forma|tipo|meio)s? de pagamento", "forma de pagamento"),
    (r"por vendedor|cada vendedor|todos os vendedores", "vendedor"),
    # "meses" sozinho não basta: "últimos 3 meses" é período, não recorte
    # "jan a dez" lista os meses um a um; "de jan a ago" sem o "dez" é só período
    (r"por mes|mensal|mes a mes|ao longo dos meses|cada mes|cada um dos meses|todos os meses|evolu|"
     r"\bjan(eiro)? a dez(embro)?\b",
     "mês"),
    (r"por trimestre|trimestral|ao longo dos trimestres|cada trimestre|todos os trimestres", "trimestre"),
    (r"por ano\b|ano a ano|anual|cada ano|todos os anos", "ano"),
]

# Ranking ou comparação: a skill não interfere.
NAO_DECIDE = (r"\bquais\b|\bquem\b|\btop\b|\bmaior(es)?\b|\bmenor(es)?\b|"
              r"\bmais\b|\bmenos\b|compar|em relacao|versus|\bvs\b")
# "liste" só deixa de decidir quando não diz por quê: "liste a receita de cada
# mês" é recorte por mês; "liste os vendedores" não é total nem recorte
# conhecido. Antes, "liste a receita de jan a dez de 2017 e some tudo" saía
# como total (09/12/2026).
LISTA = r"\blist[ae]r?\b"


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return texto.lower()


def resolver_recorte(pergunta: str) -> dict | None:
    """Devolve {"tipo": "total" | "grupo", "dimensoes": [...]} ou None
    quando a pergunta é um ranking, uma lista ou uma comparação."""
    texto = _normalizar(pergunta)
    dimensoes = [nome for padrao, nome in DIMENSOES if re.search(padrao, texto)]
    # "evolução" sem outra pista de tempo é por mês; com trimestre ou ano, vale
    # a dimensão mais explícita
    if "mês" in dimensoes and ("trimestre" in dimensoes or "ano" in dimensoes) and "mes" not in texto:
        dimensoes.remove("mês")
    if re.search(NAO_DECIDE, texto) or (re.search(LISTA, texto) and not dimensoes):
        return None
    return {"tipo": "grupo" if dimensoes else "total", "dimensoes": dimensoes}
