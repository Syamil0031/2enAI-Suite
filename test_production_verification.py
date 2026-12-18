"""
Production-Grade Verification Test Suite for PLAUD NOTE Clone
Runs cleanly using Python standard library `unittest`.
Tests:
1. Zero Benchmark Overfitting (banned keyword scan & adversarial execution)
2. Strict Transcript Grounding & Anti-Hallucination Guard (unmentioned entities -> 'Tidak dinyatakan')
3. Sparse & Edge-Case Meeting Transcripts (no crashes, valid schema, no filler fabrication)
4. True Non-Blocking Whisper Concurrency (_transcribe_sync materialization & asyncio.to_thread)
5. ReportLab NumberedCanvas Thread-Safety (isolated document state)
6. Malformed JSON Repair & Code Fence Resilience
7. Path Traversal & File Resolution Security
8. End-to-End FastAPI API Contracts & Tool Endpoint Execution
"""

import os
import sys
import json
import tempfile
import unittest
from unittest.mock import MagicMock, patch, AsyncMock

# Ensure ai-service is in sys.path
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
AI_SERVICE_DIR = os.path.join(BASE_DIR, "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

import main
from main import (
    app,
    normalize_sv_minutes_pipeline,
    repair_truncated_json,
    find_target_file,
    _transcribe_sync,
    extract_explicit_speakers,
    SVMeetingMinutes,
)
from pdf_generator import make_numbered_canvas, build_meeting_pdf
from docx_generator import build_meeting_docx
from fastapi import HTTPException
from fastapi.testclient import TestClient

_MODULE_TMP_OUT = None
_MODULE_PATCHERS = []


def setUpModule():
    """Isolate all generated PDF/DOCX test artifacts into a temporary directory."""
    global _MODULE_TMP_OUT, _MODULE_PATCHERS
    _MODULE_TMP_OUT = tempfile.TemporaryDirectory(prefix="test_prod_verif_")
    tmp_pdf_dir = os.path.join(_MODULE_TMP_OUT.name, "generated_pdfs")
    tmp_docx_dir = os.path.join(_MODULE_TMP_OUT.name, "generated_docs")
    os.makedirs(tmp_pdf_dir, exist_ok=True)
    os.makedirs(tmp_docx_dir, exist_ok=True)
    _MODULE_PATCHERS = [
        patch.object(main, "PDF_DIR", tmp_pdf_dir),
        patch.object(main, "DOCX_DIR", tmp_docx_dir),
    ]
    for p in _MODULE_PATCHERS:
        p.start()


def tearDownModule():
    global _MODULE_TMP_OUT, _MODULE_PATCHERS
    for p in reversed(_MODULE_PATCHERS):
        p.stop()
    _MODULE_PATCHERS = []
    if _MODULE_TMP_OUT is not None:
        _MODULE_TMP_OUT.cleanup()
        _MODULE_TMP_OUT = None


class TestBenchmarkOverfittingElimination(unittest.TestCase):
    """Verifies that all benchmark overfitting, keyword branches, and hardcoded names are 100% eliminated."""

    def test_no_banned_benchmark_keywords_in_source(self):
        banned = [
            "websockets", "rm4.85 juta", "capex", "papan pemuka analitik",
            "roas", "18,500", "statement_timeout", "22 jawatan", "99.96 peratus",
            "ujian penembusan", "pdpa", "3,420 tiket", "firdaus", "farhan", "liyana", "roshan", "kevin"
        ]
        target_files = [
            os.path.join(AI_SERVICE_DIR, "main.py"),
            os.path.join(AI_SERVICE_DIR, "pdf_generator.py"),
            os.path.join(AI_SERVICE_DIR, "docx_generator.py"),
        ]
        for fpath in target_files:
            with open(fpath, "r", encoding="utf-8") as f:
                content = f.read().lower()
            for kw in banned:
                self.assertNotIn(
                    kw, content,
                    f"Forbidden benchmark keyword '{kw}' found in {os.path.basename(fpath)}"
                )

    def test_unseen_meeting_with_benchmark_tokens_does_not_output_old_entities(self):
        """
        Adversarial test: An unseen meeting discussing websockets, capex, and pdpa,
        but conducted by Dr. Zulkifli and Prof. Aminah.
        Must NOT leak old hardcoded participants or old benchmark decisions.
        """
        transcript = (
            "Dr. Zulkifli (Pengerusi): Selamat pagi. Hari ini kita bincangkan bajet capex makmal penyelidikan "
            "dan seni bina websockets untuk sistem telemetri serta pematuhan keselamatan data.\n"
            "Prof. Aminah: Pasukan saya akan selesaikan audit kod websockets sebelum hari Khamis.\n"
            "Dr. Zulkifli (Pengerusi): Dipersetujui. Mesyuarat ditangguhkan."
        )
        mock_raw_json = {
            "title": "MESYUARAT PENYELIDIKAN TELEMETRI",
            "metadata": {
                "tarikh_masa": "Tidak dinyatakan",
                "tempat_platform": "Bilik Mesyuarat Utama",
                "pengerusi_kehadiran": "Dr. Zulkifli (Pengerusi), Prof. Aminah",
                "fokus_mesyuarat": "Bajet capex dan seni bina telemetri"
            },
            "ucapan_pengerusi": ["Dr. Zulkifli mengalu-alukan kehadiran semua ahli."],
            "perkara_dibincangkan": [
                {"tajuk": "Seni Bina Telemetri", "subpoints": ["Perbincangan mengenai websockets dan bajet capex."]}
            ],
            "keputusan_mesyuarat": ["Persetujuan pelaksanaan audit seni bina telemetri."],
            "tindakan_susulan": [
                {"tindakan": "Selesaikan audit kod websockets", "pihak_berkaitan": "Prof. Aminah", "sasaran_status": "Hari Khamis"}
            ],
            "penutup": "Mesyuarat ditangguhkan."
        }

        result = normalize_sv_minutes_pipeline(mock_raw_json, transcript)
        res_json = json.dumps(result.model_dump(), ensure_ascii=False).lower()

        # Check that none of the old benchmark names appear
        for old_name in ["firdaus", "farhan", "liyana", "roshan", "kevin"]:
            self.assertNotIn(old_name, res_json, f"Old benchmark entity '{old_name}' leaked in output!")

        # Verify correct speakers are retained
        self.assertIn("dr. zulkifli", res_json)
        self.assertIn("prof. aminah", res_json)


class TestStrictTranscriptGrounding(unittest.TestCase):
    """Verifies that unmentioned metadata, speakers, and deadlines fall back to 'Tidak dinyatakan'."""

    def test_hallucinated_assignee_stripped_to_tidak_dinyatakan(self):
        """If the LLM invents a participant who never spoke or appeared in the transcript, ground to 'Tidak dinyatakan'."""
        transcript = (
            "Cik Siti: Saya akan siapkan laporan inventori pejabat sebelum hari Jumaat.\n"
            "Pengerusi: Terima kasih Siti."
        )
        mock_raw_json = {
            "title": "MESYUARAT INVENTORI",
            "metadata": {
                "tarikh_masa": "Tidak dinyatakan",
                "tempat_platform": "Tidak dinyatakan",
                "pengerusi_kehadiran": "Cik Siti, Pengerusi",
                "fokus_mesyuarat": "Inventori pejabat"
            },
            "ucapan_pengerusi": ["Pengerusi memulakan mesyuarat."],
            "perkara_dibincangkan": [{"tajuk": "Inventori", "subpoints": ["Semakan stok pejabat."]}],
            "keputusan_mesyuarat": ["Persetujuan laporan stok."],
            "tindakan_susulan": [
                # Hallucinated person "Tan Sri Richard" who does NOT exist in transcript
                {"tindakan": "Beli bekalan kertas dan fail pejabat", "pihak_berkaitan": "Tan Sri Richard (Pengarah)", "sasaran_status": "Esok"}
            ],
            "penutup": "Mesyuarat selesai."
        }

        result = normalize_sv_minutes_pipeline(mock_raw_json, transcript)
        target_action = None
        for act in result.tindakan_susulan:
            if "bekalan kertas" in act.tindakan.lower():
                target_action = act
                break

        self.assertIsNotNone(target_action)
        self.assertEqual(
            target_action.pihak_berkaitan, "Tidak dinyatakan",
            f"Hallucinated assignee was not grounded! Got: {target_action.pihak_berkaitan}"
        )

    def test_hallucinated_date_and_platform_sanitized(self):
        """Hallucinated year (e.g. 2035) or timezone (e.g. WIB) must fall back to 'Tidak dinyatakan...'."""
        transcript = (
            "Ahmad: Selamat pagi. Kita bincangkan jadual kerja syif minggu hadapan.\n"
            "Bakar: Baik, saya sokong."
        )
        mock_raw_json = {
            "title": "MESYUARAT JADUAL SYIF",
            "metadata": {
                "tarikh_masa": "24 Disember 2035, 10:00 Pagi (WIB)",  # Hallucinated year 2035 and timezone WIB
                "tempat_platform": "Google Meet",                    # Hallucinated platform
                "pengerusi_kehadiran": "Ahmad, Bakar",
                "fokus_mesyuarat": "Jadual kerja syif"
            },
            "ucapan_pengerusi": ["Ahmad memulakan mesyuarat."],
            "perkara_dibincangkan": [{"tajuk": "Jadual", "subpoints": ["Penyelarasan syif."]}],
            "keputusan_mesyuarat": ["Jadual dipersetujui."],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat ditangguhkan."
        }

        result = normalize_sv_minutes_pipeline(mock_raw_json, transcript)
        self.assertIn("tidak dinyatakan", result.metadata.tarikh_masa.lower())
        self.assertIn("tidak dinyatakan", result.metadata.tempat_platform.lower())


class TestSparseAndEdgeCaseTranscripts(unittest.TestCase):
    """Verifies that minimal/sparse meetings parse cleanly and generate valid PDF/DOCX without filler fabrication."""

    def test_minimal_one_turn_transcript(self):
        transcript = "Pengerusi: Mesyuarat dibuka dan ditangguhkan dengan ucapan terima kasih kerana tiada korum."
        mock_raw_json = {
            "title": "",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": ""
        }

        result = normalize_sv_minutes_pipeline(mock_raw_json, transcript)
        self.assertIsInstance(result, SVMeetingMinutes)
        self.assertTrue(len(result.title) > 0)
        self.assertEqual(len(result.tindakan_susulan), 0)

        # Test that PDF and DOCX generation succeed with sparse data
        test_pdf = os.path.join(BASE_DIR, "scratch", "test_sparse.pdf")
        test_docx = os.path.join(BASE_DIR, "scratch", "test_sparse.docx")
        try:
            pdf_out = build_meeting_pdf(test_pdf, result.title, data=result.model_dump())
            self.assertTrue(os.path.exists(pdf_out))
            self.assertGreater(os.path.getsize(pdf_out), 1000)

            docx_out = build_meeting_docx(test_docx, result.title, data=result.model_dump())
            self.assertTrue(os.path.exists(docx_out))
            self.assertGreater(os.path.getsize(docx_out), 1000)
        finally:
            if os.path.exists(test_pdf):
                os.unlink(test_pdf)
            if os.path.exists(test_docx):
                os.unlink(test_docx)


class TestNonBlockingWhisperConcurrency(unittest.TestCase):
    """Verifies that transcription helper _transcribe_sync fully materializes segments and returns clean types."""

    def test_transcribe_sync_signature_and_materialization(self):
        """Mock whisper model transcribe generator to verify full list materialization."""
        class MockSegment:
            def __init__(self, start, end, text):
                self.start = start
                self.end = end
                self.text = text

        class MockInfo:
            duration = 45.5
            language = "ms"

        def mock_gen():
            yield MockSegment(0.0, 3.2, "Selamat pagi semua.")
            yield MockSegment(3.5, 8.0, "Mari kita mulakan perbincangan.")

        mock_model = MagicMock()
        mock_model.transcribe.return_value = (mock_gen(), MockInfo())

        with patch.object(main, "whisper_pipeline", mock_model):
            seg_list, full_text, duration, lang = _transcribe_sync("dummy_path.wav")
            self.assertIsInstance(seg_list, list)
            self.assertEqual(len(seg_list), 2)
            self.assertEqual(seg_list[0]["text"], "Selamat pagi semua.")
            self.assertEqual(full_text, "Selamat pagi semua. Mari kita mulakan perbincangan.")
            self.assertEqual(duration, 45.5)
            self.assertEqual(lang, "ms")


class TestReportLabThreadSafety(unittest.TestCase):
    """Verifies that make_numbered_canvas isolates header_title across document builds."""

    def test_canvas_isolation(self):
        CanvasA = make_numbered_canvas("MESYUARAT STRATEGI PERNIAGAAN")
        CanvasB = make_numbered_canvas("MESYUARAT TEKNIKAL INFRASTRUKTUR")

        self.assertEqual(CanvasA.header_title, "MESYUARAT STRATEGI PERNIAGAAN")
        self.assertEqual(CanvasB.header_title, "MESYUARAT TEKNIKAL INFRASTRUKTUR")

        # Modifying one subclass does not mutate the other
        CanvasA.header_title = "MODIFIED A"
        self.assertEqual(CanvasB.header_title, "MESYUARAT TEKNIKAL INFRASTRUKTUR")


class TestJsonRepairResilience(unittest.TestCase):
    """Verifies repair_truncated_json handles code fences, truncated brackets, and invalid inputs safely."""

    def test_strips_markdown_code_fences(self):
        raw = '```json\n{"title": "MESYUARAT PENGURUSAN", "metadata": {"tarikh_masa": "12 Mac 2026"}}\n```'
        repaired = repair_truncated_json(raw)
        self.assertEqual(repaired.get("title"), "MESYUARAT PENGURUSAN")

    def test_repairs_truncated_braces(self):
        raw = '{"title": "MESYUARAT OPERASI", "metadata": {"fokus_mesyuarat": "Kualiti'
        repaired = repair_truncated_json(raw)
        self.assertIsInstance(repaired, dict)

    def test_graceful_fallback_on_garbage(self):
        raw = "!!! completely not json and cannot be parsed ???"
        repaired = repair_truncated_json(raw)
        self.assertEqual(repaired, {})


class TestPathTraversalSecurity(unittest.TestCase):
    """Verifies that find_target_file rejects directory traversal attempts and handles non-existent queries safely."""

    def test_traversal_blocked(self):
        with self.assertRaises(HTTPException) as ctx:
            find_target_file("../../../../../windows/system32/cmd.exe")
        self.assertEqual(ctx.exception.status_code, 403)

    def test_explicit_nonexistent_file_returns_none(self):
        """Explicit query for a non-existent file should NOT silently fall back to another meeting file."""
        result = find_target_file("completely_non_existent_file_xyz_987654.wav")
        self.assertIsNone(result)


class TestApiContractsAndToolEndpoints(unittest.TestCase):
    """Verifies FastAPI endpoints contracts, status codes, and payload responses."""

    def setUp(self):
        self.client = TestClient(app)

    def test_health_endpoint(self):
        resp = self.client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data.get("status"), "online")
        self.assertIn("whisper_loaded", data)
        self.assertIn("ollama_model", data)

    def test_direct_pdf_generation_tool(self):
        payload = {
            "title": "MESYUARAT KEJURUTERAAN SISTEM",
            "executive_summary": "Ringkasan eksekutif mesyuarat kejuruteraan.",
            "key_discussion_points": ["Isu 1: Prestasi pangkalan data.", "Isu 2: Skala pelayan."],
            "decisions_made": ["Keputusan: Menaik taraf nod pangkalan data."],
            "action_items": [
                {"task": "Laksana penalaan indeks", "assignee": "Ahmad", "deadline": "Jumaat"}
            ]
        }
        resp = self.client.post("/api/v1/tools/generate-pdf", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data.get("success"))
        self.assertIn("pdf_download_url", data)
        filename = data.get("filename")
        generated_path = os.path.join(main.PDF_DIR, filename)
        self.assertTrue(os.path.exists(generated_path))

    def test_direct_docx_generation_tool(self):
        payload = {
            "title": "MESYUARAT STRATEGI PRODUK",
            "executive_summary": "Ringkasan perancangan produk.",
            "key_discussion_points": ["Roadmap suku pertama."],
            "decisions_made": ["Pelancaran ciri baharu."],
            "action_items": [
                {"task": "Sediakan draf pemasaran", "assignee": "Siti", "deadline": "Isnin"}
            ]
        }
        resp = self.client.post("/api/v1/tools/generate-docx", json=payload)
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data.get("success"))
        self.assertIn("docx_download_url", data)
        filename = data.get("filename")
        generated_path = os.path.join(main.DOCX_DIR, filename)
        self.assertTrue(os.path.exists(generated_path))

    def test_process_meeting_tool_with_raw_content(self):
        """Tests /api/v1/tools/process-meeting using raw_content with mocked LLM output."""
        raw_vtt = (
            "WEBVTT\n\n"
            "00:00:01.000 --> 00:00:05.000\n"
            "<v Halim (Ketua Pegawai)>Selamat pagi semua. Hari ini kita semak pelan migrasi sistem.\n\n"
            "00:00:06.000 --> 00:00:10.000\n"
            "<v Zainal>Pasukan saya akan siapkan sandaran data sebelum hari Rabu.\n\n"
            "00:00:11.000 --> 00:00:15.000\n"
            "<v Halim (Ketua Pegawai)>Bagus. Mesyuarat ditangguhkan."
        )
        mock_minutes = SVMeetingMinutes(
            title="MESYUARAT MIGRASI SISTEM",
            executive_summary="Perbincangan migrasi sistem.",
            key_discussion_points=["Semakan sandaran data."],
            decisions_made=["Persetujuan pelan migrasi."],
            action_items=[
                main.ActionItem(task="Siapkan sandaran data", assignee="Zainal", deadline="Hari Rabu", status="Pending")
            ],
            metadata=main.MeetingMetadata(
                tarikh_masa="Tidak dinyatakan dengan jelas dalam transkrip",
                tempat_platform="Tidak dinyatakan dengan jelas dalam transkrip",
                pengerusi_kehadiran="Halim (Ketua Pegawai), Zainal",
                fokus_mesyuarat="Pelan migrasi sistem"
            ),
            asas_penyediaan="Ringkasan berasaskan transkrip.",
            ucapan_pengerusi=["Halim membuka mesyuarat."],
            perkara_dibincangkan=[
                main.TopicDiscussion(tajuk="Pelan Migrasi", subpoints=["Semakan sandaran data."])
            ],
            keputusan_mesyuarat=["Persetujuan pelan migrasi."],
            tindakan_susulan=[
                main.ActionRow(bil="01", tindakan="Siapkan sandaran data", pihak_berkaitan="Zainal", sasaran_status="Hari Rabu")
            ],
            penutup="Mesyuarat ditangguhkan.",
            pengesahan_sebelum_edaran="Semakan sebelum edaran rasmi."
        )

        import tempfile
        with tempfile.TemporaryDirectory() as tmp_hist_dir:
            isolated_tracker = main.AIQueueTracker(
                max_concurrency=1,
                history_path=os.path.join(tmp_hist_dir, "test_raw_queue_history.json"),
            )
            with patch("main.generate_meeting_minutes_via_ollama", new_callable=AsyncMock) as mock_gen, \
                 patch("main.get_most_recent_file", return_value=None), \
                 patch.object(main, "ai_queue_tracker", isolated_tracker):
                mock_gen.return_value = mock_minutes
                resp = self.client.post("/api/v1/tools/process-meeting", json={
                    "file_name": "",
                    "meeting_title": "MESYUARAT MIGRASI SISTEM",
                    "raw_content": raw_vtt
                })
                self.assertEqual(resp.status_code, 200)
                data = resp.json()
                self.assertIn("pdf_download_url", data)
                self.assertIn("docx_download_url", data)
                self.assertEqual(data.get("title"), "MESYUARAT MIGRASI SISTEM")
                self.assertTrue(data.get("success"))
                self.assertIn("markdown_minutes", data)

    def test_status_phrase_not_extracted_as_action_deadline(self):
        """Verifies that status phrases like 'Setakat hari ini' are not falsely extracted as action deadlines."""
        transcript = (
            "Faridah (IT Operations): Setakat hari ini, 82 peratus staf telah menamatkan latihan.\n"
            "Faridah (IT Operations): Saya pula akan melengkapkan konfigurasi akaun kontraktor.\n"
            "Pengerusi: Terima kasih Faridah."
        )
        mock_raw_json = {
            "title": "MESYUARAT OPERASI IT",
            "metadata": {},
            "ucapan_pengerusi": ["Pengerusi memulakan mesyuarat."],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Melengkapkan konfigurasi akaun kontraktor",
                    "pihak_berkaitan": "Faridah (IT Operations)",
                    "sasaran_status": "Hari ini"
                }
            ],
            "penutup": "Mesyuarat selesai."
        }
        res = main.normalize_sv_minutes_pipeline(mock_raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertEqual(res.tindakan_susulan[0].sasaran_status, "Tidak dinyatakan")

    def test_leading_percentages_and_quantities_preserved_in_subpoints(self):
        """Quantities like 'Sebanyak 28 peratus' and 'Hampir 40 peratus' must never be stripped as list markers."""
        raw_json = {
            "title": "MESYUARAT OPERASI KHIDMAT PELANGGAN",
            "metadata": {},
            "ucapan_pengerusi": ["Pengerusi membuka mesyuarat."],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Penambahbaikan Panduan",
                    "subpoints": [
                        "Sebanyak 28 peratus tiket terpaksa dieskalasikan kepada pasukan kejuruteraan tahap kedua.",
                        "Hampir 40 peratus daripada tiket ciri pengebilan baharu berpunca daripada kekeliruan pengguna.",
                        "40% tiket berjaya diselesaikan dalam masa 1 jam."
                    ]
                }
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, "transkrip")
        subpoints = res.perkara_dibincangkan[0].subpoints
        self.assertEqual(len(subpoints), 3)
        self.assertTrue(subpoints[0].startswith("Sebanyak 28 peratus"), f"Got: {subpoints[0]}")
        self.assertTrue(subpoints[1].startswith("Hampir 40 peratus"), f"Got: {subpoints[1]}")
        self.assertTrue(subpoints[2].startswith("40% tiket"), f"Got: {subpoints[2]}")

    def test_kita_possessive_phrase_polish(self):
        """'artikel panduan kita' must become 'artikel panduan sedia ada', not 'ahli mesyuarat'."""
        raw_json = {
            "title": "MESYUARAT PANDUAN PENGGUNA",
            "metadata": {},
            "ucapan_pengerusi": ["Pengerusi membuka mesyuarat."],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Panduan Pengguna",
                    "subpoints": [
                        "Data mengesahkan bahawa artikel panduan kita masih menggunakan tangkapan skrin lama."
                    ]
                }
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, "transkrip")
        sub = res.perkara_dibincangkan[0].subpoints[0]
        self.assertIn("artikel panduan sedia ada", sub)
        self.assertNotIn("artikel panduan ahli mesyuarat", sub)

    def test_find_target_file_distinct_meetings_no_fallback(self):
        """find_target_file must resolve meeting 07, 08, 09 to distinct files and never fall back on nonexistent query."""
        f07 = main.find_target_file("meeting 07")
        f08 = main.find_target_file("meeting 08")
        f09 = main.find_target_file("meeting 09")

        self.assertIsNotNone(f07)
        self.assertIsNotNone(f08)
        self.assertIsNotNone(f09)
        self.assertIn("meeting_07", os.path.basename(f07))
        self.assertIn("meeting_08", os.path.basename(f08))
        self.assertIn("meeting_09", os.path.basename(f09))
        self.assertNotEqual(f07, f08)
        self.assertNotEqual(f08, f09)
        self.assertNotEqual(f07, f09)

        # Specific query for nonexistent file must return None (ZERO fallback to recent)
        self.assertIsNone(main.find_target_file("nonexistent_special_meeting_query_999"))

    def test_third_person_pronouns_physical_assets_and_focus(self):
        """clean_third_person_pronouns must convert physical assets/nouns + 'kita' into 'syarikat' and clean metadata focus."""
        t1 = main.clean_third_person_pronouns("kecekapan operasi di gudang utama kita")
        self.assertEqual(t1, "kecekapan operasi di gudang utama syarikat")

        t2 = main.clean_third_person_pronouns("pelanggan kita menghadapi kesulitan sistem")
        self.assertEqual(t2, "pelanggan syarikat menghadapi kesulitan sistem")

        # Test in normalize_sv_minutes_pipeline metadata focus
        raw_json = {
            "title": "MESYUARAT OPERASI GUDANG",
            "metadata": {
                "fokus_mesyuarat": "Semakan automasi di gudang utama kita dan pejabat kita"
            },
            "ucapan_pengerusi": ["Pengerusi membuka mesyuarat."],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, "transkrip")
        self.assertIn("gudang utama syarikat", res.metadata.fokus_mesyuarat)
        self.assertIn("pejabat syarikat", res.metadata.fokus_mesyuarat)
        self.assertNotIn("kita", res.metadata.fokus_mesyuarat.lower())

    def test_pending_vs_approved_preservation(self):
        """Decision candidate claiming approval for pending/conditional items must be converted to pending cadangan."""
        transcript = (
            "<v Tuan Zulkepli>Saya sangat bersetuju. Kita boleh laksanakan penyusunan semula rak ABC bulan hadapan "
            "sementara menunggu kelulusan bajet pemasangan konveyor RFID."
        )
        raw_json = {
            "title": "MESYUARAT OPERASI",
            "metadata": {},
            "ucapan_pengerusi": ["Pengerusi membuka mesyuarat."],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [
                "Kelulusan keputusan untuk pemasangan konveyor RFID"
            ],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)
        dec = res.keputusan_mesyuarat[0]
        # Must NOT claim false approval
        self.assertFalse(dec.lower().startswith("kelulusan"))
        self.assertTrue("tertakluk kepada kelulusan" in dec.lower() or "cadangan" in dec.lower() or "menunggu kelulusan" in dec.lower(), f"Got: {dec}")

    def test_decision_scanner_directive_and_approval_turns(self):
        """Transcript decision scanner must capture both agreement turns and directive 'mesti' turns."""
        transcript_m10 = (
            "<v Tuan Zulkepli (Supply Chain Director)>Saya sangat bersetuju. "
            "Kita boleh laksanakan penyusunan semula rak ABC bulan hadapan sementara menunggu kelulusan bajet pemasangan konveyor RFID."
        )
        raw_json_empty = {
            "title": "MESYUARAT BEKALAN",
            "metadata": {},
            "ucapan_pengerusi": ["Pengerusi membuka mesyuarat."],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res_m10 = main.normalize_sv_minutes_pipeline(raw_json_empty, transcript_m10)
        self.assertTrue(len(res_m10.keputusan_mesyuarat) >= 1)
        self.assertIn("penyusunan semula rak ABC", res_m10.keputusan_mesyuarat[0])
        self.assertIn("sementara menunggu kelulusan bajet", res_m10.keputusan_mesyuarat[0])

        transcript_m11 = (
            "<v Aliff (VP of Product & Expansion)>Kalau begitu, kita mesti menghantar "
            "permohonan pendaftaran akaun pedagang serantau minggu ini supaya tidak melewatkan jadual ujian integrasi."
        )
        res_m11 = main.normalize_sv_minutes_pipeline(raw_json_empty, transcript_m11)
        self.assertTrue(len(res_m11.keputusan_mesyuarat) >= 1)
        self.assertIn("Ketetapan pelaksanaan:", res_m11.keputusan_mesyuarat[0])
        self.assertIn("Menghantar permohonan pendaftaran", res_m11.keputusan_mesyuarat[0])

    def test_subpoint_heading_echo_suppression(self):
        """When a subpoint echoes its topic heading and a substantive subpoint exists, the echo is suppressed."""
        raw_json = {
            "title": "MESYUARAT PENYETEMPATAN",
            "metadata": {},
            "ucapan_pengerusi": ["Pengerusi membuka mesyuarat."],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Audit Penyetempatan Antara Muka Pengguna",
                    "subpoints": [
                        "Audit penyetempatan antara muka pengguna serta keperluan format tarikh",
                        "Pelarasan ketinggian baris teks dan saiz fon UI sebanyak 15 peratus bagi pasaran Thailand."
                    ]
                }
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, "transkrip")
        subs = res.perkara_dibincangkan[0].subpoints
        self.assertEqual(len(subs), 1)
        self.assertIn("15 peratus", subs[0])

    def test_get_most_recent_file_depth4_and_max_ctime_mtime(self):
        """get_most_recent_file must scan depth 4 (e.g. uploads/temp/<user>/<file>), sort by max(mtime, ctime), and ignore Downloads."""
        import tempfile
        import time
        with tempfile.TemporaryDirectory() as tmp_uploads, tempfile.TemporaryDirectory() as tmp_downloads:
            user_dir = os.path.join(tmp_uploads, "user123")
            temp_user_dir = os.path.join(tmp_uploads, "temp", "user123")
            os.makedirs(user_dir, exist_ok=True)
            os.makedirs(temp_user_dir, exist_ok=True)

            old_file = os.path.join(user_dir, "old_meeting.vtt")
            with open(old_file, "w", encoding="utf-8") as f:
                f.write("WEBVTT\n\n00:00:01.000 --> 00:00:05.000\n<v A>Old")

            # Set old_file mtime to 1 hour ago
            now = time.time()
            os.utime(old_file, (now - 3600, now - 3600))

            # Create a newly uploaded file in depth-3 subfolder (uploads/temp/user123/new_meeting.vtt)
            # but simulate Windows preserved old mtime (2 hours ago) while ctime is current (now)
            new_file = os.path.join(temp_user_dir, "new_meeting.vtt")
            with open(new_file, "w", encoding="utf-8") as f:
                f.write("WEBVTT\n\n00:00:01.000 --> 00:00:05.000\n<v A>New")
            os.utime(new_file, (now - 7200, now - 7200))

            # Create an even newer file in Downloads that MUST be ignored by get_most_recent_file()
            dl_file = os.path.join(tmp_downloads, "downloads_meeting.vtt")
            with open(dl_file, "w", encoding="utf-8") as f:
                f.write("WEBVTT\n\n00:00:01.000 --> 00:00:05.000\n<v A>Downloads")
            os.utime(dl_file, (now + 3600, now + 3600))

            with patch.object(main, "LIBRECHAT_UPLOADS_DIR", tmp_uploads), \
                 patch.object(main, "DOWNLOADS_DIR", tmp_downloads), \
                 patch.object(main, "BASE_DIR", tmp_uploads), \
                 patch.object(main, "get_latest_librechat_attached_file", return_value=None):
                winner = main.get_most_recent_file()
                self.assertEqual(os.path.abspath(winner), os.path.abspath(new_file))

                # Also verify /api/v1/tools/list-meetings endpoint
                resp = self.client.get("/api/v1/tools/list-meetings")
                self.assertEqual(resp.status_code, 200)
                data = resp.json()
                self.assertGreaterEqual(data["count"], 2)
                self.assertEqual(data["files"][0]["file_name"], "new_meeting.vtt")

    def test_get_most_recent_file_librechat_attachment_boost(self):
        """Re-attaching an older file in LibreChat (same disk mtime/ctime) must beat a newer disk file via LibreChat message timestamp, while a brand-new disk upload newer than msg_ts still wins."""
        import tempfile
        import time
        with tempfile.TemporaryDirectory() as tmp_uploads:
            user_dir = os.path.join(tmp_uploads, "user_abc")
            os.makedirs(user_dir, exist_ok=True)

            older_disk = os.path.join(user_dir, "uuid1__meeting_07_budget.vtt")
            with open(older_disk, "w", encoding="utf-8") as f:
                f.write("WEBVTT\n\n00:00:01.000 --> 00:00:05.000\n<v A>Budget")
            now = time.time()
            os.utime(older_disk, (now - 86400, now - 86400))

            newer_disk = os.path.join(user_dir, "uuid2__meeting_11_localization.vtt")
            with open(newer_disk, "w", encoding="utf-8") as f:
                f.write("WEBVTT\n\n00:00:01.000 --> 00:00:05.000\n<v A>Localization")
            # Give newer_disk a strictly newer mtime than older_disk
            os.utime(newer_disk, (now + 10, now + 10))

            # Case 1: User re-attaches older_disk in a fresh LibreChat message at now + 120
            with patch.object(main, "LIBRECHAT_UPLOADS_DIR", tmp_uploads), \
                 patch.object(main, "BASE_DIR", tmp_uploads), \
                 patch.object(main, "get_latest_librechat_attached_file", return_value=(now + 120, os.path.abspath(older_disk))):
                winner = main.get_most_recent_file()
                self.assertEqual(os.path.abspath(winner), os.path.abspath(older_disk))

            # Case 2: A brand-new file uploaded on disk at now + 300 beats an older LibreChat message at now + 120
            brand_new = os.path.join(user_dir, "uuid3__meeting_12_new.vtt")
            with open(brand_new, "w", encoding="utf-8") as f:
                f.write("WEBVTT\n\n00:00:01.000 --> 00:00:05.000\n<v A>Brand New")
            os.utime(brand_new, (now + 300, now + 300))
            with patch.object(main, "LIBRECHAT_UPLOADS_DIR", tmp_uploads), \
                 patch.object(main, "BASE_DIR", tmp_uploads), \
                 patch.object(main, "get_latest_librechat_attached_file", return_value=(now + 120, os.path.abspath(older_disk))):
                winner2 = main.get_most_recent_file()
                self.assertEqual(os.path.abspath(winner2), os.path.abspath(brand_new))

    def test_no_mari_syarikat_no_action_delegation_leakage_and_sec3_capitalization(self):
        """
        Ensures 'Baiklah, mari kita rumuskan...' never turns into 'mari syarikat' or leaks into Section 2,
        broken delegation fragments ('Reza untuk menghantar...') and future action duplicates are excluded from Section 2,
        Indonesian typos ('kebutuhan', 'pemintaan', 'pembungkasan') are normalized, and Section 3 items are capitalized.
        """
        cleaned_pronoun = main.clean_third_person_pronouns("Baiklah, mari kita rumuskan langkah seterusnya minggu ini.")
        self.assertNotIn("mari syarikat", cleaned_pronoun.lower())
        self.assertNotIn("mari ahli mesyuarat", cleaned_pronoun.lower())

        self.assertEqual(main.clean_common_bm_typos("Kebutuhan dan Pemintaan Pembungkasan"), "Keperluan dan Permintaan Pembungkusan")

        transcript = (
            "<v Aliff (VP of Product & Expansion)>Selamat petang semua. Tujuan mesyuarat hari ini adalah untuk menyelaraskan pelan pelancaran produk kita ke pasaran Indonesia dan Thailand pada suku kedua tahun hadapan.\n"
            "<v Sonia (Localization & UX Lead)>Selamat petang Aliff. Saya telah menyiapkan audit penyetempatan antara muka pengguna serta keperluan format tarikh, alamat, dan mata wang tempatan.\n"
            "<v Sonia (Localization & UX Lead)>Bagi pasaran Indonesia, terjemahan istilah perniagaan dan perakaunan perlu disesuaikan mengikut piawaian tempatan seperti penggunaan istilah Faktur Pajak dan NPWP.\n"
            "<v Sonia (Localization & UX Lead)>Bagi pasaran Thailand pula, selain terjemahan aksara Thai penuh, kita perlu melaraskan ketinggian baris teks dan saiz fon UI sebanyak 15 peratus supaya tanda diakritik tidak terpotong.\n"
            "<v Reza (Solutions Engineering Manager)>Penyedia gerbang pembayaran serantau kita menyokong kedua-dua QRIS dan PromptPay melalui satu API bersepadu, tetapi proses pengesahan akaun pedagang mengambil masa sekitar empat minggu.\n"
            "<v Aliff (VP of Product & Expansion)>Kalau begitu, kita mesti menghantar permohonan pendaftaran akaun pedagang serantau minggu ini supaya tidak melewatkan jadual ujian integrasi.\n"
            "<v Aliff (VP of Product & Expansion)>Baiklah, mari kita rumuskan langkah seterusnya minggu ini. Reza akan memulakan permohonan akaun pedagang serantau dan persediaan infrastruktur AWS Jakarta.\n"
            "<v Sonia (Localization & UX Lead)>Saya akan menghantar glosari istilah perakaunan Indonesia dan spesifikasi pelarasan fon Thai kepada pasukan kejuruteraan pada hari Rabu depan.\n"
            "<v Melissa (Regional Marketing Manager)>Saya pula akan memuktamadkan senarai 35 syarikat peserta program akses awal serantau menjelang hujung bulan ini."
        )
        raw_json = {
            "title": "MESYUARAT PENYETEMPATAN",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Audit Penyetempatan Antara Muka Pengguna dan Keperluan Format Tarikh, Alamat, dan Mata Wang Tempatan",
                    "subpoints": ["Kebutuhan penyetempatan bahasa Indonesia dan Thailand"]
                },
                {
                    "tajuk": "Pemintaan Pendaftaran Akaun Pedagang Serantau",
                    "subpoints": ["Aliff meminta Reza untuk menghantar permohonan pendaftaran akaun pedagang serantau dan persediaan infrastruktur AWS Jakarta"]
                },
                {
                    "tajuk": "Penyediaan Glosari Istilah Perakaunan Indonesia dan Spesifikasi Pelarasan Fon Thai",
                    "subpoints": ["Penyediaan glosari istilah perakaunan Indonesia dan spesifikasi pelarasan fon Thai"]
                },
                {
                    "tajuk": "Pengurusan Senarai Syarikat Peserta Program Akses Awal",
                    "subpoints": ["Melissa meminta untuk mengadakan senarai 35 syarikat peserta program akses awal serantau menjelang hujung bulan ini"]
                }
            ],
            "keputusan_mesyuarat": [
                "menghantar permohonan pendaftaran akaun pedagang serantau minggu ini supaya tidak melewatkan jadual ujian integrasi."
            ],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)
        all_sec2_text = " ".join(sp for p in res.perkara_dibincangkan for sp in p.subpoints)
        self.assertNotIn("mari syarikat", all_sec2_text.lower())
        self.assertNotIn("mari kita rumuskan", all_sec2_text.lower())
        self.assertNotIn("reza untuk menghantar", all_sec2_text.lower())
        self.assertNotIn("menjelang hujung bulan ini", all_sec2_text.lower())
        self.assertIn("Faktur Pajak dan NPWP", all_sec2_text)
        self.assertIn("15 peratus", all_sec2_text)
        self.assertIn("empat minggu", all_sec2_text)

        # Verify Section 3 capitalization & clean_speaker_prefix preservation
        dec0 = main.clean_speaker_prefix(res.keputusan_mesyuarat[0])
        self.assertTrue(dec0[0].isupper(), f"Expected uppercase start for 3.1, got: {dec0}")

    def test_placeholder_leakage_validator_and_delegation_confirmation_dedup(self):
        """
        Verifies Fix 1 & Fix 2:
        1. Prompt placeholder leakage strings and duplicate identical task descriptions are caught and blocked.
        2. Delegation ('Speaker A says Person B will do X on Thursday') + Confirmation ('Person B says report will be ready Thursday evening with Y')
           produces 1 single row owned by Person B (not 2 rows, and never attributed to Speaker A).
        """
        # 1. Direct validator checks
        self.assertTrue(main.is_action_placeholder_leak("Huraian tugas bermula kata kerja tanpa nama atau tarikh"))
        self.assertTrue(main.is_action_placeholder_leak("<FRASA_KERJA_AKTIF_SPESIFIK>"))
        self.assertTrue(main.is_action_placeholder_leak("Isi di sini tanpa nama penutur"))
        self.assertFalse(main.is_action_placeholder_leak("Menghantar laporan audit keselamatan pelayan"))

        ok_leak, reason_leak = main.validate_raw_action_items([
            {"tindakan": "Huraian tugas bermula kata kerja tanpa nama atau tarikh", "pihak_berkaitan": "Puan Marina", "sasaran_status": "Hari Khamis"}
        ])
        self.assertFalse(ok_leak)
        self.assertIn("placeholder_leak", reason_leak)

        ok_dup, reason_dup = main.validate_raw_action_items([
            {"tindakan": "Menyediakan dokumen spesifikasi teknikal", "pihak_berkaitan": "Puan Marina", "sasaran_status": "Hari Khamis"},
            {"tindakan": "Menyediakan dokumen spesifikasi teknikal", "pihak_berkaitan": "Encik Hafiz", "sasaran_status": "Hari Jumaat"},
        ])
        self.assertFalse(ok_dup)
        self.assertIn("duplicate_identical_tasks", reason_dup)

        # 2. End-to-end pipeline check: Placeholder leakage + Chairperson delegation & Assignee confirmation
        transcript = (
            "<v Puan Marina (Head of Engineering)>Selamat pagi semua. Terima kasih kerana menyertai sesi semakan operasi pusat data syarikat.\n"
            "<v Puan Marina (Head of Engineering)>Mari kita rumuskan tugasan minggu ini. Encik Hafiz akan menghantar laporan audit keselamatan pelayan yang dikemas kini pada hari Khamis.\n"
            "<v Encik Hafiz (Security Lead)>Baik Puan Marina, laporan tersebut akan siap pada Khamis petang berserta pelan pemulihan bencana.\n"
            "<v Cik Salina (Systems Architect)>Saya pula akan mengedarkan pekeliling dasar akses rangkaian berpusat menjelang hari Jumaat.\n"
            "<v Puan Marina (Head of Engineering)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        # Simulate LLM copying placeholder instructions into 3 rows (including a false row for Puan Marina)
        raw_json_leaked = {
            "title": "SEMAKAN OPERASI PUSAT DATA",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Huraian tugas bermula kata kerja tanpa nama atau tarikh",
                    "pihak_berkaitan": "Puan Marina (Head of Engineering)",
                    "sasaran_status": "Hari Khamis ini"
                },
                {
                    "tindakan": "Huraian tugas bermula kata kerja tanpa nama atau tarikh",
                    "pihak_berkaitan": "Encik Hafiz (Security Lead)",
                    "sasaran_status": "Hari Khamis petang"
                },
                {
                    "tindakan": "Huraian tugas bermula kata kerja tanpa nama atau tarikh",
                    "pihak_berkaitan": "Cik Salina (Systems Architect)",
                    "sasaran_status": "Hari Jumaat ini"
                }
            ],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json_leaked, transcript)
        # Must produce exactly 2 rows (Encik Hafiz & Cik Salina), ZERO rows for Puan Marina, ZERO placeholder text
        self.assertEqual(len(res.tindakan_susulan), 2, f"Expected 2 action items, got: {res.tindakan_susulan}")
        owners = [a.pihak_berkaitan for a in res.tindakan_susulan]
        self.assertNotIn("Puan Marina (Head of Engineering)", owners)
        self.assertEqual(res.tindakan_susulan[0].pihak_berkaitan, "Encik Hafiz (Security Lead)")
        self.assertIn("laporan audit keselamatan pelayan", res.tindakan_susulan[0].tindakan.lower())
        self.assertIn("berserta pelan pemulihan bencana", res.tindakan_susulan[0].tindakan.lower())
        self.assertEqual(res.tindakan_susulan[0].sasaran_status, "Hari Khamis petang")
        for a in res.tindakan_susulan:
            self.assertNotIn("huraian tugas", a.tindakan.lower())

        # Also verify when LLM outputs two separate non-placeholder rows (one attributed to Speaker A, one to Assignee B)
        raw_json_split_del = {
            "title": "SEMAKAN OPERASI PUSAT DATA",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Menghantar laporan audit keselamatan pelayan yang dikemas kini",
                    "pihak_berkaitan": "Puan Marina (Head of Engineering)",
                    "sasaran_status": "Hari Khamis"
                },
                {
                    "tindakan": "Laporan tersebut akan siap berserta pelan pemulihan bencana",
                    "pihak_berkaitan": "Encik Hafiz (Security Lead)",
                    "sasaran_status": "Hari Khamis petang"
                }
            ],
            "penutup": "Mesyuarat tamat."
        }
        res2 = main.normalize_sv_minutes_pipeline(raw_json_split_del, transcript)
        hafiz_rows = [a for a in res2.tindakan_susulan if "Hafiz" in a.pihak_berkaitan]
        marina_rows = [a for a in res2.tindakan_susulan if "Marina" in a.pihak_berkaitan]
        self.assertEqual(len(marina_rows), 0, f"Delegator Puan Marina should own 0 rows, got: {marina_rows}")
        self.assertEqual(len(hafiz_rows), 1, f"Assignee Encik Hafiz should own exactly 1 merged row, got: {hafiz_rows}")
        self.assertEqual(hafiz_rows[0].sasaran_status, "Hari Khamis petang")

    def test_chronological_topic_segmentation_scoped_facts_neutral_heading_and_sec3_directives(self):
        """
        Verifies Fix 3 & Fix 4:
        - Chronological topic segmentation restores a dropped middle topic.
        - Cross-topic bled facts are moved back to their true chronological topic segment.
        - Ungrounded directional words ('Kenaikan') in headings are replaced with the transcript's neutral framing ('Unjuran').
        - Concrete policy directives ('Mulai bulan depan, semua ... mesti ...') are extracted into Section 3 instead of generic fallback.
        """
        transcript = (
            "<v Puan Marina (VP Operations)>Selamat pagi semua. Terima kasih kerana menyertai sesi semakan prestasi rangkaian suku tahunan dan pengoptimuman infrastruktur syarikat.\n"
            "<v Encik Kamal (Network Lead)>Selamat pagi Puan Marina. Saya sudah menyediakan laporan ketersediaan pelayan bagi suku ketiga.\n"
            "<v Cik Rohana (Infrastructure Manager)>Selamat pagi semua. Saya telah menyusun laporan kos penyelenggaraan pusat data.\n"
            "<v Puan Marina (VP Operations)>Cemerlang. Mari kita mulakan dengan gambaran keseluruhan prestasi rangkaian suku ketiga. Encik Kamal, bagaimanakah kedudukan kapasiti dan ketersediaan kita?\n"
            "<v Encik Kamal (Network Lead)>Kadar ketersediaan rangkaian suku ketiga mencatatkan 99.8 peratus, meningkat 4 peratus berbanding suku sebelumnya.\n"
            "<v Encik Kamal (Network Lead)>Namun, masa tindak balas purata sedikit tertekan kepada 42 milisaat disebabkan peningkatan trafik cawangan.\n"
            "<v Puan Marina (VP Operations)>Cik Rohana, apakah faktor utama di sebalik kenaikan perbelanjaan penyelenggaraan dan sewaan talian yang disebut tadi?\n"
            "<v Cik Rohana (Infrastructure Manager)>Sebahagian besar kenaikan sewaan berpunca daripada pemasangan talian gentian optik baharu di Pulau Pinang dan Kuantan.\n"
            "<v Cik Rohana (Infrastructure Manager)>Selain itu, kos lesen pemantauan awan meningkat 18 peratus kerana langganan modul secara berasingan tanpa kelulusan berpusat.\n"
            "<v Puan Marina (VP Operations)>Kita perlu perketatkan kawalan langganan modul serta-merta. Mulai bulan depan, semua pembelian modul pemantauan melebihi 500 unit mesti melalui kelulusan jabatan kejuruteraan dan keselamatan.\n"
            "<v Encik Kamal (Network Lead)>Dari segi pengurusan tiket insiden teknikal, tempoh penyelesaian purata meningkat daripada 6 jam kepada 9 jam pada suku lepas.\n"
            "<v Encik Kamal (Network Lead)>Terdapat tiga insiden kritikal melibatkan gangguan suis teras yang melebihi tempoh sasaran 4 jam dan masih dalam siasatan.\n"
            "<v Cik Rohana (Infrastructure Manager)>Pasukan sokongan teknikal sedang menyusuli dua daripada vendor perkakasan tersebut yang memerlukan pengesahan log diagnostik sebelum penggantian unit dilepaskan.\n"
            "<v Puan Marina (VP Operations)>Saya minta Encik Kamal dan Cik Rohana pastikan kesemua insiden tertunggak melebihi 4 jam dapat diselesaikan selewat-lewatnya hujung bulan ini.\n"
            "<v Puan Marina (VP Operations)>Bagaimana pula dengan unjuran kapasiti storan untuk suku keempat nanti?\n"
            "<v Encik Kamal (Network Lead)>Peruntukan storan suku keempat adalah sebanyak 120 terabait, terutamanya untuk penggantian kluster arkib dalaman dan penambahan 25 nod sandaran baharu.\n"
            "<v Cik Rohana (Infrastructure Manager)>Kami telah menerima sebut harga daripada tiga pembekal storan dan mendapati sewaan jangka panjang selama tiga tahun dapat mengurangkan kos permulaan sebanyak 40 peratus.\n"
            "<v Puan Marina (VP Operations)>Sila hantar perbandingan kos penuh antara pembelian terus dan sewaan jangka panjang tersebut kepada saya untuk keputusan muktamad.\n"
            "<v Puan Marina (VP Operations)>Terima kasih semua atas kerjasama. Selamat bekerja."
        )
        # Simulate LLM output with:
        # - Dropped middle topic (Topic 3: Pengurusan Tiket Insiden Teknikal missing)
        # - Cross-topic fact bleed (Vendor diagnostic log fact from Topic 3 placed under Topic 2)
        # - Inaccurate directional heading ('Kenaikan Kapasiti Storan Suku Empat' instead of 'Unjuran ... Suku Keempat')
        # - Empty Section 3 decisions
        raw_json = {
            "title": "SEMAKAN PRESTASI RANGKAIAN SUKU TAHUNAN",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Kedudukan Kapasiti dan Ketersediaan Suku Ketiga",
                    "subpoints": [
                        "Kadar ketersediaan rangkaian suku ketiga mencatatkan 99.8 peratus, meningkat 4 peratus berbanding suku sebelumnya"
                    ]
                },
                {
                    "tajuk": "Kenaikan Perbelanjaan Penyelenggaraan dan Sewaan Talian",
                    "subpoints": [
                        "Pasukan sokongan teknikal sedang menyusuli dua daripada vendor perkakasan tersebut yang memerlukan pengesahan log diagnostik sebelum penggantian unit dilepaskan"
                    ]
                },
                {
                    "tajuk": "Kenaikan Kapasiti Storan Suku Empat",
                    "subpoints": [
                        "Peruntukan storan suku keempat adalah sebanyak 120 terabait, terutamanya untuk penggantian kluster arkib dalaman dan penambahan 25 nod sandaran baharu"
                    ]
                }
            ],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)

        # 1. Must have all 4 chronological topics (restoring the dropped middle topic 'Pengurusan Tiket Insiden Teknikal')
        self.assertEqual(len(res.perkara_dibincangkan), 4, f"Expected 4 chronological topics, got: {[p.tajuk for p in res.perkara_dibincangkan]}")
        headings = [p.tajuk for p in res.perkara_dibincangkan]
        self.assertIn("Pengurusan Tiket Insiden Teknikal", headings[2])

        # 2. Cross-topic fact bleed check: vendor log diagnostic fact must NOT be in Topic 2, and MUST be in Topic 3
        topic2_text = " ".join(res.perkara_dibincangkan[1].subpoints)
        topic3_text = " ".join(res.perkara_dibincangkan[2].subpoints)
        self.assertNotIn("log diagnostik", topic2_text.lower())
        self.assertIn("Pulau Pinang dan Kuantan", topic2_text)
        self.assertIn("18 peratus", topic2_text)
        self.assertIn("log diagnostik", topic3_text.lower())
        self.assertIn("6 jam kepada 9 jam", topic3_text)

        # 3. Neutral faithful heading check on Topic 4: 'Kenaikan' replaced with 'Unjuran' and 'Suku Empat' -> 'Suku Keempat'
        self.assertNotIn("kenaikan", headings[3].lower(), f"Ungrounded directional word 'Kenaikan' remained in heading: {headings[3]}")
        self.assertIn("Unjuran", headings[3])
        self.assertIn("Suku Keempat", headings[3])

        # 4. Section 3 decisions must contain concrete policy directives, NOT the generic fallback sentence
        dec_text = " ".join(res.keputusan_mesyuarat)
        self.assertNotIn("persetujuan bersama terhadap perkara yang dibincangkan", dec_text.lower())
        self.assertIn("500 unit mesti melalui kelulusan", dec_text)

    def test_named_assignee_override_no_conversational_filler_and_no_cross_turn_deadline_bleed(self):
        """
        Verifies the 4 generic structural fixes:
        1. Named-assignee override ('Speaker A: Person B akan melancarkan X menjelang hari Jumaat' -> PIC must be Person B, never Speaker A).
        2. Zero conversational filler ('Difahami Tuan', 'Baik Puan', 'Itu satu risiko...', 'Pertama,', 'Mari kita sahkan tindakan susulan')
           or blind 'kita -> ahli mesyuarat' swaps ('sistem pengurusan identiti syarikat', 'pangkalan data utama syarikat') in Section 2.
        3. No cross-turn deadline bleed across two different tasks spoken by the same participant in different turns.
        4. Dropped first topic ('Kita mulakan dengan...') and mid-transcript transition ('Sekarang mari kita bincang tentang...') are captured,
           and meta-filler ('Tindakan susulan telah diwujudkan') is blocked from Section 3.
        """
        # Pronoun check: multi-word system/database + 'kita' -> 'syarikat', never 'ahli mesyuarat'
        p1 = main.clean_third_person_pronouns("dalam sistem pengurusan identiti kita dan pangkalan data utama kita")
        self.assertIn("sistem pengurusan identiti syarikat", p1)
        self.assertIn("pangkalan data utama syarikat", p1)
        self.assertNotIn("ahli mesyuarat", p1)

        transcript = (
            "<v Tuan Hakim (Chief Operations Officer)>Selamat petang semua. Tujuan mesyuarat hari ini adalah untuk menyemak dapatan audit kualiti sistem dan pematuhan piawaian data.\n"
            "<v Amir (System Engineer)>Selamat petang semua. Saya telah menyediakan laporan prestasi aplikasi web serta senarai ralat yang perlu dibaiki.\n"
            "<v Suraya (Infrastructure Manager)>Hai semua, saya membawa status terkini pengurusan akses pengguna dan latihan kakitangan.\n"
            "<v Nadia (Compliance Officer)>Selamat petang Tuan Hakim. Saya telah menyemak polisi penyimpanan rekod pelanggan.\n"
            "<v Tuan Hakim (Chief Operations Officer)>Terima kasih semua. Kita mulakan dengan hasil ujian beban aplikasi yang dijalankan minggu lepas. Amir, apakah penemuan utama yang dikenal pasti?\n"
            "<v Amir (System Engineer)>Secara keseluruhan tiada ralat kritikal ditemui, namun terdapat tiga isu berisiko sederhana dan lima isu berisiko rendah.\n"
            "<v Amir (System Engineer)>Tampalan kod sudah siap di persekitaran pembangunan dan akan dilancarkan ke produksi pada hari Khamis ini selepas ujian regresi selesai.\n"
            "<v Tuan Hakim (Chief Operations Officer)>Bagus. Seterusnya, Suraya, bagaimanakah tahap pematuhan pengesahan pelbagai faktor atau MFA dan kawalan akses dalaman kita?\n"
            "<v Suraya (Infrastructure Manager)>Penggunaan MFA telah mencapai 100 peratus bagi semua akaun e-mel korporat.\n"
            "<v Suraya (Infrastructure Manager)>Namun, dalam semakan akses suku tahunan, kami mendapati terdapat tujuh akaun kontraktor luar yang masih aktif walaupun projek mereka telah tamat bulan lalu.\n"
            "<v Tuan Hakim (Chief Operations Officer)>Itu satu risiko yang perlu ditutup segera. Akaun kontraktor mesti mempunyai tarikh luput automatik dalam sistem pengurusan identiti kita.\n"
            "<v Suraya (Infrastructure Manager)>Ketujuh-tujuh akaun tersebut telah dinyahaktifkan pagi tadi, dan kami sedang mengkonfigurasi polisi tamat tempoh automatik selama 90 hari bagi semua akaun sementara.\n"
            "<v Tuan Hakim (Chief Operations Officer)>Sekarang mari kita bincang tentang pematuhan tatakelola dan tadbir urus data pelanggan. Puan Nadia, apakah jurang utama yang perlu kita tangani?\n"
            "<v Nadia (Compliance Officer)>Pertama, kita perlu mengemas kini notis privasi pada borang pendaftaran pengguna supaya menyatakan dengan jelas tempoh penyimpanan data.\n"
            "<v Nadia (Compliance Officer)>Kedua, di bawah keperluan pelaporan insiden mandatori, kita mesti mempunyai prosedur tindak balas yang mampu menilai dan melaporkan insiden dalam tempoh 72 jam.\n"
            "<v Suraya (Infrastructure Manager)>Dari segi pemadaman data, pangkalan data utama kita sudah menyokong pemadaman lembut, tetapi data log sistem masih menyimpan alamat IP sehingga setahun.\n"
            "<v Tuan Hakim (Chief Operations Officer)>Pastikan juga semua salinan sandaran pangkalan data disulitkan menggunakan piawaian AES-256 dan kunci penyulitan digilirkan setiap enam bulan.\n"
            "<v Suraya (Infrastructure Manager)>Penyulitan AES-256 sudah aktif, dan jadual penggiliran kunci automatik melalui AWS KMS akan diaktifkan hujung minggu ini.\n"
            "<v Tuan Hakim (Chief Operations Officer)>Mari kita sahkan tindakan susulan utama. Amir akan melancarkan tampalan keselamatan API dan skrip pembersihan log menjelang hari Jumaat.\n"
            "<v Amir (System Engineer)>Difahami Tuan. Kedua-duanya akan disahkan melalui imbasan keselamatan semula pada Jumaat petang.\n"
            "<v Nadia (Compliance Officer)>Saya akan menghantar draf teks notis privasi baharu pada hari Selasa depan.\n"
            "<v Suraya (Infrastructure Manager)>Saya pula akan melengkapkan konfigurasi luput akaun kontraktor automatik dan memastikan kadar penyertaan latihan staf mencapai 100 peratus.\n"
            "<v Tuan Hakim (Chief Operations Officer)>Terima kasih semua atas komitmen tinggi. Selamat petang."
        )
        # Simulate buggy LLM output:
        # - Section 3 has meta-filler "Tindakan susulan telah diwujudkan"
        # - Section 4 wrongly attributes Amir's delegated task to delegator Tuan Hakim, and bleeds "Hujung minggu ini" onto Suraya's closing task
        raw_json = {
            "title": "SEMAKAN AUDIT KUALITI SISTEM",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [
                "Tindakan susulan telah diwujudkan"
            ],
            "tindakan_susulan": [
                {
                    "tindakan": "Melancarkan tampalan keselamatan API dan skrip pembersihan log",
                    "pihak_berkaitan": "Tuan Hakim (Chief Operations Officer)",
                    "sasaran_status": "Hari Jumaat"
                },
                {
                    "tindakan": "Melengkapkan konfigurasi luput akaun kontraktor automatik dan memastikan kadar penyertaan latihan staf mencapai 100 peratus",
                    "pihak_berkaitan": "Suraya (Infrastructure Manager)",
                    "sasaran_status": "Hujung minggu ini"
                }
            ],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)

        # 1. Section 2: Must have all 3 chronological topics (including Topic 1 'Hasil Ujian Beban Aplikasi' and Topic 3 'Pematuhan Tatakelola dan Tadbir Urus Data Pelanggan')
        self.assertEqual(len(res.perkara_dibincangkan), 3, f"Expected 3 topics, got: {[p.tajuk for p in res.perkara_dibincangkan]}")
        self.assertIn("Hasil Ujian Beban Aplikasi", res.perkara_dibincangkan[0].tajuk)
        self.assertIn("Pematuhan Tatakelola", res.perkara_dibincangkan[2].tajuk)

        # 2. Zero conversational filler or 'ahli mesyuarat' in Section 2
        sec2_all = " ".join(sp for p in res.perkara_dibincangkan for sp in p.subpoints)
        self.assertNotIn("ahli mesyuarat", sec2_all.lower())
        self.assertNotIn("difahami tuan", sec2_all.lower())
        self.assertNotIn("itu satu risiko", sec2_all.lower())
        self.assertNotIn("sahkan tindakan susulan", sec2_all.lower())
        self.assertIn("pangkalan data utama syarikat", sec2_all.lower())

        # 3. Section 3: Meta-filler 'Tindakan susulan telah diwujudkan' blocked; real obligations extracted
        sec3_all = " ".join(res.keputusan_mesyuarat)
        self.assertNotIn("tindakan susulan telah diwujudkan", sec3_all.lower())
        self.assertIn("tarikh luput automatik dalam sistem pengurusan identiti syarikat", sec3_all.lower())
        self.assertIn("disulitkan menggunakan piawaian aes-256", sec3_all.lower())

        # 4. Section 4: Named-assignee override (Amir, NOT Tuan Hakim) & zero cross-turn deadline bleed on Suraya
        owners = [a.pihak_berkaitan for a in res.tindakan_susulan]
        self.assertNotIn("Tuan Hakim (Chief Operations Officer)", owners, f"Delegator Tuan Hakim should not own any action row: {res.tindakan_susulan}")
        amir_rows = [a for a in res.tindakan_susulan if "Amir" in a.pihak_berkaitan]
        self.assertEqual(len(amir_rows), 1)
        self.assertEqual(amir_rows[0].sasaran_status, "Hari Jumaat petang")

        suraya_rows = [a for a in res.tindakan_susulan if "Suraya" in a.pihak_berkaitan]
        self.assertEqual(len(suraya_rows), 1)
        self.assertEqual(
            suraya_rows[0].sasaran_status, "Tidak dinyatakan",
            f"Cross-turn deadline bled onto Suraya's undated task! Got: {suraya_rows[0].sasaran_status}"
        )

    def test_global_placeholder_sanitizer_hollow_sec2_gate_and_comparator_inversion(self):
        """
        Verifies the 3 pipeline guardrails:
        1. Global <PLACEHOLDER> rejection across header metadata (Tarikh / Masa, Tempat / Platform) and Section 2 headings.
        2. Hollow Section 2 stub (1 topic, 2 short label-only bullets on a long transcript) automatically triggers the grounded multi-topic builder.
        3. Numeric comparator inversion detection & auto-correction ('ke bawah 4 jam' must never become 'melebihi 4 jam').
        """
        # 1. Direct unit tests for contains_leaked_placeholder & fix_numeric_comparator_inversion
        self.assertTrue(main.contains_leaked_placeholder("<TARIKH_ATAU_TIDAK_DINYATAKAN>"))
        self.assertTrue(main.contains_leaked_placeholder("<TAJUK_TOPIK_NEUTRAL>"))
        self.assertTrue(main.contains_leaked_placeholder("Ringkasan [ISI DI SINI]"))
        self.assertFalse(main.contains_leaked_placeholder("Mesyuarat Semakan Operasi Bulanan"))

        sample_turns = [
            ("Puan Laila", "Bagi kes yang mengambil masa melebihi 12 jam, skor kepuasan jatuh kepada 64 peratus."),
            ("Encik Arman", "Sasaran utama kita bulan ini adalah menurunkan semula purata masa penyelesaian ke bawah 4 jam."),
        ]
        fixed_dec = main.fix_numeric_comparator_inversion(
            "Menurunkan purata masa penyelesaian kes melebihi 4 jam",
            sample_turns
        )
        self.assertIn("ke bawah 4 jam", fixed_dec.lower())
        self.assertNotIn("melebihi 4 jam", fixed_dec.lower())

        # Compatible comparator must NOT be altered
        ok_stmt = main.fix_numeric_comparator_inversion(
            "Bagi kes melebihi 12 jam, skor kepuasan jatuh kepada 64 peratus.",
            sample_turns
        )
        self.assertIn("melebihi 12 jam", ok_stmt.lower())

        # 2. End-to-end pipeline test with leaked <PLACEHOLDER> header/heading, hollow 2-line Section 2 stub, and inverted Section 3 comparator
        transcript = (
            "<v Encik Arman (Head of Service Delivery)>Selamat pagi semua. Terima kasih kerana menyertai mesyuarat operasi perkhidmatan bulanan untuk menyemak prestasi sokongan.\n"
            "<v Puan Laila (Operations Lead)>Selamat pagi Arman. Saya sudah menyediakan laporan jumlah permohonan bulanan dan masa penyelesaian kes.\n"
            "<v Encik Faiz (Technical Lead)>Selamat pagi semua. Saya telah menyusun senarai 10 isu teknikal paling kerap dilaporkan.\n"
            "<v Cik Hana (Training Coordinator)>Hai semua, saya membawa statistik penggunaan portal bantuan kendiri.\n"
            "<v Encik Arman (Head of Service Delivery)>Bagus. Laila, mari kita mulakan dengan metrik prestasi utama pasukan perkhidmatan sepanjang bulan lepas.\n"
            "<v Puan Laila (Operations Lead)>Jumlah keseluruhan permohonan yang diterima meningkat sebanyak 16 peratus kepada 2,850 permohonan berikutan pelancaran modul baharu.\n"
            "<v Puan Laila (Operations Lead)>Purata masa tindak balas pertama kekal pantas pada 14 minit, tetapi purata masa penyelesaian penuh meningkat daripada 4.5 jam kepada 6.8 jam.\n"
            "<v Encik Arman (Head of Service Delivery)>Apakah faktor utama yang menyebabkan purata masa penyelesaian meningkat lebih daripada dua jam?\n"
            "<v Puan Laila (Operations Lead)>Sebanyak 28 peratus kes terpaksa dieskalasikan kepada pasukan kejuruteraan kerana ejen tidak mempunyai akses kepada log terperinci.\n"
            "<v Encik Faiz (Technical Lead)>Hampir 40 peratus daripada kes modul baharu berpunca daripada kekeliruan pengguna menetapkan konfigurasi akaun.\n"
            "<v Cik Hana (Training Coordinator)>Data carian portal bantuan mengesahkan perkara itu, tetapi artikel panduan sedia ada masih menggunakan paparan lama.\n"
            "<v Encik Faiz (Technical Lead)>Dari segi alat dalaman ejen pula, saya sudah berbincang dengan pasukan kejuruteraan untuk membina papan pemuka diagnostik baca sahaja.\n"
            "<v Encik Faiz (Technical Lead)>Dengan papan pemuka itu, ejen boleh menyemak log ralat sendiri tanpa perlu membuat eskalasi manual.\n"
            "<v Encik Arman (Head of Service Delivery)>Bagaimanakah kita boleh menyusun jadual syif hujung minggu tanpa membebankan ejen sedia ada?\n"
            "<v Puan Laila (Operations Lead)>Kita boleh laksanakan jadual giliran dua orang ejen bertugas pada hari Sabtu dari pukul 9 pagi hingga 5 petang dengan cuti gantian.\n"
            "<v Puan Laila (Operations Lead)>Berkenaan skor kepuasan pelanggan, purata bulanan kita berada pada 88 peratus, namun bagi kes yang mengambil masa penyelesaian melebihi 12 jam, skor jatuh kepada 64 peratus.\n"
            "<v Encik Arman (Head of Service Delivery)>Oleh itu, sasaran utama kita bulan ini adalah menurunkan semula purata masa penyelesaian ke bawah 4 jam dan meningkatkan skor kepuasan kepada 92 peratus.\n"
            "<v Encik Arman (Head of Service Delivery)>Mari kita semak pelan tindakan minggu ini. Hana akan mengemas kini semua artikel portal bantuan menjelang hari Khamis ini.\n"
            "<v Cik Hana (Training Coordinator)>Baik Arman, kesemua lima artikel akan diterbitkan menjelang hari Khamis ini.\n"
            "<v Encik Arman (Head of Service Delivery)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        raw_json_corrupted = {
            "title": "<TAJUK_HURUF_BESAR>",
            "metadata": {
                "tarikh_masa": "<TARIKH_ATAU_TIDAK_DINYATAKAN>",
                "tempat_platform": "<LOKASI_ATAU_TIDAK_DINYATAKAN>",
                "pengerusi_kehadiran": "<SENARAI_PESERTA>",
                "fokus_mesyuarat": "<FOKUS_RINGKAS>"
            },
            "ucapan_pengerusi": ["<AYAT_PEMBUKAAN_WACANA_KETIGA>"],
            "perkara_dibincangkan": [
                {
                    "tajuk": "<TAJUK_TOPIK_NEUTRAL>",
                    "subpoints": [
                        "Laporan prestasi pasukan bulanan",
                        "Cadangan panduan latihan pengguna"
                    ]
                }
            ],
            "keputusan_mesyuarat": [
                "Menurunkan purata masa penyelesaian kes melebihi 4 jam"
            ],
            "tindakan_susulan": [],
            "penutup": "<AYAT_PENUTUP>"
        }
        res = main.normalize_sv_minutes_pipeline(raw_json_corrupted, transcript)

        # Global placeholder sweep: ZERO angle-bracket placeholders anywhere in output
        dumped_all = json.dumps(res.model_dump(), ensure_ascii=False)
        self.assertFalse(main.contains_leaked_placeholder(dumped_all), f"Leaked placeholder found in output: {dumped_all}")
        self.assertEqual(res.metadata.tarikh_masa, "Tidak dinyatakan dengan jelas dalam transkrip")
        self.assertEqual(res.metadata.tempat_platform, "Tidak dinyatakan dengan jelas dalam transkrip")

        # Hollow Section 2 stub must be replaced by full chronological multi-topic extraction
        self.assertGreaterEqual(len(res.perkara_dibincangkan), 3, f"Expected >= 3 topics after quality gate rescue, got: {[p.tajuk for p in res.perkara_dibincangkan]}")
        total_bullets = sum(len(p.subpoints) for p in res.perkara_dibincangkan)
        self.assertGreaterEqual(total_bullets, 8, f"Expected >= 8 factual bullets, got {total_bullets}")
        sec2_text = " ".join(sp for p in res.perkara_dibincangkan for sp in p.subpoints)
        self.assertIn("2,850", sec2_text)
        self.assertIn("28 peratus", sec2_text)
        self.assertIn("88 peratus", sec2_text)

        # Comparator inversion check in Section 3: 'melebihi 4 jam' must be corrected to 'ke bawah 4 jam'
        sec3_text = " ".join(res.keputusan_mesyuarat).lower()
        self.assertNotIn("melebihi 4 jam", sec3_text, f"Comparator inversion persisted in Section 3: {res.keputusan_mesyuarat}")
        self.assertIn("ke bawah 4 jam", sec3_text)

    def test_title_deduplication_and_opening_purpose_fallback(self):
        """
        Bug 1 Fix:
        - Duplicate 'MESYUARAT MESYUARAT' / consecutive duplicate words are always collapsed.
        - Never prepends 'MESYUARAT' or 'MINIT' if already starting with that word.
        - Over-shortened LLM titles (<= 3 meaningful words after removing 'MESYUARAT') fall back to
          the descriptive opening meeting purpose phrase ('sesi ...' / 'mesyuarat ...') in Turn 1.
        """
        # Direct helper checks
        self.assertEqual(
            main.normalize_meeting_title_string("MESYUARAT MESYUARAT SUKU KEEMPAT"),
            "MESYUARAT SUKU KEEMPAT"
        )
        self.assertEqual(
            main.normalize_meeting_title_string("Mesyuarat Semakan Operasi Wilayah", prepend_mesyuarat=True),
            "MESYUARAT SEMAKAN OPERASI WILAYAH"
        )
        self.assertEqual(
            main.normalize_meeting_title_string("MINIT MINIT MESYUARAT MESYUARAT OPERASI"),
            "MINIT MESYUARAT OPERASI"
        )

        # Over-shortened duplicated LLM title -> falls back to Turn 1 descriptive purpose phrase
        transcript = (
            "<v Puan Zaharah (Pengarah Operasi)>Selamat pagi semua. Terima kasih kerana menyertai "
            "sesi semakan prestasi logistik wilayah suku keempat hari ini.\n"
            "<v Encik Roslan (Pengurus Gudang)>Selamat pagi Puan Zaharah. Laporan penghantaran telah sedia.\n"
            "<v Puan Zaharah (Pengarah Operasi)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        raw_json_dup = {
            "title": "MESYUARAT MESYUARAT SUKU KEEMPAT",
            "metadata": {"fokus_mesyuarat": "Mesyuarat semakan prestasi logistik wilayah"},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json_dup, transcript)
        self.assertNotIn("MESYUARAT MESYUARAT", res.title)
        self.assertIn("LOGISTIK WILAYAH", res.title)
        self.assertIn("SUKU KEEMPAT", res.title)

        # Fallback to metadata fokus_mesyuarat that already starts with 'Mesyuarat' must NOT double-prepend
        raw_json_fokus = {
            "title": "",
            "metadata": {"fokus_mesyuarat": "Mesyuarat penyelarasan jadual penyelenggaraan berkala"},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res_fokus = main.normalize_sv_minutes_pipeline(raw_json_fokus, "Pengerusi: Selamat pagi semua. Sila bentangkan status.")
        self.assertFalse(res_fokus.title.startswith("MESYUARAT MESYUARAT"), f"Duplicated prefix in: {res_fokus.title}")
        self.assertTrue(res_fokus.title.startswith("MESYUARAT PENYELARASAN"), f"Unexpected title: {res_fokus.title}")

    def test_passive_confirmation_no_truncation_and_delegation_merge_precedence(self):
        """
        Bug 2 Fix:
        - Passive 'akan dikongsikan' confirmation paired with active delegation NEVER truncates to 1 word ('Dikongsikan').
        - Merging delegation + confirmation prefers the richer active-voice deliverable while adopting the more specific deadline.
        - Section 4 task validator rejects < 4 words or bare verbs ('Dikongsikan', 'Dihantar', 'Disiapkan').
        """
        # Direct validator & passive-slicer checks
        self.assertTrue(main.is_invalid_or_bare_action_task("Dikongsikan"))
        self.assertTrue(main.is_invalid_or_bare_action_task("Dihantar"))
        self.assertTrue(main.is_invalid_or_bare_action_task("Disiapkan"))
        self.assertTrue(main.is_invalid_or_bare_action_task("Hantar fail cepat"))  # 3 words (< 4)
        self.assertFalse(main.is_invalid_or_bare_action_task("Menghantar laporan analisis pasaran suku keempat"))

        ok_bare, reason_bare = main.validate_raw_action_items([
            {"tindakan": "Dikongsikan", "pihak_berkaitan": "Encik Dani", "sasaran_status": "Hari Khamis petang"}
        ])
        self.assertFalse(ok_bare)
        self.assertIn("invalid_or_bare_task", reason_bare)

        # Passive slicer must never cut away grammatical subject before 'akan di...'
        norm_passive = main.normalize_passive_or_actor_action_task(
            "Baik Puan Zaharah, senarai lengkap pembekal serantau akan dikongsikan kepada pasukan"
        )
        self.assertNotEqual(norm_passive.strip().lower(), "dikongsikan")
        self.assertIn("senarai lengkap pembekal serantau", norm_passive.lower())

        transcript = (
            "<v Puan Zaharah (Pengarah Operasi)>Selamat pagi semua. Terima kasih kerana menyertai sesi semakan rantaian bekalan suku keempat.\n"
            "<v Puan Zaharah (Pengarah Operasi)>Mari kita rumuskan tindakan susulan utama. Encik Dani akan menghantar senarai semak audit pembekal dan pelan kontingensi menjelang hari Khamis.\n"
            "<v Encik Dani (Pengurus Perolehan)>Baik Puan Zaharah, dokumen tersebut akan dikongsikan pada Khamis petang.\n"
            "<v Puan Zaharah (Pengarah Operasi)>Terima kasih semua. Mesyuarat ditangguhkan."
        )

        # Scenario A: LLM outputs passive confirmation + bare truncated verb 'Dikongsikan'
        raw_json_truncated = {
            "title": "SESI SEMAKAN RANTAIAN BEKALAN SUKU KEEMPAT",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Dikongsikan",
                    "pihak_berkaitan": "Encik Dani (Pengurus Perolehan)",
                    "sasaran_status": "Hari Khamis petang"
                }
            ],
            "penutup": "Mesyuarat tamat."
        }
        res_a = main.normalize_sv_minutes_pipeline(raw_json_truncated, transcript)
        self.assertEqual(len(res_a.tindakan_susulan), 1, f"Expected 1 merged row, got: {res_a.tindakan_susulan}")
        row_a = res_a.tindakan_susulan[0]
        self.assertEqual(row_a.pihak_berkaitan, "Encik Dani (Pengurus Perolehan)")
        self.assertGreaterEqual(len(row_a.tindakan.split()), 4)
        self.assertIn("senarai semak audit pembekal", row_a.tindakan.lower())
        self.assertEqual(row_a.sasaran_status, "Hari Khamis petang")

        # Scenario B: LLM outputs full passive sentence on confirmation turn -> delegation active task still wins, deadline stays specific
        raw_json_passive = {
            "title": "SESI SEMAKAN RANTAIAN BEKALAN SUKU KEEMPAT",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Dokumen tersebut akan dikongsikan pada Khamis petang",
                    "pihak_berkaitan": "Encik Dani (Pengurus Perolehan)",
                    "sasaran_status": "Hari Khamis petang"
                }
            ],
            "penutup": "Mesyuarat tamat."
        }
        res_b = main.normalize_sv_minutes_pipeline(raw_json_passive, transcript)
        self.assertEqual(len(res_b.tindakan_susulan), 1, f"Expected 1 merged row, got: {res_b.tindakan_susulan}")
        row_b = res_b.tindakan_susulan[0]
        self.assertTrue(row_b.tindakan.lower().startswith("menghantar"), f"Expected active delegation verb, got: {row_b.tindakan}")
        self.assertIn("pelan kontingensi", row_b.tindakan.lower())
        self.assertEqual(row_b.sasaran_status, "Hari Khamis petang")

    def test_multisentence_turn_no_transition_bleed_and_relative_deadlines(self):
        """
        Bug 3 Fix:
        - Multi-sentence commitment + topic-transition turn strips trailing question/transition sentence from Section 4.
        - Relative deadlines inside the matched action sentence ('minggu depan', 'minggu hadapan', 'bulan depan',
          'esok', 'lusa', 'hujung minggu ini', 'akhir bulan') are reliably captured into Sasaran / Status.
        """
        transcript = (
            "<v Tuan Rizal (Pengarah Program)>Selamat pagi semua. Terima kasih kerana menyertai sesi penyelarasan projek bangunan baharu.\n"
            "<v Tuan Rizal (Pengarah Program)>Baik, saya akan selaraskan semakan pelan tapak bersama jabatan teknikal supaya disiapkan minggu depan. Seterusnya, Cik Munirah, bagaimana pula dengan jadual perolehan bahan binaan?\n"
            "<v Cik Munirah (Ketua Perolehan)>Saya akan mengemukakan senarai sebut harga pembekal utama menjelang akhir bulan.\n"
            "<v Encik Syafiq (Jurutera Projek)>Pasukan saya akan mengedarkan lukisan teknikal terkemas kini lusa.\n"
            "<v Tuan Rizal (Pengarah Program)>Terima kasih semua. Mesyuarat ditangguhkan."
        )

        # Case 1: LLM dumps entire multi-sentence turn into tindakan and misses 'minggu depan'
        raw_json_bleed = {
            "title": "SESI PENYELARASAN PROJEK BANGUNAN BAHARU",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {
                    "tindakan": "Baik, saya akan selaraskan semakan pelan tapak bersama jabatan teknikal supaya disiapkan minggu depan. Seterusnya, Cik Munirah, bagaimana pula dengan jadual perolehan bahan binaan?",
                    "pihak_berkaitan": "Tuan Rizal (Pengarah Program)",
                    "sasaran_status": "Tidak dinyatakan"
                }
            ],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json_bleed, transcript)
        rizal_rows = [a for a in res.tindakan_susulan if "Rizal" in a.pihak_berkaitan]
        self.assertEqual(len(rizal_rows), 1, f"Expected 1 row for Tuan Rizal, got: {rizal_rows}")
        self.assertNotIn("seterusnya", rizal_rows[0].tindakan.lower())
        self.assertNotIn("bagaimana pula", rizal_rows[0].tindakan.lower())
        self.assertNotIn("?", rizal_rows[0].tindakan)
        self.assertIn("semakan pelan tapak", rizal_rows[0].tindakan.lower())
        self.assertEqual(rizal_rows[0].sasaran_status, "Minggu depan")

        munirah_rows = [a for a in res.tindakan_susulan if "Munirah" in a.pihak_berkaitan]
        self.assertEqual(len(munirah_rows), 1)
        self.assertEqual(munirah_rows[0].sasaran_status, "Akhir bulan")

        syafiq_rows = [a for a in res.tindakan_susulan if "Syafiq" in a.pihak_berkaitan]
        self.assertEqual(len(syafiq_rows), 1)
        self.assertEqual(syafiq_rows[0].sasaran_status, "Lusa")

        # Case 2: LLM omits tindakan_susulan completely -> transcript scanner still splits cleanly & captures 'Minggu depan'
        raw_json_empty = {
            "title": "SESI PENYELARASAN PROJEK BANGUNAN BAHARU",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res_empty = main.normalize_sv_minutes_pipeline(raw_json_empty, transcript)
        rizal_empty = [a for a in res_empty.tindakan_susulan if "Rizal" in a.pihak_berkaitan]
        self.assertEqual(len(rizal_empty), 1)
        self.assertNotIn("seterusnya", rizal_empty[0].tindakan.lower())
        self.assertNotIn("bagaimana pula", rizal_empty[0].tindakan.lower())
        self.assertEqual(rizal_empty[0].sasaran_status, "Minggu depan")

    def test_sec3_external_bersetuju_excluded_internal_prohibition_captured_and_no_dangling_pihaknya(self):
        """
        Bug 4 Fix:
        - External relative clauses ('akaun yang bersetuju', 'pelanggan yang bersetuju') are excluded from Section 3.
        - Internal policy prohibitions ('supaya tidak ... tanpa kelulusan', 'tidak dibenarkan ... tanpa kelulusan')
          and chairperson 'Setuju.' confirmations are captured in Section 3.
        - Section 2 and clean_third_person_pronouns() emit ZERO dangling sentence-initial 'Pihaknya'.
        """
        # Direct pronoun polish check
        cleaned_rem = main.clean_third_person_pronouns(
            "Saya ingin mengingatkan pasukan supaya tidak memberikan tempoh kredit melebihi 45 hari tanpa kelulusan bertulis."
        )
        self.assertFalse(cleaned_rem.lower().startswith("pihaknya"), f"Dangling Pihaknya remained: {cleaned_rem}")
        self.assertTrue(cleaned_rem.startswith("Pasukan diingatkan supaya tidak"), f"Got: {cleaned_rem}")

        cleaned_llm_pihaknya = main.clean_third_person_pronouns(
            "Pihaknya ingin mengingatkan pasukan supaya mematuhi garis panduan harga rasmi."
        )
        self.assertFalse(cleaned_llm_pihaknya.lower().startswith("pihaknya"), f"Dangling Pihaknya remained: {cleaned_llm_pihaknya}")
        self.assertTrue(cleaned_llm_pihaknya.startswith("Pasukan diingatkan supaya"), f"Got: {cleaned_llm_pihaknya}")

        transcript = (
            "<v Puan Hanim (Pengarah Urusan)>Selamat pagi semua. Terima kasih kerana menyertai sesi semakan prestasi akaun korporat suku tahunan.\n"
            "<v Puan Hanim (Pengarah Urusan)>Mari kita mulakan dengan status langganan pelanggan semasa. Encik Faizal, bagaimanakah perkembangannya?\n"
            "<v Encik Faizal (Ketua Akaun)>Jumlah pembaharuan kontrak meningkat 18 peratus, termasuk empat akaun yang bersetuju menaik taraf pelan ke peringkat premium.\n"
            "<v Puan Hanim (Pengarah Urusan)>Bagus. Bagaimana pula dengan kawalan pemberian rebat dan pengecualian harga?\n"
            "<v Cik Aida (Pengurus Kewangan)>Saya ingin mengingatkan pasukan supaya tidak memberikan rebat melebihi 12 peratus tanpa kelulusan bertulis daripada jawatankuasa kewangan.\n"
            "<v Puan Hanim (Pengarah Urusan)>Setuju. Selain itu, sebarang lanjutan tempoh bayaran tidak dibenarkan melebihi 60 hari tanpa kelulusan pengarah urusan.\n"
            "<v Puan Hanim (Pengarah Urusan)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        raw_json = {
            "title": "SESI SEMAKAN PRESTASI AKAUN KORPORAT SUKU TAHUNAN",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [
                # Simulated LLM false positive copying external 'akaun yang bersetuju'
                "Empat akaun yang bersetuju menaik taraf pelan ke peringkat premium."
            ],
            "tindakan_susulan": [],
            "penutup": "Mesyuarat tamat."
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)

        # 1. Section 3 must NOT contain the external 'akaun yang bersetuju' status update
        sec3_all = " ".join(res.keputusan_mesyuarat).lower()
        self.assertNotIn("akaun yang bersetuju", sec3_all, f"External 'akaun yang bersetuju' leaked into Section 3: {res.keputusan_mesyuarat}")
        self.assertNotIn("menaik taraf pelan", sec3_all, f"External customer upgrade leaked into Section 3: {res.keputusan_mesyuarat}")

        # 2. Section 3 MUST capture the internal prohibition rules
        self.assertIn("tidak memberikan rebat melebihi 12 peratus tanpa kelulusan bertulis", sec3_all, f"Missed prohibition rule: {res.keputusan_mesyuarat}")
        self.assertIn("tidak dibenarkan melebihi 60 hari tanpa kelulusan", sec3_all, f"Missed 'tidak dibenarkan' rule: {res.keputusan_mesyuarat}")

        # 3. Section 2 must have ZERO bullets starting with dangling 'Pihaknya'
        for topic in res.perkara_dibincangkan:
            for sp in topic.subpoints:
                self.assertFalse(
                    sp.strip().lower().startswith("pihaknya"),
                    f"Dangling sentence-initial 'Pihaknya' found in Section 2 bullet: {sp}"
                )

    def test_polish_fix1_clock_time_deadlines_and_greeting_metadata_guard(self):
        """
        Fix 1:
        - Explicit clock-time & same-day deadlines ('jam 3 petang ini', 'pukul 4 petang',
          'sebelum 5 petang', '3:00 PM', 'hari ini', 'petang ini') are captured cleanly.
        - Greeting phrases ('Selamat petang', 'Selamat pagi') never leak 'Petang'/'Pagi' into Tarikh / Masa.
        """
        transcript = (
            "<v Puan Salmah (Ketua Projek)>Selamat petang semua. Hari ini kita semak jadual keluaran aplikasi.\n"
            "<v Encik Hafiz (Jurutera Perisian)>Saya akan siapkan pembetulan modul rangkaian jam 3 petang ini.\n"
            "<v Cik Mira (Ketua QA)>Saya akan jalankan ujian pengesahan tampalan pukul 4 petang.\n"
            "<v Encik Daniel (DevOps)>Saya akan kemas kini konfigurasi pelayan sebelum 5 petang.\n"
            "<v Cik Aida (Produk)>Saya akan hantar nota keluaran kepada pasukan sokongan by 3:00 PM.\n"
            "<v Encik Rizal (Operasi)>Saya akan sahkan senarai semak pelancaran petang ini.\n"
            "<v Puan Nora (Sokongan)>Saya akan maklumkan jadual penyelenggaraan kepada pelanggan hari ini.\n"
            "<v Puan Salmah (Ketua Projek)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        raw_json = {
            "title": "MESYUARAT SEMAKAN KELUARAN APLIKASI",
            "metadata": {
                "tarikh_masa": "Petang",  # Greeting leak from "Selamat petang"
                "tempat_platform": "Tidak dinyatakan",
            },
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [],
            "keputusan_mesyuarat": [],
            "tindakan_susulan": [
                {"tindakan": "Menyiapkan pembetulan modul rangkaian", "pihak_berkaitan": "Encik Hafiz (Jurutera Perisian)", "sasaran_status": "Tidak dinyatakan"},
                {"tindakan": "Menjalankan ujian pengesahan tampalan", "pihak_berkaitan": "Cik Mira (Ketua QA)", "sasaran_status": "Tidak dinyatakan"},
                {"tindakan": "Mengemas kini konfigurasi pelayan", "pihak_berkaitan": "Encik Daniel (DevOps)", "sasaran_status": "Tidak dinyatakan"},
                {"tindakan": "Menghantar nota keluaran kepada pasukan sokongan", "pihak_berkaitan": "Cik Aida (Produk)", "sasaran_status": "Tidak dinyatakan"},
                {"tindakan": "Mengesahkan senarai semak pelancaran", "pihak_berkaitan": "Encik Rizal (Operasi)", "sasaran_status": "Tidak dinyatakan"},
                {"tindakan": "Memaklumkan jadual penyelenggaraan kepada pelanggan", "pihak_berkaitan": "Puan Nora (Sokongan)", "sasaran_status": "Tidak dinyatakan"},
            ],
            "penutup": "Mesyuarat ditangguhkan.",
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)

        # Greeting leak 'Petang' must be sanitized to default_not_stated
        self.assertIn("tidak dinyatakan", res.metadata.tarikh_masa.lower())
        self.assertNotEqual(res.metadata.tarikh_masa.strip().lower(), "petang")

        by_pic = {a.pihak_berkaitan: a.sasaran_status for a in res.tindakan_susulan}
        self.assertEqual(by_pic["Encik Hafiz (Jurutera Perisian)"], "Jam 3 petang ini")
        self.assertEqual(by_pic["Cik Mira (Ketua QA)"], "Pukul 4 petang")
        self.assertEqual(by_pic["Encik Daniel (DevOps)"], "Sebelum 5 petang")
        self.assertEqual(by_pic["Cik Aida (Produk)"], "3:00 PM")
        self.assertEqual(by_pic["Encik Rizal (Operasi)"], "Petang ini")
        self.assertEqual(by_pic["Puan Nora (Sokongan)"], "Hari ini")

    def test_polish_fix2_dedup_sec3_tense_tone_and_strip_leading_pic(self):
        """
        Fix 2:
        - Collapses near-identical Section 2 & Section 3 bullets (e.g. 'pada' vs 'menjelang').
        - Preserves future-target framing (never turns 'sasarkan selesai' into past-tense 'selesai pada')
          and softens 'Diperintahkan untuk...' to neutral formal Malay.
        - Strips leading assigned PIC name from Section 4 task text and capitalizes the active verb.
        """
        transcript = (
            "<v Puan Salmah (Pengerusi)>Selamat pagi. Kita semak sasaran migrasi pangkalan data.\n"
            "<v Puan Salmah (Pengerusi)>Bilakah kita sasarkan migrasi data bersejarah selesai?\n"
            "<v Encik Hafiz (Jurutera Data)>Kita sasarkan migrasi data bersejarah selesai menjelang akhir bulan ini.\n"
            "<v Encik Hafiz (Jurutera Data)>Saya akan menerbitkan glosari metrik rasmi sebelum hari Jumaat.\n"
            "<v Puan Salmah (Pengerusi)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        raw_json = {
            "title": "MESYUARAT SEMAKAN MIGRASI DATA",
            "metadata": {},
            "ucapan_pengerusi": [],
            "perkara_dibincangkan": [
                {
                    "tajuk": "Status Migrasi Data",
                    "subpoints": [
                        "Sasaran migrasi data bersejarah disiapkan pada akhir bulan ini.",
                        "Sasaran migrasi data bersejarah disiapkan menjelang akhir bulan ini.",
                    ],
                },
                {
                    "tajuk": "Pelan Pelaksanaan",
                    "subpoints": [
                        "Sasaran migrasi data bersejarah disiapkan pada akhir bulan ini.",
                        "Sebanyak 29 saluran paip berjaya dipindahkan tanpa ralat.",
                    ],
                },
            ],
            "keputusan_mesyuarat": [
                "Migrasi data bersejarah selesai pada akhir bulan ini.",
                "Migrasi data bersejarah selesai menjelang akhir bulan ini.",
                "Diperintahkan untuk menghadkan akses data mentah kepada jurutera data sahaja.",
            ],
            "tindakan_susulan": [
                {
                    "tindakan": "Encik Hafiz menerbitkan glosari metrik rasmi kepada ketua jabatan",
                    "pihak_berkaitan": "Encik Hafiz (Jurutera Data)",
                    "sasaran_status": "Hari Jumaat",
                }
            ],
            "penutup": "Mesyuarat ditangguhkan.",
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)

        # Near-identical Section 2 bullets (within & across subtopics) must collapse to one
        all_sec2 = [sp for tp in res.perkara_dibincangkan for sp in tp.subpoints]
        mig_sec2 = [sp for sp in all_sec2 if "migrasi data bersejarah" in sp.lower()]
        self.assertEqual(len(mig_sec2), 1, f"Duplicate Section 2 bullets remained: {all_sec2}")

        # Section 3: near-identical decisions collapsed, future target preserved, harsh 'Diperintahkan' softened
        mig_sec3 = [d for d in res.keputusan_mesyuarat if "migrasi data bersejarah" in d.lower()]
        self.assertEqual(len(mig_sec3), 1, f"Duplicate Section 3 decisions remained: {res.keputusan_mesyuarat}")
        self.assertIn("disasarkan selesai", mig_sec3[0].lower(), f"Past-tense completion leaked: {mig_sec3[0]}")
        sec3_joined = " ".join(res.keputusan_mesyuarat)
        self.assertNotIn("diperintahkan", sec3_joined.lower())
        self.assertIn("Diputuskan untuk menghadkan akses data mentah", sec3_joined)

        # Section 4: leading PIC name stripped and verb capitalized
        self.assertEqual(len(res.tindakan_susulan), 1)
        self.assertTrue(
            res.tindakan_susulan[0].tindakan.startswith("Menerbitkan glosari metrik rasmi"),
            f"Leading PIC name not stripped cleanly: {res.tindakan_susulan[0].tindakan}",
        )

    def test_polish_fix3_spoken_openers_capitalization_and_no_overbroad_pengurusan(self):
        """
        Fix 3:
        - clean_spoken_dialogue_for_minutes strips 'Sangat baik.', 'Sangat membantu.', 'Boleh,', 'Ya,', 'Betul,'
          and always capitalizes the remaining sentence.
        - clean_third_person_pronouns uses 'Pasukan' instead of over-broad 'Pihak pengurusan' for contributor 'Saya'.
        """
        self.assertEqual(
            main.clean_spoken_dialogue_for_minutes("Sangat baik. syarikat juga bersedia melancarkan modul baharu."),
            "Syarikat juga bersedia melancarkan modul baharu.",
        )
        self.assertEqual(
            main.clean_spoken_dialogue_for_minutes("Sangat membantu. Boleh, syarikat teruskan semakan hari ini."),
            "Syarikat teruskan semakan hari ini.",
        )
        self.assertEqual(
            main.clean_spoken_dialogue_for_minutes("Ya, betul. kita perlu menyemak semula log pelayan."),
            "Kita perlu menyemak semula log pelayan.",
        )

        # Contributor 'Saya' must NOT become 'Pihak pengurusan'
        eng_line = main.clean_third_person_pronouns("Boleh, saya telah membaiki skrip migrasi dan menguji klien rangkaian.")
        self.assertNotIn("pihak pengurusan", eng_line.lower())
        self.assertTrue(eng_line.startswith("Pasukan telah membaiki skrip migrasi"), f"Got: {eng_line}")

        cap_line = main.clean_third_person_pronouns("Sangat baik. kita juga merancang ujian beban tambahan.")
        self.assertTrue(cap_line.startswith("Syarikat juga merancang"), f"Expected capitalized 'Syarikat', got: {cap_line}")

    def test_polish_fix4_heading_truncation_and_untuk_tindakan_susulan_recap_trigger(self):
        """
        Fix 4:
        - derive_neutral_topic_heading never ends on a dangling quantifier/number or preposition ('... Sepanjang Enam').
        - 'Untuk tindakan susulan' triggers closing_recap_start_idx so closing action turns never leak into Section 2.
        """
        h1 = main.derive_neutral_topic_heading(
            "Mari kita mulakan dengan kadar pusing ganti pekerja sepanjang enam bulan lalu."
        )
        self.assertFalse(h1.lower().endswith("enam"), f"Heading truncated mid-phrase: {h1}")
        self.assertFalse(h1.lower().endswith("sepanjang"), f"Heading ended on dangling preposition: {h1}")
        self.assertEqual(h1, "Kadar Pusing Ganti Pekerja")

        h2 = main.derive_neutral_topic_heading(
            "Sekarang mari kita bincang tentang prestasi tenaga sepanjang 6 bulan terakhir."
        )
        self.assertEqual(h2, "Prestasi Tenaga")

        # 'Untuk tindakan susulan' recap trigger keeps closing action turns out of Section 2
        transcript = (
            "<v Puan Laila (Pengerusi)>Selamat pagi semua. Hari ini kita menyemak laporan kelestarian pejabat.\n"
            "<v Puan Laila (Pengerusi)>Mari kita mulakan dengan metrik penggunaan tenaga pejabat.\n"
            "<v Encik Faizal (Operasi)>Bil elektrik bulanan menurun sebanyak 14 peratus selepas penukaran lampu LED pintar.\n"
            "<v Puan Laila (Pengerusi)>Bagaimana pula dengan penyediaan laporan tahunan?\n"
            "<v Cik Kavitha (Komunikasi)>Data sisa elektronik sebanyak 1.2 tan sudah disahkan untuk dimasukkan ke dalam laporan.\n"
            "<v Puan Laila (Pengerusi)>Untuk tindakan susulan, Faizal akan menyerahkan data perjalanan rasmi sebelum hari Khamis.\n"
            "<v Encik Faizal (Operasi)>Baik Puan, data perjalanan rasmi akan disahkan dan diserahkan selewat-lewatnya hari Khamis.\n"
            "<v Puan Laila (Pengerusi)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        res = main.normalize_sv_minutes_pipeline({"title": "MESYUARAT KELESTARIAN PEJABAT"}, transcript)
        sec2_text = " ".join(sp for tp in res.perkara_dibincangkan for sp in tp.subpoints).lower()
        self.assertIn("14 peratus", sec2_text)
        self.assertIn("1.2 tan", sec2_text)
        self.assertNotIn("untuk tindakan susulan", sec2_text)
        self.assertNotIn("menyerahkan data perjalanan rasmi", sec2_text)
        self.assertTrue(
            any("faizal" in a.pihak_berkaitan.lower() and "khamis" in a.sasaran_status.lower() for a in res.tindakan_susulan),
            f"Expected Faizal action in Section 4, got: {res.tindakan_susulan}",
        )

    def test_final_polish_fix1_title_dangling_prep_and_sec1_greeting_question_cleanup(self):
        """
        Final Polish Fix 1:
        - Main meeting titles never end abruptly on a dangling preposition/conjunction ('... BAGI', '... UNTUK', '... DAN').
        - Section 1 strips casual/religious openings ('okey', 'bismillahirrahmanirrahim', 'assalamualaikum semua')
          and strips trailing agenda questions directed at a participant.
        """
        self.assertEqual(
            main.normalize_meeting_title_string("MESYUARAT RUNDINGAN KONTRAK PEMBEKAL BAGI"),
            "MESYUARAT RUNDINGAN KONTRAK PEMBEKAL",
        )
        self.assertEqual(
            main.normalize_meeting_title_string("SESI SEMAKAN PELAN OPERASI DAN"),
            "SESI SEMAKAN PELAN OPERASI",
        )
        # Long transcript title cutting right on 'bagi' either preserves the short trailing noun phrase or trims cleanly
        tr_title = (
            "<v Encik Latif (Pengerusi)>Selamat pagi. Tujuan mesyuarat hari ini adalah untuk menyemak "
            "prestasi perolehan operasi gudang utama serta rundingan kontrak penyelenggaraan bagi tahun hadapan."
        )
        derived_t = main.derive_title_from_transcript(tr_title)
        self.assertFalse(
            derived_t.endswith((" BAGI", " UNTUK", " DAN", " DENGAN")),
            f"Title ended on dangling preposition: {derived_t}",
        )

        # Section 1 cleanup: casual/religious openers and trailing participant question stripped
        s1 = main.convert_to_third_person_minutes(
            "Okey, bismillahirrahmanirrahim, assalamualaikum semua, salam sejahtera. "
            "Hari ini fokus perbincangan ialah kestabilan aplikasi kampus dan maklum balas pengguna. "
            "Haziq, apa update tentang jadual pemandu minggu ini?",
            chair_title="Pengerusi",
        )
        low_s1 = s1.lower()
        for leak in ["okey", "bismillah", "assalamualaikum", "salam sejahtera", "apa update", "?"]:
            self.assertNotIn(leak, low_s1, f"Leaked '{leak}' into Section 1: {s1}")
        self.assertIn("kestabilan aplikasi kampus", low_s1)

    def test_final_polish_fix2_akhir_sekali_subtopic_and_no_transition_only_bullets(self):
        """
        Final Polish Fix 2:
        - 'Akhir sekali, mengenai ...' / 'Terakhir, mengenai ...' / 'Last agenda,' creates a new subtopic boundary.
        - Pure transition-only bullets ('Bincang tentang ...', 'Akhir sekali, mengenai ...') never leak into Section 2.
        """
        transcript = (
            "<v Puan Zahra (Pengerusi)>Selamat pagi semua. Hari ini kita semak tiga kontrak perkhidmatan.\n"
            "<v Puan Zahra (Pengerusi)>Mari kita mulakan dengan pembekal pertama iaitu penyedia pelayan.\n"
            "<v Encik Arman (IT)>Kadar ketersediaan pelayan mencapai 99.9 peratus dengan tuntutan kenaikan 6 peratus.\n"
            "<v Puan Zahra (Pengerusi)>Bagaimana pula dengan pembekal kedua bagi lesen perisian pejabat?\n"
            "<v Cik Hani (Operasi)>Audit mendapati 30 lesen tidak digunakan melebihi 90 hari dan boleh dijimatkan RM45,000.\n"
            "<v Puan Zahra (Pengerusi)>Akhir sekali, mengenai perkhidmatan logistik penghantaran dokumen.\n"
            "<v Encik Arman (IT)>Caj surcaj bahan api berubah setiap bulan dan penghantaran ekspres sering melebihi tiga hari.\n"
            "<v Puan Zahra (Pengerusi)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        raw_json = {
            "title": "MESYUARAT SEMAKAN KONTRAK PERKHIDMATAN",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Pembekal Pelayan",
                    "subpoints": [
                        "Bincang tentang pembekal pelayan.",
                        "Akhir sekali, mengenai perkhidmatan logistik.",
                        "Kadar ketersediaan pelayan mencapai 99.9 peratus.",
                    ],
                }
            ],
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertGreaterEqual(
            len(res.perkara_dibincangkan), 3,
            f"Expected 3 subtopics (including 'Akhir sekali' topic), got: {[tp.tajuk for tp in res.perkara_dibincangkan]}",
        )
        self.assertIn("logistik", res.perkara_dibincangkan[-1].tajuk.lower())
        all_sec2 = [sp for tp in res.perkara_dibincangkan for sp in tp.subpoints]
        for sp in all_sec2:
            self.assertFalse(sp.lower().startswith("bincang tentang"), f"Transition bullet leaked: {sp}")
            self.assertFalse(sp.lower().startswith("akhir sekali, mengenai"), f"Transition bullet leaked: {sp}")

    def test_final_polish_fix3_ungrounded_status_tags_duplicate_pasukan_and_openers(self):
        """
        Final Polish Fix 3:
        - Strips ungrounded parenthetical status tags like '(diluluskan)', '(disahkan)', '(approved)' from Section 2
          unless that exact status word appears in the matched source turn.
        - Avoids duplicate 'pasukan ... pasukan' when converting 'Pasukan pentadbir IT saya'.
        - Strips 'Cadangan yang bernas.', 'Nota diambil.', 'Cantik.', 'Cun.', 'Noted.' and capitalizes remaining text.
        """
        # 1. Duplicate pasukan guard
        p_it = main.clean_third_person_pronouns("Pasukan pentadbir IT saya sedang mengemas kini senarai pengguna aktif.")
        self.assertEqual(p_it, "Pasukan pentadbir IT sedang mengemas kini senarai pengguna aktif.")
        self.assertNotIn("IT pasukan", p_it)

        # 2. Spoken openers + capitalization
        self.assertEqual(
            main.clean_spoken_dialogue_for_minutes("Cadangan yang bernas. syarikat boleh memulakan semakan segera."),
            "Syarikat boleh memulakan semakan segera.",
        )
        self.assertEqual(
            main.clean_spoken_dialogue_for_minutes("Nota diambil. Cantik. pelan pengesahan diteruskan."),
            "Pelan pengesahan diteruskan.",
        )
        self.assertEqual(
            main.clean_spoken_dialogue_for_minutes("Cun. Noted. log pelayan akan disemak."),
            "Log pelayan akan disemak.",
        )

        # 3. Ungrounded vs grounded parenthetical status tags in Section 2
        transcript = (
            "<v Puan Salmah (Pengerusi)>Selamat pagi. Kita semak cadangan latihan dan bajet makmal.\n"
            "<v Encik Hakim (Operasi)>Cadangan latihan pensijilan bernilai RM12,000 masih di peringkat penilaian awal.\n"
            "<v Puan Salmah (Pengerusi)>Peruntukan makmal ujian RM20,000 telah diluluskan pada minggu lepas.\n"
            "<v Puan Salmah (Pengerusi)>Terima kasih. Mesyuarat tamat."
        )
        raw_json = {
            "title": "MESYUARAT SEMAKAN LATIHAN DAN MAKMAL",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Cadangan Latihan dan Bajet Makmal",
                    "subpoints": [
                        "Cadangan latihan pensijilan bernilai RM12,000 masih di peringkat penilaian awal (diluluskan).",
                        "Peruntukan makmal ujian RM20,000 telah direkodkan (diluluskan).",
                    ],
                }
            ],
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)
        all_sec2 = [sp for tp in res.perkara_dibincangkan for sp in tp.subpoints]
        latihan_bullets = [sp for sp in all_sec2 if "RM12,000" in sp]
        makmal_bullets = [sp for sp in all_sec2 if "RM20,000" in sp]
        self.assertTrue(latihan_bullets)
        self.assertNotIn("(diluluskan)", latihan_bullets[0].lower(), f"Hallucinated tag remained: {latihan_bullets[0]}")
        self.assertTrue(makmal_bullets)
        self.assertIn("(diluluskan)", makmal_bullets[0].lower(), f"Grounded tag was stripped: {makmal_bullets[0]}")

    def test_final_polish_fix4_casual_delegation_without_akan(self):
        """
        Final Polish Fix 4:
        - Casual Malay/Manglish delegations without 'akan' ('<Name> hantar ...', '<Name> check ... dan fix ...')
          override PIC to the named participant and strip the leading name with capitalized verb.
        """
        speakers = ["Irfan (Lead)", "Haziq (Ops)", "Danish (Tech)"]
        self.assertEqual(
            main.resolve_named_assignee_in_text("Haziq hantar kereta rasmi ke pusat servis esok petang", speakers),
            "Haziq (Ops)",
        )
        self.assertEqual(
            main.resolve_named_assignee_in_text("Danish check log webhook dan fix UI bug pada halaman sejarah", speakers),
            "Danish (Tech)",
        )

        transcript = (
            "<v Irfan (Lead)>Okey semua, kita semak tugasan operasi dan teknikal minggu ini.\n"
            "<v Irfan (Lead)>Haziq hantar kenderaan operasi ke bengkel penyelenggaraan esok petang.\n"
            "<v Irfan (Lead)>Danish check log pelayan notifikasi dan fix bug paparan sebelum hari Khamis.\n"
            "<v Haziq (Ops)>Noted, saya uruskan.\n"
            "<v Danish (Tech)>Cun, saya semak.\n"
            "<v Irfan (Lead)>Terima kasih semua. Sesi tamat."
        )
        raw_json = {
            "title": "MESYUARAT PENYELARASAN OPERASI DAN TEKNIKAL",
            "tindakan_susulan": [
                {
                    "tindakan": "Haziq hantar kenderaan operasi ke bengkel penyelenggaraan",
                    "pihak_berkaitan": "Irfan (Lead)",  # Misattributed to delegator by LLM
                    "sasaran_status": "Esok petang",
                },
                {
                    "tindakan": "Danish check log pelayan notifikasi dan fix bug paparan",
                    "pihak_berkaitan": "Irfan (Lead)",  # Misattributed to delegator by LLM
                    "sasaran_status": "Hari Khamis",
                },
            ],
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)
        by_pic = {a.pihak_berkaitan: a for a in res.tindakan_susulan}
        self.assertIn("Haziq (Ops)", by_pic, f"Failed to override PIC to Haziq: {res.tindakan_susulan}")
        self.assertIn("Danish (Tech)", by_pic, f"Failed to override PIC to Danish: {res.tindakan_susulan}")
        self.assertTrue(
            by_pic["Haziq (Ops)"].tindakan.startswith("Hantar kenderaan operasi"),
            f"Leading PIC name not stripped: {by_pic['Haziq (Ops)'].tindakan}",
        )
        self.assertTrue(
            by_pic["Danish (Tech)"].tindakan.startswith("Check log pelayan notifikasi"),
            f"Leading PIC name not stripped: {by_pic['Danish (Tech)'].tindakan}",
        )

    def test_final_polish_fix5_closing_commitments_without_recap_and_no_deadline_bleed(self):
        """
        Final Polish Fix 5:
        - Explicit closing first-person commitments ('Saya pula akan ...', 'Saya akan ...') are captured in Section 4
          and excluded from Section 2 even without a 'Mari kita rumuskan' recap header.
        - grounded_deadline_for_task never bleeds a deadline from an earlier unrelated turn by the same speaker.
        """
        transcript = (
            "<v Puan Zahra (Pengerusi)>Selamat pagi semua. Hari ini kita menyemak perolehan suku pertama.\n"
            "<v Puan Zahra (Pengerusi)>Mari kita mulakan dengan status sebut harga pembekal rangkaian.\n"
            "<v Cik Wong (Kewangan)>Setakat ini, laporan perbandingan kos perisian perlu dihantar kepada audit sebelum hari Isnin.\n"
            "<v Puan Zahra (Pengerusi)>Bagaimana pula dengan pelan pembayaran tahunan?\n"
            "<v Encik Razak (Perolehan)>Pembayaran tahunan sekaligus memberi potongan volum sebanyak 8 peratus.\n"
            "<v Encik Razak (Perolehan)>Saya akan menghantar surat makluman rasmi rundingan harga sebelum hari Khamis ini.\n"
            "<v Cik Wong (Kewangan)>Saya pula akan mengemas kini jadual aliran tunai perolehan suku pertama berdasarkan sasaran penjimatan baharu.\n"
            "<v Puan Zahra (Pengerusi)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        raw_json = {
            "title": "MESYUARAT SEMAKAN PEROLEHAN SUKU PERTAMA",
            "tindakan_susulan": [
                {
                    "tindakan": "Mengemas kini jadual aliran tunai perolehan suku pertama berdasarkan sasaran penjimatan baharu",
                    "pihak_berkaitan": "Cik Wong (Kewangan)",
                    "sasaran_status": "Hari Isnin",  # LLM erroneously bled from Cik Wong's earlier unrelated turn!
                }
            ],
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)

        # Closing commitments must NOT leak into Section 2
        sec2_text = " ".join(sp for tp in res.perkara_dibincangkan for sp in tp.subpoints).lower()
        self.assertNotIn("surat makluman rasmi rundingan harga", sec2_text)
        self.assertNotIn("jadual aliran tunai perolehan", sec2_text)

        # Both closing commitments must be captured in Section 4
        by_pic = {a.pihak_berkaitan: a for a in res.tindakan_susulan}
        self.assertIn("Encik Razak (Perolehan)", by_pic, f"Missed Encik Razak closing commitment: {res.tindakan_susulan}")
        self.assertIn("khamis", by_pic["Encik Razak (Perolehan)"].sasaran_status.lower())
        self.assertIn("Cik Wong (Kewangan)", by_pic, f"Missed Cik Wong closing commitment: {res.tindakan_susulan}")
        # Cik Wong's undated cashflow task must NOT inherit 'Hari Isnin' from her earlier unrelated turn
        self.assertEqual(
            by_pic["Cik Wong (Kewangan)"].sasaran_status,
            "Tidak dinyatakan",
            f"Deadline bled from unrelated earlier turn: {by_pic['Cik Wong (Kewangan)']}",
        )

    def test_mobile_release_early_status_updates_compound_actions_and_morphology(self):
        """
        Verifies the 3 remaining content-extraction issues:
        1. Early .vtt status updates starting with 'Selamat pagi...' / 'Hai semua...' (iOS TestFlight,
           Android AAB/Android 15, QA 140 regression tests) are preserved in Section 2 with greetings stripped.
        2. Compound action items in the same sentence (App Store Connect privacy + bilingual release notes;
           verification tests at 4 PM + updating test case statuses before leaving) are preserved completely without truncation.
        3. Section 2 items are grouped under the correct subtopic (Android 10% rollout under release submission,
           not iOS performance) and formal Malaysian Malay morphology ('Pengemaskinian', 'dilaksanakan') is enforced.
        """
        vtt = (
            "WEBVTT\n\n"
            "00:00:02.000 --> 00:00:11.295\n"
            "<v Taufik (Mobile Engineering Lead)>Selamat pagi semua. Terima kasih kerana menyertai sesi semakan kesiapsiagaan rilis aplikasi mudah alih versi 3.2 bagi platform iOS dan Android.\n\n"
            "00:01:39.988 --> 00:01:48.373\n"
            "<v Hannah (iOS Developer)>Selamat pagi Taufik. Binaan akhir untuk iOS sudah dimuat naik ke TestFlight dan telah melalui ujian dalaman tanpa ralat kritikal.\n\n"
            "00:03:21.723 --> 00:03:30.693\n"
            "<v Zul (Android Developer)>Selamat pagi semua. Untuk Android pula, pakej AAB sudah dijana dan ujian pada peranti berskrin lipat serta versi Android 15 telah selesai.\n\n"
            "00:05:12.026 --> 00:05:21.321\n"
            "<v Mira (Mobile QA Lead)>Hai semua, pasukan QA telah melengkapkan 140 kes ujian regresi bagi aliran log masuk biometrik, notifikasi push, dan pembayaran dalam aplikasi.\n\n"
            "00:07:09.290 --> 00:07:16.310\n"
            "<v Taufik (Mobile Engineering Lead)>Bagus. Mira, adakah sebarang isu berstatus tinggi yang masih terbuka daripada kitaran ujian regresi semalam?\n\n"
            "00:08:39.246 --> 00:08:49.906\n"
            "<v Mira (Mobile QA Lead)>Ada satu isu berstatus sederhana pada Android apabila pengguna menukar sambungan daripada Wi-Fi kepada data selular semasa memuat naik lampiran resit bersaiz besar.\n\n"
            "00:10:37.580 --> 00:10:48.175\n"
            "<v Zul (Android Developer)>Saya sudah mengenal pasti puncanya. Klien rangkaian semasa tidak mengaktifkan semula permintaan tertunda secara automatik selepas pertukaran antara muka rangkaian.\n\n"
            "00:12:43.947 --> 00:12:54.152\n"
            "<v Zul (Android Developer)>Saya sedang mengemas kini modul muat naik supaya menyokong penyambungan semula secara automatik dan mengehadkan saiz imej kepada 4 megabait sebelum dihantar.\n\n"
            "00:14:38.533 --> 00:14:47.633\n"
            "<v Taufik (Mobile Engineering Lead)>Bagaimana pula dengan prestasi aplikasi di iOS? Hannah, adakah sebarang amaran daripada semakan Apple App Store atau metrik Xcode Organizer?\n\n"
            "00:16:29.907 --> 00:16:41.802\n"
            "<v Hannah (iOS Developer)>Tiada penolakan daripada semakan awal, cuma kita perlu kemas kini maklumat pendedahan privasi dalam App Store Connect kerana SDK analitik baharu mengumpul pengecam peranti tanpa nama.\n\n"
            "00:18:36.274 --> 00:18:47.194\n"
            "<v Hannah (iOS Developer)>Saya juga telah mengurangkan masa permulaan sejuk atau cold start aplikasi sebanyak 18 peratus dengan menangguhkan inisialisasi modul peta sehingga skrin lokasi dibuka.\n\n"
            "00:20:35.144 --> 00:20:43.659\n"
            "<v Mira (Mobile QA Lead)>Kadar ranap atau crash-free sessions dalam ujian beta setakat ini mencapai 99.82 peratus untuk iOS dan 99.74 peratus untuk Android.\n\n"
            "00:22:33.479 --> 00:22:41.214\n"
            "<v Taufik (Mobile Engineering Lead)>Angka yang sangat kukuh. Bilakah kita merancang untuk menghantar binaan akhir ke Apple App Store dan Google Play Store?\n\n"
            "00:24:29.671 --> 00:24:40.461\n"
            "<v Zul (Android Developer)>Sebaik sahaja tampalan muat naik rangkaian disahkan oleh Mira pada petang ini, binaan Android boleh dimuat naik ke trek pengeluaran berperingkat 10 peratus esok pagi.\n\n"
            "00:26:28.006 --> 00:26:37.496\n"
            "<v Hannah (iOS Developer)>Untuk iOS pula, saya akan mengemas kini borang privasi App Store Connect hari ini dan menghantar binaan akhir untuk semakan rasmi Apple esok pagi.\n\n"
            "00:28:10.277 --> 00:28:18.662\n"
            "<v Taufik (Mobile Engineering Lead)>Mari kita rumuskan tindakan susulan utama. Zul akan menyiapkan pembetulan muat naik rangkaian Android menjelang jam 3 petang ini.\n\n"
            "00:29:43.446 --> 00:29:51.896\n"
            "<v Mira (Mobile QA Lead)>Saya akan menjalankan ujian pengesahan bagi tampalan tersebut pada jam 4 petang dan mengemas kini status kes ujian sebelum pulang.\n\n"
            "00:31:36.426 --> 00:31:44.746\n"
            "<v Hannah (iOS Developer)>Saya akan melengkapkan kemas kini pendedahan privasi App Store Connect dan menyediakan nota rilis dwibahasa menjelang esok pagi.\n\n"
            "00:33:19.768 --> 00:33:26.593\n"
            "<v Taufik (Mobile Engineering Lead)>Terima kasih semua atas persediaan rapi menjelang pelancaran versi 3.2. Selamat pagi dan selamat bekerja."
        )
        transcript, _ = main.parse_vtt(vtt)
        raw_json = {
            "title": "MESYUARAT KESIAPSIAGAAN RILIS APLIKASI MUDAH ALIH VERSI 3.2 (IOS & ANDROID)",
            "keputusan_mesyuarat": [
                "Pengemas kini maklumat pendedahan privasi dalam App Store Connect diluluskan.",
                "Pembetulan modul muat naik untuk Android dilaksana menjelang jam 3 petang hari ini.",
            ],
            "tindakan_susulan": [
                {
                    "tindakan": "Menyiapkan pembetulan muat naik rangkaian Android",
                    "pihak_berkaitan": "Zul (Android Developer)",
                    "sasaran_status": "Jam 3 petang ini",
                },
                {
                    "tindakan": "Menjalankan ujian pengesahan bagi tampalan tersebut",
                    "pihak_berkaitan": "Mira (Mobile QA Lead)",
                    "sasaran_status": "Jam 4 petang",
                },
                {
                    "tindakan": "Melengkapkan kemas kini pendedahan privasi App Store Connect",
                    "pihak_berkaitan": "Hannah (iOS Developer)",
                    "sasaran_status": "Esok pagi",
                },
            ],
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)

        # 1. Early status updates must be preserved in Section 2 Topic 1 (without greeting prefixes)
        self.assertGreaterEqual(len(res.perkara_dibincangkan), 4)
        sec2_all = " ".join(sp for tp in res.perkara_dibincangkan for sp in tp.subpoints)
        self.assertIn("TestFlight", sec2_all)
        self.assertIn("pakej AAB", sec2_all)
        self.assertIn("Android 15", sec2_all)
        self.assertIn("140 kes ujian regresi", sec2_all)
        for tp in res.perkara_dibincangkan:
            for sp in tp.subpoints:
                self.assertFalse(sp.lower().startswith(("selamat pagi", "hai semua", "taufik.")), f"Greeting prefix leaked: {sp}")

        # 2. Android 10% phased rollout must NOT be placed under 'Prestasi Aplikasi di iOS'
        ios_topics = [tp for tp in res.perkara_dibincangkan if "prestasi aplikasi di ios" in tp.tajuk.lower()]
        self.assertEqual(len(ios_topics), 1)
        ios_subs = " ".join(ios_topics[0].subpoints)
        self.assertNotIn("10 peratus", ios_subs, f"Android 10% rollout bled into iOS topic: {ios_subs}")

        # 3. Formal Malay morphology in Section 3 ('Pengemaskinian', 'dilaksanakan')
        sec3_joined = " ".join(res.keputusan_mesyuarat)
        self.assertIn("Pengemaskinian", sec3_joined)
        self.assertNotIn("Pengemas kini ", sec3_joined)
        self.assertIn("dilaksanakan", sec3_joined)
        self.assertNotIn("dilaksana ", sec3_joined)

        # 4. Compound action items in Section 4 must preserve secondary clauses completely
        by_pic = {a.pihak_berkaitan: a.tindakan for a in res.tindakan_susulan}
        self.assertIn("mengemas kini status kes ujian", by_pic["Mira (Mobile QA Lead)"].lower())
        self.assertIn("menyediakan nota rilis dwibahasa", by_pic["Hannah (iOS Developer)"].lower())

    def test_anti_hallucination_post_processing_subset_dedup_and_grounding_safeguard(self):
        """
        Verifies the anti-hallucination & Section 4 post-processing improvements:
        1. Doubled verbs ('Mengongsikan menyediakan...') and trailing dangling relative/conjunction words ('... terbesar yang') are cleaned.
        2. Redundant subset action rows for the same owner (e.g. 'Memulakan permohonan akaun pedagang serantau dan persediaan infrastruktur AWS Jakarta'
           + 'Memulai persediaan infrastruktur AWS Jakarta' with 'Tidak dinyatakan') are deduplicated into 1 complete row.
        3. Headless 'Saya boleh bantu menyelaraskan...' preserves grammatical subject ('Pasukan menawarkan untuk membantu menyelaraskan...').
        4. Ungrounded 'oleh pihak pembekal dan unit pengurusan kenderaan' and verbatim Section 2 status duplicates are stripped from Section 3.
        5. Programmatic grounding safeguard detects ungrounded currencies, percentages, numbers, and actors.
        """
        from doc_text_utils import clean_doc_action_task
        from minutes_core import find_ungrounded_quantitative_or_entity_tokens

        # 1. Double verb + trailing 'yang' cleanup
        cleaned_task = clean_doc_action_task(
            "Mengongsikan menyediakan pelan penutupan terperinci berserta tarikh tandatangan sasaran untuk lima kontrak perusahaan terbesar yang"
        )
        self.assertEqual(
            cleaned_task,
            "Menyediakan pelan penutupan terperinci berserta tarikh tandatangan sasaran untuk lima kontrak perusahaan terbesar",
        )

        # 2. Headless 'Saya boleh bantu menyelaraskan...' subject preservation
        bantu_line = main.clean_third_person_pronouns(
            "Saya boleh bantu menyelaraskan data perjalanan rasmi bersama bahagian kewangan."
        )
        self.assertFalse(bantu_line.lower().startswith("bantu "), f"Headless clause remained: {bantu_line}")
        self.assertTrue(bantu_line.startswith("Pasukan menawarkan untuk membantu menyelaraskan"), f"Got: {bantu_line}")

        # 3. Same-owner subset action deduplication & Section 3 ungrounded actor stripping
        transcript = (
            "<v Dr. Hakimah (Sustainability & ESG Lead)>Selamat petang semua. Terima kasih kerana menyertai mesyuarat kemajuan inisiatif kelestarian.\n"
            "<vDr. Hakimah>Mari kita mulakan dengan metrik penggunaan tenaga dan penjimatan elektrik di bangunan pejabat kita.\n"
            "<v Faizal (Facilities & Operations Manager)>Selepas menukar 85 peratus pencahayaan kepada lampu LED pintar, bil elektrik bulanan menurun sebanyak 14 peratus.\n"
            "<v Aidil (Procurement & Fleet Coordinator)>Untuk kenderaan syarikat, kami sedang menilai dua kenderaan hibrid bagi menggantikan van lama yang sudah melebihi lapan tahun.\n"
            "<v Dr. Hakimah (Sustainability & ESG Lead)>Mari kita rumuskan langkah seterusnya minggu ini. Faizal akan memulakan permohonan akaun pedagang serantau dan persediaan infrastruktur AWS Jakarta.\n"
            "<v Faizal (Facilities & Operations Manager)>Difahami. Permohonan pendaftaran akan dihantar selewat-lewatnya hari Jumaat ini.\n"
            "<v Aidil (Procurement & Fleet Coordinator)>Saya pula akan mengmuktamadkan kertas perbandingan kos kenderaan hibrid menjelang hujung bulan ini.\n"
            "<v Dr. Hakimah (Sustainability & ESG Lead)>Terima kasih semua. Mesyuarat ditangguhkan."
        )
        raw_json = {
            "title": "MESYUARAT KEMAJUAN INISIATIF KELESTARIAN",
            "perkara_dibincangkan": [
                {
                    "tajuk": "Metrik Penggunaan Tenaga",
                    "subpoints": [
                        "Selepas menukar 85 peratus pencahayaan kepada lampu LED pintar, bil elektrik bulanan menurun sebanyak 14 peratus.",
                        "Untuk kenderaan syarikat, pihak syarikat sedang menilai dua kenderaan hibrid bagi menggantikan van lama yang sudah melebihi lapan tahun.",
                    ],
                }
            ],
            "keputusan_mesyuarat": [
                # Pure Section 2 status copy (not a decision) -> should be filtered out
                "Bil elektrik bulanan menurun sebanyak 14 peratus selepas menukar 85 peratus pencahayaan kepada lampu LED pintar.",
                # Hallucinated 'oleh pihak pembekal dan unit pengurusan kenderaan' + literal 'untuk menyebabkan'
                "Ketetapan pelaksanaan: Penilaian dua kenderaan hibrid untuk menyebabkan penjimatan karbon sedang dilaksanakan oleh pihak pembekal dan unit pengurusan kenderaan.",
            ],
            "tindakan_susulan": [
                {
                    "tindakan": "Memulakan permohonan akaun pedagang serantau dan persediaan infrastruktur AWS Jakarta",
                    "pihak_berkaitan": "Faizal (Facilities & Operations Manager)",
                    "sasaran_status": "Hari Jumaat ini",
                },
                {
                    "tindakan": "Memulai persediaan infrastruktur AWS Jakarta",
                    "pihak_berkaitan": "Faizal (Facilities & Operations Manager)",
                    "sasaran_status": "Tidak dinyatakan",
                },
                {
                    "tindakan": "Mengmuktamadkan kertas perbandingan kos kenderaan hibrid yang",
                    "pihak_berkaitan": "Aidil (Procurement & Fleet Coordinator)",
                    "sasaran_status": "Hujung bulan ini",
                },
            ],
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)

        # Verify Section 4 subset row for Faizal is dropped and morphology/dangling 'yang' for Aidil is fixed
        faizal_rows = [a for a in res.tindakan_susulan if "Faizal" in a.pihak_berkaitan]
        self.assertEqual(len(faizal_rows), 1, f"Redundant subset row for Faizal was not dropped: {faizal_rows}")
        self.assertIn("permohonan akaun pedagang serantau", faizal_rows[0].tindakan.lower())
        self.assertIn("Hari Jumaat", faizal_rows[0].sasaran_status)

        aidil_rows = [a for a in res.tindakan_susulan if "Aidil" in a.pihak_berkaitan]
        self.assertEqual(len(aidil_rows), 1)
        self.assertTrue(aidil_rows[0].tindakan.startswith("Memuktamadkan"), f"Got: {aidil_rows[0].tindakan}")
        self.assertFalse(aidil_rows[0].tindakan.lower().endswith(" yang"), f"Dangling 'yang' remained: {aidil_rows[0].tindakan}")

        # Verify Section 3 filters out pure Section 2 status copy, strips 'oleh pihak pembekal dan unit pengurusan kenderaan', and fixes 'untuk menyebabkan' -> 'supaya'
        sec3_joined = " ".join(res.keputusan_mesyuarat)
        self.assertNotIn("pihak pembekal", sec3_joined.lower())
        self.assertNotIn("unit pengurusan kenderaan", sec3_joined.lower())
        self.assertNotIn("untuk menyebabkan", sec3_joined.lower())
        self.assertIn("supaya", sec3_joined.lower())

        # 4. Verify grounding safeguard helper directly
        warnings = find_ungrounded_quantitative_or_entity_tokens(
            "Kos projek ialah RM99,000 dengan penjimatan 75 peratus bagi 450 unit oleh pihak pembekal.",
            transcript,
            ["Dr. Hakimah", "Faizal", "Aidil"],
        )
        self.assertTrue(any("ungrounded_currency:RM99,000" in w for w in warnings))
        self.assertTrue(any("ungrounded_percentage:75 peratus" in w for w in warnings))
        self.assertTrue(any("ungrounded_number:450" in w for w in warnings))
        self.assertTrue(any("ungrounded_actor:pihak pembekal" in w for w in warnings))


