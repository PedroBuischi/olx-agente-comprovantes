"""Roda o pipeline completo na base real. Pulado se a base não estiver em data/raw/."""
import csv

import pytest

from conftest import DADOS
from olx_agente.pipeline import COLUNAS, executar

pytestmark = pytest.mark.skipif(not (DADOS / "pedidos").exists(), reason="base_candidato não encontrada em data/raw/")


@pytest.fixture(scope="module")
def resultado(tmp_path_factory):
    saida = tmp_path_factory.mktemp("saida")
    return executar(DADOS, saida), saida


def test_volumes(resultado):
    resumo, _ = resultado
    assert resumo["registros_lidos"] >= 149_900
    assert resumo["pedidos"] == 8000 and resumo["linhas_predicoes"] == 7800


def test_gabarito_sem_envio_indevido(resultado):
    resumo, _ = resultado
    assert resumo["avaliacao_treino"]["envios_indevidos"] == 0
    assert resumo["avaliacao_treino"]["acerto_acao"] >= 0.95
    assert resumo["avaliacao_treino"]["acerto_linha_completa"] >= 0.95


def test_formato_predicoes(resultado):
    _, saida = resultado
    with open(saida / "predicoes.csv", encoding="utf-8") as fh:
        linhas = list(csv.DictReader(fh))
    assert list(linhas[0].keys()) == COLUNAS
    assert {l["acao"] for l in linhas} <= {"enviar", "pedir_informacao", "escalar"}
    for l in linhas:
        if l["acao"] == "enviar":
            assert l["protocolo"].startswith("PAG-") and l["arquivo"]
        elif l["acao"] == "pedir_informacao":
            assert l["arquivo"] == ""
            assert l["protocolo"] == "" or l["protocolo"].startswith("PAG-")
        assert len(l["resposta_rascunho"].splitlines()) <= 5
    # 7.800 pedidos sem gabarito, nenhum id repetido
    assert len(linhas) == 7800
    assert len({l["id_pedido"] for l in linhas}) == 7800
