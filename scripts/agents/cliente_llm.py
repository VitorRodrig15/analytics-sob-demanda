"""Cliente da LLM com modelo reserva.

Em 15/12/2026 o modelo principal devolveu 503 por várias rodadas enquanto
outros modelos da NVIDIA respondiam, e o sistema parou (avaliação de
16/12/2026). Este cliente embrulha o OpenAI: se o modelo principal estiver
indisponível (erro 5xx, 404/410 de modelo retirado, 429, timeout ou falha de
conexão), a mesma chamada é repetida no modelo reserva. Erros do pedido em si
(400, 401) não trocam de modelo: o reserva falharia igual.

Todos os agentes chamam client.chat.completions.create(...), então trocar o
cliente em montar_grafo cobre o sistema inteiro.
"""
import logging
import os

from openai import APIConnectionError, APIStatusError, APITimeoutError

logger = logging.getLogger(__name__)

LLM_MODEL_RESERVA = os.getenv("LLM_MODEL_RESERVA", "nvidia/nemotron-3.5-super-vl-120b-a12b")
STATUS_INDISPONIVEL = {404, 408, 410, 429, 500, 502, 503, 504}


def _indisponivel(exc: Exception) -> bool:
    if isinstance(exc, (APIConnectionError, APITimeoutError)):
        return True
    return isinstance(exc, APIStatusError) and exc.status_code in STATUS_INDISPONIVEL


class _Completions:
    def __init__(self, cliente, reserva: str | None):
        self._cliente = cliente
        self._reserva = reserva

    def create(self, **kwargs):
        try:
            return self._cliente.chat.completions.create(**kwargs)
        except Exception as exc:
            principal = kwargs.get("model")
            if not self._reserva or self._reserva == principal or not _indisponivel(exc):
                raise
            logger.warning("LLM %s indisponível (%s); usando o modelo reserva %s",
                           principal, type(exc).__name__, self._reserva)
            return self._cliente.chat.completions.create(**{**kwargs, "model": self._reserva})


class _Chat:
    def __init__(self, completions: _Completions):
        self.completions = completions


class ClienteComReserva:
    """Mesma interface usada pelos agentes (client.chat.completions.create)."""

    def __init__(self, cliente, reserva: str | None = LLM_MODEL_RESERVA):
        self.chat = _Chat(_Completions(cliente, reserva))
