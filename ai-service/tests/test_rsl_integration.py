"""Integration tests for RSL <-> RSI hooks in ai-service (fail-open, KV-cache guard, grounding stats, DOCX validation)."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from unittest.mock import patch

import docx
from fastapi.testclient import TestClient

AI_ROOT = Path(__file__).resolve().parent.parent
if str(AI_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_ROOT))

import grounding
import main as ai_main


def test_grounding_stats_out_populates_without_breaking_signature() -> None:
    indexed_lines = {
        "L001": {"speaker": "Pengerusi", "text": "Mesyuarat bersetuju meluluskan pelan kerja ini."},
        "L002": {"speaker": "Ali", "text": "Saya sudah menukar konfigurasi pelayan minggu lepas."},
        "L003": {"speaker": "Siti", "text": "Saya akan menghantar laporan akhir kepada pihak pengurusan."},
    }
    parsed = {
        "keputusan_mesyuarat": [
            {"teks": "Meluluskan pelan kerja sebanyak 999 unit.", "line_id": "L001", "quote": "meluluskan pelan kerja ini"},
            {"teks": "Keputusan tanpa baris sah.", "line_id": "L999", "quote": "tiada"},
        ],
        "tindakan_susulan": [
            {"who": "Ali", "what": "Menukar konfigurasi pelayan", "when": "Tidak dinyatakan", "line_id": "L002", "quote": "sudah menukar konfigurasi pelayan"},
            {"who": "Siti", "what": "Menghantar laporan akhir", "when": "30 Disember 2030", "line_id": "L003", "quote": "menghantar laporan akhir"},
        ],
    }

    # Backward-compatible 3-arg call still works
    res_legacy = grounding.ground_minutes_output(parsed, indexed_lines, None)
    assert len(res_legacy["tindakan_susulan"]) == 1

    # New optional stats_out populates rejection counts
    stats: dict[str, int] = {}
    res = grounding.ground_minutes_output(parsed, indexed_lines, None, stats_out=stats)
    assert len(res["keputusan_mesyuarat"]) == 0
    assert stats["rejected_numbers"] == 1
    assert stats["rejected_ungrounded_quotes"] == 1
    assert stats["rejected_past_work"] == 1
    assert stats["rejected_deadlines"] == 1


def test_whisper_prompt_respects_450_char_cap_and_fail_open() -> None:
    # Offline rsi-service (:8002) -> fail-open returns []
    with patch("main.httpx.get", side_effect=Exception("Connection refused")):
        assert ai_main.fetch_rsi_whisper_glossary(timeout=0.5) == []

    long_terms = [f"IstilahRasmiMesyuaratKerajaanKe{i}" for i in range(40)]
    prompt = ai_main.build_whisper_initial_prompt(
        "Transkripsi mesyuarat rasmi Bahasa Melayu.",
        long_terms,
        max_chars=ai_main.RSL_WHISPER_PROMPT_MAX_CHARS,
    )
    assert prompt is not None
    assert len(prompt) <= 450


def test_finalize_feedback_validates_docx_extension_and_size_limit() -> None:
    client = TestClient(ai_main.app)

    # Reject non-.docx extension
    r_bad_ext = client.post(
        "/api/v1/minutes/finalize-feedback",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert r_bad_ext.status_code == 400

    # Reject > 10MB file
    oversized = b"0" * (ai_main.MAX_FINALIZE_DOCX_BYTES + 10)
    r_too_big = client.post(
        "/api/v1/minutes/finalize-feedback",
        files={"file": ("huge.docx", oversized, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert r_too_big.status_code == 413

    # Valid .docx fails open cleanly even if :8001/:8002 are offline
    buf = io.BytesIO()
    d = docx.Document()
    d.add_paragraph("Jawatankuasa bersetuju meluluskan pelan pelaksanaan sistem baharu.")
    d.save(buf)
    buf.seek(0)

    with patch("main.httpx.AsyncClient.post", side_effect=Exception("Offline")):
        r_ok = client.post(
            "/api/v1/minutes/finalize-feedback",
            files={"file": ("minit_akhir.docx", buf.read(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"draft_text": "Jawatankuasa setuju lulus pelan.", "topic_summary": "Pelan Sistem Baharu"},
        )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["status"] == "ok"
    assert body["extracted_chars"] > 20
    assert body["rsi_feedback_sent"] is False
    assert body["style_memory_sent"] is False


def test_auto_normalize_vtt_via_rsi_fail_open_and_preserves_vtt() -> None:
    raw_vtt = "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n<v Pengerusi>Kita perlu semak ayor.\n"
    # Offline rsi-service -> fail-open returns original VTT untouched
    with patch("main.httpx.post", side_effect=Exception("Connection refused")):
        assert ai_main.auto_normalize_vtt_via_rsi(raw_vtt, timeout=0.5) == raw_vtt

    # Online rsi-service -> returns normalized VTT preserving timestamps & speaker labels
    expected_vtt = "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n<v Pengerusi>Kita perlu semak air.\n"

    class _FakeResp:
        status_code = 200

        def json(self):
            return {
                "normalized": expected_vtt,
                "applied_rules": [{"from": "ayor", "to": "air"}],
            }

    with patch("main.httpx.post", return_value=_FakeResp()):
        assert ai_main.auto_normalize_vtt_via_rsi(raw_vtt, timeout=1.0) == expected_vtt


def test_sync_segments_with_normalized_vtt_updates_canvas_segments() -> None:
    segs = [
        {"start": 0.0, "end": 2.0, "speaker": "Speaker_1", "text": "Kita semak ayor."},
        {"start": 2.0, "end": 4.0, "text": "Baik terima kasih."},
    ]
    norm_vtt = (
        "WEBVTT\n\n"
        "00:00:00.000 --> 00:00:02.000\n"
        "Speaker_1: Kita semak air.\n\n"
        "00:00:02.000 --> 00:00:04.000\n"
        "Baik terima kasih.\n"
    )
    synced = ai_main._sync_segments_with_normalized_vtt(segs, norm_vtt)
    assert synced[0]["speaker"] == "Speaker_1"
    assert synced[0]["text"] == "Kita semak air."
    assert synced[1]["text"] == "Baik terima kasih."
    # Original list untouched
    assert segs[0]["text"] == "Kita semak ayor."
