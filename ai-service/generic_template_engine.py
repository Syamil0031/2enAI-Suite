"""
Generic Dynamic Template Engine for 2enAI-Suite (Sprint 2).

Powers arbitrary departmental .docx Jinja2 templates using:
  1. Jinja2 AST schema introspection (scalar strings + nested table/list loops)
  2. Curated use-case preset system prompts + per-template custom system_prompt override
  3. 4GB VRAM-safe structured Ollama extraction (qwen3:4b-instruct-2507-q4_K_M, num_ctx=4096)
  4. Anti-hallucination, DBP/RSI fail-open normalization (<= 2.5s timeout), and 0-unmapped-variable guardrails
  5. Flexible source ingestion (.vtt, .txt, .json, .docx, .pdf, or direct source_text)
  6. OOXML-polished .docx rendering + hybrid .pdf export (Word COM -> LibreOffice -> ReportLab fallback)
"""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import httpx
from docxtpl import DocxTemplate
from jinja2 import Environment, nodes

from grounding import (
    sanitize_ungrounded_dates,
    sanitize_ungrounded_weekdays,
    validate_ollama_host,
)
from minutes_core import clean_common_bm_typos, collapse_consecutive_duplicate_words
from template_renderer import _polish_rendered_docx_layout, convert_docx_to_pdf_hybrid

logger = logging.getLogger("2enai.generic_template_engine")

# Standard variables handled natively by the SV/DBP Meeting Minutes pipeline (Route A)
MEETING_MINUTES_STANDARD_VARS: Set[str] = {
    "tajuk",
    "tajuk_mesyuarat",
    "title",
    "meeting_title",
    "organization_name",
    "bil_mesyuarat",
    "no_rujukan",
    "rujukan",
    "tarikh_masa",
    "tarikh",
    "date",
    "masa",
    "time",
    "tempat_platform",
    "tempat",
    "venue",
    "pengerusi_kehadiran",
    "pengerusi",
    "chairman",
    "urusetia",
    "secretary",
    "prepared_by",
    "approved_by",
    "kehadiran",
    "senarai_kehadiran",
    "attendees",
    "ahli_hadir",
    "fokus_mesyuarat",
    "asas_penyediaan",
    "executive_summary",
    "ringkasan_eksekutif",
    "ucapan_pengerusi",
    "perkara_dibincangkan",
    "perbincangan",
    "discussions",
    "agenda_items",
    "key_discussion_points",
    "keputusan_mesyuarat",
    "decisions_made",
    "tindakan_susulan",
    "action_items",
    "penutup",
    "pengesahan_sebelum_edaran",
    "tarikh_jana",
    "generated_date",
}

GENERIC_USE_CASE_CODES: Set[str] = {
    "exec_summary_translate",
    "doc_compliance_diff",
    "rfp_compliance",
    "scope_creep_cr",
    "uat_bug_triage",
    "brd_srs_sds_draft",
    "sop_iso_audit",
}

