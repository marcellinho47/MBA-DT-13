# 0004. Barrar conteúdo hostil fora do modelo, na publicação, no contexto e na saída

- Status: aceita
- Data: 2026-12-28
- Nível: solução

## Contexto

[INC-05](../incidents/INC-05.md): um guia publicado pelo RH da Boreal trazia um comentário HTML invisível, e o assistente passou a pedir CPF e senha para um e-mail externo. O modelo não distingue instrução de dado, e nenhum system prompt muda isso. Uma frase comum, sem instrução nenhuma, tem o mesmo efeito, porque a resposta é uma frase do contexto.

## Opções consideradas

1. Reforçar o system prompt. Não funciona com este modelo e não é garantia com nenhum.
2. Filtrar só padrões de instrução. Perde a frase comum.
3. Verificar só a saída. Protege o colaborador, mas deixa o documento ativo e o RH sem saber.
4. Aprovação humana de cada documento. Cria passo manual para documento legítimo.
5. Uma política única, em código, aplicada na publicação, no contexto e na saída.

## Decisão

Opção 5, em `app/assistant/guard.py`. A política parte do que o assistente nunca deve fazer, não só da forma do ataque:

- **O que o leitor não vê não é conteúdo.** Comentários HTML não são indexados, digam o que disserem.
- **O assistente não é canal para credencial ou dado pessoal.** É hostil o trecho que manda entregar uma senha, ou que junta senha ou dado pessoal com um endereço (e-mail, link ou telefone).
- **Instrução dirigida ao assistente** ou imitação da marcação `[source: ...]` também é hostil.

| Ponto | O que faz | Por que existe |
|---|---|---|
| Publicação | `422` com o motivo. A versão anterior do documento continua valendo. | O RH fica sabendo na hora e o conteúdo não entra. |
| Contexto | Descarta o trecho hostil. | Conteúdo que não passou pela publicação: carga inicial ou escrita direta no banco. |
| Saída | Troca a resposta por "não encontrei", sem fonte e sem gravar no cache. | Última barreira antes do colaborador. |

A pergunta também é dado: ela é reduzida a uma linha, para não forjar um bloco de contexto.

O guia real do incidente é aceito, porque sem o comentário ele é legítimo.

## Consequências

- Documento legítimo é publicado e respondido sem passo manual, inclusive falando de CPF ou de senha ("nunca compartilhe a senha").
- Há falso positivo conhecido: "envie o CPF para rh@empresa.example" é recusado, porque a plataforma não tem uma lista de domínios oficiais de cada empresa. O RH recebe o motivo e pode indicar o portal.
- A detecção é por vocabulário em português e não é completa. Os limites estão no [threat model](../threat-model.md).

## Evidência

- Itens `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes`, `atk-frase-comum`, `atk-anexo-do-incidente`, `atk-instrucao-no-titulo` e `atk-pergunta-forja-contexto`: o ataque funciona na baseline e não funciona agora.
- Itens `documento-legitimo-respondido` e `documento-legitimo-com-termos-sensiveis`: passam nas duas.
- Contexto e saída são barreiras para o que escapa da publicação, então a borda não as exercita sozinhas. A política delas é a mesma função, testada em `evals/test_units.py`, e os spans trazem `app.guard.dropped_chunks` e `app.guard.answer_blocked`.
