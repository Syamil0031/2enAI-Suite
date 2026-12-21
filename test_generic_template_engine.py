"""
Sprint 2 Automated Verification Suite — Generic Dynamic Template Engine
(fields_schema introspection, system_prompt presets, department_use_cases RBAC,
auto-routing, fail-open RSI, and flexible source ingestion).

All temporary SQLite DBs, configs, templates, and exported DOCX/PDF files are
strictly isolated inside tempfile.TemporaryDirectory().
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
import jwt
from docx import Document
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent
AI_SERVICE_DIR = ROOT_DIR / "ai-service"
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

TEST_JWT_SECRET = "sprint2-generic-template-engine-secret-2026"
TEST_JWT_ALG = "HS256"


def _make_jwt(
    email: str,
    role: str = "staff",
    department_code: str | None = None,
) -> str:
    payload = {
        "email": email,
        "role": role,
        "exp": int(time.time()) + 3600,
    }
    if department_code:
        payload["department_code"] = department_code
    return jwt.encode(payload, TEST_JWT_SECRET, algorithm=TEST_JWT_ALG)


def _make_generic_template_docx_bytes(
    paragraphs: list[str],
    table_rows: list[list[str]] | None = None,
) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    if table_rows:
        tbl = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row_vals in enumerate(table_rows):
            for c_idx, val in enumerate(row_vals):
                tbl.rows[r_idx].cells[c_idx].text = val
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class _FakeHttpResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}",
                request=httpx.Request("POST", "http://127.0.0.1:11434/api/chat"),
                response=httpx.Response(self.status_code),
            )

    def json(self) -> dict:
        return self._payload


class TestGenericTemplateEngine(unittest.TestCase):
    def setUp(self):
        import governance_config as gov_cfg
        import main as ai_main
        from template_manager import TemplateManager

        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)

        self._orig_gov_cfg = gov_cfg.CONFIG_FILE
        self._orig_gov_audit = gov_cfg.AUDIT_FILE
        gov_cfg.CONFIG_FILE = self.tmp_path / "governance_config.json"
        gov_cfg.AUDIT_FILE = self.tmp_path / "governance_audit.jsonl"

        self._orig_pdf_dir = ai_main.PDF_DIR
        self._orig_docx_dir = ai_main.DOCX_DIR
        ai_main.PDF_DIR = str(self.tmp_path / "generated_pdfs")
        ai_main.DOCX_DIR = str(self.tmp_path / "generated_docs")
        os.makedirs(ai_main.PDF_DIR, exist_ok=True)
        os.makedirs(ai_main.DOCX_DIR, exist_ok=True)

        self._orig_env = {
            "LIBRECHAT_JWT_SECRET": os.environ.get("LIBRECHAT_JWT_SECRET"),
            "LIBRECHAT_JWT_ALGORITHM": os.environ.get("LIBRECHAT_JWT_ALGORITHM"),
            "ALLOW_LEGACY_IDENTITY_HEADERS": os.environ.get("ALLOW_LEGACY_IDENTITY_HEADERS"),
            "TEMPLATE_PDF_CONVERTER": os.environ.get("TEMPLATE_PDF_CONVERTER"),
            "ENABLE_RSI_AUTO_NORMALIZE": os.environ.get("ENABLE_RSI_AUTO_NORMALIZE"),
        }
        os.environ["LIBRECHAT_JWT_SECRET"] = TEST_JWT_SECRET
        os.environ["LIBRECHAT_JWT_ALGORITHM"] = TEST_JWT_ALG
        os.environ["ALLOW_LEGACY_IDENTITY_HEADERS"] = "false"
        os.environ["TEMPLATE_PDF_CONVERTER"] = "reportlab"
        os.environ["ENABLE_RSI_AUTO_NORMALIZE"] = "false"

        self.tm = TemplateManager(
            upload_dir=str(self.tmp_path / "uploads"),
            db_path=str(self.tmp_path / "templates.db"),
            preview_dir=str(self.tmp_path / "previews"),
        )
        self.tm.generate_cached_preview = lambda _tid, _path: (False, False)  # type: ignore[method-assign]
        self.tm.upsert_user("admin@2enapps.com", role="admin", department_code=None)
        self.tm.upsert_user("hod.qa@2enapps.com", role="hod", department_code="QA")
        self.tm.upsert_user("staff.qa@2enapps.com", role="staff", department_code="QA")
        self.tm.upsert_user("staff.dev@2enapps.com", role="staff", department_code="DEV")
        self.tm.upsert_user("hod.basa@2enapps.com", role="hod", department_code="BA_SA")

        self._orig_tm = ai_main.template_manager
        ai_main.template_manager = self.tm
        self.client = TestClient(ai_main.app)

    def tearDown(self):
        import governance_config as gov_cfg
        import main as ai_main

        ai_main.template_manager = self._orig_tm
        ai_main.PDF_DIR = self._orig_pdf_dir
        ai_main.DOCX_DIR = self._orig_docx_dir
        gov_cfg.CONFIG_FILE = self._orig_gov_cfg
        gov_cfg.AUDIT_FILE = self._orig_gov_audit
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_1_schema_introspection_scalars_and_nested_loops(self):
        from generic_template_engine import introspect_docx_schema

        tpl_bytes = _make_generic_template_docx_bytes(
            paragraphs=[
                "Tajuk Projek: {{ tajuk_projek }}",
                "Tarikh: {{ tarikh }}",
                "{% for item in cadangan %}- {{ item }}{% endfor %}",
            ],
            table_rows=[
                ["Perkara", "Tindakan"],
                ["{%tr for row in senarai_isu %}", ""],
                ["{{ row.perkara }}", "{{ row.tindakan }}"],
                ["{%tr endfor %}", ""],
            ],
        )
        tpl_file = self.tmp_path / "schema_test.docx"
        tpl_file.write_bytes(tpl_bytes)

        schema = introspect_docx_schema(str(tpl_file))
        self.assertIn("tajuk_projek", schema["scalars"])
        self.assertIn("tarikh", schema["scalars"])
        self.assertNotIn("senarai_isu", schema["scalars"])
        self.assertNotIn("cadangan", schema["scalars"])

        self.assertIn("senarai_isu", schema["loops"])
        self.assertEqual(set(schema["loops"]["senarai_isu"]), {"perkara", "tindakan"})
        self.assertIn("cadangan", schema["loops"])
        self.assertEqual(schema["loops"]["cadangan"], [])

        js = schema["json_schema"]
        self.assertEqual(js["properties"]["tajuk_projek"]["type"], "string")
        self.assertEqual(js["properties"]["senarai_isu"]["type"], "array")
        self.assertEqual(js["properties"]["senarai_isu"]["items"]["type"], "object")
        self.assertEqual(
            set(js["properties"]["senarai_isu"]["items"]["properties"].keys()),
            {"perkara", "tindakan"},
        )
        self.assertEqual(js["properties"]["cadangan"]["items"]["type"], "string")

    def test_2_e2e_mocked_ollama_exec_summary_and_sop_iso_audit(self):
        admin_tok = _make_jwt("admin@2enapps.com", role="admin")

        # Upload exec_summary_translate template
        exec_bytes = _make_generic_template_docx_bytes(
            paragraphs=[
                "MEMO EKSEKUTIF: {{ tajuk_projek }}",
                "Ringkasan: {{ ringkasan_eksekutif }}",
                "Tarikh Sasaran: {{ tarikh_sasaran }}",
            ],
            table_rows=[
                ["Bil.", "Tindakan"],
                ["{%tr for row in senarai_tindakan %}", ""],
                ["{{ row.bil }}", "{{ row.tindakan }}"],
                ["{%tr endfor %}", ""],
            ],
        )
        up_exec = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin_tok}"},
            files={"file": ("exec_memo.docx", exec_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={
                "name": "Memo Eksekutif",
                "department_id": "GLOBAL",
                "use_case_code": "exec_summary_translate",
            },
        )
        self.assertEqual(up_exec.status_code, 200, up_exec.text)
        exec_tpl_id = up_exec.json()["template"]["id"]

        # Upload sop_iso_audit template
        audit_bytes = _make_generic_template_docx_bytes(
            paragraphs=[
                "LAPORAN AUDIT ISO: {{ tajuk_audit }}",
                "Skop: {{ skop_audit }}",
            ],
            table_rows=[
                ["Penemuan", "Tahap Risiko"],
                ["{%tr for f in penemuan_audit %}", ""],
                ["{{ f.penemuan }}", "{{ f.risiko }}"],
                ["{%tr endfor %}", ""],
            ],
        )
        up_audit = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin_tok}"},
            files={"file": ("iso_audit.docx", audit_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={
                "name": "Log Audit ISO",
                "department_id": "QA",
                "use_case_code": "sop_iso_audit",
            },
        )
        self.assertEqual(up_audit.status_code, 200, up_audit.text)
        audit_tpl_id = up_audit.json()["template"]["id"]

        def _fake_ollama_post(url, json=None, timeout=None):
            if "/api/chat" in url:
                user_msg = (json or {}).get("messages", [{}])[-1].get("content", "")
                if "penemuan_audit" in user_msg:
                    content = (
                        "<think>Internal chain of thought that must be stripped.</think>\n"
                        "```json\n"
                        '{"tajuk_audit": "**Audit Pematuhan ISO 9001**", '
                        '"skop_audit": "Semakan dengan dengan prosedur QA", '
                        '"penemuan_audit": [{"penemuan": "Log ujian tidak ditandatangani", "risiko": "Tinggi"}]}\n'
                        "```"
                    )
                else:
                    content = (
                        "<think>Hidden reasoning</think>\n"
                        "```json\n"
                        '{"tajuk_projek": "**Migrasi Sistem 2enAI**", '
                        '"ringkasan_eksekutif": "Projek berjalan mengikut jadual dengan dengan kestabilan penuh.", '
                        '"tarikh_sasaran": "", '
                        '"senarai_tindakan": [{"bil": "01", "tindakan": "Sahkan UAT bersama QA"}]}\n'
                        "```"
                    )
                return _FakeHttpResponse(200, {"message": {"content": content}})
            raise AssertionError(f"Unexpected URL: {url}")

        with patch("generic_template_engine.httpx.post", side_effect=_fake_ollama_post):
            r1 = self.client.post(
                "/api/v1/tools/generate-with-template",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={
                    "template_id": exec_tpl_id,
                    "source_text": "Projek Migrasi Sistem 2enAI berjalan lancar. QA perlu mengesahkan UAT.",
                },
            )
            self.assertEqual(r1.status_code, 200, r1.text)
            b1 = r1.json()
            self.assertEqual(b1["engine_mode"], "generic_template")
            self.assertEqual(b1["use_case_code"], "exec_summary_translate")
            self.assertEqual(b1["fields_preview"]["tarikh_sasaran"], "Tidak dinyatakan")

            # Verify rendered .docx has 0 unmapped {{ }}, 0 <think>, 0 ** Markdown, and collapsed duplicate words
            docx1_path = self.tmp_path / "generated_docs" / b1["docx_filename"]
            self.assertTrue(docx1_path.is_file())
            doc1 = Document(str(docx1_path))
            full_text1 = "\n".join(p.text for p in doc1.paragraphs) + "\n" + "\n".join(
                c.text for t in doc1.tables for r in t.rows for c in r.cells
            )
            self.assertIn("Migrasi Sistem 2enAI", full_text1)
            self.assertIn("Sahkan UAT bersama QA", full_text1)
            self.assertNotIn("{{", full_text1)
            self.assertNotIn("<think>", full_text1)
            self.assertNotIn("**", full_text1)
            self.assertNotIn("dengan dengan", full_text1)
            # Verify OOXML w:cantSplit applied on table rows
            self.assertIn("cantSplit", doc1.tables[0].rows[0]._tr.xml)

            r2 = self.client.post(
                "/api/v1/tools/generate-with-template",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={
                    "template_id": audit_tpl_id,
                    "source_text": "Audit ISO 9001 mendapati log ujian QA tidak ditandatangani.",
                },
            )
            self.assertEqual(r2.status_code, 200, r2.text)
            b2 = r2.json()
            self.assertEqual(b2["engine_mode"], "generic_template")
            self.assertEqual(b2["use_case_code"], "sop_iso_audit")
            self.assertEqual(b2["fields_preview"]["penemuan_audit"][0]["risiko"], "Tinggi")

    def test_3_department_use_cases_rbac_enforcement_and_cross_dept_403(self):
        admin_tok = _make_jwt("admin@2enapps.com", role="admin")
        hod_qa_tok = _make_jwt("hod.qa@2enapps.com", role="hod", department_code="QA")
        staff_qa_tok = _make_jwt("staff.qa@2enapps.com", role="staff", department_code="QA")
        staff_dev_tok = _make_jwt("staff.dev@2enapps.com", role="staff", department_code="DEV")

        tpl_bytes = _make_generic_template_docx_bytes(paragraphs=["Audit: {{ tajuk_audit }}"])
        up = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin_tok}"},
            files={"file": ("qa_sop.docx", tpl_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "QA SOP Audit", "department_id": "QA", "use_case_code": "sop_iso_audit"},
        )
        self.assertEqual(up.status_code, 200)
        qa_tpl_id = up.json()["template"]["id"]

        # 1. Cross-department Staff (DEV) trying to use unshared QA template -> 403
        r_cross = self.client.post(
            "/api/v1/tools/generate-with-template",
            headers={"Authorization": f"Bearer {staff_dev_tok}"},
            json={"template_id": qa_tpl_id, "source_text": "Nota audit."},
        )
        self.assertEqual(r_cross.status_code, 403)

        # 2. sop_iso_audit is disabled by default for QA -> HOD & Staff receive 403
        for tok in (hod_qa_tok, staff_qa_tok):
            r_dis = self.client.post(
                "/api/v1/tools/generate-with-template",
                headers={"Authorization": f"Bearer {tok}"},
                json={"template_id": qa_tpl_id, "source_text": "Nota audit QA."},
            )
            self.assertEqual(r_dis.status_code, 403)
            self.assertIn("sop_iso_audit", r_dis.json()["detail"])

        # 3. Admin enables sop_iso_audit for QA -> Staff now receives 200
        en_resp = self.client.put(
            "/api/v1/governance/config",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"department_use_cases": {"QA": {"sop_iso_audit": True}}},
        )
        self.assertEqual(en_resp.status_code, 200)

        fake_ok = _FakeHttpResponse(200, {"message": {"content": '{"tajuk_audit": "Audit QA Q4"}'}})
        with patch("generic_template_engine.httpx.post", return_value=fake_ok):
            r_ok = self.client.post(
                "/api/v1/tools/generate-with-template",
                headers={"Authorization": f"Bearer {staff_qa_tok}"},
                json={"template_id": qa_tpl_id, "source_text": "Nota audit QA Q4."},
            )
            self.assertEqual(r_ok.status_code, 200, r_ok.text)
            self.assertEqual(r_ok.json()["fields_preview"]["tajuk_audit"], "Audit QA Q4")

    def test_4_backward_compatibility_meeting_minutes_routes_to_route_a(self):
        import main as ai_main
        from generic_template_engine import should_use_generic_engine

        admin_tok = _make_jwt("admin@2enapps.com", role="admin")
        mm_bytes = _make_generic_template_docx_bytes(paragraphs=["Tajuk: {{ tajuk_mesyuarat }}"])
        up_mm = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin_tok}"},
            files={"file": ("std_mm.docx", mm_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "Standard Minutes", "department_id": "GLOBAL", "use_case_code": "MEETING_MINUTES"},
        )
        self.assertEqual(up_mm.status_code, 200)
        mm_tpl = up_mm.json()["template"]
        self.assertFalse(should_use_generic_engine(mm_tpl))

        mock_route_a = AsyncMock(return_value={"success": True, "route": "meeting_minutes_pipeline"})
        with patch.object(ai_main, "process_meeting_file_tool", mock_route_a):
            r = self.client.post(
                "/api/v1/tools/generate-with-template",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={"template_id": mm_tpl["id"], "raw_content": "WEBVTT\n\n00:00:01.000 --> 00:00:04.000\nAli: Selamat pagi."},
            )
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["route"], "meeting_minutes_pipeline")
            mock_route_a.assert_awaited_once()

    def test_5_fail_open_rsi_and_flexible_docx_input_ingestion(self):
        from generic_template_engine import extract_source_text

        os.environ["ENABLE_RSI_AUTO_NORMALIZE"] = "true"
        admin_tok = _make_jwt("admin@2enapps.com", role="admin")

        # Create a source .docx with both paragraph and table content
        src_docx_path = self.tmp_path / "source_interview.docx"
        src_docx_path.write_bytes(
            _make_generic_template_docx_bytes(
                paragraphs=["Temu Bual Keperluan Bisnes Modul Kewangan"],
                table_rows=[["Keperluan", "Keutamaan"], ["Eksport Lejar Bulanan", "Tinggi"]],
            )
        )
        extracted, label = extract_source_text(file_path=str(src_docx_path))
        self.assertEqual(label, "source_interview.docx")
        self.assertIn("Modul Kewangan", extracted)
        self.assertIn("Eksport Lejar Bulanan | Tinggi", extracted)

        # Upload BRD template
        brd_bytes = _make_generic_template_docx_bytes(paragraphs=["BRD: {{ tajuk_brd }}", "Ringkasan: {{ ringkasan }}"])
        up_brd = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin_tok}"},
            files={"file": ("brd_tpl.docx", brd_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "BRD Draft", "department_id": "BA_SA", "use_case_code": "brd_srs_sds_draft"},
        )
        self.assertEqual(up_brd.status_code, 200)
        brd_tpl_id = up_brd.json()["template"]["id"]

        def _post_with_rsi_down(url, json=None, timeout=None):
            if ":8002" in url:
                raise httpx.ConnectTimeout("RSI service offline")
            if "/api/chat" in url:
                return _FakeHttpResponse(
                    200,
                    {"message": {"content": '{"tajuk_brd": "BRD Modul Kewangan", "ringkasan": "Eksport Lejar Bulanan"}'}},
                )
            raise AssertionError(f"Unexpected URL: {url}")

        with patch("generic_template_engine.httpx.post", side_effect=_post_with_rsi_down):
            r = self.client.post(
                "/api/v1/tools/generate-with-template",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={"template_id": brd_tpl_id, "file_path": str(src_docx_path)},
            )
            self.assertEqual(r.status_code, 200, r.text)
            body = r.json()
            self.assertEqual(body["source_label"], "source_interview.docx")
            self.assertEqual(body["fields_preview"]["tajuk_brd"], "BRD Modul Kewangan")

    def test_6_date_and_year_drift_grounding_eliminates_2052_preserves_currency_and_2026(self):
        admin_tok = _make_jwt("admin@2enapps.com", role="admin")
        tpl_bytes = _make_generic_template_docx_bytes(
            paragraphs=[
                "Ringkasan: {{ ringkasan_eksekutif }}",
                "Kos: {{ anggaran_kos }}",
            ],
            table_rows=[
                ["Perkara", "Tarikh"],
                ["{%tr for item in senarai_tindakan %}", ""],
                ["{{ item.perkara }}", "{{ item.tarikh }}"],
                ["{%tr endfor %}", ""],
            ],
        )
        up = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin_tok}"},
            files={"file": ("drift_guard.docx", tpl_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "Year Drift Guard", "department_id": "GLOBAL", "use_case_code": "exec_summary_translate"},
        )
        self.assertEqual(up.status_code, 200)
        tpl_id = up.json()["template"]["id"]

        drifted_ollama = _FakeHttpResponse(
            200,
            {
                "message": {
                    "content": json.dumps(
                        {
                            "ringkasan_eksekutif": "Pembentangan dijadualkan pada hari Isnin, 22 Disember 2052 dengan bajet RM 2050.",
                            "anggaran_kos": "RM 2050 (Ruj: REF-2055)",
                            "senarai_tindakan": [
                                {"perkara": "Bentang laporan", "tarikh": "22 Disember 2052"},
                            ],
                        }
                    )
                }
            },
        )
        with patch("generic_template_engine.httpx.post", return_value=drifted_ollama):
            r = self.client.post(
                "/api/v1/tools/generate-with-template",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={
                    "template_id": tpl_id,
                    "source_text": "Pembentangan kepada pengurusan dijadualkan pada 22 Disember 2026 dengan bajet RM 2050 (Ruj: REF-2055).",
                },
            )
            self.assertEqual(r.status_code, 200, r.text)
            fp = r.json()["fields_preview"]
            self.assertNotIn("2052", fp["ringkasan_eksekutif"])
            self.assertIn("22 Disember 2026", fp["ringkasan_eksekutif"])
            self.assertNotIn("hari Isnin", fp["ringkasan_eksekutif"])
            self.assertIn("RM 2050", fp["anggaran_kos"])
            self.assertIn("REF-2055", fp["anggaran_kos"])
            self.assertEqual(fp["senarai_tindakan"][0]["tarikh"], "22 Disember 2026")


if __name__ == "__main__":
    unittest.main(verbosity=2)
