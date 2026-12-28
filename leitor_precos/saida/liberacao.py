# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Porta de saída: só gera o arquivo de carga quando uma pessoa decidiu todas as pendências."""
import csv
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl import load_workbook

from leitor_precos.regras.precos import converter
from leitor_precos.regras.tabela import Situacao
from leitor_precos.saida.planilha import ABA_CONFERENCIA, ABA_PRECOS, COLUNAS_CONFERENCIA, COLUNAS_PRECOS, DECISOES
from leitor_precos.utils.erros import ArquivoInvalido, ConferenciaPendente, PrecoInvalido

COLUNAS_CARGA = ["codigo", "produto", "variacao", "preco", "valido_de", "valido_ate"]


def liberar(planilha: Path) -> tuple[Path, int, list[str]]:
    """Devolve o CSV gerado, a quantidade de preços e os itens que ficaram de fora."""
    precos, conferencia = _ler_abas(planilha)
    decisoes, pendencias = _avaliar(precos, conferencia)
    if pendencias:
        raise ConferenciaPendente(pendencias)

    carga, de_fora = [], []
    for linha in precos:
        preco = decisoes[linha["ID"]] if linha["ID"] in decisoes else linha["Preço (R$)"]
        if preco is None:
            de_fora.append(f"{linha['Produto']}, {linha['Variação']} ({linha['Situação']})")
            continue
        carga.append([linha["Código"], linha["Produto"], linha["Variação"],
                      f"{Decimal(str(preco)):.2f}".replace(".", ","),
                      _data(linha["Válido de"]), _data(linha["Válido até"])])

    destino = planilha.with_name(f"{planilha.stem}_liberada.csv")
    with destino.open("w", newline="", encoding="utf-8-sig") as arquivo:
        escritor = csv.writer(arquivo, delimiter=";")
        escritor.writerow(COLUNAS_CARGA)
        escritor.writerows(carga)
    return destino, len(carga), de_fora


def _ler_abas(planilha: Path) -> tuple[list[dict], list[dict]]:
    if not planilha.is_file():
        raise ArquivoInvalido(f"Planilha não encontrada: {planilha}")
    livro = load_workbook(planilha, data_only=True)
    abas = []
    for nome, colunas in ((ABA_PRECOS, COLUNAS_PRECOS), (ABA_CONFERENCIA, COLUNAS_CONFERENCIA)):
        if nome not in livro.sheetnames:
            raise ArquivoInvalido(f"A planilha não tem a aba {nome}.")
        valores = list(livro[nome].iter_rows(values_only=True))
        if not valores or list(valores[0]) != colunas:
            raise ArquivoInvalido(f"As colunas da aba {nome} foram alteradas.")
        abas.append([dict(zip(colunas, v, strict=True)) for v in valores[1:] if any(c is not None for c in v)])
    return abas[0], abas[1]


def _avaliar(precos: list[dict], conferencia: list[dict]) -> tuple[dict[str, Decimal | None], list[str]]:
    exigem_decisao = {x["ID"]: x for x in precos if x["Situação"] in (Situacao.BLOQUEADO, Situacao.CONFERIR)}
    decisoes: dict[str, Decimal | None] = {}
    pendencias = [f"{i}: {x['Produto']}, {x['Variação']}: sumiu da aba {ABA_CONFERENCIA}"
                  for i, x in exigem_decisao.items() if i not in {c["ID"] for c in conferencia}]

    for c in conferencia:
        decisao, quem = c["Decisão"], str(c["Conferido por"] or "").strip()
        item = f"{c['ID']}: {c['Produto']}, {c['Variação']}"
        if decisao is None:
            if c["ID"] in exigem_decisao:
                pendencias.append(f"{item}: falta a decisão")
            continue
        if decisao not in DECISOES:
            pendencias.append(f"{item}: decisão desconhecida ({decisao})")
        elif not quem:
            pendencias.append(f"{item}: falta o nome de quem conferiu")
        elif decisao == "Descartar":
            decisoes[c["ID"]] = None
        else:
            coluna = "Preço lido (R$)" if decisao == "Aprovar" else "Preço confirmado (R$)"
            preco = _preco_valido(c[coluna])
            if preco is None:
                pendencias.append(f"{item}: {decisao} exige um valor em {coluna}")
            else:
                decisoes[c["ID"]] = preco
    return decisoes, pendencias


def _preco_valido(valor) -> Decimal | None:
    if valor is None or isinstance(valor, bool):
        return None
    try:
        preco = converter(valor) if isinstance(valor, str) else Decimal(str(valor))
    except (PrecoInvalido, InvalidOperation):
        return None
    return preco if preco > 0 else None


def _data(valor: datetime | date | None) -> str:
    return f"{valor:%d/%m/%Y}" if valor else ""
