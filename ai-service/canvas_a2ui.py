"""
Deterministic A2UI v1.0 Surface Generator & Canvas Job Store for ai-service.
Constructs validated A2UI JSON surfaces from parsed .vtt cues and SVMeetingMinutes
without relying on the local 4B LLM (qwen3:4b) to emit raw UI schemas.
"""

import json
import os
import re
import shutil
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from uuid import uuid4

try:
    from grounding import build_5w1h_verification_reminder
except ImportError:
    from ai_service_grounding_fallback import build_5w1h_verification_reminder  # type: ignore

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
CANVAS_DIR = os.path.join(BASE_DIR, "generated_canvas")
os.makedirs(CANVAS_DIR, exist_ok=True)

_UUID_PREFIX_RE = re.compile(
    r"^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{32})_+",
    re.IGNORECASE,
)


def clean_display_filename(raw_name: Optional[str]) -> str:
    """Return a human-readable basename with any LibreChat UUID prefix stripped."""
    base = os.path.basename(str(raw_name or "").strip())
    if not base:
        return ""
    return _UUID_PREFIX_RE.sub("", base) or base


def _format_ts(seconds: float) -> str:
    total_ms = max(0, int(round(float(seconds or 0.0) * 1000)))
    h, rem = divmod(total_ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"


def _job_file(job_id: str) -> str:
    safe_id = "".join(c for c in (job_id or "") if c.isalnum() or c in ("-", "_"))
    return os.path.join(CANVAS_DIR, f"{safe_id}.json")


def save_canvas_job(job: Dict[str, Any]) -> Dict[str, Any]:
    job["updated_at"] = datetime.now().isoformat(timespec="seconds")
    path = _job_file(job["job_id"])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=2)
    return job


