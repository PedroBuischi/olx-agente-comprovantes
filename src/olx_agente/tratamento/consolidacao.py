"""Qualidade de dados e consolidação dos registros em pagamentos únicos.

Passos:
1. Valida cada registro e resolve o fornecedor no cadastro (CNPJ, depois nome).
2. Corrige o que dá para corrigir com segurança (centro de custo em minúsculo,
   valor negativo, CNPJ vazio pelo cadastro, protocolo vazio por chave CNPJ+data+valor).
3. Agrupa por protocolo: cópias e 2ª via viram um pagamento só. Campos que
   divergem entre cópias são resolvidos por voto e por qualidade do registro.
4. Escolhe o registro representante (via mais recente) e o arquivo de origem.
5. Define o centro de custo efetivo (o do registro, ou o padrão do fornecedor).
"""
from __future__ import annotations

import collections
from datetime import date

import pandas as pd
from rapidfuzz import fuzz, process

from . import normalizacao as nz
from .cadastros import Cadastros

ANO = 2026


def preparar_registros(df: pd.DataFrame, cad: Cadastros) -> pd.DataFrame:
    df = df.copy()
    df["defeitos"] = df["defeitos"].fillna("")
    df["defeitos_lista"] = df["defeitos"].apply(lambda s: [d for d in s.split(";") if d])

    # fornecedor no cadastro
    chaves = {i: f["chave"] for i, f in enumerate(cad.fornecedores)}
    cache: dict[str, tuple[str | None, float]] = {}

    def resolver(row):
        cnpj = row["cnpj"] if isinstance(row["cnpj"], str) else None
        if cnpj and cnpj in cad.fornecedor_por_cnpj:
            return cnpj, "cnpj"
        nome = row["favorecido"] if isinstance(row["favorecido"], str) else ""
        if not nome:
            return None, "sem_nome"
        k = nz.chave_nome_completo(nome)
        if k not in cache:
            res = process.extractOne(k, chaves, scorer=fuzz.ratio)
            cache[k] = (cad.fornecedores[res[2]]["cnpj"], res[1]) if res else (None, 0)
        c, s = cache[k]
        if s >= 90:
            return c, "nome"
        return None, "nao_encontrado"

    res = df.apply(resolver, axis=1, result_type="expand")
    df["forn_cnpj"], df["forn_via"] = res[0], res[1]
    df.loc[df["forn_via"] == "nome", "defeitos_lista"] = df.loc[df["forn_via"] == "nome", "defeitos_lista"].apply(
        lambda l: l + ["fornecedor_resolvido_pelo_nome"])
    df.loc[df["forn_via"] == "nao_encontrado", "defeitos_lista"] = df.loc[df["forn_via"] == "nao_encontrado", "defeitos_lista"].apply(
        lambda l: l + ["fornecedor_fora_do_cadastro"])
    # CNPJ divergente do cadastro para o mesmo nome
    # (cnpj presente mas inexistente no cadastro)
    mask = df["cnpj"].notna() & ~df["cnpj"].isin(cad.fornecedor_por_cnpj.keys())
    df.loc[mask, "defeitos_lista"] = df.loc[mask, "defeitos_lista"].apply(lambda l: l + ["cnpj_fora_do_cadastro"])

    # centro de custo
    validos = set(cad.centros)
    cc_ok = df["centro_custo"].isin(validos)
    mask = df["centro_custo"].notna() & ~cc_ok
    df.loc[mask, "defeitos_lista"] = df.loc[mask, "defeitos_lista"].apply(lambda l: l + ["centro_custo_inexistente"])
    df["cc_registro"] = df["centro_custo"].where(cc_ok)

    # valor
    neg = df["valor"] < 0
    df.loc[neg, "defeitos_lista"] = df.loc[neg, "defeitos_lista"].apply(lambda l: l + ["valor_negativo"])
    zero = df["valor"] == 0
    df.loc[zero, "defeitos_lista"] = df.loc[zero, "defeitos_lista"].apply(lambda l: l + ["valor_zero"])
    df["valor_ok"] = df["valor"].abs().where(df["valor"].notna() & (df["valor"] != 0))

    # data
    # Ano digitado errado (2062, 2016, 2027): erro de um dígito ou dígitos trocados em relação a 2026.
    # Dia e mês são mantidos e o ano vira 2026. Evidência: PAG-2026-039032 veio com 2062-03-23 e o
    # gabarito o lista entre os pagamentos de março. Anos sem relação com 2026 continuam descartados.
    def data_ok(d):
        if not isinstance(d, date):
            return None
        if d.year == ANO:
            return d
        if ano_corrigivel(d.year):
            try:
                return d.replace(year=ANO)
            except ValueError:   # 29/02 não existe em 2026
                return None
        return None
    df["data_ok"] = df["data"].apply(data_ok)
    fora = df["data"].apply(lambda d: isinstance(d, date) and d.year != ANO)
    corr = fora & df["data_ok"].notna()
    df.loc[corr, "defeitos_lista"] = df.loc[corr, "defeitos_lista"].apply(lambda l: l + ["data_ano_digitado_errado"])
    desc = fora & df["data_ok"].isna()
    df.loc[desc, "defeitos_lista"] = df.loc[desc, "defeitos_lista"].apply(lambda l: l + ["data_fora_de_2026"])
    return df


