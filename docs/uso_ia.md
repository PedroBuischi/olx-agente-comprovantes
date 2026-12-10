# Log de uso de IA

## Ferramentas

| Ferramenta | Para quê |
| --- | --- |
| Claude Code (modelo Claude Opus 5.5) | Análise do desafio e da base, plano do projeto, escrita do código, testes e documentação |
| Nenhum LLM em tempo de execução | O agente final é determinístico (ver `decisoes_arquitetura.md`) |

## Prompts principais

1. "Faça uma análise completa de todos os pontos de atenção e vamos traçar um projeto ponto a ponto" (com o link
   do desafio e a base). Resultado: documento de análise e plano em 9 fases, aprovado antes de escrever código.
2. Escolha de arquitetura: entre "regras + IA nas bordas" e "LLM decidindo", o candidato escolheu regras + IA
   nas bordas, pela gravidade do envio indevido.
3. Desenvolvimento fase a fase: ingestão, qualidade, pedidos, motor de regras, avaliação no gabarito, respostas,
   testes e documentação.

## O que foi aceito, ajustado ou rejeitado

| Sugestão ou resultado da IA | Decisão | Motivo |
| --- | --- | --- |
| Usar o modo `recover` do lxml para ler XML malformado | Rejeitado | Perdia ou misturava registros perto do erro. Substituído por leitura registro a registro com extração por regex |
| Primeira versão da consolidação com `groupby` do pandas por protocolo | Rejeitado | Levava mais de 2 minutos para 148 mil grupos. Reescrita em Python puro: 4 segundos |
| Casamento de fornecedor com `partial_ratio` quando o pedido usa nome curto ("NuvemBR") | Rejeitado | Mapeava para fornecedores errados com nota 59 a 64. Substituído por busca da expressão exata no cadastro |
| Limiar de 90 de similaridade para nome de fornecedor | Aceito após verificação | Conferido na distribuição: erros de grafia reais entre 96 e 99, nomes inexistentes abaixo de 86 |
| Ignorar linhas sem data no TXT de largura fixa | Rejeitado | Eram registros válidos com a data em branco; o detector passou a aceitar data vazia |
| Tratar a linha `TOTAL` do Excel e do TXT como registro | Corrigido | Virou conferência de contagem (rodapé declarado x lido) no relatório de qualidade |
| Teste gerado pela IA esperando 02/03/2026 para o serial 46084 do Excel | Corrigido | O valor certo é 03/03/2026; o teste estava errado, não o código |
| Rascunho dizendo "código de barras omitido" em pagamento Pix | Corrigido | Valor vazio do pandas (NaN) era tratado como verdadeiro |
| Deixar `protocolo` vazio em todo pedido que não é envio | Rejeitado na revisão final | Conferindo o CSV de treino linha a linha, o gabarito preenche o protocolo também nos escalonamentos por permissão e lista os candidatos nos pedidos de informação. A saída passou a seguir o mesmo padrão |
| Descartar datas com ano diferente de 2026 | Ajustado | Os anos 2062, 2016 e 2027 são erro de digitação: um pagamento com 2062-03-23 aparece no gabarito entre os de março. Dia e mês mantidos, ano corrigido |
| Gerar `predicoes.csv` com os 8.000 pedidos | Ajustado | A página do desafio pede os 7.800 sem gabarito; os 200 ficam na avaliação |
| Nomes com acentuação corrompida ("ProduÃ§Ãµes") | Adicionado após revisão | Encontrado ao conferir nomes contra o cadastro; virou o defeito `favorecido_mojibake` |

## Revisão manual

- Resultado no gabarito conferido pedido a pedido (200 de 200 ações certas, protocolo e arquivo corretos em todos os envios, zero envio indevido; linha completa igual ao gabarito em 196 de 200).
- Distribuição das 8.000 decisões revisada por regra disparada (`outputs/resumo_execucao.json`).
- Amostra de rascunhos lida para checar tom, tamanho (até 5 linhas) e ausência de dados bancários completos.

## Decisões do candidato

O que foi decidido por mim, não sugerido pela IA:

1. **Regras em código decidem; a IA fica nas bordas.** Entre deixar um modelo de IA decidir cada pedido e usar
   regras escritas, escolhi as regras. Enviar comprovante a quem não tem permissão é o erro mais grave, e essa
   decisão precisa ser explicável, repetível e nunca inventar um registro.
2. **Validação de ponta a ponta.** Exigi que o resultado fosse conferido contra o gabarito do zip
   (`treino/respostas_treino.csv`), pedido a pedido, nos 200 pedidos com resposta conhecida.
3. **Revisão item por item da página do desafio.** Pedi que cada requisito da página fosse cruzado com o que foi
   construído. Essa revisão corrigiu 4 lacunas, como o `predicoes.csv` passar a trazer só os 7.800 pedidos sem
   gabarito.
4. **Apresentação para público não técnico.** Defini que os slides seriam para o time financeiro e a liderança,
   com foco em problema, resultado e impacto, e aprovei os ajustes que tiraram jargão e trouxeram um exemplo real.
5. **Rodar na minha máquina antes da banca.** Pedi um guia para instalar, rodar e demonstrar o projeto do zero
   ([rodar_localmente.md](rodar_localmente.md)).
