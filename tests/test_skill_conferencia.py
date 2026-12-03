# tests/test_skill_conferencia.py
# Skill de conferencia numerica: todo numero da resposta tem que estar no
# material que a LLM recebeu. Pega digito trocado (4.786.465,60 escrito como
# 4.786.645,60) e numero inventado.
from decimal import Decimal
from unittest.mock import patch

import pytest

import grafo
from skills.conferencia import conferir, numeros_do_texto, resposta_padrao
from state import AgentContext


@pytest.mark.parametrize("texto, esperado", [
    ("R$ 4.786.465,60", {Decimal("4786465.60")}),
    ("R$ 4 786 465,60", {Decimal("4786465.60")}),
    ("4,786,465.60", {Decimal("4786465.60")}),
    ("taxa de 31,07 %", {Decimal("31.07")}),
    ("nota 4.14", {Decimal("4.14")}),
    ("6.351 pedidos", {Decimal("6351")}),
    ("de 2018-06-01 a 2018-08-31", {Decimal("2018"), Decimal("6"), Decimal("1"), Decimal("8"), Decimal("31")}),
])
def test_numeros_do_texto(texto, esperado):
    assert numeros_do_texto(texto) == esperado


MATERIAL = "linhas: [{'regiao': 'Sudeste', 'receita': '4.786.465,60'}, {'regiao': 'Norte', 'receita': '161.528,92'}] periodo 2018-01-01 a 2018-08-31"


def test_resposta_fiel_passa():
    assert conferir("Sudeste: R$ 4.786.465,60 e Norte: R$ 161.528,92 em 2018.", MATERIAL) == []


def test_digitos_trocados_sao_apontados():
    assert conferir("Sudeste: R$ 4 786 645,60", MATERIAL) == [Decimal("4786645.60")]


def test_numero_inventado_e_apontado():
    assert conferir("A receita total foi R$ 4.948.000,00", MATERIAL) == [Decimal("4948000.00")]


def test_numeros_pequenos_de_lista_e_data_sao_aceitos():
    assert conferir("1. Sudeste\n2. Norte\nAs 2 regiões, de 01/01/2018 a 31/08/2018.", MATERIAL) == []


def test_resposta_padrao_usa_os_valores_formatados():
    ctx = AgentContext(
        pergunta="receita por regiao", intencao="dado",
        periodo={"inicio": "2018-01-01", "fim_inclusivo": "2018-08-31", "descricao": "2018"},
        resultado_execucao={"colunas": ["regiao", "receita"],
                            "linhas": [{"regiao": "Sudeste", "receita": Decimal("4786465.60")}]},
    )
    texto = resposta_padrao(ctx)
    assert "4.786.465,60" in texto and "Sudeste" in texto and "2018-01-01" in texto


def _ctx_executado():
    return AgentContext(
        pergunta="receita por regiao em 2018", intencao="dado", validacao_ok=True,
        resultado_execucao={"colunas": ["regiao", "receita"],
                            "linhas": [{"regiao": "Sudeste", "receita": Decimal("4786465.60")}]},
    )


def test_no_execucao_aceita_resposta_fiel_sem_refazer():
    ctx = _ctx_executado()
    with patch("grafo.responder", return_value="Sudeste: R$ 4.786.465,60") as mocked:
        grafo.no_execucao_resposta(ctx, client=None)
    assert mocked.call_count == 1
    assert ctx.resposta_final == "Sudeste: R$ 4.786.465,60"
    assert any("skill conferencia: ok" in h for h in ctx.historico)


def test_no_execucao_refaz_uma_vez_quando_numero_nao_confere():
    ctx = _ctx_executado()
    with patch("grafo.responder", side_effect=["Sudeste: R$ 4.786.645,60", "Sudeste: R$ 4.786.465,60"]) as mocked:
        grafo.no_execucao_resposta(ctx, client=None)
    assert mocked.call_count == 2
    assert "4.786.645,60" in mocked.call_args_list[1].kwargs["correcao"]
    assert ctx.resposta_final == "Sudeste: R$ 4.786.465,60"


def test_no_execucao_usa_texto_padrao_se_errar_de_novo():
    ctx = _ctx_executado()
    with patch("grafo.responder", return_value="Sudeste: R$ 4.786.645,60"):
        grafo.no_execucao_resposta(ctx, client=None)
    assert "4.786.465,60" in ctx.resposta_final
    assert "4.786.645,60" not in ctx.resposta_final
    assert any("texto padrão" in h for h in ctx.historico)
