# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Gera a planilha: Preços, Conferência, Condições e Resumo."""
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

from leitor_precos.contrato import Leitura
from leitor_precos.regras.tabela import Linha, Situacao

ABA_PRECOS, ABA_CONFERENCIA = "Preços", "Conferência"
COLUNAS_PRECOS = ["Produto", "Variação", "Preço (R$)", "Situação", "Observação", "Código",
                  "Medidas (cm)", "Válido de", "Válido até", "Página", "ID"]
COLUNAS_CONFERENCIA = ["ID", "Produto", "Variação", "Situação", "Preço lido (R$)", "O que conferir",
                       "Página", "Decisão", "Preço confirmado (R$)", "Conferido por"]
DECISOES = ("Aprovar", "Corrigir", "Descartar")
PRECISA_DE_PESSOA = (Situacao.BLOQUEADO, Situacao.CONFERIR, Situacao.SOB_CONSULTA)

_CORES = {Situacao.CONFERIR: "FFF2CC", Situacao.BLOQUEADO: "F8CBAD",
          Situacao.SOB_CONSULTA: "DDEBF7", Situacao.NAO_DISPONIVEL: "EDEDED"}
_FONTE = "Arial"
_BORDA = Border(bottom=Side(style="thin", color="D9D9D9"))


@dataclass
class Execucao:
    arquivo: str
    origem_da_leitura: str
    momento: datetime
    precos_na_pagina: dict[int, int]


def gravar(linhas: list[Linha], leitura: Leitura, execucao: Execucao, destino: Path) -> Path:
    livro = Workbook()
    _aba_precos(livro.active, linhas)
    _aba_conferencia(livro.create_sheet(ABA_CONFERENCIA), linhas)
    _aba_condicoes(livro.create_sheet("Condições"), leitura)
    _aba_resumo(livro.create_sheet("Resumo"), linhas, leitura, execucao)
    destino.parent.mkdir(parents=True, exist_ok=True)
    livro.save(destino)
    return destino


def _cabecalho(aba, colunas: list[str], larguras: list[int]) -> None:
    aba.append(colunas)
    for i, largura in enumerate(larguras, start=1):
        celula = aba.cell(1, i)
        celula.font = Font(name=_FONTE, bold=True, color="FFFFFF", size=10)
        celula.fill = PatternFill("solid", fgColor="1F4E4A")
        numero = colunas[i - 1].endswith("(R$)")
        celula.alignment = Alignment(vertical="center", horizontal="right" if numero else "left",
                                     indent=0 if numero else 1, wrap_text=True)
        aba.column_dimensions[get_column_letter(i)].width = largura
    aba.row_dimensions[1].height = 30
    aba.freeze_panes = "A2"


def _formatar_corpo(aba, colunas: list[str], coluna_situacao: int) -> None:
    for linha in aba.iter_rows(min_row=2):
        cor = _CORES.get(linha[coluna_situacao - 1].value)
        for titulo, celula in zip(colunas, linha, strict=True):
            celula.font = Font(name=_FONTE, size=10)
            celula.border = _BORDA
            if titulo.endswith("(R$)"):
                celula.number_format = "#,##0.00"
                celula.alignment = Alignment(vertical="top", horizontal="right")
            elif titulo.startswith("Válido"):
                celula.number_format = "dd/mm/yyyy"
                celula.alignment = Alignment(vertical="top", horizontal="center")
            elif titulo == "Página":
                celula.alignment = Alignment(vertical="top", horizontal="center")
            else:
                quebra = titulo in ("Observação", "O que conferir")
                celula.alignment = Alignment(vertical="top", horizontal="left", indent=1, wrap_text=quebra)
        if cor:
            linha[coluna_situacao - 1].fill = PatternFill("solid", fgColor=cor)
    aba.auto_filter.ref = aba.dimensions


def _aba_precos(aba, linhas: list[Linha]) -> None:
    aba.title = ABA_PRECOS
    _cabecalho(aba, COLUNAS_PRECOS, [26, 36, 13, 15, 60, 11, 16, 12, 12, 8, 9])
    for x in linhas:
        aba.append([x.produto, x.variacao, x.preco_liberado, x.situacao.value, " ".join(x.motivos),
                    x.codigo, x.medidas, x.valido_de, x.valido_ate, x.pagina, x.id])
    _formatar_corpo(aba, COLUNAS_PRECOS, 4)


def _aba_conferencia(aba, linhas: list[Linha]) -> None:
    _cabecalho(aba, COLUNAS_CONFERENCIA, [9, 26, 32, 14, 13, 62, 8, 13, 15, 18])
    ordem = {situacao: i for i, situacao in enumerate(PRECISA_DE_PESSOA)}
    for x in sorted((x for x in linhas if x.situacao in ordem), key=lambda x: ordem[x.situacao]):
        aba.append([x.id, x.produto, x.variacao, x.situacao.value, x.preco, " ".join(x.motivos),
                    x.pagina, None, None, None])
    _formatar_corpo(aba, COLUNAS_CONFERENCIA, 4)
    if aba.max_row > 1:
        lista = DataValidation(type="list", formula1=f'"{",".join(DECISOES)}"', allow_blank=True,
                               showErrorMessage=True, error="Escolha uma opção da lista.")
        aba.add_data_validation(lista)
        lista.add(f"H2:H{aba.max_row}")
        for linha in aba.iter_rows(min_row=2, min_col=8, max_col=10):
            for celula in linha:
                celula.fill = PatternFill("solid", fgColor="FFFFE5")


def _aba_condicoes(aba, leitura: Leitura) -> None:
    _cabecalho(aba, [f"Condições da {leitura.tabela} ({leitura.fornecedor})"], [110])
    for condicao in leitura.condicoes:
        aba.append([condicao])
        aba.cell(aba.max_row, 1).font = Font(name=_FONTE, size=10)
        aba.cell(aba.max_row, 1).alignment = Alignment(wrap_text=True, vertical="top")


def _aba_resumo(aba, linhas: list[Linha], leitura: Leitura, execucao: Execucao) -> None:
    _cabecalho(aba, ["Resumo da execução", ""], [40, 80])
    contagem = Counter(x.situacao for x in linhas)
    campos = [
        ("Arquivo lido", execucao.arquivo),
        ("Fornecedor", leitura.fornecedor),
        ("Tabela", leitura.tabela),
        ("Vigência", f"{leitura.vigencia_inicio:%d/%m/%Y}"),
        ("Processado em", f"{execucao.momento:%d/%m/%Y %H:%M}"),
        ("Primeira leitura (IA)", execucao.origem_da_leitura),
        ("Segunda leitura", "Texto do PDF ou OCR, preço por preço, sem IA generativa"),
        ("Preços impressos encontrados", sum(execucao.precos_na_pagina.values())),
        ("Linhas geradas", len(linhas)),
        *((f"Situação: {s.value}", contagem[s]) for s in Situacao),
    ]
    for campo in campos:
        aba.append(campo)
        for celula in aba[aba.max_row]:
            celula.font = Font(name=_FONTE, size=10, bold=celula.column == 1)
            celula.alignment = Alignment(wrap_text=True, vertical="top", horizontal="left")
