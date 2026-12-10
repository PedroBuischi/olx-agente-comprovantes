"""Motor de decisão: aplica a política de atendimento a cada pedido.

A decisão é 100% determinística e auditável. Cada resultado guarda a regra
que disparou (``regra``) e um motivo legível (``justificativa``).
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import pandas as pd

from .pedidos import Pedido

CC_FOLHA = "CC-RH-02"
AREAS_FOLHA = {"RH", "Finanças"}
LIMIAR_FORNECEDOR = 90.0


@dataclass
class Decisao:
    id_pedido: str
    acao: str                  # enviar | pedir_informacao | escalar
    regra: str
    justificativa: str
    protocolo: str | None = None
    arquivo: str | None = None
    pagamento: dict | None = None
    candidatos: list[str] = field(default_factory=list)
    falta: str | None = None   # o que perguntar ao solicitante


class Indice:
    """Índice dos pagamentos consolidados por fornecedor e por centro de custo."""

    def __init__(self, pagamentos: pd.DataFrame):
        self.por_fornecedor: dict[str, list[dict]] = defaultdict(list)
        self.por_cc: dict[str, list[dict]] = defaultdict(list)
        for p in pagamentos.to_dict("records"):
            if p.get("forn_cnpj"):
                self.por_fornecedor[p["forn_cnpj"]].append(p)
            if p.get("centro_custo"):
                self.por_cc[p["centro_custo"]].append(p)


def _tolerancia(p: Pedido) -> float:
    if not p.valor_aproximado:
        return 0.011
    casas = 0
    for n in p.notas:
        if n.startswith("valor_aprox_casas:"):
            casas = int(n.split(":")[1])
    return 0.5 * (10 ** -casas) * 1000 + 0.01


def _filtrar(p: Pedido, cands: list[dict]) -> tuple[list[dict], list[str]]:
    usados = []
    if p.data_exata:
        cands = [c for c in cands if c["data"] == p.data_exata]
        usados.append("data")
    elif p.mes:
        cands = [c for c in cands if c["data"] is not None and c["data"].month == p.mes]
        usados.append("mês")
    if p.valor is not None:
        tol = _tolerancia(p)
        cands = [c for c in cands if c["valor"] is not None and abs(c["valor"] - p.valor) <= tol]
        usados.append("valor aproximado" if p.valor_aproximado else "valor")
    if p.forma and len(cands) > 1:
        f = [c for c in cands if c["forma"] == p.forma]
        if f:
            cands = f
            usados.append("forma")
    return cands, usados


def _lista(usados: list[str]) -> str:
    rotulos = {"data": "data", "mês": "mês", "valor": "valor", "valor aproximado": "valor aproximado", "forma": "forma"}
    itens = [rotulos.get(u, u) for u in usados]
    if len(itens) <= 1:
        return "".join(itens) and f"por {itens[0]}"
    return "por " + ", ".join(itens[:-1]) + " e " + itens[-1]


def _brl(v: float | None) -> str:
    if v is None:
        return "?"
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def decidir(p: Pedido, idx: Indice) -> Decisao:
    if p.folha:
        base = idx.por_cc.get(CC_FOLHA, [])
        alvo = "folha de pagamento"
    else:
        if not p.fornecedor_cnpj or p.fornecedor_score < LIMIAR_FORNECEDOR:
            return Decisao(p.id_pedido, "escalar", "regra5_sem_comprovante",
                           f"Fornecedor citado ('{p.fornecedor_texto or 'não identificado'}') não consta no cadastro "
                           "nem nos comprovantes; nenhum registro correspondente. Escalar para o financeiro.")
        base = idx.por_fornecedor.get(p.fornecedor_cnpj, [])
        alvo = p.fornecedor_nome

    tem_filtro = bool(p.data_exata or p.mes or p.valor is not None)
    cands, usados = _filtrar(p, base)

    if not tem_filtro:
        if len(base) > 1:
            return Decisao(p.id_pedido, "pedir_informacao", "regra6_informacao_minima",
                           f"Pedido só cita {alvo}, que tem {len(base)} pagamentos; perguntar data ou valor.",
                           candidatos=[c["id_pagamento"] for c in base], falta="a data ou o valor")
        cands = base

    if not cands:
        return Decisao(p.id_pedido, "escalar", "regra5_sem_comprovante",
                       f"Nenhum comprovante de {alvo} corresponde ao pedido ({_lista(usados) or 'sem filtros'}); "
                       "escalar para o financeiro.")
    if len(cands) > 1:
        tem_data = "data" in usados
        tem_valor = any(u.startswith("valor") for u in usados)
        if tem_valor and not tem_data:
            falta = "a data"
        elif tem_data and not tem_valor:
            falta = "o valor"
        else:
            falta = "a data ou o valor"
        return Decisao(p.id_pedido, "pedir_informacao", "regra3_mais_de_um_pagamento",
                       f"{len(cands)} pagamentos diferentes de {alvo} correspondem ao pedido ({_lista(usados)}); "
                       f"perguntar {falta}.",
                       candidatos=[c["id_pagamento"] for c in cands], falta=falta)

    pag = cands[0]
    d = Decisao(p.id_pedido, "enviar", "", "", protocolo=pag["protocolo"], arquivo=pag["arquivo"], pagamento=pag,
                candidatos=[pag["id_pagamento"]])
    cc, dona = pag["centro_custo"], pag["area_dona"]
    if cc == CC_FOLHA:
        if p.area not in AREAS_FOLHA:
            d.acao, d.regra = "escalar", "regra1_folha"
            d.justificativa = f"Folha (CC-RH-02): solicitante é da área {p.area}, não de RH ou Finanças; escalar."
            return d
        d.regra = "regra1_folha"
        d.justificativa = f"Folha: solicitante é de {p.area}, área autorizada; pagamento único identificado."
    else:
        if dona is None:
            d.acao, d.regra = "escalar", "regra2_centro_custo_indefinido"
            d.justificativa = "Não foi possível determinar o centro de custo do pagamento; escalar por segurança."
            return d
        if p.area != dona:
            d.acao, d.regra = "escalar", "regra2_area_dona"
            d.justificativa = f"Solicitante da área {p.area}; o centro de custo {cc} pertence a {dona}; escalar."
            return d
        d.regra = "envio_area_dona"
        d.justificativa = f"Pagamento único identificado ({_lista(usados) or 'fornecedor'}); solicitante é da área dona do centro de custo {cc}."
    if pag["via"] == 2:
        d.justificativa += " Há 2ª via; vale a mais recente."
    if pag["cc_origem"] == "padrao_fornecedor":
        d.justificativa += " Centro de custo ausente no comprovante; usado o padrão do fornecedor."
    return d
