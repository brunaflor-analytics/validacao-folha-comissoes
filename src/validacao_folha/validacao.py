"""Conciliação esperado x pago e classificação das divergências."""
from __future__ import annotations

import logging
from collections import defaultdict
from decimal import Decimal

from .config import Configuracao
from .modelos import PagamentoFolha, RegraComissao, ResultadoValidacao, VendaMes, dinheiro
from .regras import calcular_esperado, detectar_pisos
from .texto import chave_nome_flexivel, nomes_compativeis, normalizar_texto

log = logging.getLogger(__name__)


def _buscar_regra(venda: VendaMes, regras: list[RegraComissao]) -> RegraComissao | None:
    for regra in regras:
        if regra.colaborador_id and regra.colaborador_id == venda.colaborador_id:
            return regra
    nome = normalizar_texto(venda.nome)
    for regra in regras:
        if regra.nome and normalizar_texto(regra.nome) == nome:
            return regra
    for regra in regras:
        if regra.nome and chave_nome_flexivel(normalizar_texto(regra.nome)) == chave_nome_flexivel(nome):
            return regra
    for regra in regras:  # regra genérica do cargo na loja
        if not regra.colaborador_id and not regra.nome and regra.loja_id == venda.loja_id:
            return regra
    return None


def _buscar_pagamento(
    venda: VendaMes, pagamentos: list[PagamentoFolha], usados: set[int]
) -> PagamentoFolha | None:
    candidatos = [(i, p) for i, p in enumerate(pagamentos) if p.mes == venda.mes and i not in usados]
    # 1) identificador do colaborador; 2) hash do documento; 3) nome compatível.
    for i, pag in candidatos:
        if venda.colaborador_id and pag.colaborador_id == venda.colaborador_id:
            usados.add(i)
            return pag
    for i, pag in candidatos:
        if venda.documento_hash and pag.documento_hash == venda.documento_hash:
            usados.add(i)
            return pag
    for i, pag in candidatos:
        if nomes_compativeis(venda.nome, pag.nome):
            usados.add(i)
            return pag
    return None


