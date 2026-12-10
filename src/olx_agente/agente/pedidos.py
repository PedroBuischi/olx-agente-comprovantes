"""Leitura dos pedidos (CSV, Slack, e-mail) e extração dos campos do texto livre."""
from __future__ import annotations

import csv
import email
import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from email import policy
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

from rapidfuzz import fuzz, process

from ..tratamento import normalizacao as nz
from ..tratamento.cadastros import Cadastros

FUSO_BR = timezone(timedelta(hours=-3))


@dataclass
class Pedido:
    id_pedido: str
    canal: str
    data_pedido: date | None
    solicitante: str | None
    email: str | None
    id_slack: str | None
    area_informada: str | None
    texto: str
    area: str | None = None
    # campos extraídos
    folha: bool = False
    fornecedor_texto: str | None = None
    fornecedor_cnpj: str | None = None
    fornecedor_nome: str | None = None
    fornecedor_score: float = 0.0
    data_exata: date | None = None
    mes: int | None = None
    valor: float | None = None
    valor_aproximado: bool = False
    forma: str | None = None
    notas: list[str] = field(default_factory=list)


# ------------------------------------------------------------------ leitura

def ler_pedidos(pasta: Path) -> list[Pedido]:
    pedidos: list[Pedido] = []
    with open(pasta / "pedidos.csv", encoding="utf-8-sig", newline="") as fh:
        for r in csv.DictReader(fh):
            pedidos.append(Pedido(
                id_pedido=r["id_pedido"].strip(), canal="csv",
                data_pedido=_data_hora(r.get("data_hora")),
                solicitante=r.get("solicitante"), email=r.get("email"), id_slack=None,
                area_informada=(r.get("area") or "").strip() or None, texto=r["texto"],
            ))
    slack = json.loads((pasta / "slack_export.json").read_text(encoding="utf-8"))
    for m in slack["messages"]:
        ts = datetime.fromtimestamp(float(m["ts"]), tz=FUSO_BR).date() if m.get("ts") else None
        pedidos.append(Pedido(
            id_pedido=m["pedido_id"].strip(), canal="slack", data_pedido=ts,
            solicitante=m.get("user_name"), email=None, id_slack=m.get("user"),
            area_informada=None, texto=m["text"],
        ))
    for arq in sorted((pasta / "emails").glob("*.eml")):
        msg = email.message_from_bytes(arq.read_bytes(), policy=policy.default)
        nome, addr = parseaddr(msg.get("From", ""))
        corpo = msg.get_body(preferencelist=("plain",)).get_content()
        try:
            dt = parsedate_to_datetime(msg["Date"]).astimezone(FUSO_BR).date()
        except (TypeError, ValueError):
            dt = None
        pedidos.append(Pedido(
            id_pedido=arq.stem.strip(), canal="email", data_pedido=dt,
            solicitante=nome or None, email=addr or None, id_slack=None,
            area_informada=_area_assinatura(corpo), texto=_corpo_util(corpo),
        ))
    return pedidos


