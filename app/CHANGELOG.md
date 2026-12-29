# Changelog do assistente

## 2026-12-28
- INC-01 e INC-02: o cache de respostas passa a valer por empresa, versão do índice e dia. Perguntas pessoais não usam cache.
- INC-03: remover ou alterar um documento atualiza o índice e descarta as respostas guardadas da empresa.
- INC-04: a data e a hora saem do início das instruções e vão para a mensagem do usuário. O modelo continua recebendo as duas.
- INC-05: documento com conteúdo hostil é recusado na publicação (422 com o motivo). A mesma política vale no contexto e na saída.
- INC-06: traces por etapa, exportados pelo OpenTelemetry Collector. Conteúdo só é capturado em `development`.

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
