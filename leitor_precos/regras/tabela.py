# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Transforma a leitura da IA em linhas de preço, com a situação de cada uma.

Princípio: o código nunca conserta um preço sozinho. Ou o documento manda (errata,
promoção), e a linha vai para conferência com o motivo escrito, ou o preço fica
bloqueado até uma pessoa decidir.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from enum import StrEnum

from leitor_precos.contrato import Correcao, Item, Leitura, Preco
from leitor_precos.leitura.segunda_leitura import Conferencia
from leitor_precos.regras.padrao import fora_do_padrao
from leitor_precos.regras.precos import converter, formatar, tem_centavos
from leitor_precos.utils.erros import PrecoInvalido


class Situacao(StrEnum):
    OK = "OK"
    CONFERIR = "Conferir"
    BLOQUEADO = "Bloqueado"
    SOB_CONSULTA = "Sob consulta"
    NAO_DISPONIVEL = "Não disponível"


@dataclass
class Linha:
    produto: str
    variacao: str
    codigo: str
    acabamento: str
    pagina: int
    valido_de: date
    medidas: str = ""
    preco: Decimal | None = None
    valido_ate: date | None = None
    situacao: Situacao = Situacao.OK
    motivos: list[str] = field(default_factory=list)
    id: str = ""

    def conferir(self, motivo: str) -> None:
        self.motivos.append(motivo)
        if self.situacao == Situacao.OK:
            self.situacao = Situacao.CONFERIR

    def bloquear(self, motivo: str) -> None:
        self.motivos.append(motivo)
        self.situacao = Situacao.BLOQUEADO

    @property
    def preco_liberado(self) -> Decimal | None:
        """Preço que pode aparecer na planilha. Linha bloqueada não mostra preço."""
        return None if self.situacao == Situacao.BLOQUEADO else self.preco


def montar_linhas(leitura: Leitura, conferencia: Conferencia, desvio_maximo: float,
                  minimo_para_padrao: int) -> list[Linha]:
    linhas = _linhas_da_leitura(leitura)
    _marcar_leitura_fragil(linhas, conferencia)
    _aplicar_correcoes(linhas, leitura.correcoes, leitura.vigencia_inicio)
    _bloquear_divergencias(linhas, conferencia, leitura.vigencia_inicio)
    _bloquear_repetidas(linhas)
    _bloquear_fora_do_padrao(linhas, leitura.vigencia_inicio, desvio_maximo, minimo_para_padrao)
    for numero, linha in enumerate(linhas, start=1):
        linha.id = f"P{numero:04d}"
    return linhas


def _linhas_da_leitura(leitura: Leitura) -> list[Linha]:
    codigos_do_produto = defaultdict(set)
    for item in leitura.itens:
        codigos_do_produto[item.produto].add(item.codigo)
    return [
        _nova_linha(item, preco, leitura.vigencia_inicio, len(codigos_do_produto[item.produto]) > 1)
        for item in leitura.itens for preco in item.precos
    ]


def _nova_linha(item: Item, preco: Preco, vigencia: date, varios_codigos: bool) -> Linha:
    configuracao = "" if (item.configuracao or "").lower() == "única" else (item.configuracao or "")
    if not configuracao and varios_codigos:
        configuracao = f"{item.medidas} cm" if item.medidas else item.codigo
    linha = Linha(
        produto=item.produto,
        variacao=", ".join(p for p in (configuracao, preco.acabamento) if p),
        codigo=item.codigo, acabamento=preco.acabamento, pagina=item.pagina,
        medidas=item.medidas or "", valido_de=vigencia, valido_ate=preco.valido_ate,
    )
    if preco.situacao == "sob_consulta":
        linha.situacao = Situacao.SOB_CONSULTA
        linha.motivos.append("Preço sob consulta: pedir ao fornecedor.")
        return linha
    if preco.situacao == "nao_disponivel":
        linha.situacao = Situacao.NAO_DISPONIVEL
        linha.motivos.append("O fornecedor não oferece esta variação.")
        return linha

    try:
        linha.preco = converter(preco.texto or "")
    except PrecoInvalido as erro:
        linha.bloquear(f"Preço ilegível: {erro}.")
        return linha
    if not tem_centavos(preco.texto):
        linha.conferir(f"Impresso sem centavos ({preco.texto}). Lido como {formatar(linha.preco)}.")
    if preco.texto_riscado or preco.valido_ate:
        ate = f" até {preco.valido_ate:%d/%m/%Y}" if preco.valido_ate else ", sem data de fim"
        antigo = f" Preço riscado: {preco.texto_riscado}." if preco.texto_riscado else ""
        linha.conferir(f"Preço promocional{ate}.{antigo}")
    return linha


