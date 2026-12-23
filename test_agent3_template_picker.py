"""
Unit & Integration Tests for Agent 3-Only Template Picker & Active Selection Binding.
"""

import io
import os
import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient

AI_SERVICE_DIR = str(Path(__file__).resolve().parent / "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

from template_manager import TemplateManager  # noqa: E402
import main as ai_main  # noqa: E402


def _make_docx_bytes(title: str = "Ujian Templat") -> bytes:
    buf = io.BytesIO()
    doc = Document()
    doc.add_heading(title, level=1)
    doc.add_paragraph("Tajuk: {{ tajuk_mesyuarat }}")
    doc.save(buf)
    return buf.getvalue()


class TestAgent3TemplatePicker(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tm = TemplateManager(
            upload_dir=os.path.join(self.tmpdir.name, "uploaded"),
            db_path=os.path.join(self.tmpdir.name, "templates.db"),
            preview_dir=os.path.join(self.tmpdir.name, "previews"),
        )

    def tearDown(self):
        self.tmpdir.cleanup()

    def test_resolution_precedence_and_deleted_fallback(self):
        t1 = self.tm.save_uploaded_template("t1.docx", _make_docx_bytes("T1"), name="T1")
        t2 = self.tm.save_uploaded_template("t2.docx", _make_docx_bytes("T2"), name="T2")

        # 1. Default when nothing is selected
        self.assertEqual(
            self.tm.resolve_effective_template_id(user_key="staff@example.com", agent_scope="agent_3"),
            "default",
        )

        # 2. User active selection takes precedence over default
        self.tm.set_active_template_selection("staff@example.com", t1["id"], agent_scope="agent_3")
        self.assertEqual(
            self.tm.resolve_effective_template_id(user_key="staff@example.com", agent_scope="agent_3"),
            t1["id"],
        )

        # 3. Explicit template_id takes precedence over user active selection
        self.assertEqual(
            self.tm.resolve_effective_template_id(
                user_key="staff@example.com",
                explicit_template_id=t2["id"],
                agent_scope="agent_3",
            ),
            t2["id"],
        )

        # 4. Agent scope isolation: agent_3 selection does not bleed into agent_1 or agent_2
        self.assertIsNone(self.tm.get_user_template_selection("staff@example.com", agent_scope="agent_1"))
        self.assertIsNone(self.tm.get_user_template_selection("staff@example.com", agent_scope="agent_2"))
        self.assertEqual(
            self.tm.resolve_effective_template_id(user_key="staff@example.com", agent_scope="agent_2"),
            "default",
        )

        # 5. Missing-header Docker OpenAPI fallback: resolves most recent agent_3 selection (within 30m)
        self.assertEqual(
            self.tm.resolve_effective_template_id(
                user_key=None,
                explicit_template_id=None,
                agent_scope="agent_3",
                conversation_id=None,
            ),
            t1["id"],
        )

        # 6. Graceful fallback when previously selected template is deleted
        self.tm.delete_template(t1["id"])
        self.assertEqual(
            self.tm.resolve_effective_template_id(user_key="staff@example.com", agent_scope="agent_3"),
            "default",
        )

    def test_staff_public_and_active_selection_endpoints_rbac(self):
        orig_tm = ai_main.template_manager
        ai_main.template_manager = self.tm
        try:
            t1 = self.tm.save_uploaded_template("memo.docx", _make_docx_bytes("Memo"), name="Memo Rasmi")
            client = TestClient(ai_main.app)
            staff_headers = {
                "X-2enAI-Email": "staff.normal@example.com",
                "X-2enAI-LibreChat-Role": "USER",
            }

            # Seed cached previews for krisa_d01..krisa_d18 in the isolated preview_dir
            for idx in range(1, 19):
                kid = f"krisa_d{idx:02d}"
                self.tm.preview_png_path(kid).write_bytes(b"\x89PNG\r\n\x1a\nfake")
                self.tm.preview_pdf_path(kid).write_bytes(b"%PDF-1.4\n%fake")

            # Staff can read /api/v1/templates/public
            r_pub = client.get("/api/v1/templates/public", headers=staff_headers)
            self.assertEqual(r_pub.status_code, 200, r_pub.text)
            body = r_pub.json()
            self.assertTrue(body["success"])
            self.assertEqual(body["agent_scope"], "agent_3")
            by_id = {x["id"]: x for x in body["templates"]}
            self.assertIn(t1["id"], by_id)

            # Built-in default template has no preview URLs
            self.assertIsNone(by_id["default"]["preview_png_url"])
            self.assertIsNone(by_id["default"]["preview_pdf_url"])

            # All 18 KRISA templates expose valid cached preview_png_url and preview_pdf_url
            for idx in range(1, 19):
                kid = f"krisa_d{idx:02d}"
                self.assertIn(kid, by_id, f"Missing {kid} in /api/v1/templates/public")
                entry = by_id[kid]
                self.assertTrue(entry["has_preview_png"], f"{kid} has_preview_png should be True")
                self.assertTrue(entry["has_preview_pdf"], f"{kid} has_preview_pdf should be True")
                self.assertTrue(
                    str(entry["preview_png_url"] or "").endswith(f"/api/v1/templates/{kid}/preview.png"),
                    f"Unexpected preview_png_url for {kid}: {entry['preview_png_url']}",
                )
                self.assertTrue(
                    str(entry["preview_pdf_url"] or "").endswith(f"/api/v1/templates/{kid}/preview.pdf"),
                    f"Unexpected preview_pdf_url for {kid}: {entry['preview_pdf_url']}",
                )

            # Staff can save active selection for Agent 3
            r_sel = client.post(
                "/api/v1/templates/active-selection",
                headers=staff_headers,
                json={"template_id": t1["id"], "conversation_id": "conv_123"},
            )
            self.assertEqual(r_sel.status_code, 200, r_sel.text)
            self.assertEqual(r_sel.json()["selection"]["template_id"], t1["id"])

            # Subsequent /public call reflects staff's active selection
            r_pub2 = client.get("/api/v1/templates/public", headers=staff_headers)
            self.assertEqual(r_pub2.json()["active_template_id"], t1["id"])

            # Admin/HOD-only endpoints remain strictly protected (403) for staff
            r_up = client.post(
                "/api/v1/templates/upload",
                headers=staff_headers,
                files={"file": ("x.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            )
            self.assertEqual(r_up.status_code, 403)

            r_def = client.post(f"/api/v1/templates/{t1['id']}/set-default", headers=staff_headers)
            self.assertEqual(r_def.status_code, 403)

            r_del = client.delete(f"/api/v1/templates/{t1['id']}", headers=staff_headers)
            self.assertEqual(r_del.status_code, 403)
        finally:
            ai_main.template_manager = orig_tm

    def test_canvas_surface_and_custom_render_branch_propagate_template_id(self):
        orig_tm = ai_main.template_manager
        ai_main.template_manager = self.tm
        pdf_path = None
        docx_path = None
        job_id = None
        try:
            custom_bytes = _make_docx_bytes("HEADER KHAS JKP ANM UJIAN")
            t_custom = self.tm.save_uploaded_template(
                "jkp_anm.docx",
                custom_bytes,
                name="Minit Mesyuarat JKP ANM Ujian",
            )
            sample_minutes = {
                "title": "Mesyuarat Sprint Sync 37",
                "metadata": {
                    "tarikh_masa": "17/12/2026 | 10:00 pagi",
                    "tempat_platform": "Bilik Gerakan",
                    "pengerusi_kehadiran": "Amir | Semua Ahli",
                    "fokus_mesyuarat": "Sprint Sync",
                },
                "asas_penyediaan": "Disediakan berdasarkan transkrip.",
                "executive_summary": "Ringkasan.",
                "ucapan_pengerusi": ["Mesyuarat dimulakan."],
                "perkara_dibincangkan": [{"tajuk": "Modul Tempahan", "subpoints": ["API siap."]}],
                "keputusan_mesyuarat": ["UAT minggu depan."],
                "tindakan_susulan": [
                    {
                        "bil": "01",
                        "tindakan": "Uji API",
                        "pihak_berkaitan": "Amir",
                        "sasaran_status": "Jumaat",
                    }
                ],
                "penutup": "Mesyuarat ditangguhkan.",
                "pengesahan_sebelum_edaran": "",
            }
            pdf_fn, docx_fn, pdf_path, docx_path = ai_main._generate_pdf_and_docx_exports_sync(
                "sprint_sync_37",
                sample_minutes["title"],
                sample_minutes,
                t_custom["id"],
            )
            # Verify generated .docx actually used the custom template
            rendered_doc = Document(docx_path)
            rendered_texts = "\n".join(p.text for p in rendered_doc.paragraphs if p.text.strip())
            self.assertIn("HEADER KHAS JKP ANM UJIAN", rendered_texts)
            self.assertIn("Mesyuarat Sprint Sync 37", rendered_texts)

            # Verify generated .pdf was converted from custom .docx (not default ReportLab)
            import pymupdf
            with pymupdf.open(pdf_path) as pdf_doc:
                pdf_text = "\n".join(page.get_text() for page in pdf_doc)
            self.assertIn("HEADER KHAS JKP ANM UJIAN", pdf_text)
            self.assertNotIn("DRAF UNTUK PENGESAHAN", pdf_text)

            # Verify Canvas job & /by-pdf surface persist template_id and template_name
            job = ai_main.create_minutes_canvas_job(
                minutes_dict=sample_minutes,
                pdf_download_url=f"http://localhost:8000/api/v1/pdf/{pdf_fn}",
                docx_download_url=f"http://localhost:8000/api/v1/docx/{docx_fn}",
                pdf_filename=pdf_fn,
                docx_filename=docx_fn,
                template_id=t_custom["id"],
                template_name=t_custom["name"],
            )
            job_id = job["job_id"]
            client = TestClient(ai_main.app)
            r_surf = client.get(f"/api/v1/canvas/{job_id}/surface")
            self.assertEqual(r_surf.status_code, 200)
            self.assertEqual(r_surf.json()["template_id"], t_custom["id"])
            self.assertEqual(r_surf.json()["template_name"], "Minit Mesyuarat JKP ANM Ujian")

            r_bypdf = client.get(f"/api/v1/canvas/by-pdf/{pdf_fn}")
            self.assertEqual(r_bypdf.status_code, 200)
            self.assertEqual(r_bypdf.json()["template_id"], t_custom["id"])
            self.assertEqual(r_bypdf.json()["dataModel"]["template_id"], t_custom["id"])
        finally:
            ai_main.template_manager = orig_tm
            for p in (pdf_path, docx_path):
                if p and os.path.isfile(p):
                    try:
                        os.remove(p)
                    except OSError:
                        pass
            if job_id:
                jf = os.path.join(AI_SERVICE_DIR, "generated_canvas", f"{job_id}.json")
                if os.path.isfile(jf):
                    try:
                        os.remove(jf)
                    except OSError:
                        pass


if __name__ == "__main__":
    unittest.main()
