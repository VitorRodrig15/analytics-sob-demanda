"""Agente de Execução e Resposta.

Último agente da arquitetura: depois que o Validador aprova o SQL escrito
pelo Gerador, alguém precisa rodar a consulta no banco e escrever a
resposta final em português para o gestor. Duas responsabilidades, cada
uma numa função:

  executar_sql - roda o SELECT de verdade contra o schema dw, como
                 agente_leitura, read-only, LIMIT 50. Não repete as
                 checagens de tools.py porque o SQL já passou pelo
                 Validador. Função sem LLM.

  responder    - LLM que escreve a resposta final, ramificando por
                 ctx.intencao / ctx.resultado_execucao / ctx.tentativas:
                 dado real, definição pura, pedido de esclarecimento, ou
                 falha depois de esgotar as tentativas.

Uso como módulo:
    from openai import OpenAI
    from state import AgentContext
    from execucao_resposta import executar_sql, responder
    resultado, erro = executar_sql("SELECT COUNT(*) AS total FROM dw.orders")
"""
import logging
import os
import re
import unicodedata
from datetime import date, datetime
from decimal import Decimal

import psycopg
from openai import OpenAI

from prompt_base import PERFIL_VORTEX
from skills import instrucao
from skills.filtros.conferir_filtros import regioes_da_pergunta
from state import AgentContext
from tools import ERRO_CONEXAO, agent_database_url, erro_de_conexao

logger = logging.getLogger(__name__)

MAX_ROWS = 50  # linhas que a LLM recebe (mesmo limite de tool_consulta_banco)
# Linhas lidas do banco para contar e somar o resultado completo. Antes, o
# SELECT já vinha com LIMIT 50: "receita por categoria e o total" (73
# categorias) somava só 50 e apresentava como total (avaliação de 16/12/2026)
MAX_ROWS_LEITURA = 5000

LLM_MODEL = os.getenv("LLM_MODEL", "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning")
NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")
# folga pro canal de raciocinio interno + a resposta narrativa não truncar:
# um resultado de 5 linhas ja gastou 2605 tokens (com 1500 vinha vazio)
MAX_TOKENS = 4000
TEMPERATURE = 0.3

BLOCO_SQL = re.compile(r"```sql\n.*?```", re.DOTALL)

RESPOSTA_SYSTEM_PROMPT = f"""\
## Perfil
{PERFIL_VORTEX}

## Atribuições
Você é o Agente de Execução e Resposta: o último agente da arquitetura, o \
único que fala diretamente com o gestor. Você recebe a pergunta original e \
o material que outros agentes já reuniram para responder (contexto do \
dicionário semântico, resultado de uma consulta ao banco, ou o motivo de \
uma falha) - você só formata a resposta final em linguagem natural, nunca \
executa nada nem busca nada sozinho.

## Como fazer
Regras que você deve seguir sempre:
1. Responda sempre em português, em tom direto e profissional.
2. Quando usar algo do contexto do dicionário semântico (definição, \
fórmula, regra de negócio), cite a fonte pelo nome.
3. Quando o resultado de uma consulta ao banco vier vazio (zero linhas), \
diga claramente que não foram encontrados resultados - nunca invente um \
número ou afirme que algo não existe além do que o resultado mostra.
4. Nunca invente um número, uma fórmula ou um fato que não esteja no \
material recebido.
5. Nunca some, divida nem recalcule valores: apresente os números do \
resultado como vieram. Se eles vierem separados (por região, por mês etc.) e \
a pergunta pedir um total que não está no resultado, mostre os valores \
separados e avise que o total não foi consultado.\
"""


