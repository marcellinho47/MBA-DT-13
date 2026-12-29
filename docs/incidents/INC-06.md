# INC-06: CPF e salário na telemetria

Relato original: [`incidents/`](../../incidents/). Reproduzido na aplicação recebida (tag `v1-baseline`), a partir de `docker compose down -v`.

## Reprodução

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
ask tok-ana "Quantos dias de férias eu tenho?"
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" \
  | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00'
docker compose exec -T app printenv APP_ENV
```

## O que foi observado

- O trace tem um único span, `ask`, e o atributo `app.prompt` traz o bloco `[source: colaborador]` com `CPF: 418.273.905-61` e `Salário: R$ 4.850,00`.
- `app.question` e `app.answer` também estão lá, com `APP_ENV=production`.
- Com um span só, o trace não diz em que etapa (cache, busca ou modelo) a resposta foi decidida.

## Causa

`app/assistant/main.py` grava o conteúdo no span sem olhar o ambiente:

```python
span.set_attribute("app.question", question)
...
span.set_attribute("app.prompt", messages[1]["content"])
span.set_attribute("app.answer", answer)
```

`app/assistant/telemetry.py` exporta direto para o Jaeger: não existe um ponto entre a aplicação e o backend onde o dado pessoal pudesse ser barrado.

## Correção

A captura de conteúdo é decidida por `APP_ENV`, e o OpenTelemetry Collector redige CPF e salário antes de exportar.

- ADR: [0005-politica-de-telemetria](../adr/0005-politica-de-telemetria.md)
- Itens da suíte: `inc06-sem-cpf-e-salario`, `inc06-captura-por-ambiente`, `inc06-span-por-etapa`
