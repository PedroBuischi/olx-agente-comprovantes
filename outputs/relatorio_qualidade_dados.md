# Relatório de qualidade de dados

Gerado automaticamente por `olx_agente.tratamento.qualidade` a cada execução do pipeline.

## Visão geral

| Indicador | Valor |
| --- | --- |
| Arquivos de comprovantes lidos | 175 |
| Registros lidos | 150.014 |
| Registros sem nenhum defeito | 125.239 (83.5%) |
| Linhas duplicadas idênticas no mesmo arquivo | 467 |
| Pagamentos únicos após consolidação | 148.172 |
| Pagamentos com 2ª via | 568 |
| Pagamentos presentes em mais de um registro | 1842 |
| Pagamentos sem protocolo (não podem ser enviados) | 1030 |
| Pagamentos com centro de custo do padrão do fornecedor | 3481 |
| Pagamentos sem centro de custo determinável | 199 |

## Registros por origem e layout

| Origem | Layout | Arquivos | Registros |
| --- | --- | --- | --- |
| excel | excel | 25 | 50.022 |
| txt | txt_largura_fixa | 15 | 15.000 |
| txt | txt_pipe | 15 | 14.999 |
| txt | txt_ponto_virgula | 20 | 20.000 |
| xml | xml_v1 | 60 | 27.482 |
| xml | xml_v2 | 50 | 22.511 |

## Defeitos encontrados e tratamento

