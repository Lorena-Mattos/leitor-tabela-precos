# Leitor de tabelas de preços em PDF

Lê a tabela de preços que o fornecedor manda em PDF e gera uma planilha com **produto, variação e preço**.
A IA faz a leitura, o código confere preço por preço contra a página, e uma pessoa decide o que ficou em dúvida.
Nenhum preço vai para a carga sem passar por essas etapas.

> Projeto de uso restrito, criado para um processo seletivo. Leia a [LICENSE](LICENSE) antes de usar.

## Sumário

- [Resultado no PDF de exemplo](#resultado-no-pdf-de-exemplo)
- [Como funciona](#como-funciona)
- [Requisitos](#requisitos)
- [Instalação](#instalação)
- [Como executar](#como-executar)
- [Configuração](#configuração)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Testes](#testes)
- [Segurança e privacidade](#segurança-e-privacidade)
- [Limites conhecidos](#limites-conhecidos)
- [Ferramentas usadas](#ferramentas-usadas)
- [Licença](#licença)

## Resultado no PDF de exemplo

| Situação | Linhas | O que significa |
|---|---:|---|
| OK | 90 | As duas leituras bateram e nenhuma regra acusou problema |
| Conferir | 10 | Errata, promoção com data, saída de linha ou página escaneada |
| Bloqueado | 1 | Preço fora do padrão: R$ 1.389,00 no Sofá Jatobá (JAT-02), Grade 2 |
| Sob consulta | 2 | O preço precisa ser pedido ao fornecedor |
| Não disponível | 2 | O fornecedor não oferece a variação |
| **Total** | **105** | |

## Como funciona

```mermaid
flowchart LR
    PDF[PDF do fornecedor] --> IA[IA lê e devolve<br/>os preços como texto]
    PDF --> SEG[Segunda leitura<br/>texto do PDF ou OCR]
    IA --> COMP[Compara<br/>preço por preço]
    SEG --> COMP
    COMP --> REGRAS[Aplica errata, promoção<br/>e busca preço fora do padrão]
    REGRAS --> XLSX[Planilha com a<br/>aba Conferência]
    XLSX --> PESSOA{Pessoa decidiu<br/>tudo?}
    PESSOA -- não --> XLSX
    PESSOA -- sim --> CSV[CSV de carga]
```

1. **Primeira leitura.** A IA recebe o PDF e devolve os itens em um formato fixo. Ela copia os preços como
   estão impressos e é instruída a não corrigir nada.
2. **Segunda leitura.** O código extrai os preços da página, sem IA generativa. Página escaneada passa por OCR,
   com correção de inclinação. Diferença entre as leituras bloqueia o código do produto.
3. **Regras.** Aplica errata, promoção e saída de linha, e bloqueia preço que foge do padrão da própria tabela.
4. **Conferência.** A pessoa resolve as linhas marcadas na planilha.
5. **Liberação.** O CSV só é gerado quando todas as decisões têm nome de quem conferiu.

As decisões de projeto e o que se perde em cada uma estão em [docs/arquitetura.md](docs/arquitetura.md).

## Requisitos

| Item | Versão | Para quê |
|---|---|---|
| Python | 3.12 ou mais recente | Rodar o projeto |
| Tesseract OCR | 5 | Conferir páginas escaneadas. Sem ele o projeto roda, mas avisa que só a IA leu essas páginas |
| Chave da API da Anthropic | | Ler um PDF novo. O PDF de exemplo já tem a leitura gravada e roda sem chave |

## Instalação

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.EXAMPLE .env
```

Tesseract: instale a versão para Windows e confirme que a pasta dele está no `PATH` com `tesseract --version`.

**macOS**

```bash
brew install tesseract tesseract-lang
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.EXAMPLE .env
```

**Linux (Debian e Ubuntu)**

```bash
sudo apt-get install -y tesseract-ocr tesseract-ocr-por
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.EXAMPLE .env
```

## Como executar

**1. Ler o PDF e gerar a planilha**

```bash
python main.py ler entrada/Case_IA_Tabela_de_Precos_Exemplo.pdf
```

A planilha sai em `saida/`, com data e hora no nome, para não apagar uma conferência em andamento.

| Opção | Efeito |
|---|---|
| `--fonte auto` | Padrão. Usa a leitura gravada deste PDF, se existir. Se não, chama a API |
| `--fonte api` | Chama a IA agora, mesmo que exista leitura gravada |
| `--fonte gravada` | Nunca chama a API |
| `--saida PASTA` | Muda a pasta da planilha |

**2. Conferir**

Na aba **Conferência**, preencha as três colunas amarelas:

| Coluna | Como preencher |
|---|---|
| Decisão | `Aprovar` usa o preço lido. `Corrigir` usa o preço confirmado. `Descartar` tira o item da carga |
| Preço confirmado (R$) | Obrigatório quando a decisão é `Corrigir` |
| Conferido por | Nome de quem decidiu. Obrigatório sempre |

Itens sob consulta podem ficar em branco: eles não travam a carga e ficam fora dela.

**3. Liberar a carga**

```bash
python main.py liberar saida/NOME_DA_PLANILHA.xlsx
```

Se faltar alguma decisão, o comando lista as pendências e não gera o arquivo.

**Códigos de saída**, para uso em agendador ou RPA:

| Código | Significado |
|---:|---|
| 0 | Sucesso |
| 1 | Falha de execução ou de entrada. O motivo está no log |
| 2 | Comando digitado errado |
| 3 | Há conferência pendente. Nada foi liberado |

## Configuração

Variáveis do arquivo `.env`:

| Variável | Padrão | Descrição |
|---|---|---|
| `ANTHROPIC_API_KEY` | vazio | Chave da API. Só é usada para ler PDF novo |
| `MODELO_IA` | `claude-sonnet-5-6` | Modelo que faz a leitura |
| `DESVIO_MAXIMO` | `0.25` | Desvio aceito em relação ao padrão da tabela, de 0 a 1 |

## Estrutura do projeto

```text
leitor-tabela-precos/
├── main.py                     linha de comando e códigos de saída
├── config/
│   └── settings.py             leitura do .env
├── leitor_precos/
│   ├── contrato.py             formato que a IA é obrigada a devolver
│   ├── processo.py             orquestra as etapas
│   ├── leitura/
│   │   ├── ia.py               primeira leitura, pela API ou gravada
│   │   └── segunda_leitura.py  texto do PDF ou OCR, e comparação
│   ├── regras/
│   │   ├── precos.py           converte o texto do preço em número
│   │   ├── padrao.py           encontra preço fora do padrão da tabela
│   │   └── tabela.py           errata, promoção, bloqueios e situação
│   ├── saida/
│   │   ├── planilha.py         gera o Excel
│   │   └── liberacao.py        valida as decisões e gera o CSV
│   └── utils/                  log e erros do processo
├── tests/
│   ├── unit/                   regras isoladas
│   ├── integracao/             PDF, OCR, API simulada, planilha e CSV
│   └── gabarito/               resposta esperada, montada fora do projeto
├── docs/arquitetura.md         decisões e limites
├── entrada/                    PDFs a ler
├── respostas/                  leituras da IA gravadas, para auditoria
├── saida/  logs/               gerados na execução, fora do Git
└── .github/workflows/          testes automáticos a cada envio
```

## Testes

```bash
pip install -r requirements-dev.txt
pytest                      # suíte completa
pytest tests/unit           # só as regras, em cerca de 1 segundo
pytest --cov                # com cobertura
ruff check .                # estilo e segurança básica
```

O que garante que os testes não passam à toa:

- **Gabarito independente.** As 105 linhas esperadas foram montadas por um script à parte, que não usa o código do projeto.
- **Erros plantados.** Os testes trocam, inventam e apagam preços na resposta da IA e exigem que o código certo seja acusado.
- **Alarme falso também reprova.** Leitura correta e variação comercial normal precisam passar sem nenhum aviso.
- **Layouts diferentes do case.** Os PDFs de teste são fictícios e gerados na hora: em tabela, em cartões e escaneados com inclinação.
- **API simulada de verdade.** A biblioteca oficial conversa com um servidor HTTP local. Só a resposta é simulada.
- **Teste de mutação.** O [mutmut](https://github.com/boxed/mutmut) altera o código de propósito e verifica se algum teste falha.
  Nos módulos que decidem preço, 942 de 1.065 alterações foram detectadas (88%). As 123 restantes estão em texto de
  mensagem, ajuste fino do OCR, formato de arquivo e alguns casos de borda.

Para repetir a mutação, em Linux ou macOS: `pip install mutmut==3.10.0` e `mutmut run`.

## Segurança e privacidade

- A chave da API fica só no `.env`, que está no `.gitignore`.
- O PDF novo é enviado à API da Anthropic. Tabela de fornecedor pode ser confidencial: valide o envio com a empresa antes de usar.
- O texto do PDF é tratado como dado. O prompt manda ignorar instruções que apareçam dentro do arquivo, e um preço
  que não esteja impresso na página é bloqueado pela segunda leitura.

## Limites conhecidos

- Testado com um único PDF de fornecedor, o do case, e com PDFs fictícios.
- A leitura gravada do PDF de exemplo foi feita no aplicativo do Claude, com as mesmas regras do prompt. A chamada
  pela API foi testada com um servidor simulado, ainda não com o serviço real.
- Mesas e cadeiras têm poucos produtos parecidos, então um erro de impressão nelas é mais difícil de perceber.
  A evolução natural é comparar com a tabela anterior do fornecedor.
- A segunda leitura depende de código de produto no formato `ABC-123`.

## Ferramentas usadas

| Ferramenta | Uso |
|---|---|
| Claude (Anthropic) | Leitura do PDF e apoio no código, nos testes, na documentação e na apresentação |
| Python | Linguagem do protótipo |
| pdfplumber, Tesseract e OpenCV | Segunda leitura: texto do PDF, OCR e correção de página torta |
| Pydantic | Formato obrigatório da resposta da IA |
| openpyxl | Planilha |
| pytest, Hypothesis, mutmut e Ruff | Testes, teste de mutação e estilo |

## Licença

Copyright (c) 2026 Lorena Mattos Machado Mauro. Todos os direitos reservados.

O uso é permitido apenas para avaliar a candidatura da autora no processo seletivo. Uso em operação, cópia, adaptação
ou distribuição dependem de autorização por escrito. Os termos completos estão na [LICENSE](LICENSE).
