from datetime import date

from conftest import FIXTURES
from olx_agente.tratamento import ingestao


def _por_prot(regs):
    return {r.protocolo: r for r in regs}


def test_xml_v1_e_v2_no_mesmo_arquivo():
    regs = ingestao.ler_arquivo(FIXTURES / "xml_misto.xml")
    assert [r.layout for r in regs] == ["xml_v1", "xml_v1", "xml_v2"]
    r = _por_prot(regs)
    assert r["PAG-2026-000001"].valor == 25550.41
    assert r["PAG-2026-000001"].conta_destino == "001/6122/39716-0"
    assert r["PAG-2026-000002"].via == 2 and r["PAG-2026-000002"].emitido == date(2026, 1, 17)
    assert r["PAG-2026-000002"].forma == "BOL" and r["PAG-2026-000002"].cod_barras
    v2 = r["PAG-2026-000003"]
    assert v2.via == 2 and v2.valor == -3919.46 and v2.centro_custo == "CC-FAC-01"
    assert v2.favorecido == "Raiz Comunicação EPP"
    assert "cnpj_ausente" in v2.defeitos and "favorecido_mojibake" in v2.defeitos
    # '&' sem escape é corrigido antes do parse
    assert r["PAG-2026-000002"].favorecido == "Tavares & Bastos Telecom EPP"
    assert "arquivo_xml_amp_sem_escape" in r["PAG-2026-000002"].defeitos


def test_xml_malformado_e_truncado_nao_perde_registros():
    regs = ingestao.ler_arquivo(FIXTURES / "xml_quebrado.xml")
    r = _por_prot(regs)
    assert r["PAG-2026-000010"].valor == 9361.14
    assert r["PAG-2026-000010"].centro_custo == "CC-JUR-02"
    assert "registro_xml_reconstruido" in r["PAG-2026-000010"].defeitos
    assert r["PAG-2026-000011"].valor == 100.0
    assert any("registro_xml_truncado" in x.defeitos for x in regs)


def test_txt_ponto_e_virgula_latin1():
    regs = ingestao.ler_arquivo(FIXTURES / "txt_latin1.txt")
    assert len(regs) == 2  # cabeçalho e rodapé TOTAL não viram registro
    r = _por_prot(regs)
    a = r["PAG-2026-000020"]
    assert a.favorecido == "Serra Construções ME" and a.forma == "PIX"
    assert a.data is None and "data_invalida" in a.defeitos and "encoding_latin1" in a.defeitos
    b = r["PAG-2026-000021"]
    assert b.valor == 5638.08 and b.via == 1 and "via_ausente_assumida_1" in b.defeitos
    assert ingestao.TOTAIS_DECLARADOS["txt_latin1.txt"] == 2


def test_txt_pipe_sem_cabecalho():
    regs = ingestao.ler_arquivo(FIXTURES / "txt_pipe.txt")
    r = _por_prot(regs)
    a = r["PAG-2026-000030"]
    assert a.favorecido == "Alvorada Consultoria S.A." and "favorecido_espacos" in a.defeitos
    assert a.data == date(2026, 7, 2) and a.valor == 5073.90 and a.forma == "TED"
    b = r["PAG-2026-000031"]
    assert b.data is None and b.valor == 0.0 and b.via == 2


def test_txt_largura_fixa():
    regs = ingestao.ler_arquivo(FIXTURES / "txt_fixo.txt")
    assert len(regs) == 2
    r = _por_prot(regs)
    a = r["PAG-2026-000040"]
    assert a.data == date(2026, 10, 14) and a.valor == 8165.88
    assert a.cnpj == "99300172000100" and a.favorecido == "BRISA MANUTENCAO LTDA"
    assert a.centro_custo == "CC-TEC-01" and a.forma == "PIX" and a.via == 1
    b = r["PAG-2026-000041"]
    assert b.valor < 0 and b.via == 2 and b.forma == "BOL"


def test_excel_cabecalho_deslocado_total_e_aba_aux(excel_sujo):
    regs = ingestao.ler_arquivo(excel_sujo)
    r = _por_prot(regs)
    assert set(r) == {"PAG-2026-000050", "PAG-2026-000051", "PAG-2026-000052"}
    assert r["PAG-2026-000050"].data == date(2026, 3, 18) and r["PAG-2026-000050"].valor == 6923.99
    assert r["PAG-2026-000051"].via == 2 and r["PAG-2026-000051"].centro_custo == "CC-RH-05"
    assert r["PAG-2026-000051"].data == date(2026, 3, 3)  # serial 46084
    assert r["PAG-2026-000052"].favorecido == "Âmbar Materiais EPP"


def test_deteccao_pelo_conteudo_e_nao_pelo_nome(tmp_path):
    disfarcado = tmp_path / "planilha.xlsx"
    disfarcado.write_bytes((FIXTURES / "txt_pipe.txt").read_bytes())
    assert len(ingestao.ler_arquivo(disfarcado)) == 2