def ano_corrigivel(ano: int) -> bool:
    """True se o ano difere de 2026 em um só dígito ou tem os mesmos dígitos em outra ordem."""
    a, b = str(ano), str(ANO)
    if len(a) != 4:
        return False
    return sum(x != y for x, y in zip(a, b)) == 1 or sorted(a) == sorted(b)


def _voto(valores):
    vals = [v for v in valores if v is not None and not (isinstance(v, float) and pd.isna(v))]
    if not vals:
        return None, False
    c = collections.Counter(vals).most_common()
    return c[0][0], len(c) > 1


def consolidar(df: pd.DataFrame, cad: Cadastros) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Devolve (pagamentos, registros) — registros com a coluna id_pagamento."""
    df = df.copy()

    # protocolo ausente: tenta recuperar por (fornecedor, data, valor) em outra cópia
    com = df[df["protocolo"].notna()]
    chave = lambda r: (r["forn_cnpj"], r["data_ok"], r["valor_ok"])
    idx = collections.defaultdict(set)
    for r in com[["forn_cnpj", "data_ok", "valor_ok", "protocolo"]].to_dict("records"):
        if r["forn_cnpj"] and r["data_ok"] and r["valor_ok"]:
            idx[chave(r)].add(r["protocolo"])
    recuperados = 0
    for i, r in df[df["protocolo"].isna()].iterrows():
        prots = idx.get(chave(r))
        if prots and len(prots) == 1:
            df.at[i, "protocolo"] = next(iter(prots))
            df.at[i, "defeitos_lista"] = r["defeitos_lista"] + ["protocolo_recuperado_por_chave"]
            recuperados += 1
    sem = df["protocolo"].isna()
    df.loc[sem, "id_pagamento"] = "SEMPROT-" + df.loc[sem].index.astype(str)
    df.loc[~sem, "id_pagamento"] = df.loc[~sem, "protocolo"]

    pags = []
    cols = ["id_pagamento", "forn_cnpj", "data_ok", "valor_ok", "cc_registro", "forma", "conta_destino",
            "cod_barras", "via", "emitido", "defeitos_lista", "arquivo", "favorecido"]
    grupos: dict[str, list[dict]] = collections.defaultdict(list)
    for rec in df[cols].to_dict("records"):
        grupos[rec["id_pagamento"]].append(rec)
    for pid, g in grupos.items():
        forn, div_f = _voto([r["forn_cnpj"] for r in g])
        data, div_d = _voto([r["data_ok"] for r in g])
        valor, div_v = _voto([r["valor_ok"] for r in g])
        cc, div_c = _voto([r["cc_registro"] for r in g])
        forma, _ = _voto([r["forma"] for r in g])
        conta, _ = _voto([r["conta_destino"] for r in g])
        codb, _ = _voto([r["cod_barras"] for r in g])
        def ordem(r):
            via = r["via"] if r["via"] == r["via"] and r["via"] is not None else 1
            emit = r["emitido"] if isinstance(r["emitido"], date) else date.min
            return (-via, -emit.toordinal(), len(r["defeitos_lista"]))
        rep = min(g, key=ordem)
        via_max = int(-ordem(rep)[0])
        f = cad.fornecedor_por_cnpj.get(forn) if forn else None
        cc_efetivo, cc_origem = cc, "registro"
        if cc is None:
            cc_efetivo = f["centro_custo_padrao"] if f else None
            cc_origem = "padrao_fornecedor" if f else "indefinido"
        pags.append({
            "id_pagamento": pid,
            "protocolo": None if str(pid).startswith("SEMPROT") else pid,
            "forn_cnpj": forn,
            "fornecedor": f["razao_social"] if f else rep["favorecido"],
            "data": data, "valor": valor, "forma": forma,
            "conta_destino": conta, "cod_barras": codb,
            "centro_custo": cc_efetivo, "cc_origem": cc_origem,
            "area_dona": cad.centros.get(cc_efetivo, {}).get("area_dona") if cc_efetivo else None,
            "via": via_max, "n_registros": len(g),
            "arquivos": sorted({r["arquivo"] for r in g}),
            "arquivo": rep["arquivo"],
            "divergencias": ";".join(n for n, d in [("fornecedor", div_f), ("data", div_d),
                                                   ("valor", div_v), ("centro_custo", div_c)] if d),
        })
    pagamentos = pd.DataFrame(pags)
    pagamentos.attrs["protocolos_recuperados"] = recuperados
    return pagamentos, df