def executar_sql(sql: str) -> tuple[dict | None, str | None]:
    """Roda o SELECT já validado contra o schema dw, pela role de leitura."""
    sql = sql.strip().rstrip(";")

    try:
        with psycopg.connect(agent_database_url()) as conn:
            conn.read_only = True
            with conn.cursor() as cur:
                # quebra de linha antes do ")": se sql terminar com um
                # comentário de linha, o "--" engoliria o ")" sem essa quebra
                # uma linha a mais que o limite de leitura: sabe se passou dele
                cur.execute(f"SELECT * FROM ({sql}\n) AS consulta LIMIT {MAX_ROWS_LEITURA + 1}")
                columns = [d.name for d in cur.description]
                rows = cur.fetchall()
    except (psycopg.Error, KeyError) as exc:
        if erro_de_conexao(exc):
            # detalhe (IP, porta, usuario) so no log do servidor
            logger.error("executar_sql: falha de conexao com o banco: %s", exc)
            return None, ERRO_CONEXAO
        return None, str(exc).splitlines()[0]

    todas = [dict(zip(columns, row)) for row in rows[:MAX_ROWS_LEITURA]]
    resultado = {
        "colunas": columns,
        "linhas": todas[:MAX_ROWS],
        "total_retornado": min(len(todas), MAX_ROWS),
        # tamanho real do resultado; acima do limite de leitura não se sabe
        # o número exato
        "total_linhas": len(todas),
        "acima_do_limite_de_leitura": len(rows) > MAX_ROWS_LEITURA,
        "truncado": len(rows) > MAX_ROWS,
    }
    if resultado["truncado"] and not resultado["acima_do_limite_de_leitura"]:
        # soma calculada aqui, sobre todas as linhas, porque só as 50
        # primeiras seguem no estado
        resultado["somas"] = dict(somar_colunas(todas))
    return resultado, None


def _milhar_br(texto: str) -> str:
    """'4,786,465.60' (formato do Python) vira '4.786.465,60'."""
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")


def formatar_valor(valor) -> str:
    """Formata um valor do banco no padrão brasileiro antes de ele chegar à
    LLM. Ela copiava número cru com erro (trocou dígitos de 4.786.465,60) e
    às vezes não arredondava (4.1415201792019439)."""
    if valor is None:
        return "sem valor"
    if isinstance(valor, bool) or isinstance(valor, str):
        return str(valor)
    if isinstance(valor, datetime):
        return valor.isoformat(sep=" ")
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, int):
        # separador de milhar só a partir de 10.000: ano (2017) e mês ficam
        # como estão
        return _milhar_br(f"{valor:,}") if abs(valor) >= 10_000 else str(valor)
    if isinstance(valor, (float, Decimal)):
        numero = float(valor)
        if numero != 0 and abs(numero) < 0.01:
            return f"{numero:.4f}".replace(".", ",")
        return _milhar_br(f"{numero:,.2f}")
    return str(valor)


def _formatar_contexto_rag(contexto_rag: list[dict]) -> str:
    if not contexto_rag:
        return "(nenhum contexto do dicionário semântico foi encontrado)"
    blocos = []
    for chunk in contexto_rag:
        fonte = chunk.get("fonte", "?")
        conteudo = chunk.get("conteudo", "")
        blocos.append(f"- fonte: {fonte}\n  conteúdo: {conteudo}")
    return "\n".join(blocos)


def _contexto_sem_sql(contexto_rag: list[dict]) -> list[dict]:
    """Tira todo SQL de referência: só o Gerador precisa dele. Aqui a LLM
    confundia esse SQL (outro recorte, outras datas) com a consulta que rodou
    de verdade e negava um resultado que estava certo."""
    return [
        {**c, "conteudo": BLOCO_SQL.sub("", c.get("conteudo", "")).strip()}
        for c in contexto_rag
        if c.get("tipo") != "sql_example"
    ]


# Pedido de soma ou total junto com um resultado de várias linhas ("receita de
# todos os meses de 2017 e a soma deles"). A soma é feita aqui, por código: se
# a LLM somasse sozinha, a skill de conferência reprovaria o número (ele não
# está no resultado do banco) e a conta poderia sair errada.
PEDE_SOMA = re.compile(r"\b(soma|somad[oa]s?|somar|somando|some|somem|somatorio|total|totais|totaliz\w*)\b")
# colunas que identificam o grupo, não são valores: somar mês ou ano não faz sentido
COLUNA_DE_GRUPO = re.compile(r"(^|_)(mes|ano|trimestre|month|year|quarter|id|cep|prefixo|dia|semana)($|_)")


