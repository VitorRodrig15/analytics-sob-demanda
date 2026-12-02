# tests/test_avaliacao.py
# Só a lógica de conferência do script de avaliação (sem LLM e sem banco).
from avaliar_agentes import normalizar, numero_presente, resumir, verificar


def test_normalizar_formatos_brasileiros():
    assert "5962902.01" in normalizar("R$ 5.962.902,01")
    assert "5962902.01" in normalizar("R$ 5 962 902,01")
    assert "136.75" in normalizar("R$ 136,75")
    assert "6351" in normalizar("6.351 pedidos")


def test_numero_presente_nao_aceita_numero_maior_que_contem_o_alvo():
    assert numero_presente(4.14, "nota 4.14 de 5")
    assert not numero_presente(4.14, "nota 14.14")
    assert not numero_presente(6351, "foram 63510 pedidos")
    assert numero_presente(0.85, "taxa de 0.85%")


def test_verificar_aponta_cada_tipo_de_falha():
    item = {"intencao": ["dado"], "valores": [136.75], "contem": ["receita"], "nao_contem": ["pagamento"]}
    certo = {"intencao": "dado", "resposta_final": "A receita média foi R$ 136,75."}
    assert verificar(item, certo) == []
    errado = {"intencao": "ambas", "resposta_final": "Por forma de pagamento: R$ 140,00"}
    assert verificar(item, errado) == [
        "intencao ambas", "faltou o valor 136.75", "faltou /receita/", "apareceu /pagamento/",
    ]


def test_resumir_zera_quando_resultado_muda_entre_execucoes():
    item = {"id": "x", "estavel": True}
    a = {"resultado_execucao": {"linhas": [{"v": 1}]}, "resposta_final": "", "duracao_s": 1}
    b = {"resultado_execucao": {"linhas": [{"v": 2}]}, "resposta_final": "", "duracao_s": 1}
    assert resumir([item], {"x": [a, a]})["x"]["corretas"] == 2
    assert resumir([item], {"x": [a, b]})["x"]["corretas"] == 0


def test_normalizar_formato_americano():
    assert "5962902.01" in normalizar("A receita foi 5,962,902.01")
    assert "0.85" in normalizar("taxa de 0,85 %")


def test_estabilidade_compara_o_valor_que_o_gestor_ve():
    # 4.16 e 4.1561... aparecem iguais na resposta (4,16): nao e instabilidade
    item = {"id": "x", "estavel": True}
    a = {"resultado_execucao": {"linhas": [{"v": "4.16"}]}, "resposta_final": "", "duracao_s": 1}
    b = {"resultado_execucao": {"linhas": [{"v": "4.1561163432020396"}]}, "resposta_final": "", "duracao_s": 1}
    assert resumir([item], {"x": [a, b]})["x"]["corretas"] == 2