USE_CASE_PRESET_PROMPTS: Dict[str, str] = {
    "exec_summary_translate": (
        "Anda ialah Pakar Komunikasi Eksekutif & Penterjemah Rasmi Korporat. "
        "Tukarkan bahan teknikal atau catatan sumber kepada Ringkasan Eksekutif serta memo rasmi yang jelas, "
        "padat, berfokuskan impak perniagaan, dan mematuhi piawaian Bahasa Melayu Malaysia (DBP) atau Bahasa Inggeris formal."
    ),
    "brd_srs_sds_draft": (
        "Anda ialah Penganalisis Bisnes & Sistem Kanan (BA/SA). "
        "Ekstrak keperluan bisnes, masalah utama (pain points), cerita pengguna (user stories), "
        "keperluan fungsian/bukan fungsian, dan spesifikasi teknikal secara tepat daripada nota temu bual atau dokumen sumber."
    ),
    "sop_iso_audit": (
        "Anda ialah Juruaudit Kualiti & Pematuhan ISO/SOP. "
        "Ekstrak senarai semak pematuhan, penemuan audit, ketidakpatuhan (NCR), tahap risiko, "
        "dan pelan tindakan pembetulan secara objektif berdasarkan bukti dalam dokumen sumber."
    ),
    "rfp_compliance": (
        "Anda ialah Pakar Pematuhan Tender & RFP. "
        "Ekstrak klausa mandatori RFP, matriks pematuhan teknikal/komersial, jurang keperluan, "
        "dan bendera merah (Red Flags) yang memerlukan perhatian pengurusan sebelum serahan."
    ),
    "scope_creep_cr": (
        "Anda ialah Pengurus Projek (PM) & Kawalan Perubahan. "
        "Bandingkan permintaan atau catatan mesyuarat dengan skop asal projek untuk mengenal pasti "
        "perubahan skop (scope creep), impak jadual/kos, dan draf butiran Permohonan Perubahan (CR) / EOT."
    ),
    "doc_compliance_diff": (
        "Anda ialah Pegawai Pematuhan Dokumen & Piawaian Bahasa DBP. "
        "Serlahkan perbezaan klausa, risiko pematuhan dasar, percanggahan terma, dan penggunaan istilah bukan piawai "
        "(termasuk istilah Indonesia yang perlu dipadankan ke Bahasa Melayu Malaysia piawai DBP)."
    ),
    "uat_bug_triage": (
        "Anda ialah Ketua Pengujian Kualiti (QA Lead). "
        "Strukturkan penemuan UAT dan laporan pepijat dengan pengelasan tahap keterukan (P1 Kritikal, P2 Tinggi, P3 Sederhana), "
        "langkah reproduksi, modul terjejas, dan cadangan pembaikan berdasarkan catatan sumber."
    ),
    "default": (
        "Anda ialah Pembantu Dokumentasi Korporat 2enAI-Suite. "
        "Ekstrak maklumat secara tepat, berstruktur, dan formal daripada dokumen sumber untuk mengisi semua medan templat yang ditetapkan."
    ),
}

_THINK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", flags=re.IGNORECASE | re.MULTILINE)
_MD_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_MAX_SOURCE_CHARS = 9000


def should_use_generic_engine(template_record: Optional[Dict[str, Any]]) -> bool:
    """
    Deterministic auto-router between Route A (SV/DBP Meeting Minutes) and Route B (Generic Dynamic Engine).
      - Route A (False): template_id == 'default', OR use_case_code is empty/'meeting_minutes'
        AND all declared fields_schema variables belong to standard meeting-minutes variables.
      - Route B (True): non-meeting use_case_code (e.g. exec_summary_translate, sop_iso_audit, ...)
        OR custom .docx template defines fields outside MEETING_MINUTES_STANDARD_VARS.
    """
    if not template_record:
        return False
    tpl_id = str(template_record.get("id") or "").strip().lower()
    if not tpl_id or tpl_id == "default":
        return False
    if str(template_record.get("engine_type") or "").strip().lower() == "krisa_mcp":
        return False

    uc = str(template_record.get("use_case_code") or "").strip().lower()
    if uc in GENERIC_USE_CASE_CODES:
        return True
    if uc and uc not in ("meeting_minutes", "minit_mesyuarat"):
        return True

    raw_fields = template_record.get("fields_schema") or []
    if isinstance(raw_fields, list) and raw_fields:
        for f in raw_fields:
            var_name = str(f or "").strip()
            if var_name and var_name not in MEETING_MINUTES_STANDARD_VARS:
                return True
    return False


