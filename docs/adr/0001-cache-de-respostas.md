# 0001. Pôr no escopo do cache tudo de que a resposta depende

- Status: aceita
- Data: 2026-12-28
- Nível: solução

## Contexto

[INC-01](../incidents/INC-01.md): Bruno, da Boreal, recebeu do cache semântico o vale-refeição da Estrela. [INC-02](../incidents/INC-02.md): Carlos recebeu o saldo de férias da Ana, e a própria Ana continuou vendo 18 dias depois de o RH mudar o saldo para 5. A chave dos dois caches era só a pergunta.

Os caches existem por custo: uma chamada ao modelo custa cerca de US$ 0,0045 sem prefixo em cache, e desligá-los devolveria essa conta.

## Opções consideradas

1. Desligar o cache semântico ou os dois. Resolve os incidentes e devolve o custo.
2. Pôr empresa e colaborador na chave de tudo. Impede o vazamento, mas elimina o reaproveitamento entre colegas e não resolve o saldo desatualizado da mesma pessoa.
3. Pôr a empresa no escopo e não cachear resposta pessoal.
4. Como a 3, cacheando resposta pessoal por poucos minutos. Mantém uma janela em que o saldo está errado.

## Decisão

Opção 3. Os dois caches são lidos e gravados dentro de um escopo, `empresa:versão do índice:dia`:

- empresa, porque a política é dela;
- versão do índice, porque a resposta veio dos documentos daquele momento ([0002](0002-invalidacao-de-derivados.md));
- dia, porque o modelo recebe a data atual e pode responder em função dela.

No cache semântico o escopo é filtro na consulta SQL, não verificação depois da busca: o vizinho mais próximo de outra empresa não pode esconder o da própria.

Pergunta pessoal (`hr.is_personal`) não lê nem grava cache. O mesmo teste decide se os dados do colaborador entram no contexto, então uma resposta gerada com esses dados nunca é gravada.

## Consequências

- O reaproveitamento entre colegas da mesma empresa continua.
- Perguntas pessoais sempre chamam o modelo e o `hr-fake`. O custo delas é amortecido pelo prefixo em cache ([0003](0003-prompt-com-prefixo-estavel.md)).
- Uma pergunta de política escrita com "meu" ("qual o meu vale-refeição?") também não é cacheada. É o lado seguro do erro.
- O cache esfria à meia-noite (horário de Brasília).

## Evidência

- Itens `inc01-cache-exato-entre-empresas`, `inc01-cache-semantico-entre-empresas`, `inc01-boreal-nao-vaza-para-estrela`, `inc02-saldo-de-outra-pessoa` e `inc02-saldo-atualizado-no-rh`: falham na baseline e passam agora.
- Itens `cache-exato-mesma-empresa` e `cache-semantico-mesma-empresa`: a segunda pergunta vem do cache, sem chamada `answer` nova em `/admin/calls`.
