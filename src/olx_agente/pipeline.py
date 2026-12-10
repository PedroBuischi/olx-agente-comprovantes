"""Executa o fluxo completo: ingestão -> qualidade -> pedidos -> decisão -> respostas -> saídas."""
from __future__ import annotations

import argparse
import collections
import csv
import json
import time
from pathlib import Path

import pandas as pd

from .tratamento import ingestao
from .agente.decisao import Indice, decidir
from .tratamento.cadastros import carregar_cadastros
from .tratamento.consolidacao import consolidar, preparar_registros
from .agente.pedidos import extrair, ler_pedidos
from .tratamento.qualidade import gerar_relatorio_qualidade
from .agente.respostas import rascunho

COLUNAS = ["id_pedido", "acao", "protocolo", "arquivo", "justificativa", "resposta_rascunho"]


def executar(dados: Path, saida: Path, incluir_treino: bool = False) -> dict:
    t0 = time.time()
    saida.mkdir(parents=True, exist_ok=True)
    cad = carregar_cadastros(dados / "centros_de_custo.xlsx")

    regs = ingestao.ler_comprovantes(dados / "comprovantes")
    df = pd.DataFrame([r.as_dict() for r in regs])
    df = preparar_registros(df, cad)
    pagamentos, df = consolidar(df, cad)

    pedidos = [extrair(p, cad) for p in ler_pedidos(dados / "pedidos")]
    idx = Indice(pagamentos)
    decisoes = [decidir(p, idx) for p in pedidos]

    treino = _ler_treino(dados / "treino" / "respostas_treino.csv")
    linhas = []
    for p, d in sorted(zip(pedidos, decisoes), key=lambda x: x[0].id_pedido):
        if not incluir_treino and p.id_pedido in treino:
            continue
        linhas.append({
            "id_pedido": p.id_pedido, "acao": d.acao,
            "protocolo": protocolo_saida(d), "arquivo": arquivo_saida(d),
            "justificativa": d.justificativa, "resposta_rascunho": rascunho(p, d),
        })
    with open(saida / "predicoes.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUNAS)
        w.writeheader()
        w.writerows(linhas)

    # trilha de auditoria: regra disparada e campos extraídos por pedido
    with open(saida / "auditoria_decisoes.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id_pedido", "canal", "area", "acao", "regra", "fornecedor", "score_fornecedor",
                    "data", "mes", "valor", "valor_aproximado", "folha", "n_candidatos",
                    "protocolo_encontrado", "arquivo_encontrado", "justificativa", "resposta_rascunho"])
        for p, d in zip(pedidos, decisoes):
            w.writerow([p.id_pedido, p.canal, p.area, d.acao, d.regra, p.fornecedor_nome or "",
                        round(p.fornecedor_score, 1), p.data_exata or "", p.mes or "", p.valor or "",
                        p.valor_aproximado, p.folha, len(d.candidatos), d.protocolo or "", d.arquivo or "",
                        d.justificativa, rascunho(p, d)])

    avaliacao = avaliar(pedidos, decisoes, treino)
    (saida / "avaliacao_treino.json").write_text(json.dumps(avaliacao, ensure_ascii=False, indent=2), encoding="utf-8")
    gerar_relatorio_qualidade(df, pagamentos, saida / "relatorio_qualidade_dados.md",
                              totais_declarados=ingestao.TOTAIS_DECLARADOS)

    resumo = {
        "registros_lidos": len(df), "pagamentos_unicos": len(pagamentos), "pedidos": len(pedidos),
        "linhas_predicoes": len(linhas),
        "acoes": dict(collections.Counter(l["acao"] for l in linhas)),
        "regras": dict(collections.Counter(d.regra for d in decisoes)),
        "avaliacao_treino": {k: avaliacao[k] for k in ("acerto_acao", "acerto_protocolo_envios",
                                                       "acerto_arquivo_envios", "acerto_linha_completa",
                                                       "envios_indevidos")},
        "segundos": round(time.time() - t0, 1),
    }
    (saida / "resumo_execucao.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2), encoding="utf-8")
    return resumo


def _ler_treino(caminho: Path) -> dict[str, dict]:
    if not caminho.exists():
        return {}
    with open(caminho, encoding="utf-8") as fh:
        return {r["id_pedido"]: r for r in csv.DictReader(fh)}


MAX_CANDIDATOS = 6


def protocolo_saida(d) -> str:
    """Coluna protocolo no padrão do gabarito de treino.

    enviar e escalar por permissão (folha ou área dona): o protocolo do pagamento encontrado.
    pedir_informacao com mais de um pagamento possível: os candidatos, separados por " | ",
    até 6 e depois "...". Demais casos: vazio.
    """
    if d.protocolo and (d.acao == "enviar" or d.regra in ("regra1_folha", "regra2_area_dona")):
        return d.protocolo
    if d.regra == "regra3_mais_de_um_pagamento":
        cands = sorted(c for c in d.candidatos if c.startswith("PAG-"))
        if len(cands) > MAX_CANDIDATOS:
            cands = cands[:MAX_CANDIDATOS] + ["..."]
        return " | ".join(cands)
    return ""


def arquivo_saida(d) -> str:
    if d.arquivo and (d.acao == "enviar" or d.regra in ("regra1_folha", "regra2_area_dona")):
        return d.arquivo
    return ""


def avaliar(pedidos, decisoes, treino: dict[str, dict]) -> dict:
    dec = {d.id_pedido: d for d in decisoes}
    conf = collections.Counter()
    acerto = envios = prot_ok = arq_ok = graves = linha_ok = 0
    erros = []
    for pid, g in treino.items():
        d = dec[pid]
        conf[f"{g['acao']} -> {d.acao}"] += 1
        if d.acao == g["acao"]:
            acerto += 1
        if g["acao"] == "enviar":
            envios += 1
            prot_ok += d.acao == "enviar" and d.protocolo == g["protocolo"]
            arq_ok += d.acao == "enviar" and d.arquivo == g["arquivo"]
        linha_ok += (d.acao == g["acao"] and protocolo_saida(d) == g["protocolo"]
                     and arquivo_saida(d) == g["arquivo"])
        if d.acao == "enviar" and g["acao"] != "enviar":
            graves += 1
        if d.acao != g["acao"] or protocolo_saida(d) != g["protocolo"] or arquivo_saida(d) != g["arquivo"]:
            erros.append({"id_pedido": pid, "esperado": g["acao"], "previsto": d.acao, "regra": d.regra})
    n = len(treino) or 1
    return {
        "n": len(treino), "acerto_acao": round(acerto / n, 4),
        "acerto_protocolo_envios": round(prot_ok / (envios or 1), 4),
        "acerto_arquivo_envios": round(arq_ok / (envios or 1), 4),
        "acerto_linha_completa": round(linha_ok / n, 4),
        "envios_indevidos": graves, "matriz_confusao": dict(conf), "erros": erros,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Agente de comprovantes de pagamento")
    ap.add_argument("--dados", type=Path, default=Path("data/raw/base_candidato"))
    ap.add_argument("--saida", type=Path, default=Path("outputs"))
    ap.add_argument("--incluir-treino", action="store_true",
                    help="inclui em predicoes.csv também os 200 pedidos do gabarito (padrão: só os 7.800 sem gabarito)")
    args = ap.parse_args()
    if not (args.dados / "pedidos").exists():
        raise SystemExit(f"Base não encontrada em {args.dados}. Descompacte base_candidato.zip em data/raw/ "
                         "(veja docs/rodar_localmente.md).")
    resumo = executar(args.dados, args.saida, incluir_treino=args.incluir_treino)
    print(json.dumps(resumo, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