def _collect_loop_subkeys(body_nodes: List[Any], loop_var_name: str) -> List[str]:
    """Walk Jinja2 AST nodes inside a `for` loop body to collect attribute/item keys accessed on loop_var_name."""
    found: List[str] = []
    seen: Set[str] = set()

    def _walk(node: Any) -> None:
        if node is None:
            return
        if isinstance(node, nodes.Getattr):
            if isinstance(node.node, nodes.Name) and node.node.name == loop_var_name:
                attr = str(node.attr or "").strip()
                if attr and not attr.startswith("_") and attr not in seen:
                    seen.add(attr)
                    found.append(attr)
        elif isinstance(node, nodes.Getitem):
            if (
                isinstance(node.node, nodes.Name)
                and node.node.name == loop_var_name
                and isinstance(node.arg, nodes.Const)
                and isinstance(node.arg.value, str)
            ):
                key = node.arg.value.strip()
                if key and not key.startswith("_") and key not in seen:
                    seen.add(key)
                    found.append(key)
        if hasattr(node, "iter_child_nodes"):
            for child in node.iter_child_nodes():
                _walk(child)

    for stmt in body_nodes:
        _walk(stmt)
    return found


def introspect_docx_schema(
    docx_path: Optional[str],
    fallback_fields_schema: Optional[Iterable[str]] = None,
) -> Dict[str, Any]:
    """
    Introspect a .docx Jinja2 template into:
      - scalars: sorted list of scalar string variable names
      - loops: dict mapping iterable variable name -> list of detected item sub-keys
        (empty list [] means array of strings)
      - json_schema: JSON Schema object suitable for Ollama structured output (`format`)
    """
    all_vars: Set[str] = set()
    loops: Dict[str, List[str]] = {}

    if fallback_fields_schema:
        for v in fallback_fields_schema:
            s = str(v or "").strip()
            if s:
                all_vars.add(s)

    if docx_path and os.path.isfile(docx_path):
        try:
            tpl = DocxTemplate(docx_path)
            undeclared = tpl.get_undeclared_template_variables()
            for v in undeclared:
                s = str(v or "").strip()
                if s:
                    all_vars.add(s)

            # Parse body XML with Jinja2 AST to discover `{% for item in collection %}` loops & item sub-keys
            tpl.init_docx()
            raw_xml = tpl.get_xml() or ""
            jinja_tokens = re.findall(r"(\{\{.*?\}\}|\{%.*?%\})", raw_xml, flags=re.DOTALL)
            cleaned_tokens: List[str] = []
            for tok in jinja_tokens:
                stripped = re.sub(r"<[^>]+>", "", tok)
                # Normalize docxtpl block prefixes ({%tr, {%tc, {%p, {%r, {%vm) into standard Jinja2 {%
                stripped = re.sub(r"^\{%(-?)\s*(?:tr|tc|p|r|vm)\b", r"{%\1", stripped)
                cleaned_tokens.append(stripped)
            cleaned_jinja_source = "\n".join(cleaned_tokens)
            if cleaned_jinja_source.strip():
                env = Environment()
                ast = env.parse(cleaned_jinja_source)
                for for_node in ast.find_all(nodes.For):
                    if isinstance(for_node.iter, nodes.Name) and isinstance(for_node.target, nodes.Name):
                        iter_name = str(for_node.iter.name or "").strip()
                        target_name = str(for_node.target.name or "").strip()
                        if iter_name:
                            subkeys = _collect_loop_subkeys(list(for_node.body), target_name)
                            existing = loops.get(iter_name, [])
                            merged = list(existing)
                            for sk in subkeys:
                                if sk not in merged:
                                    merged.append(sk)
                            loops[iter_name] = merged
                            all_vars.add(iter_name)
        except Exception as exc:
            logger.warning("Jinja2 AST introspection fell back to flat schema for %s: %s", docx_path, exc)

    scalars = sorted(v for v in all_vars if v not in loops)

    properties: Dict[str, Any] = {}
    required: List[str] = []

    for s_key in scalars:
        properties[s_key] = {"type": "string"}
        required.append(s_key)

    for loop_key in sorted(loops.keys()):
        subkeys = loops[loop_key]
        if subkeys:
            item_props = {sk: {"type": "string"} for sk in subkeys}
            properties[loop_key] = {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": item_props,
                    "required": list(subkeys),
                },
            }
        else:
            properties[loop_key] = {
                "type": "array",
                "items": {"type": "string"},
            }
        required.append(loop_key)

    json_schema: Dict[str, Any] = {
        "type": "object",
        "properties": properties,
        "required": required,
    }

    return {
        "scalars": scalars,
        "loops": loops,
        "json_schema": json_schema,
    }


