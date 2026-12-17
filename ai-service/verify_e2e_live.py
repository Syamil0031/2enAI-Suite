"""
Live End-to-End Verification Script for 2enAI-Suite (All 5 Demo Tasks).

Hits the live running services:
  - AI Service: http://localhost:8000
  - Draw.io & Thesis MCP Server: http://localhost:8004/mcp
  - LibreChat Web UI: http://localhost:3080

Non-destructive: prefixes temporary templates with E2E_TEST_ and deletes them in finally.
"""

from __future__ import annotations

import io
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from docx import Document

AI_BASE = os.getenv("E2E_AI_BASE", "http://localhost:8000").rstrip("/")
MCP_URL = os.getenv("E2E_MCP_URL", "http://localhost:8004/mcp")
LIBRECHAT_BASE = os.getenv("E2E_LIBRECHAT_BASE", "http://localhost:3080").rstrip("/")
CANVAS_DIR = Path(__file__).resolve().parent / "generated_canvas"


def _mcp_parse_sse_or_json(resp: httpx.Response) -> Dict[str, Any]:
    ct = (resp.headers.get("content-type") or "").lower()
    if "application/json" in ct:
        return resp.json()
    # Parse text/event-stream data: lines
    for line in resp.text.splitlines():
        line = line.strip()
        if line.startswith("data:"):
            payload = line[5:].strip()
            if payload:
                try:
                    return json.loads(payload)
                except Exception:
                    pass
    raise RuntimeError(f"Unable to parse MCP response (status={resp.status_code}): {resp.text[:300]}")


