"""
KRISA MCP Microservice (:8003, CPU-Only).

Exposes 11 compact restricted semantic tools over FastMCP (streamable-http at /mcp),
including 1-shot generate_krisa_from_attachment for grounded Express Mode,
plus GET /health and GET /api/v1/krisa/files/{filename} for downloading exported artifacts.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx
from docx import Document as _DocxDocument
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastmcp import FastMCP

from linter import check_source_grounding, filter_ungrounded_text, lint_krisa_document, strip_meta_source_lines
from template_store import OFFICIAL_KRISA_META, KrisaTemplateStore
from xml_cloner import (
    _strip_caption_prefix,
    add_styled_heading,
    add_styled_paragraph,
    auto_heal_document,
    clear_section_ai_paragraphs,
    clone_and_fill_table as _xml_clone_table,
    clone_and_insert_figure as _xml_clone_figure,
    extract_available_sections,
    find_existing_section_heading,
    strip_prototype_blocks,
    verify_docx_xml_integrity,
)

SERVICE_VERSION = "1.0.0"

store = KrisaTemplateStore()
_session_lock = threading.Lock()
_word_com_lock = threading.Lock()


def _wait_for_session(doc_id: str = "latest", timeout_s: float = 1.5, poll_s: float = 0.05) -> None:
    """Wait briefly if a content tool arrives milliseconds before init_krisa_doc finishes in a parallel batch."""
    if store.latest_doc_id is not None:
        return
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if store.latest_doc_id is not None:
            return
        time.sleep(poll_s)


def _public_base_url() -> str:
    return os.environ.get("PUBLIC_KRISA_BASE_URL", "http://localhost:8003").strip().rstrip("/")


def _rsi_service_url() -> str:
    return os.environ.get("RSI_SERVICE_URL", "http://127.0.0.1:8002").strip().rstrip("/")


def _ollama_base_url() -> str:
    return os.environ.get("KRISA_OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")


def _ollama_model_name() -> str:
    return os.environ.get("KRISA_OLLAMA_MODEL", "qwen3:4b-instruct-2507-q4_K_M").strip()


def _salvage_truncated_krisa_json(s: str) -> Dict[str, Any]:
    """Recover metadata and all complete section objects if Ollama hit token limit mid-JSON."""
    out: Dict[str, Any] = {}
    for key in ("doc_title", "project_name", "agency_name", "version"):
        m = re.search(rf'"{key}"\s*:\s*"((?:[^"\\]|\\.)*)"', s)
        if m:
            try:
                out[key] = json.loads(f'"{m.group(1)}"')
            except Exception:
                out[key] = m.group(1)

    sec_pos = s.find('"sections"')
    if sec_pos != -1:
        arr_start = s.find("[", sec_pos)
        if arr_start != -1:
            sections: List[Dict[str, Any]] = []
            depth = 0
            in_str = False
            esc = False
            obj_start = -1
            for idx in range(arr_start + 1, len(s)):
                ch = s[idx]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                    continue
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    if depth == 0:
                        obj_start = idx
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0 and obj_start != -1:
                        chunk = s[obj_start : idx + 1]
                        try:
                            parsed_sec = json.loads(chunk)
                            if isinstance(parsed_sec, dict) and parsed_sec.get("target_section"):
                                sections.append(parsed_sec)
                        except Exception:
                            pass
                        obj_start = -1
            if sections:
                out["sections"] = sections
    return out


def _parse_json_loose(raw_text: str) -> Dict[str, Any]:
    """Parse JSON from Ollama response, stripping fences and salvaging complete sections if truncated."""
    s = str(raw_text or "").strip()
    if s.startswith("```"):
        s = re.sub(r"^```(?:json)?\s*", "", s, flags=re.IGNORECASE)
        s = re.sub(r"\s*```$", "", s)
    try:
        obj = json.loads(s)
        return obj if isinstance(obj, dict) else {}
    except Exception:
        m = re.search(r"\{.*\}", s, flags=re.DOTALL)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else {}
            except Exception:
                pass
        return _salvage_truncated_krisa_json(s)


_ADMIN_EXCLUDED_SECTIONS = frozenset(
    {
        "semakan dan pengesahan dokumen",
        "kawalan dokumen",
        "pindaan dokumen",
        "kandungan",
        "senarai gambarajah",
        "senarai jadual",
        "lampiran",
        "penerimaan sistem",
    }
)

_FRONTMATTER_DEPRIORITIZED_SECTIONS = frozenset(
    {
        "definisi dan akronim",
        "akronim",
        "definisi",
        "sumber rujukan",
        "glosari",
    }
)

_TEMPLATE_CONTEXT_KEYWORDS: Dict[str, tuple[str, ...]] = {
    "D01": ("pelan pembangunan", "skop projek", "peruntukan", "daftar risiko", "walkthrough", "rm "),
    "D02": ("brs", "objektif bisnes", "pemegang taruh", "pelupusan", "keperluan bisnes"),
    "D03": ("srs", "use case", "erd", "kamus data", "bukan fungsian", "function points", "99.5"),
    "D04": ("sds", "arkitektur", "tiga lapisan", "1gov*net", "angular", "fastapi", "spring boot"),
    "D05": ("pelan migrasi", "migrasi data", "e-aset", "oracle 11g", "postgresql"),
    "D06": ("spesifikasi migrasi", "pemetaan jadual", "kod rujukan", "ddsa", "peraturan bisnes"),
    "D07": ("pelan integrasi", "mygdx", "rest api", "hrmis", "igfmas"),
    "D08": ("spesifikasi integrasi", "url servis", "request", "response", "pemetaan medan", "mygdx", "hrmis", "igfmas"),
    "D09": ("pangkalan data", "postgresql", "db_myaset", "ts_myaset", "stored procedure", "rbac", "dba_admin"),
    "D10": ("kod sumber", "indentation", "80 aksara", "inline comments", "class header", "method header", "precondition"),
    "D11": ("laporan ujian sistem", "250 kes ujian", "245 lulus", "ujian semula"),
    "D12": ("pelan induk pengujian", "severity", "blocker", "jira", "laporan insiden"),
    "D13": ("pelan uat", "ujian penerimaan", "dua minggu", "pengguna akhir"),
    "D14": ("laporan uat", "susut nilai", "isu major", "ujian penerimaan", "pat"),
    "D15": ("laporan migrasi", "150,000", "149,850", "99.9", "150 rekod"),
    "D16": ("penamatan ujian", "fat", "tiada lagi isu", "mengesyorkan penamatan"),
    "D17": ("manual pengguna", "log masuk", "single sign-on", "err-403", "err-500", "helpdesk", "faizal", "03-8888"),
    "D18": ("serahan sistem", "penjimatan", "30 peratus", "kos penyelenggaraan", "audit aset negara", "perakuan penerimaan"),
}


_PRIORITY_CORE_SECTIONS_BY_TEMPLATE: Dict[str, tuple[str, ...]] = {
    "D17": (
        "log masuk sistem",
        "proses pengoperasian sistem",
        "pengendalian ralat",
        "bantuan helpdesk",
        "maklumat untuk dihubungi",
        "fungsi utama sistem",
        "tujuan dan skop",
    ),
    "D18": (
        "penjimatan",
        "faedah",
        "pencapaian dan serahan",
        "tujuan",
        "overview projek",
        "skop pembangunan sistem",
        "serahan",
    ),
}


def prioritize_sections_for_extraction(
    available_sections: List[str],
    template_code: str = "",
    source_text: str = "",
) -> List[str]:
    """
    Filter out administrative/auto-managed headings and order core body sections FIRST,
    boosting source-relevant / high-priority core sections so small LLMs (qwen3:4b) never
    exhaust their 5-8 section budget on generic overview headings before reaching key sections
    like D18 PENJIMATAN/FAEDAH or D17 Log Masuk Sistem/PENGENDALIAN RALAT.
    """
    core: List[str] = []
    keterangan: List[str] = []
    frontmatter: List[str] = []
    seen: set[str] = set()
    for sec in available_sections:
        clean = str(sec or "").strip()
        if not clean:
            continue
        low = clean.lower()
        if low in seen or low in _ADMIN_EXCLUDED_SECTIONS:
            continue
        seen.add(low)
        if low in _FRONTMATTER_DEPRIORITIZED_SECTIONS:
            frontmatter.append(clean)
        elif low == "keterangan dokumen":
            keterangan.append(clean)
        else:
            core.append(clean)

    code = str(template_code or "").strip().upper()
    prio_list = _PRIORITY_CORE_SECTIONS_BY_TEMPLATE.get(code, ())
    if prio_list and core:
        prio_rank = {name: idx for idx, name in enumerate(prio_list)}
        boosted = sorted(
            [s for s in core if s.lower() in prio_rank],
            key=lambda s: prio_rank[s.lower()],
        )
        rest = [s for s in core if s.lower() not in prio_rank]
        core = boosted + rest
    elif source_text and core:
        src_low = source_text.lower()
        boosted = []
        rest = []
        for s in core:
            toks = [t for t in re.findall(r"[a-z0-9]+", s.lower()) if len(t) >= 4 and t not in ("projek", "sistem", "dokumen", "pengenalan")]
            if toks and any(t in src_low for t in toks):
                boosted.append(s)
            else:
                rest.append(s)
        core = boosted + rest

    return core + keterangan + frontmatter


def select_relevant_source_for_template(
    source_text: str,
    template_code: str,
    max_prompt_chars: int = 5200,
) -> str:
    """
    Template-aware context selector preventing tail-end truncation (e.g. D17/D18):
      - If len(source_text) <= max_prompt_chars, returns full stripped text untouched.
      - Otherwise ALWAYS preserves opening header/meeting context (~900 chars) + ALL lines
        explicitly mentioning template_code (e.g. 'D17', 'D18') or its document keywords,
        then fills remaining budget with surrounding context lines in original order.
    """
    text = str(source_text or "").strip()
    if len(text) <= max_prompt_chars:
        return text

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return text[:max_prompt_chars]

    code = str(template_code or "").strip().upper()
    code_re = re.compile(rf"\b{re.escape(code)}\b", re.IGNORECASE) if code else None
    keywords = _TEMPLATE_CONTEXT_KEYWORDS.get(code, ())

    selected_indices: set[int] = set()
    total_chars = 0

    def _try_add(idx: int, force: bool = False) -> bool:
        nonlocal total_chars
        if idx < 0 or idx >= len(lines) or idx in selected_indices:
            return False
        add_len = len(lines[idx]) + (1 if selected_indices else 0)
        if not force and total_chars + add_len > max_prompt_chars:
            return False
        selected_indices.add(idx)
        total_chars += add_len
        return True

    # 1. Always preserve opening meeting/header context (first ~900 chars, at least 2 lines)
    header_chars = 0
    for i, ln in enumerate(lines):
        if i < 2 or header_chars + len(ln) <= 900:
            if _try_add(i):
                header_chars += len(ln) + 1
        else:
            break

    # 2. Always preserve ALL lines explicitly mentioning template_code or its keywords
    matched_indices: List[int] = []
    for i, ln in enumerate(lines):
        low = ln.lower()
        hit = bool(code_re and code_re.search(ln)) or any(kw in low for kw in keywords)
        if hit:
            matched_indices.append(i)
            _try_add(i, force=(total_chars + len(ln) <= max_prompt_chars + 400))

    # 3. Add immediate neighbors of matched lines for continuity
    for idx in matched_indices:
        for nb in (idx - 1, idx + 1):
            _try_add(nb)

    # 4. Fill remaining budget with other lines in document order
    for i in range(len(lines)):
        if total_chars >= max_prompt_chars:
            break
        _try_add(i)

    ordered = [lines[i] for i in sorted(selected_indices)]
    joined = "\n".join(ordered)
    if len(joined) > max_prompt_chars:
        # Trim only from non-matched middle lines if force-added lines slightly exceeded budget
        matched_set = set(matched_indices)
        kept_indices = sorted(selected_indices)
        for idx in reversed(kept_indices):
            if len("\n".join(lines[i] for i in kept_indices)) <= max_prompt_chars:
                break
            if idx >= 2 and idx not in matched_set:
                kept_indices.remove(idx)
        joined = "\n".join(lines[i] for i in kept_indices)
    return joined


def _call_ollama_krisa_extract(
    template_code: str,
    template_label: str,
    available_sections: List[str],
    source_text: str,
) -> Dict[str, Any]:
    """
    Call local Ollama directly with a clean 6144-token context (zero MCP schema overhead)
    to extract strictly source-grounded KRISA metadata and 5-8 core body sections as JSON.
    """
    focused_source = select_relevant_source_for_template(
        source_text,
        template_code=template_code,
        max_prompt_chars=5200,
    )
    ordered_sections = prioritize_sections_for_extraction(
        available_sections,
        template_code=template_code,
        source_text=focused_source,
    )
    sec_list = ", ".join(ordered_sections[:24])
    system_prompt = (
        "Anda ialah pakar dokumentasi rasmi KRISA (JDN Malaysia) menggunakan Bahasa Melayu DBP rasmi sahaja.\n"
        "PERATURAN KETAT:\n"
        "1. Guna HANYA fakta eksplisit daripada SUMBER. Salin tepat jumlah RM, nama sistem, modul, agensi, personel, risiko, mitigasi, nombor telefon, kod ralat, peratusan, dan tempoh.\n"
        "2. JANGAN reka jumlah RM baharu, bilangan orang/ahli, peratusan, tempoh bulan, atau teknologi tiada dalam SUMBER.\n"
        f"3. Isi SEKSYEN TERAS (CORE BODY) bagi {template_code} DAHULU (sasaran 5-8 seksyen teras daripada awal senarai SEKSYEN SAH dengan fakta eksplisit SUMBER). JANGAN bazirkan slot pada 'Definisi dan Akronim', 'Akronim', 'Definisi', atau 'Sumber Rujukan' selagi mana-mana seksyen teras yang relevan belum diisi. Pilih sub-seksyen spesifik berbanding tajuk induk HURUF BESAR (cth. 'Peranan dan Tanggungjawab', 'Peruntukan Kos', 'Jadual Perancangan'). Padat: 1 perenggan ringkas + maksimum 4 butiran/baris jadual per seksyen.\n"
        "4. JANGAN tulis nota meta seperti 'tidak disebut dalam SUMBER' atau 'berdasarkan transkrip' — abaikan sahaja maklumat yang tiada.\n"
        "5. Guna istilah DBP rasmi (perisian, pembangunan, pengurusan, automatik, dianggarkan, sederhana, komponen, penyelenggaraan, pemulangan, arkitektur, kod, kaedah, komen, ketepatan, bahagian, hubungan, pengendalian, menilai, bukan fungsian, lengkap, selari, keterukan).\n"
        "6. Akronim rasmi (guna huraian tepat jika dihuraikan): DDSA=Data Dictionary Sektor Awam, HRMIS=Human Resource Management Information System, iGFMAS=Integrated Government Financial and Management Accounting System, MyGDX=Malaysian Government Central Data Exchange, UAT=User Acceptance Testing, PAT=Provisional Acceptance Testing, FAT=Final Acceptance Testing.\n"
        "7. Balas JSON padat sahaja:\n"
        '{"doc_title":"...","project_name":"...","agency_name":"Bahagian..., Kementerian...","version":"1.0",'
        '"sections":[{"target_section":"<nama dari senarai>","paragraphs":["..."],"bullets":["..."],'
        '"table":{"caption":"...","headers":["..."],"rows":[["..."]]}}]}'
    )
    user_prompt = (
        f"TEMPLAT: {template_code} ({template_label})\n"
        f"SEKSYEN SAH (TERAS DAHULU): {sec_list}\n\n"
        f"SUMBER:\n{focused_source}\n\n"
        f"Jana JSON padat untuk {template_code} berpandukan SUMBER sahaja. Ikuti susunan awal SEKSYEN SAH (maksimum 4 butiran per seksyen)."
    )
    payload = {
        "model": _ollama_model_name(),
        "stream": False,
        "format": "json",
        "think": False,
        "options": {
            "num_ctx": 6144,
            "temperature": 0.1,
            "num_predict": 1800,
        },
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    resp = httpx.post(
        f"{_ollama_base_url()}/api/chat",
        json=payload,
        timeout=120.0,
    )
    resp.raise_for_status()
    data = resp.json()
    content = (data.get("message") or {}).get("content") or ""
    return _parse_json_loose(content)


ALLOWED_ATTACHMENT_EXTS = frozenset({".vtt", ".txt", ".json", ".docx", ".pdf"})
_VTT_TIMESTAMP_RE = re.compile(
    r"^\s*\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}\s*-->\s*\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}.*$"
)
_VTT_VOICE_TAG_RE = re.compile(r"<v(?:\.[^>\s]+)*\s+([^>]+)>", re.IGNORECASE)
_VTT_TAG_RE = re.compile(r"</?(?:v|c|b|i|u|lang|ruby|rt)(?:\.[^>\s]+)*(?:\s+[^>]*)?>|<\d{1,2}:\d{2}(?::\d{2})?[.,]\d{3}>", re.IGNORECASE)


def _librechat_uploads_dir() -> str:
    env_dir = os.environ.get("LIBRECHAT_UPLOADS_DIR", "").strip()
    if env_dir:
        return env_dir
    return os.path.join(os.path.expanduser("~"), "LibreChat", "uploads")


def _is_within_root(candidate_path: str, root_real: str) -> bool:
    """Strictly verify candidate_path resolves inside root_real (blocks ../ and symlink escapes)."""
    try:
        cand_real = os.path.normcase(os.path.realpath(candidate_path))
        base_real = os.path.normcase(os.path.realpath(root_real))
        return os.path.commonpath([base_real, cand_real]) == base_real
    except (ValueError, OSError):
        return False


def _clean_attachment_name(raw_filename: str) -> str:
    """Strip LibreChat '<uuid>__' prefix if present."""
    if "__" in raw_filename:
        _, right = raw_filename.split("__", 1)
        if right.strip():
            return right.strip()
    return raw_filename


def _strip_vtt_noise(raw_text: str) -> str:
    """Strip WebVTT headers, cue indices, timestamps, and markup tags for compact LLM context."""
    text = raw_text.lstrip("\ufeff")
    lines = text.splitlines()
    out: List[str] = []
    in_header = True
    skip_block = False

    for line in lines:
        s = line.strip()
        if not s:
            if in_header:
                in_header = False
            skip_block = False
            continue
        if skip_block:
            continue
        if in_header:
            upper = s.upper()
            if upper.startswith("WEBVTT") or ":" in s and not _VTT_TIMESTAMP_RE.match(s):
                # Skip WEBVTT, Kind:, Language:, X-TIMESTAMP-MAP:, etc.
                continue
            in_header = False
        if s.upper().startswith(("NOTE", "STYLE", "REGION")) and (len(s) <= 6 or s[4:5].isspace() or s[5:6].isspace()):
            skip_block = True
            continue
        if _VTT_TIMESTAMP_RE.match(s):
            continue
        if s.isdigit():
            continue

        # Convert <v Speaker> to "Speaker: " and strip remaining VTT tags
        cleaned = _VTT_VOICE_TAG_RE.sub(lambda m: f"{m.group(1).strip()}: ", s)
        cleaned = _VTT_TAG_RE.sub("", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned and (not out or out[-1] != cleaned):
            out.append(cleaned)

    return "\n".join(out)


def _extract_attachment_text(file_path: str, ext: str) -> tuple[Optional[str], Optional[str]]:
    """Return (extracted_text, error_message) for supported attachment extensions."""
    if ext == ".vtt":
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            return _strip_vtt_noise(f.read()), None

    if ext == ".txt":
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            raw = f.read().lstrip("\ufeff")
        cleaned = re.sub(r"\n{3,}", "\n\n", raw.replace("\r\n", "\n")).strip()
        return cleaned, None

    if ext == ".json":
        with open(file_path, "r", encoding="utf-8", errors="replace") as f:
            raw = f.read().lstrip("\ufeff")
        try:
            parsed = json.loads(raw)
            return json.dumps(parsed, ensure_ascii=False, separators=(",", ":")), None
        except Exception:
            return raw.strip(), None

    if ext == ".docx":
        from docx import Document as DocxDocument

        doc = DocxDocument(file_path)
        parts: List[str] = []
        for p in doc.paragraphs:
            t = p.text.strip()
            if t:
                parts.append(t)
        for tbl in doc.tables:
            for row in tbl.rows:
                cells: List[str] = []
                for c in row.cells:
                    ct = re.sub(r"\s+", " ", c.text).strip()
                    if ct and (not cells or cells[-1] != ct):
                        cells.append(ct)
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts), None

    if ext == ".pdf":
        # Try PyMuPDF -> pypdf -> PyPDF2 -> pdftotext CLI
        try:
            import fitz  # type: ignore

            with fitz.open(file_path) as pdf_doc:
                pages = [page.get_text("text").strip() for page in pdf_doc]
            return "\n\n".join(p for p in pages if p), None
        except ImportError:
            pass
        for mod_name in ("pypdf", "PyPDF2"):
            try:
                mod = __import__(mod_name)
                reader = mod.PdfReader(file_path)
                pages = [(p.extract_text() or "").strip() for p in reader.pages]
                return "\n\n".join(p for p in pages if p), None
            except ImportError:
                continue
        pdftotext = shutil.which("pdftotext")
        if pdftotext:
            res = subprocess.run(
                [pdftotext, file_path, "-"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=30,
            )
            if res.returncode == 0:
                return res.stdout.strip(), None
        return None, "PDF extraction unavailable: install pymupdf or pypdf in krisa-mcp-service."

    return None, f"Unsupported attachment extension: {ext}"


def _convert_docx_to_pdf_soffice(docx_path: Path, out_dir: Path) -> Optional[Path]:
    """Optional LibreOffice headless PDF export if soffice is installed."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None
    try:
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(docx_path)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
        )
        pdf_path = out_dir / f"{docx_path.stem}.pdf"
        return pdf_path if pdf_path.is_file() and pdf_path.stat().st_size > 0 else None
    except Exception:
        return None