class TestOutputFilenamesAndPersistentQueueHistory(unittest.TestCase):
    """Smoke & regression tests for `build_output_filename` and permanent `AIQueueTracker` JSON history."""

    def test_build_output_filename_stem_prefixes_sanitization_and_caps(self):
        # 1. Exact required contract
        self.assertEqual(
            main.build_output_filename("test988.wav", "vtt", "53d9d2d9"),
            "test988_53d9d2d9.vtt",
        )
        # 2. Leading upload UUID prefixes stripped cleanly
        self.assertEqual(
            main.build_output_filename(
                "ba891e7b-612c-416c-83f4-1a5e6d18d372__test988.wav",
                "vtt",
                "53d9d2d9",
            ),
            "test988_53d9d2d9.vtt",
        )
        self.assertEqual(
            main.build_output_filename(
                "ba891e7b-612c-416c-83f4-1a5e6d18d372_test988.wav",
                "pdf",
                "AB12CD34",
            ),
            "test988_ab12cd34.pdf",
        )
        self.assertEqual(
            main.build_output_filename(
                "0123456789abcdef0123456789abcdef_test988.mp4",
                ".docx",
                "53d9d2d9",
            ),
            "test988_53d9d2d9.docx",
        )
        # 3. Spaces, special chars, consecutive underscores, and dots
        self.assertEqual(
            main.build_output_filename("  Mesyuarat   Khas @ HQ!! (Siri #2).mp3 ", "vtt", "11223344"),
            "Mesyuarat_Khas_HQ_Siri_2_11223344.vtt",
        )
        # 4. Path traversal & Windows/POSIX directory prefixes stripped safely
        self.assertEqual(
            main.build_output_filename("..\\..\\secret\\dir\\laporan..sulit..final.wav", "vtt", "cafebabe"),
            "laporan_sulit_final_cafebabe.vtt",
        )
        self.assertEqual(
            main.build_output_filename("../../../", "vtt", "deadbeef"),
            "recording_deadbeef.vtt",
        )
        self.assertEqual(
            main.build_output_filename("___...___", "pdf", "deadbeef"),
            "meeting_deadbeef.pdf",
        )
        # 5. Long stem capped at 60 chars before `_<unique_id>.<ext>`
        long_name = ("A" * 95) + ".wav"
        built_long = main.build_output_filename(long_name, "vtt", "87654321")
        self.assertEqual(built_long, ("A" * 60) + "_87654321.vtt")

        # 6. Pair helper `build_export_filenames` shares 8-hex suffix across PDF & DOCX
        pdf_name, docx_name = main.build_export_filenames("test988.wav", unique_id="53d9d2d9")
        self.assertEqual(pdf_name, "test988_53d9d2d9.pdf")
        self.assertEqual(docx_name, "test988_53d9d2d9.docx")

    def test_persistent_queue_history_survives_restart_never_evicts_and_deletes_cleanly(self):
        import asyncio
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            history_file = os.path.join(tmpdir, "queue_history.json")
            retry_audio = os.path.join(tmpdir, "retry_sample.wav")
            with open(retry_audio, "wb") as af:
                af.write(b"RIFF0000WAVEfmt ")

            tracker1 = main.AIQueueTracker(max_concurrency=1, history_path=history_file)

            async def _populate_jobs():
                ids = []
                # Run 15 completed jobs (> old maxlen=10) to verify ZERO auto-eviction
                for idx in range(15):
                    async with tracker1.track(
                        "Audio to VTT",
                        f"rakaman_{idx:02d}.wav",
                        media_type="audio",
                        task_kwargs={"language": "ms", "non_json_obj": object()},
                    ) as jid:
                        tracker1.set_outputs(
                            jid,
                            {
                                "canvas_job_id": f"canvas_{idx:04d}",
                                "vtt_url": f"/api/v1/vtt/rakaman_{idx:02d}_53d9d2d9.vtt",
                                "evil_url": "javascript:alert(1)",
                            },
                        )
                        ids.append(jid)

                # Also record 1 failed job with an existing source file on disk
                failed_id = None
                try:
                    async with tracker1.track(
                        "Audio to VTT",
                        "gagal_ujian.wav",
                        file_path=retry_audio,
                        media_type="audio",
                        retry_kind="transcribe_vtt",
                        task_kwargs={"language": "ms"},
                    ) as fid:
                        failed_id = fid
                        raise RuntimeError("Simulated GPU OOM")
                except RuntimeError:
                    pass
                return ids, failed_id

            completed_ids, failed_id = asyncio.run(_populate_jobs())
            self.assertEqual(len(tracker1.recent), 16, "Permanent history must retain all 16 jobs without eviction")
            self.assertTrue(os.path.isfile(history_file), "queue_history.json must be written atomically to disk")

            # Verify JSON on disk is valid UTF-8 and contains no non-primitive objects
            with open(history_file, "r", encoding="utf-8") as hf:
                disk_records = json.load(hf)
            self.assertEqual(len(disk_records), 16)
            self.assertNotIn("evil_url", disk_records[1]["outputs"])
            self.assertNotIn("non_json_obj", disk_records[1]["_task_kwargs"])

            # Inject stale thumbnail_url into disk JSON to test startup fail-open re-validation
            disk_records[1]["thumbnail_url"] = "http://localhost:8000/api/v1/queue/thumbnail/nonexistent_job"
            disk_records[1]["_thumb_path"] = os.path.join(tmpdir, "missing_thumb.jpg")
            with open(history_file, "w", encoding="utf-8") as hf:
                json.dump(disk_records, hf)

            # Simulate server restart with a brand-new AIQueueTracker instance
            tracker2 = main.AIQueueTracker(max_concurrency=1, history_path=history_file)
            status2 = tracker2.get_status()
            self.assertIn("active", status2)
            self.assertIn("queued", status2)
            self.assertIn("recent", status2)
            self.assertEqual(len(status2["recent"]), 16)

            # Most recent failed job has retry_audio on disk -> can_retry True
            self.assertEqual(status2["recent"][0]["id"], failed_id)
            self.assertTrue(status2["recent"][0]["can_retry"])

            # Stale thumbnail must be cleared on reload
            self.assertIsNone(status2["recent"][1]["thumbnail_url"])
            self.assertEqual(
                status2["recent"][1]["outputs"].get("vtt_url"),
                "/api/v1/vtt/rakaman_14_53d9d2d9.vtt",
            )

            # Updating outputs on an already-finished job persists immediately
            target_completed_id = completed_ids[-1]
            tracker2.set_outputs(
                target_completed_id,
                {"vtt_url": "/api/v1/vtt/rakaman_14_updated1.vtt"},
            )
            tracker3 = main.AIQueueTracker(max_concurrency=1, history_path=history_file)
            reloaded_rec = next(r for r in tracker3.get_status()["recent"] if r["id"] == target_completed_id)
            self.assertEqual(reloaded_rec["outputs"]["vtt_url"], "/api/v1/vtt/rakaman_14_updated1.vtt")

            # Removing source file on disk recomputes can_retry=False on reload
            os.unlink(retry_audio)
            tracker4 = main.AIQueueTracker(max_concurrency=1, history_path=history_file)
            self.assertFalse(tracker4.get_status()["recent"][0]["can_retry"])

            # Explicit DELETE via API endpoint removes record permanently across restarts
            with patch.object(main, "ai_queue_tracker", tracker4):
                client = TestClient(app)
                del_resp = client.delete(f"/api/v1/queue/{failed_id}")
                self.assertEqual(del_resp.status_code, 200)
                self.assertEqual(del_resp.json().get("deleted_id"), failed_id)

            tracker5 = main.AIQueueTracker(max_concurrency=1, history_path=history_file)
            remaining_ids = [r["id"] for r in tracker5.get_status()["recent"]]
            self.assertEqual(len(remaining_ids), 15)
            self.assertNotIn(failed_id, remaining_ids)

            # Corrupt JSON fail-open check
            corrupt_path = os.path.join(tmpdir, "corrupt_history.json")
            with open(corrupt_path, "w", encoding="utf-8") as cf:
                cf.write("{not valid json!!!")
            tracker_corrupt = main.AIQueueTracker(max_concurrency=1, history_path=corrupt_path)
            self.assertEqual(tracker_corrupt.get_status()["recent"], [])

    def test_concurrent_meeting_16_and_17_file_resolution_and_queue_no_cache_headers(self):
        """
        Proves:
        1. Two concurrent `process_meeting_file_tool` requests for `meeting_16...` and `meeting_17...`
           (including partial/truncated names or concurrent 'recent' fallbacks) each lock in and process
           strictly their own target file before waiting on AI_QUEUE_SEMAPHORE.
        2. GET /api/v1/queue/status returns strict Cache-Control: no-store, no-cache, must-revalidate headers.
        """
        import asyncio
        import tempfile
        import time

        with tempfile.TemporaryDirectory() as tmp_uploads:
            user_dir = os.path.join(tmp_uploads, "user_concurrent")
            os.makedirs(user_dir, exist_ok=True)
            history_file = os.path.join(tmp_uploads, "concurrent_queue_history.json")
            isolated_tracker = main.AIQueueTracker(max_concurrency=1, history_path=history_file)

            f16 = os.path.join(user_dir, "8e094bc4-8397-48f9-ac7a-6172607f8c4b__meeting_16_ai_hallucination_eval_36min.vtt")
            f17 = os.path.join(user_dir, "30371848-8986-4790-9aa6-06990efc751a__meeting_17_cs_curriculum_advisory_40min.vtt")

            vtt_16 = (
                "WEBVTT\n\n"
                "00:00:01.000 --> 00:00:10.000\n"
                "<v Dr. Faiz>Selamat pagi semua. Hari ini kita menyemak penilaian kadar halusinasi model penjanaan minit mesyuarat automatik bagi mesyuarat enam belas.\n\n"
                "00:00:11.000 --> 00:00:22.000\n"
                "<v Aqilah>Saya akan memuktamadkan laporan metrik halusinasi menjelang hari Khamis ini.\n"
            )
            vtt_17 = (
                "WEBVTT\n\n"
                "00:00:01.000 --> 00:00:10.000\n"
                "<v Prof. Nizam>Selamat pagi ahli jawatankuasa. Agenda mesyuarat tujuh belas hari ini ialah semakan kurikulum sains komputer bersama panel penasihat industri.\n\n"
                "00:00:11.000 --> 00:00:22.000\n"
                "<v Dr. Liyana>Saya akan mengemas kini silibus kejuruteraan perisian sebelum hari Jumaat ini.\n"
            )

            now = time.time()
            with open(f16, "w", encoding="utf-8") as f:
                f.write(vtt_16)
            os.utime(f16, (now - 30, now - 30))

            with open(f17, "w", encoding="utf-8") as f:
                f.write(vtt_17)
            os.utime(f17, (now - 10, now - 10))

            def _make_stub_minutes(title_str: str) -> main.SVMeetingMinutes:
                return main.SVMeetingMinutes(
                    title=title_str,
                    executive_summary="Ringkasan eksekutif mesyuarat.",
                    key_discussion_points=["Agenda Utama: Perbincangan berjalan lancar."],
                    decisions_made=["Keputusan dipersetujui."],
                    action_items=[main.ActionItem(task="Menyiapkan laporan", assignee="Ahli", deadline="Jumaat", status="Pending")],
                    metadata=main.MeetingMetadata(),
                    asas_penyediaan="Ringkasan berstruktur.",
                    ucapan_pengerusi=["Pengerusi membuka mesyuarat."],
                    perkara_dibincangkan=[main.TopicDiscussion(tajuk="Agenda Utama", subpoints=["Perbincangan berjalan lancar."])],
                    keputusan_mesyuarat=["Keputusan dipersetujui."],
                    tindakan_susulan=[main.ActionRow(bil="01", tindakan="Menyiapkan laporan", pihak_berkaitan="Ahli", sasaran_status="Jumaat")],
                    penutup="Mesyuarat ditangguhkan.",
                    pengesahan_sebelum_edaran="Disemak oleh urus setia.",
                )

            seen_transcripts = []

            async def _fake_ollama(transcript: str, custom_title=None):
                seen_transcripts.append(transcript)
                await asyncio.sleep(0.05)
                if "kurikulum sains komputer" in transcript.lower():
                    return _make_stub_minutes("MESYUARAT KURIKULUM SAINS KOMPUTER 17")
                return _make_stub_minutes("MESYUARAT PENILAIAN HALUSINASI AI 16")

            with patch.object(main, "LIBRECHAT_UPLOADS_DIR", tmp_uploads), \
                 patch.object(main, "BASE_DIR", tmp_uploads), \
                 patch.object(main, "ai_queue_tracker", isolated_tracker), \
                 patch.object(main, "get_latest_librechat_attached_file", return_value=None), \
                 patch("main.generate_meeting_minutes_via_ollama", side_effect=_fake_ollama):

                # 1. Verify truncated/partial filename matching ('meeting_17_cs_curriculum...' & 'meeting_17_cs_curriculum.vtt')
                self.assertEqual(os.path.abspath(main.find_target_file("meeting_17_cs_curriculum...")), os.path.abspath(f17))
                self.assertEqual(os.path.abspath(main.find_target_file("meeting_17_cs_curriculum.vtt")), os.path.abspath(f17))
                self.assertEqual(os.path.abspath(main.find_target_file("30371848-8986-4790-9aa6-06990efc751a")), os.path.abspath(f17))

                # 2. Run two concurrent requests (one for meeting_16, one for meeting_17_cs_curriculum...)
                async def _run_explicit_concurrent():
                    req16 = main.ProcessMeetingToolRequest(file_name="meeting_16_ai_hallucination_eval_36min.vtt")
                    req17 = main.ProcessMeetingToolRequest(file_name="meeting_17_cs_curriculum...")
                    r16, r17 = await asyncio.gather(
                        main.process_meeting_file_tool(req16),
                        main.process_meeting_file_tool(req17),
                    )
                    if main.BACKGROUND_TASKS:
                        await asyncio.gather(*list(main.BACKGROUND_TASKS))
                    return r16, r17

                res16, res17 = asyncio.run(_run_explicit_concurrent())
                self.assertTrue(res16.success and res17.success)
                # Both distinct transcripts must have been processed (one sync, one fast-ack background)
                self.assertEqual(len(seen_transcripts), 2)
                self.assertTrue(any("halusinasi" in t.lower() for t in seen_transcripts))
                self.assertTrue(any("kurikulum sains komputer" in t.lower() for t in seen_transcripts))
                seen_transcripts.clear()

                # 3. Run two concurrent generic 'recent' requests and verify in-flight de-confliction
                #    processes both distinct files (meeting_17 and meeting_16) instead of running meeting_17 twice
                async def _run_recent_concurrent():
                    r_a = main.ProcessMeetingToolRequest(file_name="recent")
                    r_b = main.ProcessMeetingToolRequest(file_name="recent")
                    ra, rb = await asyncio.gather(
                        main.process_meeting_file_tool(r_a),
                        main.process_meeting_file_tool(r_b),
                    )
                    if main.BACKGROUND_TASKS:
                        await asyncio.gather(*list(main.BACKGROUND_TASKS))
                    return ra, rb

                res_a, res_b = asyncio.run(_run_recent_concurrent())
                self.assertTrue(res_a.success and res_b.success)
                self.assertEqual(len(seen_transcripts), 2)
                self.assertTrue(any("halusinasi" in t.lower() for t in seen_transcripts))
                self.assertTrue(any("kurikulum sains komputer" in t.lower() for t in seen_transcripts))

                # 4. Verify GET /api/v1/queue/status returns non-cached headers
                client = TestClient(app)
                q_resp = client.get("/api/v1/queue/status")
                self.assertEqual(q_resp.status_code, 200)
                cc_header = q_resp.headers.get("cache-control", "").lower()
                self.assertIn("no-store", cc_header)
                self.assertIn("no-cache", cc_header)
                self.assertIn("must-revalidate", cc_header)

    def test_fast_ack_background_queue_mode_when_semaphore_busy(self):
        """
        Verifies fast-ack background queue mode:
        1. When AI_QUEUE_SEMAPHORE is held by Job 1, Job 2 returns immediately (queued=True, position=#1)
           without blocking on Job 1.
        2. Once Job 1 releases the semaphore, Job 2 completes automatically in the background and
           updates AIQueueTracker with status='completed' and valid PDF/DOCX outputs.
        3. If a background-queued job raises an error, AIQueueTracker records status='failed' cleanly.
        """
        import asyncio
        import tempfile
        import time

        with tempfile.TemporaryDirectory() as tmp_uploads, tempfile.TemporaryDirectory() as tmp_hist:
            user_dir = os.path.join(tmp_uploads, "user_fastack")
            os.makedirs(user_dir, exist_ok=True)
            history_file = os.path.join(tmp_hist, "fastack_queue_history.json")
            isolated_tracker = main.AIQueueTracker(max_concurrency=1, history_path=history_file)

            f16 = os.path.join(user_dir, "8e094bc4-8397-48f9-ac7a-6172607f8c4b__meeting_16_ai_hallucination_eval_36min.vtt")
            f17 = os.path.join(user_dir, "30371848-8986-4790-9aa6-06990efc751a__meeting_17_cs_curriculum_advisory_40min.vtt")

            with open(f16, "w", encoding="utf-8") as f:
                f.write(
                    "WEBVTT\n\n00:00:01.000 --> 00:00:10.000\n"
                    "<v Dr. Faiz>Selamat pagi semua. Kita menyemak penilaian halusinasi model mesyuarat enam belas.\n\n"
                    "00:00:11.000 --> 00:00:20.000\n"
                    "<v Aqilah>Saya akan menyiapkan laporan metrik pada hari Khamis.\n"
                )
            with open(f17, "w", encoding="utf-8") as f:
                f.write(
                    "WEBVTT\n\n00:00:01.000 --> 00:00:10.000\n"
                    "<v Prof. Nizam>Selamat pagi. Mesyuarat tujuh belas menyemak kurikulum sains komputer bersama industri.\n\n"
                    "00:00:11.000 --> 00:00:20.000\n"
                    "<v Dr. Liyana>Saya akan mengemas kini silibus sebelum hari Jumaat.\n"
                )

            def _make_stub_minutes(title_str: str) -> main.SVMeetingMinutes:
                return main.SVMeetingMinutes(
                    title=title_str,
                    executive_summary="Ringkasan eksekutif mesyuarat.",
                    key_discussion_points=["Agenda Utama: Perbincangan berjalan lancar."],
                    decisions_made=["Keputusan dipersetujui."],
                    action_items=[main.ActionItem(task="Menyiapkan laporan", assignee="Ahli", deadline="Jumaat", status="Pending")],
                    metadata=main.MeetingMetadata(),
                    asas_penyediaan="Ringkasan berstruktur.",
                    ucapan_pengerusi=["Pengerusi membuka mesyuarat."],
                    perkara_dibincangkan=[main.TopicDiscussion(tajuk="Agenda Utama", subpoints=["Perbincangan berjalan lancar."])],
                    keputusan_mesyuarat=["Keputusan dipersetujui."],
                    tindakan_susulan=[main.ActionRow(bil="01", tindakan="Menyiapkan laporan", pihak_berkaitan="Ahli", sasaran_status="Jumaat")],
                    penutup="Mesyuarat ditangguhkan.",
                    pengesahan_sebelum_edaran="Disemak oleh urus setia.",
                )

            async def _scenario():
                job1_started = asyncio.Event()
                release_job1 = asyncio.Event()
                should_fail_bg = {"flag": False}

                async def _gated_ollama(transcript: str, custom_title=None):
                    if "halusinasi" in transcript.lower():
                        job1_started.set()
                        await release_job1.wait()
                        return _make_stub_minutes("MESYUARAT HALUSINASI 16")
                    if should_fail_bg["flag"]:
                        raise RuntimeError("Simulated Ollama timeout in background")
                    return _make_stub_minutes("MESYUARAT KURIKULUM 17")

                with patch.object(main, "LIBRECHAT_UPLOADS_DIR", tmp_uploads), \
                     patch.object(main, "BASE_DIR", tmp_uploads), \
                     patch.object(main, "ai_queue_tracker", isolated_tracker), \
                     patch.object(main, "get_latest_librechat_attached_file", return_value=None), \
                     patch("main.generate_meeting_minutes_via_ollama", side_effect=_gated_ollama):

                    # Start Job 1 (acquires semaphore and blocks on release_job1)
                    task1 = asyncio.create_task(
                        main.process_meeting_file_tool(
                            main.ProcessMeetingToolRequest(file_name="meeting_16_ai_hallucination_eval_36min.vtt")
                        )
                    )
                    await asyncio.wait_for(job1_started.wait(), timeout=2.0)

                    # Fire Job 2 while Job 1 holds AI_QUEUE_SEMAPHORE -> MUST return immediately (fast-ack)
                    t0 = time.monotonic()
                    res2 = await main.process_meeting_file_tool(
                        main.ProcessMeetingToolRequest(file_name="meeting_17_cs_curriculum_advisory_40min.vtt")
                    )
                    fast_ack_elapsed = time.monotonic() - t0
                    self.assertLess(fast_ack_elapsed, 0.5, "Job 2 must fast-ack immediately instead of blocking on Job 1")
                    self.assertTrue(res2.success)
                    self.assertTrue(res2.queued)
                    self.assertEqual(res2.queue_position, 1)
                    self.assertIn("Giliran AI", res2.markdown_minutes)
                    self.assertIn("meeting_17_cs_curriculum_advisory_40min.vtt", res2.markdown_minutes)
                    self.assertIsNotNone(res2.job_id)

                    # Verify Job 2 is immediately visible in AIQueueTracker queued list
                    mid_status = isolated_tracker.get_status()
                    self.assertIsNotNone(mid_status["active"])
                    self.assertEqual(len(mid_status["queued"]), 1)
                    self.assertEqual(mid_status["queued"][0]["id"], res2.job_id)

                    # Release Job 1 and wait for Job 1 + background Job 2 to finish
                    release_job1.set()
                    res1 = await task1
                    self.assertFalse(res1.queued)
                    self.assertEqual(res1.title, "MESYUARAT HALUSINASI 16")
                    if main.BACKGROUND_TASKS:
                        await asyncio.gather(*list(main.BACKGROUND_TASKS))

                    final_status = isolated_tracker.get_status()
                    self.assertIsNone(final_status["active"])
                    self.assertEqual(len(final_status["queued"]), 0)
                    rec2 = next((r for r in final_status["recent"] if r["id"] == res2.job_id), None)
                    self.assertIsNotNone(rec2)
                    self.assertEqual(rec2["status"], "completed")
                    self.assertTrue(rec2["outputs"].get("pdf_url", "").startswith("/api/v1/pdf/"))
                    self.assertTrue(rec2["outputs"].get("docx_url", "").startswith("/api/v1/docx/"))

                    # Also verify a failing background job records status='failed' cleanly without hanging
                    job1_started.clear()
                    release_job1.clear()
                    should_fail_bg["flag"] = True
                    task_hold = asyncio.create_task(
                        main.process_meeting_file_tool(
                            main.ProcessMeetingToolRequest(file_name="meeting_16_ai_hallucination_eval_36min.vtt")
                        )
                    )
                    await asyncio.wait_for(job1_started.wait(), timeout=2.0)
                    res_fail_ack = await main.process_meeting_file_tool(
                        main.ProcessMeetingToolRequest(file_name="meeting_17_cs_curriculum_advisory_40min.vtt")
                    )
                    self.assertTrue(res_fail_ack.queued)
                    release_job1.set()
                    await task_hold
                    if main.BACKGROUND_TASKS:
                        await asyncio.gather(*list(main.BACKGROUND_TASKS))
                    post_fail_status = isolated_tracker.get_status()
                    self.assertIsNone(post_fail_status["active"])
                    self.assertEqual(len(post_fail_status["queued"]), 0)
                    rec_fail = next((r for r in post_fail_status["recent"] if r["id"] == res_fail_ack.job_id), None)
                    self.assertIsNotNone(rec_fail)
                    self.assertEqual(rec_fail["status"], "failed")

            asyncio.run(_scenario())


