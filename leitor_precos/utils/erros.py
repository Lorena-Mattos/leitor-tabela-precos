# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Erros previstos do processo. Tudo que herda de ErroDoProcesso vira mensagem, não traceback."""


class ErroDoProcesso(Exception):
    """Falha conhecida, com mensagem que a pessoa consegue resolver."""


class ArquivoInvalido(ErroDoProcesso):
    """O arquivo de entrada não existe, não é PDF ou está protegido."""


class SemLeitura(ErroDoProcesso):
    """Não há chave de API nem leitura gravada para este PDF."""


class LeituraIncompleta(ErroDoProcesso):
    """A IA respondeu, mas não terminou a leitura."""


class PrecoInvalido(ErroDoProcesso):
    """O texto não é um preço no formato brasileiro."""


class ConferenciaPendente(ErroDoProcesso):
    """Ainda há linhas sem decisão humana. Guarda a lista de pendências."""

    def __init__(self, pendencias: list[str]):
        self.pendencias = pendencias
        super().__init__(f"{len(pendencias)} pendência(s) na aba Conferência")
