---
nome: campo_existe
descricao: Reconhece pedidos de dados que não existem na base (CNPJ, CPF, telefone, e-mail, nome, endereço, idade) e responde sem gerar SQL, explicando o que existe no lugar.
usado_por: semantico_rag (detecção) e execucao_resposta (resposta)
codigo: resolver.py
---

# Skill: campo existe

## Por que existe

O schema `dw` não tem dados pessoais nem cadastrais. Mesmo assim, para "Qual o
CNPJ dos vendedores com maior faturamento?", a LLM escrevia `seller_id AS cnpj`
e apresentava o código interno do vendedor como se fosse um CNPJ. Quando não
fazia isso, gastava as 3 tentativas com colunas inventadas (`s.seller_cnpj`).

## Regras

| Na pergunta | Não existe | O que existe no lugar |
|---|---|---|
| CNPJ | documento do vendedor | `seller_id` (identificador interno), cidade, UF e região do vendedor |
| CPF | documento do cliente | `customer_unique_id` (identificador interno), cidade, UF e região do cliente |
| telefone, celular, WhatsApp | contato | cidade, UF e região |
| e-mail | contato | cidade, UF e região |
| nome do cliente, do vendedor ou do produto | nome de pessoa ou de produto | identificador interno; para produto, a categoria |
| endereço, rua | endereço completo | prefixo do CEP (5 dígitos), cidade e UF |
| idade, sexo, gênero, renda | perfil pessoal | cidade, UF e região |

"Nome da categoria" existe (`product_category_name`) e não é bloqueado.

## Instrução para o agente

O dado pedido ({pedido}) não existe na base da Vortex Marketplace: {motivo}. Explique isso ao gestor em poucas frases, sem inventar nenhum valor, e diga o que existe no lugar: {alternativas}. Se ajudar, sugira reformular a pergunta usando esses dados.
