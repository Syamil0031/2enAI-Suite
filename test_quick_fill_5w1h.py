import os
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
AI_SERVICE_DIR = os.path.join(REPO_ROOT, "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

import canvas_a2ui  # noqa: E402
import main as ai_main  # noqa: E402


class TestQuickFill5W1H(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp_out = tempfile.TemporaryDirectory(prefix="test_qf_5w1h_")
        cls._tmp_pdf_dir = os.path.join(cls._tmp_out.name, "generated_pdfs")
        cls._tmp_docx_dir = os.path.join(cls._tmp_out.name, "generated_docs")
        os.makedirs(cls._tmp_pdf_dir, exist_ok=True)
        os.makedirs(cls._tmp_docx_dir, exist_ok=True)
        cls._patchers = [
            patch.object(ai_main, "PDF_DIR", cls._tmp_pdf_dir),
            patch.object(ai_main, "DOCX_DIR", cls._tmp_docx_dir),
        ]
        for p in cls._patchers:
            p.start()
        cls.client = TestClient(ai_main.app)

    @classmethod
    def tearDownClass(cls):
        for p in reversed(getattr(cls, "_patchers", [])):
            p.stop()
        if hasattr(cls, "_tmp_out"):
            cls._tmp_out.cleanup()

    def _sample_minutes_dict(self):
        return {
            "title": "Mesyuarat Penyelarasan Projek Alpha",
            "executive_summary": "Ringkasan eksekutif mesyuarat.",
            "key_discussion_points": ["Topik 1: Kemajuan fasa pertama"],
            "decisions_made": ["Fasa pertama diluluskan."],
            "action_items": [
                {
                    "task": "Sediakan laporan audit teknikal",
                    "assignee": "Tidak dinyatakan",
                    "deadline": "Tidak dinyatakan",
                    "status": "Pending",
                },
                {
                    "task": "Hantar sebut harga vendor",
                    "assignee": "Tidak dinyatakan",
                    "deadline": "15 Disember 2026",
                    "status": "Pending",
                },
            ],
            "metadata": {
                "tarikh_masa": "Tidak dinyatakan dengan jelas dalam transkrip",
                "tempat_platform": "Tidak dinyatakan dengan jelas dalam transkrip",
                "pengerusi_kehadiran": "Untuk pengesahan urus setia berdasarkan rekod kehadiran rasmi",
                "fokus_mesyuarat": "Kemajuan projek",
            },
            "ucapan_pengerusi": ["Pengerusi mengalu-alukan kehadiran semua ahli."],
            "perkara_dibincangkan": [
                {"tajuk": "Status Projek", "subpoints": ["Fasa 1 siap 80%."]}
            ],
            "keputusan_mesyuarat": ["Fasa pertama diluluskan."],
            "tindakan_susulan": [
                {
                    "bil": "01",
                    "tindakan": "Sediakan laporan audit teknikal",
                    "pihak_berkaitan": "Tidak dinyatakan",
                    "sasaran_status": "Tidak dinyatakan",
                },
                {
                    "bil": "02",
                    "tindakan": "Hantar sebut harga vendor",
                    "pihak_berkaitan": "Tidak dinyatakan",
                    "sasaran_status": "15 Disember 2026",
                },
            ],
            "penutup": "Mesyuarat ditangguhkan oleh Pengerusi (Tidak dinyatakan) pada jam 12:00 tengah hari.",
            "pengesahan_sebelum_edaran": (
                "Sila semak draf minit ini sebelum edaran. "
                "Semakan 5W1H: Sila sahkan pemilik tindakan (Bil. 01, Bil. 02) "
                "serta tarikh sasaran (Bil. 01) sebelum edaran rasmi."
            ),
        }

    def test_agent1_vtt_surface_excludes_minutes_mode_and_data(self):
        vtt_job = canvas_a2ui.create_vtt_canvas_job(
            source_audio_path=None,
            vtt_filename="sample_test.vtt",
            vtt_path=os.path.join(ai_main.VTT_DIR, "sample_test.vtt"),
            vtt_download_url="http://localhost:8000/api/v1/vtt/sample_test.vtt",
            segments=[{"start": 0.0, "end": 2.5, "speaker": "Speaker_1", "text": "Selamat pagi."}],
            duration_seconds=2.5,
            language="ms",
            source_filename="sample_test.wav",
        )
        job_id = vtt_job["job_id"]
        resp = self.client.get(f"/api/v1/canvas/{job_id}/surface")
        self.assertEqual(resp.status_code, 200)
        surface = resp.json()
        self.assertEqual(surface.get("mode"), "vtt")
        self.assertNotIn("minutes_data", surface)
        self.assertNotIn("minutes_data", surface.get("dataModel") or {})

        # Applying Quick-Fill 5W1H on an Agent 1 VTT job must be rejected
        act_resp = self.client.post(
            f"/api/v1/canvas/{job_id}/action",
            json={"action": "apply_quick_fill_5w1h", "fields": {"tarikh": "10 Disember 2026"}},
        )
        self.assertEqual(act_resp.status_code, 400)

    def test_agent2_minutes_surface_exposes_minutes_data(self):
        job = canvas_a2ui.create_minutes_canvas_job(
            minutes_dict=self._sample_minutes_dict(),
            pdf_download_url="http://localhost:8000/api/v1/pdf/init.pdf",
            docx_download_url="http://localhost:8000/api/v1/docx/init.docx",
            source_filename="projek_alpha.vtt",
            pdf_filename="init.pdf",
            docx_filename="init.docx",
        )
        resp = self.client.get(f"/api/v1/canvas/{job['job_id']}/surface")
        self.assertEqual(resp.status_code, 200)
        surface = resp.json()
        self.assertEqual(surface.get("mode"), "minutes")
        self.assertIn("minutes_data", surface)
        md = surface["minutes_data"]
        self.assertEqual(md.get("tarikh"), "Tidak dinyatakan")
        self.assertEqual(md.get("tempat"), "Tidak dinyatakan")
        self.assertEqual(md.get("pengerusi"), "Tidak dinyatakan")
        self.assertEqual(surface.get("pdf_download_url"), "http://localhost:8000/api/v1/pdf/init.pdf")
        self.assertEqual(surface.get("docx_download_url"), "http://localhost:8000/api/v1/docx/init.docx")

        # Fallback lookup by pdf_filename for PDF Preview drawer
        by_pdf_resp = self.client.get("/api/v1/canvas/by-pdf/init.pdf")
        self.assertEqual(by_pdf_resp.status_code, 200)
        by_pdf_surface = by_pdf_resp.json()
        self.assertEqual(by_pdf_surface.get("job_id"), job["job_id"])
        self.assertEqual(by_pdf_surface.get("mode"), "minutes")
        self.assertIn("minutes_data", by_pdf_surface)

        missing_pdf_resp = self.client.get("/api/v1/canvas/by-pdf/nonexistent_99999.pdf")
        self.assertEqual(missing_pdf_resp.status_code, 404)

    def test_apply_quick_fill_5w1h_updates_sanitizes_and_regenerates_exports(self):
        job = canvas_a2ui.create_minutes_canvas_job(
            minutes_dict=self._sample_minutes_dict(),
            pdf_download_url="http://localhost:8000/api/v1/pdf/init2.pdf",
            docx_download_url="http://localhost:8000/api/v1/docx/init2.docx",
            source_filename="projek_alpha_qf.vtt",
        )
        job_id = job["job_id"]

        # Step 1: Partial update with XSS payload -> should sanitize XSS and keep remaining Bil. 02 in Semakan 5W1H
        resp1 = self.client.post(
            f"/api/v1/canvas/{job_id}/action",
            json={
                "action": "apply_quick_fill_5w1h",
                "fields": {
                    "title": "Mesyuarat Alpha Rasmi <script>alert(1)</script>",
                    "tarikh": "10 Disember 2026",
                    "masa": "10:00 pagi",
                    "tempat": "Bilik Mesyuarat Utama <b>Aras 3</b>",
                    "pengerusi": "Encik Ahmad (Pengerusi)",
                },
                "action_item_updates": [
                    {"index": 0, "who": "Unit IT <script>evil()</script>", "when": "20 Disember 2026"},
                ],
            },
        )
        self.assertEqual(resp1.status_code, 200, resp1.text)
        body1 = resp1.json()
        self.assertEqual(body1.get("status"), "ok")
        md1 = body1["minutes_data"]

        # XSS stripped
        self.assertNotIn("<script>", md1["title"].lower())
        self.assertNotIn("alert(1)", md1["title"])
        self.assertEqual(md1["title"], "Mesyuarat Alpha Rasmi")
        self.assertEqual(md1["tempat"], "Bilik Mesyuarat Utama Aras 3")
        self.assertEqual(md1["metadata"]["tarikh_masa"], "10 Disember 2026, 10:00 pagi")
        self.assertEqual(md1["pengerusi"], "Encik Ahmad")
        self.assertIn("Encik Ahmad (Pengerusi)", md1["penutup"])
        self.assertNotIn("(Pengerusi) (Pengerusi)", md1["penutup"])
        self.assertEqual(md1["tindakan_susulan"][0]["pihak_berkaitan"], "Unit IT")
        self.assertEqual(md1["tindakan_susulan"][0]["sasaran_status"], "20 Disember 2026")

        # Semakan 5W1H still mentions Bil. 02 only (not Bil. 01)
        pengesahan1 = md1["pengesahan_sebelum_edaran"]
        self.assertIn("Semakan 5W1H", pengesahan1)
        self.assertIn("Bil. 02", pengesahan1)
        self.assertNotIn("Bil. 01", pengesahan1)

        # Step 2: Fill remaining Bil. 02 -> Semakan 5W1H must be cleared completely
        resp2 = self.client.post(
            f"/api/v1/canvas/{job_id}/action",
            json={
                "action": "apply_quick_fill_5w1h",
                "fields": {},
                "action_item_updates": [
                    {"index": 1, "who": "Unit Perolehan"},
                ],
            },
        )
        self.assertEqual(resp2.status_code, 200, resp2.text)
        body2 = resp2.json()
        md2 = body2["minutes_data"]
        self.assertNotIn("Semakan 5W1H", md2["pengesahan_sebelum_edaran"])
        self.assertEqual(md2["catatan_pengesahan"], md2["pengesahan_sebelum_edaran"])
        self.assertTrue(body2.get("markdown_minutes"))

        # Verify regenerated PDF & DOCX files exist on disk and are valid non-empty files
        reloaded = canvas_a2ui.load_canvas_job(job_id)
        pdf_path = os.path.join(ai_main.PDF_DIR, reloaded["pdf_filename"])
        docx_path = os.path.join(ai_main.DOCX_DIR, reloaded["docx_filename"])
        self.assertTrue(os.path.isfile(pdf_path), f"Missing regenerated PDF: {pdf_path}")
        self.assertTrue(os.path.isfile(docx_path), f"Missing regenerated DOCX: {docx_path}")
        with open(pdf_path, "rb") as pf:
            self.assertTrue(pf.read(5).startswith(b"%PDF-"))
        with open(docx_path, "rb") as df:
            self.assertTrue(df.read(2) == b"PK")

    def test_frontend_quick_fill_safe_dom_and_i18n_parity(self):
        js_path = os.path.join(AI_SERVICE_DIR, "static", "a2ui-canvas.js")
        with open(js_path, "r", encoding="utf-8") as f:
            src = f.read()

        # Verify Quick-Fill 5W1H marker & action call exist (both minutes view and PDF Preview drawer)
        self.assertIn("apply_quick_fill_5w1h", src)
        self.assertIn("plaudQuickFill5w1h", src)
        self.assertIn("plaudPdfQuickFill5w1h", src)
        self.assertIn("/api/v1/canvas/by-pdf/", src)

        # Verify PDF Preview Quick-Fill block never uses .innerHTML
        pdf_qf_start = src.index("function renderPdfQuickFillPanel()")
        pdf_qf_slice = src[pdf_qf_start : pdf_qf_start + 9000]
        self.assertNotIn(".innerHTML", pdf_qf_slice)
        self.assertIn(".textContent", pdf_qf_slice)

        # Verify Quick-Fill 5W1H block never uses .innerHTML
        qf_start = src.index("plaudQuickFill5w1h")
        qf_slice = src[qf_start : qf_start + 8000]
        self.assertNotIn(".innerHTML", qf_slice)
        self.assertIn(".textContent", qf_slice)

        # Verify EN and BM i18n parity for all qf* keys
        en_block_match = re.search(r"en:\s*\{(.*?)\n\s*\},\s*\n\s*bm:\s*\{", src, re.DOTALL)
        bm_block_match = re.search(r"bm:\s*\{(.*?)\n\s*\},\s*\n\s*\};", src, re.DOTALL)
        self.assertIsNotNone(en_block_match)
        self.assertIsNotNone(bm_block_match)

        en_qf_keys = set(re.findall(r"\b(qf[A-Za-z0-9_]+)\s*:", en_block_match.group(1)))
        bm_qf_keys = set(re.findall(r"\b(qf[A-Za-z0-9_]+)\s*:", bm_block_match.group(1)))
        self.assertGreaterEqual(len(en_qf_keys), 15)
        self.assertEqual(en_qf_keys, bm_qf_keys, f"i18n mismatch: {en_qf_keys ^ bm_qf_keys}")


if __name__ == "__main__":
    unittest.main()
