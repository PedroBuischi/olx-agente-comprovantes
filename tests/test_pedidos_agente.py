from datetime import date

import pandas as pd
import pytest

from olx_agente.agente.decisao import Indice, decidir
from olx_agente.tratamento.cadastros import Cadastros
from olx_agente.agente.pedidos import Pedido, extrair
from olx_agente.agente.respostas import rascunho, verificar_dados_bancarios


@pytest.fixture
def cad():
    centros = {
        "CC-MKT-01": {"area_dona": "Marketing"}, "CC-TEC-01": {"area_dona": "Tech"},
        "CC-RH-02": {"area_dona": "RH"}, "CC-FIN-01": {"area_dona": "Finanças"},
    }
    forn = [
        {"razao_social": "Orbital Comunicação Ltda", "cnpj": "99300001000100", "centro_custo_padrao": "CC-MKT-01"},
        {"razao_social": "Alvorada Construções EPP", "cnpj": "99300002000100", "centro_custo_padrao": "CC-TEC-01"},
        {"razao_social": "Alvorada Construções ME", "cnpj": "99300003000100", "centro_custo_padrao": "CC-MKT-01"},
        {"razao_social": "NuvemBR Hospedagem Ltda", "cnpj": "99300004000100", "centro_custo_padrao": "CC-TEC-01"},
        {"razao_social": "Folha de pagamento - Colaboradores", "cnpj": "99122222000100", "centro_custo_padrao": "CC-RH-02"},
    ]
    from olx_agente.tratamento.normalizacao import chave_nome_completo
    for f in forn:
        f["chave"] = chave_nome_completo(f["razao_social"])
    sol = [
        {"nome": "Camila Rocha", "email": "camila@x.example", "area": "Marketing", "id_slack": "U1"},
        {"nome": "Rafael Menezes", "email": "rafael@x.example", "area": "Tech", "id_slack": "U2"},
        {"nome": "Juliana Pires", "email": "juliana@x.example", "area": "RH", "id_slack": "U3"},
    ]
    return Cadastros(centros, forn, {f["cnpj"]: f for f in forn}, sol)


NOMES = {"99300001000100": "Orbital Comunicação Ltda"}


def pag(pid, cnpj, d, v, cc, via=1, forma="PIX", conta="001/1234/56789-0"):
    return {"id_pagamento": pid, "protocolo": pid, "forn_cnpj": cnpj, "fornecedor": NOMES.get(cnpj, "F"), "data": d, "valor": v,
            "forma": forma, "conta_destino": conta, "cod_barras": None, "centro_custo": cc, "cc_origem": "registro",
            "area_dona": {"CC-MKT-01": "Marketing", "CC-TEC-01": "Tech", "CC-RH-02": "RH"}[cc], "via": via,
            "n_registros": 1, "arquivos": ["a.txt"], "arquivo": "a.txt", "divergencias": ""}


@pytest.fixture
def idx():
    return Indice(pd.DataFrame([
        pag("PAG-2026-000001", "99300001000100", date(2026, 8, 10), 15374.02, "CC-MKT-01"),
        pag("PAG-2026-000002", "99300001000100", date(2026, 8, 20), 900.00, "CC-MKT-01"),
        pag("PAG-2026-000003", "99300001000100", date(2026, 9, 1), 900.00, "CC-MKT-01", via=2),
        pag("PAG-2026-000004", "99300002000100", date(2026, 5, 5), 100.00, "CC-TEC-01"),
        pag("PAG-2026-000005", "99300004000100", date(2026, 3, 3), 50.00, "CC-TEC-01"),
        pag("PAG-2026-000006", "99122222000100", date(2026, 10, 5), 1572281.03, "CC-RH-02", forma="TED"),
    ]))


def pedido(texto, nome="Camila Rocha", slack=None, dia=date(2026, 11, 20)):
    return Pedido("PED-X", "csv", dia, nome, None, slack, None, texto)


def test_extracao_valor_aproximado_e_erro_de_grafia(cad):
    p = extrair(pedido("Preciso do comprovante do pagamento da Orbitl Comunicação Ltda, de 2026-08-10, uns R$ 15,4 mil."), cad)
    assert p.fornecedor_nome == "Orbital Comunicação Ltda" and p.fornecedor_score >= 90
    assert p.data_exata == date(2026, 8, 10) and p.valor_aproximado and p.valor == 15400.0


def test_extracao_sufixo_distingue_fornecedores(cad):
    p = extrair(pedido("Podem me mandar o comprovante da Alvorada Construções ME?"), cad)
    assert p.fornecedor_cnpj == "99300003000100"


def test_extracao_nome_curto_mes_e_ontem(cad):
    p = extrair(pedido("Oi! Qual o comprovante da NuvemBR referente a março?"), cad)
    assert p.fornecedor_nome == "NuvemBR Hospedagem Ltda" and p.mes == 3
    p = extrair(pedido("Preciso do comprovante do pagamento da NuvemBR que saiu ontem."), cad)
    assert p.data_exata == date(2026, 11, 19)


