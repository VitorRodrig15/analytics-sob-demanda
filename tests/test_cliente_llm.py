# tests/test_cliente_llm.py: modelo reserva quando o principal cai
from unittest.mock import MagicMock

import httpx
import pytest
from openai import APIStatusError

from cliente_llm import ClienteComReserva


def _erro(status):
    resposta = httpx.Response(status, request=httpx.Request("POST", "https://x/v1/chat/completions"))
    return APIStatusError("erro", response=resposta, body=None)


def _cliente(*efeitos):
    interno = MagicMock()
    interno.chat.completions.create.side_effect = list(efeitos)
    return interno


def test_503_no_principal_repete_no_reserva():
    interno = _cliente(_erro(503), "resposta do reserva")
    cliente = ClienteComReserva(interno, reserva="modelo-reserva")
    assert cliente.chat.completions.create(model="principal", messages=[]) == "resposta do reserva"
    assert interno.chat.completions.create.call_args.kwargs["model"] == "modelo-reserva"


def test_erro_do_pedido_nao_troca_de_modelo():
    interno = _cliente(_erro(400))
    with pytest.raises(APIStatusError):
        ClienteComReserva(interno, reserva="modelo-reserva").chat.completions.create(model="principal")
    assert interno.chat.completions.create.call_count == 1


def test_principal_ok_nao_chama_o_reserva():
    interno = _cliente("ok")
    assert ClienteComReserva(interno, reserva="r").chat.completions.create(model="p") == "ok"
    assert interno.chat.completions.create.call_count == 1
