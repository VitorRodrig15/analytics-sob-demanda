"""Skill continuidade: transforma uma continuação ("E no Sudeste?") numa
pergunta completa usando os últimos turnos da conversa. Regras em SKILL.md.

Primeiro tenta por regra (região, período ou recorte trocados na pergunta
anterior); só chama a LLM quando a continuação depende de entender o que
foi dito ("disso", outra métrica, outra pergunta).
"""
import os
import re
import unicodedata

from skills import instrucao
from skills.consulta_pronta.montar import _metricas, _palavras
from skills.periodo import resolver_periodo

LLM_MODEL = os.getenv("LLM_MODEL", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning")
# a LLM de raciocínio gasta tokens pensando antes de escrever a pergunta
MAX_TOKENS = 1000
TURNOS_NO_PROMPT = 3

# Começos que indicam continuação. "e" sozinho só conta no início da frase.
PREFIXO = re.compile(
    r"^\s*(?:e\s+quanto\s+(?:a|ao|aos|à|às)\s+|e\s+para\s+|e\s+pra\s+|e\s+se\s+for\s+|"
    r"mesma\s+coisa\s*,?\s*|o\s+mesmo\s*,?\s*|a\s+mesma\s*,?\s*|s[oó]\s+que\s+|"
    r"agora\s*,?\s*(?:e\s+)?|e\s+)",
    re.IGNORECASE,
)
# Fragmento sem verbo: "No Sul?", "Em 2018?", "Por categoria?"
FRAGMENTO = re.compile(r"^\s*(?:n[oa]s?|em|para|pra|por|d[oa]s?)\s", re.IGNORECASE)
MAX_PALAVRAS_FRAGMENTO = 5

# Referência ao que foi dito antes: só a LLM sabe o que "isso" é.
# "desse ano", "neste mês" são período, não referência.
REFERENCIA = re.compile(
    r"\b(?:isso|disso|nisso|daquilo|dele|dela|deles|delas|"
    r"(?:desse|dessa|deste|desta|nesse|nessa|neste|nesta|esse|essa)"
    r"(?!\s+(?:ano|mes|trimestre|semestre|periodo)))\b"
)
INTERROGATIVA = re.compile(r"\b(?:qual|quais|quanto|quantos|quantas|como|o que|por que|porque|onde|quando)\b")

REGIAO = r"(?:centro[- ]oeste|nordeste|sudeste|norte|sul)"
REGIAO_FRASE = re.compile(
    rf"\s*(?:\b(?:n[oa]|d[oa]|em|para|pra)\s+)?(?:regi[aã]o\s+(?:d[oa]\s+)?)?\b{REGIAO}\b",
    re.IGNORECASE,
)

MESES = (r"janeiro|fevereiro|mar[cç]o|abril|maio|junho|julho|agosto|setembro|"
         r"outubro|novembro|dezembro")
PERIODO_FRASE = re.compile(
    r"\s*(?:\b(?:de|em|no|na|do|da|durante|para|pra|nos|nas)\s+)?(?:\b(?:o|a|os|as)\s+)?\b(?:"
    rf"(?:(?:{MESES})\s+de\s+)?(?:ano\s+de\s+)?(?:19|20)\d\d"
    r"|[uú]ltimos?\s+(?:12|3|6|tr[eê]s|seis|doze)\s+meses"
    r"|[uú]ltim[oa]\s+(?:m[eê]s|trimestre|semestre|ano)"
    r"|m[eê]s\s+passado|ano\s+passado|ano\s+atual"
    r"|(?:este|neste|deste|nesse|desse)\s+ano"
    r")\b",
    re.IGNORECASE,
)
PREPOSICOES = {"no", "na", "nos", "nas", "em", "para", "pra", "por", "do", "da", "dos", "das"}


def _normalizar(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def _tem_metrica(texto: str) -> bool:
    palavras = _palavras(texto)
    return any(g <= palavras for m in _metricas().values() for g in m["gatilhos"])


def _periodo_citado(texto: str) -> bool:
    periodo = resolver_periodo(texto)
    # None = mais de um período ou recorte que a skill de período não cobre
    return periodo is None or periodo["origem"] == "pergunta"


def _complemento(pergunta: str) -> str | None:
    """O que sobra da continuação depois do "E ...", ou None se a pergunta
    não tem cara de continuação."""
    prefixo = PREFIXO.match(pergunta)
    if prefixo:
        return pergunta[prefixo.end():]
    if FRAGMENTO.match(pergunta) and len(pergunta.split()) <= MAX_PALAVRAS_FRAGMENTO:
        return pergunta
    return None


def _juntar(base: str, complemento: str) -> str | None:
    """Junta o complemento na pergunta anterior, trocando região ou período
    que o complemento substitui. None quando a regra não dá conta."""
    base = base.strip().rstrip("?").strip()
    comp = complemento.strip().rstrip("?").strip(" ,")
    if not comp:
        return None
    primeira = comp.split()[0]
    if primeira.lower() in PREPOSICOES:
        comp = primeira.lower() + comp[len(primeira):]

    if re.search(rf"\b{REGIAO}\b", _normalizar(comp)):
        base = REGIAO_FRASE.sub("", base, count=1)
    if resolver_periodo(comp) and resolver_periodo(comp)["origem"] == "pergunta":
        if _periodo_citado(base):
            base = PERIODO_FRASE.sub("", base, count=1)
            if _periodo_citado(base):  # o período antigo não saiu da base
                return None
    elif resolver_periodo(comp) is None:
        return None

    nova = re.sub(r"\s{2,}", " ", f"{base} {comp}").strip() + "?"
    if resolver_periodo(nova) is None:  # ficaram dois períodos
        return None
    return nova


def analisar(pergunta: str, conversa: list[dict] | None) -> dict:
    """Decide o que fazer com a pergunta, sem LLM.
    {"tipo": "sem_conversa" | "nova" | "regra" | "llm", "pergunta": str | None}
    "pergunta" só vem preenchida no tipo "regra"."""
    if not conversa:
        return {"tipo": "sem_conversa", "pergunta": None}
    texto = _normalizar(pergunta)
    complemento = _complemento(pergunta)

    if REFERENCIA.search(texto):
        return {"tipo": "llm", "pergunta": None}
    if complemento is None:
        return {"tipo": "nova", "pergunta": None}
    comp_norm = _normalizar(complemento)
    if _tem_metrica(complemento) or INTERROGATIVA.search(comp_norm):
        return {"tipo": "llm", "pergunta": None}

    base = conversa[-1].get("pergunta_interpretada") or conversa[-1]["pergunta"]
    nova = _juntar(base, complemento)
    if nova is None:
        return {"tipo": "llm", "pergunta": None}
    return {"tipo": "regra", "pergunta": nova}


def reescrever_com_llm(pergunta: str, conversa: list[dict], client) -> str | None:
    """Pede à LLM a pergunta completa. None se ela não devolver texto."""
    linhas = []
    for turno in conversa[-TURNOS_NO_PROMPT:]:
        resposta = (turno.get("resposta") or "").replace("\n", " ")
        linhas.append(f"Gestor: {turno.get('pergunta_interpretada') or turno['pergunta']}")
        linhas.append(f"Sistema: {resposta[:300]}")
    prompt = instrucao("continuidade", conversa="\n".join(linhas), pergunta=pergunta)
    completion = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=0,
        max_tokens=MAX_TOKENS,
    )
    conteudo = (completion.choices[0].message.content or "").split("<|")[0]
    linhas = [l.strip().strip('"').strip() for l in conteudo.splitlines() if l.strip()]
    return linhas[0] if linhas else None


def resolver_continuidade(pergunta: str, conversa: list[dict] | None, client) -> dict | None:
    """{"pergunta": nova, "origem": "regra" | "llm"} quando a pergunta foi
    reescrita; None quando segue como o gestor escreveu."""
    decisao = analisar(pergunta, conversa)
    if decisao["tipo"] == "regra":
        return {"pergunta": decisao["pergunta"], "origem": "regra"}
    if decisao["tipo"] != "llm":
        return None
    nova = reescrever_com_llm(pergunta, conversa, client)
    if not nova or nova.strip() == pergunta.strip():
        return None
    return {"pergunta": nova, "origem": "llm"}
