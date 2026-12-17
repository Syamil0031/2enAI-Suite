"""
Unit & Integration Tests for Phase 1 (.aac whitelist) and Phase 2 (Dynamic Meeting Minutes Template Engine).
"""

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docx import Document
from fastapi.testclient import TestClient

AI_SERVICE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

import main as ai_main
from template_manager import (
    TemplateManager,
    TemplateValidationError,
    validate_template_filename,
)
from template_renderer import (
    convert_docx_to_pdf_hybrid,
    map_minutes_to_template_context,
    render_docx_from_template,
)


def _build_sample_jinja_docx_bytes() -> bytes:
    """Create a minimal valid .docx file containing Jinja2 placeholders in memory."""
    doc = Document()
    doc.add_heading("{{ tajuk_mesyuarat }}", level=1)
    doc.add_paragraph("Tarikh: {{ tarikh }} | Masa: {{ masa }}")
    doc.add_paragraph("Tempat: {{ tempat }}")
    doc.add_paragraph("Pengerusi: {{ pengerusi }}")
    doc.add_paragraph("Medan Tersuai: {{ custom_extra_field }}")
    doc.add_paragraph("Penutup: {{ penutup }}")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class TestTemplateEngine(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.upload_dir = os.path.join(self.tmp_dir.name, "uploaded")
        self.db_path = os.path.join(self.tmp_dir.name, "templates.db")
        self.manager = TemplateManager(upload_dir=self.upload_dir, db_path=self.db_path)

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_aac_extension_whitelisted(self):
        """Verify .aac is accepted in ALLOWED_MEETING_EXTENSIONS and AUDIO_MEDIA_EXTENSIONS."""
        self.assertIn(".aac", ai_main.ALLOWED_MEETING_EXTENSIONS)
        self.assertIn(".aac", ai_main.AUDIO_MEDIA_EXTENSIONS)

    def test_upload_validation_rejects_non_docx_and_path_traversal(self):
        """Verify non-.docx files fail with HTTP 400 and path traversal fails with HTTP 403."""
        with self.assertRaises(TemplateValidationError) as ctx_ext:
            validate_template_filename("malicious.pdf")
        self.assertEqual(ctx_ext.exception.status_code, 400)

        for bad_name in ("../evil.docx", "..\\evil.docx", "dir/sub.docx", "C:\\temp\\a.docx"):
            with self.assertRaises(TemplateValidationError) as ctx_trav:
                validate_template_filename(bad_name)
            self.assertEqual(ctx_trav.exception.status_code, 403)

    def test_auto_detect_jinja_placeholders_and_crud(self):
        """Verify upload auto-detects Jinja2 placeholders and supports list/delete."""
        docx_bytes = _build_sample_jinja_docx_bytes()
        record = self.manager.save_uploaded_template(
            filename="ANM_JKP_Sample.docx",
            content=docx_bytes,
            name="ANM JKP Format",
            use_case_code="ANM_JKP",
        )
        self.assertTrue(record["id"].startswith("tpl_"))
        self.assertEqual(record["name"], "ANM JKP Format")
        self.assertEqual(record["use_case_code"], "ANM_JKP")
        self.assertIn("tajuk_mesyuarat", record["fields_schema"])
        self.assertIn("custom_extra_field", record["fields_schema"])
        self.assertTrue(os.path.isfile(record["docx_file_path"]))

        listed = self.manager.list_templates()
        ids = [t["id"] for t in listed]
        self.assertIn("default", ids)
        self.assertIn(record["id"], ids)

        deleted = self.manager.delete_template(record["id"])
        self.assertTrue(deleted)
        self.assertFalse(os.path.isfile(record["docx_file_path"]))

    def test_render_docx_from_sv_minutes_zero_unrendered_tags(self):
        """Verify rendering a .docx template from SVMeetingMinutes leaves zero unrendered {{ }} tags."""
        docx_bytes = _build_sample_jinja_docx_bytes()
        record = self.manager.save_uploaded_template(
            filename="JKP_Template.docx",
            content=docx_bytes,
            name="JKP",
        )
        sample_minutes = {
            "title": "Mesyuarat JKP Bil. 4/2026",
            "executive_summary": "Ringkasan eksekutif mesyuarat.",
            "metadata": {
                "tarikh_masa": "16 Disember 2026 | 10:00 pagi",
                "tempat_platform": "Bilik Mesyuarat Utama",
                "pengerusi_kehadiran": "Datuk Pengerusi | 12 ahli hadir",
                "fokus_mesyuarat": "Semakan kemajuan projek D-ReAMS",
            },
            "ucapan_pengerusi": ["Pengerusi mengalu-alukan kehadiran semua ahli."],
            "perkara_dibincangkan": [
                {"tajuk": "Status Migrasi", "subpoints": ["Fasa 1 selesai 100%."]}
            ],
            "keputusan_mesyuarat": ["Pelaksanaan Fasa 2 diluluskan."],
            "tindakan_susulan": [
                {
                    "bil": "01",
                    "tindakan": "Sediakan laporan akhir",
                    "pihak_berkaitan": "Urus Setia",
                    "sasaran_status": "31 Disember 2026",
                }
            ],
            "penutup": "Mesyuarat ditangguhkan pada jam 12:00 tengah hari.",
        }

        out_docx = os.path.join(self.tmp_dir.name, "rendered.docx")
        render_docx_from_template(record["docx_file_path"], sample_minutes, out_docx)
        self.assertTrue(os.path.isfile(out_docx))

        rendered_doc = Document(out_docx)
        full_text = "\n".join(p.text for p in rendered_doc.paragraphs)
        self.assertIn("Mesyuarat JKP Bil. 4/2026", full_text)
        self.assertIn("16 Disember 2026", full_text)
        self.assertIn("10:00 pagi", full_text)
        self.assertIn("Bilik Mesyuarat Utama", full_text)
        self.assertIn("Datuk Pengerusi", full_text)
        self.assertNotIn("{{", full_text)
        self.assertNotIn("}}", full_text)

    def test_default_fallback_when_template_id_omitted(self):
        """Verify _generate_pdf_and_docx_exports_sync uses default generators when template_id is None or 'default'."""
        sample_data = {
            "title": "Mesyuarat Ujian Default",
            "executive_summary": "Ujian fallback.",
            "key_discussion_points": [],
            "decisions_made": [],
            "action_items": [],
        }
        with patch.object(ai_main, "build_meeting_pdf") as mock_pdf, \
             patch.object(ai_main, "build_meeting_docx") as mock_docx, \
             patch.object(ai_main, "render_docx_from_template") as mock_tpl, \
             patch.object(ai_main, "cleanup_generated_exports"), \
             patch.object(ai_main, "log_generated_export"):
            ai_main._generate_pdf_and_docx_exports_sync("test.vtt", "Mesyuarat Ujian Default", sample_data)
            mock_pdf.assert_called_once()
            mock_docx.assert_called_once()
            mock_tpl.assert_not_called()

        with patch.object(ai_main, "build_meeting_pdf") as mock_pdf, \
             patch.object(ai_main, "build_meeting_docx") as mock_docx, \
             patch.object(ai_main, "render_docx_from_template") as mock_tpl, \
             patch.object(ai_main, "cleanup_generated_exports"), \
             patch.object(ai_main, "log_generated_export"):
            ai_main._generate_pdf_and_docx_exports_sync("test.vtt", "Mesyuarat Ujian Default", sample_data, template_id="default")
            mock_pdf.assert_called_once()
            mock_docx.assert_called_once()
            mock_tpl.assert_not_called()

    def test_generate_template_endpoint_ms_and_en_with_auto_registration_and_download(self):
        """Verify POST /api/v1/templates/generate (ms & en), GET /api/v1/templates, and /download."""
        with patch.object(ai_main, "template_manager", self.manager):
            client = TestClient(ai_main.app)

            # 1. Generate BM template with custom metadata fields
            resp_ms = client.post(
                "/api/v1/templates/generate",
                json={
                    "name": "Minit Mesyuarat JKP",
                    "organization_name": "Arkib Negara Malaysia",
                    "language": "ms",
                    "use_case_code": "ANM_JKP",
                    "custom_metadata_fields": ["Bil. Mesyuarat", "No. Rujukan"],
                },
            )
            self.assertEqual(resp_ms.status_code, 200, resp_ms.text)
            data_ms = resp_ms.json()
            self.assertTrue(data_ms["success"])
            tpl_ms_id = data_ms["template_id"]
            self.assertIn("bil_mesyuarat", data_ms["fields_schema"])
            self.assertIn("no_rujukan", data_ms["fields_schema"])
            self.assertIn("tajuk_mesyuarat", data_ms["fields_schema"])

            # 2. Generate EN template
            resp_en = client.post(
                "/api/v1/templates/generate",
                json={
                    "name": "Weekly IT Standup Minutes",
                    "organization_name": "2enAI Engineering",
                    "language": "en",
                    "use_case_code": "IT_STANDUP",
                },
            )
            self.assertEqual(resp_en.status_code, 200, resp_en.text)
            data_en = resp_en.json()
            tpl_en_id = data_en["template_id"]

            # 3. Verify auto-registration in GET /api/v1/templates
            list_resp = client.get("/api/v1/templates")
            self.assertEqual(list_resp.status_code, 200)
            listed_ids = [t["id"] for t in list_resp.json()["templates"]]
            self.assertIn("default", listed_ids)
            self.assertIn(tpl_ms_id, listed_ids)
            self.assertIn(tpl_en_id, listed_ids)

            # 4. Verify raw .docx download
            dl_resp = client.get(f"/api/v1/templates/{tpl_ms_id}/download")
            self.assertEqual(dl_resp.status_code, 200)
            self.assertTrue(dl_resp.content.startswith(b"PK\x03\x04"))

    def test_full_round_trip_generate_render_and_hybrid_pdf(self):
        """Task 3 -> Task 2 + Hybrid PDF: generate template, render SVMeetingMinutes, assert zero raw Jinja tags, convert PDF."""
        with patch.object(ai_main, "template_manager", self.manager):
            client = TestClient(ai_main.app)
            gen_resp = client.post(
                "/api/v1/templates/generate",
                json={
                    "name": "Minit JKP RoundTrip",
                    "organization_name": "Jabatan Digital Negara",
                    "language": "ms",
                    "custom_metadata_fields": ["Bil. Mesyuarat"],
                },
            )
            self.assertEqual(gen_resp.status_code, 200, gen_resp.text)
            tpl_id = gen_resp.json()["template_id"]
            tpl_record = self.manager.get_template(tpl_id)
            self.assertIsNotNone(tpl_record)

            sample_minutes = {
                "title": "Mesyuarat JKP Bil. 4/2026 (D-ReAMS)",
                "executive_summary": "Ringkasan kemajuan projek D-ReAMS.",
                "metadata": {
                    "tarikh_masa": "16 Disember 2026 | 10:00 pagi",
                    "tempat_platform": "Bilik Mesyuarat Utama",
                    "pengerusi_kehadiran": "YBhg. Datuk Pengerusi | 15 ahli hadir",
                    "fokus_mesyuarat": "Pelaksanaan Fasa 2 & 3",
                },
                "ucapan_pengerusi": ["Pengerusi mengalu-alukan semua ahli mesyuarat."],
                "perkara_dibincangkan": [
                    {
                        "tajuk": "Kemajuan Integrasi Templat",
                        "subpoints": ["Enjin templat dinamik siap dibangunkan."],
                    }
                ],
                "keputusan_mesyuarat": ["Mesyuarat meluluskan penggunaan templat baharu."],
                "tindakan_susulan": [
                    {
                        "bil": "01",
                        "tindakan": "Muat naik templat rasmi JKP ke sistem",
                        "pihak_berkaitan": "Urus Setia ICT",
                        "sasaran_status": "20 Disember 2026",
                    }
                ],
                "penutup": "Mesyuarat ditangguhkan pada jam 11:30 pagi.",
            }

            out_docx = os.path.join(self.tmp_dir.name, "roundtrip_rendered.docx")
            render_docx_from_template(tpl_record["docx_file_path"], sample_minutes, out_docx)
            self.assertTrue(os.path.isfile(out_docx))
            self.assertGreater(os.path.getsize(out_docx), 1000)

            # Inspect every paragraph AND every table cell for zero unrendered Jinja tags
            doc = Document(out_docx)
            all_texts = [p.text for p in doc.paragraphs]
            for tbl in doc.tables:
                for row in tbl.rows:
                    for cell in row.cells:
                        all_texts.append(cell.text)
            joined = "\n".join(all_texts)

            self.assertIn("Mesyuarat JKP Bil. 4/2026 (D-ReAMS)", joined)
            self.assertIn("Mesyuarat meluluskan penggunaan templat baharu.", joined)
            self.assertIn("Muat naik templat rasmi JKP ke sistem", joined)
            self.assertNotIn("{{", joined)
            self.assertNotIn("}}", joined)
            self.assertNotIn("{%", joined)
            self.assertNotIn("%}", joined)

            # Hybrid PDF conversion check
            out_pdf = os.path.join(self.tmp_dir.name, "roundtrip_rendered.pdf")
            pdf_path, backend = convert_docx_to_pdf_hybrid(out_docx, out_pdf)
            print(f"\n[RoundTrip Hybrid PDF] backend={backend}, pdf_path={pdf_path}")
            self.assertIn(backend, ("word_com", "libreoffice", "reportlab_fallback"))
            if pdf_path is not None:
                self.assertTrue(os.path.isfile(pdf_path))
                self.assertGreater(os.path.getsize(pdf_path), 100)


if __name__ == "__main__":
    unittest.main()
