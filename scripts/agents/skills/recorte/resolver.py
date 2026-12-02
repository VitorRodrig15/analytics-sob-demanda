"""Skill total vs grupo: lê na pergunta se ela pede um total ou um recorte.

As regras estão documentadas em SKILL.md, na mesma pasta. Função pura, sem
LLM e sem banco.
"""
import re
import unicodedata

# (padrão na pergunta normalizada, nome da dimensão), na ordem em que
# aparecem na resposta
DIMENSOES = [
    (r"por regiao|cada regiao|por regioes", "região"),
    (r"por estado|cada estado|por uf\b", "estado"),
    (r"por cidade|cada cidade", "cidade"),
    (r"por categoria|cada categoria", "categoria"),
    (r"(forma|tipo|meio)s? de pagamento", "forma de pagamento"),
    (r"por vendedor|cada vendedor", "vendedor"),
    (r"por mes|mensal|mes a mes|ao longo dos meses|cada mes|evolu", "mês"),
    (r"por trimestre|trimestral|ao longo dos trimestres|cada trimestre", "trimestre"),
    (r"por ano\b|ano a ano|anual|cada ano", "ano"),
]

# Ranking, lista ou comparação: a skill não interfere.
NAO_DECIDE = (r"\bquais\b|\bquem\b|\blist[ae]r?\b|\btop\b|\bmaior(es)?\b|\bmenor(es)?\b|"
              r"\bmais\b|\bmenos\b|compar|em relacao|versus|\bvs\b")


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
    if re.search(NAO_DECIDE, texto):
        return None
    return {"tipo": "grupo" if dimensoes else "total", "dimensoes": dimensoes}
