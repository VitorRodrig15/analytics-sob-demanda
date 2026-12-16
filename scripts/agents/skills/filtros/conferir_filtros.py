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


REGIOES = {"norte": "Norte", "nordeste": "Nordeste", "centro oeste": "Centro-Oeste",
           "sul": "Sul", "sudeste": "Sudeste"}
# estados com nome de região dentro: "do Sul" aqui não é a região Sul
ESTADOS_COM_REGIAO = re.compile(r"\b(?:rio grande do (?:sul|norte)|mato grosso do sul)\b")
# "por região" é agrupamento: todas as regiões aparecem, sem filtro
RECORTE_REGIAO = re.compile(r"\b(?:por|cada|entre as) regi(?:ao|oes)\b")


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


def regioes_da_pergunta(pergunta: str) -> list[str]:
    """Regiões citadas na pergunta como filtro ("no Sudeste"), sem contar
    "por região" nem nomes de estado ("Rio Grande do Sul")."""
    texto = _normalizar(pergunta)
    if RECORTE_REGIAO.search(texto):
        return []
    texto = ESTADOS_COM_REGIAO.sub(" ", texto)
    return [nome for chave, nome in REGIOES.items() if re.search(rf"\b{chave}\b", texto)]


def filtro_faltando(sql: str, pergunta: str) -> str | None:
    """A pergunta cita uma região e o SQL não usa essa região em lugar
    nenhum (WHERE, CASE ou HAVING): a resposta sairia como o total."""
    regioes = regioes_da_pergunta(pergunta)
    if not regioes:
        return None
    arvore = _parse(sql)
    if arvore is None:
        return None
    literais = {_normalizar(str(l.this)) for l in arvore.find_all(exp.Literal) if l.is_string}
    faltando = [r for r in regioes if _normalizar(r) not in literais]
    if not faltando:
        return None
    lista = ", ".join(f"'{r}'" for r in faltando)
    return (
        f"A pergunta pede a regiao {lista}, mas o SQL nao filtra por ela: a resposta "
        f"sairia como o total. Filtre c.customer_region = {lista.split(', ')[0]} "
        "(ou s.seller_region, se a pergunta falar em vendedor)."
    )


# Local do vendedor só quando a pergunta fala em vendedor. "Top 5 estados por
# receita" e "10 cidades com maior receita" saíam pelo estado e pela cidade do
# vendedor: 6 das 18 falhas da bateria de analistas (16/12/2026). O padrão é o
# cliente, como já é para região (regra do dicionário).
LOCAL_DO_VENDEDOR = {"seller_state": "c.customer_state", "seller_city": "c.customer_city",
                     "seller_region": "c.customer_region", "seller_zip_code_prefix": "c.customer_zip_code_prefix"}
FALA_DE_VENDEDOR = re.compile(r"\b(vendedor\w*|seller\w*|lojista\w*|loja\w*|origem|churn)\b")


def local_do_vendedor_sem_pedido(arvore, pergunta_norm: str) -> str | None:
    """Motivo da reprovação quando o SQL usa o local do vendedor e a pergunta
    não fala em vendedor."""
    if FALA_DE_VENDEDOR.search(pergunta_norm):
        return None
    usadas = sorted({c.name for c in arvore.find_all(exp.Column) if c.name in LOCAL_DO_VENDEDOR})
    if not usadas:
        return None
    trocas = ", ".join(f"{LOCAL_DO_VENDEDOR[c]} no lugar de {c}" for c in usadas)
    return (f"A pergunta nao fala em vendedor, entao estado, cidade e regiao sao do cliente: use "
            f"{trocas} (JOIN dw.customers c ON c.customer_id = o.customer_id).")


def conferir_filtros(sql: str, pergunta: str, contexto_rag: list[dict]) -> str | None:
    """Devolve o motivo da reprovação, ou None se todos os filtros foram
    pedidos pela pergunta ou pela métrica e nenhum filtro pedido faltou."""
    arvore = _parse(sql)
    if arvore is None:
        return None  # SQL inválido já é reprovado pelo Validador
    motivo = filtro_faltando(sql, pergunta)
    if motivo:
        return motivo
    pergunta_norm = _normalizar(pergunta)
    motivo = local_do_vendedor_sem_pedido(arvore, pergunta_norm)
    if motivo:
        return motivo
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