| Defeito | Registros | XML | TXT | Excel | Tratamento | Destino |
| --- | --- | --- | --- | --- | --- | --- |
| Arquivo TXT em Latin-1/CP1252, não UTF-8 (`encoding_latin1`) | 8000 | 0 | 8000 | 0 | Detecção automática e leitura em CP1252 | corrigido |
| Fornecedor só identificável pelo nome (com erros de grafia) (`fornecedor_resolvido_pelo_nome`) | 3510 | 1126 | 1168 | 1216 | Similaridade com o cadastro >= 90 | corrigido |
| CNPJ que não existe no cadastro de fornecedores (`cnpj_fora_do_cadastro`) | 2772 | 865 | 987 | 920 | Fornecedor identificado pelo nome | sinalizado |
| Registro sem CNPJ (`cnpj_ausente`) | 1800 | 561 | 620 | 619 | Fornecedor identificado pelo nome (similaridade >= 90) | corrigido |
| Registro sem centro de custo (`centro_custo_ausente`) | 1602 | 496 | 587 | 519 | Usa o de outra cópia ou o padrão do fornecedor (regra 2) | corrigido |
| Nome com acentuação corrompida (UTF-8 lido como Latin-1, ex.: 'ProduÃ§Ãµes') (`favorecido_mojibake`) | 1599 | 1599 | 0 | 0 | Recodificação automática | corrigido |
| CNPJ truncado ou com dígitos a mais (`cnpj_tamanho_invalido`) | 1510 | 454 | 567 | 489 | Fornecedor identificado pelo nome | corrigido |
| XML com '&' sem escape (ex.: 'Tavares & Bastos') (`arquivo_xml_amp_sem_escape`) | 1500 | 1500 | 0 | 0 | Escape automático antes do parse | corrigido |
| Centro de custo que não existe no cadastro (ex.: CC-RH-98) (`centro_custo_inexistente`) | 1477 | 519 | 484 | 474 | Tratado como ausente; usa o padrão do fornecedor | sinalizado |
| Nome do favorecido com espaços sobrando (`favorecido_espacos`) | 1245 | 394 | 463 | 388 | Espaços normalizados | corrigido |
| Registro sem data (`data_ausente`) | 1218 | 428 | 358 | 432 | Data obtida de outra cópia do mesmo protocolo, quando existe | sinalizado |
| Registro sem valor (`valor_ausente`) | 1160 | 366 | 414 | 380 | Valor obtido de outra cópia quando existe | sinalizado |
| Centro de custo em formato diferente (ex.: minúsculo) (`centro_custo_formato`) | 1024 | 327 | 341 | 356 | Normalizado para CC-XXX-NN | corrigido |
| Favorecido não encontrado no cadastro (`fornecedor_fora_do_cadastro`) | 980 | 297 | 370 | 313 | Registro não é usado para casar pedidos por fornecedor | sinalizado |
| Registro sem protocolo (`protocolo_ausente`) | 947 | 312 | 325 | 310 | Recupera por fornecedor+data+valor em outra cópia; senão vira pagamento sem protocolo | sinalizado |
| Centro de custo ilegível (`centro_custo_ilegivel`) | 641 | 152 | 317 | 172 | Tratado como ausente | sinalizado |
| Data impossível (ex.: 31/04/2026) (`data_invalida`) | 639 | 178 | 255 | 206 | Tratada como ausente; usa outra cópia quando existe | sinalizado |
| Ano da data digitado errado (2062, 2016, 2027 em vez de 2026) (`data_ano_digitado_errado`) | 464 | 169 | 146 | 149 | Dia e mês mantidos, ano corrigido para 2026 | corrigido |
| Valor com sinal negativo (`valor_negativo`) | 454 | 155 | 140 | 159 | Usado o valor absoluto | corrigido |
| Valor igual a zero (`valor_zero`) | 323 | 102 | 104 | 117 | Tratado como ausente; usa outra cópia quando existe | sinalizado |
| Forma de pagamento não reconhecida (`forma_ilegivel`) | 229 | 3 | 212 | 14 | Campo ignorado na busca | sinalizado |
| Campo via vazio (`via_ausente_assumida_1`) | 165 | 0 | 157 | 8 | Assumida 1ª via | corrigido |
| Valor que não é número (`valor_ilegivel`) | 153 | 0 | 151 | 2 | Tratado como ausente | sinalizado |
| Protocolo fora do padrão PAG-AAAA-NNNNNN (`protocolo_invalido`) | 86 | 0 | 85 | 1 | Tratado como ausente | sinalizado |
| Registro sem nome do favorecido (`favorecido_ausente`) | 82 | 3 | 69 | 10 | Fornecedor identificado pelo CNPJ | sinalizado |
| Linha de largura fixa com tamanho diferente de 103 (`largura_fixa_tamanho_errado`) | 64 | 0 | 64 | 0 | Leitura pelas posições; campos faltantes ficam vazios | sinalizado |
| Registro XML malformado (tag não fechada) (`registro_xml_reconstruido`) | 9 | 9 | 0 | 0 | Leitura registro a registro, campos extraídos por regex | corrigido |
| Campo via ilegível (`via_ilegivel`) | 6 | 0 | 0 | 6 | Tratado como 1ª via | sinalizado |
| Protocolo preenchido a partir de cópia idêntica (`protocolo_recuperado_por_chave`) | 3 | 0 | 3 | 0 | Fornecedor+data+valor idênticos e únicos | corrigido |
| Arquivo XML termina no meio de um registro (`registro_xml_truncado`) | 3 | 3 | 0 | 0 | Campos legíveis aproveitados; o resto fica vazio | sinalizado |

## Conferência com o rodapé dos TXT

Arquivos TXT trazem uma linha TOTAL com a quantidade declarada de registros.

| Arquivo | Declarado | Lido |
| --- | --- | --- |
| CNAB_0207.txt | 1000 | 1000 |
| CNAB_2001.txt | 1000 | 1000 |
| extrato_202603_12.txt | 1000 | 1000 |
| extrato_202605_22.txt | 1000 | 1000 |
| extrato_202606_26.txt | 1000 | 1000 |
| extrato_202610_50.txt | 999 | 999 |
| pagamentos_008.txt | 1000 | 1000 |
| pagamentos_009.txt | 1000 | 1000 |
| pagamentos_015.txt | 1000 | 1000 |
| pagamentos_020.txt | 1000 | 1000 |
| pagamentos_046.txt | 1000 | 1000 |
| saida_banco_2.txt | 1000 | 1000 |
| saida_banco_29.txt | 1000 | 1000 |
| saida_banco_33.txt | 1000 | 1000 |
| saida_banco_41.txt | 1000 | 1000 |
| saida_banco_49.txt | 1000 | 1000 |

## Divergências entre cópias do mesmo protocolo

Quando cópias do mesmo pagamento discordam, vale o valor mais frequente.

| Campo divergente | Pagamentos |
| --- | --- |
| nenhum | 0 |
