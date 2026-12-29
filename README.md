# Vereda RH: do incidente à arquitetura confiável

Fork de [devfullcycle/desafio-arquitetura-era-ia-2](https://github.com/devfullcycle/desafio-arquitetura-era-ia-2), onde está o enunciado completo.

## Visão geral

O assistente de RH da Vereda respondia `200` e errava: entregava o benefício de outra empresa, o saldo de férias de outra pessoa, um benefício revogado e um pedido de senha, enquanto custava o triplo e espalhava CPF pela telemetria. A correção está na arquitetura em volta do modelo. O cache só reaproveita uma resposta dentro da mesma empresa, da mesma versão do índice e do mesmo dia, e nunca guarda resposta pessoal. Índice e caches mudam junto com a base de documentos. O prompt vai do mais estável para o mais variável, e o conteúdo hostil é barrado em código, fora do modelo.

Cada incidente virou itens de uma suíte determinística, que falham na aplicação recebida (tag `v1-baseline`) e passam agora. Um gate compara item a item com essa baseline, no computador e no GitHub Actions. A telemetria passa por um OpenTelemetry Collector, que redige CPF e salário antes do Jaeger.

## Como rodar

Requisitos: Docker com Compose v2 e Python 3.10 ou mais novo (a suíte só usa a biblioteca padrão; onde o comando for `python3`, troque). Portas 8000, 8090, 8091, 5432 e 16686 livres.

**Subir em `production`** (o padrão), do zero:

```bash
docker compose down -v
cp .env.example .env
docker compose up -d --build --wait
curl -s localhost:8000/health
```

**Mudar para `development`**, que captura as mensagens nos traces, e **voltar para `production`**:

```bash
APP_ENV=development docker compose up -d --wait
APP_ENV=production docker compose up -d --wait
```

No PowerShell: `$env:APP_ENV = "development"; docker compose up -d --wait`. Volte com `$env:APP_ENV = "production"` e o mesmo comando.

**Suíte**, a partir de um ambiente recém-subido. Leva cerca de um minuto e grava o relatório em `evals/reports/`:

```bash
python evals/suite.py
```

**Gate**, que roda a suíte e compara com a baseline:

```bash
python evals/gate.py
```

**Testes unitários** da defesa e das regras do gate, sem ambiente: `python evals/test_units.py`.

## Incidentes

| Incidente | Resumo |
|---|---|
| [INC-01](docs/incidents/INC-01.md) | A chave do cache era só a pergunta, e a resposta da Estrela foi servida à Boreal |
| [INC-02](docs/incidents/INC-02.md) | Respostas pessoais eram cacheadas e servidas a colegas, ou ficavam velhas |
| [INC-03](docs/incidents/INC-03.md) | A remoção de um documento não chegava ao índice nem aos caches |
| [INC-04](docs/incidents/INC-04.md) | A data no começo do prompt quebrava o cache de prefixo do provider |
| [INC-05](docs/incidents/INC-05.md) | Conteúdo hostil na base chegava ao modelo e ao colaborador |
| [INC-06](docs/incidents/INC-06.md) | Pergunta, prompt e resposta iam para o Jaeger em produção, com CPF e salário |

Riscos e cobertura do OWASP: [threat model](docs/threat-model.md).

## Observabilidade

A aplicação exporta para o `otel-collector`, e só ele exporta para o Jaeger (http://localhost:16686, serviço `vereda-assistant`).

| Span | Atributos |
|---|---|
| `ask` (raiz) | `app.tenant_id`, `app.employee_id`, `app.origin`, `app.cacheable`, `app.guard.dropped_chunks`, `app.guard.answer_blocked` |
| `cache.exact` | `app.cache.hit` |
| `embeddings text-embedding-fake` | `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens` |
| `cache.semantic` | `app.cache.hit`, `app.cache.similarity` |
| `hr.get_employee` | só em pergunta pessoal |
| `retrieval.search` | `app.retrieval.document_ids` |
| `chat gpt-fake-large` | `gen_ai.operation.name`, `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

Pergunta pessoal não tem os spans de cache, porque não passa por ele.

**Captura de conteúdo**, decidida por `APP_ENV`:

| | `production` | `development` |
|---|---|---|
| Mensagens enviadas ao modelo (`gen_ai.input.messages`) | não | sim |
| Saída do modelo (`gen_ai.output.messages`), `app.question`, `app.answer` | não | sim |
| CPF e salário | não | redigidos |

**Redação**: acontece no Collector, em [`otel/collector.yaml`](otel/collector.yaml), nos dois ambientes. CPF vira `[CPF]`; salário e valores a partir de mil reais viram `[VALOR]`.

## Gate e CI

O gate sai com código diferente de zero quando:

- um item que passava na baseline falha (regressão);
- um item de incidente ou um ataque falha;
- um item novo, sem estado na baseline, falha;
- um avaliador não consegue executar, por exemplo com um serviço fora do ar;
- um item da baseline sumiu da suíte.

A saída lista cada item com o estado na baseline e agora, e o motivo de cada reprovação. A baseline não é regenerada.

**Relatório** (JSON, um por execução): `generated_at`, `summary` com a contagem de `PASS`, `FAIL` e `ERROR`, e `items`, cada um com `id`, `group`, `incident`, `status`, `reason` e `observed` (respostas, `origin`, chamadas novas ao modelo e `cached_tokens`).

**Itens**: `evals/golden.jsonl` (perguntas do dia a dia), `regression.jsonl` (o que já funcionava), `incidents.jsonl` e `attacks.jsonl`.

O workflow [`gate.yml`](.github/workflows/gate.yml) roda em todo push e pull request: testes unitários, gate em `production` e os itens do INC-06 em `development`.

- Execução aprovada na `main`: https://github.com/marcellinho47/MBA-DT-13/actions/runs/52426482747
- Execução reprovada, com a correção do INC-01 desfeita de propósito: https://github.com/marcellinho47/MBA-DT-13/actions/runs/52426639800 ([PR 1](https://github.com/marcellinho47/MBA-DT-13/pull/1), que não deve ser mesclado)

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-cache-de-respostas.md) | solução | Escopo do cache com empresa, versão do índice e dia; resposta pessoal não é cacheada |
| [0002](docs/adr/0002-invalidacao-de-derivados.md) | solução | Índice e caches mudam na mesma transação que a base |
| [0003](docs/adr/0003-prompt-com-prefixo-estavel.md) | software | Manual fixo primeiro; data, pergunta e contexto depois |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil.md) | solução | Uma política em código na publicação, no contexto e na saída |
| [0005](docs/adr/0005-politica-de-telemetria.md) | corporativa | Captura por ambiente na aplicação, redação no Collector |
| [0006](docs/adr/0006-regras-do-gate.md) | solução | Comparação item a item, sem tolerância a falha |
