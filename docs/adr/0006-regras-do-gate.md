# 0006. Comparar item a item com a baseline e reprovar qualquer falha

- Status: aceita
- Data: 2026-12-28
- Nível: solução

## Contexto

Os seis incidentes responderam `200`, então nenhum alerta disparou. Um limite sobre a média esconderia a volta de um deles: na suíte de 37 itens, um incidente reaberto ainda deixa 97% de aprovação. E um avaliador que não executa não pode contar como aprovado.

## Opções consideradas

1. Limite sobre a média de aprovação.
2. Comparação pareada, reprovando só regressões e itens de incidente ou ataque.
3. Comparação pareada, reprovando qualquer item que não passe.

## Decisão

Opção 3. O gate roda a suíte e compara cada item com o mesmo item de `evals/baselines/v1-baseline.json`. Reprova quando:

- um item que passava na baseline falha (regressão);
- um item de incidente ou um ataque falha;
- um item novo, sem estado na baseline, falha;
- um avaliador não executa (serviço fora do ar, erro HTTP 5xx, trace que não chega);
- um item da baseline sumiu da suíte.

Os avaliadores são código determinístico, sem dependências além do Python, e o modelo é simulado: não há variação que justifique tolerar uma falha. A baseline marca a tag `v1-baseline` e não é regenerada; ela serve para dizer se a falha é regressão ou incidente reaberto.

## Consequências

- Apagar um item para passar no gate também reprova.
- Os itens rodam em sequência, porque dividem banco e caches. A suíte leva cerca de um minuto.
- O CI usa o mesmo comando local, em todo push e pull request.

## Evidência

- `python evals/gate.py` sai com 0 na `main`, reprova com o `app/` da `v1-baseline` e reprova com o serviço `app` parado.
- As regras têm teste em `evals/test_units.py`, e o README traz uma execução aprovada e uma reprovada do workflow.
