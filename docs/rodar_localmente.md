# Rodar na sua máquina e demonstrar para a banca

Tempo total: cerca de 5 minutos na primeira vez. A execução do agente leva uns 35 segundos.

## 1. Pré-requisitos

- **Python 3.11 ou mais novo.** Confira com `python --version` (Windows) ou `python3 --version` (macOS/Linux).
  Se não tiver: baixe em https://www.python.org/downloads/ e, no Windows, marque "Add Python to PATH" no
  instalador.
- **Git**, para clonar o repositório (ou baixe o ZIP pelo botão "Code > Download ZIP" no GitHub).
- O arquivo **`base_candidato.zip`** que a OLX enviou.

## 2. Instalar

macOS ou Linux:

```bash
git clone https://github.com/PedroBuischi/olx-agente-comprovantes.git
cd olx-agente-comprovantes
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[testes]"
```

Windows (PowerShell):

```powershell
git clone https://github.com/PedroBuischi/olx-agente-comprovantes.git
cd olx-agente-comprovantes
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[testes]"
```

Se o PowerShell bloquear o `Activate.ps1`, rode antes `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## 3. Colocar a base (não vai para o GitHub)

Descompacte `base_candidato.zip` dentro de `data/raw/`. O resultado tem que ser:

```
data/raw/base_candidato/
  comprovantes/   pedidos/   treino/   centros_de_custo.xlsx   ...
```

macOS/Linux: `unzip base_candidato.zip -d data/raw/`
Windows: botão direito no zip > "Extrair tudo..." > escolha a pasta `data\raw`.

A pasta `data/raw/` está no `.gitignore`: a base nunca é enviada ao repositório.

## 4. Rodar o agente

```bash
python -m olx_agente
```

Ao final aparece um resumo com volumes, ações e o acerto no gabarito. Os arquivos ficam em `outputs/`:
`predicoes.csv` (7.800 pedidos), `auditoria_decisoes.csv`, `avaliacao_treino.json`,
`relatorio_qualidade_dados.md` e `resumo_execucao.json`.

## 5. Rodar os testes

```bash
python -m pytest -q tests
```

Esperado: `55 passed` em cerca de 35 segundos (o teste de integração roda o pipeline inteiro na base real;
sem a base em `data/raw/`, ele é pulado e os outros 52 passam em menos de 1 segundo).

## 6. Demonstração ao vivo

Depois do passo 4, o comando `demo` mostra pedido a pedido: o texto que chegou, o que o agente entendeu, a
decisão, a regra que disparou, o rascunho de resposta e, quando o pedido está no gabarito, se acertou.

```bash
python -m olx_agente.demo                       # um exemplo de cada regra (6 pedidos)
python -m olx_agente.demo PED-0809              # um pedido específico
python -m olx_agente.demo --regra regra2_area_dona --n 3
```

Regras disponíveis em `--regra`: `envio_area_dona`, `regra1_folha`, `regra2_area_dona`,
`regra3_mais_de_um_pagamento`, `regra5_sem_comprovante`, `regra6_informacao_minima`.

Roteiro sugerido de 3 minutos, se a banca pedir para ver funcionando:

1. `python -m olx_agente` e mostrar o resumo: 150 mil registros lidos, 100% de acerto de ação, zero envio
   indevido.
2. `python -m olx_agente.demo --regra regra2_area_dona`: o erro mais grave (enviar para quem não pode) sendo
   barrado.
3. `python -m olx_agente.demo --regra envio_area_dona`: o rascunho com a conta mascarada (só os 4 últimos
   dígitos).
4. Abrir `outputs/predicoes.csv` no Excel e `docs/relatorio_qualidade_dados.md` no GitHub.

Dica: deixe o passo 4 já rodado antes da banca, assim a demonstração não depende dos 35 segundos.

## Problemas comuns

| Sintoma | Causa e solução |
| --- | --- |
| `No module named olx_agente` | O ambiente virtual não está ativo ou faltou `pip install -e .`. Ative o `.venv` e rode de novo |
| `FileNotFoundError ... base_candidato` | A base não está em `data/raw/base_candidato/`. Confira se não ficou `data/raw/base_candidato/base_candidato/` |
| Acentos estranhos no terminal do Windows | Rode `chcp 65001` antes, ou use o Windows Terminal |
| Excel abre `predicoes.csv` com acentos quebrados | No Excel: Dados > De Texto/CSV > Origem do arquivo: UTF-8 |
