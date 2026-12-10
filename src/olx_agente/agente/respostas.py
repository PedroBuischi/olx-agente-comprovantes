"""Rascunhos de resposta ao solicitante (até 5 linhas, cordial, sem dados bancários completos)."""
from __future__ import annotations

import re

from .decisao import Decisao
from ..tratamento.normalizacao import mascarar_conta
from .pedidos import Pedido

FORMA_TXT = {"PIX": "Pix", "TED": "TED", "BOL": "boleto"}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def brl(v: float | None) -> str:
    if v is None:
        return "valor não informado"
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _texto(v) -> str | None:
    return v if isinstance(v, str) and v.strip() else None


def _primeiro_nome(p: Pedido) -> str:
    return (p.solicitante or "").split()[0] if p.solicitante else ""


def _saudacao(p: Pedido) -> str:
    nome = _primeiro_nome(p)
    return f"Olá, {nome}!" if nome else "Olá!"


def rascunho(p: Pedido, d: Decisao) -> str:
    linhas = [_saudacao(p)]
    if d.acao == "enviar":
        pag = d.pagamento
        data = pag["data"].strftime("%d/%m/%Y") if pag.get("data") else "data não informada"
        forma = FORMA_TXT.get(pag.get("forma"), "pagamento")
        linhas.append(f"Segue o comprovante do pagamento a {pag['fornecedor']}, feito em {data}, "
                      f"no valor de {brl(pag.get('valor'))} ({forma}).")
        if pag.get("forma") == "BOL" or _texto(pag.get("cod_barras")):
            linhas.append(f"Protocolo {pag['protocolo']}. Por segurança, o código de barras foi omitido.")
        else:
            conta = mascarar_conta(_texto(pag.get("conta_destino")))
            fim = f", conta de destino final {conta[-4:]}" if conta else ""
            linhas.append(f"Protocolo {pag['protocolo']}{fim}.")
        linhas.append("Qualquer dúvida, estamos à disposição.")
    elif d.acao == "pedir_informacao":
        alvo = "a folha de pagamento" if p.folha else (p.fornecedor_nome or "esse fornecedor")
        n = len(d.candidatos)
        periodo = f" em {MESES[p.mes - 1]}" if p.mes else ""
        linhas.append(f"Encontramos {n} pagamentos para {alvo}{periodo} e precisamos ter certeza de qual é o seu.")
        linhas.append(f"Pode nos informar {d.falta} do pagamento? Assim enviamos o comprovante correto.")
    else:
        linhas.append("Recebemos seu pedido de comprovante e ele precisa de uma análise do time financeiro.")
        linhas.append("O financeiro vai retornar para você em breve.")
    texto = "\n".join(linhas[:5])
    verificar_dados_bancarios(texto)
    return texto


def verificar_dados_bancarios(texto: str) -> None:
    """Regra 4: falha se o texto trouxer conta completa ou código de barras."""
    if re.search(r"\d{3}/\d{4}/\d", texto):
        raise ValueError("Rascunho contém conta de destino completa")
    if re.search(r"\d{20,}", texto):
        raise ValueError("Rascunho contém código de barras")
