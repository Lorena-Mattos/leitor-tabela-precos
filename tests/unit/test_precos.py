# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
import re
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from leitor_precos.regras.precos import converter, formatar, tem_centavos
from leitor_precos.utils.erros import PrecoInvalido


@pytest.mark.parametrize(("texto", "esperado"), [
    ("9.870,00", "9870.00"),
    ("R$ 1.390,00", "1390.00"),
    ("R$ 2.350", "2350.00"),       # ponto é milhar, nunca decimal
    ("850,00", "850.00"),
    ("1389,90", "1389.90"),
    ("1.234.567,89", "1234567.89"),
    ("R$\u00a045,05", "45.05"),
])
def test_converte_formato_brasileiro(texto, esperado):
    assert converter(texto) == Decimal(esperado)


@pytest.mark.parametrize("texto", [
    "", "—", "sob consulta", "2,350.00", "2.35", "1.23,00", "12.34.567,00", "9.870,0", "9.870,000",
    "-150,00", "0,00", "9.870,00 9.900,00", "9.87O,00",
])
def test_recusa_texto_ambiguo_em_vez_de_adivinhar(texto):
    with pytest.raises(PrecoInvalido, match=re.escape(f"'{texto}'")):
        converter(texto)


@given(st.decimals(min_value="0.01", max_value="9999999.99", places=2))
def test_formatar_e_converter_sao_inversos(valor):
    assert converter(formatar(valor)) == valor


@pytest.mark.parametrize(("texto", "esperado"), [("2.350,00", True), ("R$ 2.350", False), ("sob consulta", False)])
def test_tem_centavos(texto, esperado):
    assert tem_centavos(texto) is esperado
