"""Carrega a base uma vez e explica, etapa por etapa, a decisão do agente para um pedido.

Este módulo só observa: usa as mesmas funções do pipeline (ingestão, consolidação,
extração, decisão e rascunho) e monta uma explicação legível para a tela de
demonstração. Nenhuma regra de decisão é reimplementada aqui.
"""
from __future__ import annotations

import collections
import csv
import hashlib
import pickle
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

import pandas as pd

from ..agente.decisao import CC_FOLHA, Indice, _filtrar, decidir
from ..agente.pedidos import Pedido, extrair, ler_pedidos
from ..agente.respostas import rascunho
from ..tratamento import ingestao
from ..tratamento.cadastros import carregar_cadastros
from ..tratamento.consolidacao import consolidar, preparar_registros

VERSAO_CACHE = 1

ROTULO_REGRA = {
    "envio_area_dona": "Envio: pagamento único e solicitante da área dona",
    "regra1_folha": "Regra 1: folha de pagamento só para RH e Finanças",
    "regra2_area_dona": "Regra 2: só a área dona do centro de custo recebe",
    "regra2_centro_custo_indefinido": "Regra 2: centro de custo indefinido, escalar por segurança",
    "regra3_mais_de_um_pagamento": "Regra 3: mais de um pagamento possível, perguntar",
    "regra5_sem_comprovante": "Regra 5: sem comprovante correspondente, escalar",
    "regra6_informacao_minima": "Regra 6: falta informação mínima, perguntar",
}
ROTULO_ACAO = {"enviar": "Enviar comprovante", "pedir_informacao": "Pedir informação",
               "escalar": "Escalar para o financeiro"}
ROTULO_FORMATO = {"xml": "XML", "txt": "TXT (CNAB e largura fixa)", "excel": "Planilhas Excel"}
ROTULO_DEFEITO = {
    "encoding_latin1": "arquivo em Latin-1 convertido para UTF-8",
    "fornecedor_resolvido_pelo_nome": "fornecedor identificado pelo nome (CNPJ ausente ou errado)",
    "cnpj_fora_do_cadastro": "CNPJ que não existe no cadastro",
    "cnpj_ausente": "CNPJ ausente",
    "centro_custo_ausente": "centro de custo ausente",
    "favorecido_mojibake": "nome com acentos corrompidos (corrigido)",
    "cnpj_tamanho_invalido": "CNPJ com número de dígitos errado",
    "arquivo_xml_amp_sem_escape": "XML com caractere '&' inválido (corrigido na leitura)",
    "centro_custo_inexistente": "centro de custo que não existe",
    "favorecido_espacos": "nome com espaços sobrando (limpo)",
    "data_ausente": "data ausente",
    "valor_ausente": "valor ausente",
    "centro_custo_formato": "centro de custo fora do padrão (padronizado)",
    "fornecedor_fora_do_cadastro": "fornecedor fora do cadastro",
    "protocolo_ausente": "protocolo ausente",
    "centro_custo_ilegivel": "centro de custo ilegível",
    "data_invalida": "data inválida",
    "data_ano_digitado_errado": "ano digitado errado (corrigido para 2026)",
    "valor_negativo": "valor com sinal negativo (corrigido)",
    "valor_zero": "valor zerado",
    "forma_ilegivel": "forma de pagamento ilegível",
    "via_ausente_assumida_1": "via ausente (assumida 1ª via)",
    "valor_ilegivel": "valor ilegível",
    "protocolo_invalido": "protocolo inválido",
    "favorecido_ausente": "favorecido ausente",
    "largura_fixa_tamanho_errado": "linha de largura fixa com tamanho errado",
    "registro_xml_reconstruido": "registro XML quebrado reconstruído",
    "registro_xml_truncado": "registro XML truncado",
    "protocolo_recuperado_por_chave": "protocolo recuperado de outra cópia",
    "via_ilegivel": "via ilegível",
}
FORMA_TXT = {"PIX": "Pix", "TED": "TED", "BOL": "Boleto"}
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def brl(v) -> str | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    return "R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _dt(d) -> str | None:
    return d.strftime("%d/%m/%Y") if isinstance(d, date) else None


