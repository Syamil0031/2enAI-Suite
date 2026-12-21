"""
Sprint 4 Automated Verification Suite — RAG+ Multi-Department Semantic Archive & ChromaDB Scoping.
All ChromaDB directories, SQLite state DBs, and governance_config.json snapshots are strictly
isolated inside tempfile.TemporaryDirectory().
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

try:
    import jwt  # type: ignore
except ImportError:
    jwt = None
from fastapi.testclient import TestClient

RAG_ROOT = Path(__file__).resolve().parent.parent
if str(RAG_ROOT) not in sys.path:
    sys.path.insert(0, str(RAG_ROOT))

TEST_JWT_SECRET = "sprint4-rag-department-scoping-secret-2026"
TEST_JWT_ALG = "HS256"


def _make_auth_headers(email: str, role: str = "staff", department_code: str | None = None) -> dict[str, str]:
    if jwt is not None:
        payload = {"email": email, "role": role, "exp": int(time.time()) + 3600}
        if department_code:
            payload["department_code"] = department_code
        tok = jwt.encode(payload, TEST_JWT_SECRET, algorithm=TEST_JWT_ALG)
        return {"Authorization": f"Bearer {tok}"}
    hdrs = {"X-2enAI-Email": email, "X-2enAI-Role": role}
    if department_code:
        hdrs["X-2enAI-Department"] = department_code
    return hdrs


class TestRAGDepartmentScoping(unittest.TestCase):
    def setUp(self):
        import app as rag_app
        from rag_engine import NextcloudRAGEngine

        self._tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.tmp_path = Path(self._tmp.name)

        self.gov_cfg_path = self.tmp_path / "governance_config.json"
        self.gov_cfg_path.write_text(
            json.dumps(
                {
                    "department_use_cases": {
                        "GLOBAL": {"rag_plus": True},
                        "BA_SA": {"rag_plus": True},
                        "QA": {"rag_plus": True},
                        "PM": {"rag_plus": True},
                        "DEV": {"rag_plus": True},
                    }
                }
            ),
            encoding="utf-8",
        )

        self._orig_env = {
            "LIBRECHAT_JWT_SECRET": os.environ.get("LIBRECHAT_JWT_SECRET"),
            "LIBRECHAT_JWT_ALGORITHM": os.environ.get("LIBRECHAT_JWT_ALGORITHM"),
            "ALLOW_LEGACY_IDENTITY_HEADERS": os.environ.get("ALLOW_LEGACY_IDENTITY_HEADERS"),
            "GOVERNANCE_CONFIG_PATH": os.environ.get("GOVERNANCE_CONFIG_PATH"),
        }
        os.environ["LIBRECHAT_JWT_SECRET"] = TEST_JWT_SECRET
        os.environ["LIBRECHAT_JWT_ALGORITHM"] = TEST_JWT_ALG
        os.environ["ALLOW_LEGACY_IDENTITY_HEADERS"] = "false" if jwt is not None else "true"
        os.environ["GOVERNANCE_CONFIG_PATH"] = str(self.gov_cfg_path)

        self.engine = NextcloudRAGEngine(
            ollama_base_url="http://127.0.0.1:11434",
            embed_model="nomic-embed-text",
            chroma_persist_dir=str(self.tmp_path / "chroma_db"),
            state_db_path=str(self.tmp_path / "sync_state.sqlite3"),
            collection_name="test_sprint4_rag_archive",
        )
        # Deterministic embedding vector so no live Ollama call is needed in unit tests
        self.engine.embed_text = lambda text, timeout=30.0: [0.8, 0.4, 0.2, 0.1]  # type: ignore[method-assign]

        self._orig_engine = rag_app.rag_engine
        rag_app.rag_engine = self.engine
        self.client = TestClient(rag_app.app)

        # Seed 3 department-tagged docs + 1 legacy untagged chunk + 1 isolated style example
        self.engine.index_text_document(
            filename="sop_global_syarikat.pdf",
            text="Prosedur operasi piawai global syarikat mengenai semakan projek dan keselamatan.",
            department_id="GLOBAL",
            is_global=True,
            doc_type="sop",
        )
        self.engine.index_text_document(
            filename="spesifikasi_basa_rahsia.pdf",
            text="Spesifikasi keperluan bisnes BA_SA untuk modul integrasi projek kewangan.",
            department_id="BA_SA",
            is_global=False,
            doc_type="project_archive",
        )
        self.engine.index_text_document(
            filename="senarai_semak_audit_qa.pdf",
            text="Senarai semak audit kualiti QA dan rekod kecacatan ujian UAT projek.",
            department_id="QA",
            is_global=False,
            doc_type="sop",
        )
        # Insert a legacy chunk lacking department_id/is_global and verify backfill tags it GLOBAL
        self.engine._collection.upsert(
            ids=["legacy_minit_2025.pdf::chunk_0000"],
            embeddings=[[0.8, 0.4, 0.2, 0.1]],
            documents=["Minit mesyuarat lama tahun 2025 mengenai semakan projek."],
            metadatas=[{"source_file": "legacy_minit_2025.pdf", "filename": "legacy_minit_2025.pdf", "chunk_index": 0}],
        )
        backfilled = self.engine.backfill_legacy_department_metadata()
        self.assertGreaterEqual(backfilled, 1)

        # Seed isolated style memory collection
        style_res = self.engine.learn_style_example(
            document_id="style_only_doc",
            topic_summary="Gaya Penulisan Minit Mesyuarat Rasmi",
            example_text="Jawatankuasa bersetuju menerima cadangan semakan projek dengan pindaan.",
        )
        self.assertTrue(style_res["stored"])

    def tearDown(self):
        import app as rag_app

        rag_app.rag_engine = self._orig_engine
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self._tmp.cleanup()

    def test_1_department_scoping_basa_qa_dev_admin_and_style_isolation(self):
        basa_hdrs = _make_auth_headers("staff.basa@2enapps.com", role="staff", department_code="BA_SA")
        qa_hdrs = _make_auth_headers("staff.qa@2enapps.com", role="staff", department_code="QA")
        dev_hdrs = _make_auth_headers("staff.dev@2enapps.com", role="staff", department_code="DEV")
        admin_hdrs = _make_auth_headers("admin@2enapps.com", role="admin")

        # BA_SA Staff sees BA_SA + GLOBAL (+ legacy backfilled GLOBAL), 0 QA hits
        r_basa = self.client.post(
            "/api/v1/rag/search",
            headers=basa_hdrs,
            json={"query": "semakan projek", "top_k": 10},
        )
        self.assertEqual(r_basa.status_code, 200, r_basa.text)
        b_body = r_basa.json()
        self.assertEqual(b_body["scope_applied"], "BA_SA + GLOBAL")
        b_files = {s["filename"] for s in b_body["sources"]}
        self.assertIn("spesifikasi_basa_rahsia.pdf", b_files)
        self.assertIn("sop_global_syarikat.pdf", b_files)
        self.assertIn("legacy_minit_2025.pdf", b_files)
        self.assertNotIn("senarai_semak_audit_qa.pdf", b_files)
        self.assertNotIn("style_only_doc", b_files)

        # QA Staff sees QA + GLOBAL, 0 BA_SA hits
        r_qa = self.client.post(
            "/api/v1/rag/search",
            headers=qa_hdrs,
            json={"query": "semakan projek", "top_k": 10},
        )
        self.assertEqual(r_qa.status_code, 200)
        q_files = {s["filename"] for s in r_qa.json()["sources"]}
        self.assertIn("senarai_semak_audit_qa.pdf", q_files)
        self.assertIn("sop_global_syarikat.pdf", q_files)
        self.assertNotIn("spesifikasi_basa_rahsia.pdf", q_files)

        # DEV Staff sees GLOBAL only, and gets 403 when attempting department_filter="BA_SA"
        r_dev = self.client.post(
            "/api/v1/rag/search",
            headers=dev_hdrs,
            json={"query": "semakan projek", "top_k": 10},
        )
        self.assertEqual(r_dev.status_code, 200)
        d_files = {s["filename"] for s in r_dev.json()["sources"]}
        self.assertIn("sop_global_syarikat.pdf", d_files)
        self.assertNotIn("spesifikasi_basa_rahsia.pdf", d_files)
        self.assertNotIn("senarai_semak_audit_qa.pdf", d_files)

        r_spoof = self.client.post(
            "/api/v1/rag/search",
            headers=dev_hdrs,
            json={"query": "semakan projek", "department_filter": "BA_SA"},
        )
        self.assertEqual(r_spoof.status_code, 403)

        # Admin sees all 3 departments and can filter cleanly by QA
        r_adm_all = self.client.post(
            "/api/v1/rag/search",
            headers=admin_hdrs,
            json={"query": "semakan projek", "top_k": 10},
        )
        self.assertEqual(r_adm_all.status_code, 200)
        self.assertEqual(r_adm_all.json()["scope_applied"], "ALL")
        adm_files = {s["filename"] for s in r_adm_all.json()["sources"]}
        self.assertTrue(
            {"sop_global_syarikat.pdf", "spesifikasi_basa_rahsia.pdf", "senarai_semak_audit_qa.pdf"}.issubset(adm_files)
        )

        r_adm_qa = self.client.post(
            "/api/v1/rag/search",
            headers=admin_hdrs,
            json={"query": "semakan projek", "top_k": 10, "department_filter": "QA"},
        )
        self.assertEqual(r_adm_qa.status_code, 200)
        self.assertEqual(r_adm_qa.json()["scope_applied"], "QA")
        self.assertEqual({s["filename"] for s in r_adm_qa.json()["sources"]}, {"senarai_semak_audit_qa.pdf"})

    def test_2_department_archive_ingest_rbac_and_use_case_enforcement(self):
        hod_qa = _make_auth_headers("hod.qa@2enapps.com", role="hod", department_code="QA")
        staff_qa = _make_auth_headers("staff.qa@2enapps.com", role="staff", department_code="QA")
        admin_hdrs = _make_auth_headers("admin@2enapps.com", role="admin")

        sample_md = b"# Panduan UAT QA\nSemua modul kritikal mesti lulus ujian regresi sebelum serahan."

        # HOD QA can ingest into QA -> 200
        r_ok = self.client.post(
            "/api/v1/rag/ingest",
            headers=hod_qa,
            files={"file": ("panduan_uat_qa.md", sample_md, "text/markdown")},
            data={"department_id": "QA", "doc_type": "sop"},
        )
        self.assertEqual(r_ok.status_code, 200, r_ok.text)
        self.assertEqual(r_ok.json()["department_id"], "QA")
        self.assertGreaterEqual(r_ok.json()["chunks_indexed"], 1)

        # HOD QA attempting BA_SA or GLOBAL -> 403
        for target in ("BA_SA", "GLOBAL"):
            r_forb = self.client.post(
                "/api/v1/rag/ingest",
                headers=hod_qa,
                files={"file": ("forb.txt", sample_md, "text/plain")},
                data={"department_id": target},
            )
            self.assertEqual(r_forb.status_code, 403)

        # Staff attempting ingest -> 403
        self.assertEqual(
            self.client.post(
                "/api/v1/rag/ingest",
                headers=staff_qa,
                files={"file": ("staff_try.txt", sample_md, "text/plain")},
                data={"department_id": "QA"},
            ).status_code,
            403,
        )

        # Unknown department code -> 422
        self.assertEqual(
            self.client.post(
                "/api/v1/rag/ingest",
                headers=admin_hdrs,
                files={"file": ("bad_dept.txt", sample_md, "text/plain")},
                data={"department_id": "UNKNOWN_DEPT"},
            ).status_code,
            422,
        )

        # Disable rag_plus for QA -> QA Staff gets 403, Admin still gets 200
        self.gov_cfg_path.write_text(
            json.dumps({"department_use_cases": {"GLOBAL": {"rag_plus": True}, "QA": {"rag_plus": False}}}),
            encoding="utf-8",
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/rag/search",
                headers=staff_qa,
                json={"query": "semakan projek"},
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/v1/rag/search",
                headers=admin_hdrs,
                json={"query": "semakan projek"},
            ).status_code,
            200,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
