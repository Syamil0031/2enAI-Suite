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

        with patch("main.generate_meeting_minutes_via_ollama", new_callable=AsyncMock) as mock_gen:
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


if __name__ == "__main__":
    unittest.main()
