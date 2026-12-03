"""Skill filtros da métrica: o WHERE só pode ter filtros que a pergunta ou a
métrica pedem. Regras em SKILL.md, na mesma pasta. Função pura, sem LLM e
sem banco.
"""
import re
import unicodedata

import sqlglot
from sqlglot import exp

# conferidos por outras regras ou sempre válidos
SEMPRE = {"order_purchase_timestamp", "order_status"}
SEMPRE_COM_VALOR = {("payment_sequential", "1")}

BLOCO_SQL = re.compile(r"```sql\n(.*?)```", re.DOTALL)

SINONIMOS = {
    "credit_card": ["cartao de credito", "credito"],
    "debit_card": ["cartao de debito", "debito"],
    "voucher": ["voucher", "vale"],
    "not_defined": ["nao definido"],
}

UF = {
    "ac": "acre", "al": "alagoas", "ap": "amapa", "am": "amazonas", "ba": "bahia", "ce": "ceara",
    "df": "distrito federal", "es": "espirito santo", "go": "goias", "ma": "maranhao",
    "mt": "mato grosso", "ms": "mato grosso do sul", "mg": "minas gerais", "pa": "para",
    "pb": "paraiba", "pr": "parana", "pe": "pernambuco", "pi": "piaui", "rj": "rio de janeiro",
    "rn": "rio grande do norte", "rs": "rio grande do sul", "ro": "rondonia", "rr": "roraima",
    "sc": "santa catarina", "sp": "sao paulo", "se": "sergipe", "to": "tocantins",
}


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", texto).strip()


def _valor_na_pergunta(valor: str, pergunta: str) -> bool:
    palavras = set(pergunta.split())
    if re.fullmatch(r"-?\d+(\.\d+)?", valor):
        return valor in re.findall(r"\d+(?:\.\d+)?", pergunta)
    bruto = valor.lower()
    if bruto in SINONIMOS and any(s in pergunta for s in SINONIMOS[bruto]):
        return True
    if bruto in UF and (bruto in palavras or UF[bruto] in pergunta):
        return True
    termos = [t for t in _normalizar(valor).split() if len(t) >= 3]
    return bool(termos) and all(t in palavras for t in termos)


def _parse(sql: str):
    try:
        return sqlglot.parse_one(sql, read="postgres")
    except sqlglot.errors.ParseError:
        return None


def _fora_de_subconsulta(raiz, tipo):
    """Nós do tipo dentro de raiz, sem entrar em subconsultas (elas têm o
    próprio WHERE, conferido à parte)."""
    for no in raiz.walk(prune=lambda n: isinstance(n, exp.Select) and n is not raiz):
        if isinstance(no, tipo):
            yield no


def _colunas_do_where(arvore) -> set[str]:
    return {c.name for w in arvore.find_all(exp.Where) for c in w.find_all(exp.Column)}


def colunas_da_referencia(contexto_rag: list[dict]) -> set[str]:
    """Colunas que aparecem no WHERE do SQL de referência da métrica no
    contexto. Sem métrica no contexto, usa o SQL de todos os trechos."""
    metricas = [c for c in contexto_rag if c.get("tipo") == "metric" and "```sql" in c.get("conteudo", "")]
    fontes = metricas or contexto_rag
    colunas = set()
    for chunk in fontes:
        for sql in BLOCO_SQL.findall(chunk.get("conteudo", "")):
            arvore = _parse(sql)
            if arvore is not None:
                colunas |= _colunas_do_where(arvore)
    return colunas


def conferir_filtros(sql: str, pergunta: str, contexto_rag: list[dict]) -> str | None:
    """Devolve o motivo da reprovação, ou None se todos os filtros foram
    pedidos pela pergunta ou pela métrica."""
    arvore = _parse(sql)
    if arvore is None:
        return None  # SQL inválido já é reprovado pelo Validador
    pergunta_norm = _normalizar(pergunta)
    permitidas = None  # calculado só se precisar

    for where in arvore.find_all(exp.Where):
        for predicado in _fora_de_subconsulta(where, exp.Predicate):
            colunas = {c.name for c in _fora_de_subconsulta(predicado, exp.Column)}
            if not colunas or colunas <= SEMPRE:
                continue
            valores = [str(l.this) for l in _fora_de_subconsulta(predicado, exp.Literal)]
            if valores:
                if all((col, v) in SEMPRE_COM_VALOR for col in colunas for v in valores):
                    continue
                faltando = [v for v in valores if not _valor_na_pergunta(v, pergunta_norm)]
                if faltando:
                    return (
                        f"Filtro que a pergunta nao pediu: {predicado.sql()}. Use so os "
                        "filtros que a pergunta e a metrica pedem."
                    )
                continue
            if permitidas is None:
                permitidas = colunas_da_referencia(contexto_rag) | SEMPRE
            extras = colunas - permitidas
            if extras:
                return (
                    f"Filtro que a metrica nao usa: {predicado.sql()}. Ele veio de outro "
                    "exemplo do dicionario; remova-o."
                )
    return None
