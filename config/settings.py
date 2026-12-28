# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Configurações do projeto, lidas do arquivo .env."""
import os
from pathlib import Path

from dotenv import load_dotenv

RAIZ = Path(__file__).resolve().parent.parent
load_dotenv(RAIZ / ".env")


class Settings:
    CHAVE_API = os.getenv("ANTHROPIC_API_KEY", "").strip()
    MODELO_IA = os.getenv("MODELO_IA", "claude-sonnet-5-6").strip()

    PASTA_RESPOSTAS = RAIZ / "respostas"
    PASTA_SAIDA = RAIZ / "saida"
    PASTA_LOGS = RAIZ / "logs"

    # Desvio máximo aceito entre o preço lido e o padrão da própria tabela (0.25 = 25%).
    DESVIO_MAXIMO = float(os.getenv("DESVIO_MAXIMO", "0.25"))
    # Um acabamento só entra no cálculo do padrão se aparecer em pelo menos 3 produtos.
    MINIMO_PARA_PADRAO = 3


settings = Settings()
