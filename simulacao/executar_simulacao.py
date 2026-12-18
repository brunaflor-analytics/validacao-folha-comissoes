"""Executa a simulação sintética de ponta a ponta e gera o relatório de exemplo."""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from gerar_dados_sinteticos import gerar
from validacao_folha.planilha import salvar_relatorio
from validacao_folha.validacao import resumir, validar

AVISO = "SIMULAÇÃO COM DADOS 100% FICTÍCIOS — nenhum dado real de folha, pessoa ou empresa."


def main() -> int:
    inicio = time.perf_counter()
    vendas, pagamentos, regras, cfg, pisos = gerar()
    resultados = validar(vendas, pagamentos, regras, cfg, pisos=pisos)
    resumo = resumir(resultados)

    saida = Path(__file__).resolve().parents[1] / "exemplos_saida"
    saida.mkdir(exist_ok=True)
    salvar_relatorio(resultados, saida / "relatorio_validacao_exemplo.xlsx", aviso=AVISO)

    with (saida / "divergencias_exemplo.csv").open("w", newline="", encoding="utf-8") as fh:
        escritor = csv.writer(fh)
        escritor.writerow(["aviso", AVISO])
        escritor.writerow(["mes", "regional", "loja", "colaborador_ficticio", "calculado", "pago", "diferenca", "motivo"])
        for r in sorted((r for r in resultados if r.divergente), key=lambda r: abs(r.diferenca_total), reverse=True):
            escritor.writerow([r.venda.mes, r.venda.regional, r.venda.loja_id, r.venda.nome,
                               str(r.esperado.total_com_piso),
                               str(r.pagamento.total if r.pagamento else 0),
                               str(r.diferenca_total), r.motivo])

    resumo_json = {
        "aviso": AVISO,
        "registros": len(resultados),
        "registros_validados": resumo["registros_validados"],
        "registros_conformes": resumo["registros_conformes"],
        "taxa_conformidade": resumo["taxa_conformidade"],
        "divergencias": resumo["divergencias"],
        "impacto_pago_a_maior_ficticio": str(resumo["impacto_pago_a_maior"]),
        "impacto_pago_a_menor_ficticio": str(resumo["impacto_pago_a_menor"]),
        "saldo_liquido_ficticio": str(resumo["saldo_liquido_divergencias"]),
        "por_tipo": {k: {"qtd": v["qtd"], "diferenca": str(v["diferenca"])}
                     for k, v in resumo["por_tipo"].items()},
        "tempo_segundos": round(time.perf_counter() - inicio, 3),
    }
    (saida / "resumo_simulacao.json").write_text(
        json.dumps(resumo_json, ensure_ascii=False, indent=2), encoding="utf-8")

    print(AVISO)
    print(json.dumps(resumo_json, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