class TestQueueEtaAndWaitingListContract(unittest.TestCase):
    """Verifies history-based median ETA countdown, outlier/overrun guards, and queued status schema."""

    def test_expected_duration_median_outlier_filtering_and_empty_fallback(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmpdir:
            empty_hist = os.path.join(tmpdir, "empty_queue_history.json")
            tracker = main.AIQueueTracker(max_concurrency=1, history_path=empty_hist)

            # 1. Empty history falls back cleanly to task-specific defaults
            self.assertEqual(tracker.get_expected_duration_sec("Minit Mesyuarat"), 180)
            self.assertEqual(tracker.get_expected_duration_sec("Audio to VTT"), 90)
            self.assertEqual(tracker.get_expected_duration_sec("Tugasan Lain"), 180)

            # 2. Instant (0s / <5s), failed/cancelled, and corrupt durations are ignored -> fallback 180s
            invalid_records = [
                {"id": "job0000001", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 0},
                {"id": "job0000002", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 4},
                {"id": "job0000003", "task_type": "Minit Mesyuarat", "status": "failed", "duration_seconds": 360},
                {"id": "job0000004", "task_type": "Minit Mesyuarat", "status": "cancelled", "duration_seconds": 420},
                {"id": "job0000005", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": None},
                {"id": "job0000006", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": "invalid"},
                {"id": "job0000007", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": True},
                {"id": "job0000008", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": float("nan")},
            ]
            self.assertEqual(
                main.AIQueueTracker._compute_expected_duration_from_records(invalid_records, "Minit Mesyuarat"),
                180,
            )

            # 3. Median resists extreme outliers and ignores 0s test entries, failed jobs, and other task types
            mixed_records = [
                {"id": "m_zero_01", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 0},
                {"id": "m_fail_01", "task_type": "Minit Mesyuarat", "status": "failed", "duration_seconds": 500},
                {"id": "vtt_ok_01", "task_type": "Audio to VTT", "status": "completed", "duration_seconds": 40},
                {"id": "m_valid_1", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 160},
                {"id": "m_valid_2", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 175},
                {"id": "m_valid_3", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 185},
                {"id": "m_valid_4", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 200},
                {"id": "m_outlier", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 950},
            ]
            self.assertEqual(
                main.AIQueueTracker._compute_expected_duration_from_records(mixed_records, "Minit Mesyuarat"),
                185,
            )
            self.assertEqual(
                main.AIQueueTracker._compute_expected_duration_from_records(mixed_records, "Audio to VTT"),
                40,
            )

            # 4. Window size bounds calculation to most recent valid completed jobs
            window_records = [
                {"id": f"recent_{i:02d}", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 120}
                for i in range(15)
            ] + [
                {"id": f"ancient_{i:02d}", "task_type": "Minit Mesyuarat", "status": "completed", "duration_seconds": 600}
                for i in range(10)
            ]
            self.assertEqual(
                main.AIQueueTracker._compute_expected_duration_from_records(window_records, "Minit Mesyuarat"),
                120,
            )

    def test_active_eta_counts_down_at_50_percent_handles_overrun_and_js_guards(self):
        import asyncio
        import re
        import subprocess
        import tempfile
        import time

        with tempfile.TemporaryDirectory() as tmpdir:
            hist_path = os.path.join(tmpdir, "eta_history.json")
            seed_history = [
                {
                    "id": f"histjob{idx:03d}",
                    "job_id": f"histjob{idx:03d}",
                    "task_type": "Minit Mesyuarat",
                    "filename": f"meeting_{idx}.vtt",
                    "status": "completed",
                    "stage": "Selesai",
                    "progress": 100,
                    "media_type": "text",
                    "duration_seconds": dur,
                    "elapsed_seconds": dur,
                    "outputs": {},
                }
                for idx, dur in enumerate([0, 170, 195, 205, 230])  # 0s ignored -> median of [170,195,205,230] = 200
            ]
            with open(hist_path, "w", encoding="utf-8") as hf:
                json.dump(seed_history, hf)

            tracker = main.AIQueueTracker(max_concurrency=1, history_path=hist_path)
            self.assertEqual(tracker.get_expected_duration_sec("Minit Mesyuarat"), 200)

            async def _check_countdown():
                async with tracker.track("Minit Mesyuarat", "mesyuarat_aktif.vtt", initial_stage="Meringkas") as jid:
                    tracker.update_progress(jid, 50, "Meringkas")
                    now_ts = time.time()

                    # At 60s elapsed (50% progress): ETA must be ~140s (NOT 60s!)
                    with tracker._lock:
                        tracker.active["started_at"] = now_ts - 60
                    with patch.object(main, "ai_queue_tracker", tracker):
                        client = TestClient(app)
                        s1 = client.get("/api/v1/queue/status").json()["active"]
                    for required_key in (
                        "id",
                        "task_type",
                        "filename",
                        "media_type",
                        "progress",
                        "stage",
                        "thumbnail_url",
                        "elapsed_seconds",
                        "expected_duration_sec",
                        "eta_seconds",
                    ):
                        self.assertIn(required_key, s1)
                    self.assertEqual(s1["progress"], 50)
                    self.assertEqual(s1["expected_duration_sec"], 200)
                    self.assertIn(s1["elapsed_seconds"], (60, 61))
                    eta_at_60 = s1["eta_seconds"]
                    self.assertIn(eta_at_60, (139, 140))

                    # At 135s elapsed (STILL 50% progress): ETA must count DOWN to ~65s!
                    with tracker._lock:
                        tracker.active["started_at"] = now_ts - 135
                    s2 = tracker.get_status()["active"]
                    self.assertEqual(s2["progress"], 50)
                    self.assertIn(s2["eta_seconds"], (64, 65))
                    self.assertLess(s2["eta_seconds"], eta_at_60)

                    # Overrun (elapsed 245s > expected 200s): eta_seconds clamps cleanly to 0 (never negative)
                    with tracker._lock:
                        tracker.active["started_at"] = now_ts - 245
                    s3 = tracker.get_status()["active"]
                    self.assertEqual(s3["eta_seconds"], 0)
                    self.assertEqual(s3["expected_duration_sec"], 200)

            asyncio.run(_check_countdown())

        # Verify frontend a2ui-canvas.js countdown & Null/NaN/Overrun guards
        js_path = os.path.join(AI_SERVICE_DIR, "static", "a2ui-canvas.js")
        with open(js_path, "r", encoding="utf-8") as jf:
            js_src = jf.read()

        self.assertIn("Hampir selesai...", js_src)
        self.assertIn("expected_duration_sec", js_src)
        self.assertIn("Number.isFinite", js_src)

        m_fn = re.search(
            r"(function toFiniteQueueNumber\([\s\S]*?function computeActiveEtaLabel\([\s\S]*?\n  \})",
            js_src,
        )
        self.assertIsNotNone(m_fn, "Could not locate computeActiveEtaLabel in a2ui-canvas.js")
        js_snippet = (
            m_fn.group(1)
            + """
const assert = require('assert');
// Smooth countdown at fixed 50% progress
assert.strictEqual(computeActiveEtaLabel(50, 75, 180), '~1m 45s lagi');
assert.strictEqual(computeActiveEtaLabel(50, 145, 180), '~35s lagi');
// Overrun and boundary guards -> 'Hampir selesai...' (never '~0s lagi' or counting up)
assert.strictEqual(computeActiveEtaLabel(50, 180, 180), 'Hampir selesai...');
assert.strictEqual(computeActiveEtaLabel(50, 179.7, 180), 'Hampir selesai...');
assert.strictEqual(computeActiveEtaLabel(50, 260, 180), 'Hampir selesai...');
// Null / NaN / undefined / negative / completed guards -> ''
assert.strictEqual(computeActiveEtaLabel(100, 90, 180), '');
assert.strictEqual(computeActiveEtaLabel(50, null, 180), '');
assert.strictEqual(computeActiveEtaLabel(50, 60, null), '');
assert.strictEqual(computeActiveEtaLabel(50, undefined, 180), '');
assert.strictEqual(computeActiveEtaLabel(50, 60, undefined), '');
assert.strictEqual(computeActiveEtaLabel(50, NaN, 180), '');
assert.strictEqual(computeActiveEtaLabel(50, 60, 'bukan_nombor'), '');
assert.strictEqual(computeActiveEtaLabel(50, -5, 180), '');
console.log('JS_ETA_OK');
"""
        )
        try:
            proc = subprocess.run(
                ["docker", "exec", "-i", "LibreChat", "node", "-"],
                input=js_snippet,
                text=True,
                capture_output=True,
                timeout=10,
            )
            if proc.returncode == 0:
                self.assertIn("JS_ETA_OK", proc.stdout)
            else:
                # Only fail if LibreChat container was actually running and JS assertions failed
                if "No such container" not in (proc.stderr or "") and "cannot connect" not in (proc.stderr or "").lower():
                    self.fail(f"Node JS ETA verification failed: {proc.stderr}")
        except (FileNotFoundError, subprocess.TimeoutExpired):
            pass

    def test_queue_status_returns_exact_queued_list_and_fields_for_canvas(self):
        """
        Verifies GET /api/v1/queue/status returns the exact `queued` list and fields expected by
        `a2ui-canvas.js` while a 2nd and 3rd job wait behind an active job.
        """
        import asyncio
        import tempfile

        with tempfile.TemporaryDirectory() as tmp_uploads, tempfile.TemporaryDirectory() as tmp_hist:
            user_dir = os.path.join(tmp_uploads, "user_qstatus")
            os.makedirs(user_dir, exist_ok=True)
            hist_file = os.path.join(tmp_hist, "qstatus_history.json")
            isolated_tracker = main.AIQueueTracker(max_concurrency=1, history_path=hist_file)

            files = {}
            for num, spk, topic in (
                (16, "Dr. Faiz", "penilaian metrik model mesyuarat enam belas"),
                (17, "Prof. Nizam", "semakan kurikulum sains komputer mesyuarat tujuh belas"),
                (18, "Dr. Halim", "pelaksanaan sistem giliran klinik mesyuarat lapan belas"),
            ):
                fp = os.path.join(user_dir, f"meeting_{num}_sample.vtt")
                with open(fp, "w", encoding="utf-8") as f:
                    f.write(
                        f"WEBVTT\n\n00:00:01.000 --> 00:00:10.000\n"
                        f"<v {spk}>Selamat pagi semua. Hari ini kita membincangkan {topic}.\n\n"
                        f"00:00:11.000 --> 00:00:20.000\n"
                        f"<v {spk}>Saya akan menyiapkan laporan rasmi sebelum hari Jumaat.\n"
                    )
                files[num] = fp

            def _stub_minutes(title_str: str) -> main.SVMeetingMinutes:
                return main.SVMeetingMinutes(
                    title=title_str,
                    executive_summary="Ringkasan eksekutif.",
                    key_discussion_points=["Agenda: Perbincangan berjalan lancar."],
                    decisions_made=["Keputusan dipersetujui."],
                    action_items=[main.ActionItem(task="Siapkan laporan", assignee="Ahli", deadline="Jumaat", status="Pending")],
                    metadata=main.MeetingMetadata(),
                    asas_penyediaan="Ringkasan berstruktur.",
                    ucapan_pengerusi=["Pengerusi membuka mesyuarat."],
                    perkara_dibincangkan=[main.TopicDiscussion(tajuk="Agenda", subpoints=["Perbincangan berjalan lancar."])],
                    keputusan_mesyuarat=["Keputusan dipersetujui."],
                    tindakan_susulan=[main.ActionRow(bil="01", tindakan="Siapkan laporan", pihak_berkaitan="Ahli", sasaran_status="Jumaat")],
                    penutup="Mesyuarat ditangguhkan.",
                    pengesahan_sebelum_edaran="Disemak oleh urus setia.",
                )

            async def _run_queue_contract_test():
                job1_active_ev = asyncio.Event()
                release_job1_ev = asyncio.Event()
                job2_active_ev = asyncio.Event()
                release_job2_ev = asyncio.Event()

                async def _controlled_ollama(transcript: str, custom_title=None):
                    tl = transcript.lower()
                    if "enam belas" in tl:
                        job1_active_ev.set()
                        await release_job1_ev.wait()
                        return _stub_minutes("MESYUARAT 16")
                    if "tujuh belas" in tl:
                        job2_active_ev.set()
                        await release_job2_ev.wait()
                        return _stub_minutes("MESYUARAT 17")
                    return _stub_minutes("MESYUARAT 18")

                with patch.object(main, "LIBRECHAT_UPLOADS_DIR", tmp_uploads), \
                     patch.object(main, "BASE_DIR", tmp_uploads), \
                     patch.object(main, "ai_queue_tracker", isolated_tracker), \
                     patch.object(main, "get_latest_librechat_attached_file", return_value=None), \
                     patch("main.generate_meeting_minutes_via_ollama", side_effect=_controlled_ollama):

                    t1 = asyncio.create_task(
                        main.process_meeting_file_tool(main.ProcessMeetingToolRequest(file_name="meeting_16_sample.vtt"))
                    )
                    await asyncio.wait_for(job1_active_ev.wait(), timeout=2.0)

                    ack2 = await main.process_meeting_file_tool(main.ProcessMeetingToolRequest(file_name="meeting_17_sample.vtt"))
                    ack3 = await main.process_meeting_file_tool(main.ProcessMeetingToolRequest(file_name="meeting_18_sample.vtt"))
                    self.assertTrue(ack2.queued and ack3.queued)
                    self.assertEqual(ack2.queue_position, 1)
                    self.assertEqual(ack3.queue_position, 2)

                    client = TestClient(app)
                    resp = client.get("/api/v1/queue/status")
                    self.assertEqual(resp.status_code, 200)
                    payload = resp.json()

                    self.assertEqual(payload["max_concurrency"], 1)
                    self.assertEqual(payload["total_waiting"], 2)
                    self.assertIsNotNone(payload["active"])
                    self.assertEqual(payload["active"]["filename"], "meeting_16_sample.vtt")
                    self.assertEqual(payload["active"]["expected_duration_sec"], 180)

                    self.assertIsInstance(payload["queued"], list)
                    self.assertEqual(len(payload["queued"]), 2)

                    expected_queued_keys = {
                        "position",
                        "id",
                        "task_type",
                        "filename",
                        "media_type",
                        "progress",
                        "stage",
                        "thumbnail_url",
                        "wait_seconds",
                    }
                    q1, q2 = payload["queued"][0], payload["queued"][1]
                    self.assertTrue(expected_queued_keys.issubset(set(q1.keys())))
                    self.assertTrue(expected_queued_keys.issubset(set(q2.keys())))
                    self.assertEqual(q1["position"], 1)
                    self.assertEqual(q1["id"], ack2.job_id)
                    self.assertEqual(q1["task_type"], "Minit Mesyuarat")
                    self.assertEqual(q1["filename"], "meeting_17_sample.vtt")
                    self.assertEqual(q1["stage"], "Menunggu")
                    self.assertGreaterEqual(q1["wait_seconds"], 0)

                    self.assertEqual(q2["position"], 2)
                    self.assertEqual(q2["id"], ack3.job_id)
                    self.assertEqual(q2["filename"], "meeting_18_sample.vtt")

                    # Release Job 1 -> Job 2 atomically becomes active and Job 3 shifts to position #1
                    release_job1_ev.set()
                    await t1
                    await asyncio.wait_for(job2_active_ev.wait(), timeout=2.0)

                    mid_payload = client.get("/api/v1/queue/status").json()
                    self.assertIsNotNone(mid_payload["active"])
                    self.assertEqual(mid_payload["active"]["id"], ack2.job_id)
                    self.assertEqual(mid_payload["total_waiting"], 1)
                    self.assertEqual(len(mid_payload["queued"]), 1)
                    self.assertEqual(mid_payload["queued"][0]["id"], ack3.job_id)
                    self.assertEqual(mid_payload["queued"][0]["position"], 1)

                    release_job2_ev.set()
                    if main.BACKGROUND_TASKS:
                        await asyncio.gather(*list(main.BACKGROUND_TASKS))

                    end_payload = client.get("/api/v1/queue/status").json()
                    self.assertIsNone(end_payload["active"])
                    self.assertEqual(end_payload["queued"], [])
                    self.assertEqual(end_payload["total_waiting"], 0)
                    self.assertEqual(len(end_payload["recent"]), 3)

            asyncio.run(_run_queue_contract_test())

    def test_strict_filename_resolution_never_swaps_to_newer_unrelated_file(self):
        """
        BUG 1 Fix Verification:
        1. When `filename` / `file_name` is provided, strictly matches that requested filename
           even when another file (`meeting_17`) is newer on disk AND has '16' embedded in its UUID prefix.
        2. When an explicit `filename` is not found, returns a structured 404 error listing available
           recent files instead of silently falling back to the globally newest file.
        """
        import tempfile
        import time

        with tempfile.TemporaryDirectory() as tmp_uploads, tempfile.TemporaryDirectory() as tmp_hist:
            user_dir = os.path.join(tmp_uploads, "user_strict")
            os.makedirs(user_dir, exist_ok=True)
            isolated_tracker = main.AIQueueTracker(
                max_concurrency=1,
                history_path=os.path.join(tmp_hist, "strict_history.json"),
            )

            # Older file: meeting_16
            f16 = os.path.join(
                user_dir,
                "8e094bc4-8397-48f9-ac7a-6172607f8c4b__meeting_16_ai_hallucination_eval_36min.vtt",
            )
            # Newer file: meeting_17 whose UUID intentionally contains '16' ('16161616-1616-...')
            f17 = os.path.join(
                user_dir,
                "16161616-1616-4896-9aa6-06990efc751a__meeting_17_cs_curriculum_advisory_40min.vtt",
            )
            now = time.time()
            with open(f16, "w", encoding="utf-8") as f:
                f.write("WEBVTT\n\n00:00:01.000 --> 00:00:08.000\n<v Dr. Faiz>Selamat pagi mesyuarat enam belas.\n")
            os.utime(f16, (now - 120, now - 120))

            with open(f17, "w", encoding="utf-8") as f:
                f.write("WEBVTT\n\n00:00:01.000 --> 00:00:08.000\n<v Prof. Nizam>Selamat pagi mesyuarat tujuh belas.\n")
            os.utime(f17, (now, now))

            with patch.object(main, "LIBRECHAT_UPLOADS_DIR", tmp_uploads), \
                 patch.object(main, "BASE_DIR", tmp_uploads), \
                 patch.object(main, "DOWNLOADS_DIR", tmp_uploads), \
                 patch.object(main, "ai_queue_tracker", isolated_tracker), \
                 patch.object(main, "get_latest_librechat_attached_file", return_value=None):

                # 1. Exact and partial queries for meeting 16 MUST resolve to f16 (never f17 even though f17 is newer & has '16' in UUID)
                self.assertEqual(
                    os.path.abspath(main.find_target_file("meeting_16_ai_hallucination_eval_36min.vtt")),
                    os.path.abspath(f16),
                )
                self.assertEqual(
                    os.path.abspath(main.find_target_file("meeting 16")),
                    os.path.abspath(f16),
                )
                self.assertEqual(
                    os.path.abspath(main.find_target_file("meeting_17_cs_curriculum_advisory_40min.vtt")),
                    os.path.abspath(f17),
                )

                # 2. Requesting a non-existent specific filename via `filename` or `file_name` must return 404 listing available files
                client = TestClient(app)
                resp_missing = client.post(
                    "/api/v1/tools/process-meeting",
                    json={"filename": "meeting_99_does_not_exist.vtt"},
                )
                self.assertEqual(resp_missing.status_code, 404)
                detail_str = str(resp_missing.json().get("detail") or "")
                self.assertIn("meeting_99_does_not_exist.vtt", detail_str)
                self.assertIn("meeting_17_cs_curriculum_advisory_40min.vtt", detail_str)
                self.assertIn("meeting_16_ai_hallucination_eval_36min.vtt", detail_str)

    def test_fallback_mode_skips_running_and_queued_files_by_path_and_filename(self):
        """
        BUG 1 Fix Verification:
        Fallback mode (`filename` omitted or 'recent') skips any file whose path OR clean filename
        is already in running (`active`) or `queued` state under concurrent requests.
        """
        import tempfile
        import time

        with tempfile.TemporaryDirectory() as tmp_uploads, tempfile.TemporaryDirectory() as tmp_hist:
            user_dir = os.path.join(tmp_uploads, "user_fallback")
            os.makedirs(user_dir, exist_ok=True)
            isolated_tracker = main.AIQueueTracker(
                max_concurrency=1,
                history_path=os.path.join(tmp_hist, "fallback_history.json"),
            )

            f16 = os.path.join(user_dir, "aaaa1111-1111-1111-1111-111111111111__meeting_16_eval.vtt")
            f17_a = os.path.join(user_dir, "bbbb2222-2222-2222-2222-222222222222__meeting_17_curriculum.vtt")
            f17_dup = os.path.join(user_dir, "cccc3333-3333-3333-3333-333333333333__meeting_17_curriculum.vtt")

            now = time.time()
            for fp, ts in ((f16, now - 60), (f17_a, now - 20), (f17_dup, now)):
                with open(fp, "w", encoding="utf-8") as f:
                    f.write("WEBVTT\n\n00:00:01.000 --> 00:00:05.000\n<v A>Ujian transkrip.\n")
                os.utime(fp, (ts, ts))

            with patch.object(main, "LIBRECHAT_UPLOADS_DIR", tmp_uploads), \
                 patch.object(main, "BASE_DIR", tmp_uploads), \
                 patch.object(main, "ai_queue_tracker", isolated_tracker), \
                 patch.object(main, "get_latest_librechat_attached_file", return_value=None):

                # Enqueue meeting_17_curriculum.vtt (f17_a) into running/queued state
                isolated_tracker.enqueue_entry(
                    "Minit Mesyuarat",
                    os.path.basename(f17_a),
                    file_path=f17_a,
                    media_type="text",
                )
                # Even though f17_dup is newer and has a different disk path, its clean filename
                # ('meeting_17_curriculum.vtt') is already in-flight -> fallback MUST pick f16!
                picked = main.get_most_recent_file()
                self.assertEqual(os.path.abspath(picked), os.path.abspath(f16))

                # Once f16 is also queued, all candidates are in-flight -> returns None instead of duplicating
                isolated_tracker.enqueue_entry(
                    "Minit Mesyuarat",
                    os.path.basename(f16),
                    file_path=f16,
                    media_type="text",
                )
                self.assertIsNone(main.get_most_recent_file())

    def test_vtt_processing_does_not_initialize_faster_whisper(self):
        """
        BUG 2 Fix Verification:
        1. FastAPI startup and `.vtt` processing in `/api/v1/tools/process-meeting` never initialize or load `WhisperModel`.
        2. Audio processing lazy-loads `WhisperModel` only when needed and unloads it (`whisper_pipeline = None`) before calling Ollama.
        """
        import tempfile

        with tempfile.TemporaryDirectory() as tmp_uploads, tempfile.TemporaryDirectory() as tmp_hist:
            isolated_tracker = main.AIQueueTracker(
                max_concurrency=1,
                history_path=os.path.join(tmp_hist, "vtt_nowhisper_history.json"),
            )
            vtt_file = os.path.join(tmp_uploads, "meeting_vtt_only.vtt")
            with open(vtt_file, "w", encoding="utf-8") as vf:
                vf.write(
                    "WEBVTT\n\n00:00:01.000 --> 00:00:06.000\n"
                    "<v Pengerusi>Selamat pagi semua. Hari ini kita menyemak laporan operasi suku tahunan.\n\n"
                    "00:00:07.000 --> 00:00:12.000\n"
                    "<v Setiausaha>Saya akan mengedarkan minit mesyuarat sebelum hari Jumaat.\n"
                )

            stub_minutes = main.SVMeetingMinutes(
                title="MESYUARAT OPERASI SUKU TAHUNAN",
                executive_summary="Semakan laporan operasi.",
                key_discussion_points=["Operasi: Semakan laporan."],
                decisions_made=["Persetujuan laporan."],
                action_items=[main.ActionItem(task="Edarkan minit", assignee="Setiausaha", deadline="Jumaat", status="Pending")],
                metadata=main.MeetingMetadata(),
                asas_penyediaan="Ringkasan berstruktur.",
                ucapan_pengerusi=["Pengerusi membuka mesyuarat."],
                perkara_dibincangkan=[main.TopicDiscussion(tajuk="Operasi", subpoints=["Semakan laporan."])],
                keputusan_mesyuarat=["Persetujuan laporan."],
                tindakan_susulan=[main.ActionRow(bil="01", tindakan="Edarkan minit", pihak_berkaitan="Setiausaha", sasaran_status="Jumaat")],
                penutup="Mesyuarat ditangguhkan.",
                pengesahan_sebelum_edaran="Disemak oleh urus setia.",
            )

            with patch.object(main, "whisper_pipeline", None), \
                 patch.object(main, "WhisperModel", side_effect=AssertionError("WhisperModel must not load for .vtt!")) as mock_wm, \
                 patch.object(main, "LIBRECHAT_UPLOADS_DIR", tmp_uploads), \
                 patch.object(main, "BASE_DIR", tmp_uploads), \
                 patch.object(main, "ai_queue_tracker", isolated_tracker), \
                 patch("main.generate_meeting_minutes_via_ollama", new_callable=AsyncMock, return_value=stub_minutes):

                with TestClient(app) as client:
                    self.assertFalse(mock_wm.called, "FastAPI lifespan startup must not initialize WhisperModel")
                    self.assertIsNone(main.whisper_pipeline)

                    resp = client.post(
                        "/api/v1/tools/process-meeting",
                        json={"filename": "meeting_vtt_only.vtt"},
                    )
                    self.assertEqual(resp.status_code, 200)
                    self.assertTrue(resp.json().get("success"))
                    self.assertFalse(mock_wm.called, "Processing a .vtt file must never initialize WhisperModel")
                    self.assertIsNone(main.whisper_pipeline)

    def test_num_ctx_and_timeout_honor_env_vars_4gb_safe_defaults_and_turn_chunking(self):
        """
        BUG 2 Fix Verification:
        1. Default `num_ctx` is 4096 (4GB-safe) and default timeout is 900.0s.
        2. Custom `OLLAMA_NUM_CTX` and `OLLAMA_TIMEOUT_SECONDS` env vars are honored, while unsafe 16384 is capped.
        3. Long transcripts exceeding single-pass budget at `num_ctx=4096` are batched by speaker turns without truncating early turns.
        """
        import asyncio

        # 1. Defaults & 4GB-VRAM safe upper guard
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OLLAMA_NUM_CTX", None)
            os.environ.pop("OLLAMA_TIMEOUT_SECONDS", None)
            os.environ.pop("OLLAMA_MAX_SAFE_NUM_CTX", None)
            self.assertEqual(main.resolve_ollama_num_ctx(), 4096)
            self.assertEqual(main.resolve_ollama_timeout_seconds(), 900.0)

        self.assertEqual(main.resolve_ollama_num_ctx("6144"), 6144)
        self.assertEqual(main.resolve_ollama_num_ctx("16384"), 8192)
        with patch.dict(os.environ, {"OLLAMA_MAX_SAFE_NUM_CTX": "4096"}):
            self.assertEqual(main.resolve_ollama_num_ctx("16384"), 4096)
        self.assertEqual(main.resolve_ollama_timeout_seconds("720"), 720.0)

        # 2. Verify generate_meeting_minutes_via_ollama passes configured num_ctx, num_gpu=99, and timeout,
        #    and batches long transcripts cleanly across speaker turns
        long_turns = [
            (
                f"<v Penutur {i % 3 + 1}>Perbincangan infrastruktur pelayan awan bahagian {i:02d} mengenai migrasi pangkalan data utama."
                if i <= 48
                else f"<v Penutur {i % 3 + 1}>Mari kita beralih kepada latihan keselamatan kakitangan bahagian {i:02d} bagi jadual suku kedua."
            )
            for i in range(1, 95)
        ]
        long_transcript = "\n".join(long_turns)
        self.assertGreater(len(long_transcript), 7500)

        captured_timeouts: List[Any] = []
        captured_payloads: List[Dict[str, Any]] = []

        class FakeResponse:
            def raise_for_status(self):
                pass

            def json(self):
                idx = len(captured_payloads)
                if idx == 1:
                    topic_obj = {
                        "tajuk": "Migrasi Pangkalan Data Utama",
                        "subpoints": ["Perbincangan infrastruktur pelayan awan mengenai migrasi pangkalan data utama."],
                    }
                else:
                    topic_obj = {
                        "tajuk": "Latihan Keselamatan Kakitangan Suku Kedua",
                        "subpoints": ["Pelaksanaan latihan keselamatan kakitangan bagi jadual suku kedua."],
                    }
                return {
                    "message": {
                        "content": json.dumps(
                            {
                                "title": "MESYUARAT PENYELARASAN OPERASI SISTEM",
                                "metadata": {
                                    "tarikh_masa": "Tidak dinyatakan",
                                    "tempat_platform": "Tidak dinyatakan",
                                    "pengerusi_kehadiran": "Penutur 1, Penutur 2, Penutur 3",
                                    "fokus_mesyuarat": "Migrasi pangkalan data dan latihan kakitangan",
                                },
                                "ucapan_pengerusi": ["Pengerusi membuka mesyuarat."],
                                "perkara_dibincangkan": [topic_obj],
                                "keputusan_mesyuarat": ["Pelaksanaan migrasi pangkalan data utama dipersetujui."],
                                "tindakan_susulan": [],
                                "penutup": "Mesyuarat ditangguhkan.",
                            }
                        )
                    }
                }

        class FakeAsyncClient:
            def __init__(self, *args, **kwargs):
                captured_timeouts.append(kwargs.get("timeout"))

            async def __aenter__(self):
                return self

            async def __aexit__(self, exc_type, exc, tb):
                return False

            async def post(self, url, json=None, **kwargs):
                captured_payloads.append(json)
                return FakeResponse()

        with patch.dict(os.environ, {"OLLAMA_NUM_CTX": "4096", "OLLAMA_TIMEOUT_SECONDS": "840"}), \
             patch.object(main, "OLLAMA_NUM_CTX", 4096), \
             patch.object(main, "OLLAMA_TIMEOUT_SECONDS", 840.0), \
             patch("main.httpx.AsyncClient", FakeAsyncClient):

            res_minutes = asyncio.run(main.generate_meeting_minutes_via_ollama(long_transcript))
            self.assertEqual(captured_timeouts[0], 840.0)
            self.assertGreaterEqual(len(captured_payloads), 2, "Long transcript must be split into multiple speaker-turn batches at num_ctx=4096")
            for pl in captured_payloads:
                self.assertEqual(pl["options"]["num_ctx"], 4096)
                self.assertEqual(pl["options"]["num_gpu"], 99)
            # First turn and last turn must both have been sent to Ollama without truncation
            first_user_msg = captured_payloads[0]["messages"][1]["content"]
            last_user_msg = captured_payloads[-1]["messages"][1]["content"]
            self.assertIn("bahagian 01", first_user_msg)
            self.assertIn("bahagian 94", last_user_msg)
            self.assertGreaterEqual(len(res_minutes.perkara_dibincangkan), 2)

    def test_stress_m24_zero_action_meeting_never_fabricates_actions(self):
        """
        Issue 1 Regression: When the chair explicitly states 'Tiada tugasan baharu akan diagihkan...'
        or 'Sesi hari ini hanyalah perkongsian...', Section 4 must produce 0 fabricated action items
        even if the LLM hallucinates fake 'Menghantar laporan...' rows from Section 2.
        """
        vtt_m24 = (
            "WEBVTT\n\n"
            "00:00:02.000 --> 00:00:15.600\n"
            "<v Dato' Azman (Ketua Pegawai Eksekutif)>Selamat pagi semua warga kerja. Terima kasih kerana hadir ke sesi Taklimat Suku Ketiga Syarikat pada hari ini, 15 Oktober 2026, bertempat di Auditorium Menara Integra, Kuala Lumpur.\n\n"
            "00:03:45.200 --> 00:03:58.900\n"
            "<v Dato' Azman (Ketua Pegawai Eksekutif)>Sesi hari ini hanyalah perkongsian prestasi kewangan suku ketiga serta penghargaan kepada pasukan yang cemerlang. Tiada tugasan baharu akan diagihkan dalam sesi taklimat ini.\n\n"
            "00:07:30.000 --> 00:07:44.500\n"
            "<v Puan Melissa Tan (Ketua Pegawai Kewangan)>Selamat pagi semua. Saya gembira berkongsi bahawa hasil syarikat bagi suku ketiga meningkat 14.5 peratus tahun ke tahun, mencapai RM32.4 juta berbanding RM28.3 juta tahun lepas.\n\n"
            "00:15:05.700 --> 00:15:19.200\n"
            "<v Encik Khairul (Ketua Sumber Manusia)>Terima kasih Puan Melissa. Dari pihak sumber manusia, saya ingin memaklumkan bahawa indeks kepuasan pekerja dalam tinjauan Ogos lalu meningkat daripada 74 peratus kepada 83 peratus.\n\n"
            "00:27:10.000 --> 00:27:20.000\n"
            "<v Dato' Azman (Ketua Pegawai Eksekutif)>Sekian sahaja taklimat kita pada pagi ini. Terima kasih dan selamat maju jaya kepada seluruh warga syarikat.\n"
        )
        transcript, _ = main.parse_vtt(vtt_m24)
        mock_raw = {
            "title": "TAKLIMAT SUKU KETIGA SYARIKAT - 15 OKTOBER",
            "metadata": {
                "tarikh_masa": "15 Oktober 2026",
                "tempat_platform": "Auditorium Menara Integra, Kuala Lumpur",
                "fokus_mesyuarat": "Perkongsian prestasi kewangan suku ketiga serta penghargaan kepada pasukan yang cemerlang",
            },
            "perkara_dibincangkan": [
                {
                    "tajuk": "Prestasi Kewangan Suku Ketiga",
                    "subpoints": [
                        "Hasil syarikat bagi suku ketiga meningkat 14.5 peratus tahun ke tahun, mencapai RM32.4 juta berbanding RM28.3 juta tahun lepas."
                    ],
                }
            ],
            "keputusan_mesyuarat": [
                "Sesi hari ini hanyalah perkongsian prestasi kewangan suku ketiga serta penghargaan kepada pasukan yang cemerlang."
            ],
            "tindakan_susulan": [
                {
                    "tindakan": "Menghantar laporan hasil kewangan suku ketiga yang mencapai RM32.4 juta kepada semua warga syarikat",
                    "pihak_berkaitan": "Puan Melissa Tan (Ketua Pegawai Kewangan)",
                    "sasaran_status": "Tidak dinyatakan",
                },
                {
                    "tindakan": "Menghantar laporan tinjauan kepuasan pekerja Ogos lalu",
                    "pihak_berkaitan": "Encik Khairul (Ketua Sumber Manusia)",
                    "sasaran_status": "Tidak dinyatakan",
                },
            ],
        }
        res = main.normalize_sv_minutes_pipeline(mock_raw, transcript)
        self.assertEqual(len(res.tindakan_susulan), 0, f"Expected 0 actions in zero-action townhall, got: {res.tindakan_susulan}")
        self.assertNotIn("bahawa warga kerja", res.ucapan_pengerusi[0].lower())
        self.assertIn("Dato' Azman", res.ucapan_pengerusi[0])

    def test_stress_m25_deadline_column_never_overflows_and_extracts_calendar_dates(self):
        """
        Issue 2 & 5 Regression:
        - sasaran_status must never contain full action sentences ('Hari Menampal dua kerentanan...', 'Menyemak semula dokumen...')
        - Calendar dates ('10 Disember') and conditional triggers ('Sejurus ujian keselamatan selesai') are extracted cleanly
        - Passive approval statements ('Perolehan pengulang isyarat Wi-Fi... diluluskan') are filtered out of Section 4
        """
        vtt_m25 = (
            "WEBVTT\n\n"
            "00:00:02.000 --> 00:00:15.400\n"
            "<v Dr. Zainal Abidin (Pengarah Eksekutif Transformasi Digital)>Selamat pagi semua. Terima kasih kerana menyertai Mesyuarat Jawatankuasa Pemandu Integrasi Sistem Hospital dan Logistik Farmasi bagi suku keempat.\n\n"
            "00:32:50.100 --> 00:33:04.900\n"
            "<v Dr. Zainal Abidin (Pengarah Eksekutif Transformasi Digital)>Baiklah, ini keputusan muktamad jawatankuasa: kita menangguhkan tarikh go-live fasa pertama selama dua minggu sehingga pemetaan 100 peratus kod ubat selesai dan kedua-dua kerentanan TLS disahkan bersih.\n\n"
            "00:42:40.000 --> 00:42:53.200\n"
            "<v Dr. Zainal Abidin (Pengarah Eksekutif Transformasi Digital)>Kita luluskan perolehan pengulang isyarat Wi-Fi RM6,400 untuk gudang Johor Bahru. Mari kita tetapkan semua tindakan susulan supaya siap sebelum hujung bulan ini.\n\n"
            "00:45:12.600 --> 00:45:25.400\n"
            "<v Puan Mastura (Pengurus Kanan Sistem Rekod Perubatan Elektronik)>Saya akan mengetuai pemetaan semula baki 18 peratus kod ubat pada hari Rabu ini dan menyerahkan laporan pengesahan akhir pada 10 Disember.\n\n"
            "00:47:30.900 --> 00:47:43.100\n"
            "<v Ir. Ts. Wong Kah Seng (Ketua Arkitek Keselamatan Siber & Infrastruktur Awan)>Saya akan menampal dua kerentanan sijil TLS tersebut dan menjalankan ujian penembusan semula pada hari Jumaat ini.\n\n"
            "00:49:42.500 --> 00:49:54.800\n"
            "<v Cik Nurul Ain (Pengurus Pematuhan Peraturan & Audit Kualiti Farmaseutikal)>Saya akan menyemak semula dokumen jejak audit elektronik bersama Puan Salmah sejurus ujian keselamatan selesai.\n"
        )
        transcript, _ = main.parse_vtt(vtt_m25)
        mock_raw = {
            "title": "MESYUARAT JAWATANKUASA PEMANDU INTEGRASI SISTEM HOSPITAL DAN LOGISTIK FARMASI BAGI SUKU KEEMPAT",
            "tindakan_susulan": [
                {
                    "tindakan": "Perolehan pengulang isyarat Wi-Fi sebanyak RM6,400 untuk gudang Johor Bahru diluluskan",
                    "pihak_berkaitan": "Dr. Zainal Abidin (Pengarah Eksekutif Transformasi Digital)",
                    "sasaran_status": "Hujung bulan ini",
                },
                {
                    "tindakan": "Pemetaan semula baki 18 peratus kod ubat dijalankan pada hari Rabu ini dengan laporan pengesahan akhir diserahkan pada 10 Disember",
                    "pihak_berkaitan": "Puan Mastura (Pengurus Kanan Sistem Rekod Perubatan Elektronik)",
                    "sasaran_status": "Hari Rabu ini",
                },
                {
                    "tindakan": "Dua kerentanan sijil TLS akan ditampal oleh Ir. Ts. Wong Kah Seng dan ujian penembusan semula akan dijalankan",
                    "pihak_berkaitan": "Ir. Ts. Wong Kah Seng (Ketua Arkitek Keselamatan Siber & Infrastruktur Awan)",
                    "sasaran_status": "Hari Menampal dua kerentanan sijil TLS tersebut dan menjalankan ujian penembusan semula pada hari Jumaat ini.",
                },
                {
                    "tindakan": "Menyemak semula dokumen jejak audit elektronik bersama Puan Salmah sejurus ujian keselamatan selesai",
                    "pihak_berkaitan": "Cik Nurul Ain (Pengurus Pematuhan Peraturan & Audit Kualiti Farmaseutikal)",
                    "sasaran_status": "Menyemak semula dokumen jejak audit elektronik bersama Puan Salmah sejurus ujian keselamatan selesai.",
                },
            ],
        }
        res = main.normalize_sv_minutes_pipeline(mock_raw, transcript)
        self.assertEqual(len(res.tindakan_susulan), 3, f"Expected 3 real actions (approval filtered out), got: {res.tindakan_susulan}")
        by_pic = {a.pihak_berkaitan: a for a in res.tindakan_susulan}
        self.assertNotIn("Dr. Zainal Abidin (Pengarah Eksekutif Transformasi Digital)", by_pic)
        self.assertEqual(
            by_pic["Puan Mastura (Pengurus Kanan Sistem Rekod Perubatan Elektronik)"].sasaran_status,
            "Hari Rabu ini & 10 Disember",
        )
        self.assertEqual(
            by_pic["Ir. Ts. Wong Kah Seng (Ketua Arkitek Keselamatan Siber & Infrastruktur Awan)"].sasaran_status,
            "Hari Jumaat ini",
        )
        nurul_dl = by_pic["Cik Nurul Ain (Pengurus Pematuhan Peraturan & Audit Kualiti Farmaseutikal)"].sasaran_status
        self.assertIn(nurul_dl, ("Sejurus ujian keselamatan selesai", "Hujung bulan ini"))
        for act in res.tindakan_susulan:
            self.assertLessEqual(len(act.sasaran_status), 48, f"Deadline column overflow: {act.sasaran_status}")

    def test_stress_m21_m22_m23_no_syarikat_leak_correct_chair_title_cleanup_and_dedup(self):
        """
        Issue 3, 4 & 5 Regression:
        - Zero occurrences of 'syarikat' in meeting_21, meeting_22, and meeting_23 outputs
        - Correct Pengerusi ('YBhg. Datuk Seri Dr. Haji Wan Iskandar') in meeting_21 Section 1.1 and inherited 'Hujung bulan ini' on Action 02
        - No duplicate action items for Jason Lim in meeting_22, plus 'Esok tengah hari', 'Sebelum Jumaat petang', and 'Hujung minggu ini & Dua minggu lagi'
        - Clean title without 'DIMULAKAN SEKARANG' in meeting_23
        """
        vtt_m21 = (
            "WEBVTT\n\n"
            "00:00:02.000 --> 00:00:14.200\n"
            "<v YBhg. Datuk Seri Dr. Haji Wan Iskandar (Ketua Pengarah Pendidikan Tinggi)>Assalamualaikum dan selamat pagi. Mari kita mulakan mesyuarat Jawatankuasa Biasiswa dan Wakaf Pendidikan dengan bacaan Al-Fatihah serta ucapan terima kasih atas kehadiran semua ahli.\n\n"
            "00:04:40.300 --> 00:04:53.500\n"
            "<v Puan Sharifah Al-Attas (Pengarah Kewangan & Wakaf)>Selamat pagi semua. Bagi pihak bahagian kewangan, saya telah menyemak baki dana sumbangan Yayasan Al-Sultan yang kini berjumlah RM4.8 juta untuk agihan tahun hadapan.\n\n"
            "00:21:11.800 --> 00:21:25.300\n"
            "<v Encik Muhammad Al-Hafiz (Pegawai Undang-Undang Kanan)>Saya bersetuju dengan cadangan itu, tetapi kita wajib memasukkan klausa perlindungan data peribadi dan semakan manual mandatori untuk pemohon yang ditolak oleh sistem automatik.\n\n"
            "00:24:05.000 --> 00:24:18.900\n"
            "<v YBhg. Datuk Seri Dr. Haji Wan Iskandar (Ketua Pengarah Pendidikan Tinggi)>Saya setuju sepenuhnya. Kita luluskan peruntukan RM85,000 untuk sistem penapisan AI dengan syarat klausa semakan manual mandatori dimasukkan, dan kita wajibkan program mentor untuk 14 pelajar berkenaan.\n\n"
            "00:27:15.600 --> 00:27:28.200\n"
            "<v YBhg. Datuk Seri Dr. Haji Wan Iskandar (Ketua Pengarah Pendidikan Tinggi)>Sebelum bersurai, mari kita tetapkan tindakan susulan menjelang hujung bulan ini supaya permohonan sesi baharu dapat dibuka tepat pada masanya.\n\n"
            "00:29:40.000 --> 00:29:52.100\n"
            "<v Puan Sharifah Al-Attas (Pengarah Kewangan & Wakaf)>Saya akan menyediakan kertas kelulusan peruntukan RM85,000 untuk ditandatangani pada hari Rabu ini dan mengemaskini laporan baki Yayasan Al-Sultan pada hari Jumaat.\n\n"
            "00:31:55.300 --> 00:32:07.800\n"
            "<v Encik Muhammad Al-Hafiz (Pegawai Undang-Undang Kanan)>Saya akan memuktamadkan klausa perlindungan data peribadi dalam draf perjanjian pelajar serta prosedur rayuan manual.\n\n"
            "00:33:45.000 --> 00:33:56.400\n"
            "<v YBrs. Prof. Madya Ts. Dr. Siti Aminah (Timbalan Naib Canselor Akademik)>Saya akan melantik pensyarah mentor bagi 14 pelajar tersebut dan menghantar senarai penuh kepada urus setia pada hari Isnin depan.\n"
        )
        tr_m21, _ = main.parse_vtt(vtt_m21)
        res_m21 = main.normalize_sv_minutes_pipeline({}, tr_m21)
        self.assertIn("YBhg. Datuk Seri Dr. Haji Wan Iskandar", res_m21.ucapan_pengerusi[0])
        self.assertNotIn("Puan Sharifah Al-Attas", res_m21.ucapan_pengerusi[0])
        m21_dump = str(res_m21.model_dump()).lower()
        self.assertNotIn("syarikat", m21_dump)
        by_pic_21 = {a.pihak_berkaitan: a for a in res_m21.tindakan_susulan}
        self.assertEqual(
            by_pic_21["Encik Muhammad Al-Hafiz (Pegawai Undang-Undang Kanan)"].sasaran_status,
            "Hujung bulan ini",
        )

        vtt_m22 = (
            "WEBVTT\n\n"
            "00:00:03.000 --> 00:00:13.500\n"
            "<v Aiman (Product Manager)>Okay guys, selamat pagi. Kita start je lah sprint review untuk release versi 2.4 app PayLaju kita.\n\n"
            "00:02:30.200 --> 00:02:42.800\n"
            "<v Jason Lim (Frontend Lead)>Morning Aiman. Untuk UI checkout baru tu dah 95 percent siap, cuma ada bug sikit kat screen iOS Safari bila user tekan button apply voucher dua kali.\n\n"
            "00:17:15.300 --> 00:17:28.600\n"
            "<v Aiman (Product Manager)>Nice, RM180 tu berbaloi sangat. Proceed je lah dengan upgrade 4GB dan set TTL 24 jam tu. Jason, macam mana pula dengan feature referral yang marketing minta minggu lepas?\n\n"
            "00:22:48.000 --> 00:23:01.500\n"
            "<v Aiman (Product Manager)>Fair point. Alright, kita hold dulu feature referral tu sampai sprint bulan depan, minggu ni semua orang fokus fix checkout bug dengan stabilkan staging je.\n\n"
            "00:25:30.400 --> 00:25:42.100\n"
            "<v Jason Lim (Frontend Lead)>Okay cun. Saya akan patch bug voucher iOS Safari tu dan push PR by esok tengah hari.\n\n"
            "00:27:45.800 --> 00:27:57.900\n"
            "<v Fatin (DevOps Engineer)>Saya pula akan deploy konfigurasi TTL Redis dan upgrade instance ke 4GB sebelum Jumaat petang.\n\n"
            "00:29:50.200 --> 00:30:02.600\n"
            "<v Kavitha (QA Engineer)>Lepas Jason dengan Fatin siap, saya akan run full smoke test kat staging hujung minggu ni dan hantar sign-off report dua minggu lagi untuk audit SOC2 juga.\n"
        )
        tr_m22, _ = main.parse_vtt(vtt_m22)
        raw_m22 = {
            "tindakan_susulan": [
                {
                    "tindakan": "Memperbaiki bug pada screen iOS Safari dalam checkout dan menghantar PR",
                    "pihak_berkaitan": "Jason Lim (Frontend Lead)",
                    "sasaran_status": "Tidak dinyatakan",
                }
            ]
        }
        res_m22 = main.normalize_sv_minutes_pipeline(raw_m22, tr_m22)
        m22_dump = str(res_m22.model_dump()).lower()
        self.assertNotIn("syarikat", m22_dump)
        jason_rows = [a for a in res_m22.tindakan_susulan if "jason lim" in a.pihak_berkaitan.lower()]
        self.assertEqual(len(jason_rows), 1, f"Expected 1 deduplicated row for Jason Lim, got: {jason_rows}")
        self.assertEqual(jason_rows[0].sasaran_status, "Esok tengah hari")
        by_pic_22 = {a.pihak_berkaitan: a for a in res_m22.tindakan_susulan}
        self.assertIn("Jumaat petang", by_pic_22["Fatin (DevOps Engineer)"].sasaran_status)
        self.assertEqual(by_pic_22["Kavitha (QA Engineer)"].sasaran_status, "Hujung minggu ini & Dua minggu lagi")
        sec3_m22 = " ".join(res_m22.keputusan_mesyuarat).lower()
        self.assertNotIn("95 percent siap", sec3_m22)
        self.assertTrue("4gb" in sec3_m22 or "referral" in sec3_m22)

        vtt_m23 = (
            "WEBVTT\n\n"
            "00:00:02.500 --> 00:00:14.000\n"
            "<v Encik Rosdi (Pengurus Kilang)>Selamat petang semua. Mesyuarat operasi mingguan kilang Shah Alam dimulakan sekarang. Kita terus kepada laporan barisan pengeluaran.\n\n"
            "00:14:35.000 --> 00:14:48.200\n"
            "<v Encik Rosdi (Pengurus Kilang)>Kalau macam tu, mulai Isnin depan, semua operator di Zon B diwajibkan memakai pelindung telinga berganda dan tempoh syif mereka di zon tersebut dihadkan kepada empat jam berturut-turut sehingga peredam dipasang.\n\n"
            "00:27:40.000 --> 00:27:53.400\n"
            "<v Encik Rosdi (Pengurus Kilang)>Baik, kita putuskan untuk meneruskan ujian kualiti sampel daripada pembekal Pulau Pinang sebelum menandatangani sebarang kontrak baharu.\n\n"
            "00:31:15.800 --> 00:31:27.900\n"
            "<v Encik Suresh (Pegawai Keselamatan & Kesihatan Pekerjaan)>Saya akan mengedarkan 50 set pelindung telinga baharu ke Zon B dan membuat taklimat keselamatan pagi esok.\n"
        )
        tr_m23, _ = main.parse_vtt(vtt_m23)
        raw_m23 = {
            "title": "MESYUARAT OPERASI MINGGUAN KILANG SHAH ALAM DIMULAKAN SEKARANG",
            "tindakan_susulan": [
                {
                    "tindakan": "Meneruskan ujian kualiti sampel daripada pembekal Pulau Pinang",
                    "pihak_berkaitan": "Encik Rosdi (Pengurus Kilang)",
                    "sasaran_status": "Tidak dinyatakan",
                }
            ],
        }
        res_m23 = main.normalize_sv_minutes_pipeline(raw_m23, tr_m23)
        self.assertEqual(res_m23.title, "MESYUARAT OPERASI MINGGUAN KILANG SHAH ALAM")
        m23_dump = str(res_m23.model_dump()).lower()
        self.assertNotIn("syarikat", m23_dump)
        rosdi_actions = [a for a in res_m23.tindakan_susulan if "rosdi" in a.pihak_berkaitan.lower()]
        self.assertEqual(len(rosdi_actions), 0)

    def test_tacet_hallucination_injection_grounding(self):
        """
        Tacet-inspired anti-hallucination regression test:
        Injects fabricated decisions, fake action items citing real line_ids, hallucinated numbers (2GB),
        and fake deadlines into raw LLM output, asserting ground_minutes_output rejects 100% of them
        while preserving valid grounded items and stripping line_id/quote.
        Also verifies loopback-only validation on OLLAMA_HOST.
        """
        vtt_sample = (
            "WEBVTT\n\n"
            "00:01:00.000 --> 00:01:12.000\n"
            "<v Amir (Tech Lead)>Okey, kita upgrade memory limit container kepada 4GB petang ini.\n\n"
            "00:02:15.000 --> 00:02:28.000\n"
            "<v Fatin (DevOps Engineer)>Saya akan naikkan had memori pelayan pengeluaran kepada 4GB sebelum Jumaat petang.\n\n"
            "00:03:00.000 --> 00:03:10.000\n"
            "<v Faris (Sales Operations Manager)>Saya pula akan mengemas kini papan pemuka ramalan jualan mingguan dalam sistem CRM.\n"
        )
        indexed_text, indexed_lines = main.index_transcript_lines(vtt_sample)
        self.assertIn("[L001]", indexed_text)
        self.assertIn("[L002]", indexed_text)
        self.assertIn("[L003]", indexed_text)
        self.assertEqual(indexed_lines["L001"]["speaker"], "Amir (Tech Lead)")

        raw_with_hallucinations = {
            "keputusan_mesyuarat": [
                # 1. Valid grounded decision
                {
                    "teks": "Had memori kontena dinaikkan kepada 4GB.",
                    "line_id": "L001",
                    "quote": "kita upgrade memory limit container kepada 4GB petang ini",
                },
                # 2. Fabricated decision with non-existent line_id
                {
                    "teks": "Bajet tambahan RM50,000 diluluskan untuk pemasaran.",
                    "line_id": "L999",
                    "quote": "bajet tambahan RM50,000 diluluskan",
                },
                # 3. Fabricated decision citing a real line_id but with fake quote
                {
                    "teks": "Vendor luar dilantik untuk audit keselamatan.",
                    "line_id": "L001",
                    "quote": "kita lantik vendor luar untuk audit keselamatan",
                },
                # 4. Hallucinated number ('dari 2GB' not in L001!)
                {
                    "teks": "Had memori kontena dinaikkan dari 2GB kepada 4GB.",
                    "line_id": "L001",
                    "quote": "kita upgrade memory limit container kepada 4GB petang ini",
                },
            ],
            "tindakan_susulan": [
                # 1. Valid grounded action with valid deadline from cited line
                {
                    "tindakan": "Menaikkan had memori pelayan pengeluaran kepada 4GB",
                    "pihak_berkaitan": "Fatin (DevOps Engineer)",
                    "sasaran_status": "Jumaat petang",
                    "line_id": "L002",
                    "quote": "Saya akan naikkan had memori pelayan pengeluaran kepada 4GB sebelum Jumaat petang",
                },
                # 2. Valid grounded action with FAKE deadline -> must reset to 'Tidak dinyatakan'
                {
                    "tindakan": "Mengemas kini papan pemuka ramalan jualan mingguan dalam sistem CRM",
                    "pihak_berkaitan": "Faris (Sales Operations Manager)",
                    "sasaran_status": "Isnin 15 Disember",
                    "line_id": "L003",
                    "quote": "Saya pula akan mengemas kini papan pemuka ramalan jualan mingguan dalam sistem CRM",
                },
                # 3. Fake action citing real line_id with ungrounded quote -> must be dropped
                {
                    "tindakan": "Menghantar laporan kewangan tahunan kepada lembaga pengarah",
                    "pihak_berkaitan": "Amir (Tech Lead)",
                    "sasaran_status": "Esok",
                    "line_id": "L001",
                    "quote": "saya akan hantar laporan kewangan tahunan esok",
                },
                # 4. Action with hallucinated number ('2GB') -> must be dropped
                {
                    "tindakan": "Menaikkan had memori dari 2GB kepada 4GB",
                    "pihak_berkaitan": "Fatin (DevOps Engineer)",
                    "sasaran_status": "Jumaat petang",
                    "line_id": "L002",
                    "quote": "Saya akan naikkan had memori pelayan pengeluaran kepada 4GB sebelum Jumaat petang",
                },
            ],
        }

        grounded = main.ground_minutes_output(raw_with_hallucinations, indexed_lines, chair_deadline=None)

        # Decisions: only #1 survives, and line_id/quote are stripped (plain strings)
        self.assertEqual(len(grounded["keputusan_mesyuarat"]), 1)
        self.assertEqual(grounded["keputusan_mesyuarat"][0], "Had memori kontena dinaikkan kepada 4GB.")

        # Actions: only #1 and #2 survive; #3 and #4 dropped; #2 deadline reset; line_id/quote stripped
        self.assertEqual(len(grounded["tindakan_susulan"]), 2)
        for act in grounded["tindakan_susulan"]:
            self.assertNotIn("line_id", act)
            self.assertNotIn("quote", act)
        self.assertEqual(grounded["tindakan_susulan"][0]["sasaran_status"], "Jumaat petang")
        self.assertEqual(grounded["tindakan_susulan"][1]["sasaran_status"], "Tidak dinyatakan")

        # Loopback-only validation on OLLAMA_HOST
        self.assertEqual(main.validate_ollama_host("http://127.0.0.1:11434"), "http://127.0.0.1:11434")
        self.assertEqual(main.validate_ollama_host("http://localhost:11434"), "http://localhost:11434")
        self.assertEqual(main.validate_ollama_host("http://[::1]:11434"), "http://[::1]:11434")
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("OLLAMA_ALLOW_NON_LOOPBACK", None)
            with self.assertRaises(ValueError):
                main.validate_ollama_host("http://192.168.1.50:11434")
        with patch.dict(os.environ, {"OLLAMA_ALLOW_NON_LOOPBACK": "true"}):
            self.assertEqual(main.validate_ollama_host("http://192.168.1.50:11434"), "http://192.168.1.50:11434")

    def test_5w1h_grounding_title_cleanup_and_past_action_rejection(self):
        """
        Verify:
        1. 5W1H optional fields (where, how, why): grounded ones compose cleanly into 'tindakan',
           while ungrounded ones are stripped without dropping the valid action item.
        2. Missing owner/deadline triggers the 5W1H verification reminder in pengesahan_sebelum_edaran.
        3. Leaked prompt/section prefixes ('SEKSYEN 2:', 'PERKARA UTAMA PERBINCANGAN:') are stripped from title
           and fokus_mesyuarat never defaults to generic 'Perkara Utama Perbincangan'.
        4. Completed past actions ('sudah menukar', 'telah disiapkan') and answered questions are rejected from Sec 4.
        5. Bare problem/audit statements ('Ditetapkan tiga kali ganda...') are rejected from Sec 3.
        """
        vtt_5w1h = (
            "WEBVTT\n\n"
            "00:01:00.000 --> 00:01:12.000\n"
            "<v Encik Suresh (Pegawai Keselamatan)>Pasukan kami sudah menukar penapis udara di Blok A minggu lepas.\n\n"
            "00:02:00.000 --> 00:02:10.000\n"
            "<v Encik Rosdi (Pengurus Kilang)>Adakah semua operator di Zon B sudah menerima taklimat keselamatan?\n\n"
            "00:02:12.000 --> 00:02:22.000\n"
            "<v Encik Suresh (Pegawai Keselamatan)>Saya akan mengedarkan 50 set pelindung telinga baharu di Zon B bagi mematuhi piawaian keselamatan.\n\n"
            "00:02:23.000 --> 00:02:32.000\n"
            "<v Encik Suresh (Pegawai Keselamatan)>Agihan akan dilakukan melalui penyelia syif sebelum pagi esok.\n"
        )
        _, indexed_lines = main.index_transcript_lines(vtt_5w1h)

        raw_5w1h = {
            "tindakan_susulan": [
                # 1. Valid 5W1H action: 'where' & 'why' grounded in L003, 'how' grounded in adjacent L004 (same speaker),
                #    'when' grounded in L003? (No -> 'pagi esok' is in L004, so let's test ungrounded 'how' below)
                {
                    "who": "Encik Suresh (Pegawai Keselamatan)",
                    "what": "Mengedarkan 50 set pelindung telinga baharu",
                    "when": "Tidak dinyatakan",
                    "where": "di Zon B",
                    "how": "melalui penyelia syif",
                    "why": "bagi mematuhi piawaian keselamatan",
                    "line_id": "L003",
                    "quote": "Saya akan mengedarkan 50 set pelindung telinga baharu di Zon B bagi mematuhi piawaian keselamatan",
                },
                # 2. Valid action with UNGROUNDED where/how/why -> optional fields stripped, core action preserved
                {
                    "who": "Encik Suresh (Pegawai Keselamatan)",
                    "what": "Mengedarkan 50 set pelindung telinga baharu",
                    "when": "Tidak dinyatakan",
                    "where": "di Ibu Pejabat Putrajaya",
                    "how": "melalui sistem ERP Oracle",
                    "why": "bagi meningkatkan jualan eksport",
                    "line_id": "L003",
                    "quote": "Saya akan mengedarkan 50 set pelindung telinga baharu di Zon B bagi mematuhi piawaian keselamatan",
                },
                # 3. Completed past action ('sudah menukar') -> MUST BE REJECTED
                {
                    "who": "Encik Suresh (Pegawai Keselamatan)",
                    "what": "Menukar penapis udara di Blok A",
                    "when": "Minggu lepas",
                    "where": "di Blok A",
                    "how": "",
                    "why": "",
                    "line_id": "L001",
                    "quote": "Pasukan kami sudah menukar penapis udara di Blok A minggu lepas",
                },
                # 4. Answered question -> MUST BE REJECTED
                {
                    "who": "Encik Rosdi (Pengurus Kilang)",
                    "what": "Menyemak taklimat keselamatan operator di Zon B",
                    "when": "Tidak dinyatakan",
                    "where": "di Zon B",
                    "how": "",
                    "why": "",
                    "line_id": "L002",
                    "quote": "Adakah semua operator di Zon B sudah menerima taklimat keselamatan?",
                },
            ]
        }

        grounded = main.ground_minutes_output(raw_5w1h, indexed_lines, chair_deadline=None)
        self.assertEqual(len(grounded["tindakan_susulan"]), 2)
        # Item 1: grounded where/how/why composed cleanly
        t1 = grounded["tindakan_susulan"][0]["tindakan"]
        self.assertIn("Zon B", t1)
        self.assertIn("penyelia syif", t1)
        self.assertIn("piawaian keselamatan", t1)
        # Item 2: ungrounded where/how/why stripped, core action preserved
        t2 = grounded["tindakan_susulan"][1]["tindakan"]
        self.assertEqual(t2, "Mengedarkan 50 set pelindung telinga baharu")
        self.assertNotIn("Putrajaya", t2)
        self.assertNotIn("Oracle", t2)
        self.assertNotIn("eksport", t2)

        # Title prefix stripping
        self.assertEqual(main.sanitize_meeting_title("SEKSYEN 2: MESYUARAT OPERASI KILANG"), "MESYUARAT OPERASI KILANG")
        self.assertEqual(main.sanitize_meeting_title("PERKARA UTAMA PERBINCANGAN: SEMAKAN SUKU KEDUA"), "SEMAKAN SUKU KEDUA")

        # Pipeline integration: fokus_mesyuarat guard, Sec 3 bare problem rejection, and 5W1H reminder
        tr_5w1h, _ = main.parse_vtt(vtt_5w1h)
        raw_pipe = {
            "title": "SEKSYEN 2: MESYUARAT KESELAMATAN KILANG SHAH ALAM",
            "metadata": {"fokus_mesyuarat": "Perkara Utama Perbincangan"},
            "perkara_dibincangkan": [
                {"tajuk": "Keselamatan Zon B", "subpoints": ["Agihan 50 set pelindung telinga baharu di Zon B."]}
            ],
            "keputusan_mesyuarat": [
                "Ditetapkan tiga kali ganda kadar aduan keselamatan di Zon B.",
                "Semua operator di Zon B diwajibkan memakai pelindung telinga baharu.",
            ],
            "tindakan_susulan": [grounded["tindakan_susulan"][0]],
        }
        res_pipe = main.normalize_sv_minutes_pipeline(raw_pipe, tr_5w1h)
        self.assertEqual(res_pipe.title, "MESYUARAT KESELAMATAN KILANG SHAH ALAM")
        self.assertNotEqual(res_pipe.metadata.fokus_mesyuarat.lower(), "perkara utama perbincangan")
        self.assertFalse(any("tiga kali ganda" in d.lower() for d in res_pipe.keputusan_mesyuarat))
        self.assertIn("Semakan 5W1H", res_pipe.pengesahan_sebelum_edaran)
        self.assertIn("Bil. 01", res_pipe.pengesahan_sebelum_edaran)

    def test_polish_sec3_gate_mid_title_seksyen_and_compound_time_prepositions(self):
        """
        Final polish regression tests (meeting_26 - meeting_30):
        1. Section 3 rejects pure status/metric sentences while keeping real decision verbs.
        2. sanitize_meeting_title handles BOTH mid-title '- SEKSYEN 2: ...' truncation
           AND leading 'SEKSYEN 2: ...' prefix stripping.
        3. Section 4 extracts 'Malam esok' intact and strips trailing 'pada malam' / 'pada'
           without harming mid-sentence prepositions or numbers (e.g. 'kepada 72 jam').
        """
        vtt_polish = (
            "WEBVTT\n\n"
            "00:01:00.000 --> 00:01:12.000\n"
            "<v Encik Farid (Pengurus Operasi)>Pasukan pula telah menyusun laporan prestasi dan purata masa pengendalian dikekalkan pada 14 minit dengan kadar penyiapan 81 peratus.\n\n"
            "00:02:00.000 --> 00:02:12.000\n"
            "<v Encik Farid (Pengurus Operasi)>Mesyuarat meluluskan pelanjutan tempoh pemantauan kepada 72 jam mulai esok.\n\n"
            "00:03:00.000 --> 00:03:12.000\n"
            "<v Puan Aina (Ketua Teknikal)>Saya akan menaikkan had tempoh pemantauan kepada 72 jam pada malam esok.\n"
        )
        _, indexed_lines = main.index_transcript_lines(vtt_polish)

        raw_polish = {
            "keputusan_mesyuarat": [
                # Pure status/metric finding -> MUST BE REJECTED
                {
                    "teks": "Purata masa pengendalian dikekalkan pada 14 minit dengan kadar penyiapan 81 peratus.",
                    "line_id": "L001",
                    "quote": "purata masa pengendalian dikekalkan pada 14 minit dengan kadar penyiapan 81 peratus",
                },
                # Real decision verb ('meluluskan') -> MUST BE KEPT
                {
                    "teks": "Mesyuarat meluluskan pelanjutan tempoh pemantauan kepada 72 jam.",
                    "line_id": "L002",
                    "quote": "Mesyuarat meluluskan pelanjutan tempoh pemantauan kepada 72 jam mulai esok",
                },
            ],
            "tindakan_susulan": [
                {
                    "who": "Puan Aina (Ketua Teknikal)",
                    "what": "Menaikkan had tempoh pemantauan kepada 72 jam pada malam",
                    "when": "Malam esok",
                    "where": "",
                    "how": "",
                    "why": "",
                    "line_id": "L003",
                    "quote": "Saya akan menaikkan had tempoh pemantauan kepada 72 jam pada malam esok",
                }
            ],
        }

        grounded = main.ground_minutes_output(raw_polish, indexed_lines, chair_deadline=None)
        # 1. Section 3 gate
        self.assertEqual(len(grounded["keputusan_mesyuarat"]), 1)
        self.assertIn("meluluskan", grounded["keputusan_mesyuarat"][0].lower())
        self.assertNotIn("81 peratus", " ".join(grounded["keputusan_mesyuarat"]).lower())

        # 2. Mid-title vs leading SEKSYEN title leak
        self.assertEqual(
            main.sanitize_meeting_title("SESI MESYUARAT PENGENDALIAN DARAT LAPANGAN TERBANG - SEKSYEN 2: PRESTASI MASA"),
            "SESI MESYUARAT PENGENDALIAN DARAT LAPANGAN TERBANG",
        )
        self.assertEqual(
            main.sanitize_meeting_title("SEKSYEN 2: PRESTASI AKADEMIK PELAJAR BIASISWA"),
            "PRESTASI AKADEMIK PELAJAR BIASISWA",
        )
        self.assertEqual(
            main.sanitize_meeting_title("SEKSIYEN 2: PERBINCANGAN MESYUARAT PRESTASI LADANG FERTIGASI PINTAR DAN LOGISTIK RANTAIAN SEJUK"),
            "PERBINCANGAN MESYUARAT PRESTASI LADANG FERTIGASI PINTAR DAN LOGISTIK RANTAIAN SEJUK",
        )
        self.assertEqual(
            main.sanitize_meeting_title("MESYUARAT PRESTASI LADANG - SEKSIYEN 2: LOGISTIK"),
            "MESYUARAT PRESTASI LADANG",
        )

        # 3. Compound time ('Malam esok') + trailing-only preposition strip preserving mid-sentence 'kepada 72 jam'
        self.assertEqual(len(grounded["tindakan_susulan"]), 1)
        self.assertEqual(grounded["tindakan_susulan"][0]["tindakan"], "Menaikkan had tempoh pemantauan kepada 72 jam")
        self.assertEqual(grounded["tindakan_susulan"][0]["sasaran_status"], "Malam esok")

        # Verify _EXTENDED_DL_PAT matches 'pada malam esok' as a single compound match (not just 'esok')
        m_dl = main._EXTENDED_DL_PAT.search("Saya akan siapkan laporan pada malam esok.")
        self.assertIsNotNone(m_dl)
        self.assertIn("malam esok", m_dl.group(0).lower())
        self.assertEqual(main.format_extended_deadline_text(m_dl.group(0)), "Malam esok")

        # Trailing-only strip preserves mid-sentence prepositions/numbers
        self.assertEqual(
            main.strip_trailing_dangling_prepositions("Menaikkan had tempoh pemantauan kepada 72 jam pada malam"),
            "Menaikkan had tempoh pemantauan kepada 72 jam",
        )
        self.assertEqual(
            main.strip_trailing_dangling_prepositions("Menghantar laporan audit kepada lembaga pengarah pada"),
            "Menghantar laporan audit kepada lembaga pengarah",
        )

    def test_sec3_post_normalization_rejects_status_and_metrics_with_clean_fallback(self):
        """
        Regression test (meeting_27 - meeting_30):
        Even after full normalize_sv_minutes_pipeline, pure status/opening lines
        ('Pasukan pula telah menyusun laporan suhu lori...') and pure metrics
        ('mencatatkan kadar penyiapan 81 peratus...') must NOT appear in final Section 3;
        when no real decision exists, Section 3 falls back cleanly to the canonical no-decision notice.
        """
        vtt_no_dec = (
            "WEBVTT\n\n"
            "00:00:05.000 --> 00:00:15.000\n"
            "<v Puan Nora (Pengurus Logistik)>Selamat pagi semua. Hari ini kita semak laporan operasi mingguan.\n\n"
            "00:00:20.000 --> 00:00:32.000\n"
            "<v Encik Hakim (Penyelia Rantaian Sejuk)>Pasukan pula telah menyusun laporan suhu lori bagi semua penghantaran minggu lepas.\n\n"
            "00:00:40.000 --> 00:00:52.000\n"
            "<v Puan Salma (Pegawai Kualiti)>Bahagian latihan mencatatkan kadar penyiapan 81 peratus setakat bulan ini.\n"
        )
        tr_no_dec, _ = main.parse_vtt(vtt_no_dec)
        raw_leak = {
            "title": "SEMAKAN LAPORAN OPERASI MINGGUAN",
            "keputusan_mesyuarat": [
                "Pasukan pula telah menyusun laporan suhu lori bagi semua penghantaran minggu lepas.",
                "Bahagian latihan mencatatkan kadar penyiapan 81 peratus setakat bulan ini.",
            ],
            "tindakan_susulan": [],
        }
        res = main.normalize_sv_minutes_pipeline(raw_leak, tr_no_dec)
        sec3_joined = " ".join(res.keputusan_mesyuarat).lower()
        self.assertNotIn("menyusun laporan suhu lori", sec3_joined)
        self.assertNotIn("81 peratus", sec3_joined)
        self.assertEqual(
            res.keputusan_mesyuarat,
            ["Mesyuarat mengambil maklum pembentangan laporan dan status semasa tanpa ketetapan baharu."],
        )

    def test_malay_asr_post_normalizer_and_prompt(self):
        """
        Verify lightweight deterministic Malay ASR post-normalizer fixes high-precision Whisper
        mishearings without mutating clean text, and DEFAULT_MALAY_WHISPER_PROMPT includes key terms.
        """
        raw_asr = (
            "Laporan gerban pembayaran dan idompet mencatatkan ralat kosong pepuluhan 14 peratus. "
            "Ujian staging esoc akan disahkan pada hari kamis."
        )
        normalized = main.normalize_malay_asr_transcript(raw_asr)
        self.assertIn("gerbang pembayaran", normalized)
        self.assertIn("e-dompet", normalized)
        self.assertIn("0.14 peratus", normalized)
        self.assertIn("staging esok", normalized)
        self.assertIn("hari Khamis", normalized)

        # Clean .vtt text must remain untouched
        clean_text = "Mesyuarat meluluskan pelanjutan tempoh pemantauan kepada 72 jam pada hari Jumaat."
        self.assertEqual(main.normalize_malay_asr_transcript(clean_text), clean_text)

        # Default Malay Whisper prompt contains key terms
        self.assertIn("FPX", main.DEFAULT_MALAY_WHISPER_PROMPT)
        self.assertIn("e-dompet", main.DEFAULT_MALAY_WHISPER_PROMPT)
        self.assertIn("Khamis", main.DEFAULT_MALAY_WHISPER_PROMPT)

    def test_regression_no_aggressive_kita_to_syarikat_pronoun_replacement(self):
        """
        Regression 1: Blind 'kita' -> 'syarikat' must never produce ungrammatical
        'syarikat mulakan', 'syarikat nak', or 'syarikat jumpa'.
        """
        s1 = main.clean_third_person_pronouns("Kita mulakan mesyuarat semakan projek.")
        s2 = main.clean_third_person_pronouns("Hari ini kita nak review pelan ujian.")
        s3 = main.clean_third_person_pronouns("Kita jumpa next meeting!")
        for out in (s1, s2, s3):
            low = out.lower()
            self.assertNotIn("syarikat mulakan", low)
            self.assertNotIn("syarikat nak", low)
            self.assertNotIn("syarikat jumpa", low)

        # Unconditional sanitizer guard even when transcript mentions 'syarikat'
        san = main.sanitize_minutes_text_artifacts(
            "Syarikat mulakan sesi, syarikat nak semak bajet, dan syarikat jumpa minggu depan.",
            has_syarikat_in_transcript=True,
        )
        self.assertNotIn("syarikat mulakan", san.lower())
        self.assertNotIn("syarikat nak", san.lower())
        self.assertNotIn("syarikat jumpa", san.lower())

    def test_regression_section4_delegation_and_request_vs_action(self):
        """
        Regression 2:
        - Vocative comma ('[Nama B], sila sediakan...') and cross-sentence ('... [Nama B]. Sila sediakan...')
          delegation must assign Person B as PIC (never Speaker A).
        - Pure need/request statements ('aku perlukan ...') must NOT be logged as action items for the requester.
        """
        speakers = ["Puan Amina (Ketua)", "Encik Badrul (Analis)", "Cik Farah (QA)", "Encik Danial (Backend)"]
        self.assertEqual(
            main.detect_delegated_target(
                "Encik Badrul, sila sediakan laporan audit rangkaian sebelum hari Jumaat.",
                "Puan Amina (Ketua)",
                speakers,
            ),
            "Encik Badrul (Analis)",
        )
        self.assertEqual(
            main.detect_delegated_target(
                "Tugasan ini diserahkan kepada Encik Badrul. Sila sediakan draf penuh menjelang esok.",
                "Puan Amina (Ketua)",
                speakers,
            ),
            "Encik Badrul (Analis)",
        )

        # Pure request assigned to requester must be dropped by grounding
        import grounding
        indexed_lines = {
            "L001": {"speaker": "Cik Farah (QA)", "text": "Untuk QA nanti, aku perlukan dummy accounts bagi ujian beban."},
            "L002": {"speaker": "Encik Danial (Backend)", "text": "Noted, aku akan run seeder script untuk sediakan akaun ujian esok."},
        }
        parsed = {
            "tindakan_susulan": [
                {
                    "who": "Cik Farah (QA)",
                    "what": "Menyediakan akaun ujian beban",
                    "when": "Tidak dinyatakan",
                    "line_id": "L001",
                    "quote": "aku perlukan dummy accounts bagi ujian beban",
                },
                {
                    "who": "Encik Danial (Backend)",
                    "what": "Menjalankan skrip penyemai bagi menyediakan akaun ujian",
                    "when": "Esok",
                    "line_id": "L002",
                    "quote": "aku akan run seeder script untuk sediakan akaun ujian esok",
                },
            ]
        }
        grounded = grounding.ground_minutes_output(parsed, indexed_lines, None)
        self.assertEqual(len(grounded["tindakan_susulan"]), 1)
        self.assertEqual(grounded["tindakan_susulan"][0]["pihak_berkaitan"], "Encik Danial (Backend)")

    def test_regression_metadata_date_restricted_to_opening_turns(self):
        """
        Regression 3: Mid-meeting maintenance/deadline dates (e.g. Turn 5) must NEVER populate
        top-level Metadata 'Tarikh / Masa', whereas opening-turn dates are preserved.
        """
        transcript_mid_date = (
            "<v Puan Amina (Pengerusi)>Selamat pagi semua. Hari ini kita menyemak operasi pelayan.\n"
            "<v Encik Badrul (Infra)>Penggunaan CPU kekal stabil pada 42 peratus.\n"
            "<v Cik Farah (QA)>Ujian regresi berjalan lancar tanpa isu kritikal.\n"
            "<v Puan Amina (Pengerusi)>Bagaimana jadual penyelenggaraan akan datang?\n"
            "<v Encik Badrul (Infra)>Kita cadangkan penyelenggaraan berjadual pada 15 November 2026 jam 2 pagi.\n"
        )
        raw_mid = {
            "title": "MESYUARAT SEMAKAN OPERASI PELAYAN",
            "metadata": {"tarikh_masa": "15 November 2026"},
        }
        res_mid = main.normalize_sv_minutes_pipeline(raw_mid, transcript_mid_date)
        self.assertEqual(
            res_mid.metadata.tarikh_masa,
            "Tidak dinyatakan dengan jelas dalam transkrip",
            f"Mid-meeting date leaked into metadata: {res_mid.metadata.tarikh_masa}",
        )

        transcript_open_date = (
            "<v Puan Amina (Pengerusi)>Selamat pagi semua. Mesyuarat hari ini bertarikh 12 Oktober 2026.\n"
            "<v Encik Badrul (Infra)>Status sistem stabil.\n"
        )
        raw_open = {
            "title": "MESYUARAT SEMAKAN OPERASI PELAYAN",
            "metadata": {"tarikh_masa": "12 Oktober 2026"},
        }
        res_open = main.normalize_sv_minutes_pipeline(raw_open, transcript_open_date)
        self.assertEqual(res_open.metadata.tarikh_masa, "12 Oktober 2026")

    def test_regression_malaysian_bm_dbp_title_typo_and_scope_decision(self):
        """
        Regression 4: Indonesian terms and 'MINAT MESYUARAT' title typo are normalized to
        Malaysian BM (DBP), and explicit scope deferral confirmation passes decision stem check.
        """
        cleaned_bm = main.clean_common_bm_typos(
            "Kebijakan resmi mengenai tata letak telah disederhanakan pada pukul 14.00."
        )
        self.assertEqual(
            cleaned_bm,
            "Dasar rasmi mengenai susun atur telah dipermudah pada jam 14.00.",
        )
        self.assertEqual(
            main.normalize_meeting_title_string("MINAT MESYUARAT SEMAKAN SISTEM"),
            "MINIT MESYUARAT SEMAKAN SISTEM",
        )
        import grounding
        self.assertTrue(
            grounding.has_decision_stem("Export PDF kita confirm masuk Phase 2."),
            "Explicit scope deferral ('confirm masuk Phase 2') must be recognized as a decision stem",
        )

    def test_regression_latex_sanitizer_trailing_title_number_and_pdf_table(self):
        """
        Regression 5:
        - Inline LaTeX $UTC+8$ is sanitized to UTC+8 without affecting RM or USD currency.
        - Trailing series number in 'MESYUARAT SEMAKAN BAJET IT SIRI 36' is preserved.
        - PDF generator renders action table cleanly without errors using splitByRow=1 & NOSPLIT.
        """
        self.assertEqual(
            main.sanitize_latex_math_wrappers("Masa pelayan ialah $UTC+8$ dengan kos RM 50,000."),
            "Masa pelayan ialah UTC+8 dengan kos RM 50,000.",
        )
        self.assertEqual(
            main.sanitize_latex_math_wrappers("Bajet antara $100 to $200 bagi setiap lesen."),
            "Bajet antara $100 to $200 bagi setiap lesen.",
        )
        self.assertEqual(
            main.normalize_meeting_title_string("MESYUARAT SEMAKAN BAJET IT SIRI 36"),
            "MESYUARAT SEMAKAN BAJET IT SIRI 36",
        )

        # Verify PDF & DOCX XML sanitizers strip inline LaTeX and PDF renders multi-row table cleanly
        import tempfile
        import pdf_generator
        import docx_generator
        self.assertEqual(pdf_generator.sanitize_xml_text("Zon masa $UTC+8$"), "Zon masa UTC+8")
        self.assertEqual(docx_generator.sanitize_xml_text("Zon masa $UTC+8$"), "Zon masa UTC+8")

        with tempfile.TemporaryDirectory() as tmpdir:
            pdf_out = os.path.join(tmpdir, "test_nosplit.pdf")
            pdf_generator.build_meeting_pdf(
                output_path=pdf_out,
                title="MESYUARAT SEMAKAN BAJET IT SIRI 36",
                data={
                    "title": "MESYUARAT SEMAKAN BAJET IT SIRI 36",
                    "metadata": {"tarikh_masa": "Tidak dinyatakan dengan jelas dalam transkrip"},
                    "ucapan_pengerusi": ["Pengerusi memulakan mesyuarat pada zon masa $UTC+8$."],
                    "perkara_dibincangkan": [{"tajuk": "Status Bajet", "subpoints": ["Peruntukan RM 50,000 disemak."]}],
                    "keputusan_mesyuarat": ["Eksport PDF disahkan masuk Fasa 2."],
                    "tindakan_susulan": [
                        {
                            "bil": f"{i:02d}",
                            "tindakan": f"Menyediakan dokumen semakan terperinci bagi modul keselamatan rangkaian fasa {i} termasuk pengesahan audit dalaman dan senarai semak pematuhan.",
                            "pihak_berkaitan": "Encik Badrul (Analis)",
                            "sasaran_status": "Hari Jumaat",
                        }
                        for i in range(1, 16)
                    ],
                },
            )
            self.assertTrue(os.path.isfile(pdf_out) and os.path.getsize(pdf_out) > 1000)

    def test_corporate_polish_entity_neutralization_and_date_backfill(self):
        """
        Corporate Polish 1:
        - Hallucinated institutional entities ('Kerajaan', 'Kementerian', 'pihak berkuasa') not in transcript
          are neutralized to 'pihak berkenaan', while grounded mentions ('government') are preserved.
        - Section 4 'when == Tidak dinyatakan' is deterministically backfilled when the cited line_id has an explicit date.
        """
        import grounding

        indexed_lines = {
            "L001": {"speaker": "Alex (Lead)", "text": "Our team will allocate funds for our residents."},
            "L002": {"speaker": "Maya (Ops)", "text": "I will submit the compliance audit pack by December 18, 2026."},
        }
        parsed = {
            "perkara_dibincangkan": [
                {
                    "tajuk": "Peruntukan Dana",
                    "subpoints": ["Kerajaan memperuntukkan dana tambahan bersama pihak berkuasa."],
                }
            ],
            "keputusan_mesyuarat": [
                {
                    "teks": "Kerajaan bersetuju memperuntukkan dana untuk penduduk.",
                    "line_id": "L001",
                    "quote": "Our team will allocate funds for our residents",
                }
            ],
            "tindakan_susulan": [
                {
                    "who": "Maya (Ops)",
                    "what": "Menghantar pek audit pematuhan",
                    "when": "Tidak dinyatakan",
                    "line_id": "L002",
                    "quote": "submit the compliance audit pack by December 18, 2026",
                }
            ],
        }
        grounded = grounding.ground_minutes_output(parsed, indexed_lines, None)
        sp_text = grounded["perkara_dibincangkan"][0]["subpoints"][0]
        self.assertNotIn("kerajaan", sp_text.lower())
        self.assertNotIn("pihak berkuasa", sp_text.lower())
        self.assertIn("pihak berkenaan", sp_text.lower())

        # Grounded mention ('government') must NOT be neutralized
        self.assertIn(
            "Kerajaan",
            grounding.neutralize_ungrounded_institutional_entities(
                "Kerajaan meluluskan geran penyelidikan.", "the government approved the research grant"
            ),
        )

        # Explicit calendar date backfilled into Section 4
        self.assertEqual(len(grounded["tindakan_susulan"]), 1)
        self.assertEqual(grounded["tindakan_susulan"][0]["sasaran_status"], "18 Disember 2026")

    def test_corporate_polish_casual_manglish_filler_cleanup(self):
        """
        Corporate Polish 2: Casual/Manglish exclamations and slang ('Aduh', 'thanks sebab join',
        'Good job everyone', 'kau', 'jugak', 'tak') are stripped or formalized.
        """
        c1 = main.clean_spoken_dialogue_for_minutes("Aduh, itu pengajaran besar bagi pasukan.")
        self.assertNotIn("aduh", c1.lower())
        self.assertIn("pengajaran besar", c1.lower())

        c2 = main.clean_spoken_dialogue_for_minutes("Thanks sebab join, kita semak petang ni jugak, esok pagi kau dah boleh uji dan tak perlu tunggu.")
        low2 = c2.lower()
        self.assertNotIn("thanks sebab join", low2)
        self.assertNotIn("jugak", low2)
        self.assertNotIn(" kau ", f" {low2} ")
        self.assertIn("petang ini", low2)
        self.assertIn("sudah boleh", low2)
        self.assertIn("tidak perlu", low2)

        c3 = main.clean_spoken_dialogue_for_minutes("Good job everyone! Idea mantap untuk fasa seterusnya.")
        self.assertNotIn("good job", c3.lower())
        self.assertNotIn("idea mantap", c3.lower())

    def test_corporate_polish_location_guard_floor_cue_and_unassigned_pic_dedup(self):
        """
        Corporate Polish 3:
        - Meeting identifiers ('Meeting 40', 'Siri 39') are rejected as Tempat / Platform.
        - Immediate in-meeting floor handoff cues ('sila bentangkan ...') fulfilled in the next turn are rejected from Section 4.
        - Duplicate 'Tidak dinyatakan' action row with >= 0.55 overlap is merged into the named-PIC row.
        """
        import grounding

        transcript = (
            "<v Puan Amina (Pengerusi)>Selamat pagi semua. Hari ini kita mengadakan Meeting 40 bagi semakan kewangan.\n"
            "<v Puan Amina (Pengerusi)>Encik Badrul, sila bentangkan status kewangan semasa.\n"
            "<v Encik Badrul (Kewangan)>Terima kasih. Perbelanjaan suku ini berada pada 62 peratus daripada bajet.\n"
            "<v Encik Badrul (Kewangan)>Saya akan menghantar e-mel pengesahan jadual pembayaran kepada vendor sebelum hari Jumaat.\n"
        )
        raw_json = {
            "title": "MESYUARAT SEMAKAN KEWANGAN SIRI 40",
            "metadata": {"tempat_platform": "Meeting 40"},
            "tindakan_susulan": [
                {
                    "tindakan": "Menghantar e-mel pengesahan jadual pembayaran kepada vendor",
                    "pihak_berkaitan": "Tidak dinyatakan",
                    "sasaran_status": "Tidak dinyatakan",
                },
                {
                    "tindakan": "Menghantar e-mel pengesahan jadual pembayaran kepada pihak vendor",
                    "pihak_berkaitan": "Encik Badrul (Kewangan)",
                    "sasaran_status": "Hari Jumaat",
                },
            ],
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(res.metadata.tempat_platform, "Tidak dinyatakan dengan jelas dalam transkrip")

        # Duplicate 'Tidak dinyatakan' row must be merged with the named-PIC row
        self.assertEqual(len(res.tindakan_susulan), 1, f"Expected 1 deduplicated action row, got: {res.tindakan_susulan}")
        self.assertEqual(res.tindakan_susulan[0].pihak_berkaitan, "Encik Badrul (Kewangan)")
        self.assertIn("jumaat", res.tindakan_susulan[0].sasaran_status.lower())

        # In-meeting floor cue rejected by grounding when fulfilled in next turn
        indexed_lines = {
            "L001": {"speaker": "Puan Amina (Pengerusi)", "text": "Encik Badrul, sila bentangkan status kewangan semasa."},
            "L002": {"speaker": "Encik Badrul (Kewangan)", "text": "Terima kasih. Perbelanjaan suku ini berada pada 62 peratus daripada bajet."},
        }
        floor_parsed = {
            "tindakan_susulan": [
                {
                    "who": "Encik Badrul (Kewangan)",
                    "what": "Membentangkan status kewangan semasa",
                    "when": "Tidak dinyatakan",
                    "line_id": "L001",
                    "quote": "sila bentangkan status kewangan semasa",
                }
            ]
        }
        grounded_floor = grounding.ground_minutes_output(floor_parsed, indexed_lines, None)
        self.assertEqual(grounded_floor["tindakan_susulan"], [])

    def test_strip_fabricated_or_wrong_weekday_preserves_valid_weekday(self):
        """
        Micro-Fix 1:
        - Fabricated or calendar-contradicting weekday ('pada hari Isnin, 23 Disember 2026' when Dec 23, 2026 is Wednesday
          or weekday absent from transcript) is stripped to 'pada 23 Disember 2026'.
        - Valid grounded weekday ('pada hari Jumaat, 18 Disember 2026' with 'Friday, December 18, 2026' in transcript)
          is preserved untouched.
        """
        import grounding

        # 1. Absent from transcript + calendar contradiction (Dec 23, 2026 is Wednesday, not Monday)
        tr_no_wd = "We will release the final build on December 23, 2026."
        self.assertEqual(
            grounding.sanitize_ungrounded_weekdays("Pelancaran dijadualkan pada hari Isnin, 23 Disember 2026.", tr_no_wd),
            "Pelancaran dijadualkan pada 23 Disember 2026.",
        )

        # 2. Even if weekday word appears in transcript, calendar contradiction must still be stripped
        tr_wrong_wd = "Monday morning we meet, and delivery is December 23, 2026."
        self.assertEqual(
            grounding.sanitize_ungrounded_weekdays("Serahan pada hari Isnin, 23 Disember 2026.", tr_wrong_wd),
            "Serahan pada 23 Disember 2026.",
        )

        # 3. Valid grounded weekday (Dec 18, 2026 IS Friday and 'Friday' is in transcript) -> preserved
        tr_valid_wd = "Please submit the compliance pack by Friday, December 18, 2026."
        self.assertEqual(
            grounding.sanitize_ungrounded_weekdays("Serahan pada hari Jumaat, 18 Disember 2026.", tr_valid_wd),
            "Serahan pada hari Jumaat, 18 Disember 2026.",
        )

    def test_block_opening_agenda_statement_from_section3_decisions(self):
        """
        Micro-Fix 2:
        - Opening agenda statements ('Agenda utama kita hari ini adalah meluluskan...') are rejected from Section 3.
        - Genuine resolutions ('Baik, mesyuarat bersetuju meluluskan...', 'Export PDF kita confirm masuk Phase 2')
          remain preserved.
        """
        import grounding

        indexed_lines = {
            "L001": {
                "speaker": "Pengerusi",
                "text": "Agenda utama kita hari ini adalah meluluskan perolehan server baharu dan pembaharuan lesen perisian.",
            },
            "L005": {
                "speaker": "Pengerusi",
                "text": "Baik, mesyuarat bersetuju meluluskan perolehan server baharu.",
            },
            "L008": {
                "speaker": "Ketua Produk",
                "text": "Export PDF kita confirm masuk Phase 2.",
            },
        }
        parsed = {
            "keputusan_mesyuarat": [
                {
                    "teks": "Meluluskan perolehan server baharu dan pembaharuan lesen perisian.",
                    "line_id": "L001",
                    "quote": "Agenda utama kita hari ini adalah meluluskan perolehan server baharu dan pembaharuan lesen perisian",
                },
                {
                    "teks": "Mesyuarat bersetuju meluluskan perolehan server baharu.",
                    "line_id": "L005",
                    "quote": "mesyuarat bersetuju meluluskan perolehan server baharu",
                },
                {
                    "teks": "Eksport PDF disahkan masuk Fasa 2.",
                    "line_id": "L008",
                    "quote": "Export PDF kita confirm masuk Phase 2",
                },
            ]
        }
        grounded = grounding.ground_minutes_output(parsed, indexed_lines, None)
        self.assertEqual(len(grounded["keputusan_mesyuarat"]), 2)
        joined = " ".join(grounded["keputusan_mesyuarat"]).lower()
        self.assertNotIn("pembaharuan lesen perisian", joined)
        self.assertIn("perolehan server baharu", joined)
        self.assertIn("fasa 2", joined)

    def test_section4_action_cell_applies_dialogue_cleanup(self):
        """
        Micro-Fix 3:
        - Casual/Manglish slang ('petang ni jugak', 'kau', 'dah boleh') inside Section 4 action cells
          is cleaned via clean_spoken_dialogue_for_minutes().
        - Technical terms ('seeder script', 'staging database', 'Swagger', 'Figma') and deadlines remain intact.
        """
        transcript = (
            "<v Puan Amina (Lead)>Selamat pagi semua. Hari ini kita semak persediaan ujian integrasi.\n"
            "<v Encik Danial (Backend)>Saya akan run seeder script dekat staging database petang ni jugak, so esok pagi kau dah boleh start buat test case guna Swagger dan Figma.\n"
        )
        raw_json = {
            "title": "MESYUARAT PERSEDIAAN UJIAN INTEGRASI",
            "tindakan_susulan": [
                {
                    "tindakan": "Run seeder script dekat staging database petang ni jugak, so esok pagi kau dah boleh start buat test case guna Swagger dan Figma",
                    "pihak_berkaitan": "Encik Danial (Backend)",
                    "sasaran_status": "Petang ini",
                }
            ],
        }
        res = main.normalize_sv_minutes_pipeline(raw_json, transcript)
        self.assertEqual(len(res.tindakan_susulan), 1)
        task_txt = res.tindakan_susulan[0].tindakan
        task_low = task_txt.lower()
        self.assertNotIn("jugak", task_low)
        self.assertNotIn("petang ni", task_low)
        self.assertNotIn(" kau ", f" {task_low} ")
        self.assertNotIn(" dah boleh", f" {task_low}")
        self.assertIn("sudah boleh", task_low)
        self.assertIn("seeder script", task_low)
        self.assertIn("staging database", task_low)
        self.assertIn("Swagger", task_txt)
        self.assertIn("Figma", task_txt)


if __name__ == "__main__":
    unittest.main()
