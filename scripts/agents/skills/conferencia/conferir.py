"""Skill de conferência numérica: todo número da resposta tem que estar no
material que a LLM recebeu. Regras em SKILL.md, na mesma pasta. Funções
puras, sem LLM e sem banco.
"""
import re
from decimal import Decimal

# inteiros até aqui são sempre aceitos: numeração de lista, dia e mês
LIMITE_PEQUENO = 31


def _normalizar(texto: str) -> str:
    """Deixa números comparáveis: 4.786.465,60 / 4 786 465,60 /
    4,786,465.60 viram 4786465.60."""
    texto = texto.replace(" ", " ").replace(" ", " ")
    # formato americano: tira as vírgulas de milhar
    texto = re.sub(r"\b\d{1,3}(?:,\d{3})+\.\d+\b", lambda m: m.group().replace(",", ""), texto)
    # milhar com ponto ou espaço
    texto = re.sub(r"(?<=\d)[. ](?=\d{3}(?!\d))", "", texto)
    # vírgula decimal
    return re.sub(r"(?<=\d),(?=\d)", ".", texto)


def numeros_do_texto(texto: str) -> set[Decimal]:
    return {Decimal(n).normalize() for n in re.findall(r"\d+(?:\.\d+)?", _normalizar(texto))}


def conferir(resposta: str, material: str) -> list[Decimal]:
    """Devolve os números da resposta que não estão no material (vazio = ok)."""
    permitidos = numeros_do_texto(material)
    return sorted(
        n for n in numeros_do_texto(resposta)
        if n not in permitidos and not (n == n.to_integral_value() and n <= LIMITE_PEQUENO)
    )


def resposta_padrao(ctx) -> str:
    """Texto montado só pelo código, com os valores já formatados, para
    quando a LLM erra os números duas vezes."""
    from execucao_resposta import formatar_valor  # evita import circular

    partes = []
    if ctx.periodo:
        partes.append(
            f"Período considerado: {ctx.periodo['descricao']}, de "
            f"{ctx.periodo['inicio']} a {ctx.periodo['fim_inclusivo']}."
        )
    linhas = (ctx.resultado_execucao or {}).get("linhas") or []
    if linhas:
        partes.append("Resultado da consulta ao banco:")
        for linha in linhas:
            partes.append("- " + "; ".join(f"{coluna}: {formatar_valor(valor)}" for coluna, valor in linha.items()))
    else:
        partes.append("Não foi possível gerar uma resposta com números conferidos para esta pergunta.")
    fontes = [c.get("fonte") for c in ctx.contexto_rag if c.get("tipo") != "sql_example"]
    if fontes:
        partes.append("Fontes do dicionário semântico: " + ", ".join(fontes) + ".")
    return "\n".join(partes)
