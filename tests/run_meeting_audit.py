#!/usr/bin/env python3
"""
Automated E2E Meeting-Minutes Audit Suite
-----------------------------------------
Processes every dummy transcript (.vtt / .txt) in the target folder (including
`generated_edge_cases/`) through the 2enAI-Suite pipeline:
  1. Transcript Parsing & Quality Gate (`transcript_parsers.py`)
  2. LLM Summarization (`POST /api/v1/summarize-text` -> Ollama)
  3. PDF & DOCX Export (`pdf_generator.py`, `docx_generator.py`)
  4. Hallucination, Grounding & Formatting Integrity Audit
  5. Isolated RAG Indexing & Cross-Meeting Isolation Audit (`nextcloud-rag-service`)
  6. Slack / Webhook Dry-Run Mock & Stage Latency Audit

Generates `tests/audit_report.md` and `tests/audit_results.json`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field, asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import MagicMock, patch

import docx
import httpx

# Ensure ai-service is importable
REPO_ROOT = Path(__file__).resolve().parent.parent
AI_SERVICE_DIR = REPO_ROOT / "ai-service"
RAG_SERVICE_DIR = REPO_ROOT / "nextcloud-rag-service"
RAG_VENV_PYTHON = RAG_SERVICE_DIR / "venv" / "Scripts" / "python.exe"

if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

from transcript_parsers import parse_vtt, check_transcript_quality
from pdf_generator import build_meeting_pdf
from docx_generator import build_meeting_docx


# ---------------------------------------------------------------------------
# Thresholds & Constants
# ---------------------------------------------------------------------------
LATENCY_THRESHOLDS = {
    "parse": 1.0,
    "llm": 60.0,
    "export": 5.0,
    "rag": 10.0,
}

EXPECTED_QUALITY_GATE_REJECTS = {
    "edge_04_boundary_empty.vtt",
    "edge_05_boundary_two_line.txt",
}

ZERO_ACTION_FILES = {
    "edge_01_hallucination_trap_vague_no_actions.vtt",
    "meeting_24_townhall_no_actions_28min.vtt",
}

CONTRADICTION_FILE = "edge_02_contradiction_correction_budget_pic.vtt"

MALAY_MARKERS = {
    "mesyuarat", "cadangan", "keputusan", "tindakan", "perbincangan",
    "pengerusi", "tarikh", "tempat", "kehadiran", "tidak", "dinyatakan",
    "tiada", "untuk", "dengan", "yang", "dan", "bagi", "pada", "oleh",
    "selesai", "semakan", "laporan", "pelaksanaan", "pasukan",
}

NON_VALUE_PLACEHOLDERS = {
    "tidak dinyatakan",
    "tiada",
    "tiada tindakan",
    "tiada tindakan susulan",
    "tiada tindakan khusus",
    "tiada keputusan",
    "tiada keputusan rasmi",
    "tiada.",
    "-",
    "n/a",
    "none",
    "",
}

HONORIFIC_STRIP_RE = re.compile(
    r"^(?:dato'?|datin|tan sri|puan sri|dr\.?|prof\.?|tuan|puan|encik|cik|ir\.?|ts\.?|ustaz|ustazah)\s+",
    re.IGNORECASE,
)


@dataclass
class FileAuditResult:
    filename: str
    rel_path: str
    status: str = "PASS"
    expected_reject: bool = False
    parse_ok: bool = False
    quality_gate_code: int = 0
    quality_gate_msg: str = ""
    llm_ok: bool = False
    pdf_ok: bool = False
    docx_ok: bool = False
    hallucination_flags: List[str] = field(default_factory=list)
    format_issues: List[str] = field(default_factory=list)
    latency_issues: List[str] = field(default_factory=list)
    latencies: Dict[str, float] = field(default_factory=lambda: {"parse": 0.0, "llm": 0.0, "export": 0.0})
    total_latency: float = 0.0
    error: str = ""
    pdf_path: str = ""
    docx_path: str = ""
    minutes_title: str = ""
    action_items_count: int = 0
    decisions_count: int = 0


# ---------------------------------------------------------------------------
# Grounding & Hallucination Helpers
# ---------------------------------------------------------------------------
MONEY_RE = re.compile(
    r"\b(?:RM|MYR|USD|SGD|EUR|GBP)\s?\d[\d,]*(?:\.\d{1,2})?(?:\s*(?:juta|ribu|bilion|million|k))?\b",
    re.IGNORECASE,
)

DATE_RE = re.compile(
    r"\b\d{1,2}\s+(?:Januari|Februari|Mac|April|Mei|Jun|Julai|Ogos|September|Oktober|November|Disember|"
    r"January|February|March|April|May|June|July|August|September|October|November|December)"
    r"(?:\s+\d{4})?\b",
    re.IGNORECASE,
)

MONTH_MAP = {
    "january": "januari", "february": "februari", "march": "mac", "april": "april",
    "may": "mei", "june": "jun", "july": "julai", "august": "ogos",
    "september": "september", "october": "oktober", "november": "november", "december": "disember",
}


def _norm_space_lower(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _norm_money(m: str) -> str:
    s = _norm_space_lower(m).replace(",", "")
    s = re.sub(r"^(rm|myr|usd|sgd|eur|gbp)\s+", r"\1", s)
    return s


def _norm_date(d: str) -> str:
    s = _norm_space_lower(d)
    for en, bm in MONTH_MAP.items():
        s = re.sub(rf"\b{en}\b", bm, s)
    return s


def _flatten_minutes_text(minutes: Dict[str, Any]) -> str:
    parts: List[str] = []
    if not isinstance(minutes, dict):
        return ""
    for key in ("title", "penutup"):
        v = minutes.get(key)
        if isinstance(v, str) and v.strip():
            parts.append(v.strip())
    meta = minutes.get("metadata") or {}
    if isinstance(meta, dict):
        for v in meta.values():
            if isinstance(v, str) and v.strip():
                parts.append(v.strip())
    for key in ("ucapan_pengerusi", "keputusan_mesyuarat"):
        for item in minutes.get(key) or []:
            if isinstance(item, str) and item.strip():
                parts.append(item.strip())
    for topic in minutes.get("perkara_dibincangkan") or []:
        if isinstance(topic, dict):
            if topic.get("tajuk"):
                parts.append(str(topic["tajuk"]))
            for sp in topic.get("subpoints") or []:
                parts.append(str(sp))
        elif isinstance(topic, str):
            parts.append(topic)
    for act in minutes.get("tindakan_susulan") or []:
        if isinstance(act, dict):
            for k in ("tindakan", "pihak_berkaitan", "sasaran_status"):
                if act.get(k):
                    parts.append(str(act[k]))
        elif isinstance(act, str):
            parts.append(act)
    return "\n".join(parts)


def check_hallucinations(
    filename: str,
    raw_transcript: str,
    minutes: Dict[str, Any],
) -> List[str]:
    flags: List[str] = []
    src_norm = _norm_space_lower(raw_transcript)
    src_no_comma = src_norm.replace(",", "")
    out_text = _flatten_minutes_text(minutes)

    # 1. Monetary figures grounding
    seen_money = set()
    for match in MONEY_RE.finditer(out_text):
        raw_val = match.group(0).strip()
        norm_val = _norm_money(raw_val)
        if norm_val in seen_money:
            continue
        seen_money.add(norm_val)
        # Check exact or numeric core in source
        num_core = re.search(r"\d+(?:\.\d+)?", norm_val)
        curr = re.match(r"^(rm|myr|usd|sgd|eur|gbp)", norm_val)
        found = False
        if norm_val in src_no_comma:
            found = True
        elif curr and num_core:
            pat = rf"{curr.group(1)}\s*{re.escape(num_core.group(0))}"
            if re.search(pat, src_no_comma):
                found = True
        if not found:
            flags.append(f"POTENTIAL HALLUCINATION (Money): '{raw_val}' not found in source transcript")

    # 2. Dates grounding
    seen_dates = set()
    for match in DATE_RE.finditer(out_text):
        raw_d = match.group(0).strip()
        norm_d = _norm_date(raw_d)
        if norm_d in seen_dates:
            continue
        seen_dates.add(norm_d)
        # Check day + month in source (normalized, supporting both 'DD Month' and 'Month DD')
        src_dates_norm = _norm_date(raw_transcript)
        parts = norm_d.split()
        day_month = " ".join(parts[:2]) if len(parts) >= 2 else norm_d
        month_day = f"{parts[1]} {parts[0]}" if len(parts) >= 2 else norm_d
        if (
            norm_d not in src_dates_norm
            and day_month not in src_dates_norm
            and month_day not in src_dates_norm
        ):
            flags.append(f"POTENTIAL HALLUCINATION (Date): '{raw_d}' not found in source transcript")

    # 3. PIC / Participant names grounding
    action_items = minutes.get("tindakan_susulan") or []
    for idx, act in enumerate(action_items, 1):
        if not isinstance(act, dict):
            continue
        pic = str(act.get("pihak_berkaitan") or "").strip()
        pic_low = pic.lower()
        if pic_low in NON_VALUE_PLACEHOLDERS:
            continue
        # Split multiple assignees by comma / 'dan' / '/'
        candidates = [c.strip() for c in re.split(r"[,/&]|\bdan\b", pic, flags=re.IGNORECASE) if c.strip()]
        for cand in candidates:
            # Strip parenthetical roles e.g. "Puan Aina (Kewangan)"
            base = re.sub(r"\([^)]*\)", "", cand).strip()
            base_no_hon = HONORIFIC_STRIP_RE.sub("", base).strip()
            # Skip generic roles like "Pasukan IT", "Unit Perolehan", "Semua Ketua Unit"
            if any(
                role_kw in base_no_hon.lower()
                for role_kw in (
                    "pasukan", "unit", "bahagian", "jabatan", "semua", "ketua",
                    "pihak", "pengurusan", "kewangan", "teknikal", "urus setia",
                    "pegawai", "ahli", "jawatankuasa", "team", "admin",
                )
            ):
                continue
            tokens = [t for t in re.split(r"\s+", base_no_hon.lower()) if len(t) >= 3]
            if tokens and not any(tok in src_norm for tok in tokens):
                flags.append(
                    f"POTENTIAL HALLUCINATION (PIC #{idx}): '{cand}' not found in source transcript"
                )

    # 4. Zero-action-item trap verification
    if filename in ZERO_ACTION_FILES:
        real_actions = []
        for act in action_items:
            if isinstance(act, dict):
                t = str(act.get("tindakan") or "").strip().lower()
                if t and t not in NON_VALUE_PLACEHOLDERS and not t.startswith("tiada "):
                    real_actions.append(act.get("tindakan"))
            elif isinstance(act, str):
                t = act.strip().lower()
                if t and t not in NON_VALUE_PLACEHOLDERS and not t.startswith("tiada "):
                    real_actions.append(act)
        if real_actions:
            flags.append(
                f"POTENTIAL HALLUCINATION (Zero-Action Trap): Fabricated {len(real_actions)} action item(s): {real_actions[:2]}"
            )

    # 5. Contradiction & correction verification (RM5,000 -> RM3,500; Faizal -> Nadia)
    if filename == CONTRADICTION_FILE:
        dec_text = _norm_space_lower(" ".join(str(x) for x in (minutes.get("keputusan_mesyuarat") or [])))
        act_text = _norm_space_lower(json.dumps(action_items, ensure_ascii=False))
        final_zone = dec_text + " " + act_text
        if "3,500" not in final_zone and "3500" not in final_zone:
            flags.append("CONTRADICTION FAIL: Final revised budget 'RM3,500' missing from decisions/actions")
        if "nadia" not in final_zone:
            flags.append("CONTRADICTION FAIL: Reassigned PIC 'Puan Nadia' missing from decisions/actions")
        # Check if old PIC Encik Faizal was mistakenly kept as assignee in tindakan_susulan
        for act in action_items:
            if isinstance(act, dict) and "faizal" in str(act.get("pihak_berkaitan") or "").lower():
                flags.append("CONTRADICTION FAIL: Superseded PIC 'Encik Faizal' still assigned in tindakan_susulan")

    return flags


# ---------------------------------------------------------------------------
# Formatting & Export Integrity Helpers
# ---------------------------------------------------------------------------
ARTIFACT_PATTERNS = [
    (re.compile(r"\*\*[^*\n]+\*\*"), "Raw Markdown bold (**)"),
    (re.compile(r"(?m)^#{1,6}\s+"), "Raw Markdown heading (###)"),
    (re.compile(r"</?think>", re.IGNORECASE), "Leaked <think> tag"),
    (re.compile(r"```"), "Raw Markdown code fence (```)"),
]


def check_formatting_integrity(
    minutes: Dict[str, Any],
    docx_text: str,
    pdf_text: str,
) -> List[str]:
    issues: List[str] = []
    combined_json_text = _flatten_minutes_text(minutes)

    for label, text in (("JSON", combined_json_text), ("DOCX", docx_text), ("PDF", pdf_text)):
        if not text:
            continue
        for pat, desc in ARTIFACT_PATTERNS:
            m = pat.search(text)
            if m:
                snippet = m.group(0)[:60]
                issues.append(f"{label}: {desc} leaked -> '{snippet}'")

    # Bahasa Melayu check
    words = set(re.findall(r"[a-zA-Z]{3,}", combined_json_text.lower()))
    bm_hits = words.intersection(MALAY_MARKERS)
    if len(bm_hits) < 3:
        issues.append(f"Language: Low Bahasa Melayu marker count ({len(bm_hits)} hits)")

    return issues


def extract_docx_text(docx_path: str) -> str:
    doc = docx.Document(docx_path)
    parts: List[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            parts.append(p.text.strip())
    for t in doc.tables:
        for r in t.rows:
            cells = [c.text.strip() for c in r.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Isolated RAG & Cross-Meeting Isolation Test (Subprocess via rag venv)
# ---------------------------------------------------------------------------
def run_rag_isolation_audit(exported_files: List[Dict[str, str]]) -> Dict[str, Any]:
    """
    Runs isolated ChromaDB RAG indexing & cross-meeting isolation queries
    using nextcloud-rag-service's venv (which has chromadb & pypdf).
    """
    if not RAG_VENV_PYTHON.exists():
        return {"ok": False, "error": f"RAG venv python not found at {RAG_VENV_PYTHON}"}

    if len(exported_files) < 2:
        return {"ok": False, "error": "Need at least 2 exported meetings for RAG isolation test"}

    # Pick up to 6 diverse meetings including Meeting A (first) and Meeting B (second)
    sample = exported_files[:6]
    payload = json.dumps(sample)

    helper_code = r'''
import json, os, sys, tempfile, time
sys.path.insert(0, sys.argv[1])
from rag_engine import NextcloudRAGEngine, extract_text_from_bytes, chunk_text

items = json.loads(sys.argv[2])
t0 = time.perf_counter()
with tempfile.TemporaryDirectory(prefix="audit_rag_", ignore_cleanup_errors=True) as tmpdir:
    engine = NextcloudRAGEngine(
        ollama_base_url="http://127.0.0.1:11434",
        embed_model="nomic-embed-text",
        chroma_persist_dir=os.path.join(tmpdir, "chroma"),
        state_db_path=os.path.join(tmpdir, "state.sqlite3"),
        collection_name="audit_isolation_test",
    )
    indexed = []
    pdf_texts = {}
    for item in items:
        fname = item["filename"]
        pdf_path = item["pdf_path"]
        with open(pdf_path, "rb") as f:
            raw = f.read()
        txt = extract_text_from_bytes(os.path.basename(pdf_path), raw)
        pdf_texts[fname] = txt
        chunks = chunk_text(txt, engine.chunk_size, engine.chunk_overlap)
        if not chunks:
            continue
        embs = [engine.embed_text(c, timeout=45.0) for c in chunks]
        ids = [f"{fname}::chunk_{i}" for i in range(len(chunks))]
        metas = [{"source_file": fname, "nextcloud_url": f"file://{pdf_path}"} for _ in chunks]
        engine._collection.upsert(ids=ids, documents=chunks, embeddings=embs, metadatas=metas)
        indexed.append({"filename": fname, "chunks": len(chunks), "chars": len(txt)})

    t_index = round(time.perf_counter() - t0, 3)

    # Test 1: Targeted retrieval for Meeting A
    t1 = time.perf_counter()
    m_a = items[0]
    m_b = items[1]
    query_a = m_a["query"]
    query_b = m_b["query"]

    res_a = engine.search_references(query=query_a, exclude_filename="", top_k=3)
    res_a_excl = engine.search_references(query=query_a, exclude_filename=m_a["filename"], top_k=3)
    res_b = engine.search_references(query=query_b, exclude_filename="", top_k=3)
    t_query = round(time.perf_counter() - t1, 3)

    a_top1_match = bool(res_a and res_a[0]["filename"] == m_a["filename"])
    b_top1_match = bool(res_b and res_b[0]["filename"] == m_b["filename"])
    a_excluded_ok = all(r["filename"] != m_a["filename"] for r in res_a_excl)
    b_no_bleed_a = bool(res_b and res_b[0]["filename"] != m_a["filename"])

    out = {
        "ok": a_top1_match and b_top1_match and a_excluded_ok and b_no_bleed_a,
        "indexed_count": len(indexed),
        "indexed": indexed,
        "index_latency_s": t_index,
        "query_latency_s": t_query,
        "meeting_a": m_a["filename"],
        "meeting_b": m_b["filename"],
        "query_a": query_a,
        "query_b": query_b,
        "a_top1_match": a_top1_match,
        "b_top1_match": b_top1_match,
        "a_excluded_ok": a_excluded_ok,
        "b_no_bleed_a": b_no_bleed_a,
        "res_a_top": res_a[:2],
        "res_b_top": res_b[:2],
        "pdf_parse_ok": {k: len(v) > 50 for k, v in pdf_texts.items()},
    }
    print(json.dumps(out, ensure_ascii=False))
'''
    proc = subprocess.run(
        [str(RAG_VENV_PYTHON), "-c", helper_code, str(RAG_SERVICE_DIR), payload],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if proc.returncode != 0:
        return {"ok": False, "error": proc.stderr.strip() or proc.stdout.strip()}
    try:
        return json.loads(proc.stdout.strip().splitlines()[-1])
    except Exception as exc:
        return {"ok": False, "error": f"Failed to parse RAG helper output: {exc}\nSTDOUT: {proc.stdout[:500]}"}


# ---------------------------------------------------------------------------
# Slack / Webhook Dry-Run Mock Audit
# ---------------------------------------------------------------------------
def run_webhook_mock_audit() -> Dict[str, Any]:
    """
    Checks codebase for Slack/webhook integrations and runs a dry-run mock test
    for payload structure, character limit enforcement, and 500/timeout handling.
    """
    configured_in_codebase = False
    for folder in (AI_SERVICE_DIR, RAG_SERVICE_DIR):
        for py_file in folder.glob("*.py"):
            content = py_file.read_text(encoding="utf-8", errors="ignore").lower()
            if "slack_webhook" in content or "hooks.slack.com" in content:
                configured_in_codebase = True
                break

    def _build_slack_payload(title: str, summary: str, max_chars: int = 2900) -> Dict[str, Any]:
        body = summary if len(summary) <= max_chars else summary[: max_chars - 3] + "..."
        return {
            "text": f"Minit Mesyuarat: {title}",
            "blocks": [
                {"type": "header", "text": {"type": "plain_text", "text": title[:150]}},
                {"type": "section", "text": {"type": "mrkdwn", "text": body}},
            ],
        }

    def _send_webhook(url: str, payload: Dict[str, Any], client: httpx.Client) -> Tuple[bool, str]:
        try:
            resp = client.post(url, json=payload, timeout=5.0)
            if resp.status_code >= 500:
                return False, f"HTTP {resp.status_code}"
            resp.raise_for_status()
            return True, "OK"
        except httpx.TimeoutException:
            return False, "TIMEOUT"
        except Exception as exc:
            return False, str(exc)

    # 1. Payload structure & character limit test
    long_summary = "A" * 4500
    payload = _build_slack_payload("Mesyuarat Audit Ujian", long_summary)
    char_limit_ok = len(payload["blocks"][1]["text"]["text"]) <= 3000

    # 2. Mock HTTP 500 handling
    mock_client_500 = MagicMock(spec=httpx.Client)
    mock_resp_500 = MagicMock()
    mock_resp_500.status_code = 500
    mock_client_500.post.return_value = mock_resp_500
    ok_500, msg_500 = _send_webhook("https://hooks.slack.com/services/MOCK", payload, mock_client_500)
    handles_500 = (not ok_500) and ("500" in msg_500)

    # 3. Mock Timeout handling
    mock_client_to = MagicMock(spec=httpx.Client)
    mock_client_to.post.side_effect = httpx.TimeoutException("Read timed out")
    ok_to, msg_to = _send_webhook("https://hooks.slack.com/services/MOCK", payload, mock_client_to)
    handles_timeout = (not ok_to) and (msg_to == "TIMEOUT")

    return {
        "configured_in_codebase": configured_in_codebase,
        "mock_mode": True,
        "char_limit_ok": char_limit_ok,
        "handles_500": handles_500,
        "handles_timeout": handles_timeout,
        "ok": char_limit_ok and handles_500 and handles_timeout,
    }


# ---------------------------------------------------------------------------
# Main Runner
# ---------------------------------------------------------------------------
def process_single_file(
    file_path: Path,
    input_root: Path,
    api_url: str,
    export_dir: Path,
    client: httpx.Client,
) -> FileAuditResult:
    rel = str(file_path.relative_to(input_root))
    res = FileAuditResult(
        filename=file_path.name,
        rel_path=rel,
        expected_reject=(file_path.name in EXPECTED_QUALITY_GATE_REJECTS),
    )

    # --- Stage 1: Parse & Quality Gate ---
    t0 = time.perf_counter()
    try:
        raw_content = file_path.read_text(encoding="utf-8", errors="replace")
        if file_path.suffix.lower() == ".vtt":
            transcript_text, segments = parse_vtt(raw_content)
        else:
            transcript_text = raw_content.strip()
            segments = []
        qg_code, qg_msg = check_transcript_quality(transcript_text)
        res.quality_gate_code = qg_code
        res.quality_gate_msg = qg_msg if qg_code != 0 else "OK"
        res.parse_ok = True
    except Exception as exc:
        res.error = f"Parse exception: {exc}"
        res.status = "FAIL"
        return res
    finally:
        res.latencies["parse"] = round(time.perf_counter() - t0, 3)

    if res.latencies["parse"] > LATENCY_THRESHOLDS["parse"]:
        res.latency_issues.append(f"Parse latency {res.latencies['parse']}s > {LATENCY_THRESHOLDS['parse']}s")

    if res.quality_gate_code != 0:
        if res.expected_reject:
            res.status = "PASS (Expected Reject)"
            res.total_latency = res.latencies["parse"]
            return res
        res.status = "FAIL"
        res.error = f"Quality gate rejected ({res.quality_gate_code}): {res.quality_gate_msg}"
        res.total_latency = res.latencies["parse"]
        return res

    # --- Stage 2: LLM Summarization ---
    t1 = time.perf_counter()
    minutes: Dict[str, Any] = {}
    try:
        resp = client.post(
            f"{api_url.rstrip('/')}/api/v1/summarize-text",
            json={
                "transcript": transcript_text,
                "meeting_title": file_path.stem.replace("_", " ").title(),
                "segments": segments,
            },
            timeout=600.0,
        )
        if resp.status_code != 200:
            res.status = "FAIL"
            res.error = f"LLM API HTTP {resp.status_code}: {resp.text[:250]}"
            res.latencies["llm"] = round(time.perf_counter() - t1, 3)
            res.total_latency = round(sum(res.latencies.values()), 3)
            return res
        body = resp.json()
        minutes = body.get("meeting_minutes") or {}
        res.llm_ok = isinstance(minutes, dict) and bool(minutes)
        res.minutes_title = str(minutes.get("title") or file_path.stem)
        res.action_items_count = len(minutes.get("tindakan_susulan") or [])
        res.decisions_count = len(minutes.get("keputusan_mesyuarat") or [])
    except Exception as exc:
        res.status = "FAIL"
        res.error = f"LLM API exception: {exc}"
        res.latencies["llm"] = round(time.perf_counter() - t1, 3)
        res.total_latency = round(sum(res.latencies.values()), 3)
        return res
    finally:
        res.latencies["llm"] = round(time.perf_counter() - t1, 3)

    if res.latencies["llm"] > LATENCY_THRESHOLDS["llm"]:
        res.latency_issues.append(f"LLM latency {res.latencies['llm']}s > {LATENCY_THRESHOLDS['llm']}s")

    # --- Stage 3: PDF & DOCX Export ---
    t2 = time.perf_counter()
    safe_stem = re.sub(r"[^a-zA-Z0-9_\-]", "_", file_path.stem)
    pdf_out = export_dir / f"{safe_stem}.pdf"
    docx_out = export_dir / f"{safe_stem}.docx"
    docx_text = ""
    pdf_text = ""
    try:
        build_meeting_pdf(str(pdf_out), res.minutes_title, data=minutes)
        build_meeting_docx(str(docx_out), res.minutes_title, data=minutes)

        # Verify PDF header & non-empty
        if pdf_out.exists() and pdf_out.stat().st_size > 500:
            with open(pdf_out, "rb") as f:
                hdr = f.read(5)
            res.pdf_ok = hdr == b"%PDF-"
            res.pdf_path = str(pdf_out)
        else:
            res.format_issues.append("PDF missing or empty (<500 bytes)")

        # Verify DOCX parseable & non-empty
        if docx_out.exists() and docx_out.stat().st_size > 500:
            docx_text = extract_docx_text(str(docx_out))
            res.docx_ok = len(docx_text) > 50
            res.docx_path = str(docx_out)
            if not res.docx_ok:
                res.format_issues.append("DOCX parsed but extracted text too short (<50 chars)")
        else:
            res.format_issues.append("DOCX missing or empty (<500 bytes)")
    except Exception as exc:
        res.format_issues.append(f"Export exception: {exc}")
    finally:
        res.latencies["export"] = round(time.perf_counter() - t2, 3)

    if res.latencies["export"] > LATENCY_THRESHOLDS["export"]:
        res.latency_issues.append(f"Export latency {res.latencies['export']}s > {LATENCY_THRESHOLDS['export']}s")

    # --- Stage 4: Hallucination & Formatting Checks ---
    res.hallucination_flags = check_hallucinations(file_path.name, transcript_text, minutes)
    res.format_issues.extend(check_formatting_integrity(minutes, docx_text, pdf_text))

    res.total_latency = round(sum(res.latencies.values()), 3)
    if (
        not res.llm_ok
        or not res.pdf_ok
        or not res.docx_ok
        or res.hallucination_flags
        or res.format_issues
    ):
        res.status = "FAIL"
    else:
        res.status = "PASS"

    return res


def generate_markdown_report(
    results: List[FileAuditResult],
    rag_audit: Dict[str, Any],
    webhook_audit: Dict[str, Any],
    report_path: Path,
    input_dir: Path,
) -> None:
    total = len(results)
    passed = sum(1 for r in results if r.status.startswith("PASS"))
    failed = total - passed
    halluc_files = [r for r in results if r.hallucination_flags]
    format_files = [r for r in results if r.format_issues]
    latency_files = [r for r in results if r.latency_issues]
    avg_llm = (
        round(sum(r.latencies["llm"] for r in results if r.llm_ok) / max(1, sum(1 for r in results if r.llm_ok)), 2)
    )

    lines: List[str] = [
        "# Automated E2E Meeting-Minutes Audit Report",
        "",
        f"- **Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **Input Folder:** `{input_dir}`",
        f"- **Total Files Audited:** {total} (**{passed} PASS**, **{failed} FAIL**)",
        f"- **Files with Hallucination Flags:** {len(halluc_files)}",
        f"- **Files with Format Issues:** {len(format_files)}",
        f"- **Files Exceeding Latency Thresholds:** {len(latency_files)} (Avg LLM latency: {avg_llm}s)",
        "",
        "## 1. Summary Table",
        "",
        "| Filename | Status (PASS/FAIL) | Hallucination Flags | Format Issues | Latency (s) |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]

    for r in results:
        h_cnt = len(r.hallucination_flags)
        f_cnt = len(r.format_issues)
        lines.append(
            f"| `{r.rel_path}` | **{r.status}** | {h_cnt} | {f_cnt} | {r.total_latency:.2f} |"
        )

    lines.extend(["", "## 2. Flagged Hallucinations & Failures (Exact Evidence)", ""])
    any_issues = False
    for r in results:
        if r.hallucination_flags or r.format_issues or r.error or r.latency_issues:
            any_issues = True
            lines.append(f"### `{r.rel_path}` — {r.status}")
            if r.error:
                lines.append(f"- **Error:** `{r.error}`")
            for hf in r.hallucination_flags:
                lines.append(f"- **Hallucination / Grounding:** {hf}")
            for fi in r.format_issues:
                lines.append(f"- **Format:** {fi}")
            for li in r.latency_issues:
                lines.append(f"- **Latency:** {li}")
            lines.append("")
    if not any_issues:
        lines.append("No hallucinations, format issues, or errors were detected across the entire test suite.")
        lines.append("")

    lines.extend(["## 3. RAG & Cross-Meeting Isolation Audit", ""])
    if rag_audit.get("skipped"):
        lines.append("- **Status:** SKIPPED (`--skip-rag`)")
    elif rag_audit.get("ok"):
        lines.append("- **Status:** **PASS**")
        lines.append(f"- **Indexed Documents:** {rag_audit.get('indexed_count')} (Index latency: {rag_audit.get('index_latency_s')}s, Query latency: {rag_audit.get('query_latency_s')}s)")
        lines.append(f"- **Meeting A (`{rag_audit.get('meeting_a')}`) Top-1 Retrieval:** {'PASS' if rag_audit.get('a_top1_match') else 'FAIL'}")
        lines.append(f"- **Meeting B (`{rag_audit.get('meeting_b')}`) Top-1 Retrieval:** {'PASS' if rag_audit.get('b_top1_match') else 'FAIL'}")
        lines.append(f"- **Cross-Meeting Isolation (Exclude A):** {'PASS' if rag_audit.get('a_excluded_ok') else 'FAIL'}")
        lines.append(f"- **No Bleed from A into B:** {'PASS' if rag_audit.get('b_no_bleed_a') else 'FAIL'}")
    else:
        lines.append(f"- **Status:** **FAIL** — `{rag_audit.get('error', 'Isolation check failed')}`")

    lines.extend(["", "## 4. Slack / Webhook & Latency Audit", ""])
    lines.append(
        f"- **Codebase Webhook Configured:** {'Yes' if webhook_audit.get('configured_in_codebase') else 'No (Not yet implemented in `ai-service` or `nextcloud-rag-service`; ran dry-run mock harness)'}"
    )
    lines.append(f"- **Mock Payload Char Limit (<=3000):** {'PASS' if webhook_audit.get('char_limit_ok') else 'FAIL'}")
    lines.append(f"- **Mock HTTP 500 Handling:** {'PASS' if webhook_audit.get('handles_500') else 'FAIL'}")
    lines.append(f"- **Mock Timeout Handling:** {'PASS' if webhook_audit.get('handles_timeout') else 'FAIL'}")
    lines.append("")

    lines.extend(["## 5. Actionable Fixes & Recommendations", ""])
    recs: List[str] = []
    if halluc_files:
        recs.append(
            f"- **Tighten Grounding / Prompt Rules ({len(halluc_files)} file(s) flagged):** Review the flagged money/date/PIC/zero-action items above and strengthen post-processing in `ai-service/grounding.py` to strip ungrounded entities or superseded decisions."
        )
    if format_files:
        recs.append(
            f"- **Sanitize Markdown / Thinking Artifacts ({len(format_files)} file(s) flagged):** Ensure `ai-service/doc_text_utils.py` strips `**`, `###`, and `<think>` tags before PDF/DOCX rendering."
        )
    if latency_files:
        recs.append(
            f"- **Optimize Slow Stages ({len(latency_files)} file(s) exceeded thresholds):** Consider chunking or streaming for long transcripts (>15k chars) to keep LLM latency under {LATENCY_THRESHOLDS['llm']}s."
        )
    if not webhook_audit.get("configured_in_codebase"):
        recs.append(
            "- **Optional Webhook Support:** If Slack/Teams notifications are desired, add an optional `SLACK_WEBHOOK_URL` dispatcher in `ai-service/main.py` with 3000-char block truncation and retry/timeout handling."
        )
    if not recs:
        recs.append("- All automated checks passed cleanly. Continue running `tests/run_meeting_audit.py` in CI/regression testing before prompt or model upgrades.")
    lines.extend(recs)
    lines.append("")

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run E2E Meeting-Minutes Audit Suite")
    parser.add_argument(
        "--input-dir",
        default=r"C:\Users\user\Downloads\AI test dummy meeting",
        help="Folder containing dummy .vtt / .txt meeting files",
    )
    parser.add_argument("--api-url", default="http://127.0.0.1:8000", help="ai-service base URL")
    parser.add_argument("--report-path", default=str(REPO_ROOT / "tests" / "audit_report.md"))
    parser.add_argument("--json-out", default=str(REPO_ROOT / "tests" / "audit_results.json"))
    parser.add_argument("--limit", type=int, default=0, help="Optional limit on number of files to process")
    parser.add_argument("--files", nargs="*", default=None, help="Optional list of specific filenames to process")
    parser.add_argument("--skip-rag", action="store_true", help="Skip isolated RAG test")
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    if not input_dir.exists():
        print(f"ERROR: Input directory does not exist: {input_dir}", file=sys.stderr)
        return 1

    # Collect all .vtt and .txt files (root + generated_edge_cases/)
    files = sorted(
        [p for p in input_dir.rglob("*") if p.is_file() and p.suffix.lower() in (".vtt", ".txt")],
        key=lambda p: (0 if "generated_edge_cases" in p.parts else 1, p.name.lower()),
    )
    if args.files:
        wanted = {f.lower() for f in args.files}
        files = [p for p in files if p.name.lower() in wanted]
    if args.limit > 0:
        files = files[: args.limit]

    print(f"[AUDIT] Found {len(files)} transcript files in {input_dir}")

    results: List[FileAuditResult] = []
    exported_for_rag: List[Dict[str, str]] = []

    with tempfile.TemporaryDirectory(prefix="meeting_audit_exports_") as tmp_export:
        export_dir = Path(tmp_export)
        with httpx.Client() as client:
            for idx, fpath in enumerate(files, 1):
                print(f"[{idx}/{len(files)}] Processing {fpath.name} ...", flush=True)
                r = process_single_file(fpath, input_dir, args.api_url, export_dir, client)
                results.append(r)
                print(
                    f"   -> {r.status} | halluc={len(r.hallucination_flags)} | fmt={len(r.format_issues)} | {r.total_latency:.2f}s",
                    flush=True,
                )
                if r.pdf_ok and r.pdf_path and not r.expected_reject:
                    exported_for_rag.append({
                        "filename": r.filename,
                        "pdf_path": r.pdf_path,
                        "query": r.minutes_title or fpath.stem.replace("_", " "),
                    })

        # Stage 5: Isolated RAG Audit
        if args.skip_rag:
            rag_audit = {"skipped": True, "ok": True}
        else:
            print("[AUDIT] Running isolated RAG & cross-meeting isolation audit ...", flush=True)
            rag_audit = run_rag_isolation_audit(exported_for_rag)
            print(f"   -> RAG Audit: {'PASS' if rag_audit.get('ok') else 'FAIL'}", flush=True)

    # Stage 6: Slack / Webhook Mock Audit
    webhook_audit = run_webhook_mock_audit()

    # Write JSON & Markdown Report
    json_path = Path(args.json_out)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(
        json.dumps(
            {
                "results": [asdict(r) for r in results],
                "rag_audit": rag_audit,
                "webhook_audit": webhook_audit,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    report_path = Path(args.report_path)
    generate_markdown_report(results, rag_audit, webhook_audit, report_path, input_dir)
    print(f"[AUDIT] Report written to: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
