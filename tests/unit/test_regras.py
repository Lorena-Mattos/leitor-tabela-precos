# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
from datetime import date
from decimal import Decimal

import pytest

from leitor_precos.contrato import Leitura
from leitor_precos.leitura.segunda_leitura import Conferencia
from leitor_precos.regras.tabela import Linha, Situacao, montar_linhas
from tests.conftest import TABELA, leitura_de

VIGENCIA = date(2027, 3, 1)


def montar(leitura: Leitura, conferencia: Conferencia | None = None) -> dict[tuple[str, str, date], Linha]:
    linhas = montar_linhas(leitura, conferencia or Conferencia(), 0.25, 3)
    indice = {(x.codigo, x.acabamento, x.valido_de): x for x in linhas}
    assert len(indice) == len(linhas), "duas linhas com a mesma chave"
    return indice


def alterar(leitura: Leitura, codigo: str, acabamento: str, **campos) -> Leitura:
    dados = leitura.model_dump()
    alvo = next(p for i in dados["itens"] if i["codigo"] == codigo
                for p in i["precos"] if p["acabamento"] == acabamento)
    alvo.update(campos)
    return Leitura.model_validate(dados)


def correcao(**campos) -> dict:
    return {"pagina": 2, "codigo": "MSA-10", "acabamento": "Tecido B", "texto": None, "data": None, **campos}


def test_tabela_sem_problema_passa_inteira(leitura_fiel):
    linhas = montar(leitura_fiel)
    assert len(linhas) == 12
    assert {x.situacao for x in linhas.values()} == {Situacao.OK}
    assert all(x.motivos == [] for x in linhas.values())
    assert linhas["BCO-07", "Tecido C", VIGENCIA].preco_liberado == Decimal("16120.00")


def test_preco_fora_do_padrao_e_bloqueado_sem_ser_corrigido():
    linhas = montar(leitura_de({**TABELA, "MSA-20": ["2.000,00", "220,00", "2.600,00"]}))
    suspeita = linhas.pop(("MSA-20", "Tecido B", VIGENCIA))
    assert suspeita.situacao == Situacao.BLOQUEADO
    assert suspeita.preco == Decimal("220.00")
    assert suspeita.preco_liberado is None
    assert "R$ 220,00" in suspeita.motivos[0]
    assert {x.situacao for x in linhas.values()} == {Situacao.OK}


@pytest.mark.parametrize(("situacao_ia", "esperada"), [
    ("sob_consulta", Situacao.SOB_CONSULTA), ("nao_disponivel", Situacao.NAO_DISPONIVEL)])
def test_celula_sem_preco_nunca_vira_zero(leitura_fiel, situacao_ia, esperada):
    linha = montar(alterar(leitura_fiel, "CAD-01", "Tecido C", situacao=situacao_ia, texto=None))[
        "CAD-01", "Tecido C", VIGENCIA]
    assert (linha.situacao, linha.preco) == (esperada, None)


@pytest.mark.parametrize("texto", [None, "ilegível", "0,00"])
def test_preco_ilegivel_e_bloqueado(leitura_fiel, texto):
    linha = montar(alterar(leitura_fiel, "CAD-01", "Tecido A", texto=texto))["CAD-01", "Tecido A", VIGENCIA]
    assert (linha.situacao, linha.preco) == (Situacao.BLOQUEADO, None)


def test_preco_sem_centavos_pede_conferencia(leitura_fiel):
    linha = montar(alterar(leitura_fiel, "MSA-10", "Tecido A", texto="R$ 1.000"))["MSA-10", "Tecido A", VIGENCIA]
    assert (linha.situacao, linha.preco_liberado) == (Situacao.CONFERIR, Decimal("1000.00"))


def test_promocao_usa_preco_vigente_e_guarda_a_data(leitura_fiel):
    linha = montar(alterar(leitura_fiel, "MSA-10", "Tecido B", texto="990,00", texto_riscado="1.100,00",
                           valido_ate=date(2027, 3, 31)))["MSA-10", "Tecido B", VIGENCIA]
    assert linha.preco == Decimal("990.00")
    assert linha.valido_ate == date(2027, 3, 31)
    assert linha.situacao == Situacao.CONFERIR
    assert "1.100,00" in linha.motivos[0]


