# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Segunda leitura: confere a IA contra o que está impresso, sem usar IA generativa.

Para cada código, compara a sequência de preços devolvida pela IA com a sequência
de preços encontrada na página. Isso acusa preço inventado, esquecido ou trocado de
lugar. Não depende do layout: só precisa de códigos e de preços na página.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import pdfplumber
import pytesseract

from leitor_precos.contrato import Leitura

PRECO = re.compile(r"(?<![\d.,/-])(?:(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}|\d{1,3}(?:\.\d{3})+)(?![\d/-]|[.,]\d)")
CODIGO = re.compile(r"\b[A-Z]{2,5}-\d{2,4}\b")
MESMA_LINHA = 3  # pontos (1/72 de polegada)


@dataclass
class Conferencia:
    escaneadas: set[int] = field(default_factory=set)
    sem_segunda_leitura: set[int] = field(default_factory=set)
    divergencias: dict[tuple[int, str], str] = field(default_factory=dict)
    precos_na_pagina: dict[int, int] = field(default_factory=dict)


def _palavras_ocr(pagina) -> list[dict] | None:
    """OCR da página, com correção de inclinação. None se o Tesseract não estiver instalado."""
    try:
        idiomas = pytesseract.get_languages()
    except (pytesseract.TesseractNotFoundError, OSError):
        return None

    cinza = np.array(pagina.to_image(resolution=300).original.convert("L"))
    cinza = cv2.medianBlur(cinza, 3)
    linhas = cv2.HoughLinesP(cv2.Canny(cinza, 50, 150), 1, np.pi / 1800, 400,
                             minLineLength=cinza.shape[1] // 2, maxLineGap=20)
    if linhas is not None:
        angulos = [np.degrees(np.arctan2(y2 - y1, x2 - x1)) for x1, y1, x2, y2 in linhas.reshape(-1, 4)]
        angulos = [a for a in angulos if abs(a) < 10]
        if angulos:
            alt, larg = cinza.shape
            giro = cv2.getRotationMatrix2D((larg / 2, alt / 2), float(np.median(angulos)), 1)
            cinza = cv2.warpAffine(cinza, giro, (larg, alt), borderValue=255)

    d = pytesseract.image_to_data(cinza, lang="por" if "por" in idiomas else "eng",
                                  config="--psm 11", output_type=pytesseract.Output.DICT)
    escala = 72 / 300
    return [{"text": _virgula_do_ocr(t), "x0": d["left"][i] * escala, "top": d["top"][i] * escala}
            for i, t in enumerate(d["text"]) if t.strip()]


def _virgula_do_ocr(texto: str) -> str:
    """O OCR às vezes lê 850,00 como 850.00. Ponto seguido de só dois algarismos é sempre vírgula."""
    return re.sub(r"(?<=\d)\.(\d{2})(?!\d)", r",\1", texto)


def _dono(preco: dict, codigos: list[dict]) -> str | None:
    """Código a que o preço pertence: o da mesma linha ou o de cima, na mesma coluna."""
    a_esquerda = [c for c in codigos if c["x0"] <= preco["x0"]]
    mesma_linha = [c for c in a_esquerda if abs(c["top"] - preco["top"]) < MESMA_LINHA]
    if mesma_linha:
        return max(mesma_linha, key=lambda c: c["x0"])["codigo"]
    acima = [c for c in a_esquerda if c["top"] < preco["top"]]
    if acima:
        return max(acima, key=lambda c: (round(c["x0"], -1), c["top"]))["codigo"]
    return None


def _em_ordem_de_leitura(palavras: list[dict]) -> list[dict]:
    """De cima para baixo e, na mesma linha, da esquerda para a direita."""
    linhas: list[list[dict]] = []
    for p in sorted(palavras, key=lambda p: p["top"]):
        if linhas and p["top"] - linhas[-1][0]["top"] < MESMA_LINHA:
            linhas[-1].append(p)
        else:
            linhas.append([p])
    return [p for linha in linhas for p in sorted(linha, key=lambda p: p["x0"])]


def _precos_por_codigo(palavras: list[dict]) -> dict[str, list[str]]:
    codigos, precos = [], []
    for p in palavras:
        if m := CODIGO.search(p["text"]):
            codigos.append({**p, "codigo": m.group()})
        elif m := PRECO.search(p["text"]):
            precos.append({**p, "preco": m.group()})
    precos = _em_ordem_de_leitura(precos)
    achados = defaultdict(list)
    for c in codigos:
        achados[c["codigo"]]
    for p in precos:
        achados[_dono(p, codigos) or "sem código"].append(p["preco"])
    return dict(achados)


def _so_preco(texto: str) -> str:
    m = PRECO.search(texto)
    return m.group() if m else texto


def _precos_da_ia(leitura: Leitura) -> dict[tuple[int, str], list[str]]:
    lidos = defaultdict(list)
    for item in leitura.itens:
        chave = (item.pagina, item.codigo)
        lidos[chave]
        for p in item.precos:
            lidos[chave] += [_so_preco(t) for t in (p.texto_riscado, p.texto) if t]
    for c in leitura.correcoes:
        lidos[(c.pagina, c.codigo)] += [_so_preco(c.texto)] if c.texto else []
    return dict(lidos)


def conferir(pdf: Path, leitura: Leitura) -> Conferencia:
    resultado = Conferencia()
    da_ia = _precos_da_ia(leitura)

    with pdfplumber.open(pdf) as documento:
        for numero, pagina in enumerate(documento.pages, start=1):
            palavras = pagina.extract_words()
            if len(palavras) < 5:  # página sem texto: é imagem
                resultado.escaneadas.add(numero)
                palavras = _palavras_ocr(pagina)
                if palavras is None:
                    resultado.sem_segunda_leitura.add(numero)
                    continue

            impressos = _precos_por_codigo(palavras)
            resultado.precos_na_pagina[numero] = sum(len(v) for v in impressos.values())
            codigos = set(impressos) | {c for p, c in da_ia if p == numero}
            for codigo in sorted(codigos):
                ia, papel = da_ia.get((numero, codigo), []), impressos.get(codigo, [])
                if (numero, codigo) not in da_ia and not papel:
                    continue  # código só citado em texto corrido
                if ia != papel:
                    resultado.divergencias[(numero, codigo)] = (
                        f"IA leu {', '.join(ia) or 'nada'}; na página há {', '.join(papel) or 'nada'}")
    return resultado
