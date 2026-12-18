# Validação de Folha — Comissões pagas x esperadas

Pipeline em Python que recalcula, linha a linha, quanto cada colaborador
deveria ter recebido de comissão, prêmio e DSR a partir das vendas do mês —
e compara com o que foi efetivamente pago na folha de pagamento. O resultado
é um relatório de divergências com diagnóstico do motivo provável e o impacto
financeiro total do período.

> **Privacidade:** este repositório não contém nenhum dado real de folha,
> pessoa ou empresa. A demonstração usa dados 100% sintéticos. Em uso real,
> os dados ficam apenas nas máquinas e pastas configuradas localmente.

## O problema

Comissão de varejo costuma envolver várias regras ao mesmo tempo: percentual
sobre a venda, prêmio por faixa de meta, DSR sobre a comissão, piso de
categoria garantido e meses parciais (férias, afastamento, admissão,
rescisão). Quando a folha é processada por um sistema/contabilidade externa,
um erro de regra pode se repetir mês após mês sem aparecer em nenhum total —
porque o total pago continua "parecendo certo". Só a conferência
colaborador a colaborador, mês a mês, expõe o desvio.

## A solução

1. **Coleta da folha** — lê os PDFs de folha de pagamento (inclusive dentro
   de arquivos `.zip`/`.rar` e subpastas), extraindo por colaborador as
   rubricas de comissão, complemento de comissão, prêmio e DSR, além de
   sinais de mês parcial. Arquivos duplicados são deduplicados para nunca
   somar o mesmo mês duas vezes.
2. **Recálculo do esperado** — a partir da planilha de vendas e das regras:
   - comissão = venda × taxa base;
   - prêmio = venda × taxa da meta atingida (sem meta, zero);
   - DSR apenas sobre a comissão (não sobre o prêmio), no período de
     fechamento do dia 26 do mês anterior ao dia 25 do mês de referência,
     contando domingos e feriados configuráveis;
   - piso total fechado da categoria (já inclui DSR) para cargos elegíveis,
     detectado automaticamente pelo valor pago repetido entre colaboradores
     do mesmo mês/regional — e **não forçado** em mês parcial, para não
     gerar falsa divergência.
3. **Conciliação** — casa cada linha de venda com o pagamento correspondente
   (código do colaborador, hash do documento ou nome compatível) e classifica:
   conforme, conforme pelo piso, diferença só de DSR, mês parcial ou
   **divergência real**, com diagnóstico: pago a maior, pago a menor, prêmio
   possivelmente duplicado, pagamento sem venda ou abaixo do piso.
4. **Relatório** — Excel com resumo executivo (conformidade, impacto pago a
   maior/a menor e saldo líquido), divergências ordenadas por impacto,
   resumo por tipo e por mês/regional, e o detalhe linha a linha com
   fórmulas/valores calculados ao lado dos pagos.

É a soma das divergências positivas ao longo dos meses que quantifica um gap
sistemático de pagamento — invisível nos totais, evidente na conciliação.

## Resultado do caso real

Em 2026, a validação encontrou um **gap de impacto de seis dígitos em
comissões pagas a mais**, que vinha se repetindo mês a mês. Nenhum dado real desse caso está neste
repositório; o número acima é o resultado agregado divulgado pela autora.

## Arquitetura

```
src/validacao_folha/
├── config.py      # configuração externa (JSON/variáveis de ambiente)
├── modelos.py     # modelos de domínio (Decimal para valores monetários)
├── texto.py       # normalização, casamento de nomes, hash de documento
├── calendario.py  # dias úteis e DSR no período 26 -> 25
├── regras.py      # comissão, prêmio, DSR, piso e detecção automática de piso
├── folha_pdf.py   # parser dos PDFs e extração segura de compactados
├── validacao.py   # conciliação esperado x pago e classificação
├── planilha.py    # entrada (vendas/regras) e relatório Excel
└── cli.py         # interface de linha de comando
simulacao/         # dados sintéticos + execução de ponta a ponta
tests/             # testes das regras principais
exemplos_saida/    # relatório e resumo gerados pela simulação (fictícios)
```

Decisões de privacidade e segurança:

- Documentos (CPF) nunca são gravados: viram hash com sal apenas para
  casamento de registros, e não aparecem no relatório.
- Rubricas da folha, feriados, regionais e caminhos são configuração
  externa — nada de empresa, loja ou pessoa embutido no código.
- Extração de ZIP com proteção contra path traversal (zip-slip).
- Valores monetários em `Decimal`, tolerâncias explícitas de conferência.

## Como rodar a simulação

```bash
pip install -r requirements.txt
python simulacao/executar_simulacao.py
python -m unittest discover -s tests -v
```

A simulação gera 12 registros fictícios cobrindo casos corretos, pagos a
maior, pagos a menor, prêmio duplicado, pagamento sem venda, piso de
categoria, mês parcial e diferença apenas de DSR — e produz o relatório de
exemplo em `exemplos_saida/`, com aviso de dados fictícios.

## Uso com dados reais (local)

1. Copie `config.example.json` para `config.json` e ajuste caminhos,
   rubricas, feriados e regionais.
2. Prepare a planilha de entrada com as abas `vendas` e `regras_comissao`
   (colunas nomeadas, ver `planilha.py`).
3. Rode:

```bash
PYTHONPATH=src python -m validacao_folha.cli --config config.json
```

## Limitações

- O parser de PDF depende do layout do sistema de folha; layouts diferentes
  exigem ajustar as expressões regulares e as rubricas na configuração.
- O casamento por nome é conservador, mas nomes muito parecidos no mesmo mês
  devem ser conferidos manualmente — por isso o relatório separa "sem folha"
  de divergência real.
- A detecção automática de piso pressupõe vários colaboradores no piso no
  mesmo mês/regional; sem repetição suficiente, o piso pode ser informado
  explicitamente.
- A ferramenta aponta e quantifica divergências; a correção na folha e
  eventuais descontos/ressarcimentos são decisão da empresa e do DP.

## Autoria

Bruna Flor — [LinkedIn](https://www.linkedin.com/in/bruna-flor) ·
[GitHub](https://github.com/brunaflor-analytics)

Licença MIT (aguardando aprovação final da autora para este repositório).
