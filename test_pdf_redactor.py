"""
Sprint 3 Automated Verification Suite — Auto-Redact PDF (CPU-Only PyMuPDF) & Rules RBAC.
All temporary SQLite DBs, configs, audit logs, and PDFs are strictly isolated inside
tempfile.TemporaryDirectory().
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

import jwt
import pymupdf as fitz
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent
AI_SERVICE_DIR = ROOT_DIR / "ai-service"
if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

TEST_JWT_SECRET = "sprint3-auto-redact-pdf-secret-key-2026"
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


def _build_sample_pii_pdf_bytes() -> bytes:
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)
    lines = [
        "LAPORAN PRESTASI SUKU KEEMPAT",
        "Laporan prestasi suku keempat berjalan lancar tanpa sebarang gangguan.",
        "Nama Pegawai: Encik Ahmad",
        "No. MyKad: 990112-10-5432",
        "Akaun Maybank: 114012345678",
        "Telefon: +6012-3456789",
        "E-mel: rahsia.staff@2enapps.com",
        "Alamat: No. 14, Jalan Ampang, Taman Melawati, 53100 Kuala Lumpur",
        "Kod Projek Sulit: PROJEK-RAHSIA-99",
    ]
    y = 72
    for line in lines:
        page.insert_text((50, y), line, fontsize=11)
        y += 24
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


class TestAutoRedactPDF(unittest.TestCase):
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
        ai_main.PDF_DIR = str(self.tmp_path / "generated_pdfs")
        os.makedirs(ai_main.PDF_DIR, exist_ok=True)

        self._orig_env = {
            "LIBRECHAT_JWT_SECRET": os.environ.get("LIBRECHAT_JWT_SECRET"),
            "LIBRECHAT_JWT_ALGORITHM": os.environ.get("LIBRECHAT_JWT_ALGORITHM"),
            "ALLOW_LEGACY_IDENTITY_HEADERS": os.environ.get("ALLOW_LEGACY_IDENTITY_HEADERS"),
        }
        os.environ["LIBRECHAT_JWT_SECRET"] = TEST_JWT_SECRET
        os.environ["LIBRECHAT_JWT_ALGORITHM"] = TEST_JWT_ALG
        os.environ["ALLOW_LEGACY_IDENTITY_HEADERS"] = "false"

        self.tm = TemplateManager(
            upload_dir=str(self.tmp_path / "uploads"),
            db_path=str(self.tmp_path / "templates.db"),
            preview_dir=str(self.tmp_path / "previews"),
        )
        self.tm.upsert_user("admin@2enapps.com", role="admin", department_code=None)
        self.tm.upsert_user("hod.qa@2enapps.com", role="hod", department_code="QA")
        self.tm.upsert_user("hod.basa@2enapps.com", role="hod", department_code="BA_SA")
        self.tm.upsert_user("staff.qa@2enapps.com", role="staff", department_code="QA")

        self._orig_tm = ai_main.template_manager
        ai_main.template_manager = self.tm
        self.client = TestClient(ai_main.app)

    def tearDown(self):
        import governance_config as gov_cfg
        import main as ai_main

        ai_main.template_manager = self._orig_tm
        ai_main.PDF_DIR = self._orig_pdf_dir
        gov_cfg.CONFIG_FILE = self._orig_gov_cfg
        gov_cfg.AUDIT_FILE = self._orig_gov_audit
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_1_true_pdf_text_stream_redaction_and_non_sensitive_preservation(self):
        admin_tok = _make_jwt("admin@2enapps.com", role="admin")

        # Configure custom secret code rule alongside all 5 built-in Malaysian PII rules
        r_put = self.client.put(
            "/api/v1/redaction/rules",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={
                "builtin": {
                    "mykad_ic": True,
                    "bank_account": True,
                    "phone_my": True,
                    "email": True,
                    "address_my": True,
                },
                "custom_rules": [
                    {
                        "label": "Kod Rahsia",
                        "pattern": "PROJEK-RAHSIA-99",
                        "is_regex": False,
                        "enabled": True,
                    }
                ],
            },
        )
        self.assertEqual(r_put.status_code, 200, r_put.text)

        pdf_bytes = _build_sample_pii_pdf_bytes()
        r_red = self.client.post(
            "/api/v1/tools/redact-pdf",
            headers={"Authorization": f"Bearer {admin_tok}"},
            files={"file": ("sample_sensitive.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(r_red.status_code, 200, r_red.text)
        body = r_red.json()
        self.assertTrue(body["verified_text_scrubbed"])
        self.assertGreaterEqual(body["total_redactions"], 6)
        self.assertEqual(body["pages_affected"], [1])

        out_pdf = self.tmp_path / "generated_pdfs" / body["filename"]
        self.assertTrue(out_pdf.is_file())
        with fitz.open(str(out_pdf)) as doc:
            scrubbed_text = "\n".join(p.get_text("text") for p in doc)

        # Every sensitive PII string MUST be permanently gone from the PDF text stream
        for secret in (
            "990112-10-5432",
            "114012345678",
            "+6012-3456789",
            "rahsia.staff@2enapps.com",
            "53100",
            "PROJEK-RAHSIA-99",
        ):
            self.assertNotIn(secret, scrubbed_text, f"Sensitive value '{secret}' leaked in PDF text stream!")

        # Non-sensitive prose MUST remain intact
        self.assertIn("Laporan prestasi suku keempat berjalan lancar", scrubbed_text)

    def test_2_redaction_rules_rbac_and_regex_safety(self):
        admin_tok = _make_jwt("admin@2enapps.com", role="admin")
        hod_qa_tok = _make_jwt("hod.qa@2enapps.com", role="hod", department_code="QA")
        hod_basa_tok = _make_jwt("hod.basa@2enapps.com", role="hod", department_code="BA_SA")
        staff_qa_tok = _make_jwt("staff.qa@2enapps.com", role="staff", department_code="QA")

        # Any authenticated user can GET rules
        self.assertEqual(
            self.client.get("/api/v1/redaction/rules", headers={"Authorization": f"Bearer {staff_qa_tok}"}).status_code,
            200,
        )

        # Admin & HOD QA can PUT rules -> 200
        for tok in (admin_tok, hod_qa_tok):
            r_ok = self.client.put(
                "/api/v1/redaction/rules",
                headers={"Authorization": f"Bearer {tok}"},
                json={"builtin": {"mykad_ic": True}, "custom_rules": []},
            )
            self.assertEqual(r_ok.status_code, 200, r_ok.text)

        # HOD BA_SA & Staff cannot PUT rules -> 403
        for tok in (hod_basa_tok, staff_qa_tok):
            r_forb = self.client.put(
                "/api/v1/redaction/rules",
                headers={"Authorization": f"Bearer {tok}"},
                json={"builtin": {"mykad_ic": False}},
            )
            self.assertEqual(r_forb.status_code, 403)

        # Invalid or ReDoS-prone custom regex -> 422
        for bad_pat in ("([a-z]+)+", "[unclosed"):
            r_bad = self.client.put(
                "/api/v1/redaction/rules",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={
                    "custom_rules": [
                        {"label": "BadRegex", "pattern": bad_pat, "is_regex": True, "enabled": True}
                    ]
                },
            )
            self.assertEqual(r_bad.status_code, 422)

    def test_3_use_case_matrix_enforcement_path_traversal_and_non_pdf_rejection(self):
        admin_tok = _make_jwt("admin@2enapps.com", role="admin")
        staff_qa_tok = _make_jwt("staff.qa@2enapps.com", role="staff", department_code="QA")
        pdf_bytes = _build_sample_pii_pdf_bytes()

        # auto_redact_pdf is disabled by default for QA -> Staff receives 403
        r_dis = self.client.post(
            "/api/v1/tools/redact-pdf",
            headers={"Authorization": f"Bearer {staff_qa_tok}"},
            files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(r_dis.status_code, 403)

        # Admin enables auto_redact_pdf for QA -> Staff now receives 200
        self.assertEqual(
            self.client.put(
                "/api/v1/governance/config",
                headers={"Authorization": f"Bearer {admin_tok}"},
                json={"department_use_cases": {"QA": {"auto_redact_pdf": True}}},
            ).status_code,
            200,
        )
        r_ok = self.client.post(
            "/api/v1/tools/redact-pdf",
            headers={"Authorization": f"Bearer {staff_qa_tok}"},
            files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
        )
        self.assertEqual(r_ok.status_code, 200, r_ok.text)

        # Path traversal -> 403
        r_trav = self.client.post(
            "/api/v1/tools/redact-pdf",
            headers={"Authorization": f"Bearer {admin_tok}"},
            json={"file_name": "../../etc/passwd"},
        )
        self.assertEqual(r_trav.status_code, 403)

        # Non-PDF bytes -> 400
        r_nonpdf = self.client.post(
            "/api/v1/tools/redact-pdf",
            headers={"Authorization": f"Bearer {admin_tok}"},
            files={"file": ("fake.pdf", b"NOT A REAL PDF FILE", "application/pdf")},
        )
        self.assertEqual(r_nonpdf.status_code, 400)

    def test_4_table_cell_bank_accounts_wrapped_emails_and_false_positive_guard(self):
        """Regression test for narrow PDF table cells:
        - Bank account digits followed by bank name on next line: 114012345678 / (Maybank) & 7012345678 / (CIMB Bank)
        - Line-wrapped email across 2 lines: ahmad.faisal@contoh- / syarikat.com.my
        - False-positive guard: normal reference numbers and dates without bank context remain intact.
        """
        from pdf_redactor import redact_pdf_file

        doc = fitz.open()
        page = doc.new_page(width=595, height=842)
        table_lines = [
            "DOKUMEN AWAM MESYUARAT 2026",
            "Tarikh Mesyuarat: 2026-12-23",
            "No. Rujukan Fail: 202604019999",
            "No. Akaun Bank",
            "114012345678",
            "(Maybank)",
            "7012345678",
            "(CIMB Bank)",
            "E-mel Pegawai",
            "ahmad.faisal@contoh-",
            "syarikat.com.my",
        ]
        y = 72
        for line in table_lines:
            page.insert_text((50, y), line, fontsize=11)
            y += 20
        in_pdf = self.tmp_path / "table_regression_in.pdf"
        out_pdf = self.tmp_path / "table_regression_out.pdf"
        doc.save(str(in_pdf))
        doc.close()

        active_rules = {
            "builtin": {
                "mykad_ic": True,
                "bank_account": True,
                "phone_my": True,
                "email": True,
                "address_my": True,
            },
            "custom_rules": [],
        }
        result = redact_pdf_file(str(in_pdf), str(out_pdf), active_rules)
        self.assertTrue(result["verified_text_scrubbed"])
        self.assertGreaterEqual(result["counts_by_rule"].get("bank_account", 0), 2)
        self.assertGreaterEqual(result["counts_by_rule"].get("email", 0), 1)

        with fitz.open(str(out_pdf)) as verify_doc:
            scrubbed_text = "\n".join(p.get_text("text") for p in verify_doc)

        # Sensitive table-cell values MUST be permanently removed
        for secret in (
            "114012345678",
            "7012345678",
            "ahmad.faisal@contoh-",
            "syarikat.com.my",
        ):
            self.assertNotIn(secret, scrubbed_text, f"Sensitive table value '{secret}' leaked!")

        # Safe anchor text, date, and non-bank reference number MUST remain intact
        self.assertIn("DOKUMEN AWAM MESYUARAT 2026", scrubbed_text)
        self.assertIn("2026-12-23", scrubbed_text)
        self.assertIn("202604019999", scrubbed_text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
