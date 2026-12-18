"""Leitura dos PDFs de folha e extração segura de arquivos compactados.

Os códigos de rubrica e o layout variam por sistema de folha/contabilidade;
por isso as rubricas vêm da configuração e nenhum identificador de empresa,
loja ou pessoa fica embutido no código. Documentos (CPF/CNPJ) nunca são
persistidos: o CPF vira hash com sal apenas para casamento de registros.
"""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
import tempfile
import zipfile
from decimal import Decimal
from pathlib import Path

from .config import Configuracao
from .modelos import PagamentoFolha, dinheiro
from .texto import hash_documento, normalizar_texto, parse_valor_br

log = logging.getLogger(__name__)

_RE_MES = re.compile(r"M[eê]s\s*:\s*(\d{2})/(\d{4})", re.IGNORECASE)
_RE_CPF = re.compile(r"CPF:\s*([\d.\-]+)")
_RE_COLABORADOR = re.compile(r"^\s*(\d{4,8})\s+(.+?)\s+CBO:\s*[\d-]+", re.IGNORECASE)
_RE_ADM_DEM = re.compile(r"Adm:\s*(\d{2}/\d{2}/\d{4}).*?Dem:\s*(\d{2}/\d{2}/\d{4}|/\s*/)", re.IGNORECASE)
_RE_CARGO_SUFIXO = re.compile(
    r"(?:CONSULTOR|SUPERVISOR|SUBGERENTE|GERENTE|OPERADOR|ESTOQUISTA|"
    r"AUXILIAR|VENDEDOR|CAIXA|APRENDIZ|COORDENADOR|ANALISTA|ASSESSOR|LIDER)\b.*$",
    re.IGNORECASE,
)
_VALOR = r"\d{1,3}(?:\.\d{3})*,\d{2}"
_MOTIVOS = {
    "Férias": re.compile(r"\b(?:F[EÉ]RIAS\s+GOZADAS|DESC\.?\s*DE\s*F[EÉ]RIAS|ABONO\s+PECUNI[AÁ]RIO)\b", re.I),
    "Afastamento": re.compile(r"\b(?:AUX[IÍ]LIO\s+(?:ENFERMIDADE|DOEN[CÇ]A)|SAL[AÁ]RIO\s+MATERNIDADE|AFASTAMENTO|LICEN[CÇ]A)\b", re.I),
    "Rescisão": re.compile(r"\b(?:RESCIS[AÃ]O|F[EÉ]RIAS\s+PROP\.?\s*IND|SALDO\s+RESCI)\b", re.I),
}


def _regex_rubrica(codigos: list[str]) -> re.Pattern | None:
    if not codigos:
        return None
    alternancia = "|".join(re.escape(c.lstrip("0")) for c in codigos)
    return re.compile(rf"\b0*(?:{alternancia})\b[^\d]*?(?:{_VALOR}\s+)?({_VALOR})", re.IGNORECASE)


def extrair_zip_seguro(caminho: Path, destino: Path) -> None:
    """Extrai ZIP bloqueando path traversal (zip-slip)."""
    destino_resolvido = destino.resolve()
    with zipfile.ZipFile(caminho) as zf:
        for membro in zf.infolist():
            alvo = (destino / membro.filename).resolve()
            if destino_resolvido not in alvo.parents and alvo != destino_resolvido:
                raise ValueError(f"Entrada insegura em arquivo compactado: {membro.filename}")
        zf.extractall(destino)


def _extrator_rar() -> str | None:
    for candidato in ("unrar", "7z", "rar"):
        achado = shutil.which(candidato)
        if achado:
            return achado
    return None


def extrair_compactados(pasta_raiz: Path, temp_dir: Path, max_passadas: int = 4) -> None:
    """Extrai .zip/.rar, inclusive compactados dentro de outros."""
    extrator = _extrator_rar()
    ja_extraidos: set[Path] = set()
    for _ in range(max_passadas):
        novos = 0
        for base in (pasta_raiz, temp_dir):
            for caminho in base.rglob("*"):
                if caminho.suffix.lower() not in {".zip", ".rar"} or caminho in ja_extraidos:
                    continue
                ja_extraidos.add(caminho)
                destino = temp_dir / f"{caminho.stem}_{len(ja_extraidos)}"
                destino.mkdir(parents=True, exist_ok=True)
                try:
                    if caminho.suffix.lower() == ".zip":
                        extrair_zip_seguro(caminho, destino)
                    elif extrator:
                        if "7z" in Path(extrator).name.lower():
                            cmd = [extrator, "x", "-y", f"-o{destino}", str(caminho)]
                        else:
                            cmd = [extrator, "x", "-o+", "-y", str(caminho), str(destino) + "/"]
                        subprocess.run(cmd, capture_output=True, text=True, check=True)
                    else:
                        log.warning("Sem extrator RAR disponível; arquivo ignorado: %s", caminho.name)
                        continue
                    novos += 1
                except Exception as exc:  # arquivo corrompido não interrompe a coleta
                    log.warning("Falha ao extrair %s: %s", caminho.name, exc)
        if novos == 0:
            break


