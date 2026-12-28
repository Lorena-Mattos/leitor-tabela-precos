# Copyright (c) 2026 Lorena Mattos Machado Mauro. Uso restrito a avaliação: ver LICENSE.
"""O leitor conversa com um servidor HTTP local que imita a API. A biblioteca oficial roda de verdade."""
import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from leitor_precos.leitura.ia import PROMPT, LeitorIA
from leitor_precos.utils.erros import ArquivoInvalido, ErroDoProcesso, LeituraIncompleta, SemLeitura


class ApiFalsa:
    def __init__(self):
        self.pedidos: list[dict] = []
        self.status = 200
        self.texto = ""
        self.motivo = "end_turn"
        falsa = self

        class Rota(BaseHTTPRequestHandler):
            def do_POST(self):
                corpo = json.loads(self.rfile.read(int(self.headers["content-length"])))
                falsa.pedidos.append({"rota": self.path, "chave": self.headers["authorization"], "corpo": corpo})
                resposta = {"id": "msg_1", "type": "message", "role": "assistant", "model": corpo["model"],
                            "content": [{"type": "text", "text": falsa.texto}], "stop_reason": falsa.motivo,
                            "stop_sequence": None, "usage": {"input_tokens": 1, "output_tokens": 1}}
                if falsa.status != 200:
                    resposta = {"type": "error", "error": {"type": "authentication_error", "message": "chave recusada"}}
                dados = json.dumps(resposta).encode()
                self.send_response(falsa.status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)

            def log_message(self, *_):
                pass

        self.servidor = HTTPServer(("127.0.0.1", 0), Rota)
        self.url = f"http://127.0.0.1:{self.servidor.server_port}"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    falsa = ApiFalsa()
    yield falsa
    falsa.servidor.shutdown()
    falsa.servidor.server_close()


@pytest.fixture
def leitor(api, tmp_path):
    return LeitorIA("chave-de-teste", "modelo-de-teste", tmp_path / "nova" / "respostas", base_url=api.url)


def test_envia_o_pdf_inteiro_e_exige_o_contrato(api, leitor, pdf_em_tabela, leitura_fiel):
    api.texto = leitura_fiel.model_dump_json()
    leitura, origem = leitor.ler(pdf_em_tabela, "api")

    assert leitura == leitura_fiel
    assert "modelo-de-teste" in origem
    pedido, = api.pedidos
    assert (pedido["rota"], pedido["chave"]) == ("/v1/messages", "Bearer chave-de-teste")
    assert pedido["corpo"]["model"] == "modelo-de-teste"
    assert pedido["corpo"]["messages"] == [{"role": "user", "content": [
        {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                        "data": base64.b64encode(pdf_em_tabela.read_bytes()).decode()}},
        {"type": "text", "text": PROMPT},
    ]}]
    esquema = pedido["corpo"]["output_config"]["format"]
    assert esquema["type"] == "json_schema"
    assert {"itens", "correcoes"} <= set(esquema["schema"]["required"])


def test_segunda_execucao_nao_paga_a_api_de_novo(api, leitor, pdf_em_tabela, leitura_fiel):
    api.texto = leitura_fiel.model_dump_json()
    primeira = leitor.ler(pdf_em_tabela)
    assert leitor.ler(pdf_em_tabela) == primeira
    assert len(api.pedidos) == 1
    assert "Marcenaria Fictícia" in leitor.arquivo_de_resposta(pdf_em_tabela).read_text(encoding="utf-8")
    leitor.ler(pdf_em_tabela, "api")
    assert len(api.pedidos) == 2


def test_pdf_alterado_exige_leitura_nova(api, leitor, pdf_em_tabela, leitura_fiel):
    api.texto = leitura_fiel.model_dump_json()
    leitor.ler(pdf_em_tabela)
    pdf_em_tabela.write_bytes(pdf_em_tabela.read_bytes() + b"\n% nova versao")
    leitor.ler(pdf_em_tabela)
    assert len(api.pedidos) == 2


@pytest.mark.parametrize(("motivo", "cortar"), [("max_tokens", True), ("max_tokens", False), ("refusal", False)])
def test_resposta_incompleta_e_erro_e_nao_fica_gravada(api, leitor, pdf_em_tabela, leitura_fiel, motivo, cortar):
    texto = leitura_fiel.model_dump_json()
    api.texto, api.motivo = (texto[:200] if cortar else texto), motivo
    with pytest.raises(LeituraIncompleta, match="cortada" if cortar else motivo):
        leitor.ler(pdf_em_tabela, "api")
    assert not leitor.arquivo_de_resposta(pdf_em_tabela).exists()


def test_erro_da_api_vira_mensagem_do_processo(api, leitor, pdf_em_tabela):
    api.status = 401
    with pytest.raises(ErroDoProcesso, match="recusou"):
        leitor.ler(pdf_em_tabela, "api")


@pytest.mark.parametrize(("chave", "fonte"), [("", "auto"), ("", "api"), ("chave", "gravada")])
def test_sem_chave_ou_sem_gravacao_explica_o_que_fazer(tmp_path, pdf_em_tabela, chave, fonte):
    with pytest.raises(SemLeitura, match="ANTHROPIC_API_KEY"):
        LeitorIA(chave, "m", tmp_path).ler(pdf_em_tabela, fonte)


def test_api_sem_chave_avisa_que_ja_existe_leitura_gravada(api, leitor, pdf_em_tabela, leitura_fiel):
    api.texto = leitura_fiel.model_dump_json()
    leitor.ler(pdf_em_tabela)
    sem_chave = LeitorIA("", "m", leitor.pasta_respostas)
    with pytest.raises(SemLeitura, match="já tem leitura gravada"):
        sem_chave.ler(pdf_em_tabela, "api")
    assert sem_chave.ler(pdf_em_tabela)[0] == leitura_fiel


def test_recusa_arquivo_que_nao_e_pdf(tmp_path):
    falso = tmp_path / "tabela.pdf"
    falso.write_bytes(b"PK\x03\x04 isto e um zip")
    leitor = LeitorIA("chave", "m", tmp_path)
    with pytest.raises(ArquivoInvalido, match="não é um PDF"):
        leitor.ler(falso)
    with pytest.raises(ArquivoInvalido, match="não encontrado"):
        leitor.ler(tmp_path / "nao_existe.pdf")