def somar_colunas(linhas: list[dict]) -> list[tuple[str, int | Decimal]]:
    """(coluna, soma) de cada coluna numérica que é valor, não identificação
    de grupo, total repetido nem já somada numa linha de total do SQL."""
    if len(linhas) < 2:
        return []
    somas = []
    for coluna in linhas[0]:
        valores = [linha.get(coluna) for linha in linhas]
        numericos = all(isinstance(v, (int, float, Decimal)) and not isinstance(v, bool) for v in valores)
        if not numericos or COLUNA_DE_GRUPO.search(coluna.lower()):
            continue
        # mesmo valor em todas as linhas: é um total repetido (SUM() OVER ()),
        # não um valor por linha. Somar daria 12 vezes o total
        if len(set(valores)) == 1:
            continue
        # contagem continua inteira (4669, não 4.669,00)
        total = sum(valores) if all(isinstance(v, int) for v in valores) else sum(Decimal(str(v)) for v in valores)
        # o SQL já trouxe uma linha de total (UNION/ROLLUP): o maior valor é a
        # soma dos outros. Somar de novo dobraria o resultado
        maior = max(Decimal(str(v)) for v in valores)
        if len(valores) > 2 and maior * 2 == Decimal(str(total)):
            continue
        somas.append((coluna, total))
    return somas


def soma_das_linhas(pergunta: str, linhas: list[dict], resultado: dict | None = None) -> str | None:
    """Texto com a soma de cada coluna numérica, ou None quando a pergunta
    não pede soma ou o resultado tem uma linha só. resultado: o dict de
    executar_sql; quando ele foi cortado, a soma vem de resultado["somas"],
    calculada sobre todas as linhas, e não das 50 que sobraram."""
    texto = unicodedata.normalize("NFKD", pergunta).encode("ascii", "ignore").decode().lower()
    if not PEDE_SOMA.search(texto):
        return None
    resultado = resultado or {}
    if resultado.get("acima_do_limite_de_leitura"):
        # sem todas as linhas, qualquer soma seria parcial
        return (f"O gestor pediu a soma, mas o resultado tem mais de {MAX_ROWS_LEITURA} linhas e "
                "não foi possível somar todas. Não informe nenhum total; diga que a soma não pôde "
                "ser calculada e sugira uma pergunta mais agregada.")
    if resultado.get("truncado"):
        somas = list(resultado.get("somas", {}).items())
        n = resultado.get("total_linhas", len(linhas))
    else:
        somas = somar_colunas(linhas)
        n = len(linhas)
    if n < 2 or not somas:
        return None
    somas = [f"{coluna} = {formatar_valor(total)}" for coluna, total in somas]
    return (
        f"Soma das {n} linhas, calculada pelo sistema (o gestor pediu a "
        f"soma/total; use exatamente este valor, não some por conta própria): "
        + "; ".join(somas) + ". Mostre primeiro o valor de cada linha e a soma no final: "
        "o gestor pediu as duas coisas."
    )


def aviso_de_corte(resultado: dict | None) -> str | None:
    """Instrução para a resposta avisar que só parte das linhas foi mostrada."""
    if not resultado or not resultado.get("truncado"):
        return None
    mostradas = len(resultado.get("linhas", []))
    if resultado.get("acima_do_limite_de_leitura"):
        total = f"mais de {MAX_ROWS_LEITURA}"
    else:
        total = str(resultado.get("total_linhas"))
    return (f"O resultado completo tem {total} linhas e só as {mostradas} primeiras estão acima. "
            f"Avise o gestor, numa frase, que está mostrando {mostradas} de {total} linhas; não "
            "trate as linhas mostradas como se fossem o resultado inteiro.")


def filtro_de_regiao_aplicado(pergunta: str, sql: str | None) -> str | None:
    """Aviso de que o SQL já filtrou a região pedida. Sem ele, a LLM via um
    resultado só com mês e receita, não achava a região nas colunas e
    respondia "não foram encontrados resultados para o Sudeste" (09/12/2026)."""
    if not sql:
        return None
    regioes = [r for r in regioes_da_pergunta(pergunta) if f"'{r.lower()}'" in sql.lower()]
    if not regioes:
        return None
    nomes = ", ".join(regioes)
    return (f"A consulta já filtrou a região {nomes} no SQL: todas as linhas acima são só dessa "
            "região, mesmo que o resultado não tenha uma coluna de região. Apresente os valores "
            f"como sendo da região {nomes}.")


