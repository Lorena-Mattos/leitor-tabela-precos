# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Peças compartilhadas: PDFs fictícios gerados na hora, em layouts diferentes do PDF do case."""
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from leitor_precos.contrato import Leitura

RAIZ = Path(__file__).resolve().parent.parent
PDF_DO_CASE = RAIZ / "entrada" / "Case_IA_Tabela_de_Precos_Exemplo.pdf"
RESPOSTAS = RAIZ / "respostas"

ACABAMENTOS = ["Tecido A", "Tecido B", "Tecido C"]
TABELA = {
    "MSA-10": ["1.000,00", "1.100,00", "1.300,00"],
    "MSA-20": ["2.000,00", "2.200,00", "2.600,00"],
    "CAD-01": ["850,00", "935,00", "1.105,00"],
    "BCO-07": ["12.400,00", "13.640,00", "16.120,00"],
}


def leitura_de(tabela: dict[str, list[str]], pagina: int = 1, correcoes: list[dict] | None = None) -> Leitura:
    """Leitura que a IA devolveria se copiasse a tabela sem errar."""
    return Leitura.model_validate({
        "fornecedor": "Marcenaria Fictícia", "tabela": "Tabela 1", "vigencia_inicio": date(2027, 3, 1),
        "condicoes": ["Preços sem IPI"], "correcoes": correcoes or [],
        "itens": [{
            "pagina": pagina, "codigo": codigo, "produto": f"Produto {codigo}", "configuracao": None,
            "medidas": "100 × 50 × 75",
            "precos": [{"acabamento": a, "situacao": "preco", "texto": t, "texto_riscado": None, "valido_ate": None}
                       for a, t in zip(ACABAMENTOS, precos, strict=True)],
        } for codigo, precos in tabela.items()],
    })


@pytest.fixture
def leitura_fiel() -> Leitura:
    return leitura_de(TABELA)


@pytest.fixture
def pdf_em_tabela(tmp_path: Path) -> Path:
    """Uma linha por código, preços em colunas. Traz números que não são preço."""
    destino = tmp_path / "tabela.pdf"
    c = Canvas(str(destino), pagesize=(595, 842))
    c.setFont("Helvetica", 10)
    c.drawString(40, 800, "CNPJ 12.345.678/0001-90   Tel (21) 3456-7890   Vigência 01/03/2027")
    for i, (codigo, precos) in enumerate(TABELA.items()):
        y = 740 - 30 * i
        c.drawString(40, y, codigo)
        c.drawString(110, y, "100 × 50 × 75")
        for j, preco in enumerate(precos):
            c.drawRightString(330 + 90 * j, y, preco)
    c.save()
    return destino


@pytest.fixture
def pdf_em_cartoes(tmp_path: Path) -> Path:
    """Duas colunas de cartões, com linhas quase alinhadas entre uma coluna e a outra."""
    destino = tmp_path / "cartoes.pdf"
    c = Canvas(str(destino), pagesize=(595, 842))
    c.setFont("Helvetica", 9)
    for i, (codigo, precos) in enumerate(TABELA.items()):
        x, y = 40 + 280 * (i % 2), 760 - 120 * (i // 2)
        y += 9 * (i % 2)  # a coluna da direita fica 5 pontos fora da linha da esquerda
        c.drawString(x, y, codigo)
        for j, preco in enumerate(precos):
            c.drawString(x + 8, y - 14 * (j + 1), ACABAMENTOS[j])
            c.drawRightString(x + 240, y - 14 * (j + 1), f"R$ {preco}")
    c.save()
    return destino


@pytest.fixture
def escanear(tmp_path: Path) -> Callable[[Path, float], Path]:
    """Transforma um PDF digital em página escaneada: vira imagem, entorta e ganha sujeira."""
    import cv2
    import numpy as np
    import pdfplumber

    def _escanear(pdf: Path, graus: float) -> Path:
        with pdfplumber.open(pdf) as documento:
            imagem = np.array(documento.pages[0].to_image(resolution=200).original.convert("L"))
        alt, larg = imagem.shape
        cv2.line(imagem, (100, 150), (larg - 100, 150), 0, 3)  # fio do cabeçalho, comum em tabelas
        giro = cv2.getRotationMatrix2D((larg / 2, alt / 2), graus, 1)
        imagem = cv2.warpAffine(imagem, giro, (larg, alt), borderValue=255)
        sorteio = np.random.default_rng(7)
        imagem[sorteio.integers(0, alt, 800), sorteio.integers(0, larg, 800)] = 0
        foto = tmp_path / "scan.png"
        cv2.imwrite(str(foto), imagem)
        destino = tmp_path / f"escaneado_{graus}.pdf"
        c = Canvas(str(destino), pagesize=(595, 842))
        c.drawImage(ImageReader(str(foto)), 0, 0, 595, 842)
        c.save()
        return destino
    return _escanear
