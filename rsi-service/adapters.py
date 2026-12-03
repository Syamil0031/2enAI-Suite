"""Format adapters (plain, vtt, ocr_blocks) shared by BOTH /normalize and /learn."""

from __future__ import annotations

import copy
import re
from typing import Any

# WebVTT timestamp cue line, e.g. "00:00:01.000 --> 00:00:04.500 align:start"
_VTT_TIMESTAMP_RE = re.compile(
    r"^\s*(?:\d{2}:)?\d{2}:\d{2}\.\d{3}\s*-->\s*(?:\d{2}:)?\d{2}:\d{2}\.\d{3}(?:\s+.*)?$"
)


def extract_segments(content: Any, fmt: str) -> list[str]:
    """Extract normalizable/learnable text segments for the given format."""
    if fmt == "plain":
        if not isinstance(content, str):
            raise ValueError("For format='plain', content must be a string.")
        return [content]

    if fmt == "vtt":
        if not isinstance(content, str):
            raise ValueError("For format='vtt', content must be a WebVTT string.")
        segments, _ = _parse_vtt(content)
        return segments

    if fmt == "ocr_blocks":
        if not isinstance(content, list):
            raise ValueError("For format='ocr_blocks', content must be a list of block objects.")
        segments: list[str] = []
        for idx, block in enumerate(content):
            if not isinstance(block, dict) or "text" not in block:
                raise ValueError(f"OCR block at index {idx} must be an object with a 'text' field.")
            segments.append(str(block["text"]))
        return segments

    raise ValueError(f"Unsupported format: {fmt!r}. Expected 'plain', 'vtt', or 'ocr_blocks'.")


def reconstruct(content: Any, normalized_segments: list[str], fmt: str) -> Any:
    """Reconstruct the original format with normalized text segments in place."""
    if fmt == "plain":
        return normalized_segments[0] if normalized_segments else ""

    if fmt == "vtt":
        _, template = _parse_vtt(content)
        out_lines: list[str] = []
        seg_idx = 0
        for kind, raw_line in template:
            if kind == "text":
                out_lines.append(normalized_segments[seg_idx])
                seg_idx += 1
            else:
                out_lines.append(raw_line)
        return "\n".join(out_lines)

    if fmt == "ocr_blocks":
        result = copy.deepcopy(content)
        for block, new_text in zip(result, normalized_segments):
            block["text"] = new_text
        return result

    raise ValueError(f"Unsupported format: {fmt!r}")


def _parse_vtt(vtt_text: str) -> tuple[list[str], list[tuple[str, str]]]:
    """
    Parse WebVTT into (cue_text_segments, line_template).
    Preserves WEBVTT header, NOTE/STYLE/REGION blocks, cue identifiers, timestamps, and blank lines.
    """
    lines = vtt_text.splitlines()
    segments: list[str] = []
    template: list[tuple[str, str]] = []

    in_cue_body = False
    in_ignored_block = False

    for line in lines:
        stripped = line.strip()

        if stripped == "":
            in_cue_body = False
            in_ignored_block = False
            template.append(("meta", line))
            continue

        if stripped.startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            in_cue_body = False
            in_ignored_block = stripped.startswith(("NOTE", "STYLE", "REGION"))
            template.append(("meta", line))
            continue

        if in_ignored_block:
            template.append(("meta", line))
            continue

        if _VTT_TIMESTAMP_RE.match(line):
            in_cue_body = True
            template.append(("meta", line))
            continue

        if in_cue_body:
            segments.append(line)
            template.append(("text", line))
        else:
            # Cue identifier line (appears immediately before a timestamp line)
            template.append(("meta", line))

    return segments, template
