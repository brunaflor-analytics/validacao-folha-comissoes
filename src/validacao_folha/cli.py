"""Interface de linha de comando da validação de folha."""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .config import Configuracao
from .folha_pdf import coletar_folhas
from .planilha import carregar_vendas_e_regras, salvar_relatorio
from .validacao import resumir, validar


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Valida comissões da folha contra o esperado pelas vendas.")
    parser.add_argument("--config", default="config.json", help="Arquivo JSON de configuração")
    parser.add_argument("--pasta-folhas", help="Pasta com PDFs de folha (sobrescreve a config)")
    parser.add_argument("--planilha-entrada", help="Planilha com abas vendas e regras_comissao")
    parser.add_argument("--planilha-saida", help="Relatório Excel de saída")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg = Configuracao.carregar(args.config if Path(args.config).exists() else None)
    pasta = args.pasta_folhas or cfg.pasta_folhas
    entrada = args.planilha_entrada or cfg.planilha_entrada
    saida = args.planilha_saida or cfg.planilha_saida

    vendas, regras = carregar_vendas_e_regras(entrada)
    pagamentos = coletar_folhas(pasta, cfg)
    resultados = validar(vendas, pagamentos, regras, cfg)
    destino = salvar_relatorio(resultados, saida)
    resumo = resumir(resultados)
    print(f"Relatório salvo em: {destino}")
    print(f"Validados: {resumo['registros_validados']} | Conformes: {resumo['registros_conformes']} "
          f"| Divergências: {resumo['divergencias']}")
    print(f"Pago a maior: R$ {resumo['impacto_pago_a_maior']} | "
          f"Pago a menor: R$ {resumo['impacto_pago_a_menor']} | "
          f"Saldo líquido: R$ {resumo['saldo_liquido_divergencias']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