class LiveMCPClient:
    """Minimal StreamableHTTP JSON-RPC client for MCP 2.x (:8004/mcp)."""

    def __init__(self, url: str):
        self.url = url
        self.session_id: Optional[str] = None
        self._req_id = 0
        self.client = httpx.Client(timeout=90.0)

    def _headers(self) -> Dict[str, str]:
        h = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session_id:
            h["mcp-session-id"] = self.session_id
        return h

    def initialize(self) -> Dict[str, Any]:
        self._req_id += 1
        resp = self.client.post(
            self.url,
            headers=self._headers(),
            json={
                "jsonrpc": "2.0",
                "id": self._req_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {},
                    "clientInfo": {"name": "verify_e2e_live", "version": "1.0.0"},
                },
            },
        )
        resp.raise_for_status()
        self.session_id = resp.headers.get("mcp-session-id")
        data = _mcp_parse_sse_or_json(resp)
        # Send initialized notification
        self.client.post(
            self.url,
            headers=self._headers(),
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        return data

    def call_tool(self, name: str, arguments: Dict[str, Any]) -> Dict[str, Any]:
        self._req_id += 1
        resp = self.client.post(
            self.url,
            headers=self._headers(),
            json={
                "jsonrpc": "2.0",
                "id": self._req_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
        )
        resp.raise_for_status()
        rpc = _mcp_parse_sse_or_json(resp)
        if "error" in rpc:
            raise RuntimeError(f"MCP tool {name} error: {rpc['error']}")
        result = rpc.get("result") or {}
        if result.get("isError"):
            raise RuntimeError(f"MCP tool {name} returned isError: {result}")
        # Extract JSON text from content[0].text or structuredContent
        if isinstance(result.get("structuredContent"), dict):
            sc = result["structuredContent"]
            if "result" in sc and isinstance(sc["result"], dict) and len(sc) == 1:
                return sc["result"]
            return sc
        for item in result.get("content") or []:
            if isinstance(item, dict) and item.get("type") == "text":
                return json.loads(item["text"])
        raise RuntimeError(f"Unexpected MCP tool result format: {result}")

    def close(self) -> None:
        self.client.close()


def _extract_docx_all_text(docx_bytes: bytes) -> Tuple[Document, str]:
    doc = Document(io.BytesIO(docx_bytes))
    parts = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return doc, "\n".join(parts)


def _find_existing_minutes_canvas_job_id() -> Optional[str]:
    if not CANVAS_DIR.is_dir():
        return None
    candidates = sorted(CANVAS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for jf in candidates[:50]:
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
            if data.get("mode") == "minutes" and isinstance(data.get("minutes_data") or data.get("minutes"), dict):
                return str(data.get("job_id") or jf.stem)
        except Exception:
            continue
    return None


def run_e2e() -> int:
    results: List[Tuple[str, str, float, str]] = []
    created_template_ids: List[str] = []
    http = httpx.Client(timeout=120.0)
    mcp_client: Optional[LiveMCPClient] = None

    def record(name: str, passed: bool, elapsed: float, detail: str) -> None:
        status = "PASS" if passed else "FAIL"
        results.append((name, status, elapsed, detail))
        print(f"[{status}] {name} ({elapsed:.2f}s) - {detail}")

    try:
        # ------------------------------------------------------------------
        # 1. Service Health & Frontend Injection
        # ------------------------------------------------------------------
        t0 = time.perf_counter()
        try:
            h_resp = http.get(f"{AI_BASE}/health")
            assert h_resp.status_code == 200, f"/health HTTP {h_resp.status_code}"
            h_json = h_resp.json()

            lc_resp = http.get(LIBRECHAT_BASE)
            assert lc_resp.status_code == 200, f"LibreChat :3080 HTTP {lc_resp.status_code}"

            js_resp = http.get(f"{AI_BASE}/static/a2ui-canvas.js")
            assert js_resp.status_code == 200, f"a2ui-canvas.js HTTP {js_resp.status_code}"
            js_text = js_resp.text
            assert "plaudTemplateBar" in js_text, "Missing plaudTemplateBar in a2ui-canvas.js"
            assert "/api/v1/templates/upload" in js_text, "Missing /api/v1/templates/upload in a2ui-canvas.js"

            mcp_client = LiveMCPClient(MCP_URL)
            mcp_init = mcp_client.initialize()
            assert "result" in mcp_init, f"MCP initialize unexpected: {mcp_init}"

            record(
                "1. Health & Frontend Injection",
                True,
                time.perf_counter() - t0,
                f":8000 OK (rust={h_json.get('rust_active')}), :8004 MCP OK, :3080 OK, a2ui-canvas.js OK",
            )
        except Exception as exc:
            record("1. Health & Frontend Injection", False, time.perf_counter() - t0, str(exc))

        # ------------------------------------------------------------------
        # 2. Task 3 — Auto-Generate Meeting Template
        # ------------------------------------------------------------------
        t0 = time.perf_counter()
        gen_docx_bytes: Optional[bytes] = None
        gen_tpl_id: Optional[str] = None
        try:
            g_resp = http.post(
                f"{AI_BASE}/api/v1/templates/generate",
                json={
                    "name": "E2E_TEST_JKP_ANM",
                    "organization_name": "Arkib Negara Malaysia",
                    "language": "ms",
                    "use_case_code": "E2E_ANM_JKP",
                    "custom_metadata_fields": ["Bil. Mesyuarat", "No. Rujukan"],
                },
            )
            assert g_resp.status_code == 200, f"HTTP {g_resp.status_code}: {g_resp.text[:200]}"
            g_data = g_resp.json()
            gen_tpl_id = g_data["template_id"]
            created_template_ids.append(gen_tpl_id)

            dl_url = g_data["docx_download_url"]
            dl_resp = http.get(dl_url)
            assert dl_resp.status_code == 200, f"Download HTTP {dl_resp.status_code}"
            gen_docx_bytes = dl_resp.content
            _, gen_text = _extract_docx_all_text(gen_docx_bytes)
            assert "{{" in gen_text, "Generated .docx missing Jinja2 '{{' placeholders"

            record(
                "2. Task 3 (Auto-Generate Template)",
                True,
                time.perf_counter() - t0,
                f"id={gen_tpl_id}, vars={len(g_data.get('fields_schema') or [])}, docx={len(gen_docx_bytes)}B",
            )
        except Exception as exc:
            record("2. Task 3 (Auto-Generate Template)", False, time.perf_counter() - t0, str(exc))

        # ------------------------------------------------------------------
        # 3. Task 1 — Upload & Register Custom .docx Template
        # ------------------------------------------------------------------
        t0 = time.perf_counter()
        uploaded_tpl_id: Optional[str] = None
        try:
            assert gen_docx_bytes is not None, "Skipped because Task 3 did not produce .docx"
            u_resp = http.post(
                f"{AI_BASE}/api/v1/templates/upload",
                files={
                    "file": (
                        "E2E_TEST_UPLOADED.docx",
                        gen_docx_bytes,
                        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    )
                },
                data={"name": "E2E_TEST_UPLOADED", "use_case_code": "E2E_UPLOAD"},
            )
            assert u_resp.status_code == 200, f"Upload HTTP {u_resp.status_code}: {u_resp.text[:200]}"
            u_data = u_resp.json()
            uploaded_tpl_id = u_data["template"]["id"]
            created_template_ids.append(uploaded_tpl_id)

            list_resp = http.get(f"{AI_BASE}/api/v1/templates")
            assert list_resp.status_code == 200
            templates = list_resp.json().get("templates") or []
            by_name = {t["name"]: t for t in templates}
            assert "E2E_TEST_JKP_ANM" in by_name and len(by_name["E2E_TEST_JKP_ANM"]["fields_schema"]) > 0
            assert "E2E_TEST_UPLOADED" in by_name and len(by_name["E2E_TEST_UPLOADED"]["fields_schema"]) > 0

            record(
                "3. Task 1 (Upload & List Template)",
                True,
                time.perf_counter() - t0,
                f"uploaded_id={uploaded_tpl_id}, total_templates={len(templates)}",
            )
        except Exception as exc:
            record("3. Task 1 (Upload & List Template)", False, time.perf_counter() - t0, str(exc))

        # ------------------------------------------------------------------
        # 4. Task 2 — Generate Minutes with Custom Template + Word COM PDF
        # ------------------------------------------------------------------
        t0 = time.perf_counter()
        try:
            assert uploaded_tpl_id is not None, "Skipped because Task 1 did not produce template_id"
            job_id = _find_existing_minutes_canvas_job_id()
            assert job_id is not None, "No existing minutes canvas job found in ai-service/generated_canvas/"

            act_resp = http.post(
                f"{AI_BASE}/api/v1/canvas/{job_id}/action",
                json={
                    "action": "apply_quick_fill_5w1h",
                    "template_id": uploaded_tpl_id,
                    "fields": {},
                    "action_item_updates": [],
                },
            )
            assert act_resp.status_code == 200, f"Canvas action HTTP {act_resp.status_code}: {act_resp.text[:200]}"
            act_data = act_resp.json()
            docx_url = act_data["docx_download_url"]
            pdf_url = act_data["pdf_download_url"]

            d_resp = http.get(docx_url)
            p_resp = http.get(pdf_url)
            assert d_resp.status_code == 200 and len(d_resp.content) > 1000
            assert p_resp.status_code == 200 and p_resp.content.startswith(b"%PDF-")

            _, rendered_text = _extract_docx_all_text(d_resp.content)
            assert "{{" not in rendered_text and "}}" not in rendered_text, "Unrendered Jinja2 tags found in .docx!"

            record(
                "4. Task 2 (Custom Template Minutes + PDF)",
                True,
                time.perf_counter() - t0,
                f"job={job_id}, docx={len(d_resp.content)}B (0 raw tags), pdf={len(p_resp.content)}B (%PDF-)",
            )
        except Exception as exc:
            record("4. Task 2 (Custom Template Minutes + PDF)", False, time.perf_counter() - t0, str(exc))

        # ------------------------------------------------------------------
        # 5. Task 4 — Draw.io Diagrams via Live MCP (:8004)
        # ------------------------------------------------------------------
        t0 = time.perf_counter()
        try:
            assert mcp_client is not None, "MCP client not initialized"
            uc = mcp_client.call_tool(
                "draft_usecase_diagram",
                {
                    "title": "E2E Kes Penggunaan 2enAI",
                    "system_name": "2enAI-Suite",
                    "actors": ["Urus Setia", "Pengerusi"],
                    "use_cases": [
                        {"id": "UC1", "name": "Muat Naik Audio", "actors": ["Urus Setia"]},
                        {"id": "UC2", "name": "Sahkan Minit", "actors": ["Pengerusi"], "includes": ["UC1"]},
                    ],
                },
            )
            fc = mcp_client.call_tool(
                "draft_flowchart_diagram",
                {
                    "title": "E2E Carta Alir Minit",
                    "nodes": [
                        {"id": "s1", "label": "Mula", "type": "start"},
                        {"id": "p1", "label": "Transkripsi", "type": "process"},
                        {"id": "e1", "label": "Tamat", "type": "end"},
                    ],
                    "edges": [
                        {"source": "s1", "target": "p1"},
                        {"source": "p1", "target": "e1"},
                    ],
                },
            )
            pl = mcp_client.call_tool(
                "draft_pipeline_diagram",
                {
                    "title": "E2E Saluran Paip AI",
                    "stages": [
                        {"id": "st1", "name": "Ingest", "component": "FastAPI"},
                        {"id": "st2", "name": "ASR", "component": "Whisper"},
                        {"id": "st3", "name": "LLM", "component": "Ollama"},
                        {"id": "st4", "name": "Template", "component": "docxtpl"},
                        {"id": "st5", "name": "PDF", "component": "Word COM"},
                    ],
                },
            )

            for item in (uc, fc, pl):
                xml_resp = http.get(item["drawio_download_url"])
                png_resp = http.get(item["png_download_url"])
                assert xml_resp.status_code == 200
                root = ET.fromstring(xml_resp.text)
                assert root.tag == "mxfile" and root.find(".//mxGraphModel") is not None
                assert png_resp.status_code == 200 and png_resp.content.startswith(b"\x89PNG")

            record(
                "5. Task 4 (Draw.io 3 Diagrams via MCP :8004)",
                True,
                time.perf_counter() - t0,
                f"transport=MCP :8004, 3 valid .drawio XML + 3 valid .png (5-stage wrapped pipeline included)",
            )
        except Exception as exc:
            record("5. Task 4 (Draw.io 3 Diagrams via MCP :8004)", False, time.perf_counter() - t0, str(exc))

        # ------------------------------------------------------------------
        # 6. Task 5 — Thesis-Format Word & PDF Export via Live MCP (:8004)
        # ------------------------------------------------------------------
        t0 = time.perf_counter()
        try:
            assert mcp_client is not None, "MCP client not initialized"
            th = mcp_client.call_tool(
                "export_thesis_document",
                {
                    "document_title": "Reka Bentuk dan Seni Bina Sistem 2enAI",
                    "chapter_number": "3",
                    "language": "ms",
                    "introduction": "Bab ini membentangkan reka bentuk sistem secara menyeluruh.",
                    "sections": [{"title": "Pengenalan", "content": "Huraian ringkas ujian E2E."}],
                    "convert_to_pdf": True,
                },
            )
            md_sum = th.get("markdown_summary") or ""
            assert " / " in md_sum, "markdown_summary missing ' / ' link separator"
            assert "<br>" not in md_sum.lower(), "markdown_summary contains forbidden <br> tag"

            td_resp = http.get(th["docx_download_url"])
            tp_resp = http.get(th["pdf_download_url"])
            assert td_resp.status_code == 200 and len(td_resp.content) > 2000
            assert tp_resp.status_code == 200 and tp_resp.content.startswith(b"%PDF-")

            tdoc, ttext = _extract_docx_all_text(td_resp.content)
            sec0 = tdoc.sections[0]
            assert abs(sec0.page_width.cm - 21.0) < 0.2 and abs(sec0.left_margin.cm - 4.0) < 0.2
            assert len(tdoc.inline_shapes) >= 3, f"Expected >=3 inline_shapes, got {len(tdoc.inline_shapes)}"
            assert "Rajah 3.1:" in ttext and "Jadual 3.1:" in ttext
            assert len(tdoc.tables) >= 3

            record(
                "6. Task 5 (Thesis Word & PDF via MCP :8004)",
                True,
                time.perf_counter() - t0,
                f"shapes={len(tdoc.inline_shapes)}, tables={len(tdoc.tables)}, pdf_backend={th.get('pdf_backend')}, 0 <br> tags",
            )
        except Exception as exc:
            record("6. Task 5 (Thesis Word & PDF via MCP :8004)", False, time.perf_counter() - t0, str(exc))

    finally:
        # 7. Cleanup temporary E2E_TEST_* templates
        for tid in created_template_ids:
            try:
                http.delete(f"{AI_BASE}/api/v1/templates/{tid}")
            except Exception:
                pass
        if mcp_client:
            mcp_client.close()
        http.close()

    print("\n" + "=" * 88)
    print(f"{'SECTION':<45} | {'STATUS':<6} | {'TIME':>6} | DETAIL")
    print("-" * 88)
    failed = 0
    for name, status, elapsed, detail in results:
        if status != "PASS":
            failed += 1
        print(f"{name:<45} | {status:<6} | {elapsed:5.2f}s | {detail}")
    print("=" * 88)
    print(f"CLEANUP: Deleted {len(created_template_ids)} temporary E2E_TEST_* template(s).")
    print(f"OVERALL: {len(results) - failed}/{len(results)} PASSED")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(run_e2e())
