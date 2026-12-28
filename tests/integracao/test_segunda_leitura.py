# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""A segunda leitura precisa aceitar a leitura certa e acusar cada tipo de erro da IA."""
import pytesseract
import pytest
from reportlab.pdfgen.canvas import Canvas

from leitor_precos.leitura.segunda_leitura import conferir
from tests.conftest import TABELA, leitura_de

LAYOUTS = ["pdf_em_tabela", "pdf_em_cartoes"]


@pytest.fixture(params=LAYOUTS)
def pdf(request):
    return request.getfixturevalue(request.param)


def test_leitura_certa_nao_gera_alarme(pdf, leitura_fiel):
    resultado = conferir(pdf, leitura_fiel)
    assert resultado.divergencias == {}
    assert resultado.precos_na_pagina == {1: 12}
    assert resultado.escaneadas == set()


ERROS_DA_IA = {
    "preço trocado de coluna": ({"MSA-20": ["2.200,00", "2.000,00", "2.600,00"]}, {"MSA-20"}),
    "algarismo inventado": ({"CAD-01": ["850,00", "935,00", "1.150,00"]}, {"CAD-01"}),
    "erro do fornecedor corrigido por conta própria": ({"BCO-07": ["12.400,00", "13.600,00", "16.120,00"]}, {"BCO-07"}),
    "preços de um código no outro": ({"MSA-10": TABELA["MSA-20"], "MSA-20": TABELA["MSA-10"]}, {"MSA-10", "MSA-20"}),
}


@pytest.mark.parametrize(("troca", "atingidos"), ERROS_DA_IA.values(), ids=ERROS_DA_IA.keys())
def test_acusa_erro_da_ia_no_codigo_certo(pdf, troca, atingidos):
    resultado = conferir(pdf, leitura_de({**TABELA, **troca}))
    assert {codigo for _, codigo in resultado.divergencias} == atingidos


def test_acusa_codigo_esquecido(pdf):
    sem_cadeira = {c: p for c, p in TABELA.items() if c != "CAD-01"}
    resultado = conferir(pdf, leitura_de(sem_cadeira))
    assert set(resultado.divergencias) == {(1, "CAD-01")}
    assert "IA leu nada" in resultado.divergencias[1, "CAD-01"]


def test_acusa_codigo_inventado(pdf):
    resultado = conferir(pdf, leitura_de({**TABELA, "ZZZ-99": ["10,00", "20,00", "30,00"]}))
    assert set(resultado.divergencias) == {(1, "ZZZ-99")}


@pytest.fixture
def exige_tesseract():
    try:
        pytesseract.get_tesseract_version()
    except pytesseract.TesseractNotFoundError:
        pytest.skip("Tesseract não instalado")


@pytest.mark.usefixtures("exige_tesseract")
@pytest.mark.parametrize("graus", [-1.5, 0, 0.3, 1.2, 2.5])
def test_le_pagina_escaneada_e_torta(pdf_em_tabela, escanear, leitura_fiel, graus):
    resultado = conferir(escanear(pdf_em_tabela, graus), leitura_fiel)
    assert resultado.escaneadas == {1}
    assert resultado.divergencias == {}
    assert resultado.precos_na_pagina == {1: 12}


@pytest.mark.usefixtures("exige_tesseract")
def test_acusa_erro_da_ia_em_pagina_escaneada(pdf_em_tabela, escanear):
    errada = leitura_de({**TABELA, "MSA-10": ["1.000,00", "1.700,00", "1.300,00"]})
    resultado = conferir(escanear(pdf_em_tabela, 1.2), errada)
    assert set(resultado.divergencias) == {(1, "MSA-10")}


def test_sem_tesseract_avisa_em_vez_de_fingir_que_conferiu(pdf_em_tabela, escanear, leitura_fiel, monkeypatch):
    escaneado = escanear(pdf_em_tabela, 0)

    def ausente():
        raise pytesseract.TesseractNotFoundError

    monkeypatch.setattr(pytesseract, "get_languages", ausente)
    resultado = conferir(escaneado, leitura_fiel)
    assert resultado.sem_segunda_leitura == {1}
    assert resultado.precos_na_pagina == {}


def test_pagina_sem_ocr_nao_impede_conferir_as_seguintes(tmp_path, monkeypatch):
    pdf = tmp_path / "duas_paginas.pdf"
    c = Canvas(str(pdf), pagesize=(595, 842))
    c.rect(100, 400, 200, 100, fill=1)  # página 1 só com desenho, como um scan
    c.showPage()
    c.drawString(40, 780, "Tabela de preços da Marcenaria Fictícia")
    c.drawString(40, 700, "MSA-10")
    c.drawString(300, 700, "1.000,00")
    c.save()

    def ausente():
        raise pytesseract.TesseractNotFoundError

    monkeypatch.setattr(pytesseract, "get_languages", ausente)
    errada = leitura_de({"MSA-10": ["1.000,00", "1.100,00", "1.300,00"]}, pagina=2)
    resultado = conferir(pdf, errada)
    assert resultado.sem_segunda_leitura == {1}
    assert resultado.divergencias == {
        (2, "MSA-10"): "IA leu 1.000,00, 1.100,00, 1.300,00; na página há 1.000,00"}


def test_codigo_citado_em_texto_corrido_nao_gera_alarme_nem_esconde_erro(tmp_path):
    pdf = tmp_path / "citacao.pdf"
    c = Canvas(str(pdf), pagesize=(595, 842))
    c.drawString(40, 100, "O item AAA-01 saiu de linha e foi trocado pelo MSA-10")
    for i, (codigo, precos) in enumerate(TABELA.items()):
        c.drawString(40, 700 - 40 * i, codigo)
        for j, preco in enumerate(precos):
            c.drawString(200 + 100 * j, 700 - 40 * i, preco)
    c.save()
    assert conferir(pdf, leitura_de(TABELA)).divergencias == {}
    errada = leitura_de({**TABELA, "MSA-20": ["2.000,00", "2.200,00", "9.999,00"]})
    assert set(conferir(pdf, errada).divergencias) == {(1, "MSA-20")}


def test_dois_produtos_na_mesma_linha_ficam_com_os_proprios_precos(tmp_path):
    pdf = tmp_path / "lado_a_lado.pdf"
    c = Canvas(str(pdf), pagesize=(842, 595))
    c.setFont("Helvetica", 9)
    for i, (codigo, precos) in enumerate(TABELA.items()):
        x, y = 30 + 400 * (i % 2), 500 - 40 * (i // 2)
        c.drawString(x, y, codigo)
        for j, preco in enumerate(precos):
            c.drawString(x + 80 + 90 * j, y, preco)
    c.save()
    assert conferir(pdf, leitura_de(TABELA)).divergencias == {}
