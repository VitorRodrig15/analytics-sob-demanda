"""Skills dos agentes: capacidades reutilizáveis, cada uma numa pasta.

Cada skill tem um SKILL.md (quando usar, regras e a instrução que vai para
o agente) e, quando dá, código determinístico que faz o trabalho sem LLM.
A instrução só entra no prompt quando a skill se aplica, em vez de ficar
fixa no system prompt de todo agente.

Uso:
    from skills import instrucao
    from skills.periodo import resolver_periodo
    texto = instrucao("periodo", **resolver_periodo("receita de 2017"))
"""
from functools import lru_cache
from pathlib import Path

PASTA = Path(__file__).resolve().parent
SECAO = "## Instrução para o agente"


@lru_cache(maxsize=None)
def _ler_skill(nome: str) -> str:
    """SKILL.md lido uma vez por processo (antes, a cada instrução)."""
    return (PASTA / nome / "SKILL.md").read_text(encoding="utf-8")


def instrucao(nome: str, variante: str | None = None, **dados) -> str:
    """Lê a seção de instrução do SKILL.md da skill e preenche os campos.
    Com variante, lê "## Instrução para o agente: <variante>"."""
    texto = _ler_skill(nome)
    secao = f"{SECAO}: {variante}\n" if variante else f"{SECAO}\n"
    trecho = texto.split(secao, 1)[1].split("\n## ", 1)[0]
    return trecho.strip().format(**dados)
