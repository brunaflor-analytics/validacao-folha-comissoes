"""Configuração externa (JSON ou variáveis de ambiente), sem dados reais."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from pathlib import Path


@dataclass
class Configuracao:
    pasta_folhas: str = "dados/folhas"
    planilha_entrada: str = "dados/vendas.xlsx"
    planilha_saida: str = "saida/validado.xlsx"
    tolerancia_total: Decimal = Decimal("5.00")
    tolerancia_base: Decimal = Decimal("1.50")
    incluir_feriados_dsr: bool = True
    feriados_fixos: set[tuple[int, int]] = field(default_factory=set)
    feriados_moveis: set[date] = field(default_factory=set)
    # Rubricas da folha são configuração: códigos variam por sistema/contabilidade.
    rubricas: dict[str, list[str]] = field(
        default_factory=lambda: {
            "comissao": ["0770"],
            "complemento_comissao": ["0780"],
            "dsr": ["1220"],
            "premio": ["0022"],
        }
    )
    lojas_por_regional: dict[str, list[str]] = field(default_factory=dict)
    cargos_com_piso: list[str] = field(default_factory=lambda: ["CONSULTOR"])
    sal_hash_documento: str = ""

    @classmethod
    def carregar(cls, caminho: str | Path | None = None) -> "Configuracao":
        dados: dict = {}
        if caminho and Path(caminho).exists():
            dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
        cfg = cls(
            pasta_folhas=os.getenv("FOLHA_PASTA", dados.get("pasta_folhas", cls.pasta_folhas)),
            planilha_entrada=os.getenv("FOLHA_PLANILHA_ENTRADA", dados.get("planilha_entrada", cls.planilha_entrada)),
            planilha_saida=os.getenv("FOLHA_PLANILHA_SAIDA", dados.get("planilha_saida", cls.planilha_saida)),
            tolerancia_total=Decimal(str(dados.get("tolerancia_total", "5.00"))),
            tolerancia_base=Decimal(str(dados.get("tolerancia_base", "1.50"))),
            incluir_feriados_dsr=bool(dados.get("incluir_feriados_dsr", True)),
            feriados_fixos={tuple(x) for x in dados.get("feriados_fixos", [])},
            feriados_moveis={date.fromisoformat(x) for x in dados.get("feriados_moveis", [])},
            rubricas=dados.get("rubricas", cls().rubricas),
            lojas_por_regional=dados.get("lojas_por_regional", {}),
            cargos_com_piso=dados.get("cargos_com_piso", ["CONSULTOR"]),
            sal_hash_documento=os.getenv("FOLHA_SAL_HASH", dados.get("sal_hash_documento", "")),
        )
        return cfg

    def regional_da_loja(self, loja_id: str, padrao: str = "REGIAO_A") -> str:
        for regional, lojas in self.lojas_por_regional.items():
            if str(loja_id) in {str(x) for x in lojas}:
                return regional
        return padrao