def _detect_source_language(source_text: str) -> str:
    """Lightweight EN vs MS heuristic to pick 'Not specified' vs 'Tidak dinyatakan'."""
    sample = (source_text or "").lower()[:2000]
    ms_hits = len(
        re.findall(
            r"\b(yang|dan|untuk|dengan|dalam|adalah|tidak|mesyuarat|projek|tindakan|tarikh|laporan|semakan|pematuhan)\b",
            sample,
        )
    )
    en_hits = len(
        re.findall(
            r"\b(the|and|for|with|that|this|from|shall|must|project|summary|compliance|audit|requirement|status)\b",
            sample,
        )
    )
    return "en" if en_hits > ms_hits * 1.4 and en_hits >= 4 else "ms"


def build_system_prompt(
    use_case_code: Optional[str],
    custom_system_prompt: Optional[str],
    missing_fallback: str,
) -> str:
    """Build the system instruction combining custom override (or curated preset) with strict anti-hallucination rules."""
    custom = str(custom_system_prompt or "").strip()
    if custom:
        role_instruction = custom
    else:
        uc = str(use_case_code or "").strip().lower()
        role_instruction = USE_CASE_PRESET_PROMPTS.get(uc, USE_CASE_PRESET_PROMPTS["default"])

    guardrails = (
        "\n\nPERATURAN KETAT (STRICT RULES):\n"
        "1. Kembalikan HANYA objek JSON sah mengikut skema yang ditetapkan — tiada teks tambahan, tiada blok <think>, tiada pagar Markdown.\n"
        "2. DILARANG MEREKA-REKA angka, tarikh, nama individu, atau fakta yang tiada dalam teks sumber.\n"
        f"3. Jika maklumat bagi sesuatu medan tiada dalam teks sumber, isi dengan \"{missing_fallback}\".\n"
        "4. Gunakan bahasa rasmi yang kemas (Bahasa Melayu Malaysia piawai DBP jika sumber dalam BM; Bahasa Inggeris formal jika sumber dalam EN)."
    )
    return role_instruction + guardrails


def _strip_think_and_fences(raw_text: str) -> str:
    cleaned = _THINK_RE.sub("", str(raw_text or "")).strip()
    cleaned = _FENCE_RE.sub("", cleaned).strip()
    return cleaned


def _parse_json_object(raw_text: str) -> Dict[str, Any]:
    cleaned = _strip_think_and_fences(raw_text)
    if not cleaned:
        return {}
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


_YEAR_TOKEN_RE = re.compile(
    r"(?<!RM\s)(?<!RM)(?<!USD\s)(?<!MYR\s)(?<!#)(?<![A-Za-z0-9_-])\b(19\d{2}|20\d{2})\b(?![A-Za-z0-9_-])"
)


