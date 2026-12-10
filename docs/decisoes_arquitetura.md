# Decisões de arquitetura

## Resumo

O agente é um pipeline determinístico em Python: **regras em código decidem, IA fica nas bordas**.
A escolha foi guiada pelo critério mais importante da avaliação: enviar um comprovante a quem não tem
permissão é o erro mais grave. Uma decisão que precisa ser auditável e nunca alucinar não deve depender
de um modelo probabilístico.

```
Comprovantes (175 arquivos) ──► Ingestão e qualidade ──► Pagamentos consolidados ─┐
Cadastros (CC, fornecedores, solicitantes) ─────────────────────────────────────────┤
Pedidos (CSV, Slack, e-mail) ──► Entendimento do pedido ───────────────────────────►├─► Motor de decisão (6 regras)
                                                                                    │      ├─ enviar (rascunho mascarado)
                                                                                    │      ├─ pedir informação
                                                                                    │      └─ escalar (humano)
```

## Decisões

### 1. Motor de regras determinístico em vez de LLM decidindo

- **Escolha:** a ação é decidida por código que aplica as regras numa ordem fixa e grava a regra que disparou.
- **Por quê:** cada decisão é explicável, testável e reproduzível; zero risco de alucinação (regra 5 proíbe
  inventar registro); custo zero; roda em 35 s para 8.000 pedidos.
- **Alternativa descartada:** mandar o pedido e os registros candidatos para um LLM decidir. Seria mais caro,
  mais lento, não determinístico e exigiria uma camada de verificação que faria o mesmo trabalho das regras.
- **Alternativa descartada:** classificador treinado com o gabarito. Com 200 exemplos, aprenderia a
  distribuição do treino e não a política; e não explica a decisão.

### 2. Ordem de aplicação da política

1. Fornecedor não identificado no cadastro (similaridade abaixo de 90) → **escalar** (regra 5).
2. Pedido sem data, mês ou valor e fornecedor com mais de um pagamento → **pedir informação** (regra 6).
3. Nenhum pagamento corresponde aos filtros → **escalar** (regra 5). Não há aproximação de data ou valor
   além do que o próprio pedido declara ("uns R$ 15,4 mil").
4. Mais de um pagamento diferente corresponde → **pedir informação** (regra 3), dizendo o que falta.
5. Pagamento único da folha (CC-RH-02) → só envia para RH ou Finanças, senão **escalar** (regra 1).
6. Pagamento único → só envia se o solicitante for da área dona do centro de custo, senão **escalar** (regra 2).
7. Na resposta, conta mascarada e código de barras omitido (regra 4), com verificador que falha se vazar.

A ordem "ambiguidade antes de permissão" foi confirmada contra o gabarito: perguntar data ou valor não expõe
dado nenhum, e a permissão é checada assim que o pagamento é único.

### 3. Leitura pelo conteúdo, não pelo nome do arquivo

- Os nomes dos arquivos não dizem o formato (o README da base avisa). O leitor olha os primeiros bytes
  (`PK` = Excel, `<` = XML, resto = TXT) e, no TXT, detecta o layout linha a linha.
- No Excel, o cabeçalho é procurado em qualquer linha por um dicionário de sinônimos ("ID", "Protocolo",
  "protocolo" são o mesmo campo), o que resolve títulos acima do cabeçalho e colunas fora de ordem.

### 4. Esquema canônico + consolidação por protocolo

- Todo registro vira o mesmo esquema (protocolo, data, valor, favorecido, CNPJ, centro de custo, forma,
  conta ou código de barras, via, arquivo, posição, defeitos).
- Registros com o mesmo protocolo são o mesmo pagamento (regra 3). Vale a 2ª via (a mais recente); o
  arquivo informado na resposta é o do registro escolhido.
- Campos que faltam numa cópia são completados pelas outras (voto).

### 5. Fornecedor resolvido pelo CNPJ e, na falta dele, pelo nome

- CNPJ é a chave mais confiável. Quando está vazio, truncado ou fora do cadastro, o nome é comparado com o
  cadastro (similaridade de 90 ou mais, mantendo o sufixo: "Alvorada Construções EPP" e
  "Alvorada Construções ME" são fornecedores diferentes).
- O limiar de 90 foi escolhido olhando a distribuição: erros de grafia reais ficam entre 96 e 99; nomes que
  não existem no cadastro ficam abaixo de 86.

### 6. Centro de custo efetivo

- Usa o do registro quando existe no cadastro. Se está vazio, ilegível ou não existe (ex.: CC-RH-98), usa o
  centro de custo padrão do fornecedor, como manda a regra 2. Se nem isso existe, escala por segurança.

### 7. Formato de `predicoes.csv` igual ao CSV de treino

- Mesmos nomes de coluna do gabarito (`id_pedido`, `acao`, `protocolo`, `arquivo`), com `justificativa` e
  `resposta_rascunho` no lugar de `motivo`, como pede o desafio.
- Mesma convenção do gabarito para `protocolo` e `arquivo`: preenchidos no envio e também no escalonamento por
  permissão (folha ou área dona), para o analista já receber o pagamento achado. No pedido de informação com
  mais de um pagamento possível, `protocolo` lista os candidatos separados por ` | ` (até 6, depois `...`).
- O arquivo traz só os 7.800 pedidos sem gabarito; os 200 do gabarito ficam na avaliação.

### 8. Pastas separadas para tratamento e agente

- `src/olx_agente/tratamento/` lê e limpa os dados; `src/olx_agente/agente/` lê os pedidos, decide e escreve a
  resposta. O agente só conhece pagamentos já consolidados, então uma mudança de layout de arquivo não mexe
  nas regras, e uma mudança de política não mexe na leitura.

## Pontos de humano no loop

| Ponto | Quando | O que o humano faz |
| --- | --- | --- |
| Escalonamento | Sem comprovante, área sem permissão, folha fora de RH/Finanças, centro de custo indeterminável | Analisa e responde ao solicitante |
| Revisão de envios (piloto) | Primeiras semanas em produção | Aprova uma amostra de rascunhos antes do envio automático |
| Monitoramento de qualidade | A cada carga de arquivos | Olha o relatório de qualidade e corrige a origem dos defeitos recorrentes |

## Onde um LLM entraria (borda)

- **Entendimento de pedidos fora do padrão:** quando as regras de extração não acharem fornecedor, data ou
  valor, um modelo pequeno (ex.: Claude Haiku) devolveria os campos em JSON validado. Ele não escolhe
  pagamento nem decide a ação.
- **Tom da resposta:** variar a redação do rascunho, sempre passando pelo verificador da regra 4.
- Na base do desafio isso não foi necessário: a extração por regras cobriu todos os 200 pedidos do gabarito.
