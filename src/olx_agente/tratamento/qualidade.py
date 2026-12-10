"""Gera o relatório de qualidade de dados a partir dos defeitos registrados na leitura."""
from __future__ import annotations

import collections
from pathlib import Path

import pandas as pd

# defeito -> (descrição, tratamento, destino)
CATALOGO = {
    "encoding_latin1": ("Arquivo TXT em Latin-1/CP1252, não UTF-8", "Detecção automática e leitura em CP1252", "corrigido"),
    "arquivo_xml_amp_sem_escape": ("XML com '&' sem escape (ex.: 'Tavares & Bastos')", "Escape automático antes do parse", "corrigido"),
    "registro_xml_reconstruido": ("Registro XML malformado (tag não fechada)", "Leitura registro a registro, campos extraídos por regex", "corrigido"),
    "registro_xml_truncado": ("Arquivo XML termina no meio de um registro", "Campos legíveis aproveitados; o resto fica vazio", "sinalizado"),
    "largura_fixa_tamanho_errado": ("Linha de largura fixa com tamanho diferente de 103", "Leitura pelas posições; campos faltantes ficam vazios", "sinalizado"),
    "linha_ilegivel": ("Linha de TXT que não segue nenhum layout", "Ignorada", "descartado"),
    "protocolo_ausente": ("Registro sem protocolo", "Recupera por fornecedor+data+valor em outra cópia; senão vira pagamento sem protocolo", "sinalizado"),
    "protocolo_invalido": ("Protocolo fora do padrão PAG-AAAA-NNNNNN", "Tratado como ausente", "sinalizado"),
    "protocolo_recuperado_por_chave": ("Protocolo preenchido a partir de cópia idêntica", "Fornecedor+data+valor idênticos e únicos", "corrigido"),
    "data_ausente": ("Registro sem data", "Data obtida de outra cópia do mesmo protocolo, quando existe", "sinalizado"),
    "data_invalida": ("Data impossível (ex.: 31/04/2026)", "Tratada como ausente; usa outra cópia quando existe", "sinalizado"),
    "data_fora_de_2026": ("Data com ano diferente de 2026 (ex.: 2027)", "Tratada como ausente; usa outra cópia quando existe", "sinalizado"),
    "data_ano_digitado_errado": ("Ano da data digitado errado (2062, 2016, 2027 em vez de 2026)", "Dia e mês mantidos, ano corrigido para 2026", "corrigido"),
    "valor_ausente": ("Registro sem valor", "Valor obtido de outra cópia quando existe", "sinalizado"),
    "valor_ilegivel": ("Valor que não é número", "Tratado como ausente", "sinalizado"),
    "valor_negativo": ("Valor com sinal negativo", "Usado o valor absoluto", "corrigido"),
    "valor_zero": ("Valor igual a zero", "Tratado como ausente; usa outra cópia quando existe", "sinalizado"),
    "favorecido_espacos": ("Nome do favorecido com espaços sobrando", "Espaços normalizados", "corrigido"),
    "favorecido_mojibake": ("Nome com acentuação corrompida (UTF-8 lido como Latin-1, ex.: 'ProduÃ§Ãµes')", "Recodificação automática", "corrigido"),
    "favorecido_ausente": ("Registro sem nome do favorecido", "Fornecedor identificado pelo CNPJ", "sinalizado"),
    "cnpj_ausente": ("Registro sem CNPJ", "Fornecedor identificado pelo nome (similaridade >= 90)", "corrigido"),
    "cnpj_tamanho_invalido": ("CNPJ truncado ou com dígitos a mais", "Fornecedor identificado pelo nome", "corrigido"),
    "cnpj_fora_do_cadastro": ("CNPJ que não existe no cadastro de fornecedores", "Fornecedor identificado pelo nome", "sinalizado"),
    "fornecedor_resolvido_pelo_nome": ("Fornecedor só identificável pelo nome (com erros de grafia)", "Similaridade com o cadastro >= 90", "corrigido"),
    "fornecedor_fora_do_cadastro": ("Favorecido não encontrado no cadastro", "Registro não é usado para casar pedidos por fornecedor", "sinalizado"),
    "centro_custo_ausente": ("Registro sem centro de custo", "Usa o de outra cópia ou o padrão do fornecedor (regra 2)", "corrigido"),
    "centro_custo_formato": ("Centro de custo em formato diferente (ex.: minúsculo)", "Normalizado para CC-XXX-NN", "corrigido"),
    "centro_custo_ilegivel": ("Centro de custo ilegível", "Tratado como ausente", "sinalizado"),
    "centro_custo_inexistente": ("Centro de custo que não existe no cadastro (ex.: CC-RH-98)", "Tratado como ausente; usa o padrão do fornecedor", "sinalizado"),
    "forma_ilegivel": ("Forma de pagamento não reconhecida", "Campo ignorado na busca", "sinalizado"),
    "via_ausente_assumida_1": ("Campo via vazio", "Assumida 1ª via", "corrigido"),
    "via_ilegivel": ("Campo via ilegível", "Tratado como 1ª via", "sinalizado"),
}


