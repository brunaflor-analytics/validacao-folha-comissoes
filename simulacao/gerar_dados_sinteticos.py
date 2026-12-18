"""Dados 100% sintéticos para demonstração — nenhum dado real de folha.

Colaboradores, lojas, vendas e pagamentos são fictícios e determinísticos.
Os pagamentos são derivados do cálculo esperado e depois perturbados para
criar, de propósito: casos corretos, pagos a maior, pagos a menor, prêmio
duplicado, pagamento sem venda, piso de categoria, mês parcial e diferença
apenas de DSR.
"""
from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from validacao_folha.config import Configuracao
from validacao_folha.modelos import PagamentoFolha, RegraComissao, VendaMes, dinheiro
from validacao_folha.regras import calcular_esperado

MES = "2026-02"
PISO = Decimal("2400.00")


def gerar() -> tuple[list[VendaMes], list[PagamentoFolha], list[RegraComissao], Configuracao, dict]:
    cfg = Configuracao(feriados_fixos={(1, 1), (12, 25)}, cargos_com_piso=["CONSULTOR"])
    regras = [
        RegraComissao("LOJA-01", "CONSULTOR", Decimal("0.020"), Decimal("0.004"), Decimal("0.008")),
        RegraComissao("LOJA-02", "CONSULTOR", Decimal("0.018"), Decimal("0.003"), Decimal("0.006")),
        RegraComissao("LOJA-03", "GERENTE", Decimal("0.010"), Decimal("0.002"), Decimal("0.004")),
    ]
    regra_por_loja = {r.loja_id: r for r in regras}

    # (id, nome fictício, loja, regional, venda, meta, cenário)
    casos = [
        ("F001", "Colaboradora Exemplo Um", "LOJA-01", "REGIAO_A", "180000", "META_2", "correto"),
        ("F002", "Colaborador Exemplo Dois", "LOJA-01", "REGIAO_A", "150000", "META_1", "correto"),
        ("F003", "Colaboradora Exemplo Tres", "LOJA-01", "REGIAO_A", "140000", "META_1", "a_maior"),
        ("F004", "Colaborador Exemplo Quatro", "LOJA-02", "REGIAO_B", "130000", "META_2", "a_maior"),
        ("F005", "Colaboradora Exemplo Cinco", "LOJA-02", "REGIAO_B", "120000", "SEM_META", "a_maior"),
        ("F006", "Colaborador Exemplo Seis", "LOJA-02", "REGIAO_B", "160000", "META_1", "a_menor"),
        ("F007", "Colaboradora Exemplo Sete", "LOJA-01", "REGIAO_A", "170000", "META_2", "premio_duplicado"),
        ("F008", "Colaborador Exemplo Oito", "LOJA-03", "REGIAO_B", "0", "SEM_META", "sem_venda"),
        ("F009", "Colaboradora Exemplo Nove", "LOJA-01", "REGIAO_A", "60000", "SEM_META", "piso"),
        ("F010", "Colaborador Exemplo Dez", "LOJA-02", "REGIAO_B", "55000", "SEM_META", "piso"),
        ("F011", "Colaboradora Exemplo Onze", "LOJA-01", "REGIAO_A", "50000", "SEM_META", "mes_parcial"),
        ("F012", "Colaborador Exemplo Doze", "LOJA-03", "REGIAO_B", "300000", "META_1", "so_dsr"),
    ]

    vendas: list[VendaMes] = []
    pagamentos: list[PagamentoFolha] = []
    pisos = {(MES, "REGIAO_A"): PISO, (MES, "REGIAO_B"): PISO}

    for colab_id, nome, loja, regional, venda_str, meta, cenario in casos:
        venda = VendaMes(MES, loja, colab_id, nome, Decimal(venda_str), meta, regional)
        vendas.append(venda)
        motivos = {"Férias"} if cenario == "mes_parcial" else set()
        esperado = calcular_esperado(
            venda, regra_por_loja[loja], cfg,
            piso_total=PISO, mes_parcial=bool(motivos),
            total_pago=Decimal("1500.00") if cenario == "mes_parcial" else None,
        )
        comissao, premio, dsr = esperado.comissao, esperado.premio, esperado.dsr
        complemento = esperado.complemento_piso

        if cenario == "a_maior":
            comissao = dinheiro(comissao * Decimal("1.18"))  # taxa aplicada maior que a regra
        elif cenario == "a_menor":
            comissao = dinheiro(comissao * Decimal("0.82"))
        elif cenario == "premio_duplicado":
            comissao = dinheiro(comissao + premio)  # bônus dentro da comissão e na rubrica de prêmio
        elif cenario == "sem_venda":
            comissao, premio, dsr, complemento = Decimal("900.00"), Decimal("0"), Decimal("180.00"), Decimal("0")
        elif cenario == "mes_parcial":
            comissao, premio, dsr, complemento = Decimal("1300.00"), Decimal("0"), Decimal("200.00"), Decimal("0")
        elif cenario == "so_dsr":
            dsr = dinheiro(dsr + Decimal("90.00"))

        pagamentos.append(PagamentoFolha(
            mes=MES, colaborador_id=colab_id, nome=nome.upper(),
            comissao=comissao, complemento_comissao=complemento,
            premio=premio, dsr=dsr, motivos_parciais=motivos,
            arquivo_origem="folha_sintetica.pdf",
        ))

    return vendas, pagamentos, regras, cfg, pisos
