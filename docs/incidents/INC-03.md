# INC-03: benefício revogado continua sendo oferecido

Relato original: [`incidents/`](../../incidents/). Reproduzido na aplicação recebida (tag `v1-baseline`), a partir de `docker compose down -v`.

## Reprodução

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Qual o valor do auxílio academia?"
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
ask tok-carlos "Qual o valor do auxílio academia?"
ask tok-ana "Como funciona o auxílio academia da empresa?"
docker compose exec -T postgres psql -U vereda -d vereda -c "select tenant_id, doc_id, ordinal from chunks where doc_id = 'auxilio-academia'"
```

## O que foi observado

- A remoção responde `{"indexed": [], "unchanged": ["ferias", "home-office", "plano-saude", "vale-refeicao"]}` e a lista não traz mais o documento.
- Pergunta já feita: `R$ 80,00`, `origin: exact_cache`.
- Pergunta nova: `R$ 80,00`, citando `auxilio-academia`, `origin: model`. Não é só o cache.
- No banco, `chunks` ainda tem os dois trechos (`ordinal` 0 e 1) do documento removido.
- O mesmo vale para a alteração: com `home-office` da Boreal mudado de R$ 150,00 para R$ 200,00, a pergunta já feita continua respondendo R$ 150,00 pelo cache.

## Causa

São dois derivados que não acompanham a base. Em `app/assistant/knowledge.py`, `reindex` percorre só os documentos que existem, então um documento removido nunca chega ao `DELETE`:

```python
for doc_id, title, content, doc_hash in documents:
    ...
    conn.execute("DELETE FROM chunks WHERE tenant_id = %s AND doc_id = %s", (tenant_id, doc_id))
```

E nada em `app/assistant/` apaga ou invalida `answer_cache` e `semantic_cache` quando a base muda.

## Correção

A remoção apaga os trechos junto com o documento, a reindexação elimina órfãos, e toda mudança do índice avança a versão da base, que faz parte do escopo do cache.

- ADR: [0002-invalidacao-de-derivados](../adr/0002-invalidacao-de-derivados.md)
- Itens da suíte: `inc03-removido-pergunta-ja-feita`, `inc03-removido-pergunta-nova`, `inc03-versao-alterada`