def test_envio_com_valor_aproximado(cad, idx):
    p = extrair(pedido("Preciso do comprovante do pagamento da Orbitl Comunicação Ltda, de 2026-08-10, uns R$ 15,4 mil."), cad)
    d = decidir(p, idx)
    assert d.acao == "enviar" and d.protocolo == "PAG-2026-000001"


def test_regra2_area_diferente_escala(cad, idx):
    p = extrair(pedido("Oi, preciso do comprovante do pagamento de 15.374,02 para a Orbital Comunicação Ltda, feito em 10/08.",
                       nome="Rafael Menezes"), cad)
    assert decidir(p, idx).acao == "escalar"


def test_regra3_dois_pagamentos_pede_informacao(cad, idx):
    p = extrair(pedido("Pessoal, consegue o comprovante daquele pagamento de 900,00 pra Orbital Comunicação Ltda?"), cad)
    d = decidir(p, idx)
    assert d.acao == "pedir_informacao" and d.falta == "a data"


def test_regra6_so_fornecedor_com_varios_pagamentos(cad, idx):
    p = extrair(pedido("Podem me mandar o comprovante da Orbital Comunicação Ltda?"), cad)
    assert decidir(p, idx).acao == "pedir_informacao"


def test_so_fornecedor_com_pagamento_unico_envia(cad, idx):
    p = extrair(pedido("Podem me mandar o comprovante da NuvemBR Hospedagem Ltda?", nome="Rafael Menezes"), cad)
    assert decidir(p, idx).acao == "enviar"


def test_regra5_sem_comprovante_escala(cad, idx):
    p = extrair(pedido("Oi, preciso do comprovante do pagamento de 1.000,00 para a Orbital Comunicação Ltda, feito em 01/01."), cad)
    assert decidir(p, idx).acao == "escalar"
    p = extrair(pedido("Podem enviar o comprovante do pagamento para a Ondas Telecom? Foi em outubro."), cad)
    assert decidir(p, idx).acao == "escalar"


def test_regra1_folha(cad, idx):
    texto = "Oi, preciso do comprovante do pagamento da folha de outubro, no valor de 1.572.281,03."
    assert decidir(extrair(pedido(texto, nome="Juliana Pires"), cad), idx).acao == "enviar"
    assert decidir(extrair(pedido(texto, nome="Camila Rocha"), cad), idx).acao == "escalar"


def test_area_pelo_id_do_slack(cad):
    p = extrair(Pedido("PED-Y", "slack", date(2026, 11, 1), "Fulano", None, "U2", None, "comprovante da NuvemBR"), cad)
    assert p.area == "Tech"


def test_rascunho_mascara_conta_e_cabe_em_5_linhas(cad, idx):
    p = extrair(pedido("Oi, preciso do comprovante do pagamento de 15.374,02 para a Orbital Comunicação Ltda, feito em 10/08."), cad)
    d = decidir(p, idx)
    txt = rascunho(p, d)
    assert len(txt.splitlines()) <= 5
    assert "56789" not in txt and "7890" in txt
    assert "Orbital Comunicação Ltda" in txt and "10/08/2026" in txt and "R$ 15.374,02" in txt


def test_verificador_bloqueia_conta_completa_e_codigo_de_barras():
    with pytest.raises(ValueError):
        verificar_dados_bancarios("conta 001/1234/56789-0")
    with pytest.raises(ValueError):
        verificar_dados_bancarios("código 04944257586840611151351984664698083682330933869")


def test_ano_digitado_errado():
    from olx_agente.tratamento.consolidacao import ano_corrigivel
    assert ano_corrigivel(2062) and ano_corrigivel(2016) and ano_corrigivel(2027)
    assert not ano_corrigivel(1999) and not ano_corrigivel(2099)


def test_protocolo_no_padrao_do_gabarito():
    from olx_agente.agente.decisao import Decisao
    from olx_agente.pipeline import arquivo_saida, protocolo_saida
    env = Decisao("P1", "enviar", "envio_area_dona", "", protocolo="PAG-1", arquivo="a.xml")
    esc = Decisao("P2", "escalar", "regra2_area_dona", "", protocolo="PAG-2", arquivo="b.txt")
    sem = Decisao("P3", "escalar", "regra5_sem_comprovante", "")
    cands = [f"PAG-2026-00000{i}" for i in range(9, 0, -1)] + ["SEMPROT-7"]
    ped = Decisao("P4", "pedir_informacao", "regra3_mais_de_um_pagamento", "", candidatos=cands)
    assert (protocolo_saida(env), arquivo_saida(env)) == ("PAG-1", "a.xml")
    assert (protocolo_saida(esc), arquivo_saida(esc)) == ("PAG-2", "b.txt")
    assert (protocolo_saida(sem), arquivo_saida(sem)) == ("", "")
    assert protocolo_saida(ped) == " | ".join(f"PAG-2026-00000{i}" for i in range(1, 7)) + " | ..."
    assert arquivo_saida(ped) == ""
