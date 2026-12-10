"""Leitura dos comprovantes (XML, TXT e Excel) para um esquema canônico único.

Cada registro lido vira um dicionário com os campos brutos e normalizados, o
arquivo e a posição de origem, o layout detectado e a lista de defeitos
encontrados na leitura. Nada é descartado aqui: a decisão de usar ou não um
registro fica para o módulo de qualidade.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from datetime import date
from pathlib import Path

import openpyxl
from lxml import etree

from . import normalizacao as nz

CAMPOS = [
    "protocolo", "data", "valor", "favorecido", "cnpj", "centro_custo",
    "forma", "conta_destino", "cod_barras", "via", "emitido",
]


@dataclass
class Registro:
    arquivo: str
    origem: str  # xml / txt / excel
    layout: str
    posicao: str  # linha, aba!linha ou índice do elemento
    bruto: dict
    protocolo: str | None = None
    data: date | None = None
    valor: float | None = None
    favorecido: str | None = None
    cnpj: str | None = None
    centro_custo: str | None = None
    forma: str | None = None
    conta_destino: str | None = None
    cod_barras: str | None = None
    via: int | None = None
    emitido: date | None = None
    defeitos: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["defeitos"] = ";".join(self.defeitos)
        d.pop("bruto")
        return d


def _normalizar(reg: Registro) -> Registro:
    b = reg.bruto
    reg.protocolo = nz.parse_protocolo(b.get("protocolo"))
    if b.get("protocolo") in (None, ""):
        reg.defeitos.append("protocolo_ausente")
    elif reg.protocolo is None:
        reg.defeitos.append("protocolo_invalido")
    reg.data = nz.parse_data(b.get("data"))
    if b.get("data") in (None, ""):
        reg.defeitos.append("data_ausente")
    elif reg.data is None:
        reg.defeitos.append("data_invalida")
    reg.valor = nz.parse_valor(b.get("valor"))
    if b.get("valor") in (None, ""):
        reg.defeitos.append("valor_ausente")
    elif reg.valor is None:
        reg.defeitos.append("valor_ilegivel")
    fav = b.get("favorecido")
    if isinstance(fav, str):
        fav, mojibake = nz.corrigir_mojibake(fav)
        if mojibake:
            reg.defeitos.append("favorecido_mojibake")
    reg.favorecido = nz.limpar_espacos(fav)
    if fav is not None and str(fav) != str(reg.favorecido):
        reg.defeitos.append("favorecido_espacos")
    if not reg.favorecido:
        reg.defeitos.append("favorecido_ausente")
    reg.cnpj = nz.parse_cnpj(b.get("cnpj"))
    if not reg.cnpj:
        reg.defeitos.append("cnpj_ausente")
    elif not nz.cnpj_valido_formato(reg.cnpj):
        reg.defeitos.append("cnpj_tamanho_invalido")
    reg.centro_custo = nz.parse_centro_custo(b.get("centro_custo"))
    if b.get("centro_custo") in (None, ""):
        reg.defeitos.append("centro_custo_ausente")
    elif reg.centro_custo is None:
        reg.defeitos.append("centro_custo_ilegivel")
    elif str(b.get("centro_custo")).strip() != reg.centro_custo:
        reg.defeitos.append("centro_custo_formato")
    reg.forma = nz.parse_forma(b.get("forma"))
    if reg.forma is None:
        reg.defeitos.append("forma_ilegivel")
    destino = nz.limpar_espacos(b.get("conta_destino"))
    if destino:
        if destino.upper().startswith("BOL"):
            reg.cod_barras = re.sub(r"\D", "", destino)
        else:
            reg.conta_destino = destino
    if b.get("cod_barras"):
        reg.cod_barras = re.sub(r"\D", "", str(b["cod_barras"]))
    if b.get("via") in (None, ""):
        reg.via = 1
        reg.defeitos.append("via_ausente_assumida_1")
    else:
        reg.via = nz.parse_via(b.get("via"))
        if reg.via is None:
            reg.defeitos.append("via_ilegivel")
    reg.emitido = nz.parse_data(b.get("emitido")) if b.get("emitido") else None
    return reg


# --------------------------------------------------------------------- XML

_AMP_SOLTO = re.compile(r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)")
_INICIO_REG = re.compile(r"<pagamento>|<Registro\b")


def ler_xml(caminho: Path) -> list[Registro]:
    """Lê o XML inteiro; se estiver malformado, lê registro a registro.

    Defeitos tratados: '&' sem escape, tags não fechadas e arquivo truncado.
    Um registro que não abre como XML tem os campos extraídos por regex e
    recebe o defeito ``registro_xml_reconstruido``.
    """
    texto, _ = decodificar(caminho.read_bytes())
    corrigido = _AMP_SOLTO.sub("&amp;", texto)
    defeito_amp = corrigido != texto
    try:
        raiz = etree.fromstring(corrigido.encode("utf-8"))
        regs = []
        for i, el in enumerate(raiz.iter()):
            if el.tag == "pagamento":
                regs.append(_xml_v1(caminho, el, i))
            elif el.tag == "Registro":
                regs.append(_xml_v2(caminho, el, i))
    except etree.XMLSyntaxError:
        regs = _xml_por_registro(caminho, corrigido)
    if defeito_amp:
        for r in regs:
            r.defeitos.append("arquivo_xml_amp_sem_escape")
    return [_normalizar(r) for r in regs]


def _xml_por_registro(caminho: Path, texto: str) -> list[Registro]:
    inicios = [m.start() for m in _INICIO_REG.finditer(texto)] + [len(texto)]
    regs = []
    for i, (a, b) in enumerate(zip(inicios, inicios[1:])):
        trecho = texto[a:b]
        v1 = trecho.startswith("<pagamento>")
        fim = trecho.find("</pagamento>" if v1 else "</Registro>")
        if fim >= 0:
            trecho = trecho[: fim + len("</pagamento>" if v1 else "</Registro>")]
        try:
            el = etree.fromstring(trecho.encode("utf-8"))
            reg = _xml_v1(caminho, el, i) if v1 else _xml_v2(caminho, el, i)
        except etree.XMLSyntaxError:
            reg = _xml_regex(caminho, trecho, i, v1)
            reg.defeitos.append("registro_xml_reconstruido")
            if fim < 0:
                reg.defeitos.append("registro_xml_truncado")
        regs.append(reg)
    return regs


def _rx(padrao: str, texto: str) -> str | None:
    m = re.search(padrao, texto)
    return m.group(1).strip() if m else None


def _xml_regex(caminho, trecho, i, v1) -> Registro:
    import html
    if v1:
        b = _rx(r'banco="([^"]*)"', trecho)
        destino = None
        if b is not None:
            destino = f"{b}/{_rx(r'agencia=\"([^\"]*)\"', trecho) or ''}/{_rx(r'conta=\"([^\"]*)\"', trecho) or ''}"
        sv = "<segundaVia" in trecho
        bruto = {
            "protocolo": _rx(r"<protocolo>([^<]*)", trecho),
            "data": _rx(r"<dataPagamento>([^<]*)", trecho),
            "valor": _rx(r"<valor[^>]*>([^<]*)", trecho),
            "forma": _rx(r"<tipo>([^<]*)", trecho),
            "favorecido": _rx(r"<nome>([^<]*)", trecho),
            "cnpj": _rx(r"<cnpj>([^<]*)", trecho),
            "conta_destino": destino,
            "cod_barras": _rx(r"<codigoBarras>([^<]*)", trecho),
            "centro_custo": _rx(r"<centroCusto>([^<]*)", trecho),
            "via": 2 if sv else 1,
            "emitido": _rx(r'emitidoEm="([^"]*)"', trecho),
        }
        layout = "xml_v1"
    else:
        b = _rx(r'<Conta b="([^"]*)"', trecho)
        destino = None
        if b is not None:
            destino = f"{b}/{_rx(r' a=\"([^\"]*)\"', trecho) or ''}/{_rx(r' c=\"([^\"]*)\"', trecho) or ''}"
        bruto = {
            "protocolo": _rx(r'protocolo="([^"]*)"', trecho),
            "data": _rx(r' data="([^"]*)"', trecho),
            "valor": _rx(r' vlr="([^"]*)"', trecho),
            "forma": _rx(r' forma="([^"]*)"', trecho),
            "favorecido": _rx(r"<Fav[^>]*>([^<]*)", trecho),
            "cnpj": _rx(r'<Fav cnpj="([^"]*)"', trecho),
            "conta_destino": destino,
            "cod_barras": _rx(r"<CodBarras>([^<]*)", trecho),
            "centro_custo": _rx(r"<CC>([^<]*)", trecho),
            "via": _rx(r' via="([^"]*)"', trecho) or 1,
            "emitido": _rx(r' emitido="([^"]*)"', trecho),
        }
        layout = "xml_v2"
    bruto = {k: (html.unescape(v) if isinstance(v, str) else v) for k, v in bruto.items()}
    return Registro(caminho.name, "xml", layout, f"elem{i}", bruto)


def _txt(el, tag):
    f = el.find(tag)
    return f.text if f is not None and f.text is not None else None


def _xml_v1(caminho, el, i) -> Registro:
    fav = el.find("favorecido")
    conta = el.find("contaDestino")
    sv = el.find("segundaVia")
    destino = None
    if conta is not None:
        destino = f"{conta.get('banco', '')}/{conta.get('agencia', '')}/{conta.get('conta', '')}"
    bruto = {
        "protocolo": _txt(el, "protocolo"),
        "data": _txt(el, "dataPagamento"),
        "valor": _txt(el, "valor"),
        "forma": _txt(el, "tipo"),
        "favorecido": _txt(fav, "nome") if fav is not None else None,
        "cnpj": _txt(fav, "cnpj") if fav is not None else None,
        "conta_destino": destino,
        "cod_barras": _txt(el, "codigoBarras"),
        "centro_custo": _txt(el, "centroCusto"),
        "via": 2 if sv is not None else 1,
        "emitido": sv.get("emitidoEm") if sv is not None else None,
    }
    return Registro(caminho.name, "xml", "xml_v1", f"elem{i}", bruto)


def _xml_v2(caminho, el, i) -> Registro:
    fav = el.find("Fav")
    conta = el.find("Conta")
    destino = None
    if conta is not None:
        destino = f"{conta.get('b', '')}/{conta.get('a', '')}/{conta.get('c', '')}"
    bruto = {
        "protocolo": el.get("protocolo"),
        "data": el.get("data"),
        "valor": el.get("vlr"),
        "forma": el.get("forma"),
        "favorecido": fav.text if fav is not None else None,
        "cnpj": fav.get("cnpj") if fav is not None else None,
        "conta_destino": destino,
        "cod_barras": _txt(el, "CodBarras"),
        "centro_custo": _txt(el, "CC"),
        "via": el.get("via") or 1,
        "emitido": el.get("emitido"),
    }
    return Registro(caminho.name, "xml", "xml_v2", f"elem{i}", bruto)


# --------------------------------------------------------------------- TXT

def decodificar(conteudo: bytes) -> tuple[str, str]:
    try:
        return conteudo.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return conteudo.decode("cp1252", errors="replace"), "cp1252"


CAB_PONTO_VIRGULA = "protocolo;data;valor;favorecido;cnpj;centro_custo;forma;conta_destino;via"
LARGURA_FIXA = [("data", 8), ("valor", 13), ("cnpj", 14), ("favorecido", 40),
                ("centro_custo", 10), ("protocolo", 14), ("forma", 3), ("via", 1)]


def ler_txt(caminho: Path) -> list[Registro]:
    texto, enc = decodificar(caminho.read_bytes())
    regs: list[Registro] = []
    totais: list[int] = []
    for n, linha in enumerate(texto.splitlines(), start=1):
        if not linha.strip():
            continue
        if linha.strip().lower().startswith("protocolo;"):
            continue
        trailer = _trailer(linha)
        if trailer is not None:
            totais.append(trailer)
            continue
        reg = _linha_txt(caminho, linha, n)
        if reg is None:
            reg = Registro(caminho.name, "txt", "desconhecido", f"linha{n}", {"linha": linha})
            reg.defeitos.append("linha_ilegivel")
            regs.append(reg)
            continue
        if enc != "utf-8":
            reg.defeitos.append("encoding_latin1")
        regs.append(_normalizar(reg))
    TOTAIS_DECLARADOS[caminho.name] = totais[-1] if totais else None
    return regs


TOTAIS_DECLARADOS: dict[str, int | None] = {}


def _trailer(linha: str) -> int | None:
    """Linha de rodapé com a contagem declarada de registros (TOTAL|1000|... ou 99999999TOTAL 000001000)."""
    m = re.match(r"^\s*(?:9{8})?TOTAL[|; ]+0*(\d+)", linha.strip(), flags=re.I)
    return int(m[1]) if m else None


def _linha_txt(caminho, linha, n) -> Registro | None:
    if linha.count(";") >= 7:
        p = linha.split(";")
        p += [""] * (9 - len(p))
        bruto = dict(zip(["protocolo", "data", "valor", "favorecido", "cnpj",
                          "centro_custo", "forma", "conta_destino", "via"], p))
        return Registro(caminho.name, "txt", "txt_ponto_virgula", f"linha{n}", bruto)
    if linha.count("|") >= 7:
        p = linha.split("|")
        p += [""] * (9 - len(p))
        bruto = dict(zip(["data", "favorecido", "cnpj", "valor", "forma",
                          "centro_custo", "protocolo", "via", "conta_destino"], p))
        return Registro(caminho.name, "txt", "txt_pipe", f"linha{n}", bruto)
    if re.match(r"^[\d ]{8}[\d -]{13}[\d ]{14}[A-Z ]", linha):
        bruto, pos = {}, 0
        for nome, tam in LARGURA_FIXA:
            bruto[nome] = linha[pos:pos + tam]
            pos += tam
        v = bruto["valor"].strip()
        dig = re.sub(r"\D", "", v)
        bruto["valor"] = (("-" if "-" in v else "") + f"{int(dig) / 100:.2f}") if dig else None
        bruto = {k: (val.strip() if isinstance(val, str) else val) for k, val in bruto.items()}
        reg = Registro(caminho.name, "txt", "txt_largura_fixa", f"linha{n}", bruto)
        if len(linha.rstrip("\r\n")) != 103:
            reg.defeitos.append("largura_fixa_tamanho_errado")
        return reg
    return None


# ------------------------------------------------------------------- Excel

SINONIMOS = {
    "protocolo": {"protocolo", "id"},
    "data": {"data", "dt. pagamento", "data_pgto"},
    "valor": {"valor", "valor (r$)", "vlr"},
    "favorecido": {"favorecido", "fornecedor", "razao_social"},
    "cnpj": {"cnpj", "cnpj/cpf"},
    "centro_custo": {"centro de custo", "c. custo", "cc"},
    "forma": {"forma", "meio de pagamento", "tipo"},
    "conta_destino": {"conta destino", "dados bancários", "destino"},
    "via": {"via", "emissão"},
}
_INV = {s: campo for campo, ss in SINONIMOS.items() for s in ss}


def _mapear_cabecalho(linha) -> dict[int, str] | None:
    mapa = {}
    for i, c in enumerate(linha):
        if isinstance(c, str) and c.strip().lower() in _INV:
            mapa[i] = _INV[c.strip().lower()]
    return mapa if len(mapa) >= 7 else None


def ler_excel(caminho: Path) -> list[Registro]:
    wb = openpyxl.load_workbook(caminho, read_only=True, data_only=True)
    regs: list[Registro] = []
    for ws in wb.worksheets:
        mapa = None
        for n, linha in enumerate(ws.iter_rows(values_only=True), start=1):
            if mapa is None:
                mapa = _mapear_cabecalho(linha)
                continue
            if all(c is None or (isinstance(c, str) and not c.strip()) for c in linha):
                continue
            if _mapear_cabecalho(linha):  # cabeçalho repetido no meio da aba
                continue
            bruto = {campo: (linha[i] if i < len(linha) else None) for i, campo in mapa.items()}
            if isinstance(bruto.get("protocolo"), str) and "TOTAL" in bruto["protocolo"].upper():
                TOTAIS_DECLARADOS[f"{caminho.name}!{ws.title}"] = None
                continue  # linha de total da planilha, não é pagamento
            reg = Registro(caminho.name, "excel", "excel", f"{ws.title}!{n}", bruto)
            regs.append(_normalizar(reg))
    wb.close()
    return regs


# ------------------------------------------------------------------ geral

def ler_arquivo(caminho: Path) -> list[Registro]:
    """Escolhe o leitor pelo conteúdo do arquivo, não pelo nome."""
    inicio = caminho.read_bytes()[:64]
    if inicio.startswith(b"PK"):
        return ler_excel(caminho)
    if inicio.lstrip().startswith(b"<"):
        return ler_xml(caminho)
    return ler_txt(caminho)


def ler_comprovantes(pasta: Path) -> list[Registro]:
    regs: list[Registro] = []
    for caminho in sorted(p for p in pasta.rglob("*") if p.is_file()):
        regs.extend(ler_arquivo(caminho))
    return regs
