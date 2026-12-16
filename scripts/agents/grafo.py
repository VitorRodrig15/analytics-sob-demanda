"""O grafo: liga os 5 agentes num StateGraph do LangGraph, usando as funções
de roteamento de grafo_routing.py como arestas condicionais.

Fluxo (ver docs/entregas/E5/design.md):
    memoria --> orquestrador (skill continuidade: "E no Sudeste?" vira pergunta completa)
    orquestrador --esclarecimento--> execucao_resposta --> END
    orquestrador --fora_de_escopo--> execucao_resposta --> END
    orquestrador --com_contexto--> semantico_rag
    semantico_rag --definicao--> execucao_resposta --> END
    semantico_rag --gerar_sql--> gerador_sql
    gerador_sql --> validador
    validador --executar--> execucao_resposta
    validador --tentar_de_novo--> gerador_sql
    validador --esgotado--> execucao_resposta
    execucao_resposta --tentar_de_novo--> gerador_sql (erro real de execução)
    execucao_resposta --ok/esgotado--> END

Uso como módulo:
    from grafo import run_grafo
    ctx = run_grafo("qual foi a receita de 2017?")

Uso como CLI (dentro do container):
    docker compose exec app python scripts/agents/grafo.py "qual foi a receita de 2017?"
"""
import argparse
import os
import time
from functools import lru_cache

from langgraph.graph import END, StateGraph
from openai import OpenAI

from cliente_llm import ClienteComReserva
from execucao_resposta import executar_sql, formatar_valor, material_da_resposta, responder
from tools import ERRO_CONEXAO
from gerador_sql import gerar_sql
from grafo_routing import (
    rotear_apos_execucao,
    rotear_apos_orquestrador,
    rotear_apos_semantico,
    rotear_apos_validador,
)
from orquestrador import classificar_intencao
from semantico_rag import buscar_contexto
from skills import instrucao
from skills.campo_existe import resolver_campo
from skills.conferencia import conferir, resposta_padrao
from skills.consulta_pronta import montar_consulta
from skills.continuidade import resolver_continuidade
from skills.metrica_indisponivel import resolver_metrica
from skills.periodo import resolver_comparacao, resolver_periodo
from skills.recorte import resolver_recorte
from skills.resposta_simples import montar_resposta_simples
from state import AgentContext
from validador import validar_sql

NVIDIA_BASE_URL = os.getenv("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1")

# O StateGraph aceita a dataclass AgentContext direto como schema (sem
# precisar de um TypedDict). Cada nó recebe uma instância real de
# AgentContext, mas .invoke() devolve um dict simples - por isso run_grafo()
# reconstrói a dataclass no final.


def no_memoria(ctx: AgentContext, client: OpenAI) -> AgentContext:
    """Primeiro nó: com conversa anterior, a skill continuidade transforma
    uma continuação ("E no Sudeste?") numa pergunta completa. Os agentes
    seguintes trabalham só com ctx.pergunta, como antes da memória."""
    if not ctx.conversa:
        return ctx
    try:
        reescrita = resolver_continuidade(ctx.pergunta, ctx.conversa, client)
    except Exception as exc:  # LLM fora do ar: segue com a pergunta como veio
        ctx.registrar(f"skill continuidade: falhou ({type(exc).__name__}), pergunta mantida")
        return ctx
    if reescrita is None:
        ctx.registrar(f"skill continuidade: pergunta independente ({len(ctx.conversa)} turno(s) de contexto)")
        return ctx
    ctx.pergunta_original = ctx.pergunta
    ctx.pergunta = reescrita["pergunta"]
    ctx.registrar(
        f'skill continuidade: "{ctx.pergunta_original}" -> "{ctx.pergunta}" ({reescrita["origem"]})'
    )
    return ctx


def no_orquestrador(ctx: AgentContext, client: OpenAI) -> AgentContext:
    ctx.intencao = classificar_intencao(ctx.pergunta, client)
    ctx.registrar(f"orquestrador: classificou a intencao como '{ctx.intencao}'")
    return ctx