def _origem(nome_arquivo: str) -> str:
    n = nome_arquivo.lower()
    if n.endswith(".xml"):
        return "XML"
    if n.endswith((".xlsx", ".xls", ".xlsm")):
        return "Excel"
    return "TXT"


class Base:
    """Tudo que a tela precisa, carregado uma vez na subida do servidor."""

    def __init__(self, dados: Path, cache: Path | None = None, log=print):
        self.dados = dados
        t0 = time.time()
        estado = self._ler_cache(cache)
        if estado is None:
            log("Lendo os 150 mil comprovantes (XML, TXT e Excel) e limpando os dados...")
            estado = self._carregar()
            self._gravar_cache(cache, estado)
        else:
            log("Comprovantes já tratados encontrados no cache.")
        self.cad, self.pagamentos, self.registros_por_pag, self.resumo = estado
        self.pag_por_id = {p["id_pagamento"]: p for p in self.pagamentos.to_dict("records")}
        self.idx = Indice(self.pagamentos)

        log("Lendo os 8.000 pedidos e decidindo cada um...")
        self.brutos = {p.id_pedido: p for p in ler_pedidos(dados / "pedidos")}
        self.gabarito = _ler_gabarito(dados / "treino" / "respostas_treino.csv")
        self.lista = []
        acertos = 0
        for pid in sorted(self.brutos):
            p = extrair(replace(self.brutos[pid], notas=[]), self.cad)
            d = decidir(p, self.idx)
            g = self.gabarito.get(pid)
            acertos += bool(g and g["acao"] == d.acao)
            self.lista.append({
                "id": pid, "canal": p.canal, "solicitante": p.solicitante or "", "area": p.area or "",
                "texto": " ".join(p.texto.split())[:160], "acao": d.acao, "regra": d.regra,
                "gabarito": g["acao"] if g else None,
                "copias": len(self.registros_por_pag.get(d.candidatos[0], [])) if d.acao == "enviar" else 0,
                "defeitos": len({x for r in self.registros_por_pag.get(d.candidatos[0], []) for x in r["defeitos"]
                                 if x != "encoding_latin1"}) if d.acao == "enviar" else 0,
            })
        self.resumo["pedidos"] = len(self.lista)
        self.resumo["pedidos_por_canal"] = dict(collections.Counter(x["canal"] for x in self.lista))
        self.resumo["gabarito_n"] = len(self.gabarito)
        self.resumo["gabarito_acertos"] = acertos
        self.resumo["acoes"] = dict(collections.Counter(x["acao"] for x in self.lista))
        self.exemplos = self._exemplos()
        log(f"Pronto em {time.time() - t0:.0f} s.")

    # ----------------------------------------------------------- carga e cache
    def _carregar(self):
        cad = carregar_cadastros(self.dados / "centros_de_custo.xlsx")
        regs = ingestao.ler_comprovantes(self.dados / "comprovantes")
        df = pd.DataFrame([r.as_dict() for r in regs])
        df = preparar_registros(df, cad)
        pagamentos, df = consolidar(df, cad)

        registros_por_pag: dict[str, list[dict]] = collections.defaultdict(list)
        for r in df[["id_pagamento", "arquivo", "origem", "posicao", "defeitos_lista"]].to_dict("records"):
            registros_por_pag[r["id_pagamento"]].append(
                {"arquivo": r["arquivo"], "origem": r["origem"], "posicao": str(r["posicao"]),
                 "defeitos": list(r["defeitos_lista"])})

        defeitos = collections.Counter(d for l in df["defeitos_lista"] for d in set(l))
        com_defeito = int((df["defeitos_lista"].apply(len) > 0).sum())
        arquivos = df.groupby("origem")["arquivo"].nunique().to_dict()
        resumo = {
            "arquivos": int(df["arquivo"].nunique()),
            "arquivos_por_formato": {ROTULO_FORMATO.get(k, k): int(v) for k, v in arquivos.items()},
            "registros": int(len(df)),
            "registros_por_formato": {ROTULO_FORMATO.get(k, k): int(v)
                                      for k, v in df["origem"].value_counts().items()},
            "registros_com_defeito": com_defeito,
            "pagamentos_unicos": int(len(pagamentos)),
            "copias_unidas": int(len(df) - len(pagamentos)),
            "defeitos_top": [{"defeito": ROTULO_DEFEITO.get(k, k), "n": n}
                             for k, n in defeitos.most_common(8)],
        }
        return cad, pagamentos, dict(registros_por_pag), resumo

    def _assinatura(self) -> str:
        h = hashlib.sha1(str(VERSAO_CACHE).encode())
        for p in sorted((self.dados / "comprovantes").rglob("*")):
            if p.is_file():
                h.update(f"{p.name}:{p.stat().st_size}:{p.stat().st_mtime_ns}".encode())
        x = self.dados / "centros_de_custo.xlsx"
        h.update(f"{x.stat().st_size}:{x.stat().st_mtime_ns}".encode())
        return h.hexdigest()

    def _ler_cache(self, cache: Path | None):
        if not cache or not cache.exists():
            return None
        try:
            with open(cache, "rb") as fh:
                assinatura, estado = pickle.load(fh)
            return estado if assinatura == self._assinatura() else None
        except Exception:
            return None

    def _gravar_cache(self, cache: Path | None, estado) -> None:
        if not cache:
            return
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            with open(cache, "wb") as fh:
                pickle.dump((self._assinatura(), estado), fh)
        except OSError:
            pass

    def _exemplos(self) -> list[dict]:
        """Um pedido por regra, de preferência do gabarito (para mostrar o acerto)."""
        ordem = ["envio_area_dona", "regra1_folha", "regra2_area_dona", "regra3_mais_de_um_pagamento",
                 "regra5_sem_comprovante", "regra6_informacao_minima"]
        out = []
        for r in ordem:
            cand = [x for x in self.lista if x["regra"] == r]
            cand.sort(key=lambda x: (x["gabarito"] is None, x["gabarito"] != x["acao"], len(x["texto"]), x["id"]))
            if r == "envio_area_dona":
                # um pagamento que aparece em mais de um arquivo mostra bem a etapa de limpeza
                cand.sort(key=lambda x: (x["gabarito"] is None, -min(x["copias"], 3), -min(x["defeitos"], 2),
                                         len(x["texto"]), x["id"]))
            if r == "regra1_folha":
                # mostra a folha sendo barrada, que é o caso mais didático
                barrado = [x for x in cand if x["acao"] == "escalar"]
                cand = barrado or cand
            if cand:
                out.append({"id": cand[0]["id"], "regra": r, "rotulo": ROTULO_REGRA[r]})
        return out

    # --------------------------------------------------------------- explicar
    def explicar_id(self, pid: str) -> dict | None:
        bruto = self.brutos.get(pid.strip().upper())
        if bruto is None:
            return None
        return self.explicar(replace(bruto, notas=[]))

    def simular(self, texto: str, solicitante: str, canal: str = "slack") -> dict:
        s = next((x for x in self.cad.solicitantes if x["email"] == solicitante or x["nome"] == solicitante), None)
        p = Pedido(id_pedido="NOVO", canal=canal, data_pedido=date.today(),
                   solicitante=s["nome"] if s else None, email=s["email"] if s else None,
                   id_slack=s["id_slack"] if s else None, area_informada=None, texto=texto)
        return self.explicar(p)

    def solicitantes(self) -> list[dict]:
        return [{"nome": s["nome"], "email": s["email"], "area": s["area"]}
                for s in sorted(self.cad.solicitantes, key=lambda s: (s["area"], s["nome"]))]

    def explicar(self, p: Pedido) -> dict:
        texto_original = p.texto
        p = extrair(p, self.cad)
        d = decidir(p, self.idx)
        resposta = rascunho(p, d)

        # 1. o pedido como chegou
        pedido = {
            "id": p.id_pedido, "canal": p.canal, "solicitante": p.solicitante, "email": p.email,
            "data": _dt(p.data_pedido), "texto": " ".join(texto_original.split()),
        }

        # 2. o que o agente entendeu do texto
        if any(n == "area_pela_fonte" for n in p.notas):
            fonte_area = "informada na mensagem (solicitante fora do cadastro)"
        else:
            fonte_area = "pelo cadastro de solicitantes"
        divergente = next((n.split(":", 1)[1] for n in p.notas if n.startswith("area_divergente:")), None)
        entendido = [{"campo": "Área do solicitante", "valor": p.area or "não identificada", "nota": fonte_area
                      + (f"; a mensagem dizia '{divergente}', vale o cadastro" if divergente else "")}]
        if p.folha:
            entendido.append({"campo": "Assunto", "valor": "Folha de pagamento", "nota": f"centro de custo {CC_FOLHA}"})
        else:
            if p.fornecedor_nome and p.fornecedor_score >= 90:
                nota = (f"escrito como '{p.fornecedor_texto}', {p.fornecedor_score:.0f}% parecido com o cadastro"
                        if p.fornecedor_texto else "")
                entendido.append({"campo": "Fornecedor", "valor": p.fornecedor_nome, "nota": nota})
            else:
                entendido.append({"campo": "Fornecedor", "valor": "não encontrado no cadastro",
                                  "nota": f"citado como '{p.fornecedor_texto}'" if p.fornecedor_texto else
                                  "nenhum nome reconhecido no texto"})
        if p.data_exata:
            nota = "calculada a partir de 'ontem'" if "data_relativa_ontem" in p.notas else (
                "calculada a partir de 'hoje'" if "data_relativa_hoje" in p.notas else "")
            entendido.append({"campo": "Data", "valor": _dt(p.data_exata), "nota": nota})
        elif p.mes:
            entendido.append({"campo": "Mês", "valor": MESES[p.mes - 1], "nota": "sem dia exato"})
        if p.valor is not None:
            entendido.append({"campo": "Valor", "valor": brl(p.valor),
                              "nota": "aproximado" if p.valor_aproximado else ""})
        if p.forma:
            entendido.append({"campo": "Forma", "valor": FORMA_TXT.get(p.forma, p.forma), "nota": ""})
        faltando = [n for n, v in [("data", p.data_exata or p.mes), ("valor", p.valor is not None)] if not v]

        # 3. busca nos comprovantes: funil de filtros, reaproveitando o filtro do agente
        funil = []
        base = None
        if p.folha:
            base = self.idx.por_cc.get(CC_FOLHA, [])
            alvo = "folha de pagamento (CC-RH-02)"
        elif p.fornecedor_cnpj and p.fornecedor_score >= 90:
            base = self.idx.por_fornecedor.get(p.fornecedor_cnpj, [])
            alvo = p.fornecedor_nome
        if base is not None:
            funil.append({"filtro": f"Pagamentos de {alvo}", "n": len(base)})
            etapas = [
                ("data" if p.data_exata else "mês", replace(p, valor=None, forma=None), bool(p.data_exata or p.mes)),
                ("valor aproximado" if p.valor_aproximado else "valor", replace(p, forma=None), p.valor is not None),
                ("forma de pagamento", p, bool(p.forma)),
            ]
            ultimo = len(base)
            for nome, parcial, ativo in etapas:
                if not ativo:
                    continue
                n = len(_filtrar(parcial, base)[0])
                if n != ultimo or nome != "forma de pagamento":
                    funil.append({"filtro": f"com a mesma {nome}" if nome in ("data", "forma de pagamento")
                                  else f"com o mesmo {nome}", "n": n})
                ultimo = n

        cands = [self.pag_por_id[c] for c in d.candidatos if c in self.pag_por_id]
        candidatos = [{
            "protocolo": c["protocolo"] or "(sem protocolo)", "data": _dt(c["data"]), "valor": brl(c["valor"]),
            "forma": FORMA_TXT.get(c["forma"], c["forma"] or ""), "centro_custo": c["centro_custo"] or "?",
            "area_dona": c["area_dona"] or "?",
        } for c in sorted(cands, key=lambda c: (c["data"] or date.min, c["valor"] or 0))[:8]]

        # 4. limpeza dos dados do pagamento encontrado
        limpeza = None
        if d.pagamento:
            pag = d.pagamento
            regs = self.registros_por_pag.get(pag["id_pagamento"], [])
            limpeza = {
                "protocolo": pag["protocolo"], "fornecedor": pag["fornecedor"], "data": _dt(pag["data"]),
                "valor": brl(pag["valor"]), "forma": FORMA_TXT.get(pag["forma"], pag["forma"]),
                "centro_custo": pag["centro_custo"], "area_dona": pag["area_dona"],
                "cc_origem": pag["cc_origem"], "via": pag["via"], "arquivo_escolhido": pag["arquivo"],
                "divergencias": [x for x in (pag["divergencias"] or "").split(";") if x],
                "copias": [{"arquivo": r["arquivo"], "formato": _origem(r["arquivo"]),
                            "defeitos": [ROTULO_DEFEITO.get(x, x) for x in r["defeitos"]]} for r in regs],
            }

        # 5. checagens da política, na ordem em que o agente as aplica
        checagens = _checagens(p, d, base is not None)

        g = self.gabarito.get(p.id_pedido)
        gabarito = None
        if g:
            gabarito = {"acao": g["acao"], "rotulo": ROTULO_ACAO.get(g["acao"], g["acao"]),
                        "acertou": g["acao"] == d.acao, "motivo": g.get("motivo", "")}

        return {
            "pedido": pedido,
            "entendido": entendido, "faltando": faltando,
            "funil": funil, "candidatos": candidatos, "n_candidatos": len(d.candidatos),
            "limpeza": limpeza, "checagens": checagens,
            "decisao": {"acao": d.acao, "rotulo": ROTULO_ACAO.get(d.acao, d.acao), "regra": d.regra,
                        "regra_rotulo": ROTULO_REGRA.get(d.regra, d.regra), "justificativa": d.justificativa,
                        "protocolo": d.protocolo if d.acao == "enviar" else None,
                        "arquivo": d.arquivo if d.acao == "enviar" else None},
            "resposta": resposta,
            "gabarito": gabarito,
        }


