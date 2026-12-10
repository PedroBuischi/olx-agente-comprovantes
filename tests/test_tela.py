"""Tela de demonstração: explica as mesmas decisões do pipeline. Pulado se a base não estiver em data/raw/."""
import json
import re

import pytest

from conftest import DADOS
from olx_agente.tela.motor import Base

pytestmark = pytest.mark.skipif(not (DADOS / "pedidos").exists(), reason="base_candidato não encontrada em data/raw/")


@pytest.fixture(scope="module")
def base():
    return Base(DADOS, cache=None, log=lambda *_: None)


def test_gabarito_igual_ao_pipeline(base):
    assert base.resumo["gabarito_acertos"] == base.resumo["gabarito_n"] == 200


def test_um_exemplo_por_regra(base):
    assert len(base.exemplos) == 6
    for e in base.exemplos:
        r = base.explicar_id(e["id"])
        assert r["decisao"]["regra"] == e["regra"]
        assert len(r["checagens"]) >= 1 and r["resposta"]


def test_explicacao_sem_dados_bancarios(base):
    for e in base.exemplos:
        texto = json.dumps(base.explicar_id(e["id"]), ensure_ascii=False)
        assert not re.search(r"\d{3}/\d{4}/\d", texto)   # conta completa
        assert not re.search(r"\d{20,}", texto)          # código de barras


def test_pedido_digitado(base):
    rh = next(s for s in base.solicitantes() if s["area"] == "Comercial")
    r = base.simular("Preciso do comprovante da folha de julho, no valor de 1.292.830,71.", rh["email"])
    assert r["decisao"]["acao"] == "escalar" and r["decisao"]["regra"] == "regra1_folha"
