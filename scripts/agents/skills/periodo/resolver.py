"""Skill de período: transforma o período da pergunta em datas exatas.

As regras estão documentadas em SKILL.md, na mesma pasta. Função pura, sem
LLM e sem banco.
"""
import re
import unicodedata
from datetime import date, timedelta

PADRAO = ("2017-01-01", "2018-09-01", "período padrão dos dados confiáveis, de jan/2017 a ago/2018 "
          "(a pergunta não cita período)")

MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]

RELATIVOS = [
    (r"ultimos? 12 meses", ("2017-09-01", "2018-09-01", "últimos 12 meses (set/2017 a ago/2018)")),
    (r"ultimo semestre|ultimos (6|seis) meses", ("2018-03-01", "2018-09-01", "último semestre (mar a ago/2018)")),
    (r"ultimo trimestre|ultimos (3|tres) meses", ("2018-06-01", "2018-09-01", "último trimestre (jun a ago/2018)")),
    (r"ultimo mes|mes passado", ("2018-08-01", "2018-09-01", "último mês (ago/2018)")),
    (r"(este|neste|deste|nesse|desse) ano|ano atual", ("2018-01-01", "2018-09-01", "este ano (jan a ago/2018, dados até agosto)")),
    (r"ano passado", ("2017-01-01", "2018-01-01", "ano passado (2017)")),
]

# "primeiro semestre de 2018", "3º trimestre de 2017": (padrão do número, meses
# de início, quantos meses). Visto em 09/12/2026: "primeiro semestre de 2018"
# virava 2018 inteiro e o Validador rejeitava o SQL certo do Gerador.
ORDINAIS = {"primeiro": 1, "1o": 1, "1": 1, "segundo": 2, "2o": 2, "2": 2,
            "terceiro": 3, "3o": 3, "3": 3, "quarto": 4, "4o": 4, "4": 4}
PARTE_DO_ANO = re.compile(r"\b(primeiro|segundo|terceiro|quarto|[1-4]o?)\s*(semestre|trimestre) (?:de )?(\d{4})\b")

# Pistas de que há um segundo período ou um recorte menor que um mês: nesses
# casos a skill não decide e o Gerador segue as regras do dicionário.
NAO_DECIDE = (r"anterior|em relacao|comparad|compare|versus|\bvs\b|black friday|natal|"
              r"\bdia\b|\bdias\b|semana|\d{1,2}/\d{1,2}")


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return texto.lower()


def _ano(ano: int) -> tuple[str, str, str] | None:
    if ano == 2018:
        return "2018-01-01", "2018-09-01", "2018 (jan a ago, os dados vão até agosto)"
    if ano in (2016, 2017):
        return f"{ano}-01-01", f"{ano + 1}-01-01", str(ano)
    return None


def _mes(mes: int, ano: int) -> tuple[str, str, str]:
    inicio = date(ano, mes, 1)
    fim = date(ano + (mes == 12), mes % 12 + 1, 1)
    return inicio.isoformat(), fim.isoformat(), f"{MESES[mes - 1].replace('marco', 'março')} de {ano}"


def _parte_do_ano(ordinal: str, parte: str, ano: int) -> tuple[str, str, str] | None:
    numero = ORDINAIS[ordinal]
    meses = 6 if parte == "semestre" else 3
    if (parte == "semestre" and numero > 2) or _ano(ano) is None:
        return None
    mes_inicio = (numero - 1) * meses + 1
    inicio = date(ano, mes_inicio, 1)
    fim = date(ano + (mes_inicio + meses > 12), (mes_inicio + meses - 1) % 12 + 1, 1)
    descricao = f"{numero}º {parte} de {ano}"
    # os dados vão até agosto de 2018
    if fim > date(2018, 9, 1):
        if inicio >= date(2018, 9, 1):
            return None
        fim = date(2018, 9, 1)
        descricao += " (dados até agosto)"
    return inicio.isoformat(), fim.isoformat(), descricao


def resolver_periodo(pergunta: str) -> dict | None:
    """Devolve {inicio, fim, fim_inclusivo, descricao, origem, aviso} ou None
    quando a pergunta tem mais de um período ou um recorte que a skill não
    cobre. 'fim' é exclusivo (use < fim no SQL)."""
    texto = _normalizar(pergunta)
    if re.search(NAO_DECIDE, texto):
        return None

    encontrados = []
    for ordinal, parte, ano in PARTE_DO_ANO.findall(texto):
        periodo = _parte_do_ano(ordinal, parte, int(ano))
        if periodo is None:
            return None
        encontrados.append(periodo)
    texto = PARTE_DO_ANO.sub(" ", texto)
    for mes_nome, ano in re.findall(rf"({'|'.join(MESES)}) de (\d{{4}})", texto):
        if _ano(int(ano)) is None:
            return None
        encontrados.append(_mes(MESES.index(mes_nome) + 1, int(ano)))
    sem_mes = re.sub(rf"({'|'.join(MESES)}) de \d{{4}}", " ", texto)
    for ano in re.findall(r"\b(19\d{2}|20\d{2})\b", sem_mes):
        periodo = _ano(int(ano))
        if periodo is None:
            return None
        encontrados.append(periodo)
    for padrao, periodo in RELATIVOS:
        if re.search(padrao, sem_mes):
            encontrados.append(periodo)
            break

    encontrados = list(dict.fromkeys(encontrados))
    if len(encontrados) > 1:
        return None
    origem = "pergunta" if encontrados else "padrao"
    inicio, fim, descricao = encontrados[0] if encontrados else PADRAO
    aviso = "2016 tem poucos pedidos (cerca de 330) e não é representativo" if inicio.startswith("2016") else ""
    return {
        "inicio": inicio,
        "fim": fim,
        "fim_inclusivo": (date.fromisoformat(fim) - timedelta(days=1)).isoformat(),
        "descricao": descricao,
        "origem": origem,
        "aviso": aviso,
    }


# Comparação entre 2017 e 2018 ("quanto a receita cresceu de 2017 para 2018"):
# os dados de 2018 vão até agosto, então os dois anos são cortados nos mesmos
# meses. A avaliação de 16/12/2026 viu 2017 inteiro contra jan-ago de 2018,
# um crescimento de 21% que não existe nessa comparação.
COMPARA = re.compile(r"cresc|variac|compar|versus|\bvs\b|em relacao|diferenca|evolu|"
                     r"\bde (2017|2018) (para|a|ate) (2017|2018)\b|\bentre (2017|2018) e (2017|2018)\b")
# meses, semestres ou trimestres citados: o recorte já é explícito, a LLM segue
MESES_EXPLICITOS = re.compile(rf"\b({'|'.join(MESES)}|semestre|trimestre|jan|fev|mar|abr|mai|jun|jul|ago)\b")


def resolver_comparacao(pergunta: str) -> dict | None:
    """Devolve os dois intervalos com os mesmos meses (jan a ago) quando a
    pergunta compara 2017 com 2018 sem citar meses; senão None."""
    texto = _normalizar(pergunta)
    anos = sorted(set(re.findall(r"\b(20\d{2})\b", texto)))
    if anos != ["2017", "2018"] or not COMPARA.search(texto) or MESES_EXPLICITOS.search(texto):
        return None
    return {
        "ano_a": "2017", "inicio_a": "2017-01-01", "fim_a": "2017-09-01",
        "ano_b": "2018", "inicio_b": "2018-01-01", "fim_b": "2018-09-01",
        "descricao": "jan a ago de 2017 contra jan a ago de 2018 (mesmos meses nos dois anos: "
                     "os dados de 2018 vão até agosto)",
    }
