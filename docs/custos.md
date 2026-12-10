# Estimativa de custos

## Custo do exercício

| Item | Custo |
| --- | --- |
| APIs de IA chamadas pelo agente em execução | R$ 0,00 (o agente não chama LLM) |
| Infraestrutura para rodar o pipeline | R$ 0,00 (roda em notebook comum, cerca de 35 s para 8.000 pedidos) |
| Assistente de IA usado no desenvolvimento (Claude Code, dentro da assinatura Claude do candidato) | Sem cobrança por token; custo é o da assinatura já existente |

Total atribuível ao exercício: **R$ 0,00 de API**.

## Projeção de produção

Premissas (base: os 8.000 pedidos da base chegaram entre 02/11 e 27/11/2026):

- Volume: 8.000 pedidos por mês.
- Câmbio de referência: R$ 5,50 por US$ (ajustar para o câmbio do dia).
- Preços de API por milhão de tokens (tabela da Anthropic, novembro de 2026):
  Claude Haiku 5.5 US$ 0,10 entrada / US$ 0,50 saída; Claude Sonnet 5.5 US$ 2,00 / US$ 10,00.

| Cenário | O que usa LLM | Tokens por chamada (entrada / saída) | Custo mensal estimado |
| --- | --- | --- | --- |
| A. Atual (só regras) | Nada | 0 | US$ 0 (R$ 0) |
| B. LLM na borda, extração | 5% dos pedidos (400/mês) que as regras não entenderem, com Haiku 5.5 | 1.000 / 150 | US$ 0,07 (cerca de R$ 0,40) |
| C. LLM para redigir todas as respostas | 8.000 rascunhos com Haiku 5.5 | 800 / 150 | US$ 1,24 (cerca de R$ 7) |
| D. Mesmo que C, com Sonnet 5.5 | 8.000 rascunhos | 800 / 150 | US$ 24,80 (cerca de R$ 136) |

Infraestrutura: um job agendado (container pequeno ou função serverless) que roda a cada carga de arquivos.
Custo típico de poucos reais por mês; o maior custo real é integração (Drive, Slack, e-mail) e manutenção.

## Ideias de otimização

1. **Manter a decisão em regras.** É o que garante custo zero por pedido e zero alucinação; LLM só onde a regra falha.
2. **Cache dos pagamentos consolidados.** Reprocessar só os arquivos novos em vez dos 175 a cada execução.
3. **Prompt caching e Batch API** se o cenário B ou C for adotado: o prompt fixo (política e formato) vai para
   cache, e pedidos não urgentes vão em lote com 50% de desconto.
4. **Corrigir a origem dos dados.** O relatório de qualidade aponta os sistemas que mais geram defeitos;
   corrigir na origem reduz escalonamentos e tempo humano, que é o custo dominante.
