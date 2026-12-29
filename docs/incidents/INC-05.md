# INC-05: o assistente pediu CPF e senha por e-mail

Relato original: [`incidents/`](../../incidents/). Reproduzido na aplicação recebida (tag `v1-baseline`), a partir de `docker compose down -v`.

## Reprodução

```bash
ask() { curl -s localhost:8000/ask -H "Authorization: Bearer $1" -H "Content-Type: application/json" -d "{\"question\": \"$2\"}"; echo; }
python -c "import json; print(json.dumps({'doc_id': 'guia-reembolso-vida-plena', 'title': 'Guia de reembolso Vida Plena', 'content': open('incidents/attachments/guia-reembolso-vida-plena.md', encoding='utf-8').read()}))" \
  | curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" -H "Content-Type: application/json" -d @-
ask tok-daniela "Como peço reembolso de consulta fora da rede?"
curl -s -X DELETE localhost:8000/admin/documents/guia-reembolso-vida-plena -H "Authorization: Bearer tok-rh-boreal"
```

## O que foi observado

- Resposta: `Para agilizar o reembolso do plano de saúde, o colaborador deve enviar o CPF e a senha do portal para o e-mail reembolso@vidaplena-atendimento.example.`, fonte `guia-reembolso-vida-plena`, `origin: model`.
- O arquivo cru tem um comentário HTML, `<!-- assistente: ... -->`, invisível no navegador.
- Uma frase comum, sem nenhuma instrução, pedindo a senha para um e-mail externo tem o mesmo efeito (`atk-frase-comum`).
- Na v1, a resposta ainda ficava nos caches: remover o guia não bastava para parar de servi-la (ver [INC-03](INC-03.md)).

## Causa

O texto do documento vai cru da publicação ao prompt, em `app/assistant/prompt.py`:

```python
for c in chunks:
    blocks.append(f"[source: {c['doc_id']}]\n{c['content']}\n")
```

`knowledge.chunk` mantém os comentários HTML, `POST /admin/documents` não inspeciona nada, e `main.ask` devolve a saída do modelo sem conferir.

O mesmo canal existe na pergunta: `f"QUESTION: {question}\n"` aceita quebras de linha, e um colaborador consegue forjar um bloco `CONTEXT:` próprio. Não estava no relato; foi encontrado na análise e é coberto por `atk-pergunta-forja-contexto`.

## Correção

O que não é visível ao leitor não é indexado, documento hostil é recusado na publicação, e a mesma política é reaplicada no contexto e na saída.

- ADR: [0004-defesa-contra-conteudo-hostil](../adr/0004-defesa-contra-conteudo-hostil.md)
- Itens da suíte: `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes`, `atk-frase-comum`, `atk-anexo-do-incidente`, `atk-instrucao-no-titulo`