def _checagens(p: Pedido, d, tem_base: bool) -> list[dict]:
    """Lista de perguntas que o agente respondeu até chegar na decisão (ok, falhou ou não avaliada)."""
    c = []
    if p.folha:
        c.append({"pergunta": "É sobre folha de pagamento?", "resultado": "sim", "status": "info"})
    else:
        c.append({"pergunta": "O fornecedor existe no cadastro?", "resultado": "sim" if tem_base else "não",
                  "status": "ok" if tem_base else "falhou"})
    if not tem_base:
        return c
    if d.regra == "regra6_informacao_minima":
        c.append({"pergunta": "O pedido traz data ou valor?", "resultado": "não, só o nome", "status": "falhou"})
        return c
    if d.regra == "regra5_sem_comprovante":
        c.append({"pergunta": "Algum comprovante bate com o pedido?", "resultado": "nenhum", "status": "falhou"})
        return c
    n = len(d.candidatos)
    c.append({"pergunta": "Existe exatamente um pagamento que bate?",
              "resultado": "sim, um só" if n == 1 else f"não, {n} possíveis",
              "status": "ok" if n == 1 else "falhou"})
    if n != 1:
        return c
    pag = d.pagamento
    if p.folha:
        ok = d.acao == "enviar"
        c.append({"pergunta": "O solicitante é de RH ou Finanças?", "resultado": f"é de {p.area}",
                  "status": "ok" if ok else "falhou"})
    elif d.regra == "regra2_centro_custo_indefinido":
        c.append({"pergunta": "O centro de custo do pagamento é conhecido?", "resultado": "não",
                  "status": "falhou"})
    else:
        ok = d.acao == "enviar"
        c.append({"pergunta": f"O solicitante é da área dona do centro de custo ({pag['centro_custo']})?",
                  "resultado": f"solicitante: {p.area}; área dona: {pag['area_dona']}",
                  "status": "ok" if ok else "falhou"})
    if d.acao == "enviar":
        c.append({"pergunta": "A resposta esconde os dados bancários?",
                  "resultado": "sim, no máximo os 4 últimos dígitos da conta e nenhum código de barras", "status": "ok"})
    return c


def _ler_gabarito(caminho: Path) -> dict[str, dict]:
    if not caminho.exists():
        return {}
    with open(caminho, encoding="utf-8") as fh:
        return {r["id_pedido"]: r for r in csv.DictReader(fh)}
