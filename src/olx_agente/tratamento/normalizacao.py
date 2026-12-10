"""Normalizadores de campos vindos de fontes heterogêneas.

Cada função devolve o valor normalizado ou ``None`` quando não é possível
interpretar o dado. Nunca levanta exceção: o defeito é registrado por quem chama.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta

MESES = {
    "jan": 1, "fev": 2, "mar": 3, "abr": 4, "mai": 5, "jun": 6,
    "jul": 7, "ago": 8, "set": 9, "out": 10, "nov": 11, "dez": 12,
}
MESES_EXTENSO = {
    "janeiro": 1, "fevereiro": 2, "marco": 3, "abril": 4, "maio": 5, "junho": 6,
    "julho": 7, "agosto": 8, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12,
}

_EXCEL_EPOCH = date(1899, 12, 30)


def sem_acento(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def corrigir_mojibake(texto: str | None) -> tuple[str | None, bool]:
    """Corrige UTF-8 lido como Latin-1 ('ProduÃ§Ãµes' -> 'Produções')."""
    if not texto or not re.search(r"Ã|Â", texto):
        return texto, False
    try:
        return texto.encode("latin-1").decode("utf-8"), True
    except (UnicodeEncodeError, UnicodeDecodeError):
        try:
            return texto.encode("cp1252").decode("utf-8"), True
        except (UnicodeEncodeError, UnicodeDecodeError):
            return texto, False


def limpar_espacos(texto: str | None) -> str | None:
    if texto is None:
        return None
    t = re.sub(r"\s+", " ", str(texto)).strip()
    return t or None


def parse_data(valor) -> date | None:
    """Aceita date/datetime, número serial do Excel e strings em vários formatos."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if isinstance(valor, (int, float)):
        if 20000 < valor < 80000:
            return _EXCEL_EPOCH + timedelta(days=int(valor))
        return None
    s = str(valor).strip()
    if not s:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[ T].*)?", s)
    if m:
        return _mk(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})", s)
    if m:
        ano = int(m[3])
        ano = ano + 2000 if ano < 100 else ano
        return _mk(ano, int(m[2]), int(m[1]))
    m = re.fullmatch(r"(\d{1,2})-([A-Za-zçÇ]{3})-(\d{2}|\d{4})", s)
    if m:
        mes = MESES.get(sem_acento(m[2]).lower())
        ano = int(m[3])
        ano = ano + 2000 if ano < 100 else ano
        return _mk(ano, mes, int(m[1])) if mes else None
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
    if m:
        return _mk(int(m[1]), int(m[2]), int(m[3]))
    return None


def _mk(ano: int, mes: int, dia: int) -> date | None:
    try:
        return date(ano, mes, dia)
    except (ValueError, TypeError):
        return None


def parse_valor(valor) -> float | None:
    """Converte valores como 'R$ 1.234,56', '1234,56', '1234.56', 1234.56."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return round(float(valor), 2)
    s = str(valor).strip()
    s = re.sub(r"(?i)r\$", "", s).replace(" ", "").replace(" ", "")
    if not s:
        return None
    neg = s.startswith("-")
    s = s.lstrip("-+")
    if "," in s and "." in s:
        # o separador decimal é o último que aparece
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif s.count(".") > 1:
        s = s.replace(".", "")
    elif "." in s:
        inteiro, dec = s.split(".")
        if len(dec) == 3 and len(inteiro) <= 3:  # '1.234' = milhar
            s = inteiro + dec
    try:
        v = round(float(s), 2)
    except ValueError:
        return None
    return -v if neg else v


def parse_cnpj(valor) -> str | None:
    if valor is None:
        return None
    dig = re.sub(r"\D", "", str(valor))
    return dig or None


def cnpj_valido_formato(cnpj: str | None) -> bool:
    return bool(cnpj) and len(cnpj) == 14


def parse_forma(valor) -> str | None:
    if valor is None:
        return None
    s = sem_acento(str(valor)).upper()
    if "PIX" in s:
        return "PIX"
    if "TED" in s or "TRANSF" in s:
        return "TED"
    if "BOL" in s:
        return "BOL"
    return None


def parse_via(valor) -> int | None:
    if valor is None:
        return None
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return int(valor) if int(valor) in (1, 2) else None
    m = re.search(r"[12]", str(valor))
    return int(m[0]) if m else None


def parse_centro_custo(valor) -> str | None:
    if valor is None:
        return None
    s = str(valor).strip().upper()
    m = re.search(r"CC-?([A-Z]{2,3})-?(\d{2})", s)
    if not m:
        return None
    return f"CC-{m[1]}-{m[2]}"


def parse_protocolo(valor) -> str | None:
    if valor is None:
        return None
    s = str(valor).strip().upper()
    m = re.search(r"PAG-?(\d{4})-?(\d{6})", s)
    if not m:
        return None
    return f"PAG-{m[1]}-{m[2]}"


SUFIXOS = r"\b(LTDA|ME|EPP|S\.?\s?A\.?|EIRELI)\b\.?"


def chave_nome(nome: str | None) -> str:
    """Chave de comparação de nomes: sem acento, minúsculo, sem sufixo societário."""
    if not nome:
        return ""
    s = sem_acento(nome).upper()
    s = re.sub(r"([a-z])(LTDA|EPP|ME)\b", r"\1 \2", s, flags=re.I)
    s = re.sub(SUFIXOS, " ", s)
    s = s.replace("&", " E ")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def chave_nome_completo(nome: str | None) -> str:
    """Como chave_nome, mas mantém o sufixo (distingue 'X Ltda' de 'X ME')."""
    if not nome:
        return ""
    s = sem_acento(nome).upper()
    s = re.sub(r"([A-Z])(LTDA|EPP)\b", r"\1 \2", s)
    s = s.replace("&", " E ").replace("S.A.", "SA").replace("S.A", "SA")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


def mascarar_conta(conta: str | None) -> str | None:
    """Regra 4: no máximo os 4 últimos dígitos."""
    if not conta:
        return None
    dig = re.sub(r"\D", "", conta)
    if not dig:
        return None
    return "****" + dig[-4:]
