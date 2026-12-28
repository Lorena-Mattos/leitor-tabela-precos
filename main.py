# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Ponto de entrada.

    python main.py ler entrada/tabela.pdf
    python main.py liberar saida/planilha_conferida.xlsx
"""
import argparse
import sys
from pathlib import Path

from config.settings import settings
from leitor_precos.leitura.ia import LeitorIA
from leitor_precos.processo import processar
from leitor_precos.saida.liberacao import liberar
from leitor_precos.utils.erros import ConferenciaPendente, ErroDoProcesso
from leitor_precos.utils.logger import configurar_log

SUCESSO, FALHA, PENDENTE = 0, 1, 3


def _argumentos(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Lê tabela de preços em PDF e gera planilha para conferência.")
    comandos = parser.add_subparsers(dest="comando", required=True)
    ler = comandos.add_parser("ler", help="lê o PDF e gera a planilha")
    ler.add_argument("pdf", type=Path)
    ler.add_argument("--fonte", choices=("auto", "api", "gravada"), default="auto",
                     help="de onde vem a leitura da IA (padrão: gravada, se existir; senão, API)")
    ler.add_argument("--saida", type=Path, default=settings.PASTA_SAIDA)
    lib = comandos.add_parser("liberar", help="gera o CSV de carga depois da conferência")
    lib.add_argument("planilha", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _argumentos(argv)
    log = configurar_log(settings.PASTA_LOGS)
    try:
        if args.comando == "ler":
            leitor = LeitorIA(settings.CHAVE_API, settings.MODELO_IA, settings.PASTA_RESPOSTAS)
            processar(args.pdf, leitor, args.saida, settings.DESVIO_MAXIMO,
                      settings.MINIMO_PARA_PADRAO, args.fonte)
        else:
            destino, quantidade, de_fora = liberar(args.planilha)
            for item in de_fora:
                log.info("Fora da carga: %s", item)
            log.info("%d preços liberados em %s", quantidade, destino)
        return SUCESSO
    except ConferenciaPendente as erro:
        for pendencia in erro.pendencias:
            log.warning("Pendente: %s", pendencia)
        log.error("Nada foi liberado: %s", erro)
        return PENDENTE
    except ErroDoProcesso as erro:
        log.error("%s", erro)
        return FALHA
    except Exception:
        log.exception("Erro inesperado")
        return FALHA


if __name__ == "__main__":
    sys.exit(main())
