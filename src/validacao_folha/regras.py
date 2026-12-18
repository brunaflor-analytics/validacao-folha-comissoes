"""Regras de cálculo: comissão, prêmio por meta, DSR e piso de categoria."""
from __future__ import annotations

from collections import Counter, defaultdict
from decimal import Decimal

from .calendario import dias_dsr_periodo_26_a_25
from .config import Configuracao
from .modelos import Esperado, PagamentoFolha, RegraComissao, VendaMes, dinheiro


def calcular_esperado(
    venda: VendaMes,
    regra: RegraComissao | None,
    cfg: Configuracao,
    piso_total: Decimal = Decimal("0"),
    mes_parcial: bool = False,
    total_pago: Decimal | None = None,
) -> Esperado:
    """Calcula o esperado preservando as regras originais.

    - Comissão = venda x taxa base.
    - Prêmio = venda x taxa da meta atingida (meta 1/meta 2); sem meta, zero.
    - DSR apenas sobre a comissão (não sobre o prêmio), período 26->25.
    - Piso total fechado (já inclui DSR) para cargos elegíveis; em mês
      parcial com pagamento abaixo do piso integral, o piso não é forçado,
      para não gerar falsa divergência.
    """
    dias_uteis, dias_dsr = dias_dsr_periodo_26_a_25(
        venda.mes, cfg.feriados_fixos, cfg.feriados_moveis, cfg.incluir_feriados_dsr
    )
    if regra is None:
        zero = Decimal("0.00")
        return Esperado(zero, zero, zero, zero, zero, zero, zero, dias_uteis, dias_dsr)

    comissao = dinheiro(venda.venda * regra.taxa_base)
    meta = (venda.meta or "SEM_META").upper()
    if meta == "META_1":
        premio = dinheiro(venda.venda * regra.taxa_meta_1)
    elif meta == "META_2":
        premio = dinheiro(venda.venda * regra.taxa_meta_2)
    else:
        premio = Decimal("0.00")
    dsr = dinheiro((comissao / dias_uteis) * dias_dsr)
    total_sem_piso = dinheiro(comissao + premio + dsr)

    elegivel = regra.cargo.upper() in {c.upper() for c in cfg.cargos_com_piso}
    piso = dinheiro(piso_total) if elegivel else Decimal("0.00")
    if mes_parcial and piso > 0 and total_pago is not None and total_pago < piso - Decimal("2.00"):
        piso = Decimal("0.00")

    complemento = dinheiro(piso - total_sem_piso) if piso > 0 and comissao > 0 and total_sem_piso < piso else Decimal("0.00")
    total_com_piso = dinheiro(max(total_sem_piso, piso)) if piso > 0 and comissao > 0 else total_sem_piso
    return Esperado(comissao, premio, dsr, complemento, total_sem_piso, total_com_piso, piso, dias_uteis, dias_dsr)


def detectar_pisos(
    pagamentos: list[tuple[str, str, PagamentoFolha]],
    minimo_ocorrencias: int = 2,
) -> dict[tuple[str, str], Decimal]:
    """Detecta o piso total por (mês, regional) pelo valor pago repetido.

    Preserva a ideia original: quando vários colaboradores recebem exatamente
    o mesmo total fechado (comissão + complemento + prêmio + DSR), esse valor
    repetido é o piso da categoria naquele mês/regional. A faixa de valores
    considerada é ampla e configurável pelo chamador via filtro prévio.
    """
    contagem: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for mes, regional, pag in pagamentos:
        if pag.comissao_total > 0:
            contagem[(mes, regional)][pag.total] += 1
    pisos: dict[tuple[str, str], Decimal] = {}
    for chave, freq in contagem.items():
        repetidos = {valor: qtd for valor, qtd in freq.items() if qtd >= minimo_ocorrencias}
        if repetidos:
            # Mais frequente; em empate, o menor (conservador).
            pisos[chave] = max(repetidos.items(), key=lambda kv: (kv[1], -kv[0]))[0]
    return pisos
