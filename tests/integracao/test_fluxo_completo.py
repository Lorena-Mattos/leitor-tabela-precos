# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""Do PDF do case ao CSV de carga, comparado com um gabarito montado fora do projeto."""
import csv
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import load_workbook

import main as cli
from leitor_precos.leitura.ia import LeitorIA
from leitor_precos.processo import processar
from leitor_precos.saida.liberacao import liberar
from leitor_precos.utils.erros import ArquivoInvalido, ConferenciaPendente
from tests.conftest import PDF_DO_CASE, RESPOSTAS

GABARITO = Path(__file__).parent.parent / "gabarito" / "tabela_27.csv"


@pytest.fixture(scope="module")
def planilha_original(tmp_path_factory) -> Path:
    destino, _ = processar(PDF_DO_CASE, LeitorIA("", "", RESPOSTAS), tmp_path_factory.mktemp("saida"),
                           0.25, 3, "gravada")
    return destino


@pytest.fixture
def planilha(planilha_original, tmp_path) -> Path:
    copia = tmp_path / "planilha.xlsx"
    copia.write_bytes(planilha_original.read_bytes())
    return copia


def linhas_da_aba(planilha: Path, aba: str) -> list[dict]:
    cabecalho, *valores = load_workbook(planilha)[aba].iter_rows(values_only=True)
    return [dict(zip(cabecalho, v, strict=True)) for v in valores]


def preencher(planilha: Path, decidir) -> None:
    """Simula a pessoa na aba Conferência. decidir(linha) devolve (decisão, preço, nome)."""
    livro = load_workbook(planilha)
    aba = livro["Conferência"]
    titulos = [c.value for c in aba[1]]
    for linha in aba.iter_rows(min_row=2):
        dados = dict(zip(titulos, (c.value for c in linha), strict=True))
        for celula, valor in zip(linha[-3:], decidir(dados), strict=True):
            celula.value = valor
    livro.save(planilha)


def aprovar_tudo(linha: dict) -> tuple:
    if linha["Situação"] == "Bloqueado":
        return "Corrigir", 13890, "Ana"
    if linha["Situação"] == "Sob consulta":
        return None, None, None
    return "Aprovar", None, "Ana"


def test_planilha_bate_com_o_gabarito_linha_por_linha(planilha_original):
    def iso(valor: datetime | None) -> str:
        return f"{valor:%Y-%m-%d}" if valor else ""

    with GABARITO.open(encoding="utf-8") as arquivo:
        esperado = sorted(tuple(x.values()) for x in csv.DictReader(arquivo, delimiter=";"))
    obtido = sorted(
        (x["Código"], next(a for c, a, *_ in esperado if c == x["Código"] and x["Variação"].endswith(a)),
         iso(x["Válido de"]), "" if x["Preço (R$)"] is None else f"{x['Preço (R$)']:.2f}",
         x["Situação"], iso(x["Válido até"]))
        for x in linhas_da_aba(planilha_original, "Preços"))
    assert len(obtido) == 105
    assert obtido == esperado


def test_nome_do_produto_atravessa_a_quebra_de_pagina(planilha_original):
    nomes = {x["Código"]: x["Produto"] for x in linhas_da_aba(planilha_original, "Preços")}
    assert nomes["IPE-03"] == nomes["IPE-04"] == "Sofá Ipê"


def test_conferencia_traz_exatamente_o_que_precisa_de_pessoa(planilha_original):
    precos = {x["ID"]: x["Situação"] for x in linhas_da_aba(planilha_original, "Preços")}
    conferencia = {x["ID"]: x["Situação"] for x in linhas_da_aba(planilha_original, "Conferência")}
    assert conferencia == {i: s for i, s in precos.items() if s not in ("OK", "Não disponível")}
    assert len(conferencia) == 13


def test_preco_bloqueado_nao_aparece_na_aba_que_as_pessoas_copiam(planilha_original):
    bloqueada, = (x for x in linhas_da_aba(planilha_original, "Preços") if x["Situação"] == "Bloqueado")
    assert (bloqueada["Código"], bloqueada["Preço (R$)"]) == ("JAT-02", None)
    lida, = (x for x in linhas_da_aba(planilha_original, "Conferência") if x["ID"] == bloqueada["ID"])
    assert lida["Preço lido (R$)"] == 1389


def test_planilha_abre_pronta_para_uso(planilha_original):
    livro = load_workbook(planilha_original)
    assert livro.sheetnames == ["Preços", "Conferência", "Condições", "Resumo"]
    precos, conferencia = livro["Preços"], livro["Conferência"]
    assert (precos["C2"].value, precos["C2"].number_format) == (9870, "#,##0.00")
    assert precos["H2"].number_format == "dd/mm/yyyy"
    assert (precos.auto_filter.ref, precos.freeze_panes) == ("A1:K106", "A2")
    lista, = conferencia.data_validations.dataValidation
    assert (str(lista.sqref), lista.formula1) == ("H2:H14", '"Aprovar,Corrigir,Descartar"')
    resumo = dict(livro["Resumo"].iter_rows(min_row=2, values_only=True))
    assert (resumo["Linhas geradas"], resumo["Preços impressos encontrados"]) == (105, 103)
    assert (resumo["Situação: OK"], resumo["Situação: Bloqueado"]) == (90, 1)


