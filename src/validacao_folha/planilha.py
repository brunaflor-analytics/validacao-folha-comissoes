"""Entrada/saída em Excel com colunas nomeadas (sem posições fixas ocultas)."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .modelos import RegraComissao, ResultadoValidacao, VendaMes, dinheiro
from .validacao import resumir

_CABECALHO_FILL = PatternFill("solid", fgColor="1F4E78")
_ALERTA_FILL = PatternFill("solid", fgColor="9C0006")
_CABECALHO_FONT = Font(color="FFFFFF", bold=True)


def _linhas_como_dicts(ws) -> list[dict]:
    cabecalhos = [str(c.value).strip() if c.value else "" for c in ws[1]]
    linhas = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        if all(v is None for v in row):
            continue
        linhas.append(dict(zip(cabecalhos, row)))
    return linhas


def carregar_vendas_e_regras(caminho: str | Path) -> tuple[list[VendaMes], list[RegraComissao]]:
    """Lê as abas `vendas` e `regras_comissao` da planilha de entrada."""
    wb = openpyxl.load_workbook(caminho, data_only=True)
    vendas = [
        VendaMes(
            mes=str(l["mes"])[:7],
            loja_id=str(l["loja_id"]).strip(),
            colaborador_id=str(l.get("colaborador_id") or "").strip(),
            nome=str(l.get("nome") or ""),
            venda=dinheiro(l.get("venda") or 0),
            meta=str(l.get("meta") or "SEM_META").upper(),
            regional=str(l.get("regional") or "REGIAO_A"),
        )
        for l in _linhas_como_dicts(wb["vendas"])
    ]
    regras = [
        RegraComissao(
            loja_id=str(l["loja_id"]).strip(),
            cargo=str(l.get("cargo") or "").upper(),
            taxa_base=Decimal(str(l.get("taxa_base") or 0)),
            taxa_meta_1=Decimal(str(l.get("taxa_meta_1") or 0)),
            taxa_meta_2=Decimal(str(l.get("taxa_meta_2") or 0)),
            colaborador_id=str(l.get("colaborador_id") or "").strip(),
            nome=str(l.get("nome") or ""),
        )
        for l in _linhas_como_dicts(wb["regras_comissao"])
    ]
    return vendas, regras


def _formatar_cabecalho(ws, linha: int, colunas: int, fill=_CABECALHO_FILL) -> None:
    for c in range(1, colunas + 1):
        celula = ws.cell(linha, c)
        celula.fill = fill
        celula.font = _CABECALHO_FONT
        celula.alignment = Alignment(horizontal="center")


def _ajustar_larguras(ws, maximo: int = 48) -> None:
    for coluna in ws.columns:
        maior = max((len(str(c.value or "")) for c in coluna), default=10)
        ws.column_dimensions[get_column_letter(coluna[0].column)].width = min(maior + 4, maximo)


def salvar_relatorio(resultados: list[ResultadoValidacao], caminho: str | Path, aviso: str = "") -> Path:
    """Gera o relatório: resumo executivo, divergências e detalhe linha a linha.

    Nenhum documento (CPF) é escrito no relatório; colaboradores são
    identificados por código interno e nome apenas quando já constam da
    planilha de entrada fornecida pelo usuário.
    """
    resumo = resumir(resultados)
    wb = openpyxl.Workbook()

    ws = wb.active
    ws.title = "Resumo"
    if aviso:
        ws.append([aviso])
        ws["A1"].font = Font(bold=True, color="9C0006")
        ws.append([])
    ws.append(["VALIDAÇÃO DE COMISSÕES — FOLHA x ESPERADO"])
    ws.cell(ws.max_row, 1).font = Font(bold=True, size=13, color="1F4E78")
    ws.append([])
    ws.append(["Indicador", "Valor"])
    _formatar_cabecalho(ws, ws.max_row, 2)
    kpis = [
        ("Registros validados (com folha)", resumo["registros_validados"], "#,##0"),
        ("Registros conformes (OK)", resumo["registros_conformes"], "#,##0"),
        ("Taxa de conformidade", resumo["taxa_conformidade"], "0.0%"),
        ("Divergências reais para ação", resumo["divergencias"], "#,##0"),
        ("Impacto pago a maior (R$)", float(resumo["impacto_pago_a_maior"]), "#,##0.00"),
        ("Impacto pago a menor (R$)", float(resumo["impacto_pago_a_menor"]), "#,##0.00"),
        ("Saldo líquido das divergências (R$)", float(resumo["saldo_liquido_divergencias"]), "#,##0.00"),
    ]
    for rotulo, valor, formato in kpis:
        ws.append([rotulo, valor])
        ws.cell(ws.max_row, 1).font = Font(bold=True)
        ws.cell(ws.max_row, 2).number_format = formato

    ws.append([])
    ws.append(["RESUMO POR TIPO DE DIVERGÊNCIA"])
    ws.cell(ws.max_row, 1).font = Font(bold=True, size=12, color="1F4E78")
    ws.append(["Tipo", "Qtd. casos", "Diferença (R$)"])
    _formatar_cabecalho(ws, ws.max_row, 3)
    for tipo, vals in sorted(resumo["por_tipo"].items(), key=lambda kv: abs(kv[1]["diferenca"]), reverse=True):
        ws.append([tipo, vals["qtd"], float(vals["diferenca"])])
        ws.cell(ws.max_row, 3).number_format = "#,##0.00"

    ws.append([])
    ws.append(["RESUMO POR MÊS E REGIONAL"])
    ws.cell(ws.max_row, 1).font = Font(bold=True, size=12, color="1F4E78")
    ws.append(["Mês", "Regional", "Qtd.", "Calculado c/ piso (R$)", "Pago na folha (R$)", "Diferença (R$)"])
    _formatar_cabecalho(ws, ws.max_row, 6)
    for chave, vals in resumo["por_mes_regional"].items():
        mes, regional = chave.split("|", 1)
        ws.append([mes, regional, vals["qtd"], float(vals["calculado"]), float(vals["pago"]),
                   float(vals["pago"] - vals["calculado"])])
        for c in (4, 5, 6):
            ws.cell(ws.max_row, c).number_format = "#,##0.00"
    _ajustar_larguras(ws)

    ws_div = wb.create_sheet("Divergencias")
    cabecalhos = ["Mês", "Regional", "Loja", "Colaborador", "Código", "Meta",
                  "Calculado c/ piso (R$)", "Pago na folha (R$)", "Diferença (R$)", "Motivo"]
    ws_div.append(cabecalhos)
    _formatar_cabecalho(ws_div, 1, len(cabecalhos), fill=_ALERTA_FILL)
    for r in sorted((r for r in resultados if r.divergente),
                    key=lambda r: abs(r.diferenca_total), reverse=True):
        ws_div.append([
            r.venda.mes, r.venda.regional, r.venda.loja_id, r.venda.nome,
            r.venda.colaborador_id, r.venda.meta,
            float(r.esperado.total_com_piso),
            float(r.pagamento.total if r.pagamento else 0),
            float(r.diferenca_total), r.motivo,
        ])
        for c in (7, 8, 9):
            ws_div.cell(ws_div.max_row, c).number_format = "#,##0.00"
    ws_div.freeze_panes = "A2"
    ws_div.auto_filter.ref = f"A1:J{max(1, ws_div.max_row)}"
    _ajustar_larguras(ws_div, 42)

    ws_det = wb.create_sheet("Detalhe")
    cab_det = ["Mês", "Regional", "Loja", "Colaborador", "Código", "Venda (R$)", "Meta",
               "Comissão calc.", "Prêmio calc.", "DSR calc.", "Piso aplicado",
               "Total calc. c/ piso", "Comissão folha", "Prêmio folha", "DSR folha",
               "Total folha", "Diferença total", "Status", "Observação"]
    ws_det.append(cab_det)
    _formatar_cabecalho(ws_det, 1, len(cab_det))
    for r in resultados:
        pag = r.pagamento
        ws_det.append([
            r.venda.mes, r.venda.regional, r.venda.loja_id, r.venda.nome,
            r.venda.colaborador_id, float(r.venda.venda), r.venda.meta,
            float(r.esperado.comissao), float(r.esperado.premio), float(r.esperado.dsr),
            float(r.esperado.piso_aplicado), float(r.esperado.total_com_piso),
            float(pag.comissao_total) if pag else None,
            float(pag.premio) if pag else None,
            float(pag.dsr) if pag else None,
            float(pag.total) if pag else None,
            float(r.diferenca_total), r.status, r.motivo,
        ])
        for c in range(6, 18):
            ws_det.cell(ws_det.max_row, c).number_format = "#,##0.00"
    ws_det.freeze_panes = "A2"
    ws_det.auto_filter.ref = f"A1:S{max(1, ws_det.max_row)}"
    _ajustar_larguras(ws_det, 42)

    destino = Path(caminho)
    destino.parent.mkdir(parents=True, exist_ok=True)
    wb.save(destino)
    return destino
