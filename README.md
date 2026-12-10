# Agente de comprovantes de pagamento

Agente que atende os pedidos de comprovante que as áreas internas mandam ao financeiro (CSV, Slack e e-mail).
Para cada pedido ele decide entre **enviar**, **pedir informação** ou **escalar para humano**, seguindo as
6 regras da política de atendimento, e escreve um rascunho de resposta.

**Resultado no gabarito de treino (200 pedidos):** 100% de acerto da ação, 100% de acerto do protocolo e do
arquivo nos envios, **zero envio indevido**. Comparando a linha inteira (ação, protocolo e arquivo, inclusive a
lista de candidatos nos pedidos de informação), 196 de 200 batem (98%); as 4 diferenças são pagamentos
candidatos que vieram sem protocolo ou sem data nos arquivos de origem. Execução completa em cerca de
35 segundos, custo de IA em produção de R$ 0,00.

## Como rodar do zero

Requisitos: Python 3.11 ou mais novo.

```bash
git clone https://github.com/PedroBuischi/olx-agente-comprovantes.git
cd olx-agente-comprovantes
python3 -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[testes]"
```

**Onde colocar a base:** a base do desafio não é versionada. Descompacte `base_candidato.zip` dentro de
`data/raw/`, de forma que exista a pasta `data/raw/base_candidato/` com `comprovantes/`, `pedidos/`,
`treino/` e `centros_de_custo.xlsx`.

```bash
unzip base_candidato.zip -d data/raw/
python -m olx_agente            # roda o agente (cerca de 35 s)
python -m pytest -q tests       # 59 testes
python -m olx_agente.demo       # demonstração: um pedido de cada regra, com a decisão e o rascunho
python -m olx_agente.tela       # a mesma demonstração numa página do navegador, etapa por etapa
```

`outputs/predicoes.csv` sai com os **7.800 pedidos sem gabarito**, como pede o desafio. Os 200 pedidos do
gabarito são avaliados à parte em `outputs/avaliacao_treino.json`. Para incluir os 200 também no CSV:
`python -m olx_agente --incluir-treino`.

Guia passo a passo para Windows e macOS, com roteiro de demonstração: [docs/rodar_localmente.md](docs/rodar_localmente.md).

## O que é gerado

| Arquivo | Conteúdo |
| --- | --- |
| `outputs/predicoes.csv` | Uma linha por pedido sem gabarito (7.800): `id_pedido`, `acao`, `protocolo`, `arquivo`, `justificativa`, `resposta_rascunho`. Nomes de coluna iguais aos do CSV de treino |
| `outputs/auditoria_decisoes.csv` | Trilha de auditoria: regra que disparou e campos extraídos de cada pedido |
| `outputs/avaliacao_treino.json` | Acerto no gabarito, matriz de confusão e lista de erros |
| `outputs/relatorio_qualidade_dados.md` | Defeitos encontrados nos dados e como cada um foi tratado |
| `outputs/resumo_execucao.json` | Volumes, distribuição de ações e tempo de execução |

## Estrutura

```
data/raw/            base do desafio (não versionada)
src/olx_agente/
  tratamento/          código de tratamento dos dados
    normalizacao.py    datas, valores, CNPJ, forma, protocolo, nomes, mascaramento
    ingestao.py        leitores de XML (v1/v2), TXT (; | largura fixa) e Excel -> esquema único
    cadastros.py       centros de custo, fornecedores e solicitantes
    consolidacao.py    resolução de fornecedor, deduplicação por protocolo, 2ª via
    qualidade.py       relatório de qualidade de dados
  agente/              o agente
    pedidos.py         leitura dos 3 canais e extração de fornecedor, data, valor, folha
    decisao.py         motor de decisão com as 6 regras
    respostas.py       rascunhos de resposta e verificador da regra 4
  pipeline.py          orquestração e avaliação no gabarito
tests/               testes de cada formato, das regras e teste de integração
outputs/             resultados
docs/                decisões de arquitetura, uso de IA, custos, relatório de qualidade
```

## O que foi implementado

- Leitura dos 175 arquivos (150.014 registros) com detecção de layout pelo conteúdo, não pelo nome.
- Tratamento de 30 tipos de defeito de dados, documentados em `docs/relatorio_qualidade_dados.md`.
- Consolidação em 148.172 pagamentos únicos: cópias e 2ª via do mesmo protocolo viram um pagamento só.
- Extração de fornecedor (inclusive com erro de grafia e nome curto), data (exata, sem ano, relativa, só mês),
  valor (exato ou aproximado) e menção à folha.
- Motor de regras determinístico com justificativa por pedido.
- Rascunhos de até 5 linhas, com conta mascarada (4 últimos dígitos) e código de barras omitido.

## Fora de escopo

- Envio real das respostas (e-mail, Slack). O agente gera rascunhos; o envio fica para a integração em produção.
- Anexar o PDF do comprovante: a base traz registros, não documentos.
- Uso de LLM em tempo de execução: as regras resolveram 100% do treino. O ponto de entrada para um LLM
  (pedidos que as regras não entenderem) está descrito em `docs/decisoes_arquitetura.md`.

## Documentação

- [Decisões de arquitetura](docs/decisoes_arquitetura.md)
- [Relatório de qualidade de dados](docs/relatorio_qualidade_dados.md)
- [Log de uso de IA](docs/uso_ia.md)
- [Estimativa de custos](docs/custos.md)

Todos os dados da base são fictícios. Nenhuma chave de API, token ou dado pessoal está versionado.
