# 0005. Capturar conteúdo por ambiente e redigir dado pessoal no Collector

- Status: aceita
- Data: 2026-12-28
- Nível: corporativa

## Contexto

[INC-06](../incidents/INC-06.md): os traces de produção guardavam a pergunta, o prompt com CPF e salário e a resposta, visíveis a toda a engenharia. O suporte precisa ver o que o assistente recebeu; o DPO precisa que o dado pessoal não se espalhe. Além disso, um único span por requisição não dizia em que etapa a resposta foi decidida, e a aplicação exportava direto para o Jaeger.

## Opções consideradas

1. Não capturar conteúdo em lugar nenhum. Atende ao DPO e deixa o suporte cego.
2. Redigir só na aplicação. Um atributo novo, criado por engano, volta a vazar.
3. Redigir só no Collector. A pergunta e a resposta continuariam em produção.
4. Capturar por ambiente na aplicação e redigir no Collector em todos.

## Decisão

Opção 4. As duas camadas protegem de coisas diferentes.

- **A aplicação decide o que capturar.** `APP_ENV=development` captura pergunta, mensagens e resposta; qualquer outro valor não captura. Só `telemetry.capture` grava conteúdo em span.
- **O Collector é a única saída para o Jaeger** e redige, em qualquer ambiente, CPF, número que segue a palavra "salário" e valores a partir de mil reais. Se a redação falhar, o lote é descartado.

Cada etapa tem o próprio span, e a chamada ao modelo segue as GenAI semantic conventions. O nível é corporativo porque a regra vale para qualquer sistema que envie traces a este backend.

## Consequências

- Em produção o suporte investiga por metadados: empresa, colaborador (só o identificador), origem, documentos recuperados, tokens. Para ver as mensagens, reproduz o caso em `development`.
- Valores legítimos a partir de mil reais aparecem como `[VALOR]`. Benefícios menores continuam legíveis.
- A redação é por formato: nome, benefícios e saldo de férias aparecem nos traces de `development`.
- O Collector é mais um serviço a operar. Se ele cair, os traces se perdem, mas o assistente continua respondendo.

## Evidência

- Itens `inc06-sem-cpf-e-salario`, `inc06-captura-por-ambiente` e `inc06-span-por-etapa`: falham na baseline e passam agora. O CI roda os três também em `development`, onde a redação é exercitada de verdade.
- `docker compose config` mostra a aplicação exportando para `http://otel-collector:4318`.