def _sanitize_ungrounded_years(text: str, source_text: str) -> str:
    """
    Deterministic standalone 4-digit year-drift guard (1900-2099):
      - Collects all 4-digit years appearing in source_text.
      - If a 4-digit year in generated text does NOT appear in source_text (e.g., 2026 -> 2052):
          * If source_text contains a single unambiguous year, replace with that year.
          * Otherwise, strip the hallucinated year cleanly without touching currency/IDs.
    """
    if not text or not source_text:
        return text
    source_years = set(_YEAR_TOKEN_RE.findall(source_text))
    single_source_year = next(iter(source_years)) if len(source_years) == 1 else ""

    def _repl(m: re.Match) -> str:
        yr = m.group(1)
        if yr in source_years:
            return yr
        return single_source_year

    cleaned = _YEAR_TOKEN_RE.sub(_repl, text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([.,;:])", r"\1", cleaned)
    return cleaned.strip()


def _clean_string_value(val: Any, fallback: str, source_text: str = "") -> str:
    if val is None:
        return fallback
    s = _THINK_RE.sub("", str(val))
    s = _FENCE_RE.sub("", s)
    s = _MD_BOLD_RE.sub(r"\1", s)
    s = re.sub(r"[ \t]+", " ", s).strip()
    if not s:
        return fallback
    # Deterministic DBP & duplicate-word cleanup
    try:
        s = clean_common_bm_typos(s)
        s = collapse_consecutive_duplicate_words(s)
    except Exception:
        pass
    # Grounding: strip ungrounded weekdays, dates, and drifted 4-digit years against source_text
    if source_text:
        try:
            s = sanitize_ungrounded_weekdays(s, source_text)
            s = sanitize_ungrounded_dates(s, source_text)
            s = _sanitize_ungrounded_years(s, source_text)
        except Exception:
            pass
    return s.strip() or fallback


def _rsi_normalize_text_fail_open(text: str, timeout: float = 2.5) -> str:
    """Optional fail-open RSI normalization via :8002/api/v1/rsi/normalize (strict <= 2.5s timeout)."""
    if not text or not text.strip():
        return text
    flag = str(os.getenv("ENABLE_RSI_AUTO_NORMALIZE", "true")).strip().lower()
    if flag not in ("1", "true", "yes", "on"):
        return text
    rsi_url = os.getenv("RSI_SERVICE_URL", "http://127.0.0.1:8002").rstrip("/")
    try:
        resp = httpx.post(
            f"{rsi_url}/api/v1/rsi/normalize",
            json={
                "text": text,
                "format": "text",
                "profiles": ["global_malay_dialects"],
                "return_applied": False,
            },
            timeout=min(2.5, max(0.3, float(timeout))),
        )
        if resp.status_code == 200:
            data = resp.json()
            norm = data.get("normalized")
            if isinstance(norm, str) and norm.strip():
                return norm
    except Exception as exc:
        logger.debug("[GenericEngine] RSI normalization skipped (fail-open): %s", exc)
    return text


def _apply_rsi_to_context_fail_open(context: Dict[str, Any], schema: Dict[str, Any]) -> Dict[str, Any]:
    """
    Batch all string fields into a single <= 2.5s fail-open RSI call using a unique delimiter
    so offline :8002 never stalls document generation.
    """
    flag = str(os.getenv("ENABLE_RSI_AUTO_NORMALIZE", "true")).strip().lower()
    if flag not in ("1", "true", "yes", "on"):
        return context

    delim = "\n<<<2ENAI_RSI_SEP>>>\n"
    refs: List[Tuple[str, Optional[int], Optional[str]]] = []
    chunks: List[str] = []

    for sk in schema.get("scalars") or []:
        v = context.get(sk)
        if isinstance(v, str) and v.strip():
            refs.append((sk, None, None))
            chunks.append(v)

    for lk, subkeys in (schema.get("loops") or {}).items():
        items = context.get(lk)
        if not isinstance(items, list):
            continue
        for idx, item in enumerate(items):
            if subkeys and isinstance(item, dict):
                for subk in subkeys:
                    sv = item.get(subk)
                    if isinstance(sv, str) and sv.strip():
                        refs.append((lk, idx, subk))
                        chunks.append(sv)
            elif not subkeys and isinstance(item, str) and item.strip():
                refs.append((lk, idx, None))
                chunks.append(item)

    if not chunks:
        return context

    joined = delim.join(chunks)
    normalized = _rsi_normalize_text_fail_open(joined, timeout=2.5)
    if normalized == joined:
        return context

    parts = normalized.split(delim)
    if len(parts) != len(refs):
        # Delimiter count shifted — fail open and keep original cleaned values
        return context

    for (key, idx, subk), new_val in zip(refs, parts):
        cleaned = new_val.strip()
        if not cleaned:
            continue
        if idx is None:
            context[key] = cleaned
        elif subk is not None:
            context[key][idx][subk] = cleaned
        else:
            context[key][idx] = cleaned
    return context


def normalize_extracted_context(
    raw_data: Dict[str, Any],
    schema: Dict[str, Any],
    missing_fallback: str = "Tidak dinyatakan",
    source_text: str = "",
) -> Dict[str, Any]:
    """
    Enforce the 0-unmapped-variable guardrail + deterministic DBP cleanup + date/year grounding + optional fail-open RSI.
    Guarantees every scalar key is a non-empty string and every loop key is a valid list.
    """
    data = raw_data if isinstance(raw_data, dict) else {}
    context: Dict[str, Any] = {}

    for s_key in schema.get("scalars") or []:
        context[s_key] = _clean_string_value(data.get(s_key), missing_fallback, source_text=source_text)

    for loop_key, subkeys in (schema.get("loops") or {}).items():
        raw_list = data.get(loop_key)
        if not isinstance(raw_list, list):
            raw_list = [raw_list] if raw_list else []
        cleaned_rows: List[Any] = []
        if subkeys:
            for row in raw_list:
                if isinstance(row, dict):
                    cleaned_rows.append(
                        {sk: _clean_string_value(row.get(sk), missing_fallback, source_text=source_text) for sk in subkeys}
                    )
                elif str(row or "").strip():
                    # Coerce bare string into first subkey
                    item_dict = {sk: missing_fallback for sk in subkeys}
                    item_dict[subkeys[0]] = _clean_string_value(row, missing_fallback, source_text=source_text)
                    cleaned_rows.append(item_dict)
        else:
            for row in raw_list:
                if isinstance(row, dict):
                    joined = "; ".join(str(v).strip() for v in row.values() if str(v or "").strip())
                    if joined:
                        cleaned_rows.append(_clean_string_value(joined, missing_fallback, source_text=source_text))
                elif str(row or "").strip():
                    cleaned_rows.append(_clean_string_value(row, missing_fallback, source_text=source_text))
        context[loop_key] = cleaned_rows

    # Provide standard generation date if template references it and model left fallback
    today_str = datetime.now().strftime("%d/%m/%Y")
    for dt_key in ("tarikh_jana", "generated_date"):
        if dt_key in context and context[dt_key] == missing_fallback:
            context[dt_key] = today_str

    return _apply_rsi_to_context_fail_open(context, schema)


def extract_source_text(
    file_path: Optional[str] = None,
    raw_text: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Ingest flexible source inputs:
      - .vtt, .txt, .md, .json, .docx (paragraphs + tables), .pdf (PyMuPDF / pypdf)
      - Direct raw_text / source_text fallback
    Returns (extracted_text, source_label).
    """
    parts: List[str] = []
    source_label = "Teks Terus"

    if file_path and os.path.isfile(file_path):
        p = Path(file_path)
        ext = p.suffix.lower()
        source_label = p.name
        if ext == ".vtt":
            raw = p.read_text(encoding="utf-8", errors="replace")
            lines = []
            for line in raw.splitlines():
                st = line.strip()
                if not st or st.upper().startswith("WEBVTT") or "-->" in st or st.isdigit():
                    continue
                st = re.sub(r"<v\s+([^>]+)>", r"\1: ", st)
                st = re.sub(r"</?[^>]+>", "", st).strip()
                if st:
                    lines.append(st)
            parts.append("\n".join(lines))
        elif ext in (".txt", ".md"):
            parts.append(p.read_text(encoding="utf-8", errors="replace").strip())
        elif ext == ".json":
            raw = p.read_text(encoding="utf-8", errors="replace")
            try:
                obj = json.loads(raw)
                if isinstance(obj, dict) and isinstance(obj.get("segments"), list):
                    seg_lines = [
                        f"{s.get('speaker', 'Speaker')}: {s.get('text', '')}".strip()
                        for s in obj["segments"]
                        if isinstance(s, dict) and str(s.get("text") or "").strip()
                    ]
                    parts.append("\n".join(seg_lines) if seg_lines else json.dumps(obj, ensure_ascii=False))
                else:
                    parts.append(json.dumps(obj, ensure_ascii=False, indent=2))
            except Exception:
                parts.append(raw.strip())
        elif ext == ".docx":
            from docx import Document as DocxDocument

            doc = DocxDocument(str(p))
            doc_lines: List[str] = []
            for para in doc.paragraphs:
                txt = (para.text or "").strip()
                if txt:
                    doc_lines.append(txt)
            for tbl in doc.tables:
                for row in tbl.rows:
                    cells = [(c.text or "").strip() for c in row.cells]
                    row_line = " | ".join(c for c in cells if c)
                    if row_line:
                        doc_lines.append(row_line)
            parts.append("\n".join(doc_lines))
        elif ext == ".pdf":
            pdf_text = ""
            try:
                import pymupdf  # type: ignore

                with pymupdf.open(str(p)) as pdf_doc:
                    pdf_text = "\n".join(page.get_text() for page in pdf_doc).strip()
            except Exception:
                try:
                    from pypdf import PdfReader  # type: ignore

                    reader = PdfReader(str(p))
                    pdf_text = "\n".join((pg.extract_text() or "") for pg in reader.pages).strip()
                except Exception as exc:
                    logger.warning("PDF extraction failed for %s: %s", file_path, exc)
            if pdf_text:
                parts.append(pdf_text)
        else:
            raise ValueError(
                f"Format fail tidak disokong untuk enjin templat generik: '{ext}'. "
                "Format disokong: .vtt, .txt, .json, .docx, .pdf."
            )

    direct = str(raw_text or "").strip()
    if direct:
        parts.append(direct)

    combined = "\n\n".join(part for part in parts if part and part.strip()).strip()
    return combined, source_label


def extract_fields_via_ollama(
    source_text: str,
    schema: Dict[str, Any],
    use_case_code: Optional[str] = None,
    custom_system_prompt: Optional[str] = None,
    document_title: Optional[str] = None,
    ollama_base_url: Optional[str] = None,
    ollama_model: Optional[str] = None,
    timeout: float = 120.0,
) -> Dict[str, Any]:
    """
    4GB VRAM-safe structured JSON extraction via local Ollama (num_ctx=4096, temperature=0.1).
    Validates loopback Ollama host before issuing any request.
    """
    base_url = validate_ollama_host(
        ollama_base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    )
    model = (ollama_model or os.getenv("OLLAMA_MODEL", "qwen3:4b-instruct-2507-q4_K_M")).strip()
    num_ctx = min(4096, max(2048, int(os.getenv("OLLAMA_NUM_CTX", "4096"))))

    lang = _detect_source_language(source_text)
    missing_fallback = "Not specified" if lang == "en" else "Tidak dinyatakan"
    sys_prompt = build_system_prompt(use_case_code, custom_system_prompt, missing_fallback)

    bounded_source = (source_text or "").strip()
    if len(bounded_source) > _MAX_SOURCE_CHARS:
        bounded_source = (
            bounded_source[:_MAX_SOURCE_CHARS].rstrip()
            + "\n\n[... teks sumber dipendekkan agar muat dalam had konteks 4096 token ...]"
        )

    title_hint = f"\nTajuk Dokumen (jika berkaitan): {document_title.strip()}\n" if (document_title or "").strip() else ""
    user_prompt = (
        f"Ekstrak maklumat daripada teks sumber di bawah ke dalam objek JSON mengikut skema medan ini:{title_hint}\n"
        f"Medan skalar: {json.dumps(schema.get('scalars') or [], ensure_ascii=False)}\n"
        f"Medan jadual/senarai: {json.dumps(schema.get('loops') or {}, ensure_ascii=False)}\n\n"
        f"=== TEKS SUMBER ===\n{bounded_source}\n=== TAMAT TEKS SUMBER ==="
    )

    payload = {
        "model": model,
        "stream": False,
        "format": schema.get("json_schema") or "json",
        "options": {
            "temperature": 0.1,
            "num_ctx": num_ctx,
        },
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }

    resp = httpx.post(
        f"{base_url.rstrip('/')}/api/chat",
        json=payload,
        timeout=timeout,
    )
    resp.raise_for_status()
    body = resp.json()
    raw_content = ""
    if isinstance(body, dict):
        msg = body.get("message")
        if isinstance(msg, dict):
            raw_content = str(msg.get("content") or "")
        elif "response" in body:
            raw_content = str(body.get("response") or "")

    parsed = _parse_json_object(raw_content)
    return normalize_extracted_context(
        parsed,
        schema,
        missing_fallback=missing_fallback,
        source_text=source_text,
    )


def _render_generic_docx_reportlab_fallback(docx_path: str, pdf_path: str) -> bool:
    """Lightweight ReportLab fallback if both MS Word COM and LibreOffice are unavailable."""
    try:
        from docx import Document as DocxDocument
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
        from xml.sax.saxutils import escape

        doc = DocxDocument(docx_path)
        os.makedirs(os.path.dirname(os.path.abspath(pdf_path)), exist_ok=True)
        styles = getSampleStyleSheet()
        story = []
        for p in doc.paragraphs:
            txt = (p.text or "").strip()
            if not txt:
                continue
            style_name = "Heading2" if (p.style and "heading" in (p.style.name or "").lower()) else "Normal"
            story.append(Paragraph(escape(txt), styles[style_name]))
            story.append(Spacer(1, 6))
        for tbl in doc.tables:
            for row in tbl.rows:
                cells = [escape((c.text or "").strip()) for c in row.cells]
                line = " | ".join(c for c in cells if c)
                if line:
                    story.append(Paragraph(line, styles["Normal"]))
                    story.append(Spacer(1, 4))
        if not story:
            story.append(Paragraph(escape(Path(docx_path).name), styles["Heading2"]))
        rl_doc = SimpleDocTemplate(str(pdf_path), pagesize=A4)
        rl_doc.build(story)
        return os.path.isfile(pdf_path) and os.path.getsize(pdf_path) > 0
    except Exception as exc:
        logger.warning("[GenericEngine] ReportLab fallback PDF failed: %s", exc)
        return False


def render_generic_docx_and_pdf(
    template_path: str,
    context: Dict[str, Any],
    output_docx_path: str,
    output_pdf_path: str,
    converter_mode: Optional[str] = None,
) -> Tuple[str, Optional[str], str]:
    """
    Render a generic .docx Jinja2 template with docxtpl, apply OOXML layout polish
    (w:cantSplit, w:tblHeader, keep_with_next), and export .pdf via hybrid converter
    with ReportLab fallback.
    Returns (output_docx_path, output_pdf_path_or_None, pdf_backend).
    """
    tpl = DocxTemplate(template_path)
    undeclared = tpl.get_undeclared_template_variables()
    safe_ctx = dict(context or {})
    for var_name in undeclared:
        if var_name not in safe_ctx:
            safe_ctx[var_name] = "Tidak dinyatakan"

    tpl.render(safe_ctx)
    os.makedirs(os.path.dirname(os.path.abspath(output_docx_path)), exist_ok=True)
    tpl.save(output_docx_path)
    _polish_rendered_docx_layout(output_docx_path)

    converted_pdf, backend = convert_docx_to_pdf_hybrid(
        output_docx_path,
        output_pdf_path,
        converter_mode=converter_mode,
    )
    if converted_pdf and os.path.isfile(output_pdf_path):
        return output_docx_path, output_pdf_path, backend

    if _render_generic_docx_reportlab_fallback(output_docx_path, output_pdf_path):
        return output_docx_path, output_pdf_path, "reportlab_fallback"

    return output_docx_path, None, "none"
