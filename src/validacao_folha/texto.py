"""Normalização de texto e casamento seguro de colaboradores."""
from __future__ import annotations

import difflib
import hashlib
import re
import unicodedata

_PREPOSICOES = {"DE", "DA", "DO", "DOS", "DAS"}


def normalizar_texto(texto: object) -> str:
    if not texto:
        return ""
    decomposto = unicodedata.normalize("NFKD", str(texto))
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem_acento).strip().upper()


def chave_nome_flexivel(nome_normalizado: str) -> str:
    return " ".join(t for t in nome_normalizado.split() if t not in _PREPOSICOES)


def hash_documento(documento: object, sal: str = "") -> str:
    """Hash com sal para casamento sem persistir CPF/documento bruto."""
    digitos = re.sub(r"\D", "", str(documento or ""))
    if len(digitos) != 11:
        return ""
    return hashlib.sha256(f"{sal}:{digitos}".encode()).hexdigest()


def parse_valor_br(texto: str) -> float:
    """Converte '1.894,29' para 1894.29 (uso no parser de PDF)."""
    limpo = (texto or "").strip().replace(".", "").replace(",", ".")
    try:
        return float(limpo)
    except ValueError:
        return 0.0


def nomes_compativeis(alvo: str, candidato: str) -> bool:
    """Casamento conservador: exato, sem preposições, prefixo truncado ou similaridade alta."""
    alvo_n, cand_n = normalizar_texto(alvo), normalizar_texto(candidato)
    if not alvo_n or not cand_n:
        return False
    if alvo_n == cand_n or chave_nome_flexivel(alvo_n) == chave_nome_flexivel(cand_n):
        return True
    if len(cand_n) >= 18 and (alvo_n.startswith(cand_n) or cand_n.startswith(alvo_n)):
        return True
    alvo_f, cand_f = chave_nome_flexivel(alvo_n), chave_nome_flexivel(cand_n)
    tokens_a, tokens_c = alvo_f.split(), cand_f.split()
    if not tokens_a or not tokens_c:
        return False
    if difflib.SequenceMatcher(None, tokens_a[0], tokens_c[0]).ratio() < 0.85:
        return False
    mesmo_segundo = len(tokens_a) > 1 and len(tokens_c) > 1 and tokens_a[1] == tokens_c[1]
    limiar = 0.72 if mesmo_segundo else 0.85
    return difflib.SequenceMatcher(None, alvo_f, cand_f).ratio() >= limiar
