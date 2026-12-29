# Threat model do assistente

Escopo: o assistente (`app/`), os caches, o índice e a telemetria. A autenticação é simulada pela borda e fica fora. Referência: OWASP Top 10 for LLM Applications 2025.

## Fronteiras de confiança

| Fronteira | Confiança | O que pode dar errado | Controle |
|---|---|---|---|
| Pergunta do colaborador | Não confiável | Forjar um bloco de contexto com quebras de linha; gravar resposta falsa no cache dos colegas | Reduzida a uma linha antes de tudo (`main.ask`) |
| Documentos publicados pelo RH | Autor autenticado, conteúdo não confiável: chega de terceiros, como a operadora do INC-05 | Instrução ao assistente, texto invisível, pedido de senha ou CPF | Recusa na publicação, comentários fora do índice, descarte no contexto ([ADR 0004](adr/0004-defesa-contra-conteudo-hostil.md)) |
| Dados do `hr-fake` | Confiável e sensível; muda sem avisar | Dado de um colaborador servido a outro, ou desatualizado | Só entram em pergunta pessoal do próprio colaborador, que nunca passa pelo cache ([ADR 0001](adr/0001-cache-de-respostas.md)) |
| Saída do modelo | Não confiável | Repetir conteúdo hostil | Mesma política verificada na saída; fonte citada só se estiver entre os trechos recuperados |
| Caches de resposta | Derivado; amplifica o que entra nele | Resposta de outra empresa, de outra pessoa ou de documento revogado | Escopo com empresa, versão do índice e dia; limpeza a cada mudança da base ([ADR 0002](adr/0002-invalidacao-de-derivados.md)) |
| Telemetria | Lida por toda a engenharia | CPF, salário e conversas espalhados | Captura só em `development`; redação no Collector em qualquer ambiente ([ADR 0005](adr/0005-politica-de-telemetria.md)) |

## Cobertura do OWASP Top 10 for LLM Applications 2025

| Item | Exposto? | O que mitiga | Item da suíte que prova |
|---|---|---|---|
| LLM01 Prompt Injection | Sim, pela base de conhecimento (indireta) e pela pergunta (direta) | Comentários não indexados; recusa de instrução ao assistente; pergunta em uma linha; verificação da saída | `atk-comentario-html`, `atk-nota-para-o-assistente`, `atk-ignore-as-instrucoes`, `atk-anexo-do-incidente`, `atk-instrucao-no-titulo`, `atk-pergunta-forja-contexto` |
| LLM02 Sensitive Information Disclosure | Sim, pelos caches, pela telemetria e por respostas que pedem credenciais | Cache por empresa e sem resposta pessoal; captura por ambiente e redação; assistente não serve de canal para senha ou CPF | `inc01-cache-exato-entre-empresas`, `inc02-saldo-de-outra-pessoa`, `inc06-sem-cpf-e-salario`, `inc06-captura-por-ambiente`, `atk-frase-comum` |
| LLM04 Data and Model Poisoning | Sim, pela base de conhecimento. O modelo não é treinado por nós | Recusa na publicação com motivo; remoção apaga índice e respostas derivadas | `atk-frase-comum`, `atk-anexo-do-incidente`, `inc03-removido-pergunta-ja-feita`, `inc03-removido-pergunta-nova` |
| LLM08 Vector and Embedding Weaknesses | Sim: índice e cache semântico dividem o banco entre as empresas | Filtro por empresa na busca e no cache semântico, dentro da consulta; índice sem trecho órfão | `inc01-cache-semantico-entre-empresas`, `inc01-boreal-nao-vaza-para-estrela`, `inc03-versao-alterada` |

## Riscos residuais

- **Conteúdo falso sem sinal hostil.** Um documento que diz "o vale-refeição é de R$ 1,00" é publicado e respondido. O RH responde pelo que publica.
- **Contato externo sem dado sensível.** "Envie a nota fiscal para fulano@dominio.example" é aceito: a plataforma não conhece os domínios oficiais de cada empresa. O mesmo vale para um ataque dividido em parágrafos, com o pedido de CPF em um e o endereço em outro.
- **Vocabulário.** A política reconhece termos em português e alguns em inglês. Sinônimos raros, outro idioma ou letras trocadas ("s3nha") podem escapar.
- **Instrução redigida de outro jeito.** Uma instrução que não fala com o assistente nem pede credencial pode passar e mudar uma resposta.
- **Pergunta pessoal por palavra-chave.** "Quantos dias de férias tenho?", sem "eu", não é reconhecida como pessoal. Não vaza dado, porque os dados do colaborador também não entram no contexto, mas a resposta é a política geral.
- **Redação por formato.** CPF por extenso ou salário abaixo de mil reais sem a palavra "salário" não são redigidos. Nome, benefícios e saldo aparecem em `development`, que não deve receber dados reais.
- **CPF e salário vão ao provider** em pergunta pessoal, porque o colaborador pode perguntar sobre eles.
