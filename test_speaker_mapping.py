"""
Unit & integration tests for Speaker Mapping & Bulk Rename on A2UI Canvas.
Covers:
- sanitize_speaker_name & VTT round-trip (segments_to_cues <-> cues_to_vtt)
- Name (Role) parsing, merge 2 speakers -> 1, and VTT without speaker labels
- extract_all_explicit_speakers & grounding.index_transcript_lines compatibility
- main.py chair_label guard (no double parentheses or 'Pengerusi (Pengerusi)')
- a2ui-canvas.js RSI speaker isolation & Speaker Mapping UI hooks
"""

import os
import sys
import unittest

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AI_SERVICE_DIR = os.path.join(BASE_DIR, "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

import canvas_a2ui  # noqa: E402
import grounding  # noqa: E402
import main as ai_main  # noqa: E402


class TestSpeakerMapping(unittest.TestCase):
    def test_sanitize_speaker_name_strips_vtt_breaking_chars(self):
        self.assertEqual(
            canvas_a2ui.sanitize_speaker_name("Encik: <Ahmad>\r\n (Pengerusi)"),
            "Encik Ahmad (Pengerusi)",
        )
        self.assertEqual(canvas_a2ui.sanitize_speaker_name("   :::  <>  "), "")
        long_name = "A" * 120
        self.assertEqual(len(canvas_a2ui.sanitize_speaker_name(long_name)), 80)

    def test_vtt_round_trip_with_role_and_special_chars(self):
        segments = [
            {"start": 0.0, "end": 4.2, "speaker": "Encik Ahmad (Pengerusi)", "text": "Selamat pagi semua."},
            {"start": 4.5, "end": 8.0, "speaker": "Puan: <Siti>", "text": "Laporan siap."},
        ]
        cues = canvas_a2ui.segments_to_cues(segments)
        self.assertEqual(cues[0]["speaker"], "Encik Ahmad (Pengerusi)")
        self.assertEqual(cues[1]["speaker"], "Puan Siti")

        vtt = canvas_a2ui.cues_to_vtt(cues)
        self.assertTrue(vtt.startswith("WEBVTT\n"))
        self.assertIn("Encik Ahmad (Pengerusi): Selamat pagi semua.", vtt)
        self.assertIn("Puan Siti: Laporan siap.", vtt)
        self.assertNotIn("<Siti>", vtt)

    def test_segments_to_cues_parses_spaced_speaker_with_role_from_text(self):
        segments = [
            {"start": 0.0, "end": 3.0, "text": "Encik Ahmad (Pengerusi): Kita mulakan mesyuarat."},
            {"start": 3.5, "end": 6.0, "text": "Nota: Ini bukan nama penutur."},
        ]
        cues = canvas_a2ui.segments_to_cues(segments)
        self.assertEqual(cues[0]["speaker"], "Encik Ahmad (Pengerusi)")
        self.assertEqual(cues[0]["text"], "Kita mulakan mesyuarat.")
        self.assertEqual(cues[1]["speaker"], "Speaker_1")
        self.assertEqual(cues[1]["text"], "Nota: Ini bukan nama penutur.")

    def test_vtt_without_speaker_labels_graceful_degradation(self):
        segments = [
            {"start": 0.0, "end": 2.5, "text": "Tiada label penutur di sini."},
            {"start": 2.6, "end": 5.0, "speaker": "", "text": "Baris kedua juga kosong."},
        ]
        cues = canvas_a2ui.segments_to_cues(segments)
        self.assertEqual(cues[0]["speaker"], "Speaker_1")
        self.assertEqual(cues[1]["speaker"], "Speaker_1")
        vtt = canvas_a2ui.cues_to_vtt(cues)
        self.assertIn("Speaker_1: Tiada label penutur di sini.", vtt)

    def test_bulk_rename_and_merge_two_speakers(self):
        cues = canvas_a2ui.segments_to_cues([
            {"start": 0.0, "end": 2.0, "speaker": "Speaker_1", "text": "Selamat pagi."},
            {"start": 2.5, "end": 5.0, "speaker": "Speaker_2", "text": "Baik tuan."},
            {"start": 5.5, "end": 8.0, "speaker": "Speaker_3", "text": "Saya sambung bentang."},
        ])
        # Simulate merging Speaker_1 and Speaker_3 into "Encik Ahmad (Pengerusi)"
        for c in cues:
            if c["speaker"] in ("Speaker_1", "Speaker_3"):
                c["speaker"] = "Encik Ahmad (Pengerusi)"
        unique_speakers = sorted({c["speaker"] for c in cues})
        self.assertEqual(unique_speakers, ["Encik Ahmad (Pengerusi)", "Speaker_2"])
        vtt = canvas_a2ui.cues_to_vtt(cues)
        self.assertEqual(vtt.count("Encik Ahmad (Pengerusi):"), 2)

    def test_main_and_grounding_compatibility_with_role_tags(self):
        vtt = (
            "WEBVTT\n\n"
            "00:00:00.000 --> 00:00:05.000\n"
            "Encik Ahmad (Pengerusi): Selamat datang kepada semua ahli ke mesyuarat mingguan.\n\n"
            "00:00:05.500 --> 00:00:10.000\n"
            "Puan Siti (Setiausaha): Saya akan menghantar laporan akhir pada hari Jumaat.\n"
        )
        speakers = ai_main.extract_all_explicit_speakers(vtt)
        self.assertIn("Encik Ahmad (Pengerusi)", speakers)
        self.assertIn("Puan Siti (Setiausaha)", speakers)

        indexed_text, lookup = grounding.index_transcript_lines(vtt)
        self.assertIn("[L001] Encik Ahmad (Pengerusi):", indexed_text)
        self.assertEqual(lookup["L001"]["speaker"], "Encik Ahmad (Pengerusi)")
        self.assertEqual(lookup["L002"]["speaker"], "Puan Siti (Setiausaha)")

    def test_chair_label_no_double_parentheses_or_duplicate_pengerusi(self):
        transcript_role = (
            "Encik Ahmad (Pengerusi): Selamat datang kepada semua ahli ke mesyuarat penyelarasan projek.\n"
            "Puan Siti (Setiausaha): Baik, kita akan kemas kini jadual minggu depan.\n"
        )
        raw_json = {
            "title": "Mesyuarat Penyelarasan Projek",
            "metadata": {"tarikh_masa": "Tidak dinyatakan", "tempat_platform": "Tidak dinyatakan"},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat ditangguhkan.",
        }
        minutes = ai_main.normalize_sv_minutes_pipeline(raw_json, transcript_role)
        joined_ucapan = " ".join(minutes.ucapan_pengerusi)
        self.assertNotIn("((", joined_ucapan)
        self.assertNotIn("(Pengerusi))", joined_ucapan)
        self.assertIn("Pengerusi (Encik Ahmad)", joined_ucapan)

        # Case 2: Turn 1 speaker is literally "Pengerusi"
        transcript_plain_chair = (
            "Pengerusi: Selamat datang kepada semua ahli ke mesyuarat penyelarasan projek.\n"
        )
        minutes2 = ai_main.normalize_sv_minutes_pipeline(raw_json, transcript_plain_chair)
        joined_ucapan2 = " ".join(minutes2.ucapan_pengerusi)
        self.assertNotIn("Pengerusi (Pengerusi)", joined_ucapan2)
        self.assertIn("Pengerusi ", joined_ucapan2)

    def test_canvas_js_contains_speaker_mapping_and_rsi_isolation(self):
        js_path = os.path.join(AI_SERVICE_DIR, "static", "a2ui-canvas.js")
        with open(js_path, "r", encoding="utf-8") as f:
            js_src = f.read()
        for token in (
            "cuesToVttTextOnly",
            "bulkRenameSpeaker",
            "undoSpeakerRename",
            "toggleSpeakerSample",
            "renderPanelPreserveScroll",
            "speakerUndoStack",
            "activeSampleSpeaker",
            "Pemetaan Penutur",
            "Dengar Sampel",
            "Batal Tukar Nama",
        ):
            self.assertIn(token, js_src, f"Missing expected token in a2ui-canvas.js: {token}")
        self.assertIn("const currentVtt = cuesToVttTextOnly(cuesState);", js_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
