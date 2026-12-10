from datetime import date

import pytest

from olx_agente.tratamento import normalizacao as nz


@pytest.mark.parametrize("entrada,esperado", [
    ("15/01/26", date(2026, 1, 15)),
    ("15/01/2026", date(2026, 1, 15)),
    ("2026-01-15", date(2026, 1, 15)),
    ("15-jan-2026", date(2026, 1, 15)),
    ("14-set-2026", date(2026, 9, 14)),
    ("20260115", date(2026, 1, 15)),
    (46037, date(2026, 1, 15)),          # número serial do Excel
    ("31/04/2026", None),                # data impossível
    ("", None),
    (None, None),
])
def test_parse_data(entrada, esperado):
    assert nz.parse_data(entrada) == esperado


@pytest.mark.parametrize("entrada,esperado", [
    ("R$ 25.550,41", 25550.41),
    ("25550,41", 25550.41),
    ("25550.41", 25550.41),
    ("1.234", 1234.0),
    ("R$ 1.572.281,03", 1572281.03),
    ("-3919.46", -3919.46),
    (8629.51, 8629.51),
    ("abc", None),
])
def test_parse_valor(entrada, esperado):
    assert nz.parse_valor(entrada) == esperado


@pytest.mark.parametrize("entrada,esperado", [
    ("Transferência PIX", "PIX"), ("pix", "PIX"), ("Transf. TED", "TED"),
    ("boleto bancário", "BOL"), ("Bol.", "BOL"), ("BOL", "BOL"), ("cheque", None),
])
def test_parse_forma(entrada, esperado):
    assert nz.parse_forma(entrada) == esperado


def test_protocolo_e_centro_de_custo():
    assert nz.parse_protocolo("PAG2026139293") == "PAG-2026-139293"
    assert nz.parse_protocolo("PAG-2026-007322") == "PAG-2026-007322"
    assert nz.parse_centro_custo("cc-mkt-02") == "CC-MKT-02"
    assert nz.parse_centro_custo("CC-RH-04  ") == "CC-RH-04"


def test_via():
    assert nz.parse_via("2ª via") == 2
    assert nz.parse_via("1") == 1
    assert nz.parse_via(2) == 2


def test_mojibake():
    assert nz.corrigir_mojibake("Granito RepresentaÃ§Ãµes") == ("Granito Representações", True)
    assert nz.corrigir_mojibake("Produções") == ("Produções", False)


def test_chave_nome_distingue_sufixo():
    assert nz.chave_nome_completo("Alvorada Construções EPP") != nz.chave_nome_completo("Alvorada Construções ME")
    assert nz.chave_nome_completo("Praça TecnologiaLtda") == nz.chave_nome_completo("Praça Tecnologia Ltda")


def test_mascarar_conta():
    assert nz.mascarar_conta("001/6122/39716-0") == "****7160"
