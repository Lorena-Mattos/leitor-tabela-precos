# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Contrato da leitura: o formato que a IA é obrigada a devolver.

A IA copia os preços como TEXTO, do jeito que estão impressos. Quem converte
para número, aplica correção e decide a situação é o código (leitor_precos/regras/).
"""
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field


class Preco(BaseModel):
    acabamento: str = Field(description="Tecido, madeira, pedra ou cor. Ex.: Grade 1, Freijó")
    situacao: Literal["preco", "sob_consulta", "nao_disponivel"]
    texto: Optional[str] = Field(description="Preço vigente, copiado como impresso. Ex.: 9.870,00")
    texto_riscado: Optional[str] = Field(description="Preço antigo, quando aparece riscado ao lado")
    valido_ate: Optional[date] = Field(description="Fim da promoção, se houver")


class Item(BaseModel):
    pagina: int
    codigo: str
    produto: str = Field(description="Se a linha não repete o nome, usar o nome do produto acima")
    configuracao: Optional[str] = Field(description="Ex.: 2 lugares, Com braços, Módulo de canto")
    medidas: Optional[str]
    precos: list[Preco] = Field(description="Na ordem em que aparecem na página")


class Correcao(BaseModel):
    pagina: int
    tipo: Literal["preco_corrigido", "fim_de_linha", "preco_apos_data"]
    codigo: str
    acabamento: str
    texto: Optional[str] = Field(description="Novo preço, copiado como impresso")
    data: Optional[date]


class Leitura(BaseModel):
    fornecedor: str
    tabela: str
    vigencia_inicio: date
    itens: list[Item]
    correcoes: list[Correcao]
    condicoes: list[str] = Field(description="Condições gerais e legenda dos acabamentos")
