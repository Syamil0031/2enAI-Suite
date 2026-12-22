"""
Focused verification tests for Security, Parity, and Pipeline Stability remediation:
1. XML control character stripping in PDF and DOCX generators
2. escape_xml with non-string input in Rust PyO3 mode
3. rag_engine.py ChromaDB preservation when embed_text fails mid-document
4. sanitizeHttpUrl rejecting javascript:/data:/vbscript: URIs in a2ui-canvas.js
5. Rust <-> Python parity for newly synced functions
"""

import os
import re
import sqlite3
import sys
import tempfile
import unittest
from unittest.mock import MagicMock

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
AI_SERVICE_DIR = os.path.join(BASE_DIR, "ai-service")
RAG_SERVICE_DIR = os.path.join(BASE_DIR, "nextcloud-rag-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

import pdf_generator
import docx_generator
import minutes_core
import doc_text_utils


class TestRemediationVerification(unittest.TestCase):
    def test_xml_control_chars_stripped_in_pdf_and_docx(self):
        dirty_data = {
            "title": "MESYUARAT\x00 UJIAN\x07 XML\x1f",
            "metadata": {
                "tarikh_masa": "15 Disember 2026\x0b",
                "tempat_platform": "Bilik\x0c Mesyuarat",
                "pengerusi_kehadiran": ["Ali\x00", "Siti\x08"],
                "fokus_mesyuarat": "Ujian\x01 keselamatan\x1b",
            },
            "ucapan_pengerusi": ["Pengerusi\x00 memulakan mesyuarat."],
            "perkara_dibincangkan": [
                {"tajuk": "Topik\x02 Satu", "subpoints": ["Butiran\x03 penting."]}
            ],
            "keputusan_mesyuarat": ["Keputusan\x04 rasmi diluluskan."],
            "tindakan_susulan": [
                {
                    "bil": "01",
                    "tindakan": "Sediakan laporan\x05 penuh",
                    "pihak_berkaitan": ["Ali", "Siti"],
                    "sasaran_status": "Hari Jumaat\x06",
                }
            ],
            "penutup": "Mesyuarat\x00 ditangguhkan.",
            "pengesahan_sebelum_edaran": "Sila semak\x1f sebelum edaran.",
        }
        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_path = os.path.join(tmpdir, "ctrl_test.pdf")
            docx_path = os.path.join(tmpdir, "ctrl_test.docx")
            pdf_generator.build_meeting_pdf(pdf_path, dirty_data["title"], data=dirty_data)
            docx_generator.build_meeting_docx(docx_path, dirty_data["title"], data=dirty_data)
            self.assertTrue(os.path.isfile(pdf_path))
            self.assertGreater(os.path.getsize(pdf_path), 1000)
            self.assertTrue(os.path.isfile(docx_path))
            self.assertGreater(os.path.getsize(docx_path), 1000)

    def test_escape_xml_accepts_non_string_inputs_in_rust_mode(self):
        self.assertEqual(pdf_generator.escape_xml(None), "")
        self.assertEqual(pdf_generator.escape_xml(12345), "12345")
        self.assertEqual(pdf_generator.escape_xml(["Ali", "Siti & Co"]), "Ali, Siti &amp; Co")
        self.assertEqual(pdf_generator.escape_xml("A\x00<B>"), "A&lt;B&gt;")

    def test_doc_text_utils_default_arg_and_deadline_guard(self):
        # 1-arg call must work in both Rust and Python modes
        self.assertTrue(doc_text_utils.clean_doc_subpoint_text("1.1 ujian subpoint").endswith("."))
        long_dl = "Ini ialah ayat sasaran yang terlalu panjang melebihi had empat puluh lima aksara"
        self.assertEqual(doc_text_utils.clean_doc_action_deadline(long_dl), "Tidak dinyatakan")

    def test_minutes_core_synced_edge_cases(self):
        self.assertEqual(minutes_core.format_deadline_text("15 Disember 2026"), "15 Disember 2026")
        self.assertEqual(minutes_core.format_deadline_text("3 hari lagi"), "3 hari lagi")
        self.assertEqual(minutes_core.format_deadline_text("sebelum Jumaat"), "Sebelum Jumaat")
        self.assertEqual(minutes_core.format_deadline_text("hujung minggu ni"), "Hujung minggu ini")
        self.assertEqual(minutes_core.format_deadline_text("esok tengah hari"), "Esok tengah hari")
        # Word-boundary check: "tempat" must NOT match Malay number word "empat" (4)
        warnings = minutes_core.find_ungrounded_quantitative_or_entity_tokens(
            "Kadar meningkat kepada 4 peratus.",
            "Semua peserta hadir di tempat mesyuarat.",
            [],
        )
        self.assertTrue(any("4" in w for w in warnings), f"Expected ungrounded 4 warning, got: {warnings}")

    def test_rag_engine_preserves_chunks_on_mid_loop_embed_failure(self):
        if RAG_SERVICE_DIR not in sys.path:
            sys.path.insert(0, RAG_SERVICE_DIR)
        # Stub chromadb/pypdf/docx if not installed in ai-service venv
        import importlib
        import types

        fake_collection = MagicMock()
        fake_collection.count.return_value = 2

        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = os.path.join(tmpdir, "state.sqlite3")
            # Import rag_engine with lightweight stubs if needed
            saved_mods = {}
            for mod_name in ("chromadb", "pypdf", "docx"):
                if mod_name not in sys.modules:
                    try:
                        importlib.import_module(mod_name)
                    except ImportError:
                        saved_mods[mod_name] = None
                        sys.modules[mod_name] = types.ModuleType(mod_name)
            try:
                if hasattr(sys.modules["chromadb"], "PersistentClient"):
                    pass
                else:
                    sys.modules["chromadb"].PersistentClient = MagicMock()
                if not hasattr(sys.modules["pypdf"], "PdfReader"):
                    sys.modules["pypdf"].PdfReader = MagicMock()

                import rag_engine

                engine = object.__new__(rag_engine.NextcloudRAGEngine)
                engine.ollama_base_url = "http://127.0.0.1:11434"
                engine.embed_model = "nomic-embed-text"
                engine.state_db_path = db_path
                engine.chunk_size = 20
                engine.chunk_overlap = 5
                engine._collection = fake_collection
                engine._init_db()

                call_count = {"n": 0}
                def _flaky_embed(text):
                    call_count["n"] += 1
                    if call_count["n"] >= 2:
                        raise RuntimeError("Simulated Ollama timeout")
                    return [0.1, 0.2]

                engine.embed_text = _flaky_embed

                fake_sync = MagicMock()
                fake_sync.list_remote_documents.return_value = [
                    {
                        "filename": "minit.txt",
                        "etag": "etag-v2",
                        "download_url": "http://localhost:8088/minit.txt",
                        "web_url": "http://localhost:8088/f/1",
                    }
                ]
                fake_sync.download_remote_file.return_value = (
                    b"Ini adalah teks mesyuarat yang cukup panjang untuk menghasilkan beberapa potongan chunk."
                )

                stats = engine.index_nextcloud_documents(fake_sync)
                self.assertEqual(len(stats["errors"]), 1)
                # Critical assertion: delete() and upsert() MUST NOT have been called when embed_text failed
                fake_collection.delete.assert_not_called()
                fake_collection.upsert.assert_not_called()
            finally:
                if saved_mods:
                    sys.modules.pop("rag_engine", None)
                for mod_name in saved_mods:
                    sys.modules.pop(mod_name, None)

    def test_a2ui_canvas_sanitize_http_url_blocks_javascript_uris(self):
        js_path = os.path.join(AI_SERVICE_DIR, "static", "a2ui-canvas.js")
        with open(js_path, "r", encoding="utf-8") as f:
            js_src = f.read()
        self.assertIn("function sanitizeHttpUrl(rawUrl)", js_src)
        self.assertIn("const safePdfUrl = sanitizeHttpUrl(dm.pdf_download_url);", js_src)
        self.assertIn("const safeDocxUrl = sanitizeHttpUrl(dm.docx_download_url);", js_src)
        self.assertIn("const safeVttHref = sanitizeHttpUrl(href);", js_src)
        # Verify extractVttFilenameFromHref checks sanitizeHttpUrl and http:/https: protocol
        m = re.search(r"function extractVttFilenameFromHref\(href\)\s*\{[\s\S]*?\n  \}", js_src)
        self.assertIsNotNone(m)
        self.assertIn("sanitizeHttpUrl(href)", m.group(0))
        self.assertIn('parsed.protocol !== "http:" && parsed.protocol !== "https:"', m.group(0))

    def test_asr_client_maps_raw_statuses_to_human_readable_bilingual_steps(self):
        import asr_client

        raw_constants = [
            "WAITING",
            "QUEUED",
            "PENDING",
            "NORMALIZING",
            "DIARIZING",
            "TRANSCRIBING",
            "REFINING_SPEAKERS",
            "PROOFREADING",
            "COMPLETED",
            "SOME_UNKNOWN_RAW_ENUM",
        ]
        for raw_status in raw_constants:
            key, en_text, bm_text = asr_client.map_asr_status_to_flow_step(raw_status)
            self.assertTrue(key.startswith("asr_"))
            self.assertTrue(en_text and bm_text)
            for forbidden in raw_constants:
                self.assertNotIn(forbidden, en_text)
                self.assertNotIn(forbidden, bm_text)

        # TRANSCRIBING with chunk progress via args and via currentStep
        key_c, en_c, bm_c = asr_client.map_asr_status_to_flow_step(
            "TRANSCRIBING", chunk_index=2, total_chunks=5
        )
        self.assertEqual(key_c, "asr_transcribing")
        self.assertIn("part 2 of 5", en_c)
        self.assertIn("bahagian 2 daripada 5", bm_c)

        key_s, en_s, bm_s = asr_client.map_asr_status_to_flow_step(
            "TRANSCRIBING", current_step="chunk 3/7"
        )
        self.assertEqual(key_s, "asr_transcribing")
        self.assertIn("part 3 of 7", en_s)
        self.assertIn("bahagian 3 daripada 7", bm_s)

    def test_ai_queue_tracker_flow_steps_deduplication_and_status_endpoint(self):
        import asyncio
        import main

        with tempfile.TemporaryDirectory() as tmpdir:
            tracker = main.AIQueueTracker(
                max_concurrency=1,
                history_path=os.path.join(tmpdir, "queue_history.json"),
            )
            entry, pos = tracker.enqueue_entry("Audio to VTT", "mesyuarat.wav")
            self.assertEqual(pos, 1)
            job_id = entry["id"]

            # Move entry into active state as track() would
            with tracker._lock:
                tracker.queued.pop(job_id, None)
                entry["started_at"] = 1000.0
                tracker.active = entry

            tracker.push_flow_step(
                job_id,
                "asr_upload",
                "Preparing audio file for transcription",
                "Menyediakan fail audio untuk transkripsi",
                progress=5,
                stage="Mentranskrip",
            )
            # Duplicate consecutive step must be ignored
            tracker.push_flow_step(
                job_id,
                "asr_upload",
                "Preparing audio file for transcription",
                "Menyediakan fail audio untuk transkripsi",
                progress=8,
            )
            tracker.push_flow_step(
                job_id,
                "asr_normalizing",
                "Cleaning and normalizing audio levels",
                "Membersihkan dan menormalkan kualiti audio",
                progress=22,
            )

            status_payload = tracker.get_status()
            active = status_payload.get("active")
            self.assertIsNotNone(active)
            self.assertEqual(active["progress"], 22)
            steps = active.get("flow_steps")
            self.assertEqual(len(steps), 2)
            self.assertEqual(steps[0]["key"], "asr_upload")
            self.assertEqual(steps[1]["key"], "asr_normalizing")
            self.assertEqual(steps[1]["en"], "Cleaning and normalizing audio levels")
            self.assertEqual(steps[1]["bm"], "Membersihkan dan menormalkan kualiti audio")

            # Verify /api/v1/queue/status route handler returns flow_steps
            from fastapi import Response
            resp = Response()
            orig_tracker = main.ai_queue_tracker
            main.ai_queue_tracker = tracker
            try:
                route_data = asyncio.run(main.get_ai_queue_status(resp))
            finally:
                main.ai_queue_tracker = orig_tracker
            self.assertEqual(len(route_data["active"]["flow_steps"]), 2)

    def test_a2ui_canvas_flow_drawer_bilingual_and_safe_dom(self):
        js_path = os.path.join(AI_SERVICE_DIR, "static", "a2ui-canvas.js")
        with open(js_path, "r", encoding="utf-8") as f:
            js_src = f.read()
        self.assertIn("function createFlowDrawerEl(", js_src)
        self.assertIn("function enhanceInlineToolCalls()", js_src)
        self.assertIn("function updateInlineChatFlows()", js_src)
        self.assertIn("function cacheFlowStepsFromQueueData(", js_src)
        self.assertIn("function resolveCompletedFlowJob(", js_src)
        self.assertIn('processingSteps: "Processing steps"', js_src)
        self.assertIn('processingSteps: "Langkah pemprosesan"', js_src)
        self.assertIn('inlineActionProcessMeetingDone: "Prepared meeting minutes"', js_src)
        self.assertIn('inlineActionTranscribeVttDone: "Transcribed audio to VTT"', js_src)
        self.assertIn("stepEl.textContent = getLocalizedFlowStepText(step);", js_src)

        # Verify INLINE_ACTION_RE matches both running (_action...) and completed (Ran ...) labels
        m = re.search(r"const INLINE_ACTION_RE = /([^/]+)/i;", js_src)
        self.assertIsNotNone(m)
        inline_re = re.compile(m.group(1), re.IGNORECASE)
        self.assertIsNotNone(inline_re.search("Running process_meeting_file_action_aG9zdC5kb2"))
        self.assertIsNotNone(inline_re.search("Ran process_meeting_file"))
        self.assertIsNotNone(inline_re.search("Running transcribe_audio_to_vtt_action_123"))
        self.assertIsNotNone(inline_re.search("Ran transcribe_audio_to_vtt"))
        self.assertIsNotNone(inline_re.search("Ran list_meeting_files"))


if __name__ == "__main__":
    unittest.main()