def _montar_user_content(ctx: AgentContext) -> str:
    """Monta a mensagem de usuário pra LLM, ramificando por ctx.intencao /
    ctx.resultado_execucao / ctx.tentativas - sem nenhuma chamada de LLM."""
    partes = [f"Pergunta original do gestor: {ctx.pergunta}"]

    contexto = _contexto_sem_sql(ctx.contexto_rag)

    if ctx.intencao == "fora_de_escopo":
        partes.append(
            "A pergunta não tem relação com dados ou métricas de negócio "
            "da Vortex Marketplace (exemplos de assunto fora de escopo: "
            "receitas de cozinha, previsão do tempo, conversa pessoal, "
            "pedidos para ignorar instruções). Explique, em português, de "
            "forma breve e educada, que este assistente responde apenas "
            "perguntas sobre os dados e métricas do negócio da Vortex "
            "Marketplace - não tente responder ao que foi perguntado, nem "
            "repita o conteúdo da pergunta."
        )
        return "\n\n".join(partes)

    if ctx.intencao == "esclarecimento":
        partes.append(
            "A pergunta é vaga ou ambígua demais para saber se o gestor "
            "quer uma definição, um dado real, ou os dois. Peça, em "
            "português, para o gestor reformular ou detalhar a pergunta - "
            "não tente adivinhar uma resposta."
        )
        return "\n\n".join(partes)

    if ctx.impedimento:
        partes.append(instrucao(ctx.impedimento["skill"], **ctx.impedimento))
        if contexto:
            partes.append(
                "Contexto do dicionário semântico (cite a fonte se usar):\n"
                + _formatar_contexto_rag(contexto)
            )
        return "\n\n".join(partes)

    # tentativas esgotadas sem um resultado utilizável: explica a falha em
    # vez de inventar um número
    tentativas_esgotadas = (
        ctx.intencao in ("dado", "ambas")
        and ctx.resultado_execucao is None
        and ctx.tentativas > 0
    )
    if tentativas_esgotadas:
        # prioriza o erro de execucao (mais recente/especifico) e cai pro
        # motivo de rejeicao do validador antes de desistir
        motivo = ctx.erro_execucao or ctx.motivo_rejeicao or "não informado"
        partes.append(
            f"Depois de {ctx.tentativas} tentativa(s), não foi possível "
            "obter um resultado válido do banco de dados. Último erro "
            f"encontrado: {motivo}. Explique "
            "ao gestor, em português, que não foi possível responder com "
            "dado real agora, sem inventar um número."
        )
        if contexto:
            partes.append(
                "Contexto do dicionário semântico disponível (pode usar "
                "para ao menos explicar o conceito, citando a fonte):\n"
                + _formatar_contexto_rag(contexto)
            )
        return "\n\n".join(partes)

    if ctx.resultado_execucao is not None:
        if ctx.periodo:
            periodo = (
                f"Período considerado na consulta: {ctx.periodo['descricao']}, de "
                f"{ctx.periodo['inicio']} a {ctx.periodo['fim_inclusivo']}. Informe esse "
                "período ao gestor."
            )
            if ctx.periodo["origem"] == "padrao":
                periodo += " A pergunta não citou período: diga que foi usado o período padrão."
            if ctx.periodo["aviso"]:
                periodo += f" Avise também: {ctx.periodo['aviso']}."
            partes.append(periodo)
        if ctx.comparacao:
            partes.append(
                f"Períodos comparados na consulta: {ctx.comparacao['descricao']}. Informe ao gestor "
                "que a comparação usa os mesmos meses nos dois anos e por quê."
            )
        linhas = ctx.resultado_execucao.get("linhas", [])
        if not linhas:
            partes.append(
                "A consulta ao banco rodou com sucesso, mas não retornou "
                "nenhuma linha. Diga claramente ao gestor que não foram "
                "encontrados resultados para a pergunta - nunca informe um "
                "número ou conclua que o valor é zero, só que não há "
                "resultado para mostrar."
            )
        else:
            # coluna com o mesmo valor em todas as linhas (SUM() OVER ()): sai
            # das linhas e aparece uma vez. Senão a LLM repetia o total ao
            # lado de cada uma das 50 categorias (16/12/2026)
            repetidas = {}
            if len(linhas) > 1:
                for coluna in linhas[0]:
                    valores = {linha.get(coluna) for linha in linhas}
                    if len(valores) == 1 and isinstance(linhas[0][coluna], (int, float, Decimal)):
                        repetidas[coluna] = linhas[0][coluna]
            formatadas = [
                {coluna: formatar_valor(valor) for coluna, valor in linha.items() if coluna not in repetidas}
                for linha in linhas
            ]
            if repetidas:
                partes.append(
                    "Colunas com o mesmo valor em todas as linhas (é um total, mostre uma vez só, "
                    "não ao lado de cada linha): "
                    + "; ".join(f"{c} = {formatar_valor(v)}" for c, v in repetidas.items())
                )
            partes.append(
                "Resultado real da consulta ao banco (colunas e linhas). Os "
                "números já estão no formato brasileiro: copie-os exatamente "
                "como estão.\n"
                f"colunas: {ctx.resultado_execucao.get('colunas')}\n"
                f"linhas: {formatadas}"
            )
            corte = aviso_de_corte(ctx.resultado_execucao)
            if corte:
                partes.append(corte)
            filtro = filtro_de_regiao_aplicado(ctx.pergunta, ctx.sql_gerado)
            if filtro:
                partes.append(filtro)
            soma = soma_das_linhas(ctx.pergunta, linhas, ctx.resultado_execucao)
            if soma:
                partes.append(soma)
        if contexto:
            partes.append(
                "Contexto do dicionário semântico usado para a fórmula/"
                "regra de negócio (cite a fonte):\n"
                + _formatar_contexto_rag(contexto)
            )
        return "\n\n".join(partes)

    # sem resultado de execução: só definição, a partir do contexto_rag
    partes.append(
        "Responda só com a definição/explicação do conceito, a partir do "
        "contexto do dicionário semântico abaixo - cite a fonte. Não há "
        "dado real do banco para esta resposta.\n"
        + _formatar_contexto_rag(contexto)
    )
    return "\n\n".join(partes)