def test_errata_substitui_o_preco_e_registra_o_anterior():
    linhas = montar(leitura_de(TABELA, correcoes=[correcao(tipo="preco_corrigido", texto="R$ 1.150,00")]))
    linha = linhas["MSA-10", "Tecido B", VIGENCIA]
    assert (linha.preco, linha.situacao) == (Decimal("1150.00"), Situacao.CONFERIR)
    assert "R$ 1.100,00" in linha.motivos[0]
    assert sum(x.situacao != Situacao.OK for x in linhas.values()) == 1


def test_errata_ignora_diferenca_de_maiuscula():
    linhas = montar(leitura_de(TABELA, correcoes=[
        correcao(tipo="preco_corrigido", acabamento="tecido b", texto="1.150,00")]))
    assert linhas["MSA-10", "Tecido B", VIGENCIA].preco == Decimal("1150.00")


def test_fim_de_linha_mantem_o_preco_com_prazo():
    linha = montar(leitura_de(TABELA, correcoes=[correcao(tipo="fim_de_linha", data=date(2027, 6, 30))]))[
        "MSA-10", "Tecido B", VIGENCIA]
    assert (linha.preco, linha.valido_ate) == (Decimal("1100.00"), date(2027, 6, 30))
    assert linha.situacao == Situacao.CONFERIR


def test_mudanca_futura_cria_segunda_vigencia_sem_buraco_nem_sobreposicao():
    linhas = montar(leitura_de(TABELA, correcoes=[
        correcao(tipo="preco_apos_data", texto="1.200,00", data=date(2027, 3, 31))]))
    assert len(linhas) == 13
    atual, futura = linhas["MSA-10", "Tecido B", VIGENCIA], linhas["MSA-10", "Tecido B", date(2027, 4, 1)]
    assert (atual.preco, atual.valido_ate) == (Decimal("1100.00"), date(2027, 3, 31))
    assert (futura.preco, futura.valido_ate) == (Decimal("1200.00"), None)


def test_datas_em_conflito_bloqueiam(leitura_fiel):
    dados = alterar(leitura_fiel, "MSA-10", "Tecido B", valido_ate=date(2027, 3, 15)).model_dump()
    dados["correcoes"] = [correcao(tipo="preco_apos_data", texto="1.200,00", data=date(2027, 3, 31))]
    linhas = montar(Leitura.model_validate(dados))
    assert len(linhas) == 12
    assert linhas["MSA-10", "Tecido B", VIGENCIA].situacao == Situacao.BLOQUEADO


@pytest.mark.parametrize("campos", [
    {"tipo": "preco_corrigido", "codigo": "XXX-99", "texto": "1.150,00"},
    {"tipo": "preco_corrigido", "texto": "mil reais"},
    {"tipo": "fim_de_linha"},
    {"tipo": "preco_apos_data", "texto": "1.150,00"},
])
def test_correcao_que_nao_da_para_aplicar_vira_bloqueio_visivel(campos):
    linhas = montar_linhas(leitura_de(TABELA, correcoes=[correcao(**campos)]), Conferencia(), 0.25, 3)
    assert len(linhas) == 13
    assert linhas[-1].situacao == Situacao.BLOQUEADO
    assert linhas[-1].produto == "Correção não aplicada"
    assert {x.situacao for x in linhas[:-1]} == {Situacao.OK}


def test_divergencia_bloqueia_so_o_codigo_atingido(leitura_fiel):
    linhas = montar(leitura_fiel, Conferencia(divergencias={(1, "CAD-01"): "IA leu X; na página há Y"}))
    bloqueados = {x.codigo for x in linhas.values() if x.situacao == Situacao.BLOQUEADO}
    assert bloqueados == {"CAD-01"}
    assert sum(x.situacao == Situacao.BLOQUEADO for x in linhas.values()) == 3


