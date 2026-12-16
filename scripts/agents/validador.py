"""Validador de SQL deterministico.

Antes de qualquer SQL gerado pela LLM chegar ao banco, passa por aqui: usa
sqlglot (parser real) em vez de regex, pra não ser enganado por um ";"
dentro de string ou SQL escondido num comentário.

Regras, nessa ordem:
1. exatamente um statement;
2. só leitura - nada de INSERT/UPDATE/DELETE/MERGE/CREATE/DROP, nem
   escondido numa CTE, nem SELECT ... INTO;
3. toda tabela referenciada está no schema dw, e precisa haver pelo menos
   uma - sem isso a resposta não é um dado real do banco;
4. se a skill de período resolveu as datas, o SQL usa exatamente essas
   datas - sem isso a resposta informaria um período diferente do consultado;
5. com a pergunta e o contexto, o WHERE só tem filtros que a pergunta ou a
   métrica pedem (skill de filtros).
"""

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

from skills.filtros import conferir_filtros


MESES_ATE_AGOSTO = (r"(extract\s*\(\s*month\b|date_part\s*\(\s*'month')[^<>=]*?\)\s*"
                    r"(<=\s*8|<\s*9|between\s+1\s+and\s+8)\b")


@dataclass
class ValidacaoResultado:
    ok: bool
    motivo: str | None = None


def validar_sql(
    sql: str,
    periodo: dict | None = None,
    pergunta: str | None = None,
    contexto_rag: list[dict] | None = None,
    comparacao: dict | None = None,
) -> ValidacaoResultado:
    try:
        statements = sqlglot.parse(sql, read="postgres")
    except sqlglot.errors.ParseError as e:
        return ValidacaoResultado(ok=False, motivo=f"SQL invalido: {e}")

    statements = [s for s in statements if s is not None]

    if len(statements) != 1:
        return ValidacaoResultado(
            ok=False,
            motivo=f"Esperado exatamente 1 instrucao SQL, encontrado {len(statements)}",
        )

    statement = statements[0]

    # um INSERT/UPDATE/... pode estar escondido dentro de uma CTE (o Postgres
    # aceita RETURNING), por isso procura em qualquer ponto da arvore, não só no topo
    escrita = statement.find(
        exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop
    )
    if escrita is not None:
        return ValidacaoResultado(
            ok=False,
            motivo=f"Comando de escrita nao permitido: {escrita.sql()}",
        )

    corpo = statement
    if isinstance(corpo, exp.With):
        corpo = corpo.this

    if not isinstance(corpo, (exp.Select, exp.Union, exp.Except, exp.Intersect)):
        return ValidacaoResultado(
            ok=False,
            motivo="Apenas instrucoes SELECT (ou WITH ... SELECT, incluindo "
            "UNION/EXCEPT/INTERSECT) sao permitidas",
        )

    # SELECT ... INTO cria tabela, não é leitura - sqlglot representa isso
    # dentro do proprio Select (args["into"]), não como um Create
    for sel in statement.find_all(exp.Select):
        if sel.args.get("into"):
            return ValidacaoResultado(
                ok=False,
                motivo="SELECT ... INTO nao e permitido (cria tabela)",
            )

    # so as CTEs do WITH de topo contam como "nao e tabela real" - uma CTE
    # dentro de uma subquery tem escopo proprio e não conta aqui
    if isinstance(statement, exp.With):
        with_de_topo = statement
    else:
        with_de_topo = statement.args.get("with") or statement.args.get("with_")

    nomes_cte: set[str] = set()
    if with_de_topo is not None:
        nomes_cte = {cte.alias_or_name for cte in with_de_topo.expressions}

    tabelas_dw = 0
    for tabela in statement.find_all(exp.Table):
        if not tabela.db and tabela.name in nomes_cte:
            continue  # referencia a uma CTE, nao a uma tabela real
        if tabela.db != "dw":
            return ValidacaoResultado(
                ok=False,
                motivo=f"Tabela '{tabela.sql()}' fora do schema permitido 'dw'",
            )
        tabelas_dw += 1

    if tabelas_dw == 0:
        return ValidacaoResultado(
            ok=False,
            motivo="Consulta nao referencia nenhuma tabela do schema 'dw'",
        )

    if periodo is not None:
        # olha os literais de texto da arvore, nao o texto cru: uma data
        # escrita so num comentario nao conta
        literais = {lit.this for lit in statement.find_all(exp.Literal) if lit.is_string}
        if not {periodo["inicio"], periodo["fim"]} <= literais:
            return ValidacaoResultado(
                ok=False,
                motivo=(
                    "Periodo diferente do resolvido pela skill de periodo: use "
                    f"o.order_purchase_timestamp >= '{periodo['inicio']}' AND "
                    f"o.order_purchase_timestamp < '{periodo['fim']}'"
                ),
            )

    if comparacao is not None:
        # 2017 contra 2018: os dois anos nos mesmos meses (skill de período)
        literais = {lit.this for lit in statement.find_all(exp.Literal) if lit.is_string}
        datas = [comparacao[c] for c in ("inicio_a", "fim_a", "inicio_b", "fim_b")]
        # mesmos meses também por EXTRACT(MONTH ...) <= 8, que é equivalente
        meses_cortados = re.search(MESES_ATE_AGOSTO, sql, re.IGNORECASE)
        if not set(datas) <= literais and not meses_cortados:
            return ValidacaoResultado(
                ok=False,
                motivo=(
                    "Comparacao entre anos com meses diferentes: use "
                    f"'{datas[0]}' a '{datas[1]}' para {comparacao['ano_a']} e "
                    f"'{datas[2]}' a '{datas[3]}' para {comparacao['ano_b']} (fim aberto, mesmos meses)"
                ),
            )

    if pergunta is not None:
        motivo = conferir_filtros(sql, pergunta, contexto_rag or [])
        if motivo:
            return ValidacaoResultado(ok=False, motivo=motivo)

    return ValidacaoResultado(ok=True)
