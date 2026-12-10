PY ?= python3

.PHONY: instalar rodar testes demo tela

instalar:
	$(PY) -m pip install -e ".[testes]"

rodar:
	PYTHONPATH=src $(PY) -m olx_agente --dados data/raw/base_candidato --saida outputs
	cp outputs/relatorio_qualidade_dados.md docs/relatorio_qualidade_dados.md

testes:
	$(PY) -m pytest -q tests

demo:
	PYTHONPATH=src $(PY) -m olx_agente.demo

tela:
	PYTHONPATH=src $(PY) -m olx_agente.tela