def test_codigo_esquecido_pela_ia_aparece_bloqueado(leitura_fiel):
    linhas = montar_linhas(leitura_fiel, Conferencia(divergencias={(1, "NOV-33"): "IA leu nada"}), 0.25, 3)
    assert (linhas[-1].codigo, linhas[-1].situacao) == ("NOV-33", Situacao.BLOQUEADO)


def test_pagina_escaneada_pede_conferencia_mesmo_sem_divergencia(leitura_fiel):
    linhas = montar(leitura_fiel, Conferencia(escaneadas={1}))
    assert {x.situacao for x in linhas.values()} == {Situacao.CONFERIR}


def test_bloqueio_nao_e_rebaixado_por_aviso_posterior(leitura_fiel):
    linha = next(iter(montar(leitura_fiel).values()))
    linha.bloquear("grave")
    linha.conferir("leve")
    assert (linha.situacao, linha.motivos) == (Situacao.BLOQUEADO, ["grave", "leve"])


def test_item_repetido_bloqueia_as_duas_linhas():
    dados = leitura_de(TABELA).model_dump()
    copia = {**dados["itens"][0], "precos": [dados["itens"][0]["precos"][0]]}
    dados["itens"].append(copia)
    linhas = montar_linhas(Leitura.model_validate(dados), Conferencia(), 0.25, 3)
    assert [x.id for x in linhas if x.situacao == Situacao.BLOQUEADO] == ["P0001", "P0013"]


@pytest.mark.parametrize(("configuracao", "medidas", "esperada"), [
    ("3 lugares", "220 × 95 × 80", "3 lugares, Tecido A"),
    (None, "220 × 95 × 80", "220 × 95 × 80 cm, Tecido A"),
    (None, None, "MSA-20, Tecido A"),
])
def test_variacao_distingue_codigos_do_mesmo_produto(configuracao, medidas, esperada):
    dados = leitura_de(TABELA).model_dump()
    dados["itens"][1].update(produto=dados["itens"][0]["produto"], configuracao=configuracao, medidas=medidas)
    linhas = montar(Leitura.model_validate(dados))
    assert linhas["MSA-20", "Tecido A", VIGENCIA].variacao == esperada


def test_configuracao_unica_nao_polui_a_variacao(leitura_fiel):
    dados = leitura_fiel.model_dump()
    dados["itens"][0]["configuracao"] = "Única"
    assert montar(Leitura.model_validate(dados))["MSA-10", "Tecido A", VIGENCIA].variacao == "Tecido A"


def test_errata_que_da_preco_a_item_sob_consulta_exige_conferencia():
    dados = alterar(leitura_de(TABELA), "MSA-10", "Tecido B", situacao="sob_consulta", texto=None).model_dump()
    dados["correcoes"] = [correcao(tipo="preco_corrigido", texto="1.150,00")]
    linha = montar(Leitura.model_validate(dados))["MSA-10", "Tecido B", VIGENCIA]
    assert (linha.preco, linha.situacao) == (Decimal("1150.00"), Situacao.CONFERIR)
    assert "sem preço" in linha.motivos[-1]


def test_correcao_com_problema_nao_impede_as_seguintes(leitura_fiel):
    dados = alterar(leitura_fiel, "MSA-20", "Tecido A", valido_ate=date(2027, 3, 15)).model_dump()
    dados["correcoes"] = [
        correcao(tipo="preco_corrigido", codigo="XXX-99", texto="1,00"),
        correcao(tipo="fim_de_linha", codigo="MSA-20", acabamento="Tecido A", data=date(2027, 5, 1)),
        correcao(tipo="preco_corrigido", texto="1.150,00"),
    ]
    linhas = montar_linhas(Leitura.model_validate(dados), Conferencia(), 0.25, 3)
    assert next(x for x in linhas if (x.codigo, x.acabamento) == ("MSA-10", "Tecido B")).preco == Decimal("1150.00")