def _marcar_leitura_fragil(linhas: list[Linha], conferencia: Conferencia) -> None:
    for linha in linhas:
        if linha.preco is None:
            continue
        if linha.pagina in conferencia.sem_segunda_leitura:
            linha.conferir("Página escaneada e sem OCR disponível: só a IA leu este preço.")
        elif linha.pagina in conferencia.escaneadas:
            linha.conferir("Página escaneada: comparar com o PDF.")


def _aplicar_correcoes(linhas: list[Linha], correcoes: list[Correcao], vigencia: date) -> None:
    for c in correcoes:
        alvos = [x for x in linhas if (x.codigo, x.acabamento.lower()) == (c.codigo, c.acabamento.lower())
                 and x.valido_de == vigencia]
        problema = None
        if len(alvos) != 1:
            problema = "não há um item único com esse código e acabamento"
        elif c.tipo != "preco_corrigido" and c.data is None:
            problema = "falta a data"
        elif c.tipo != "fim_de_linha":
            try:
                novo = converter(c.texto or "")
            except PrecoInvalido as erro:
                problema = str(erro)
        if problema:
            aviso = Linha("Correção não aplicada", c.acabamento, c.codigo, c.acabamento, c.pagina, vigencia)
            aviso.bloquear(f"A página {c.pagina} traz uma correção ({c.tipo}), mas {problema}.")
            linhas.append(aviso)
            continue

        linha = alvos[0]
        if c.tipo == "preco_corrigido":
            impresso = formatar(linha.preco) if linha.preco else "sem preço"
            linha.preco = novo
            linha.situacao = Situacao.CONFERIR  # mesmo que o item estivesse sem preço ou ilegível
            linha.conferir(f"Errata da página {c.pagina}: vale {formatar(novo)}. Impresso no item: {impresso}.")
            continue
        if linha.valido_ate and linha.valido_ate != c.data:
            linha.bloquear(f"Datas em conflito: {linha.valido_ate:%d/%m/%Y} no item e "
                           f"{c.data:%d/%m/%Y} na página {c.pagina}.")
            continue
        linha.valido_ate = c.data
        if c.tipo == "fim_de_linha":
            linha.conferir(f"Sai de linha: pedidos aceitos até {c.data:%d/%m/%Y}.")
        else:
            futura = Linha(linha.produto, linha.variacao, linha.codigo, linha.acabamento, linha.pagina,
                           c.data + timedelta(days=1), linha.medidas, novo)
            futura.conferir(f"Preço que passa a valer depois de {c.data:%d/%m/%Y} (página {c.pagina}).")
            linhas.insert(linhas.index(linha) + 1, futura)


def _bloquear_divergencias(linhas: list[Linha], conferencia: Conferencia, vigencia: date) -> None:
    for (pagina, codigo), detalhe in conferencia.divergencias.items():
        motivo = f"As duas leituras da página {pagina} não batem. {detalhe}."
        atingidas = [x for x in linhas if x.codigo == codigo and x.preco is not None]
        if not atingidas:
            atingidas = [Linha("Item não lido pela IA", codigo, codigo, "", pagina, vigencia)]
            linhas.extend(atingidas)
        for linha in atingidas:
            linha.bloquear(motivo)


def _bloquear_repetidas(linhas: list[Linha]) -> None:
    def chave(x: Linha) -> tuple:
        return x.produto, x.variacao, x.valido_de

    contagem = Counter(chave(x) for x in linhas)
    for linha in linhas:
        if contagem[chave(linha)] > 1:
            linha.bloquear("Produto e variação aparecem mais de uma vez na tabela.")


def _bloquear_fora_do_padrao(linhas: list[Linha], vigencia: date, desvio_maximo: float, minimo: int) -> None:
    vigentes = {(x.codigo, x.acabamento): x for x in linhas if x.preco and x.valido_de == vigencia}
    precos = {chave: x.preco for chave, x in vigentes.items()}
    for chave, esperado in fora_do_padrao(precos, desvio_maximo, minimo).items():
        vigentes[chave].bloquear(
            f"Preço lido {formatar(precos[chave])} foge do padrão da tabela. Pelas outras linhas, "
            f"o esperado seria perto de {formatar(esperado.quantize(Decimal('1E1')))}. "
            "Pode ser erro de impressão: confirmar com o fornecedor.")