def no_semantico_rag(ctx: AgentContext) -> AgentContext:
    # exemplos de SQL so ajudam a escrever consulta; numa definicao eles
    # contaminam a resposta (ex.: "ticket medio" virava "por forma de pagamento")
    excluir_tipo = "sql_example" if ctx.intencao == "definicao" else None
    ctx.contexto_rag = buscar_contexto(ctx.pergunta, excluir_tipo=excluir_tipo)
    ctx.registrar(
        f"semantico_rag: buscou {len(ctx.contexto_rag)} trecho(s) de contexto"
    )
    # skills campo_existe e metrica_indisponivel: pergunta de dado que a base
    # nao consegue responder vai direto para a resposta, sem gastar SQL
    if ctx.intencao in ("dado", "ambas"):
        ctx.impedimento = resolver_campo(ctx.pergunta) or resolver_metrica(ctx.pergunta)
        if ctx.impedimento:
            ctx.registrar(f"skill {ctx.impedimento['skill']}: {ctx.impedimento['pedido']}, sem SQL")
    return ctx


def no_gerador_sql(ctx: AgentContext, client: OpenAI) -> AgentContext:
    # erro da tentativa anterior (se houver), pro gerador corrigir
    erro_anterior = ctx.erro_execucao or ctx.motivo_rejeicao

    # limpa o estado da tentativa anterior antes de gerar o novo SQL
    ctx.validacao_ok = None
    ctx.motivo_rejeicao = None
    ctx.erro_execucao = None

    # skill de periodo: datas decididas por codigo, nao pela LLM
    if ctx.periodo is None:
        ctx.periodo = resolver_periodo(ctx.pergunta)
        if ctx.periodo:
            ctx.registrar(
                f"skill periodo: {ctx.periodo['inicio']} a {ctx.periodo['fim_inclusivo']} ({ctx.periodo['origem']})"
            )

    if ctx.periodo is None and ctx.comparacao is None:
        ctx.comparacao = resolver_comparacao(ctx.pergunta)
        if ctx.comparacao:
            ctx.registrar(f"skill periodo: comparação {ctx.comparacao['descricao']}")

    # skill total vs grupo: o agrupamento vem da pergunta, nao do exemplo
    if ctx.recorte is None:
        ctx.recorte = resolver_recorte(ctx.pergunta)
        if ctx.recorte:
            detalhe = ", ".join(ctx.recorte["dimensoes"]) or "uma linha"
            ctx.registrar(f"skill recorte: {ctx.recorte['tipo']} ({detalhe})")

    # skill consulta_pronta: no caso simples, o SQL vem do dicionário e o
    # Gerador nem é chamado. Só na primeira tentativa: se for reprovado ou der
    # erro, a correção vai para o Gerador
    if erro_anterior is None and ctx.tentativas == 0:
        pronta = montar_consulta(ctx)
        if pronta:
            ctx.sql_gerado = pronta["sql"]
            ctx.registrar(f"skill consulta_pronta: {pronta['metrica']}, sem LLM")
            return ctx

    ctx.sql_gerado = gerar_sql(
        ctx.pergunta, ctx.contexto_rag, erro_anterior, client,
        periodo=ctx.periodo, recorte=ctx.recorte, comparacao=ctx.comparacao,
    )
    ctx.registrar(f"gerador_sql: gerou SQL (tentativa {ctx.tentativas + 1})")
    return ctx


def no_validador(ctx: AgentContext) -> AgentContext:
    resultado = validar_sql(
        ctx.sql_gerado or "", periodo=ctx.periodo, comparacao=ctx.comparacao,
        pergunta=ctx.pergunta, contexto_rag=ctx.contexto_rag,
    )
    ctx.validacao_ok = resultado.ok
    if resultado.ok:
        ctx.registrar("validador: SQL aprovado")
    else:
        ctx.motivo_rejeicao = resultado.motivo
        ctx.tentativas += 1
        ctx.registrar(
            f"validador: SQL rejeitado ({resultado.motivo}) - tentativa {ctx.tentativas}"
        )
    return ctx


