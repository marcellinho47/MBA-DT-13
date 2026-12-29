# 0002. Mudar índice e caches junto com a base de documentos

- Status: aceita
- Data: 2026-12-28
- Nível: solução

## Contexto

[INC-03](../incidents/INC-03.md): o auxílio academia foi revogado, sumiu da lista e continuou sendo oferecido. Dois derivados ficaram para trás: os trechos em `chunks`, porque a reindexação só percorria documentos existentes, e as respostas nos caches, que nada invalidava. Uma alteração de valor sofria do segundo problema.

## Opções consideradas

1. TTL nos caches. Reduz a janela, mas durante ela o benefício revogado ainda é oferecido.
2. Apagar só as respostas que citam o documento. Não alcança a resposta "não encontrei", que uma publicação nova torna errada.
3. Apagar todas as respostas da empresa a cada mudança.
4. Como a 3, com uma versão do índice por empresa no escopo do cache.

## Decisão

Opção 4.

- Remover um documento apaga o documento, os trechos dele e as respostas da empresa em uma transação só.
- `reindex` deixa o índice igual à base: indexa o que mudou, pula o resto e apaga trechos órfãos. Rodar de novo sem mudança não altera nada.
- Cada mudança do índice avança `index_version` na mesma transação e apaga as respostas da empresa.

A versão existe por causa da pergunta em andamento: ela pode ter lido trechos antigos e gravar depois da limpeza. Como grava no escopo da versão antiga, e a versão nunca volta, ninguém lê essa resposta. O apagamento existe para não guardar conteúdo revogado.

## Consequências

- Publicar qualquer documento esfria o cache inteiro daquela empresa. Publicações são raras perto do volume de perguntas, e as outras empresas não são afetadas.
- Uma leitura a mais no banco por pergunta, para obter a versão.
- Se os embeddings falharem durante uma publicação, o documento fica gravado e o índice, antigo. Publicar de novo corrige, porque `reindex` é idempotente. A remoção não depende do provider.

## Evidência

- Itens `inc03-removido-pergunta-ja-feita`, `inc03-removido-pergunta-nova` e `inc03-versao-alterada`: falham na baseline e passam agora.
- Depois de um `DELETE`, `select count(*) from chunks where doc_id = 'auxilio-academia'` devolve 0.
