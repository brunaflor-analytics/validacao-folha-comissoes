"""Modelos de domínio da validação de folha x comissão esperada."""
from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal


def dinheiro(valor: object) -> Decimal:
    """Converte números/strings simples para Decimal quantizado em centavos."""
    if isinstance(valor, Decimal):
        bruto = valor
    elif valor is None or valor == "":
        bruto = Decimal("0")
    else:
        bruto = Decimal(str(valor).replace(",", "."))
    return bruto.quantize(Decimal("0.01"))


@dataclass(frozen=True)
class RegraComissao:
    """Percentuais aplicáveis a um colaborador ou a um cargo de uma loja."""

    loja_id: str
    cargo: str
    taxa_base: Decimal
    taxa_meta_1: Decimal = Decimal("0")
    taxa_meta_2: Decimal = Decimal("0")
    colaborador_id: str = ""
    nome: str = ""


@dataclass(frozen=True)
class VendaMes:
    mes: str  # YYYY-MM
    loja_id: str
    colaborador_id: str
    nome: str
    venda: Decimal
    meta: str = "SEM_META"  # SEM_META | META_1 | META_2
    regional: str = "REGIAO_A"
    documento_hash: str = ""  # hash opcional p/ casamento; nunca o documento bruto


@dataclass
class PagamentoFolha:
    mes: str
    colaborador_id: str = ""
    nome: str = ""
    comissao: Decimal = Decimal("0")
    complemento_comissao: Decimal = Decimal("0")
    premio: Decimal = Decimal("0")
    dsr: Decimal = Decimal("0")
    motivos_parciais: set[str] = field(default_factory=set)
    documento_hash: str = ""
    arquivo_origem: str = ""

    @property
    def comissao_total(self) -> Decimal:
        return dinheiro(self.comissao + self.complemento_comissao)

    @property
    def total(self) -> Decimal:
        return dinheiro(self.comissao_total + self.premio + self.dsr)


@dataclass(frozen=True)
class Esperado:
    comissao: Decimal
    premio: Decimal
    dsr: Decimal
    complemento_piso: Decimal
    total_sem_piso: Decimal
    total_com_piso: Decimal
    piso_aplicado: Decimal
    dias_uteis: int
    dias_dsr: int


@dataclass
class ResultadoValidacao:
    venda: VendaMes
    pagamento: PagamentoFolha | None
    esperado: Esperado
    status: str
    motivo: str
    diferenca_total: Decimal
    diferenca_base: Decimal

    @property
    def divergente(self) -> bool:
        return self.status.startswith("VERIFICAR")
