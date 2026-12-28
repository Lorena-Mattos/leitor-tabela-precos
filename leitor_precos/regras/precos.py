# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Conversão do preço impresso (texto) para número."""
import re
from decimal import Decimal

from leitor_precos.utils.erros import PrecoInvalido

_FORMATO = re.compile(r"(?:\d{1,3}(?:\.\d{3})+|\d+)(?P<centavos>,\d{2})?")


def _limpar(texto: str) -> str:
    return texto.replace("R$", "").replace("\u00a0", " ").strip()


def converter(texto: str) -> Decimal:
    """'R$ 9.870,00' -> Decimal('9870.00'). Recusa o que for ambíguo, em vez de adivinhar."""
    limpo = _limpar(texto)
    if not _FORMATO.fullmatch(limpo):
        raise PrecoInvalido(f"'{texto}' não está no formato de preço brasileiro")
    valor = Decimal(limpo.replace(".", "").replace(",", ".")).quantize(Decimal("0.01"))
    if valor <= 0:
        raise PrecoInvalido(f"'{texto}' não é um preço maior que zero")
    return valor


def tem_centavos(texto: str) -> bool:
    achado = _FORMATO.fullmatch(_limpar(texto))
    return bool(achado and achado["centavos"])


def formatar(valor: Decimal) -> str:
    """Decimal('9870') -> 'R$ 9.870,00'."""
    return "R$ " + f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")
