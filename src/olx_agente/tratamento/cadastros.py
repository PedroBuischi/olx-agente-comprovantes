"""Leitura de centros_de_custo.xlsx (centros de custo, fornecedores, solicitantes)."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import openpyxl

from . import normalizacao as nz


@dataclass
class Cadastros:
    centros: dict[str, dict]          # codigo -> {descricao, area_dona, restrito}
    fornecedores: list[dict]          # {razao_social, cnpj, centro_custo_padrao, chave}
    fornecedor_por_cnpj: dict[str, dict]
    solicitantes: list[dict]          # {nome, email, area, id_slack}

    def area_do_solicitante(self, *, nome=None, email=None, id_slack=None) -> str | None:
        for s in self.solicitantes:
            if id_slack and s["id_slack"] == id_slack:
                return s["area"]
            if email and s["email"].lower() == email.strip().lower():
                return s["area"]
        if nome:
            alvo = nz.sem_acento(nome).lower().strip()
            for s in self.solicitantes:
                if nz.sem_acento(s["nome"]).lower() == alvo:
                    return s["area"]
        return None


def carregar_cadastros(caminho: Path) -> Cadastros:
    wb = openpyxl.load_workbook(caminho, read_only=True, data_only=True)

    def linhas(aba):
        it = wb[aba].iter_rows(values_only=True)
        cab = [str(c).strip() for c in next(it)]
        return [dict(zip(cab, r)) for r in it if any(v is not None for v in r)]

    centros = {r["codigo"].strip(): r for r in linhas("centros_de_custo")}
    fornecedores = []
    for r in linhas("fornecedores"):
        f = {
            "razao_social": nz.limpar_espacos(r["razao_social"]),
            "cnpj": nz.parse_cnpj(r["cnpj"]),
            "centro_custo_padrao": nz.parse_centro_custo(r["centro_custo_padrao"]),
        }
        f["chave"] = nz.chave_nome_completo(f["razao_social"])
        fornecedores.append(f)
    solicitantes = [{k: (v.strip() if isinstance(v, str) else v) for k, v in r.items()}
                    for r in linhas("solicitantes")]
    wb.close()
    return Cadastros(
        centros=centros,
        fornecedores=fornecedores,
        fornecedor_por_cnpj={f["cnpj"]: f for f in fornecedores if f["cnpj"]},
        solicitantes=solicitantes,
    )
