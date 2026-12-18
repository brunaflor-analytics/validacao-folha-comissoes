"""Testes das regras principais, somente com dados fictícios."""
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from validacao_folha.calendario import dias_dsr_periodo_26_a_25
from validacao_folha.config import Configuracao
from validacao_folha.folha_pdf import extrair_zip_seguro
from validacao_folha.modelos import PagamentoFolha, RegraComissao, VendaMes
from validacao_folha.regras import calcular_esperado, detectar_pisos
from validacao_folha.texto import hash_documento, nomes_compativeis, parse_valor_br
from validacao_folha.validacao import resumir, validar

CFG = Configuracao(feriados_fixos={(1, 1)}, cargos_com_piso=["CONSULTOR"])
REGRA = RegraComissao("LOJA-01", "CONSULTOR", Decimal("0.02"), Decimal("0.004"), Decimal("0.008"))


def venda(valor="100000", meta="META_1", colab="F001"):
    return VendaMes("2026-02", "LOJA-01", colab, "Pessoa Exemplo", Decimal(valor), meta, "REGIAO_A")


class TestCalendario(unittest.TestCase):
    def test_periodo_26_a_25(self):
        uteis, dsr = dias_dsr_periodo_26_a_25("2026-02", feriados_fixos=set())
        # 26/jan a 25/fev de 2026: 31 dias, 4 domingos.
        self.assertEqual((uteis, dsr), (27, 4))

    def test_feriado_conta_como_dsr(self):
        uteis, dsr = dias_dsr_periodo_26_a_25("2026-01", feriados_fixos={(1, 1)})
        self.assertEqual(uteis + dsr, 31)
        self.assertGreaterEqual(dsr, 5)


class TestCalculo(unittest.TestCase):
    def test_comissao_premio_e_dsr_so_sobre_comissao(self):
        esp = calcular_esperado(venda(), REGRA, CFG)
        self.assertEqual(esp.comissao, Decimal("2000.00"))
        self.assertEqual(esp.premio, Decimal("400.00"))
        self.assertEqual(esp.dsr, Decimal("296.30"))  # 2000/27*4, sem prêmio na base

    def test_sem_meta_sem_premio(self):
        esp = calcular_esperado(venda(meta="SEM_META"), REGRA, CFG)
        self.assertEqual(esp.premio, Decimal("0.00"))

    def test_piso_total_fechado(self):
        esp = calcular_esperado(venda("50000", "SEM_META"), REGRA, CFG, piso_total=Decimal("2400"))
        self.assertEqual(esp.total_com_piso, Decimal("2400.00"))
        self.assertGreater(esp.complemento_piso, 0)

    def test_mes_parcial_nao_forca_piso(self):
        esp = calcular_esperado(venda("50000", "SEM_META"), REGRA, CFG,
                                piso_total=Decimal("2400"), mes_parcial=True,
                                total_pago=Decimal("1500"))
        self.assertEqual(esp.piso_aplicado, Decimal("0.00"))


class TestValidacao(unittest.TestCase):
    def _validar(self, pagamento, v=None, pisos=None):
        return validar([v or venda()], [pagamento], [REGRA], CFG, pisos=pisos or {})[0]

    def _pagamento_exato(self, v=None):
        esp = calcular_esperado(v or venda(), REGRA, CFG)
        return PagamentoFolha("2026-02", "F001", "PESSOA EXEMPLO",
                              comissao=esp.comissao, premio=esp.premio, dsr=esp.dsr)

    def test_correto(self):
        self.assertTrue(self._validar(self._pagamento_exato()).status.startswith("OK"))

    def test_pago_a_maior(self):
        pag = self._pagamento_exato()
        pag.comissao += Decimal("300")
        r = self._validar(pag)
        self.assertTrue(r.divergente)
        self.assertIn("a maior", r.motivo)
        self.assertEqual(r.diferenca_total, Decimal("300.00"))

    def test_pago_a_menor(self):
        pag = self._pagamento_exato()
        pag.comissao -= Decimal("300")
        r = self._validar(pag)
        self.assertTrue(r.divergente)
        self.assertIn("a menor", r.motivo)

    def test_premio_duplicado(self):
        pag = self._pagamento_exato()
        pag.comissao += pag.premio
        r = self._validar(pag)
        self.assertIn("duplicado", r.motivo)

    def test_sem_venda_com_pagamento(self):
        v = venda("0", "SEM_META")
        pag = PagamentoFolha("2026-02", "F001", "PESSOA EXEMPLO", comissao=Decimal("900"))
        r = self._validar(pag, v)
        self.assertIn("Sem venda", r.motivo)

    def test_sem_folha(self):
        r = validar([venda()], [], [REGRA], CFG, pisos={})[0]
        self.assertEqual(r.status, "SEM FOLHA")

    def test_resumo_soma_gap(self):
        pag = self._pagamento_exato()
        pag.comissao += Decimal("300")
        resumo = resumir([self._validar(pag)])
        self.assertEqual(resumo["impacto_pago_a_maior"], Decimal("300.00"))
        self.assertEqual(resumo["divergencias"], 1)


class TestPisoDetectado(unittest.TestCase):
    def test_valor_repetido_vira_piso(self):
        pagamentos = [
            ("2026-02", "REGIAO_A", PagamentoFolha("2026-02", comissao=Decimal("2000"), dsr=Decimal("400"))),
            ("2026-02", "REGIAO_A", PagamentoFolha("2026-02", comissao=Decimal("1900"),
                                                   complemento_comissao=Decimal("100"), dsr=Decimal("400"))),
            ("2026-02", "REGIAO_A", PagamentoFolha("2026-02", comissao=Decimal("5000"))),
        ]
        self.assertEqual(detectar_pisos(pagamentos)[("2026-02", "REGIAO_A")], Decimal("2400.00"))


class TestTextoESeguranca(unittest.TestCase):
    def test_parse_valor_br(self):
        self.assertEqual(parse_valor_br("1.894,29"), 1894.29)

    def test_nome_sem_preposicao(self):
        self.assertTrue(nomes_compativeis("Ana de Exemplo", "ANA EXEMPLO"))

    def test_hash_documento_nao_expoe_numero(self):
        h = hash_documento("00000000000", sal="teste")
        self.assertEqual(len(h), 64)
        self.assertNotIn("000", h[:8].replace("0", "x"))  # hash, não o documento

    def test_zip_slip_bloqueado(self):
        with tempfile.TemporaryDirectory() as tmp:
            caminho = Path(tmp) / "malicioso.zip"
            with zipfile.ZipFile(caminho, "w") as zf:
                zf.writestr("../fora.txt", "x")
            with self.assertRaises(ValueError):
                extrair_zip_seguro(caminho, Path(tmp) / "destino")


if __name__ == "__main__":
    unittest.main()