def _data_hora(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return datetime.strptime(s.strip()[:16], "%Y-%m-%d %H:%M").date()
    except ValueError:
        return nz.parse_data(s.strip()[:10])


def _area_assinatura(corpo: str) -> str | None:
    linhas = [l.strip() for l in corpo.strip().splitlines() if l.strip()]
    return linhas[-1] if linhas else None


def _corpo_util(corpo: str) -> str:
    """Remove saudação inicial e assinatura; fica a frase do pedido."""
    linhas = [l.strip() for l in corpo.strip().splitlines() if l.strip()]
    uteis = [l for l in linhas if "comprovante" in l.lower()]
    return " ".join(uteis) if uteis else " ".join(linhas)


# ---------------------------------------------------------------- extração

_MES_TXT = "|".join(nz.MESES_EXTENSO) + "|março"
_SUFIXO = r"(?:Ltda\.?|ME|EPP|S\.A\.?|S/A)"
_PADROES_FORN = [
    rf"\b(?:para a|para o|pra|para|da|do fornecedor|fornecedor)\s+(.+?\b{_SUFIXO})",
]


def extrair(p: Pedido, cad: Cadastros, ano_base: int = 2026) -> Pedido:
    t = p.texto
    tl = nz.sem_acento(t).lower()

    p.area = cad.area_do_solicitante(nome=p.solicitante, email=p.email, id_slack=p.id_slack)
    if p.area is None:
        p.area = p.area_informada
        p.notas.append("area_pela_fonte")
    elif p.area_informada and nz.sem_acento(p.area_informada).lower() != nz.sem_acento(p.area).lower():
        p.notas.append(f"area_divergente:{p.area_informada}")

    p.folha = bool(re.search(r"\bfolha\b", tl))

    m = re.search(r"\b(pix|ted|boleto)\b", tl)
    if m:
        p.forma = {"pix": "PIX", "ted": "TED", "boleto": "BOL"}[m[1]]

    _extrair_valor(p, t)
    _extrair_data(p, t, tl, ano_base)
    if not p.folha:
        _extrair_fornecedor(p, t, cad)
    return p


def _extrair_valor(p: Pedido, t: str) -> None:
    # "uns R$ 15,4 mil" / "cerca de R$ 12 mil"
    m = re.search(r"(?:uns|cerca de|aprox\w*|~)\s*R?\$?\s*([\d.,]+)\s*mil\b", t, flags=re.I)
    if m:
        v = nz.parse_valor(m[1])
        if v is not None:
            p.valor = round(v * 1000, 2)
            p.valor_aproximado = True
            casas = len(m[1].split(",")[1]) if "," in m[1] else 0
            p.notas.append(f"valor_aprox_casas:{casas}")
            return
    # valores com centavos: 1.234,56 / 1234,56 / R$ 1.572.281,03
    m = re.search(r"(?:R\$\s*)?(\d{1,3}(?:\.\d{3})+,\d{2}|\d+,\d{2})\b", t)
    if m:
        p.valor = nz.parse_valor(m[1])


def _extrair_data(p: Pedido, t: str, tl: str, ano_base: int) -> None:
    ano_ref = p.data_pedido.year if p.data_pedido else ano_base
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        p.data_exata = nz._mk(int(m[1]), int(m[2]), int(m[3]))
        return
    m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{2,4})\b", t)
    if m:
        p.data_exata = nz.parse_data(m[0])
        return
    m = re.search(r"\b(\d{1,2})-(\d{1,2})-(\d{4})\b", t)
    if m:
        p.data_exata = nz._mk(int(m[3]), int(m[2]), int(m[1]))
        return
    # "de 05/01" (dia/mês sem ano) – não confundir com valores "1.234,56"
    m = re.search(r"(?<![\d.,])(\d{1,2})/(\d{1,2})(?![\d/])", t)
    if m:
        if p.folha:
            # "folha de pagamento de 07/2026" seria mês/ano; "de 05/10" é dia/mês
            pass
        p.data_exata = nz._mk(ano_ref, int(m[2]), int(m[1]))
        if p.data_exata and p.data_pedido and p.data_exata > p.data_pedido:
            p.data_exata = nz._mk(ano_ref - 1, int(m[2]), int(m[1]))
        return
    m = re.search(rf"\b(\d{{1,2}}) de ({_MES_TXT})\b", tl)
    if m:
        mes = nz.MESES_EXTENSO[nz.sem_acento(m[2])]
        p.data_exata = nz._mk(ano_ref, mes, int(m[1]))
        return
    if re.search(r"\bontem\b", tl) and p.data_pedido:
        p.data_exata = p.data_pedido - timedelta(days=1)
        p.notas.append("data_relativa_ontem")
        return
    if re.search(r"\bhoje\b", tl) and p.data_pedido:
        p.data_exata = p.data_pedido
        p.notas.append("data_relativa_hoje")
        return
    m = re.search(rf"\b({_MES_TXT})\b", tl)
    if m:
        p.mes = nz.MESES_EXTENSO[nz.sem_acento(m[1])]


def _extrair_fornecedor(p: Pedido, t: str, cad: Cadastros) -> None:
    trecho = None
    for pad in _PADROES_FORN:
        achados = re.findall(pad, t)
        if achados:
            trecho = achados[-1]
            break
    escolhas = {i: f["chave"] for i, f in enumerate(cad.fornecedores)}
    if trecho:
        # remove palavras iniciais que não fazem parte do nome
        trecho = re.sub(r"^(?:o |a )", "", trecho.strip())
        p.fornecedor_texto = trecho
        alvo = nz.chave_nome_completo(trecho)
        res = process.extractOne(alvo, escolhas, scorer=fuzz.ratio)
    else:
        # nome curto/fantasia ("da NuvemBR", "pra Almeida & Prado")
        m = re.search(r"\b(?:da|pra|para a|para|fornecedor)\s+([A-ZÀ-Ý][\w]*(?:\s+(?:&\s+)?[A-ZÀ-Ý][\w]*)*)", t)
        if m:
            curto = nz.chave_nome_completo(m[1])
            achados = [f for f in cad.fornecedores if re.search(rf"\b{re.escape(curto)}\b", f["chave"])]
            p.fornecedor_texto = m[1]
            if len(achados) == 1:
                f = achados[0]
                p.fornecedor_cnpj, p.fornecedor_nome, p.fornecedor_score = f["cnpj"], f["razao_social"], 100.0
                p.notas.append("fornecedor_nome_curto")
                return
            if len(achados) > 1:
                p.notas.append(f"fornecedor_nome_curto_ambiguo:{len(achados)}")
        res = process.extractOne(nz.chave_nome_completo(t), escolhas, scorer=fuzz.partial_ratio)
        p.notas.append("fornecedor_sem_padrao")
    if res:
        _, score, idx = res
        f = cad.fornecedores[idx]
        p.fornecedor_cnpj = f["cnpj"]
        p.fornecedor_nome = f["razao_social"]
        p.fornecedor_score = score
