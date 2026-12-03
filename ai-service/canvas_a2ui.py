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
from typing import Any, Dict, List, Optional
from uuid import uuid4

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


def create_minutes_canvas_job(
    minutes_dict: Dict[str, Any],
    pdf_download_url: str,
    docx_download_url: Optional[str] = None,
    source_audio_path: Optional[str] = None,
    segments: Optional[List[Dict[str, Any]]] = None,
    source_filename: Optional[str] = None,
) -> Dict[str, Any]:
    job_id = uuid4().hex[:12]
    audio_copy = persist_job_audio(job_id, source_audio_path)
    resolved_source_name = (
        os.path.basename(str(source_filename).strip())
        if source_filename
        else (os.path.basename(source_audio_path) if source_audio_path else None)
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
        "minutes": minutes_dict,
        "pdf_download_url": pdf_download_url,
        "docx_download_url": docx_download_url,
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

    return {
        "version": "1.0",
        "surfaceId": f"plaud-canvas-{job_id}",
        "catalogId": "plaud-a2ui-v1",
        "job_id": job_id,
        "mode": mode,
        "root": "root",
        "components": components,
        "dataModel": {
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
            "speakers": speakers,
            "cues": cues,
            "minutes": job.get("minutes"),
        },
    }
