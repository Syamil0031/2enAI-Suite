"""
Pure deterministic transcript parsers, quality gate checker, and XML escaping helper
extracted from ai-service/main.py & pdf_generator.py as Wave 1C for rust-anything.
"""

import html
import json
import re
from collections import Counter
from typing import Any, Dict, List, Optional, Tuple


def parse_vtt(vtt_text: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Parses WebVTT subtitles into full text and structured segments."""
    lines = vtt_text.splitlines()
    segments: List[Dict[str, Any]] = []
    text_lines: List[str] = []
    time_pattern = re.compile(r'(\d{2}:)?(\d{2}):(\d{2})[.,](\d{3})\s*-->\s*(\d{2}:)?(\d{2}):(\d{2})[.,](\d{3})')

    def time_to_sec(h: Optional[str], m: str, s: str, ms: str) -> float:
        hours = int(h.rstrip(':')) if h else 0
        return hours * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0

    current_start: Optional[float] = None
    current_end: Optional[float] = None
    current_cue_text: List[str] = []

    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith('WEBVTT') or stripped.startswith('NOTE'):
            continue
        m = time_pattern.search(stripped)
        if m:
            if current_cue_text and current_start is not None:
                seg_text = ' '.join(current_cue_text).strip()
                if seg_text:
                    segments.append({'start': current_start, 'end': current_end, 'text': seg_text})
                    text_lines.append(seg_text)
                current_cue_text = []
            h1, m1, s1, ms1, h2, m2, s2, ms2 = m.groups()
            current_start = time_to_sec(h1, m1, s1, ms1)
            current_end = time_to_sec(h2, m2, s2, ms2)
        elif current_start is not None:
            vm = re.match(r'<v(?:\.[\w\-]+)?\s+([^>]+)>(.*)', stripped)
            if vm:
                spk = vm.group(1).strip()
                rest = re.sub(r'<[^>]+>', '', vm.group(2)).strip()
                clean_line = f"{spk}: {rest}"
            else:
                clean_line = re.sub(r'<[^>]+>', '', stripped)
            current_cue_text.append(clean_line)

    if current_cue_text and current_start is not None:
        seg_text = ' '.join(current_cue_text).strip()
        if seg_text:
            segments.append({'start': current_start, 'end': current_end, 'text': seg_text})
            text_lines.append(seg_text)

    return '\n'.join(text_lines), segments


def parse_json_transcript(json_text: str) -> Tuple[str, List[Dict[str, Any]]]:
    """Parses JSON transcripts containing text and/or segments array."""
    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise ValueError("Invalid JSON transcript") from exc
    if not isinstance(data, dict):
        raise ValueError("JSON transcript root must be an object")
    full_text = data.get("text", "") or data.get("transcript", "")
    raw_segs = data.get("segments", [])
    segments: List[Dict[str, Any]] = []

    for s in raw_segs:
        start_v = float(s.get("start", s.get("startSeconds", 0.0)))
        end_v = float(s.get("end", s.get("endSeconds", 0.0)))
        seg_text = s.get("text", "").strip()
        if seg_text:
            segments.append({"start": start_v, "end": end_v, "text": seg_text})

    if not full_text and segments:
        full_text = "\n".join([s["text"] for s in segments])

    return full_text, segments


def check_transcript_quality(transcript_text: Optional[str]) -> Tuple[int, str]:
    """
    Pure quality gate returning (0, clean_text) on success or (http_status_code, detail_message) on failure.
    """
    clean = (transcript_text or "").strip()
    if not clean:
        return (400, "Kandungan transkrip atau audio kosong. Tiada percakapan dapat diproses.")

    words = clean.split()
    if len(words) < 15:
        return (
            422,
            f"Transkrip terlalu pendek ({len(words)} perkataan). Audio mungkin tidak mengandungi percakapan yang jelas, "
            f"terlalu bising, atau terlalu singkat untuk dijana minit mesyuarat. Sila cuba audio yang lebih panjang atau lebih jelas.",
        )

    sentences = [s.strip().lower() for s in re.split(r'[.!?\u3002]+', clean) if len(s.strip()) > 10]
    if len(sentences) >= 5:
        sent_counts = Counter(sentences)
        most_common_count = sent_counts.most_common(1)[0][1] if sent_counts else 0
        repetition_ratio = most_common_count / len(sentences) if sentences else 0.0
        if repetition_ratio > 0.4:
            return (
                422,
                f"Transkrip didapati mengandungi ayat berulang secara berlebihan ({repetition_ratio:.0%} pengulangan). "
                f"Ini lazimnya berlaku apabila audio mengandungi muzik latar, kesunyian panjang, atau bunyi bising tanpa suara manusia. "
                f"Sila semak kualiti fail audio dan cuba semula.",
            )
    return (0, clean)


def escape_xml(val: Optional[str]) -> str:
    """Safely escapes text for ReportLab Paragraph XML parsing."""
    if val is None:
        return ""
    return html.escape(str(val).strip())
# >>> rust-anything: transcript-parsers-rs is on. `rust-anything disable ./rust/transcript-parsers-rs` removes this block.
def _rust_anything_transcript_parsers_rs():
    import importlib, os, sys
    mode = os.environ.get("RUST_ANYTHING_MODE")
    if mode == "old" or os.environ.get("RUST_ANYTHING_UNIT_TRANSCRIPT_PARSERS") == "original":
        return
    at = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "./rust/transcript-parsers-rs/python"))
    sys.path.insert(0, at)
    try:
        native = importlib.import_module("transcript_parsers_rs")
    except ImportError:
        if mode == "new":
            raise
        return
    finally:
        sys.path.remove(at)
    globals().update({name: getattr(native, name) for name in ["parse_vtt", "parse_json_transcript", "check_transcript_quality", "escape_xml"]})


_rust_anything_transcript_parsers_rs()
del _rust_anything_transcript_parsers_rs
# <<< rust-anything: transcript-parsers-rs