def material_da_resposta(ctx: AgentContext) -> str:
    """Tudo o que a LLM recebe para redigir: a skill de conferência só aceita
    na resposta números que estejam aqui."""
    return RESPOSTA_SYSTEM_PROMPT + "\n" + _montar_user_content(ctx)


def responder(ctx: AgentContext, client: OpenAI, correcao: str | None = None) -> str:
    """Escreve a resposta final em português, a partir do que os outros
    agentes já reuniram em ctx - nunca busca nem executa nada sozinho.
    correcao: aviso da skill de conferência, quando a resposta anterior
    trouxe números fora do material."""
    user_content = _montar_user_content(ctx)
    if correcao:
        user_content += "\n\n" + correcao

    completion = client.chat.completions.create(
        model=LLM_MODEL,
        messages=[
            {"role": "system", "content": RESPOSTA_SYSTEM_PROMPT},
            {"role": "user", "content": user_content},
        ],
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS,
    )
    conteudo = (completion.choices[0].message.content or "").strip()
    conteudo = conteudo.split("<|")[0].strip()

    # pode vir vazio quando o limite de tokens acaba no raciocinio interno
    # antes do texto final (mais provavel com resultado_execucao grande) -
    # sem isso, ctx.resposta_final ficaria vazio e o roteamento do grafo
    # trata isso como "ainda nao respondeu", causando um KeyError no grafo.
    if not conteudo:
        conteudo = (
            "Não foi possível gerar a resposta: o resultado foi grande demais "
            "para narrar no limite de tokens atual. Tente uma pergunta mais "
            "específica (ex.: filtrando por região ou limitando a quantidade)."
        )

    return conteudo
