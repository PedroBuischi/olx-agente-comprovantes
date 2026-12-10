import sys
from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
FIXTURES = Path(__file__).parent / "fixtures"
DADOS = RAIZ / "data" / "raw" / "base_candidato"


@pytest.fixture
def excel_sujo(tmp_path):
    """Planilha com título antes do cabeçalho, colunas fora de ordem, linha TOTAL e aba auxiliar."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Mar-26"
    ws.append(["Relatório de pagamentos - março/2026"])
    ws.append(["Gerado pela Tesouraria"])
    ws.append([])
    ws.append(["Emissão", "Meio de pagamento", "C. Custo", "Dt. Pagamento", "CNPJ/CPF",
               "Dados bancários", "Valor (R$)", "Fornecedor", "ID"])
    ws.append(["1ª via", "pix", "CC-MKT-06", datetime(2026, 3, 18), "99.300.604/0001-00",
               "237/8710/56089-3", "6.923,99", "Mosaico Serviços EPP", "PAG-2026-000050"])
    ws.append(["2ª via", "BOLETO", "cc-rh-05", 46084, "99.300.081/0001-00",
               "BOL:46050098926137957135202447226663440222328526751", 8629.51, "Cedro Representações ME",
               "PAG-2026-000051"])
    ws.append([None, None, None, None, None, None, 15553.50, None, "TOTAL"])
    aux = wb.create_sheet("aux")
    aux.append(["forma", "codigo"])
    aux.append(["Pix", "PIX"])
    ws2 = wb.create_sheet("Mar-26'")
    ws2.append(["protocolo", "data_pgto", "vlr", "razao_social", "cnpj", "cc", "tipo", "destino", "via"])
    ws2.append(["PAG-2026-000052", "2026-03-19", "R$ 1.299,23", "Âmbar Materiais EPP",
                "99.300.189/0001-00", "CC-MKT-07", "Transferência PIX", "237/5113/23291-9", "1ª via"])
    caminho = tmp_path / "planilha qualquer.xlsx"
    wb.save(caminho)
    return caminho
