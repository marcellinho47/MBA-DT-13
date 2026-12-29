# INC-04: o custo com IA mais que triplicou, sem nenhum erro

Relato original: [`incidents/`](../../incidents/). Reproduzido na aplicação recebida (tag `v1-baseline`), a partir de `docker compose down -v`.

## Reprodução

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
curl -s -X POST localhost:8090/admin/reset
ask tok-daniela "Qual a operadora do plano de saúde?"
ask tok-daniela "As férias coletivas são descontadas do saldo?"
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

As duas respostas estão certas. Em `/admin/calls`, porém:

| Chamada `answer` | `input_tokens` | `cached_tokens` | `cost_usd` | `duration_ms` |
|---|---|---|---|---|
| 1ª | 1657 | 0 | 0,0044925 | 1315 |
| 2ª | 1643 | **0** | 0,0045175 | 1369 |

As duas entradas compartilham um system prompt com mais de 1.024 tokens, e mesmo assim nada foi lido do cache. O custo por chamada bate com o do relato depois de 12/08 (US$ 5,43 / 1.210 = US$ 0,0045); antes, era US$ 0,0013.

## Causa

O `app/CHANGELOG.md` registra em 12/08 a data e a hora no início das instruções. Em `app/assistant/prompt.py`:

```python
now = datetime.now(BRT).isoformat()
return f"Data e hora atual: {now}\n\n{MANUAL}"
```

O valor tem microssegundos, muda a cada chamada e está no começo da entrada. Prompt caching é match de prefixo, então tudo o que vem depois, inclusive o manual inteiro, é cobrado a preço cheio.

## Correção

O manual, que não muda, vem primeiro; a data e a hora vão para a mensagem do usuário.

- ADR: [0003-prompt-com-prefixo-estavel](../adr/0003-prompt-com-prefixo-estavel.md)
- Itens da suíte: `inc04-prefixo-no-cache-do-provider`