def no_execucao_resposta(ctx: AgentContext, client: OpenAI) -> AgentContext:
    # So executa se houver SQL aprovado e ainda nao tentado nesta passagem.
    # ctx.erro_execucao is None evita reexecutar o mesmo SQL que ja esgotou
    # as tentativas (caminho "esgotado" reentra neste mesmo no).
    if (
        ctx.validacao_ok is True
        and ctx.resultado_execucao is None
        and ctx.erro_execucao is None
    ):
        resultado, erro = executar_sql(ctx.sql_gerado or "")
        if erro == ERRO_CONEXAO:
            # falha de infraestrutura, nao do SQL: voltar ao Gerador so
            # gastaria chamadas de LLM sem chance de dar certo
            ctx.erro_execucao = erro
            ctx.resposta_final = erro
            ctx.registrar("execucao_resposta: banco indisponível, sem nova tentativa do Gerador")
            return ctx
        if erro is None:
            ctx.resultado_execucao = resultado
            total = resultado.get("total_retornado") if resultado else 0
            ctx.registrar(f"execucao_resposta: SQL executado, {total} linha(s)")
        else:
            ctx.erro_execucao = erro
            ctx.tentativas += 1
            ctx.registrar(
                f"execucao_resposta: erro ao executar SQL ({erro}) - tentativa {ctx.tentativas}"
            )
            return ctx

    # skill resposta_simples: um único número dispensa a LLM
    simples = montar_resposta_simples(ctx)
    if simples:
        ctx.resposta_final = simples
        ctx.registrar("skill resposta_simples: resposta montada sem LLM")
    else:
        ctx.resposta_final = _responder_conferido(ctx, client)
    ctx.registrar("execucao_resposta: resposta final gerada")
    return ctx


def _responder_conferido(ctx: AgentContext, client: OpenAI) -> str:
    """Skill de conferência numérica: todo número da resposta tem que estar
    no material que a LLM recebeu. Refaz uma vez; se errar de novo, usa o
    texto padrão montado pelo código."""
    material = material_da_resposta(ctx)
    resposta = responder(ctx, client)
    fora = conferir(resposta, material)
    if not fora:
        ctx.registrar("skill conferencia: ok")
        return resposta

    numeros = ", ".join(formatar_valor(n) if n % 1 else str(n) for n in fora)
    ctx.registrar(f"skill conferencia: numeros fora do material ({numeros}), refazendo")
    resposta = responder(ctx, client, correcao=instrucao("conferencia", numeros=numeros))
    fora = conferir(resposta, material)
    if not fora:
        ctx.registrar("skill conferencia: ok na segunda tentativa")
        return resposta

    ctx.registrar(
        "skill conferencia: numeros ainda fora do material "
        f"({', '.join(str(n) for n in fora)}), usado texto padrão"
    )
    return resposta_padrao(ctx)


def _rotear_apos_execucao_resposta(ctx: AgentContext) -> str:
    """Decide se execucao_resposta encerra (END) ou volta pro gerador_sql.

    Usa ctx.resposta_final em vez de ctx.erro_execucao: o caminho "esgotado"
    reentra neste mesmo nó e deixa erro_execucao preenchido mesmo depois de
    já ter escrito a resposta final de falha."""
    if ctx.resposta_final:
        return "fim"
    return rotear_apos_execucao(ctx)


def _medido(etapa: str, no):
    """Envolve um nó para somar em ctx.tempos quanto tempo ele levou. Soma
    porque a mesma etapa pode rodar mais de uma vez no loop de correção."""
    def executar(ctx: AgentContext) -> AgentContext:
        inicio = time.perf_counter()
        try:
            return no(ctx)
        finally:
            ctx.tempos[etapa] = round(ctx.tempos.get(etapa, 0) + time.perf_counter() - inicio, 3)
    return executar


