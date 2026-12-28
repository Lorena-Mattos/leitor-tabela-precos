# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Log em tela e em arquivo diário (logs/AAAAMMDD.log)."""
import logging
import sys
from datetime import date
from pathlib import Path


def configurar_log(pasta: Path) -> logging.Logger:
    log = logging.getLogger("leitor_precos")
    if log.handlers:
        return log
    pasta.mkdir(parents=True, exist_ok=True)
    formato = logging.Formatter("%(asctime)s | %(levelname)-7s | %(module)s | %(message)s", "%d/%m/%Y %H:%M:%S")
    for saida in (logging.StreamHandler(sys.stdout),
                  logging.FileHandler(pasta / f"{date.today():%Y%m%d}.log", encoding="utf-8")):
        saida.setFormatter(formato)
        log.addHandler(saida)
    log.setLevel(logging.INFO)
    return log
