# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Acha preço que foge do padrão da própria tabela.

Numa tabela de móveis, a diferença entre um tecido e outro é parecida em todos os
produtos. O cálculo separa o "nível" de cada produto e o "nível" de cada acabamento
(mediana, que não se deixa puxar por um valor errado) e compara cada preço com o
que esses dois níveis indicam.
"""
from collections import Counter
from decimal import Decimal
from math import exp, log
from statistics import median

Chave = tuple[str, str]  # (código, acabamento)


def esperados(precos: dict[Chave, Decimal], minimo_de_produtos: int) -> dict[Chave, Decimal]:
    """Preço esperado para cada célula. Só considera acabamentos com produtos suficientes."""
    contagem = Counter(acabamento for _, acabamento in precos)
    logs = {c: log(p) for c, p in precos.items() if contagem[c[1]] >= minimo_de_produtos}
    if not logs:
        return {}

    produtos = {c[0] for c in logs}
    acabamentos = {c[1] for c in logs}
    nivel_produto = dict.fromkeys(produtos, 0.0)
    nivel_acabamento = dict.fromkeys(acabamentos, 0.0)
    for _ in range(20):
        for p in produtos:
            nivel_produto[p] = median(v - nivel_acabamento[c[1]] for c, v in logs.items() if c[0] == p)
        for a in acabamentos:
            nivel_acabamento[a] = median(v - nivel_produto[c[0]] for c, v in logs.items() if c[1] == a)
    return {c: Decimal(exp(nivel_produto[c[0]] + nivel_acabamento[c[1]])) for c in logs}


def fora_do_padrao(precos: dict[Chave, Decimal], desvio_maximo: float,
                   minimo_de_produtos: int) -> dict[Chave, Decimal]:
    """Devolve só as células suspeitas, com o preço que seria esperado."""
    return {
        chave: esperado
        for chave, esperado in esperados(precos, minimo_de_produtos).items()
        if abs(precos[chave] / esperado - 1) > Decimal(str(desvio_maximo))
    }
