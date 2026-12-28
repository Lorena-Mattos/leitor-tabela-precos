# Arquitetura e decisões

## Fluxo

```mermaid
flowchart LR
    PDF[PDF do fornecedor] --> IA[IA lê<br/>leitura/ia.py]
    PDF --> OCR[Segunda leitura<br/>texto do PDF ou OCR]
    IA --> COMP{As leituras<br/>batem?}
    OCR --> COMP
    COMP --> REGRAS[Regras<br/>errata, promoção, padrão]
    REGRAS --> XLSX[Planilha]
    XLSX --> PESSOA[Pessoa decide<br/>aba Conferência]
    PESSOA --> PORTA{Alguma<br/>pendência?}
    PORTA -- sim --> PESSOA
    PORTA -- não --> CSV[CSV de carga]
```

## Decisões

| Decisão | Motivo | O que se perde |
|---|---|---|
| A IA devolve o preço como texto, e o código converte | Um modelo pode "corrigir" ou arredondar sem avisar. Texto copiado dá para comparar com a página | Um passo a mais de conversão |
| Resposta da IA presa a um contrato (`contrato.py`) | Resposta fora do formato vira erro, não vira linha errada | Campo novo exige mudar o contrato |
| Segunda leitura sem IA generativa | Duas chamadas ao mesmo modelo tendem a repetir o mesmo erro | Precisa de OCR para página escaneada |
| Comparar a sequência de preços por código, não a tabela inteira | Funciona em layouts diferentes sem configurar coluna por coluna | Exige que o fornecedor use código de produto |
| Preço suspeito fica vazio na aba Preços | É a aba que as pessoas copiam. Vazio chama atenção, 1.389,00 não chama | A linha só fica completa depois da conferência |
| A carga espera todas as decisões | Carga parcial deixa preço novo e antigo misturados no sistema | Uma dúvida atrasa a tabela toda |
| Resposta gravada pelo hash do PDF | Rodar de novo não custa outra chamada, e a auditoria mostra o que a IA respondeu | É preciso apagar o arquivo, ou usar `--fonte api`, para reler |

## Como o preço fora do padrão é encontrado

Em uma tabela de móveis, a diferença entre um tecido e outro é parecida em todos os produtos.
O cálculo (`regras/padrao.py`) separa o nível de cada produto e o nível de cada acabamento,
usando mediana, e compara cada preço com o esperado para aquela combinação.

- Só entra no cálculo o acabamento que aparece em pelo menos três códigos.
- O limite inicial é 25%. No PDF do case, o maior desvio legítimo foi de 15% e o erro
  do JAT-02 ficou em 90%. O limite deve ser revisto com o histórico real.

## Limites conhecidos

- Produto sem código impresso não passa pela segunda leitura: vira divergência e pede conferência.
- Preço errado em uma tabela com poucos produtos parecidos só é pego se as leituras divergirem.
  A evolução natural é comparar com a tabela anterior do mesmo fornecedor.
- O padrão de código esperado é `ABC-123`. Outros formatos exigem ajustar `CODIGO` em
  `leitura/segunda_leitura.py`.
- PDF com senha é recusado pela API.