def _convert_docx_to_pdf_word_com(docx_path: Path, out_dir: Path) -> Optional[Path]:
    """Windows Microsoft Word COM PDF export fallback (used when LibreOffice is absent)."""
    if os.name != "nt":
        return None
    pdf_path = (out_dir / f"{docx_path.stem}.pdf").resolve()
    with _word_com_lock:
        pythoncom = None
        word = None
        doc = None
        try:
            import pythoncom as _pythoncom  # type: ignore
            import win32com.client  # type: ignore

            pythoncom = _pythoncom
            pythoncom.CoInitialize()
            word = win32com.client.DispatchEx("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            doc = word.Documents.Open(str(docx_path.resolve()), ReadOnly=True)
            doc.SaveAs(str(pdf_path), FileFormat=17)  # 17 = wdFormatPDF
            return pdf_path if pdf_path.is_file() and pdf_path.stat().st_size > 0 else None
        except Exception:
            return None
        finally:
            try:
                if doc is not None:
                    doc.Close(False)
            except Exception:
                pass
            try:
                if word is not None:
                    word.Quit()
            except Exception:
                pass
            try:
                if pythoncom is not None:
                    pythoncom.CoUninitialize()
            except Exception:
                pass


def _convert_docx_to_pdf_hybrid(docx_path: Path, out_dir: Path) -> Optional[Path]:
    """Best-effort DOCX->PDF conversion (LibreOffice headless -> Windows Word COM)."""
    if os.environ.get("KRISA_SKIP_PDF_EXPORT") == "1":
        return None
    pdf_path = _convert_docx_to_pdf_soffice(docx_path, out_dir)
    if pdf_path is not None:
        return pdf_path
    return _convert_docx_to_pdf_word_com(docx_path, out_dir)


# ---------------------------------------------------------------------------
# 9 Compact Restricted KRISA MCP Tools (optimized for qwen3:4b)
# ---------------------------------------------------------------------------


def read_recent_attachment(file_name: str = "recent", max_chars: int = 4000) -> Dict[str, Any]:
    """Read latest uploaded attachment (.vtt/.txt/.json/.docx/.pdf). Strips VTT timestamps."""
    raw_query = str(file_name or "recent").strip()
    is_recent = raw_query == "" or raw_query.lower() in ("recent", "latest", "auto")

    # Strict path-traversal / absolute-path guard on user/LLM-supplied file_name
    if not is_recent:
        if (
            ".." in raw_query
            or "/" in raw_query
            or "\\" in raw_query
            or ":" in raw_query
            or "\x00" in raw_query
            or os.path.isabs(raw_query)
        ):
            return {
                "ok": False,
                "error": "Invalid file_name: path traversal, separators, and absolute paths are blocked.",
            }

    uploads_dir = _librechat_uploads_dir()
    root_real = os.path.realpath(uploads_dir)
    if not os.path.isdir(root_real):
        return {
            "ok": False,
            "error": "Uploads directory not found.",
        }

    try:
        char_limit = max(200, min(int(max_chars), 12000))
    except (TypeError, ValueError):
        char_limit = 4000

    # Walk bounded depth (max 4 levels), never following symlinks, enforcing strict realpath boundary
    candidates: List[tuple[float, str, str, str, str]] = []
    root_depth = root_real.rstrip(os.sep).count(os.sep)
    for cur_root, dirs, files in os.walk(root_real, followlinks=False):
        depth = cur_root.rstrip(os.sep).count(os.sep) - root_depth
        if depth >= 4:
            dirs[:] = []
        else:
            dirs[:] = [
                d for d in dirs
                if not d.startswith(".") and _is_within_root(os.path.join(cur_root, d), root_real)
            ]
        for fname in files:
            if fname.startswith("."):
                continue
            ext = os.path.splitext(fname)[1].lower()
            if ext not in ALLOWED_ATTACHMENT_EXTS:
                continue
            full_path = os.path.join(cur_root, fname)
            if not _is_within_root(full_path, root_real):
                continue
            real_file = os.path.realpath(full_path)
            if not os.path.isfile(real_file):
                continue
            try:
                mtime = os.path.getmtime(real_file)
            except OSError:
                continue
            clean_name = _clean_attachment_name(fname)
            candidates.append((mtime, real_file, fname, clean_name, ext))

    if not candidates:
        return {
            "ok": False,
            "error": "No supported attachment (.vtt, .txt, .json, .docx, .pdf) found in uploads.",
        }

    candidates.sort(key=lambda item: item[0], reverse=True)

    selected = None
    if is_recent:
        selected = candidates[0]
    else:
        q = raw_query.lower()
        for cand in candidates:
            if cand[3].lower() == q or cand[2].lower() == q:
                selected = cand
                break
        if selected is None:
            for cand in candidates:
                if q in cand[3].lower() or q in cand[2].lower():
                    selected = cand
                    break

    if selected is None:
        return {
            "ok": False,
            "error": f"Attachment '{raw_query}' not found.",
            "available_files": [c[3] for c in candidates[:8]],
        }

    _, real_file, _raw_fname, clean_name, ext = selected
    if not _is_within_root(real_file, root_real):
        return {
            "ok": False,
            "error": "Blocked: resolved path escapes uploads directory.",
        }

    try:
        text, err = _extract_attachment_text(real_file, ext)
    except Exception as exc:
        return {
            "ok": False,
            "file_name": clean_name,
            "error": f"Failed to read attachment: {exc}",
        }

    if err is not None or text is None:
        return {
            "ok": False,
            "file_name": clean_name,
            "error": err or "Empty attachment.",
        }

    truncated = len(text) > char_limit
    if truncated:
        text = text[:char_limit]

    # Store full extracted source text for deterministic grounding checks
    with _session_lock:
        store.latest_source_text = text
        if store.latest_doc_id:
            try:
                active_sess = store.get_session(store.latest_doc_id)
                active_sess.source_text = text
            except Exception:
                pass

    return {
        "ok": True,
        "file_name": clean_name,
        "extension": ext,
        "char_count": len(text),
        "truncated": truncated,
        "content": text,
    }


def _record_grounding_warnings(session, submitted_text: str) -> List[str]:
    """Run deterministic source grounding check if session has attached source_text."""
    if not session.source_text or not submitted_text:
        return []
    found = check_source_grounding(submitted_text, session.source_text)
    if not found:
        return []
    existing = set(session.grounding_warnings)
    for w in found:
        if w not in existing:
            session.grounding_warnings.append(w)
            existing.add(w)
    return found


def list_krisa_templates() -> Dict[str, Any]:
    """List KRISA templates (D01-D18)."""
    return {
        "templates": store.list_templates(),
    }


def init_krisa_doc(
    template_code: str,
    doc_title: str,
    project_name: str = "",
    version: str = "1.0",
    agency_name: str = "2en Apps Sdn Bhd",
    doc_date: str = "",
) -> Dict[str, Any]:
    """Init KRISA doc & cover (leave doc_date empty for today). Returns doc_id + available_sections."""
    with _session_lock:
        session = store.init_session(
            template_code=template_code,
            doc_title=doc_title,
            project_name=project_name,
            version=version,
            agency_name=agency_name,
            doc_date=doc_date,
        )
    return {
        "doc_id": session.doc_id,
        "resolved_doc_id": session.doc_id,
        "template_code": session.template_code,
        "doc_date": session.doc_date,
        "available_sections": session.available_sections,
    }


def add_heading(
    doc_id: str = "latest",
    level: int = 1,
    text: str = "",
    target_section: str = "",
) -> Dict[str, Any]:
    """Add KRISA heading (level 1-3, no manual numbering) or focus existing section."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        if session.is_official and str(text or "").strip():
            existing_sec = find_existing_section_heading(session.working_path, text)
            if existing_sec:
                session.last_target_section = existing_sec
                return {
                    "status": "focused_existing_section",
                    "target_section": existing_sec,
                    "doc_id": session.doc_id,
                    "resolved_doc_id": session.doc_id,
                }
        eff_section = str(target_section or "").strip() or session.last_target_section
        res = add_styled_heading(
            session.working_path,
            level=level,
            text=text,
            target_section=eff_section,
        )
        if str(target_section or "").strip():
            session.last_target_section = str(target_section).strip()
    return {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **res}


def add_paragraph(
    doc_id: str = "latest",
    text: str = "",
    style_role: str = "body",
    target_section: str = "",
) -> Dict[str, Any]:
    """Add paragraph (body/bullet/note) under target_section."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        eff_section = str(target_section or "").strip() or session.last_target_section
        res = add_styled_paragraph(
            session.working_path,
            text=text,
            style_role=style_role,
            target_section=eff_section,
        )
        matched = str(res.get("matched_section") or eff_section or "").strip()
        if matched:
            session.filled_sections.add(matched)
        if str(target_section or "").strip():
            session.last_target_section = str(target_section).strip()
        gw = _record_grounding_warnings(session, text)
    out = {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **res}
    if gw:
        out["grounding_warnings"] = gw[:6]
        out["grounding_hint"] = "Fix ungrounded numbers/headcounts using ONLY exact values from the attachment."
    return out


def fill_krisa_sections(
    doc_id: str = "latest",
    sections: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Batch-fill sections in ONE call: [{"target_section","text","bullets","table":{"caption","headers","rows"}}]. Source facts only."""
    _wait_for_session(doc_id)
    items = sections if isinstance(sections, list) else []
    if not items:
        return {
            "ok": False,
            "error": "Parameter 'sections' mesti senarai tidak kosong bagi objek seksyen.",
        }

    with _session_lock:
        session = store.get_session(doc_id)
        paragraphs_added = 0
        tables_added = 0
        sections_processed = 0
        auto_fixes: List[Dict[str, str]] = []
        batch_texts: List[str] = []

        for raw_item in items:
            if not isinstance(raw_item, dict):
                continue
            target_sec = str(
                raw_item.get("target_section")
                or raw_item.get("section")
                or raw_item.get("heading")
                or raw_item.get("title")
                or ""
            ).strip()
            eff_section = target_sec or session.last_target_section
            default_role = str(raw_item.get("style_role") or "body").strip().lower()
            if default_role not in ("body", "bullet", "note"):
                default_role = "body"

            # Collect paragraphs from `paragraphs`, `text`, `content`, or `body`
            para_entries: List[tuple[str, str]] = []
            raw_paras = raw_item.get("paragraphs")
            if isinstance(raw_paras, str) and raw_paras.strip():
                para_entries.append((raw_paras.strip(), default_role))
            elif isinstance(raw_paras, list):
                for p in raw_paras:
                    if isinstance(p, dict):
                        pt = str(p.get("text") or p.get("content") or "").strip()
                        pr = str(p.get("style_role") or default_role).strip().lower()
                        if pt:
                            para_entries.append((pt, pr if pr in ("body", "bullet", "note") else "body"))
                    elif isinstance(p, str) and p.strip():
                        para_entries.append((p.strip(), default_role))

            for key in ("text", "content", "body"):
                val = raw_item.get(key)
                if isinstance(val, str) and val.strip():
                    para_entries.append((val.strip(), default_role))
                elif isinstance(val, list):
                    for s in val:
                        if isinstance(s, str) and s.strip():
                            para_entries.append((s.strip(), default_role))

            raw_bullets = raw_item.get("bullets")
            if isinstance(raw_bullets, list):
                for b in raw_bullets:
                    if isinstance(b, str) and b.strip():
                        para_entries.append((b.strip(), "bullet"))

            raw_notes = raw_item.get("notes") or raw_item.get("note")
            if isinstance(raw_notes, str) and raw_notes.strip():
                para_entries.append((raw_notes.strip(), "note"))
            elif isinstance(raw_notes, list):
                for n in raw_notes:
                    if isinstance(n, str) and n.strip():
                        para_entries.append((n.strip(), "note"))

            # Optional table or tables list
            tbl_entries: List[Dict[str, Any]] = []
            if isinstance(raw_item.get("table"), dict):
                tbl_entries.append(raw_item["table"])
            if isinstance(raw_item.get("tables"), list):
                tbl_entries.extend(t for t in raw_item["tables"] if isinstance(t, dict))

            if not para_entries and not tbl_entries:
                continue

            # Replace previously inserted AI paragraphs in this section to prevent retry repetition loops
            if eff_section and para_entries:
                clear_section_ai_paragraphs(session.working_path, eff_section)

            item_matched = ""
            for p_text, p_role in para_entries:
                batch_texts.append(p_text)
                p_res = add_styled_paragraph(
                    session.working_path,
                    text=p_text,
                    style_role=p_role,
                    target_section=eff_section,
                )
                paragraphs_added += 1
                if p_res.get("auto_fixes"):
                    auto_fixes.extend(p_res["auto_fixes"])
                if p_res.get("matched_section"):
                    item_matched = str(p_res["matched_section"]).strip()

            for tbl_spec in tbl_entries:
                headers = tbl_spec.get("headers") or []
                rows = tbl_spec.get("rows") or []
                if not headers and not rows:
                    continue
                caption = str(tbl_spec.get("caption") or target_sec or "Maklumat").strip()
                batch_texts.append(caption)
                for r in rows:
                    if isinstance(r, list):
                        batch_texts.append(" ".join(str(c) for c in r))
                session.table_count += 1
                t_res = _xml_clone_table(
                    session.working_path,
                    caption=caption,
                    headers=[str(h) for h in headers],
                    rows=[[str(c) for c in r] for r in rows if isinstance(r, list)],
                    table_number=session.table_count,
                    target_section=eff_section,
                )
                tables_added += 1
                if t_res.get("auto_fixes"):
                    auto_fixes.extend(t_res["auto_fixes"])
                if t_res.get("matched_section"):
                    item_matched = str(t_res["matched_section"]).strip()

            final_sec = item_matched or eff_section
            if final_sec:
                session.filled_sections.add(final_sec)
                session.last_target_section = final_sec
            sections_processed += 1

        filled_list = sorted(session.filled_sections)
        filled_low = {s.lower() for s in session.filled_sections}
        remaining = [s for s in session.available_sections if s.lower() not in filled_low]
        batch_gw = _record_grounding_warnings(session, "\n".join(batch_texts))

    out_batch: Dict[str, Any] = {
        "ok": True,
        "doc_id": session.doc_id,
        "resolved_doc_id": session.doc_id,
        "sections_processed": sections_processed,
        "paragraphs_added": paragraphs_added,
        "tables_added": tables_added,
        "filled_sections": filled_list,
        "remaining_sections": remaining[:12],
        "auto_fixes_count": len(auto_fixes),
    }
    if batch_gw:
        out_batch["grounding_warnings"] = batch_gw[:8]
        out_batch["grounding_hint"] = "Fix ungrounded numbers/headcounts using ONLY exact values from the attachment."
    return out_batch


def clone_and_fill_table(
    doc_id: str = "latest",
    caption: str = "",
    headers: Optional[List[str]] = None,
    rows: Optional[List[List[str]]] = None,
    target_section: str = "",
) -> Dict[str, Any]:
    """Insert KRISA table with Jadual caption under target_section."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        raw_target = str(target_section or "").strip()
        if not raw_target and session.is_official and str(caption or "").strip():
            clean_cap = _strip_caption_prefix(caption, kind="table")
            cap_matched = find_existing_section_heading(session.working_path, clean_cap)
            if cap_matched:
                raw_target = cap_matched
        eff_section = raw_target or session.last_target_section
        session.table_count += 1
        res = _xml_clone_table(
            session.working_path,
            caption=caption,
            headers=headers or [],
            rows=rows or [],
            table_number=session.table_count,
            target_section=eff_section,
        )
        matched_tbl = str(res.get("matched_section") or eff_section or "").strip()
        if matched_tbl:
            session.filled_sections.add(matched_tbl)
        if raw_target:
            session.last_target_section = raw_target
        tbl_blob = "\n".join([caption] + [" ".join(str(c) for c in r) for r in (rows or [])])
        tbl_gw = _record_grounding_warnings(session, tbl_blob)
    out_tbl = {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **res}
    if tbl_gw:
        out_tbl["grounding_warnings"] = tbl_gw[:6]
        out_tbl["grounding_hint"] = "Fix ungrounded numbers/headcounts using ONLY exact values from the attachment."
    return out_tbl


def clone_and_insert_figure(
    doc_id: str = "latest",
    caption: str = "",
    image_path: str = "",
    description: str = "",
    target_section: str = "",
) -> Dict[str, Any]:
    """Insert KRISA figure with Rajah caption under target_section."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        raw_target = str(target_section or "").strip()
        if not raw_target and session.is_official and str(caption or "").strip():
            clean_cap = _strip_caption_prefix(caption, kind="figure")
            cap_matched = find_existing_section_heading(session.working_path, clean_cap)
            if cap_matched:
                raw_target = cap_matched
        eff_section = raw_target or session.last_target_section
        session.figure_count += 1
        res = _xml_clone_figure(
            session.working_path,
            caption=caption,
            figure_number=session.figure_count,
            image_path=image_path,
            description=description,
            target_section=eff_section,
        )
        matched_fig = str(res.get("matched_section") or eff_section or "").strip()
        if matched_fig:
            session.filled_sections.add(matched_fig)
        if raw_target:
            session.last_target_section = raw_target
    return {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **res}


def validate_krisa_doc(doc_id: str = "latest") -> Dict[str, Any]:
    """Validate KRISA compliance (styles, captions, headings, DBP)."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        result = lint_krisa_document(
            session.working_path,
            rsi_service_url=_rsi_service_url(),
            baseline_body_count=session.baseline_body_count,
        )
        gw_list = list(session.grounding_warnings[:10])
    out_val = {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **result}
    if gw_list:
        out_val["grounding_warnings"] = gw_list
    return out_val


def _min_required_sections(session) -> int:
    """Resolve minimum distinct sections required before exporting an official KRISA template."""
    if not session.is_official or len(session.available_sections) < 4:
        return 0
    raw = os.environ.get("KRISA_MIN_SECTIONS", "3").strip()
    try:
        val = int(raw)
    except ValueError:
        val = 3
    if val <= 0:
        return 0
    return min(val, len(session.available_sections))


def export_krisa_doc(
    doc_id: str = "latest",
    export_pdf: bool = False,
    auto_fix: bool = True,
) -> Dict[str, Any]:
    """Auto-heal, validate, and export KRISA .docx. Output markdown_response verbatim."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        required_min = _min_required_sections(session)
        min_sections_warning: Optional[str] = None
        if required_min > 0 and len(session.filled_sections) < required_min:
            filled_low = {s.lower() for s in session.filled_sections}
            missing = [s for s in session.available_sections if s.lower() not in filled_low]
            if session.export_block_count == 0:
                session.export_block_count += 1
                return {
                    "exported": False,
                    "blocked": True,
                    "reason": "INSUFFICIENT_SECTIONS_FILLED",
                    "doc_id": session.doc_id,
                    "resolved_doc_id": session.doc_id,
                    "filled_count": len(session.filled_sections),
                    "required_min": required_min,
                    "filled_sections": sorted(session.filled_sections),
                    "missing_sections": missing[:10],
                    "message": (
                        f"Only {len(session.filled_sections)}/{required_min} sections filled. "
                        f"Call fill_krisa_sections once for missing sections, then call export_krisa_doc."
                    ),
                }
            min_sections_warning = (
                f"Exported after retry with {len(session.filled_sections)}/{required_min} sections filled."
            )
        heal_info: Dict[str, Any] = {"pruned_empty_headings": [], "dbp_fixes": []}
        if auto_fix:
            heal_info = auto_heal_document(
                session.working_path,
                baseline_body_count=session.baseline_body_count,
            )
        lint_result = lint_krisa_document(
            session.working_path,
            rsi_service_url=_rsi_service_url(),
            baseline_body_count=session.baseline_body_count,
        )
        if not lint_result["passed"]:
            return {
                "exported": False,
                "blocked": True,
                "doc_id": session.doc_id,
                "resolved_doc_id": session.doc_id,
                "message": "Eksport disekat kerana dokumen gagal semakan pematuhan KRISA.",
                "auto_healed": heal_info,
                "lint_summary": lint_result,
            }

        export_docx = store.make_export_path(session, ext=".docx")
        strip_prototype_blocks(session.working_path, output_path=export_docx)
        integrity_errors = verify_docx_xml_integrity(
            export_docx,
            is_official=session.is_official,
            auto_repair=True,
        )
        if integrity_errors:
            return {
                "exported": False,
                "blocked": True,
                "doc_id": session.doc_id,
                "resolved_doc_id": session.doc_id,
                "message": "Eksport disekat kerana semakan integriti OOXML gagal.",
                "integrity_errors": integrity_errors,
                "auto_healed": heal_info,
                "lint_summary": lint_result,
            }

        base = _public_base_url()
        docx_url = f"{base}/api/v1/krisa/files/{export_docx.name}"
        pdf_filename: Optional[str] = None
        pdf_url: Optional[str] = None

        if export_pdf:
            pdf_path = _convert_docx_to_pdf_hybrid(export_docx, store.exports_dir)
            if pdf_path is not None:
                pdf_filename = pdf_path.name
                pdf_url = f"{base}/api/v1/krisa/files/{pdf_path.name}"

        clean_title = (session.doc_title or f"DOKUMEN KRISA {session.template_code}").strip().upper()
        proj_label = session.project_name or session.doc_title
        summary_text = (
            f"Dokumen rasmi KRISA ({session.template_code}) bagi {proj_label} "
            f"(Versi {session.version}, {session.agency_name}) telah dijana mengikut piawaian JDN "
            f"dan lulus semakan pematuhan struktur serta istilah Bahasa Melayu DBP."
        )

        md_lines = [f"**{clean_title}**", "", summary_text, ""]
        if pdf_url:
            md_lines.append(f"- **[Muat Turun PDF Rasmi KRISA]({pdf_url})**")
        md_lines.append(f"- **[Muat Turun Dokumen Word (.docx)]({docx_url})**")
        markdown_response = "\n".join(md_lines)

        payload: Dict[str, Any] = {
            "exported": True,
            "blocked": False,
            "doc_id": session.doc_id,
            "resolved_doc_id": session.doc_id,
            "title": clean_title,
            "summary": summary_text,
            "filename": export_docx.name,
            "download_url": docx_url,
            "docx_filename": export_docx.name,
            "docx_download_url": docx_url,
            "pdf_filename": pdf_filename,
            "pdf_download_url": pdf_url,
            "markdown_response": markdown_response,
            "auto_healed": heal_info,
            "lint_summary": lint_result,
        }
        if min_sections_warning:
            payload["min_sections_warning"] = min_sections_warning
        if session.grounding_warnings:
            payload["grounding_warnings"] = list(session.grounding_warnings[:10])

    return payload


def _find_exact_available_section(available_sections: List[str], *candidates: str) -> Optional[str]:
    low_map = {s.lower(): s for s in available_sections}
    for cand in candidates:
        hit = low_map.get(cand.lower())
        if hit:
            return hit
    return None


def _remap_parent_section_items(
    target_sec: str,
    clean_paras: List[tuple[str, str]],
    clean_tables: List[Dict[str, Any]],
    available_sections: List[str],
    filled_sections: set[str],
) -> List[tuple[str, List[tuple[str, str]], List[Dict[str, Any]]]]:
    """
    Prefer specific sub-section headings over broad ALL-CAPS parent headings when available.
    """
    low_target = target_sec.strip().lower()
    filled_low = {s.lower() for s in filled_sections}

    # 1. PROSES PENGURUSAN -> Peranan dan Tanggungjawab (or Struktur Organisasi Pasukan) for team/role content
    if low_target == "proses pengurusan":
        combined = " ".join(
            [p for p, _ in clean_paras]
            + [t.get("caption", "") + " " + " ".join(t.get("headers") or []) for t in clean_tables]
        ).lower()
        if any(kw in combined for kw in ("peranan", "ahli", "struktur pasukan", "tanggungjawab")):
            sub = _find_exact_available_section(
                available_sections,
                "Peranan dan Tanggungjawab",
                "Struktur Organisasi Pasukan",
            )
            if sub:
                return [(sub, clean_paras, clean_tables)]

    # 2. PAKEJ KERJA, JADUAL DAN PERUNTUKAN -> Peruntukan Kos & Jadual Perancangan
    if low_target == "pakej kerja, jadual dan peruntukan":
        kos_sec = _find_exact_available_section(available_sections, "Peruntukan Kos")
        jadual_sec = _find_exact_available_section(available_sections, "Jadual Perancangan")
        if kos_sec or jadual_sec:
            kos_paras: List[tuple[str, str]] = []
            jadual_paras: List[tuple[str, str]] = []
            other_paras: List[tuple[str, str]] = []
            for p_text, p_role in clean_paras:
                pl = p_text.lower()
                is_budget = bool(re.search(r"\brm\s*\d|peruntukan|kos\b", pl))
                is_timeline = bool(re.search(r"\bbulan\b|\bjadual\b|\btempoh\b|\bfasa\b", pl))
                if is_budget and not is_timeline and kos_sec and kos_sec.lower() not in filled_low:
                    kos_paras.append((p_text, p_role))
                elif is_timeline and not is_budget and jadual_sec and jadual_sec.lower() not in filled_low:
                    jadual_paras.append((p_text, p_role))
                elif is_budget and is_timeline:
                    if kos_sec and kos_sec.lower() not in filled_low:
                        kos_paras.append((p_text, p_role))
                    if jadual_sec and jadual_sec.lower() not in filled_low:
                        jadual_paras.append((p_text, p_role))
                else:
                    other_paras.append((p_text, p_role))

            routed: List[tuple[str, List[tuple[str, str]], List[Dict[str, Any]]]] = []
            if kos_paras and kos_sec:
                routed.append((kos_sec, kos_paras, []))
            if jadual_paras and jadual_sec:
                routed.append((jadual_sec, jadual_paras, []))
            if other_paras or clean_tables:
                routed.append((target_sec, other_paras, clean_tables))
            if routed:
                return routed

    return [(target_sec, clean_paras, clean_tables)]


def generate_krisa_from_attachment(
    template_code: str,
    file_name: str = "recent",
    max_chars: int = 12000,
) -> Dict[str, Any]:
    """1-shot Express KRISA builder: reads attachment, extracts grounded sections via local Ollama JSON, filters hallucinations, exports .docx. Output markdown_response verbatim."""
    att = read_recent_attachment(file_name=file_name, max_chars=max_chars)
    if not att.get("ok"):
        return {
            "exported": False,
            "blocked": True,
            "error": att.get("error", "Attachment not found."),
            "available_files": att.get("available_files", []),
        }

    source_text = str(att.get("content") or "").strip()
    source_file = str(att.get("file_name") or file_name)
    if not source_text:
        return {"exported": False, "blocked": True, "error": "Attached file has no extractable text."}

    try:
        master_path, norm_code, _is_official = store.get_master_template_path(template_code)
    except ValueError as exc:
        return {"exported": False, "blocked": True, "error": str(exc)}

    template_label = OFFICIAL_KRISA_META.get(norm_code, (norm_code, ""))[0]
    available_sections = extract_available_sections(_DocxDocument(str(master_path)))

    try:
        extracted = _call_ollama_krisa_extract(
            template_code=norm_code,
            template_label=template_label,
            available_sections=available_sections,
            source_text=source_text,
        )
    except Exception as exc:
        return {
            "exported": False,
            "blocked": True,
            "error": f"Gagal mengekstrak kandungan KRISA daripada Ollama: {exc}",
        }

    doc_title = str(extracted.get("doc_title") or template_label).strip() or template_label
    project_name = str(extracted.get("project_name") or "").strip()
    agency_name = str(extracted.get("agency_name") or "2en Apps Sdn Bhd").strip() or "2en Apps Sdn Bhd"
    version = str(extracted.get("version") or "1.0").strip() or "1.0"

    with _session_lock:
        store.latest_source_text = source_text
        session = store.init_session(
            template_code=norm_code,
            doc_title=doc_title,
            project_name=project_name,
            version=version,
            agency_name=agency_name,
            doc_date="",
        )
        session.source_text = source_text

        raw_sections = extracted.get("sections") if isinstance(extracted.get("sections"), list) else []
        dropped_claims: List[str] = []
        paragraphs_added = 0
        tables_added = 0

        for sec in raw_sections:
            if not isinstance(sec, dict):
                continue
            target_sec = str(
                sec.get("target_section") or sec.get("section") or sec.get("heading") or ""
            ).strip()
            if not target_sec:
                continue

            # Strip meta-source leaks + hard deterministic grounding filter on paragraphs & bullets
            clean_paras: List[tuple[str, str]] = []
            raw_ps = sec.get("paragraphs")
            if isinstance(raw_ps, str) and raw_ps.strip():
                raw_ps = [raw_ps]
            if isinstance(raw_ps, list):
                for p in raw_ps:
                    if isinstance(p, str) and p.strip():
                        no_meta = strip_meta_source_lines(p.strip())
                        if not no_meta:
                            continue
                        kept, dropped = filter_ungrounded_text(no_meta, source_text)
                        dropped_claims.extend(dropped)
                        if kept:
                            clean_paras.append((kept, "body"))

            if isinstance(sec.get("text"), str) and sec["text"].strip():
                no_meta = strip_meta_source_lines(sec["text"].strip())
                if no_meta:
                    kept, dropped = filter_ungrounded_text(no_meta, source_text)
                    dropped_claims.extend(dropped)
                    if kept:
                        clean_paras.append((kept, "body"))

            raw_bs = sec.get("bullets")
            if isinstance(raw_bs, list):
                for b in raw_bs:
                    if isinstance(b, str) and b.strip():
                        no_meta = strip_meta_source_lines(b.strip())
                        if not no_meta:
                            continue
                        kept, dropped = filter_ungrounded_text(no_meta, source_text)
                        dropped_claims.extend(dropped)
                        if kept:
                            clean_paras.append((kept, "bullet"))

            # Strip meta-source leaks + hard deterministic grounding filter on optional table rows
            clean_tables: List[Dict[str, Any]] = []
            raw_tbl = sec.get("table")
            if isinstance(raw_tbl, dict):
                headers = [str(h).strip() for h in (raw_tbl.get("headers") or []) if str(h).strip()]
                raw_rows = raw_tbl.get("rows") or []
                kept_rows: List[List[str]] = []
                for row in raw_rows:
                    if not isinstance(row, list):
                        continue
                    str_row = [strip_meta_source_lines(str(c).strip()) for c in row]
                    if not any(str_row):
                        continue
                    row_violations = check_source_grounding(" ".join(str_row), source_text)
                    if row_violations:
                        dropped_claims.extend(row_violations)
                    else:
                        kept_rows.append(str_row)
                if headers and kept_rows:
                    clean_tables.append(
                        {
                            "caption": str(raw_tbl.get("caption") or target_sec).strip(),
                            "headers": headers,
                            "rows": kept_rows,
                        }
                    )

            if not clean_paras and not clean_tables:
                continue

            routed_batches = _remap_parent_section_items(
                target_sec=target_sec,
                clean_paras=clean_paras,
                clean_tables=clean_tables,
                available_sections=session.available_sections,
                filled_sections=session.filled_sections,
            )

            for eff_target, batch_paras, batch_tables in routed_batches:
                if batch_paras:
                    clear_section_ai_paragraphs(session.working_path, eff_target)
                matched_sec = ""
                for p_text, p_role in batch_paras:
                    p_res = add_styled_paragraph(
                        session.working_path,
                        text=p_text,
                        style_role=p_role,
                        target_section=eff_target,
                    )
                    paragraphs_added += 1
                    if p_res.get("matched_section"):
                        matched_sec = str(p_res["matched_section"]).strip()

                for tbl_spec in batch_tables:
                    session.table_count += 1
                    t_res = _xml_clone_table(
                        session.working_path,
                        caption=tbl_spec["caption"],
                        headers=tbl_spec["headers"],
                        rows=tbl_spec["rows"],
                        table_number=session.table_count,
                        target_section=eff_target,
                    )
                    tables_added += 1
                    if t_res.get("matched_section"):
                        matched_sec = str(t_res["matched_section"]).strip()

                final_sec = matched_sec or eff_target
                session.filled_sections.add(final_sec)
                session.last_target_section = final_sec

        # Graceful fallback if all extracted sections were empty/filtered
        if paragraphs_added == 0 and tables_added == 0 and session.available_sections:
            fallback_sec = session.available_sections[0]
            add_styled_paragraph(
                session.working_path,
                text=source_text[:600],
                style_role="body",
                target_section=fallback_sec,
            )
            session.filled_sections.add(fallback_sec)

        # Allow 1-shot Express Mode to export cleanly without triggering the multi-turn retry block
        session.export_block_count = 1
        doc_id = session.doc_id

    exp = export_krisa_doc(doc_id=doc_id, export_pdf=False, auto_fix=True)
    exp["source_file"] = source_file
    exp["filled_sections"] = sorted(session.filled_sections)
    exp["paragraphs_added"] = paragraphs_added
    exp["tables_added"] = tables_added
    if dropped_claims:
        exp["dropped_ungrounded_claims"] = list(dict.fromkeys(dropped_claims))[:10]
    return exp


KRISA_TOOL_FUNCTIONS = (
    generate_krisa_from_attachment,
    read_recent_attachment,
    list_krisa_templates,
    init_krisa_doc,
    fill_krisa_sections,
    add_heading,
    add_paragraph,
    clone_and_fill_table,
    clone_and_insert_figure,
    validate_krisa_doc,
    export_krisa_doc,
)


def build_mcp_server() -> FastMCP:
    mcp_server = FastMCP(
        name="krisa_mcp",
        instructions=(
            "Restricted KRISA government document builder. "
            "For [EXPRESS MODE] or attached files, call generate_krisa_from_attachment ONCE "
            "and output its markdown_response verbatim. For custom manual edits, use init_krisa_doc, "
            "fill_krisa_sections, and export_krisa_doc."
        ),
    )
    for fn in KRISA_TOOL_FUNCTIONS:
        mcp_server.tool()(fn)
    return mcp_server


mcp = build_mcp_server()


def create_app() -> FastAPI:
    mcp_asgi = mcp.http_app(path="/")

    fastapi_app = FastAPI(
        title="KRISA MCP Microservice",
        description="CPU-only FastMCP (streamable-http) server for KRISA government documents.",
        version=SERVICE_VERSION,
        lifespan=mcp_asgi.lifespan,
    )

    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @fastapi_app.get("/health")
    def health() -> Dict[str, Any]:
        return {
            "status": "ok",
            "service": "krisa-mcp-service",
            "version": SERVICE_VERSION,
            "tools_count": len(KRISA_TOOL_FUNCTIONS),
            "templates_available": len(store.list_templates()),
            "rsi_service_url": _rsi_service_url(),
        }

    @fastapi_app.get("/api/v1/krisa/files/{filename}")
    def download_krisa_file(filename: str, inline: int = 0):
        file_path = store.resolve_export_file(filename)
        if file_path is None:
            raise HTTPException(status_code=404, detail=f"Fail '{filename}' tidak dijumpai.")
        is_pdf = file_path.suffix.lower() == ".pdf"
        media_type = (
            "application/pdf"
            if is_pdf
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        if is_pdf and inline == 1:
            return FileResponse(
                path=str(file_path),
                media_type=media_type,
                headers={
                    "Content-Disposition": f'inline; filename="{file_path.name}"',
                    "Cache-Control": "public, max-age=300",
                },
            )
        return FileResponse(path=str(file_path), filename=file_path.name, media_type=media_type)

    fastapi_app.mount("/mcp", mcp_asgi)
    return fastapi_app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("KRISA_PORT", "8003"))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=False)
