"""
Phase 1 Automated Verification Suite — Department RBAC, Dynamic Template Engine & RAG+ Isolation.
Runs standalone with `ai-service\\venv\\Scripts\\python.exe test_rbac_phase1.py` (or pytest).
Uses isolated temp SQLite & ChromaDB (or in-memory ChromaDB stub if chromadb is not in ai-service venv)
so production data is never touched.
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import time
import types
import unittest
from pathlib import Path

import jwt
from docx import Document
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parent
AI_SERVICE_DIR = ROOT_DIR / "ai-service"
RAG_SERVICE_DIR = ROOT_DIR / "nextcloud-rag-service"

if str(AI_SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(AI_SERVICE_DIR))

TEST_JWT_SECRET = "phase1-test-secret-key-2enai-suite-2026"
TEST_JWT_ALG = "HS256"


def _make_docx_bytes(placeholder_text: str = "Tajuk: {{ tajuk_mesyuarat }}") -> bytes:
    doc = Document()
    doc.add_paragraph(placeholder_text)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_jwt(
    email: str,
    role: str = "staff",
    department_code: str | None = None,
    exp_offset_seconds: int = 3600,
    secret: str = TEST_JWT_SECRET,
) -> str:
    payload = {
        "email": email,
        "role": role,
        "exp": int(time.time()) + exp_offset_seconds,
    }
    if department_code:
        payload["department_code"] = department_code
    return jwt.encode(payload, secret, algorithm=TEST_JWT_ALG)


class _InMemoryChromaCollection:
    """Minimal ChromaDB-compatible collection supporting `$or` and `$eq` `where` filters."""

    def __init__(self, name: str):
        self.name = name
        self._records: dict[str, dict] = {}

    def count(self) -> int:
        return len(self._records)

    def _matches_where(self, meta: dict, where: dict | None) -> bool:
        if not where:
            return True
        if "$or" in where:
            return any(self._matches_where(meta, clause) for clause in where["$or"])
        if "$and" in where:
            return all(self._matches_where(meta, clause) for clause in where["$and"])
        for k, cond in where.items():
            val = meta.get(k)
            if isinstance(cond, dict):
                if "$eq" in cond and val != cond["$eq"]:
                    return False
            elif val != cond:
                return False
        return True

    def delete(self, where: dict | None = None) -> None:
        to_del = [rid for rid, rec in self._records.items() if self._matches_where(rec["meta"], where)]
        for rid in to_del:
            del self._records[rid]

    def upsert(self, ids, embeddings, documents, metadatas) -> None:
        for rid, emb, doc, meta in zip(ids, embeddings, documents, metadatas):
            self._records[rid] = {"emb": emb, "doc": doc, "meta": dict(meta)}

    def query(self, query_embeddings, n_results=5, where=None, include=None):
        matched = [rec for rec in self._records.values() if self._matches_where(rec["meta"], where)]
        matched = matched[:n_results]
        return {
            "documents": [[r["doc"] for r in matched]],
            "metadatas": [[r["meta"] for r in matched]],
            "distances": [[0.1 for _ in matched]],
        }


class _InMemoryChromaClient:
    def __init__(self, path: str = ""):
        self._cols: dict[str, _InMemoryChromaCollection] = {}

    def get_or_create_collection(self, name: str, metadata=None):
        if name not in self._cols:
            self._cols[name] = _InMemoryChromaCollection(name)
        return self._cols[name]


class TestPhase1RBACAndRAGPlus(unittest.TestCase):
    def setUp(self):
        import governance_config as gov_cfg
        import main as ai_main
        from template_manager import TemplateManager

        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)

        self._orig_gov_config_file = gov_cfg.CONFIG_FILE
        self._orig_gov_audit_file = gov_cfg.AUDIT_FILE
        gov_cfg.CONFIG_FILE = self.tmp_path / "governance_config.json"
        gov_cfg.AUDIT_FILE = self.tmp_path / "governance_audit.jsonl"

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
        self.tm.upsert_user("staff.qa@2enapps.com", role="staff", department_code="QA")
        self.tm.upsert_user("staff.dev@2enapps.com", role="staff", department_code="DEV")
        self.tm.upsert_user("hod.basa@2enapps.com", role="hod", department_code="BA_SA")

        self.tm.generate_cached_preview = lambda _tid, _path: (False, False)  # type: ignore[method-assign]
        self._orig_tm = ai_main.template_manager
        ai_main.template_manager = self.tm
        self.client = TestClient(ai_main.app)

    def tearDown(self):
        import governance_config as gov_cfg
        import main as ai_main

        ai_main.template_manager = self._orig_tm
        gov_cfg.CONFIG_FILE = self._orig_gov_config_file
        gov_cfg.AUDIT_FILE = self._orig_gov_audit_file
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_1_staff_cannot_upload_or_delete_template(self):
        staff_token = _make_jwt("staff.qa@2enapps.com", role="staff", department_code="QA")
        admin_token = _make_jwt("admin@2enapps.com", role="admin")

        resp = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {staff_token}"},
            files={"file": ("staff_try.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "Staff Forbidden", "department_code": "QA"},
        )
        self.assertEqual(resp.status_code, 403)

        up_admin = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin_token}"},
            files={"file": ("qa_doc.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "QA Official", "department_code": "QA"},
        )
        self.assertEqual(up_admin.status_code, 200)
        tpl_id = up_admin.json()["template"]["id"]

        del_staff = self.client.delete(
            f"/api/v1/templates/{tpl_id}",
            headers={"Authorization": f"Bearer {staff_token}"},
        )
        self.assertEqual(del_staff.status_code, 403)

    def test_2_hod_qa_can_manage_qa_only_not_basa_or_global(self):
        hod_qa_token = _make_jwt("hod.qa@2enapps.com", role="hod", department_code="QA")
        admin_token = _make_jwt("admin@2enapps.com", role="admin")

        up_qa = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {hod_qa_token}"},
            files={"file": ("qa_audit.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "QA Audit Log", "department_code": "QA", "use_case_code": "QA_AUDIT"},
        )
        self.assertEqual(up_qa.status_code, 200)
        qa_tpl_id = up_qa.json()["template"]["id"]
        self.assertEqual(up_qa.json()["template"]["department_code"], "QA")

        edit_qa = self.client.patch(
            f"/api/v1/templates/{qa_tpl_id}",
            headers={"Authorization": f"Bearer {hod_qa_token}"},
            json={"name": "QA Audit Log v2", "system_prompt": "Semak SOP QA."},
        )
        self.assertEqual(edit_qa.status_code, 200)
        self.assertEqual(edit_qa.json()["template"]["name"], "QA Audit Log v2")

        up_basa = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {hod_qa_token}"},
            files={"file": ("basa_try.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "BA_SA Forbidden", "department_code": "BA_SA"},
        )
        self.assertEqual(up_basa.status_code, 403)

        up_global = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {hod_qa_token}"},
            files={"file": ("global_try.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "Global Forbidden", "department_code": "GLOBAL"},
        )
        self.assertEqual(up_global.status_code, 403)

        admin_global = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin_token}"},
            files={"file": ("global_ok.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "Global Official"},
        )
        self.assertEqual(admin_global.status_code, 200)
        global_tpl_id = admin_global.json()["template"]["id"]
        self.assertIsNone(admin_global.json()["template"]["department_id"])

        self.assertEqual(
            self.client.delete(
                f"/api/v1/templates/{global_tpl_id}",
                headers={"Authorization": f"Bearer {hod_qa_token}"},
            ).status_code,
            403,
        )

        del_qa = self.client.delete(
            f"/api/v1/templates/{qa_tpl_id}",
            headers={"Authorization": f"Bearer {hod_qa_token}"},
        )
        self.assertEqual(del_qa.status_code, 200)

    def test_3_admin_manages_all_departments_and_global(self):
        admin_token = _make_jwt("admin@2enapps.com", role="admin")

        depts_resp = self.client.get(
            "/api/v1/governance/departments",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(depts_resp.status_code, 200)
        codes = {d["code"] for d in depts_resp.json()["departments"]}
        self.assertTrue({"BA_SA", "QA", "PM", "DEV"}.issubset(codes))

        created_ids = []
        for dept_code, name in [(None, "Global Tpl"), ("BA_SA", "BA_SA Tpl"), ("DEV", "DEV Tpl")]:
            data = {"name": name}
            if dept_code:
                data["department_code"] = dept_code
            r = self.client.post(
                "/api/v1/templates/upload",
                headers={"Authorization": f"Bearer {admin_token}"},
                files={"file": (f"{name.replace(' ', '_')}.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                data=data,
            )
            self.assertEqual(r.status_code, 200)
            created_ids.append(r.json()["template"]["id"])

        list_resp = self.client.get(
            "/api/v1/templates/public",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        self.assertEqual(list_resp.status_code, 200)
        visible_ids = {t["id"] for t in list_resp.json()["templates"]}
        for cid in created_ids:
            self.assertIn(cid, visible_ids)

    def test_4_shared_template_visibility_basa_shared_with_qa_hidden_from_dev(self):
        hod_basa_token = _make_jwt("hod.basa@2enapps.com", role="hod", department_code="BA_SA")
        staff_qa_token = _make_jwt("staff.qa@2enapps.com", role="staff", department_code="QA")
        staff_dev_token = _make_jwt("staff.dev@2enapps.com", role="staff", department_code="DEV")

        up = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {hod_basa_token}"},
            files={"file": ("basa_shared.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={
                "name": "BRS Collab QA",
                "department_code": "BA_SA",
                "shared_with_departments": '["QA"]',
            },
        )
        self.assertEqual(up.status_code, 200)
        shared_tpl_id = up.json()["template"]["id"]

        qa_list = self.client.get(
            "/api/v1/templates/public",
            headers={"Authorization": f"Bearer {staff_qa_token}"},
        )
        self.assertEqual(qa_list.status_code, 200)
        self.assertIn(shared_tpl_id, {t["id"] for t in qa_list.json()["templates"]})

        qa_sel = self.client.post(
            "/api/v1/templates/active-selection",
            headers={"Authorization": f"Bearer {staff_qa_token}"},
            json={"template_id": shared_tpl_id},
        )
        self.assertEqual(qa_sel.status_code, 200)

        dev_list = self.client.get(
            "/api/v1/templates/public",
            headers={"Authorization": f"Bearer {staff_dev_token}"},
        )
        self.assertEqual(dev_list.status_code, 200)
        self.assertNotIn(shared_tpl_id, {t["id"] for t in dev_list.json()["templates"]})

        dev_sel = self.client.post(
            "/api/v1/templates/active-selection",
            headers={"Authorization": f"Bearer {staff_dev_token}"},
            json={"template_id": shared_tpl_id},
        )
        self.assertEqual(dev_sel.status_code, 403)

        dev_gen = self.client.post(
            "/api/v1/tools/generate-with-template",
            headers={"Authorization": f"Bearer {staff_dev_token}"},
            json={"template_id": shared_tpl_id, "raw_content": "test"},
        )
        self.assertEqual(dev_gen.status_code, 403)

    def test_5_jwt_validation_valid_invalid_expired_missing(self):
        valid_token = _make_jwt("staff.qa@2enapps.com", role="staff", department_code="QA")
        me_ok = self.client.get(
            "/api/v1/governance/me",
            headers={"Authorization": f"Bearer {valid_token}"},
        )
        self.assertEqual(me_ok.status_code, 200)
        body = me_ok.json()
        self.assertEqual(body["role"], "staff")
        self.assertEqual(body["department_code"], "QA")

        bad_token = _make_jwt("staff.qa@2enapps.com", secret="wrong-secret")
        self.assertEqual(
            self.client.get(
                "/api/v1/governance/me",
                headers={"Authorization": f"Bearer {bad_token}"},
            ).status_code,
            401,
        )

        expired_token = _make_jwt("staff.qa@2enapps.com", exp_offset_seconds=-60)
        self.assertEqual(
            self.client.get(
                "/api/v1/governance/me",
                headers={"Authorization": f"Bearer {expired_token}"},
            ).status_code,
            401,
        )

        self.assertEqual(self.client.get("/api/v1/governance/me").status_code, 401)

    def test_6_rag_plus_department_isolation_and_style_memory_separation(self):
        if str(RAG_SERVICE_DIR) not in sys.path:
            sys.path.insert(0, str(RAG_SERVICE_DIR))

        # Provide lightweight stubs only if chromadb / pypdf are not installed in this venv
        injected_stubs = []
        if "chromadb" not in sys.modules:
            try:
                import chromadb  # noqa: F401
            except ImportError:
                fake_chroma = types.ModuleType("chromadb")
                fake_chroma.PersistentClient = _InMemoryChromaClient  # type: ignore[attr-defined]
                sys.modules["chromadb"] = fake_chroma
                injected_stubs.append("chromadb")
        if "pypdf" not in sys.modules:
            try:
                import pypdf  # noqa: F401
            except ImportError:
                fake_pypdf = types.ModuleType("pypdf")
                fake_pypdf.PdfReader = object  # type: ignore[attr-defined]
                sys.modules["pypdf"] = fake_pypdf
                injected_stubs.append("pypdf")

        try:
            import app as rag_app
            from rag_engine import NextcloudRAGEngine

            engine = NextcloudRAGEngine(
                chroma_persist_dir=str(self.tmp_path / "chroma_db"),
                state_db_path=str(self.tmp_path / "sync_state.sqlite3"),
                ollama_base_url="http://127.0.0.1:11434",
                embed_model="nomic-embed-text",
                collection_name="test_rag_plus_docs",
            )
            engine.embed_text = lambda text, timeout=30.0: [1.0, 0.5, 0.25, 0.1]  # type: ignore[method-assign]
            orig_rag = rag_app.rag_engine
            rag_app.rag_engine = engine
            try:
                engine.index_text_document(
                    filename="qa_audit_rahsia.pdf",
                    text="Laporan audit rahsia QA mengenai kecacatan kritikal UAT.",
                    department_id="QA",
                    is_global=False,
                    source_path="/Jabatan/QA/qa_audit_rahsia.pdf",
                    nextcloud_url="https://cloud.local/f/qa1",
                )
                engine.index_text_document(
                    filename="dasar_global_syarikat.pdf",
                    text="Dasar global syarikat mengenai audit dalaman dan mesyuarat rasmi.",
                    department_id="GLOBAL",
                    is_global=True,
                    source_path="/Global/dasar_global_syarikat.pdf",
                    nextcloud_url="https://cloud.local/f/g1",
                )
                style_res = engine.learn_style_example(
                    document_id="doc_style_1",
                    topic_summary="Mesyuarat Penyelarasan Projek",
                    example_text="Gaya penulisan minit rasmi kerajaan.",
                )
                self.assertTrue(style_res["stored"])

                rag_client = TestClient(rag_app.app)
                dev_token = _make_jwt("staff.dev@2enapps.com", role="staff", department_code="DEV")
                admin_token = _make_jwt("admin@2enapps.com", role="admin")

                dev_resp = rag_client.post(
                    "/api/v1/rag/search",
                    headers={"Authorization": f"Bearer {dev_token}"},
                    json={"query": "audit rahsia dasar", "top_k": 5},
                )
                self.assertEqual(dev_resp.status_code, 200)
                dev_filenames = [s["filename"] for s in dev_resp.json()["sources"]]
                self.assertNotIn("qa_audit_rahsia.pdf", dev_filenames)
                self.assertIn("dasar_global_syarikat.pdf", dev_filenames)

                admin_resp = rag_client.post(
                    "/api/v1/rag/search",
                    headers={"Authorization": f"Bearer {admin_token}"},
                    json={"query": "audit rahsia dasar", "top_k": 5},
                )
                self.assertEqual(admin_resp.status_code, 200)
                admin_filenames = {s["filename"] for s in admin_resp.json()["sources"]}
                self.assertIn("qa_audit_rahsia.pdf", admin_filenames)
                self.assertIn("dasar_global_syarikat.pdf", admin_filenames)

                self.assertEqual(engine._style_collection.count(), 1)
                self.assertNotIn("doc_style_1", admin_filenames)
            finally:
                rag_app.rag_engine = orig_rag
        finally:
            for mod_name in injected_stubs:
                sys.modules.pop(mod_name, None)

    def test_7_phase2_hod_basa_rbac_forged_dept_and_metadata_patch(self):
        hod_basa = _make_jwt("hod.basa@2enapps.com", role="hod", department_code="BA_SA")
        admin = _make_jwt("admin@2enapps.com", role="admin")
        staff_qa = _make_jwt("staff.qa@2enapps.com", role="staff", department_code="QA")

        # HOD BA_SA uploads own BA_SA template -> 200
        up_ok = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {hod_basa}"},
            files={"file": ("basa_own.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "BA_SA Own", "department_id": "BA_SA", "use_case_code": "BRD_SRS_SDS_DRAFT"},
        )
        self.assertEqual(up_ok.status_code, 200, up_ok.text)
        basa_id = up_ok.json()["template"]["id"]

        # HOD BA_SA edits own template via /metadata -> 200
        patch_ok = self.client.patch(
            f"/api/v1/templates/{basa_id}/metadata",
            headers={"Authorization": f"Bearer {hod_basa}"},
            json={"shared_with_departments": ["QA"], "system_prompt": "Fokus kepada BRS."},
        )
        self.assertEqual(patch_ok.status_code, 200, patch_ok.text)
        self.assertEqual(patch_ok.json()["template"]["shared_with_departments"], ["QA"])

        # HOD BA_SA forging department_id="GLOBAL" or "QA" on upload -> 403
        for forged in ("GLOBAL", "QA"):
            r_forged = self.client.post(
                "/api/v1/templates/upload",
                headers={"Authorization": f"Bearer {hod_basa}"},
                files={"file": ("forged.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                data={"name": f"Forged {forged}", "department_id": forged},
            )
            self.assertEqual(r_forged.status_code, 403)

        # Admin uploads QA and GLOBAL templates; HOD BA_SA cannot edit or delete either -> 403
        qa_tpl_id = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin}"},
            files={"file": ("qa_only.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "QA Only", "department_id": "QA"},
        ).json()["template"]["id"]
        global_tpl_id = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {admin}"},
            files={"file": ("glob_only.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "Global Only", "department_id": "GLOBAL"},
        ).json()["template"]["id"]

        for other_id in (qa_tpl_id, global_tpl_id):
            self.assertEqual(
                self.client.patch(
                    f"/api/v1/templates/{other_id}/metadata",
                    headers={"Authorization": f"Bearer {hod_basa}"},
                    json={"name": "Hijack"},
                ).status_code,
                403,
            )
            self.assertEqual(
                self.client.delete(
                    f"/api/v1/templates/{other_id}",
                    headers={"Authorization": f"Bearer {hod_basa}"},
                ).status_code,
                403,
            )

        # Staff cannot edit, bulk-enrol, or PUT config -> 403
        self.assertEqual(
            self.client.patch(
                f"/api/v1/templates/{qa_tpl_id}/metadata",
                headers={"Authorization": f"Bearer {staff_qa}"},
                json={"name": "Staff Edit"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/governance/enrolments/bulk",
                headers={"Authorization": f"Bearer {staff_qa}"},
                json={"emails_raw": "x@2enapps.com", "role": "staff", "department_id": "QA"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.put(
                "/api/v1/governance/config",
                headers={"Authorization": f"Bearer {staff_qa}"},
                json={"department_use_cases": {"QA": {"uat_bug_triage": True}}},
            ).status_code,
            403,
        )

        # HOD BA_SA deletes own BA_SA template -> 200
        self.assertEqual(
            self.client.delete(
                f"/api/v1/templates/{basa_id}",
                headers={"Authorization": f"Bearer {hod_basa}"},
            ).status_code,
            200,
        )

    def test_8_phase2_sharing_revocation_active_selection_fallback_and_unenrolled_visibility(self):
        hod_basa = _make_jwt("hod.basa@2enapps.com", role="hod", department_code="BA_SA")
        staff_qa = _make_jwt("staff.qa@2enapps.com", role="staff", department_code="QA")
        staff_dev = _make_jwt("staff.dev@2enapps.com", role="staff", department_code="DEV")
        unenrolled = _make_jwt("newbie@external.my", role="staff")

        up = self.client.post(
            "/api/v1/templates/upload",
            headers={"Authorization": f"Bearer {hod_basa}"},
            files={"file": ("shared_basa.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
            data={"name": "Shared BA_SA", "department_id": "BA_SA", "shared_with_departments": '["QA"]'},
        )
        self.assertEqual(up.status_code, 200)
        tpl_id = up.json()["template"]["id"]

        # Visible to BA_SA and QA, hidden from DEV and unenrolled user
        for tok in (hod_basa, staff_qa):
            ids = {t["id"] for t in self.client.get("/api/v1/templates/public", headers={"Authorization": f"Bearer {tok}"}).json()["templates"]}
            self.assertIn(tpl_id, ids)
        for tok in (staff_dev, unenrolled):
            ids = {t["id"] for t in self.client.get("/api/v1/templates/public", headers={"Authorization": f"Bearer {tok}"}).json()["templates"]}
            self.assertNotIn(tpl_id, ids)

        # QA selects the shared template as active
        sel = self.client.post(
            "/api/v1/templates/active-selection",
            headers={"Authorization": f"Bearer {staff_qa}"},
            json={"template_id": tpl_id},
        )
        self.assertEqual(sel.status_code, 200)
        pub_before = self.client.get("/api/v1/templates/public", headers={"Authorization": f"Bearer {staff_qa}"}).json()
        self.assertEqual(pub_before["active_template_id"], tpl_id)

        # Revoke QA sharing -> QA's active_template_id automatically falls back to 'default'
        revoke = self.client.patch(
            f"/api/v1/templates/{tpl_id}/metadata",
            headers={"Authorization": f"Bearer {hod_basa}"},
            json={"shared_with_departments": []},
        )
        self.assertEqual(revoke.status_code, 200)
        pub_after = self.client.get("/api/v1/templates/public", headers={"Authorization": f"Bearer {staff_qa}"}).json()
        self.assertEqual(pub_after["active_template_id"], "default")
        self.assertNotIn(tpl_id, {t["id"] for t in pub_after["templates"]})

    def test_9_phase2_invalid_dept_422_use_case_matrix_bulk_enrol_and_krisa_guards(self):
        import governance_config as gov_cfg

        admin = _make_jwt("admin@2enapps.com", role="admin")
        hod_qa = _make_jwt("hod.qa@2enapps.com", role="hod", department_code="QA")
        staff_qa = _make_jwt("staff.qa@2enapps.com", role="staff", department_code="QA")

        # Invalid department code -> 422 across upload, shared_with, config, and bulk enrolment
        self.assertEqual(
            self.client.post(
                "/api/v1/templates/upload",
                headers={"Authorization": f"Bearer {admin}"},
                files={"file": ("bad_dept.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                data={"name": "Bad Dept", "department_id": "INVALID_DEPT"},
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/templates/upload",
                headers={"Authorization": f"Bearer {admin}"},
                files={"file": ("bad_share.docx", _make_docx_bytes(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
                data={"name": "Bad Share", "department_id": "QA", "shared_with_departments": '["NO_SUCH_DEPT"]'},
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.put(
                "/api/v1/governance/config",
                headers={"Authorization": f"Bearer {admin}"},
                json={"department_use_cases": {"BOGUS": {"rag_plus": True}}},
            ).status_code,
            422,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/governance/enrolments/bulk",
                headers={"Authorization": f"Bearer {admin}"},
                json={"emails_raw": "a@2enapps.com", "role": "staff", "department_id": "BOGUS"},
            ).status_code,
            422,
        )

        # Toggle department_use_cases via PUT /api/v1/governance/config and verify in GET /api/v1/governance/me
        put_uc = self.client.put(
            "/api/v1/governance/config",
            headers={"Authorization": f"Bearer {admin}"},
            json={"department_use_cases": {"QA": {"uat_bug_triage": True, "sop_iso_audit": True, "krisa_mcp": False}}},
        )
        self.assertEqual(put_uc.status_code, 200, put_uc.text)
        me_qa = self.client.get("/api/v1/governance/me", headers={"Authorization": f"Bearer {staff_qa}"}).json()
        self.assertEqual(me_qa["department_id"], "QA")
        self.assertEqual(me_qa["department_name"], "Quality Assurance")
        self.assertIn("uat_bug_triage", me_qa["enabled_use_cases"])
        self.assertIn("sop_iso_audit", me_qa["enabled_use_cases"])
        self.assertNotIn("krisa_mcp", me_qa["enabled_use_cases"])

        # HOD cannot PUT config -> 403
        self.assertEqual(
            self.client.put(
                "/api/v1/governance/config",
                headers={"Authorization": f"Bearer {hod_qa}"},
                json={"department_use_cases": {"QA": {"rag_plus": False}}},
            ).status_code,
            403,
        )

        # Bulk enrolment parses mixed delimiters, ignores invalid emails, updates existing, logs audit
        bulk1 = self.client.post(
            "/api/v1/governance/enrolments/bulk",
            headers={"Authorization": f"Bearer {admin}"},
            json={
                "emails_raw": "Alpha@2enapps.com, beta@2enapps.com; not-an-email\ngamma@2enapps.com\nalpha@2enapps.com",
                "role": "hod",
                "department_id": "PM",
            },
        )
        self.assertEqual(bulk1.status_code, 200, bulk1.text)
        b1 = bulk1.json()
        self.assertEqual(b1["added"], ["alpha@2enapps.com", "beta@2enapps.com", "gamma@2enapps.com"])
        self.assertEqual(b1["updated"], [])
        self.assertEqual(b1["invalid"], ["not-an-email"])
        self.assertEqual(b1["total_processed"], 4)

        bulk2 = self.client.post(
            "/api/v1/governance/enrolments/bulk",
            headers={"Authorization": f"Bearer {admin}"},
            json={
                "emails_raw": "beta@2enapps.com, delta@2enapps.com",
                "role": "staff",
                "department_id": "DEV",
            },
        )
        self.assertEqual(bulk2.status_code, 200, bulk2.text)
        self.assertEqual(bulk2.json()["updated"], ["beta@2enapps.com"])
        self.assertEqual(bulk2.json()["added"], ["delta@2enapps.com"])

        audit_text = gov_cfg.AUDIT_FILE.read_text(encoding="utf-8")
        self.assertIn("bulk_upsert_email_enrolment", audit_text)

        # KRISA built-ins remain strictly read-only: DELETE -> 403, PATCH -> 403, set-default -> 400
        self.assertEqual(
            self.client.delete("/api/v1/templates/krisa_d01", headers={"Authorization": f"Bearer {admin}"}).status_code,
            403,
        )
        self.assertEqual(
            self.client.patch(
                "/api/v1/templates/krisa_d01/metadata",
                headers={"Authorization": f"Bearer {admin}"},
                json={"name": "Mutated KRISA"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post("/api/v1/templates/krisa_d01/set-default", headers={"Authorization": f"Bearer {admin}"}).status_code,
            400,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