@lru_cache(maxsize=1)
def _grafo_compilado():
    """Grafo compilado e cliente da LLM criados uma vez por processo (antes,
    a cada pergunta)."""
    return montar_grafo()


def montar_grafo():
    """Monta e compila o StateGraph com os 5 agentes e o loop de correcao."""
    # modelo reserva quando o principal estiver indisponível (cliente_llm.py)
    client = ClienteComReserva(OpenAI(base_url=NVIDIA_BASE_URL, api_key=os.environ["NVIDIA_API_KEY"]))

    grafo = StateGraph(AgentContext)

    grafo.add_node("memoria", _medido("memoria", lambda ctx: no_memoria(ctx, client)))
    grafo.add_node("orquestrador", _medido("orquestrador", lambda ctx: no_orquestrador(ctx, client)))
    grafo.add_node("semantico_rag", _medido("semantico_rag", lambda ctx: no_semantico_rag(ctx)))
    grafo.add_node("gerador_sql", _medido("gerador_sql", lambda ctx: no_gerador_sql(ctx, client)))
    grafo.add_node("validador", _medido("validador", lambda ctx: no_validador(ctx)))
    grafo.add_node(
        "execucao_resposta", _medido("execucao_resposta", lambda ctx: no_execucao_resposta(ctx, client))
    )

    grafo.set_entry_point("memoria")
    grafo.add_edge("memoria", "orquestrador")

    grafo.add_conditional_edges(
        "orquestrador",
        rotear_apos_orquestrador,
        {
            "esclarecimento": "execucao_resposta",
            "fora_de_escopo": "execucao_resposta",
            "com_contexto": "semantico_rag",
        },
    )
    grafo.add_conditional_edges(
        "semantico_rag",
        rotear_apos_semantico,
        {"definicao": "execucao_resposta", "impedimento": "execucao_resposta", "gerar_sql": "gerador_sql"},
    )
    grafo.add_edge("gerador_sql", "validador")
    grafo.add_conditional_edges(
        "validador",
        rotear_apos_validador,
        {
            "executar": "execucao_resposta",
            "tentar_de_novo": "gerador_sql",
            "esgotado": "execucao_resposta",
        },
    )
    grafo.add_conditional_edges(
        "execucao_resposta",
        _rotear_apos_execucao_resposta,
        # "ok" entra aqui so como rede de seguranca: nao deveria acontecer
        # (responder() nao devolve mais resposta_final vazia), mas sem esse
        # mapeamento um "ok" imprevisto derruba o grafo inteiro com KeyError
        {"tentar_de_novo": "gerador_sql", "esgotado": "execucao_resposta", "fim": END, "ok": END},
    )

    return grafo.compile()


def run_grafo(pergunta: str, verbose: bool = False, conversa: list[dict] | None = None) -> AgentContext:
    """Roda o grafo completo e devolve o AgentContext final.

    conversa: últimos turnos da conversa, do mais antigo para o mais novo,
    cada um com pergunta, pergunta_interpretada e resposta (a API carrega do
    schema chat). Sem conversa, a pergunta é tratada sozinha."""
    compilado = _grafo_compilado()
    estado_inicial = AgentContext(pergunta=pergunta, conversa=list(conversa or []))

    # recursion_limit alto o bastante pra cobrir o loop de correcao
    # (ate MAX_TENTATIVAS=3 voltas) sem bater no limite padrao do LangGraph
    resultado_dict = compilado.invoke(estado_inicial, config={"recursion_limit": 50})

    return AgentContext(**resultado_dict)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("pergunta")
    args = parser.parse_args()

    print(f'Pergunta: "{args.pergunta}"\n')
    ctx = run_grafo(args.pergunta, verbose=True)

    print("Historico:")
    for evento in ctx.historico:
        print(f"  - {evento}")

    print(f"\nResposta final:\n{ctx.resposta_final}")


if __name__ == "__main__":
    main()