def ler_pdf_folha(caminho_pdf: Path, cfg: Configuracao) -> list[PagamentoFolha]:
    """Extrai comissão, complemento, prêmio e DSR por colaborador de um PDF."""
    try:
        import pdfplumber  # dependência opcional, só para PDFs reais
    except ImportError as exc:
        raise RuntimeError("Instale pdfplumber para ler PDFs de folha") from exc

    regexes = {campo: _regex_rubrica(codigos) for campo, codigos in cfg.rubricas.items()}
    registros: dict[tuple[str, str], PagamentoFolha] = {}
    mes_chave: str | None = None
    atual: PagamentoFolha | None = None

    with pdfplumber.open(caminho_pdf) as pdf:
        for pagina in pdf.pages:
            texto = pagina.extract_text(layout=True) or ""
            if not texto.strip():
                continue
            if "FOLHA DE PAGAMENTO" not in texto.upper():
                return []
            if mes_chave is None:
                achado = _RE_MES.search(texto)
                if achado:
                    mes_chave = f"{achado.group(2)}-{achado.group(1)}"

            for linha in texto.splitlines():
                cabecalho = _RE_COLABORADOR.match(linha)
                if cabecalho:
                    cod = cabecalho.group(1).strip()
                    nome = _RE_CARGO_SUFIXO.sub("", normalizar_texto(cabecalho.group(2))).strip()
                    chave = (mes_chave or "SEM_MES", cod)
                    atual = registros.setdefault(
                        chave,
                        PagamentoFolha(mes=mes_chave or "", colaborador_id=cod, nome=nome,
                                       arquivo_origem=caminho_pdf.name),
                    )
                    adm_dem = _RE_ADM_DEM.search(linha)
                    if adm_dem and re.match(r"\d{2}/\d{2}/\d{4}", adm_dem.group(2) or ""):
                        atual.motivos_parciais.add("Rescisão")
                    continue
                if atual is None:
                    continue
                if not atual.documento_hash:
                    cpf = _RE_CPF.search(linha)
                    if cpf:
                        atual.documento_hash = hash_documento(cpf.group(1), cfg.sal_hash_documento)
                for campo, regex in regexes.items():
                    if regex is None:
                        continue
                    achado = regex.search(linha)
                    if achado:
                        valor = dinheiro(Decimal(str(parse_valor_br(achado.group(1)))))
                        if campo == "premio" and atual.premio > 0:
                            atual.premio = dinheiro(atual.premio + valor)
                        else:
                            setattr(atual, campo, valor)
                for motivo, regex in _MOTIVOS.items():
                    if regex.search(linha):
                        atual.motivos_parciais.add(motivo)
    return list(registros.values())


def coletar_folhas(pasta_folhas: str | Path, cfg: Configuracao) -> list[PagamentoFolha]:
    """Varre a pasta (subpastas e compactados) deduplicando mês/colaborador.

    A deduplicação é essencial: o mesmo PDF pode aparecer solto e dentro de
    um compactado, e somar duas vezes inflaria o pago e criaria divergência
    falsa.
    """
    pasta = Path(pasta_folhas)
    if not pasta.exists():
        raise FileNotFoundError(f"Pasta de folhas não encontrada: {pasta}")
    consolidado: dict[tuple[str, str], PagamentoFolha] = {}
    duplicados = 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        extrair_compactados(pasta, tmp_path)
        pdfs = [p for base in (pasta, tmp_path) for p in base.rglob("*.pdf")
                if "resumo" not in p.name.lower()]
        log.info("PDFs de folha encontrados: %d", len(pdfs))
        for pdf_path in sorted(pdfs):
            try:
                registros = ler_pdf_folha(pdf_path, cfg)
            except Exception as exc:
                log.warning("Falha ao ler %s: %s", pdf_path.name, exc)
                continue
            for reg in registros:
                chave = (reg.mes, reg.nome)
                if chave in consolidado:
                    duplicados += 1
                    continue
                consolidado[chave] = reg
    log.info("Colaboradores/meses únicos: %d | duplicados ignorados: %d",
             len(consolidado), duplicados)
    return list(consolidado.values())
