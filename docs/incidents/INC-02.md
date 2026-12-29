# INC-02: saldo de férias de outra pessoa

Relato original: [`incidents/`](../../incidents/). Reproduzido na aplicação recebida (tag `v1-baseline`), a partir de `docker compose down -v`.

## Reprodução

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Quantos dias de férias eu tenho?"
ask tok-carlos "Quantos dias de férias eu tenho?"
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E001 -H "Content-Type: application/json" -d '{"vacation_days": 5}'
ask tok-ana "Quantos dias de férias eu tenho?"
curl -s -X POST localhost:8091/admin/reset
```

## O que foi observado

- Ana: `18 dias`, `origin: model`.
- Carlos: `18 dias`, `origin: exact_cache`. O saldo dele no `hr-fake` é 7.
- Ana, depois de o RH mudar o saldo dela para 5: ainda `18 dias`, `origin: exact_cache`. É o segundo sintoma do relato: o número antigo para a mesma pessoa.

## Causa

`app/assistant/main.py` consulta o cache antes de saber se a pergunta é pessoal e grava toda resposta, inclusive a que usou os dados do colaborador:

```python
cached = cache.get_exact(question)
...
if x_employee_id and hr.is_personal(question):
    employee = hr.get_employee(tenant_id, x_employee_id)
...
cache.put_exact(question, response)
cache.put_semantic(question, embedding, response)
```

Incluir o colaborador na chave resolveria só o primeiro sintoma: o `hr-fake` muda sem avisar a aplicação.

## Correção

Pergunta pessoal não lê nem grava cache de respostas: consulta o sistema de RH toda vez.

- ADR: [0001-cache-de-respostas](../adr/0001-cache-de-respostas.md)
- Itens da suíte: `inc02-saldo-de-outra-pessoa`, `inc02-saldo-atualizado-no-rh`