def load_canvas_job(job_id: str) -> Optional[Dict[str, Any]]:
    path = _job_file(job_id)
    if not os.path.isfile(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def find_minutes_job_by_pdf_filename(pdf_filename: str) -> Optional[Dict[str, Any]]:
    """
    Find the most recent Agent 2 ('minutes') Canvas job matching a generated PDF filename.
    Returns None if no matching minutes job exists.
    """
    target = os.path.basename(str(pdf_filename or "").strip()).lower()
    if not target:
        return None
    try:
        entries = [
            os.path.join(CANVAS_DIR, name)
            for name in os.listdir(CANVAS_DIR)
            if name.endswith(".json")
        ]
    except OSError:
        return None
    entries.sort(key=lambda p: os.path.getmtime(p), reverse=True)
    for path in entries:
        try:
            with open(path, "r", encoding="utf-8") as f:
                job = json.load(f)
        except Exception:
            continue
        if not isinstance(job, dict) or job.get("mode") != "minutes":
            continue
        job_pdf_name = os.path.basename(str(job.get("pdf_filename") or "").strip()).lower()
        job_pdf_url = str(job.get("pdf_download_url") or "").split("?")[0]
        job_pdf_from_url = os.path.basename(job_pdf_url.strip()).lower()
        if target in (job_pdf_name, job_pdf_from_url):
            return job
    return None


def persist_job_audio(job_id: str, source_audio_path: Optional[str]) -> Optional[str]:
    if not source_audio_path or not os.path.isfile(source_audio_path):
        return None
    ext = os.path.splitext(source_audio_path)[1].lower() or ".wav"
    dest = os.path.join(CANVAS_DIR, f"{job_id}_audio{ext}")
    try:
        shutil.copyfile(source_audio_path, dest)
        return dest
    except OSError:
        return source_audio_path


_SPEAKER_FORBIDDEN_CHARS_RE = re.compile(r"[:<>\r\n]+")
_SPEAKER_COLON_PREFIX_RE = re.compile(
    r"^([A-Za-z][A-Za-z0-9.'\-()&/]*(?:\s+[A-Za-z0-9.'\-()&/]+){0,12})\s*:\s+(.+)$"
)
_IGNORED_SPEAKER_PREFIXES = {
    "webvtt", "note", "nota", "title", "date", "time", "agenda", "topic",
    "http", "https", "tarikh", "masa", "tempat", "fokus", "tajuk",
    "tindakan", "keputusan", "penutup", "transcript", "audio", "summary",
}


def sanitize_speaker_name(raw: Optional[str], max_len: int = 80) -> str:
    """Sanitize a speaker label so it can never break WebVTT cue syntax."""
    cleaned = _SPEAKER_FORBIDDEN_CHARS_RE.sub(" ", str(raw or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if max_len > 0 and len(cleaned) > max_len:
        cleaned = cleaned[:max_len].strip()
    return cleaned


def segments_to_cues(segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cues: List[Dict[str, Any]] = []
    for idx, seg in enumerate(segments or [], 1):
        if not isinstance(seg, dict):
            continue
        raw_text = str(seg.get("text") or "").strip()
        speaker = sanitize_speaker_name(seg.get("speaker") or seg.get("speaker_id") or "")
        if not speaker and ":" in raw_text:
            m = _SPEAKER_COLON_PREFIX_RE.match(raw_text)
            if m:
                cand = sanitize_speaker_name(m.group(1))
                if cand and cand.lower() not in _IGNORED_SPEAKER_PREFIXES:
                    speaker = cand
                    raw_text = m.group(2).strip()
        cues.append({
            "id": f"cue_{idx}",
            "start": round(float(seg.get("start") or 0.0), 2),
            "end": round(float(seg.get("end") or seg.get("start") or 0.0), 2),
            "speaker": speaker or "Speaker_1",
            "text": raw_text,
        })
    return cues


def cues_to_vtt(cues: List[Dict[str, Any]]) -> str:
    lines: List[str] = ["WEBVTT", ""]
    sorted_cues = sorted(
        [c for c in (cues or []) if str(c.get("text") or "").strip()],
        key=lambda c: float(c.get("start") or 0.0),
    )
    for c in sorted_cues:
        start = float(c.get("start") or 0.0)
        end = max(start, float(c.get("end") or start))
        speaker = sanitize_speaker_name(c.get("speaker") or "")
        text = str(c.get("text") or "").strip()
        cue_line = f"{speaker}: {text}" if (speaker and not text.startswith(f"{speaker}:")) else text
        lines.append(f"{_format_ts(start)} --> {_format_ts(end)}")
        lines.append(cue_line)
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def create_vtt_canvas_job(
    source_audio_path: Optional[str],
    vtt_filename: str,
    vtt_path: str,
    vtt_download_url: str,
    segments: List[Dict[str, Any]],
    duration_seconds: float,
    language: str,
    nextcloud_path: Optional[str] = None,
    source_filename: Optional[str] = None,
) -> Dict[str, Any]:
    job_id = uuid4().hex[:12]
    audio_copy = persist_job_audio(job_id, source_audio_path)
    resolved_source_name = (
        os.path.basename(str(source_filename).strip())
        if source_filename
        else (os.path.basename(source_audio_path) if source_audio_path else vtt_filename)
    )
    job = {
        "job_id": job_id,
        "mode": "vtt",
        "source_filename": resolved_source_name,
        "audio_path": audio_copy,
        "vtt_filename": vtt_filename,
        "vtt_path": vtt_path,
        "vtt_download_url": vtt_download_url,
        "nextcloud_path": nextcloud_path,
        "duration_seconds": round(float(duration_seconds or 0.0), 2),
        "language": language or "ms",
        "cues": segments_to_cues(segments),
        "minutes": None,
        "pdf_download_url": None,
        "docx_download_url": None,
    }
    return save_canvas_job(job)


_HTML_SCRIPT_STYLE_RE = re.compile(r"<(?:script|style)\b[^>]*>.*?</(?:script|style)>", re.IGNORECASE | re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_CTRL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_SEMAKAN_5W1H_RE = re.compile(r"\s*Semakan\s+5W1H\s*:[^\n]*", re.IGNORECASE)
_MISSING_5W1H_MARKERS = (
    "",
    "tidak dinyatakan",
    "tidak dinyatakan dalam transkrip",
    "tidak dinyatakan dengan jelas dalam transkrip",
    "untuk pengesahan urus setia berdasarkan rekod kehadiran rasmi",
    "segera / tbd",
    "tbd",
    "n/a",
    "-",
)


def sanitize_5w1h_text(raw: Optional[str], max_len: int = 240) -> str:
    """Strip scripts, HTML tags, control chars, and collapse whitespace."""
    if raw is None:
        return ""
    s = str(raw)
    s = _HTML_SCRIPT_STYLE_RE.sub("", s)
    s = _HTML_TAG_RE.sub("", s)
    s = _CTRL_CHARS_RE.sub(" ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if max_len > 0 and len(s) > max_len:
        s = s[:max_len].strip()
    return s


def _is_missing_5w1h_value(val: Optional[str]) -> bool:
    s = str(val or "").strip().lower()
    if not s:
        return True
    if s in _MISSING_5W1H_MARKERS:
        return True
    return "tidak dinyatakan" in s


def _split_tarikh_masa(tarikh_masa: str) -> Tuple[str, str]:
    raw = str(tarikh_masa or "").strip()
    if _is_missing_5w1h_value(raw):
        return "", ""
    # Split on ", " or " | " or " / " if both date and time appear to be present
    for sep in (", ", " | ", " / ", " - "):
        if sep in raw:
            parts = raw.split(sep, 1)
            return parts[0].strip(), parts[1].strip()
    return raw, ""


def _extract_pengerusi_and_kehadiran(pengerusi_kehadiran: str) -> Tuple[str, str]:
    raw = str(pengerusi_kehadiran or "").strip()
    if _is_missing_5w1h_value(raw):
        return "", ""
    pengerusi = ""
    kehadiran = ""
    if "|" in raw:
        parts = [p.strip() for p in raw.split("|", 1)]
        p_part, k_part = parts[0], parts[1]
        pengerusi = re.sub(r"^pengerusi\s*:\s*", "", p_part, flags=re.IGNORECASE).strip()
        kehadiran = re.sub(r"^kehadiran\s*:\s*", "", k_part, flags=re.IGNORECASE).strip()
    else:
        m = re.match(r"^pengerusi\s*:\s*(.+)$", raw, flags=re.IGNORECASE)
        if m:
            pengerusi = m.group(1).strip()
        else:
            pengerusi = raw
    return pengerusi, kehadiran


def enrich_minutes_data(minutes_dict: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Ensure minutes_dict has consistent top-level 5W1H fields (title, tarikh, masa,
    tempat, pengerusi, kehadiran, catatan_pengesahan) synchronized with metadata
    and pengesahan_sebelum_edaran, without mutating grounded narrative sections.
    """
    if not isinstance(minutes_dict, dict):
        return {}
    data = json.loads(json.dumps(minutes_dict))
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    data["metadata"] = meta

    tarikh_masa = str(meta.get("tarikh_masa") or "").strip()
    inferred_tarikh, inferred_masa = _split_tarikh_masa(tarikh_masa)
    if not str(data.get("tarikh") or "").strip():
        data["tarikh"] = inferred_tarikh or ("Tidak dinyatakan" if _is_missing_5w1h_value(tarikh_masa) else tarikh_masa)
    if not str(data.get("masa") or "").strip():
        data["masa"] = inferred_masa or "Tidak dinyatakan"

    tempat_raw = str(meta.get("tempat_platform") or "").strip()
    if not str(data.get("tempat") or "").strip():
        data["tempat"] = "Tidak dinyatakan" if _is_missing_5w1h_value(tempat_raw) else tempat_raw

    pk_raw = str(meta.get("pengerusi_kehadiran") or "").strip()
    inferred_pengerusi, inferred_kehadiran = _extract_pengerusi_and_kehadiran(pk_raw)
    if not str(data.get("pengerusi") or "").strip():
        data["pengerusi"] = inferred_pengerusi or "Tidak dinyatakan"
    if not str(data.get("kehadiran") or "").strip():
        data["kehadiran"] = inferred_kehadiran or ("Untuk pengesahan urus setia" if _is_missing_5w1h_value(pk_raw) else "")

    pengesahan = str(data.get("pengesahan_sebelum_edaran") or data.get("catatan_pengesahan") or "").strip()
    data["pengesahan_sebelum_edaran"] = pengesahan
    data["catatan_pengesahan"] = pengesahan
    return data


def _sync_penutup_pengerusi(penutup: str, pengerusi: str) -> str:
    """Update chair reference in penutup cleanly without duplicating parentheses."""
    text = str(penutup or "").strip()
    if not text or not pengerusi:
        return text
    # Strip any trailing "(Pengerusi)" from pengerusi to avoid double parens
    clean_name = re.sub(r"\s*\(Pengerusi\)\s*$", "", pengerusi, flags=re.IGNORECASE).strip()
    if not clean_name:
        return text
    # Replace patterns like "Pengerusi (Tidak dinyatakan)" or "Pengerusi (Encik X)"
    updated = re.sub(
        r"\bPengerusi\s*\([^)]*\)",
        f"{clean_name} (Pengerusi)",
        text,
        flags=re.IGNORECASE,
    )
    # Collapse any accidental double parentheses around Pengerusi
    updated = re.sub(r"\(\s*\(Pengerusi\)\s*\)", "(Pengerusi)", updated, flags=re.IGNORECASE)
    updated = re.sub(r"\(Pengerusi\)\s*\(Pengerusi\)", "(Pengerusi)", updated, flags=re.IGNORECASE)
    return updated


def apply_quick_fill_5w1h_to_minutes(
    minutes_dict: Dict[str, Any],
    fields: Optional[Dict[str, Any]] = None,
    action_item_updates: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Deterministically apply sanitized Quick-Fill 5W1H edits to SVMeetingMinutes dict
    and recalculate the Semakan 5W1H reminder without invoking any LLM.
    """
    data = enrich_minutes_data(minutes_dict)
    meta = data.setdefault("metadata", {})
    fields = fields if isinstance(fields, dict) else {}

    new_title = sanitize_5w1h_text(fields.get("title"), max_len=200)
    if new_title:
        data["title"] = new_title

    new_tarikh = sanitize_5w1h_text(fields.get("tarikh"), max_len=120)
    new_masa = sanitize_5w1h_text(fields.get("masa"), max_len=120)
    if new_tarikh:
        data["tarikh"] = new_tarikh
    if new_masa:
        data["masa"] = new_masa
    if new_tarikh or new_masa:
        cur_tarikh = "" if _is_missing_5w1h_value(data.get("tarikh")) else str(data.get("tarikh")).strip()
        cur_masa = "" if _is_missing_5w1h_value(data.get("masa")) else str(data.get("masa")).strip()
        if cur_tarikh and cur_masa:
            meta["tarikh_masa"] = f"{cur_tarikh}, {cur_masa}"
        elif cur_tarikh:
            meta["tarikh_masa"] = cur_tarikh
        elif cur_masa:
            meta["tarikh_masa"] = cur_masa

    new_tempat = sanitize_5w1h_text(fields.get("tempat"), max_len=200)
    if new_tempat:
        data["tempat"] = new_tempat
        meta["tempat_platform"] = new_tempat

    new_pengerusi = sanitize_5w1h_text(fields.get("pengerusi"), max_len=160)
    if new_pengerusi:
        clean_pengerusi = re.sub(r"\s*\(Pengerusi\)\s*$", "", new_pengerusi, flags=re.IGNORECASE).strip() or new_pengerusi
        data["pengerusi"] = clean_pengerusi
        cur_kehadiran = str(data.get("kehadiran") or "").strip()
        if cur_kehadiran and not _is_missing_5w1h_value(cur_kehadiran) and cur_kehadiran.lower() != "untuk pengesahan urus setia":
            meta["pengerusi_kehadiran"] = f"Pengerusi: {clean_pengerusi} | Kehadiran: {cur_kehadiran}"
        else:
            meta["pengerusi_kehadiran"] = f"Pengerusi: {clean_pengerusi}"
        if data.get("penutup"):
            data["penutup"] = _sync_penutup_pengerusi(str(data["penutup"]), clean_pengerusi)

    # Apply Section 4 action_item_updates
    tindakan_list = data.get("tindakan_susulan")
    action_items_compat = data.get("action_items")
    if isinstance(action_item_updates, list) and isinstance(tindakan_list, list):
        for upd in action_item_updates:
            if not isinstance(upd, dict):
                continue
            try:
                idx = int(upd.get("index"))
            except (TypeError, ValueError):
                continue
            if idx < 0 or idx >= len(tindakan_list):
                continue
            row = tindakan_list[idx]
            if not isinstance(row, dict):
                continue
            new_who = sanitize_5w1h_text(upd.get("who"), max_len=140)
            new_when = sanitize_5w1h_text(upd.get("when"), max_len=120)
            if new_who:
                row["pihak_berkaitan"] = new_who
                if isinstance(action_items_compat, list) and idx < len(action_items_compat) and isinstance(action_items_compat[idx], dict):
                    action_items_compat[idx]["assignee"] = new_who
            if new_when:
                row["sasaran_status"] = new_when
                if isinstance(action_items_compat, list) and idx < len(action_items_compat) and isinstance(action_items_compat[idx], dict):
                    action_items_compat[idx]["deadline"] = new_when

    # Recalculate Semakan 5W1H reminder deterministically
    base_pengesahan = str(data.get("pengesahan_sebelum_edaran") or data.get("catatan_pengesahan") or "").strip()
    base_pengesahan = _SEMAKAN_5W1H_RE.sub("", base_pengesahan).strip()
    new_reminder = build_5w1h_verification_reminder(tindakan_list if isinstance(tindakan_list, list) else [])
    if new_reminder:
        final_pengesahan = f"{base_pengesahan} {new_reminder}".strip() if base_pengesahan else new_reminder
    else:
        final_pengesahan = base_pengesahan

    data["pengesahan_sebelum_edaran"] = final_pengesahan
    data["catatan_pengesahan"] = final_pengesahan
    return data


def create_minutes_canvas_job(
    minutes_dict: Dict[str, Any],
    pdf_download_url: str,
    docx_download_url: Optional[str] = None,
    source_audio_path: Optional[str] = None,
    segments: Optional[List[Dict[str, Any]]] = None,
    source_filename: Optional[str] = None,
    pdf_filename: Optional[str] = None,
    docx_filename: Optional[str] = None,
    template_id: Optional[str] = None,
    template_name: Optional[str] = None,
) -> Dict[str, Any]:
    job_id = uuid4().hex[:12]
    audio_copy = persist_job_audio(job_id, source_audio_path)
    resolved_source_name = (
        os.path.basename(str(source_filename).strip())
        if source_filename
        else (os.path.basename(source_audio_path) if source_audio_path else None)
    )
    enriched_minutes = enrich_minutes_data(minutes_dict)
    norm_tpl_id = str(template_id or "").strip() or "default"
    norm_tpl_name = str(template_name or "").strip() or (
        "Default SV / DBP Official Format" if norm_tpl_id == "default" else norm_tpl_id
    )
    job = {
        "job_id": job_id,
        "mode": "minutes",
        "source_filename": resolved_source_name,
        "audio_path": audio_copy,
        "vtt_filename": None,
        "vtt_path": None,
        "vtt_download_url": None,
        "nextcloud_path": None,
        "duration_seconds": 0.0,
        "language": "ms",
        "cues": segments_to_cues(segments or []),
        "minutes": enriched_minutes,
        "minutes_data": enriched_minutes,
        "pdf_filename": pdf_filename,
        "docx_filename": docx_filename,
        "pdf_download_url": pdf_download_url,
        "docx_download_url": docx_download_url,
        "template_id": norm_tpl_id,
        "template_name": norm_tpl_name,
    }
    return save_canvas_job(job)


def build_a2ui_surface(job: Dict[str, Any], public_base_url: str) -> Dict[str, Any]:
    """
    Deterministically constructs an A2UI v1.0-compliant surface payload
    (surfaceId, catalogId, root, components, dataModel) for the job.
    """
    job_id = job["job_id"]
    base = public_base_url.rstrip("/")
    has_audio = bool(job.get("audio_path") and os.path.isfile(job["audio_path"]))
    audio_url = f"{base}/api/v1/canvas/{job_id}/audio" if has_audio else None
    mode = job.get("mode", "vtt")
    cues = job.get("cues") or []
    speakers = sorted({str(c.get("speaker") or "Speaker_1") for c in cues}) if cues else []
    raw_source_filename = (
        job.get("source_filename")
        or job.get("vtt_filename")
        or (os.path.basename(job["audio_path"]) if job.get("audio_path") else None)
        or job_id
    )
    display_filename = clean_display_filename(raw_source_filename) or job_id

    components: List[Dict[str, Any]] = []
    root_children: List[str] = ["header_card"]

    components.append({
        "id": "header_card",
        "component": "Card",
        "props": {
            "title": "Semakan Transkrip VTT (A2UI Canvas)" if mode == "vtt" else "Pratonton Minit Mesyuarat (DBP)",
            "subtitle": f"{display_filename} • {len(cues)} segmen" if mode == "vtt" else (job.get("minutes") or {}).get("title", "Minit Mesyuarat"),
        },
    })

    if audio_url:
        root_children.append("audio_player")
        components.append({
            "id": "audio_player",
            "component": "AudioPlayer",
            "props": {
                "src": audio_url,
                "durationSeconds": job.get("duration_seconds", 0.0),
                "filename": job.get("vtt_filename") or "audio",
            },
        })

    if mode == "vtt":
        root_children.extend(["speaker_rename", "cue_editor", "vtt_actions"])
        components.append({
            "id": "speaker_rename",
            "component": "SpeakerRenameBar",
            "props": {"speakers": speakers},
        })
        components.append({
            "id": "cue_editor",
            "component": "VttCueEditor",
            "props": {"cues": cues},
        })
        components.append({
            "id": "vtt_actions",
            "component": "ActionBar",
            "props": {
                "actions": [
                    {"id": "save_vtt_nextcloud", "label": "Simpan ke Nextcloud", "variant": "secondary"},
                    {"id": "generate_minutes", "label": "Jana Minit Mesyuarat", "variant": "primary"},
                ],
                "vttDownloadUrl": job.get("vtt_download_url"),
                "nextcloudPath": job.get("nextcloud_path"),
            },
        })
    else:
        minutes = job.get("minutes") or {}
        root_children.extend(["minutes_preview", "minutes_actions"])
        components.append({
            "id": "minutes_preview",
            "component": "MeetingMinutesPreview",
            "props": {
                "title": minutes.get("title", "Minit Mesyuarat"),
                "metadata": minutes.get("metadata") or {},
                "executiveSummary": minutes.get("executive_summary", ""),
                "decisions": minutes.get("keputusan_mesyuarat") or minutes.get("decisions_made") or [],
                "actionItems": minutes.get("tindakan_susulan") or minutes.get("action_items") or [],
                "topics": minutes.get("perkara_dibincangkan") or [],
            },
        })
        components.append({
            "id": "minutes_actions",
            "component": "ExportActionBar",
            "props": {
                "pdfDownloadUrl": job.get("pdf_download_url"),
                "docxDownloadUrl": job.get("docx_download_url"),
                "hasVtt": bool(cues),
            },
        })

    components.insert(0, {
        "id": "root",
        "component": "Column",
        "children": root_children,
    })

    resolved_tpl_id = str(job.get("template_id") or "").strip() or "default"
    resolved_tpl_name = str(job.get("template_name") or "").strip() or (
        "Default SV / DBP Official Format" if resolved_tpl_id == "default" else resolved_tpl_id
    )

    data_model: Dict[str, Any] = {
        "job_id": job_id,
        "mode": mode,
        "source_filename": raw_source_filename,
        "display_filename": display_filename,
        "audio_url": audio_url,
        "vtt_filename": job.get("vtt_filename"),
        "vtt_download_url": job.get("vtt_download_url"),
        "nextcloud_path": job.get("nextcloud_path"),
        "pdf_download_url": job.get("pdf_download_url"),
        "docx_download_url": job.get("docx_download_url"),
        "template_id": resolved_tpl_id,
        "template_name": resolved_tpl_name,
        "speakers": speakers,
        "cues": cues,
        "minutes": job.get("minutes"),
    }

    surface: Dict[str, Any] = {
        "version": "1.0",
        "surfaceId": f"plaud-canvas-{job_id}",
        "catalogId": "plaud-a2ui-v1",
        "job_id": job_id,
        "mode": mode,
        "template_id": resolved_tpl_id,
        "template_name": resolved_tpl_name,
        "root": "root",
        "components": components,
        "dataModel": data_model,
    }

    if mode == "minutes":
        enriched = enrich_minutes_data(job.get("minutes_data") or job.get("minutes") or {})
        data_model["minutes"] = enriched
        data_model["minutes_data"] = enriched
        data_model["pdf_filename"] = job.get("pdf_filename")
        data_model["docx_filename"] = job.get("docx_filename")
        surface["minutes_data"] = enriched
        surface["pdf_download_url"] = job.get("pdf_download_url")
        surface["docx_download_url"] = job.get("docx_download_url")

    return surface
