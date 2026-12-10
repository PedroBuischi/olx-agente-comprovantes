"""Demonstração para a banca: mostra, pedido a pedido, o que chegou e o que o agente decidiu.

Uso (depois de rodar o pipeline uma vez):
    python -m olx_agente.demo                 # um exemplo de cada regra
    python -m olx_agente.demo PED-0001 PED-0471
    python -m olx_agente.demo --regra regra1_folha --n 3
"""
from __future__ import annotations

import argparse
import csv
import sys
import textwrap
from pathlib import Path

from .agente.pedidos import ler_pedidos

ROTULO = {
    "envio_area_dona": "Envio: pagamento único e solicitante da área dona",
    "regra1_folha": "Regra 1: folha só para RH e Finanças",
    "regra2_area_dona": "Regra 2: só a área dona do centro de custo recebe",
    "regra3_mais_de_um_pagamento": "Regra 3: mais de um pagamento possível, perguntar",
    "regra5_sem_comprovante": "Regra 5: sem comprovante correspondente, escalar",
    "regra6_informacao_minima": "Regra 6: falta informação mínima, perguntar",
}
ACAO = {"enviar": "ENVIAR", "pedir_informacao": "PEDIR INFORMAÇÃO", "escalar": "ESCALAR PARA HUMANO"}


def _ler_csv(caminho: Path) -> dict[str, dict]:
    with open(caminho, encoding="utf-8", newline="") as fh:
        return {l["id_pedido"]: l for l in csv.DictReader(fh)}


def mostrar(pid: str, pedido, aud: dict, gab: dict | None) -> None:
    linha = "=" * 78
    print(linha)
    print(f"{pid}  |  canal: {aud['canal']}  |  área do solicitante: {aud['area'] or '?'}")
    print(linha)
    print("PEDIDO RECEBIDO")
    texto = " ".join((pedido.texto if pedido else "").split())
    print(textwrap.indent(textwrap.fill(texto[:600], 74), "  "))
    print("\nO QUE O AGENTE ENTENDEU")
    campos = [("fornecedor", aud["fornecedor"]), ("data", aud["data"]), ("mês", aud["mes"]),
              ("valor", aud["valor"] + (" (aproximado)" if aud["valor_aproximado"] == "True" else "")),
              ("menciona folha", "sim" if aud["folha"] == "True" else ""),
              ("pagamentos candidatos", aud["n_candidatos"])]
    for nome, valor in campos:
        if valor:
            print(f"  {nome:<22} {valor}")
    print("\nDECISÃO")
    print(f"  ação                   {ACAO.get(aud['acao'], aud['acao'])}")
    print(f"  regra                  {ROTULO.get(aud['regra'], aud['regra'])}")
    if aud["protocolo_encontrado"]:
        print(f"  pagamento encontrado   {aud['protocolo_encontrado']} em {aud['arquivo_encontrado']}")
    print(textwrap.indent(textwrap.fill("justificativa: " + aud["justificativa"], 74), "  "))
    print("\nRASCUNHO DE RESPOSTA")
    print(textwrap.indent(aud["resposta_rascunho"] or "(sem rascunho)", "  "))
    if gab:
        ok = gab["acao"] == aud["acao"]
        print(f"\nGABARITO: {gab['acao']}  ->  {'ACERTOU' if ok else 'ERROU'}")
    print()


def main() -> None:
    ap = argparse.ArgumentParser(description="Demonstração das decisões do agente")
    ap.add_argument("ids", nargs="*", help="ids de pedido (ex.: PED-0001)")
    ap.add_argument("--regra", help="mostra pedidos de uma regra (ex.: regra1_folha)")
    ap.add_argument("--n", type=int, default=1, help="quantos exemplos por regra")
    ap.add_argument("--dados", type=Path, default=Path("data/raw/base_candidato"))
    ap.add_argument("--saida", type=Path, default=Path("outputs"))
    args = ap.parse_args()

    arq = args.saida / "auditoria_decisoes.csv"
    if not arq.exists():
        sys.exit("Rode o pipeline antes: python -m olx_agente")
    aud = _ler_csv(arq)
    gab_arq = args.dados / "treino" / "respostas_treino.csv"
    gab = _ler_csv(gab_arq) if gab_arq.exists() else {}
    pedidos = {p.id_pedido: p for p in ler_pedidos(args.dados / "pedidos")}

    if args.ids:
        ids = [i.upper() for i in args.ids]
    else:
        regras = [args.regra] if args.regra else list(ROTULO)
        ids = []
        for r in regras:
            # prefere pedidos do gabarito, para mostrar também o acerto
            doregra = sorted((i for i, a in aud.items() if a["regra"] == r), key=lambda i: (i not in gab, i))
            ids += doregra[: args.n]
    for pid in ids:
        if pid not in aud:
            print(f"{pid}: pedido não encontrado\n")
            continue
        mostrar(pid, pedidos.get(pid), aud[pid], gab.get(pid))


if __name__ == "__main__":
    main()
