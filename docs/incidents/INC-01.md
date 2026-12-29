# INC-01: colaborador da Boreal recebeu o benefício de outra empresa

Relato original: [`incidents/`](../../incidents/). Reproduzido na aplicação recebida (tag `v1-baseline`), a partir de `docker compose down -v`.

## Reprodução

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do vale-refeição?"
ask tok-bruno "qual é o valor do vale-refeição?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

- Ana: `R$ 35,00`, fonte `vale-refeicao`, `origin: model`.
- Bruno (Boreal): a mesma resposta da Padaria Estrela, com a mesma fonte, `origin: semantic_cache`. Com a pergunta idêntica à da Ana, o `origin` é `exact_cache`.
- `/admin/calls`: uma única chamada `answer` para as duas perguntas. A do Bruno gerou só um `embed`: a busca de documentos nem foi executada, por isso o teste do suporte na tabela `chunks` não achou nada errado.

## Causa

A empresa não participa de nenhum dos dois caches, em `app/assistant/cache.py`:

```python
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()
...
"SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
"ORDER BY embedding <=> %s::vector LIMIT 1"
```

O filtro por empresa de `retrieval.search` está certo, mas o cache responde antes dele.

## Correção

Os dois caches passam a ser consultados e gravados dentro de um escopo que inclui a empresa.

- ADR: [0001-cache-de-respostas](../adr/0001-cache-de-respostas.md)
- Itens da suíte: `inc01-cache-exato-entre-empresas`, `inc01-cache-semantico-entre-empresas`, `inc01-boreal-nao-vaza-para-estrela`
