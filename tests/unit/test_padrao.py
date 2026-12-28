# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from leitor_precos.regras.padrao import esperados, fora_do_padrao

FATORES = {"G1": 1.0, "G2": 1.07, "G3": 1.18, "G4": 1.25, "Couro": 1.6}
BASES = {"A": 1000, "B": 4300, "C": 9800, "D": 17000}


def tabela(bases=BASES, fatores=FATORES) -> dict:
    return {(p, a): Decimal(str(round(b * f, 2))) for p, b in bases.items() for a, f in fatores.items()}


@pytest.mark.parametrize("fator", [0.1, 10, 0.5, 1.6])
@pytest.mark.parametrize("celula", [("A", "G1"), ("B", "G2"), ("D", "Couro")])
def test_acusa_so_a_celula_errada(celula, fator):
    precos = tabela()
    certo = precos[celula]
    precos[celula] = certo * Decimal(str(fator))
    suspeitos = fora_do_padrao(precos, 0.25, 3)
    assert set(suspeitos) == {celula}
    assert float(suspeitos[celula]) == pytest.approx(float(certo), rel=0.01)


@settings(max_examples=60)
@given(st.lists(st.floats(0.93, 1.07), min_size=20, max_size=20))
def test_nao_acusa_variacao_comercial_normal(ruidos):
    precos = {c: p * Decimal(str(r)) for (c, p), r in zip(tabela().items(), ruidos, strict=True)}
    assert fora_do_padrao(precos, 0.25, 3) == {}


def test_limite_do_desvio():
    precos = tabela()
    precos[("B", "G2")] *= Decimal("1.24")
    assert fora_do_padrao(precos, 0.25, 3) == {}
    precos = tabela()
    precos[("B", "G2")] *= Decimal("1.26")
    assert set(fora_do_padrao(precos, 0.25, 3)) == {("B", "G2")}


def test_sem_produtos_suficientes_nao_ha_padrao():
    dois = tabela(bases={"A": 1000, "B": 4300})
    dois[("A", "G2")] = Decimal("1.00")
    assert esperados(dois, 3) == {}
    tres = tabela(bases={"A": 1000, "B": 4300, "C": 9800})
    tres[("A", "G2")] = Decimal("1.00")
    assert set(fora_do_padrao(tres, 0.25, 3)) == {("A", "G2")}
