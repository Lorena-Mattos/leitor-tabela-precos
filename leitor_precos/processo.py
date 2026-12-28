# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Orquestra as etapas: leitura, segunda leitura, regras e planilha."""
import logging
from collections import Counter
from datetime import datetime
from pathlib import Path

from leitor_precos.leitura.ia import LeitorIA
from leitor_precos.leitura.segunda_leitura import conferir
from leitor_precos.regras.tabela import Linha, Situacao, montar_linhas
from leitor_precos.saida.planilha import Execucao, gravar

log = logging.getLogger("leitor_precos")


def processar(pdf: Path, leitor: LeitorIA, pasta_saida: Path, desvio_maximo: float,
              minimo_para_padrao: int, fonte: str = "auto") -> tuple[Path, list[Linha]]:
    log.info("Lendo %s", pdf.name)
    leitura, origem = leitor.ler(pdf, fonte)
    log.info("Primeira leitura: %s", origem)

    conferencia = conferir(pdf, leitura)
    log.info("Segunda leitura: %d preços impressos, %d divergência(s)",
             sum(conferencia.precos_na_pagina.values()), len(conferencia.divergencias))
    if conferencia.sem_segunda_leitura:
        log.warning("Sem OCR para a(s) página(s) %s: instale o Tesseract",
                    sorted(conferencia.sem_segunda_leitura))

    linhas = montar_linhas(leitura, conferencia, desvio_maximo, minimo_para_padrao)
    momento = datetime.now()
    # O horário no nome evita apagar uma planilha que alguém já começou a conferir.
    destino = pasta_saida / f"{pdf.stem}_{momento:%Y%m%d_%H%M%S}.xlsx"
    gravar(linhas, leitura, Execucao(pdf.name, origem, momento, conferencia.precos_na_pagina), destino)

    contagem = Counter(x.situacao for x in linhas)
    log.info("%d linhas: %s", len(linhas), ", ".join(f"{s.value} {contagem[s]}" for s in Situacao))
    log.info("Planilha: %s", destino)
    return destino, linhas
