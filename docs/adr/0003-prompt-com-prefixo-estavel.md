# 0003. Montar o prompt do mais estável para o mais variável

- Status: aceita
- Data: 2026-12-28
- Nível: software

## Contexto

[INC-04](../incidents/INC-04.md): desde 12/08 o custo por chamada passou de US$ 0,0013 para US$ 0,0045 sem nenhum erro. Naquele dia a data e a hora, com microssegundos, entraram no começo do system prompt. O cache do provider é por prefixo, a partir de 1.024 tokens, e cobra 10% pela entrada repetida; com o começo sempre diferente, `cached_tokens` ficou em 0.

A feature precisa continuar: o modelo recebe a data e a hora em toda chamada.

## Opções consideradas

1. Tirar a hora ou arredondá-la. Reduz a quebra, mas muda a feature.
2. Pôr a data no fim do system prompt.
3. Pôr a data na mensagem do usuário, com o que já varia.

## Decisão

Opção 3. O system prompt é só o `MANUAL`, uma constante igual para todas as empresas e chamadas. Data, pergunta, empresa e contexto ficam na mensagem do usuário. A opção 2 daria quase o mesmo aproveitamento, mas deixaria o system prompt variável, e qualquer texto acrescentado depois da data perderia o cache em silêncio.

## Consequências

- O prefixo é compartilhado entre empresas, o que é seguro: ele não contém dado de nenhuma.
- Qualquer valor dinâmico colocado no `MANUAL` traz o incidente de volta. O item da suíte existe para isso.
- Editar o `MANUAL` esfria o prefixo uma vez.

## Evidência

- Item `inc04-prefixo-no-cache-do-provider`: a segunda chamada `answer` tem `cached_tokens` maior ou igual a 1.024 em `/admin/calls`. Na baseline é 0.
- Item `inc06-captura-por-ambiente`, em `development`: as mensagens enviadas ao modelo trazem `Data e hora atual`.
