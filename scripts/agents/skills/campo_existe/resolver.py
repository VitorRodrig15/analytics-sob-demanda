"""Skill campo existe: reconhece pedidos de dados que não existem na base.
Regras em SKILL.md, na mesma pasta. Função pura, sem LLM e sem banco.
"""
import re
import unicodedata

VENDEDOR_CLIENTE = "cidade, UF e região do cliente (dw.customers) e do vendedor (dw.sellers)"

# (padrão na pergunta normalizada, pedido, motivo, alternativas)
CAMPOS = [
    (r"\bcnpj\b", "CNPJ", "não há documento dos vendedores",
     "seller_id (identificador interno, não é CNPJ), cidade, UF e região do vendedor"),
    (r"\bcpf\b", "CPF", "não há documento dos clientes",
     "customer_unique_id (identificador interno, não é CPF), cidade, UF e região do cliente"),
    (r"\btelefones?\b|\bcelular(es)?\b|\bwhatsapp\b", "telefone", "não há dados de contato", VENDEDOR_CLIENTE),
    (r"\be-?mails?\b", "e-mail", "não há dados de contato", VENDEDOR_CLIENTE),
    (r"\bnomes? d[oa]s? (clientes?|vendedor(es)?|compradores?|lojistas?|produtos?)\b", "nome",
     "não há nome de pessoas nem de produtos",
     "customer_unique_id e seller_id (identificadores internos) e, para produtos, a categoria"),
    (r"\benderecos?\b|\bruas?\b", "endereço", "não há endereço completo",
     "prefixo do CEP (5 dígitos), cidade e UF"),
    (r"\bidade\b|\bsexo\b|\bgenero\b|\brenda\b", "idade", "não há dados de perfil pessoal",
     VENDEDOR_CLIENTE),
]


def _normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return texto.lower()


def resolver_campo(pergunta: str) -> dict | None:
    """Devolve {skill, pedido, motivo, alternativas} quando a pergunta pede um
    dado que não existe no schema dw; None caso contrário."""
    texto = _normalizar(pergunta)
    for padrao, pedido, motivo, alternativas in CAMPOS:
        if re.search(padrao, texto):
            return {"skill": "campo_existe", "pedido": pedido, "motivo": motivo,
                    "alternativas": alternativas}
    return None