def validar(
    vendas: list[VendaMes],
    pagamentos: list[PagamentoFolha],
    regras: list[RegraComissao],
    cfg: Configuracao | None = None,
    pisos: dict[tuple[str, str], Decimal] | None = None,
) -> list[ResultadoValidacao]:
    """Valida cada linha de venda contra o pagamento da folha.

    É esta comparação — esperado recalculado linha a linha x total pago —
    que expõe pagamentos sistematicamente a maior: cada divergência positiva
    entra no relatório e a soma delas quantifica o gap do período.
    """
    cfg = cfg or Configuracao()
    if pisos is None:
        regional_por_colab = {(v.mes, v.colaborador_id): v.regional for v in vendas}
        pisos = detectar_pisos(
            [(p.mes, regional_por_colab.get((p.mes, p.colaborador_id), "REGIAO_A"), p) for p in pagamentos]
        )

    usados: set[int] = set()
    resultados: list[ResultadoValidacao] = []
    for venda in vendas:
        regra = _buscar_regra(venda, regras)
        pagamento = _buscar_pagamento(venda, pagamentos, usados)
        motivos = pagamento.motivos_parciais if pagamento else set()
        esperado = calcular_esperado(
            venda,
            regra,
            cfg,
            piso_total=pisos.get((venda.mes, venda.regional), Decimal("0")),
            mes_parcial=bool(motivos),
            total_pago=pagamento.total if pagamento else None,
        )

        if pagamento is None:
            resultados.append(ResultadoValidacao(
                venda, None, esperado, "SEM FOLHA",
                "Sem registro de pagamento correspondente",
                dinheiro(Decimal("0") - esperado.total_com_piso),
                dinheiro(Decimal("0") - (esperado.comissao + esperado.premio)),
            ))
            continue

        base_esperada = esperado.comissao + esperado.premio
        base_paga = pagamento.comissao_total + pagamento.premio
        diferenca_total = dinheiro(pagamento.total - esperado.total_com_piso)
        diferenca_base = dinheiro(
            diferenca_total if esperado.complemento_piso > 0 else base_paga - base_esperada
        )

        if motivos and esperado.piso_aplicado == 0:
            status = f"OK (Mês parcial: {', '.join(sorted(motivos))})"
            motivo = "Piso integral não aplicado em mês parcial"
        elif abs(diferenca_total) <= cfg.tolerancia_total:
            status = "OK (Piso Garantia)" if esperado.complemento_piso > 0 else "OK (Exato)"
            motivo = "Dentro da tolerância" if not esperado.complemento_piso else "Complemento até o piso da categoria"
        elif abs(diferenca_base) <= cfg.tolerancia_base:
            status = "OK (Só dif. DSR)"
            motivo = f"Comissão+prêmio conferem; diferença apenas no DSR ({dinheiro(pagamento.dsr - esperado.dsr)})"
        else:
            status = "VERIFICAR (Divergência Real)"
            if (
                esperado.premio > 0
                and abs(pagamento.comissao_total - (esperado.comissao + esperado.premio)) <= Decimal("2.00")
                and abs(pagamento.premio - esperado.premio) <= Decimal("2.00")
            ):
                motivo = "Prêmio possivelmente duplicado (comissão já inclui o bônus + rubrica de prêmio)"
            elif venda.venda == 0 and pagamento.total > 0:
                motivo = "Sem venda no período, mas houve pagamento na folha"
            elif esperado.complemento_piso > 0 and diferenca_total < -cfg.tolerancia_total:
                motivo = "Pago abaixo do piso da categoria"
            elif diferenca_total > 0:
                motivo = "Pago a maior (regra/comissão)"
            else:
                motivo = "Pago a menor (regra/comissão)"

        resultados.append(ResultadoValidacao(venda, pagamento, esperado, status, motivo, diferenca_total, diferenca_base))

    log.info("Validação concluída: %d linhas, %d divergências",
             len(resultados), sum(1 for r in resultados if r.divergente))
    return resultados


def resumir(resultados: list[ResultadoValidacao]) -> dict:
    """KPIs executivos: conformidade e impacto financeiro das divergências."""
    validados = [r for r in resultados if r.pagamento is not None]
    ok = [r for r in validados if r.status.startswith("OK")]
    divergentes = [r for r in resultados if r.divergente]
    pago_a_maior = sum((r.diferenca_total for r in divergentes if r.diferenca_total > 0), Decimal("0"))
    pago_a_menor = sum((r.diferenca_total for r in divergentes if r.diferenca_total < 0), Decimal("0"))

    por_tipo: dict[str, dict] = defaultdict(lambda: {"qtd": 0, "diferenca": Decimal("0")})
    por_mes_regional: dict[tuple[str, str], dict] = defaultdict(
        lambda: {"qtd": 0, "calculado": Decimal("0"), "pago": Decimal("0")}
    )
    for r in divergentes:
        por_tipo[r.motivo]["qtd"] += 1
        por_tipo[r.motivo]["diferenca"] += r.diferenca_total
    for r in resultados:
        chave = (r.venda.mes, r.venda.regional)
        por_mes_regional[chave]["qtd"] += 1
        por_mes_regional[chave]["calculado"] += r.esperado.total_com_piso
        por_mes_regional[chave]["pago"] += r.pagamento.total if r.pagamento else Decimal("0")

    return {
        "registros_validados": len(validados),
        "registros_conformes": len(ok),
        "taxa_conformidade": round(len(ok) / len(validados), 4) if validados else 0.0,
        "divergencias": len(divergentes),
        "impacto_pago_a_maior": dinheiro(pago_a_maior),
        "impacto_pago_a_menor": dinheiro(pago_a_menor),
        "saldo_liquido_divergencias": dinheiro(pago_a_maior + pago_a_menor),
        "por_tipo": dict(por_tipo),
        "por_mes_regional": {f"{m}|{reg}": v for (m, reg), v in sorted(por_mes_regional.items())},
    }