def test_correcao_nao_aplicada_diz_qual_e_onde_esta():
    linhas = montar_linhas(leitura_de(TABELA, correcoes=[
        correcao(tipo="preco_corrigido", codigo="XXX-99", texto="1.150,00")]), Conferencia(), 0.25, 3)
    aviso = linhas[-1]
    assert (aviso.variacao, aviso.codigo, aviso.acabamento, aviso.pagina, aviso.valido_de) == (
        "Tecido B", "XXX-99", "Tecido B", 2, VIGENCIA)
    assert "página 2" in aviso.motivos[0]
    assert "preco_corrigido" in aviso.motivos[0]


def test_vigencia_futura_herda_os_dados_e_vem_logo_depois_da_atual():
    linhas = montar_linhas(leitura_de(TABELA, correcoes=[
        correcao(tipo="preco_apos_data", texto="1.200,00", data=date(2027, 3, 31))]), Conferencia(), 0.25, 3)
    posicao = next(i for i, x in enumerate(linhas) if x.valido_ate == date(2027, 3, 31))
    atual, futura = linhas[posicao], linhas[posicao + 1]
    assert futura.valido_de == date(2027, 4, 1)
    for campo in ("produto", "variacao", "codigo", "acabamento", "pagina", "medidas"):
        assert getattr(futura, campo) == getattr(atual, campo), campo
    assert [x.id for x in linhas] == [f"P{n:04d}" for n in range(1, 14)]


def test_codigo_esquecido_mostra_onde_procurar(leitura_fiel):
    linha = montar_linhas(leitura_fiel, Conferencia(divergencias={(7, "NOV-33"): "IA leu nada; na página há 9,00"}),
                          0.25, 3)[-1]
    assert (linha.produto, linha.variacao, linha.acabamento, linha.pagina, linha.valido_de) == (
        "Item não lido pela IA", "NOV-33", "", 7, VIGENCIA)
    assert "página 7" in linha.motivos[0]
    assert "na página há 9,00" in linha.motivos[0]


@pytest.mark.parametrize(("campos", "trechos", "ausente"), [
    ({"texto_riscado": "1.100,00"}, ["sem data de fim", "1.100,00"], "até"),
    ({"valido_ate": date(2027, 3, 31)}, ["até 31/03/2027"], "riscado"),
])
def test_promocao_incompleta_tambem_pede_conferencia(leitura_fiel, campos, trechos, ausente):
    linha = montar(alterar(leitura_fiel, "MSA-10", "Tecido B", **campos))["MSA-10", "Tecido B", VIGENCIA]
    assert linha.situacao == Situacao.CONFERIR
    assert all(t in linha.motivos[0] for t in trechos)
    assert ausente not in linha.motivos[0]


def test_todo_bloqueio_explica_o_motivo_para_quem_confere(leitura_fiel):
    ilegivel = montar(alterar(leitura_fiel, "CAD-01", "Tecido A", texto="8S0,00"))["CAD-01", "Tecido A", VIGENCIA]
    assert "8S0,00" in ilegivel.motivos[0]
    sem_ocr = montar(leitura_fiel, Conferencia(sem_segunda_leitura={1}))["CAD-01", "Tecido A", VIGENCIA]
    assert "sem OCR" in sem_ocr.motivos[0]
    dados = leitura_fiel.model_dump()
    dados["itens"].append(dados["itens"][0])
    repetida = montar_linhas(Leitura.model_validate(dados), Conferencia(), 0.25, 3)[0]
    assert "mais de uma vez" in repetida.motivos[0]
    conflito = alterar(leitura_fiel, "MSA-10", "Tecido B", valido_ate=date(2027, 3, 15)).model_dump()
    conflito["correcoes"] = [correcao(tipo="fim_de_linha", data=date(2027, 3, 31))]
    linha = montar(Leitura.model_validate(conflito))["MSA-10", "Tecido B", VIGENCIA]
    assert "15/03/2027" in linha.motivos[-1]
    assert "31/03/2027" in linha.motivos[-1]


def test_medidas_chegam_a_linha(leitura_fiel):
    assert montar(leitura_fiel)["MSA-10", "Tecido A", VIGENCIA].medidas == "100 × 50 × 75"