def test_libera_depois_de_todas_as_decisoes(planilha):
    preencher(planilha, aprovar_tudo)
    destino, quantidade, de_fora = liberar(planilha)
    with destino.open(encoding="utf-8-sig") as arquivo:
        carga = {(x["codigo"], x["variacao"], x["valido_de"]): x for x in csv.DictReader(arquivo, delimiter=";")}
    assert destino.read_bytes().startswith(b"\xef\xbb\xbf"), "sem BOM o Excel estraga os acentos"
    assert quantidade == len(carga) == 101
    assert len(de_fora) == 4
    assert carga["JAT-02", "3 lugares, Grade 2", "04/01/2027"]["preco"] == "13890,00"
    assert carga["CAM-01", "Couro", "04/01/2027"]["preco"] == "7940,00"
    promocao = carga["ALE-65", "Assento a 65 cm (balcão), Freijó", "04/01/2027"]
    assert (promocao["preco"], promocao["valido_ate"]) == ("1390,00", "31/01/2027")
    assert carga["ALE-65", "Assento a 65 cm (balcão), Freijó", "01/02/2027"]["preco"] == "1650,00"


def test_sem_decisao_nada_e_liberado(planilha):
    with pytest.raises(ConferenciaPendente) as erro:
        liberar(planilha)
    assert len(erro.value.pendencias) == 11  # 1 bloqueada e 10 a conferir
    assert list(planilha.parent.glob("*.csv")) == []


@pytest.mark.parametrize("decisao", [
    (None, None, "Ana"), ("Aprovar", None, None), ("Aprovar", None, "  "), ("Corrigir", None, "Ana"),
    ("Corrigir", 0, "Ana"), ("Corrigir", -5, "Ana"), ("Corrigir", True, "Ana"),
    ("Corrigir", "a combinar", "Ana"), ("Talvez", 10, "Ana"),
])
def test_uma_unica_decisao_invalida_segura_a_carga_inteira(planilha, decisao):
    preencher(planilha, lambda x: decisao if x["Situação"] == "Bloqueado" else aprovar_tudo(x))
    with pytest.raises(ConferenciaPendente) as erro:
        liberar(planilha)
    assert len(erro.value.pendencias) == 1
    assert "Sofá Jatobá, 3 lugares, Grade 2" in erro.value.pendencias[0]


def test_descartar_tira_o_item_da_carga(planilha):
    preencher(planilha, lambda x: ("Descartar", None, "Ana") if x["Situação"] == "Bloqueado" else aprovar_tudo(x))
    _, quantidade, de_fora = liberar(planilha)
    assert quantidade == 100
    assert any("Sofá Jatobá" in x for x in de_fora)


def test_resposta_do_fornecedor_entra_na_carga(planilha):
    preencher(planilha, lambda x: ("Corrigir", "9.600,00", "Ana") if x["Situação"] == "Sob consulta"
              else aprovar_tudo(x))
    _, quantidade, _ = liberar(planilha)
    assert quantidade == 103


def test_apagar_linha_da_conferencia_nao_burla_a_porta(planilha):
    preencher(planilha, aprovar_tudo)
    livro = load_workbook(planilha)
    livro["Conferência"].delete_rows(2)
    livro.save(planilha)
    with pytest.raises(ConferenciaPendente, match="1 pendência"):
        liberar(planilha)


def test_planilha_com_colunas_alteradas_e_recusada(planilha):
    livro = load_workbook(planilha)
    livro["Preços"]["C1"] = "Valor"
    livro.save(planilha)
    with pytest.raises(ArquivoInvalido, match="colunas"):
        liberar(planilha)


def test_linha_de_comando_devolve_o_codigo_de_saida_certo(tmp_path, monkeypatch):
    monkeypatch.setattr(cli.settings, "PASTA_LOGS", tmp_path / "logs")
    assert cli.main(["ler", str(PDF_DO_CASE), "--fonte", "gravada", "--saida", str(tmp_path)]) == cli.SUCESSO
    gerada, = tmp_path.glob("*.xlsx")
    assert cli.main(["liberar", str(gerada)]) == cli.PENDENTE
    preencher(gerada, aprovar_tudo)
    assert cli.main(["liberar", str(gerada)]) == cli.SUCESSO
    assert cli.main(["ler", str(tmp_path / "nao_existe.pdf")]) == cli.FALHA
