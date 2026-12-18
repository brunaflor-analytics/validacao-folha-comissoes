"""Cálculo de dias úteis e DSR no período de fechamento 26 -> 25."""
from __future__ import annotations

from datetime import date, timedelta


def dias_dsr_periodo_26_a_25(
    mes_chave: str | None,
    feriados_fixos: set[tuple[int, int]] | None = None,
    feriados_moveis: set[date] | None = None,
    incluir_feriados: bool = True,
) -> tuple[int, int]:
    """Retorna (dias úteis seg-sáb, dias de DSR domingos/feriados).

    Período: dia 26 do mês anterior até dia 25 do mês de referência.
    Feriados são configuração externa — nenhum calendário regional fica
    embutido no código público.
    """
    if not mes_chave or "-" not in mes_chave:
        return 25, 5
    ano, mes = map(int, mes_chave.split("-"))
    inicio = date(ano - 1, 12, 26) if mes == 1 else date(ano, mes - 1, 26)
    fim = date(ano, mes, 25)
    fixos = feriados_fixos or set()
    moveis = feriados_moveis or set()

    uteis = dsr = 0
    atual = inicio
    while atual <= fim:
        eh_dsr = atual.weekday() == 6 or (
            incluir_feriados and ((atual.month, atual.day) in fixos or atual in moveis)
        )
        if eh_dsr:
            dsr += 1
        else:
            uteis += 1
        atual += timedelta(days=1)
    return max(uteis, 1), dsr
