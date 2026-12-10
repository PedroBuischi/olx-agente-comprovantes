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

Esperado: `59 passed` em cerca de 1 minuto (os testes de integração e da tela rodam o agente inteiro na base
real; sem a base em `data/raw/`, eles são pulados e os outros 52 passam em menos de 1 segundo).

## 6. Tela de demonstração (para gravar o vídeo)

Uma página no navegador que mostra o agente trabalhando, pedido a pedido, em quatro etapas: **juntar**
(os arquivos de onde o pagamento veio), **limpar e entender** (o que o agente tirou do texto e o que corrigiu
nos dados), **decidir** (a busca do pagamento e a checagem da política, regra por regra) e **responder**
(o rascunho e, quando o pedido está no gabarito, se acertou). Usa o mesmo código do agente, não depende do
passo 4 e não precisa instalar nada além do passo 2.

```bash
python -m olx_agente.tela
```

O navegador abre sozinho em http://localhost:8765. Na primeira vez o agente lê e limpa os 150 mil
comprovantes (cerca de 30 segundos) e guarda o resultado em `.cache/`; das próximas vezes a tela sobe em
menos de 10 segundos. Para encerrar, `Ctrl+C` no terminal.

![Tela de demonstração: um envio normal, com as quatro etapas concluídas](tela_demonstracao.png)

Na tela:

- **Um exemplo de cada regra** (à esquerda): clique ou aperte as teclas `1` a `6`.
- **Rodar o agente** (ou `Enter`): as quatro etapas acendem uma de cada vez, com pausa de pouco mais de
  1 segundo entre elas.
- **Testar com um texto meu**: escolha quem está pedindo, escreva a mensagem (ou clique numa sugestão) e o
  agente decide na hora. Bom para mostrar a folha sendo barrada para alguém do Comercial.
- **Buscar entre os 8.000 pedidos**: pelo número (ex.: `809`) ou por uma palavra do texto.

Roteiro sugerido para um vídeo de 2 minutos:

1. Mostrar o topo: 175 arquivos, 150 mil registros, 8.000 pedidos, 200 de 200 acertos no gabarito.
2. Tecla `1` e `Enter`: um envio normal. Parar na etapa 2 para mostrar o pagamento que estava em dois
   arquivos diferentes e o defeito corrigido, e na etapa 4 para mostrar que a conta não aparece.
3. Tecla `3` e `Enter`: o agente acha o pagamento, mas quem pede é do RH e o centro de custo é de
   Finanças. Ele escala em vez de enviar, que é o erro mais grave que a política quer evitar.
4. Tecla `4` e `Enter`: pedido vago, com 10 pagamentos possíveis. O agente pergunta em vez de chutar.
5. "Testar com um texto meu": escolher alguém do Comercial e clicar na sugestão da folha. O agente acha o
   pagamento, mas não envia, porque folha é só para RH e Finanças.

Dica para gravar: abra a tela uns minutos antes (para o cache já estar pronto), use o navegador em tela
cheia (`F11` no Windows, `Ctrl+Cmd+F` no macOS) e, se o texto ficar pequeno no vídeo, aumente o zoom com
`Ctrl +` (ou `Cmd +`).

## 7. Demonstração ao vivo no terminal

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
| Tela: `Address already in use` | A porta 8765 está ocupada (talvez uma tela anterior ainda aberta). Feche a outra ou rode `python -m olx_agente.tela --porta 9000` |
| `No module named olx_agente` | O ambiente virtual não está ativo ou faltou `pip install -e .`. Ative o `.venv` e rode de novo |
| `FileNotFoundError ... base_candidato` | A base não está em `data/raw/base_candidato/`. Confira se não ficou `data/raw/base_candidato/base_candidato/` |
| Acentos estranhos no terminal do Windows | Rode `chcp 65001` antes, ou use o Windows Terminal |
| Excel abre `predicoes.csv` com acentos quebrados | No Excel: Dados > De Texto/CSV > Origem do arquivo: UTF-8 |