def gerar_relatorio_qualidade(df: pd.DataFrame, pagamentos: pd.DataFrame, destino: Path,
                              totais_declarados: dict | None = None) -> None:
    cont = collections.Counter(d for lst in df["defeitos_lista"] for d in lst)
    por_origem = collections.defaultdict(collections.Counter)
    for origem, lst in zip(df["origem"], df["defeitos_lista"]):
        for d in lst:
            por_origem[d][origem] += 1
    n = len(df)
    limpos = sum(1 for lst in df["defeitos_lista"] if not lst)
    dup_exatas = int(df.duplicated(["arquivo", "protocolo", "data", "valor", "favorecido", "cnpj",
                                    "centro_custo", "forma", "via"]).sum())
    lin = [
        "# Relatório de qualidade de dados", "",
        "Gerado automaticamente por `olx_agente.tratamento.qualidade` a cada execução do pipeline.", "",
        "## Visão geral", "",
        "| Indicador | Valor |", "| --- | --- |",
        f"| Arquivos de comprovantes lidos | {df['arquivo'].nunique()} |",
        f"| Registros lidos | {n:,} |".replace(",", "."),
        f"| Registros sem nenhum defeito | {limpos:,} ({limpos / n:.1%}) |".replace(",", "."),
        f"| Linhas duplicadas idênticas no mesmo arquivo | {dup_exatas} |",
        f"| Pagamentos únicos após consolidação | {len(pagamentos):,} |".replace(",", "."),
        f"| Pagamentos com 2ª via | {(pagamentos['via'] == 2).sum()} |",
        f"| Pagamentos presentes em mais de um registro | {(pagamentos['n_registros'] > 1).sum()} |",
        f"| Pagamentos sem protocolo (não podem ser enviados) | {pagamentos['protocolo'].isna().sum()} |",
        f"| Pagamentos com centro de custo do padrão do fornecedor | {(pagamentos['cc_origem'] == 'padrao_fornecedor').sum()} |",
        f"| Pagamentos sem centro de custo determinável | {(pagamentos['cc_origem'] == 'indefinido').sum()} |",
        "", "## Registros por origem e layout", "",
        "| Origem | Layout | Arquivos | Registros |", "| --- | --- | --- | --- |",
    ]
    for (o, l), g in df.groupby(["origem", "layout"]):
        lin.append(f"| {o} | {l} | {g['arquivo'].nunique()} | {len(g):,} |".replace(",", "."))
    lin += ["", "## Defeitos encontrados e tratamento", "",
            "| Defeito | Registros | XML | TXT | Excel | Tratamento | Destino |",
            "| --- | --- | --- | --- | --- | --- | --- |"]
    for d, q in cont.most_common():
        desc, trat, dest = CATALOGO.get(d, (d, "-", "-"))
        po = por_origem[d]
        lin.append(f"| {desc} (`{d}`) | {q} | {po['xml']} | {po['txt']} | {po['excel']} | {trat} | {dest} |")
    if totais_declarados:
        lin += ["", "## Conferência com o rodapé dos TXT", "",
                "Arquivos TXT trazem uma linha TOTAL com a quantidade declarada de registros.", "",
                "| Arquivo | Declarado | Lido |", "| --- | --- | --- |"]
        lidos = df[df["origem"] == "txt"].groupby("arquivo").size()
        for arq, decl in sorted(totais_declarados.items()):
            if decl is None or arq not in lidos:
                continue
            marca = "" if decl == lidos[arq] else " (diferente)"
            lin.append(f"| {arq} | {decl} | {lidos[arq]}{marca} |")
    lin += ["", "## Divergências entre cópias do mesmo protocolo", "",
            "Quando cópias do mesmo pagamento discordam, vale o valor mais frequente.", "",
            "| Campo divergente | Pagamentos |", "| --- | --- |"]
    div = collections.Counter(x for s in pagamentos["divergencias"] for x in s.split(";") if x)
    for k, v in div.most_common():
        lin.append(f"| {k} | {v} |")
    if not div:
        lin.append("| nenhum | 0 |")
    destino.write_text("\n".join(lin) + "\n", encoding="utf-8")
