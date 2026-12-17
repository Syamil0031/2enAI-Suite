"""
Unit & End-to-End Tests for Phase 4:
  - Task 4: Draw.io Diagram Builder (Use Case, Flowchart, Pipeline) + PNG Renderer + Security
  - Task 5: Thesis-Format Word (.docx) Exporter + Hybrid PDF Conversion
"""

import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from docx import Document
from fastapi.testclient import TestClient

AI_SERVICE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ai-service")
if AI_SERVICE_DIR not in sys.path:
    sys.path.insert(0, AI_SERVICE_DIR)

import main as ai_main
from drawio_engine import (
    FlowchartDiagramSpec,
    PipelineDiagramSpec,
    UseCaseDiagramSpec,
    build_flowchart_drawio,
    build_pipeline_drawio,
    build_usecase_drawio,
)
from thesis_docx_exporter import ThesisDocumentRequest, ThesisSectionSpec, export_thesis_docx


class TestDrawioAndThesisExporter(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.diagrams_dir = os.path.join(self.tmp_dir.name, "diagrams")
        self.docs_dir = os.path.join(self.tmp_dir.name, "docs")
        self.pdfs_dir = os.path.join(self.tmp_dir.name, "pdfs")

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _assert_valid_drawio_and_png(self, res: dict, expected_labels: list[str]):
        drawio_path = res["drawio_path"]
        png_path = res["png_path"]
        self.assertTrue(os.path.isfile(drawio_path))
        self.assertTrue(os.path.isfile(png_path))

        # Validate XML structure
        xml_text = Path(drawio_path).read_text(encoding="utf-8")
        root = ET.fromstring(xml_text)
        self.assertEqual(root.tag, "mxfile")
        self.assertIsNotNone(root.find("diagram"))
        self.assertIsNotNone(root.find(".//mxGraphModel"))
        for lbl in expected_labels:
            self.assertIn(lbl, xml_text)

        # Validate PNG magic bytes & non-empty
        png_bytes = Path(png_path).read_bytes()
        self.assertTrue(png_bytes.startswith(b"\x89PNG"))
        self.assertGreater(len(png_bytes), 500)

    def test_generate_all_three_diagrams_and_export_thesis_docx(self):
        """End-to-end: generate Use Case, Flowchart, Pipeline diagrams -> embed in Thesis Word .docx + Hybrid PDF."""
        # 1. Use Case Diagram
        uc_res = build_usecase_drawio(
            UseCaseDiagramSpec(
                title="Rajah Kes Penggunaan Sistem Minit Mesyuarat AI",
                system_name="2enAI-Suite",
                actors=["Urus Setia", "Pengerusi"],
                use_cases=[
                    {"id": "uc1", "name": "Muat Naik Audio Mesyuarat", "actors": ["Urus Setia"]},
                    {"id": "uc2", "name": "Jana Minit Mesyuarat", "actors": ["Urus Setia"], "includes": ["uc1"]},
                    {"id": "uc3", "name": "Semak dan Sahkan Minit", "actors": ["Pengerusi"]},
                ],
            ),
            output_dir=self.diagrams_dir,
        )
        self._assert_valid_drawio_and_png(uc_res, ["2enAI-Suite", "Urus Setia", "Jana Minit Mesyuarat"])

        # 2. Flowchart Diagram
        fc_res = build_flowchart_drawio(
            FlowchartDiagramSpec(
                title="Carta Alir Pemprosesan Transkrip",
                nodes=[
                    {"id": "s1", "label": "Mula", "type": "start"},
                    {"id": "p1", "label": "Transkripsi Audio (ASR)", "type": "process"},
                    {"id": "d1", "label": "Kualiti Lulus?", "type": "decision"},
                    {"id": "p2", "label": "Jana Minit DBP", "type": "process"},
                    {"id": "e1", "label": "Tamat", "type": "end"},
                ],
                edges=[
                    {"source": "s1", "target": "p1"},
                    {"source": "p1", "target": "d1"},
                    {"source": "d1", "target": "p2", "label": "Ya"},
                    {"source": "p2", "target": "e1"},
                ],
            ),
            output_dir=self.diagrams_dir,
        )
        self._assert_valid_drawio_and_png(fc_res, ["Mula", "Transkripsi Audio (ASR)", "Kualiti Lulus?"])

        # 3. Pipeline Diagram
        pl_res = build_pipeline_drawio(
            PipelineDiagramSpec(
                title="Seni Bina Saluran Paip AI",
                stages=[
                    {"id": "st1", "name": "Ingest Audio", "component": "FastAPI", "description": "Terima fail .aac/.wav"},
                    {"id": "st2", "name": "ASR Engine", "component": "Whisper", "description": "Hasilkan VTT"},
                    {"id": "st3", "name": "LLM Minutes", "component": "Ollama", "description": "Ekstrak 5W1H & Tindakan"},
                    {"id": "st4", "name": "Export Engine", "component": "docxtpl + Word", "description": "Jana DOCX & PDF"},
                ],
            ),
            output_dir=self.diagrams_dir,
        )
        self._assert_valid_drawio_and_png(pl_res, ["Ingest Audio", "ASR Engine", "Export Engine"])

        # 4. Thesis-Format Word Export combining all 3 diagrams + descriptions + tables
        thesis_req = ThesisDocumentRequest(
            document_title="REKA BENTUK DAN SENI BINA SISTEM",
            chapter_number=3,
            language="ms",
            introduction="Bab ini membentangkan reka bentuk sistem 2enAI-Suite secara menyeluruh.",
            sections=[
                ThesisSectionSpec(
                    heading="Reka Bentuk Kes Penggunaan",
                    description="Rajah berikut menunjukkan interaksi antara aktor utama dan fungsi teras sistem.",
                    diagram_png_path=uc_res["png_path"],
                    figure_title="Rajah Kes Penggunaan Sistem 2enAI-Suite",
                    table_title="Spesifikasi Kes Penggunaan Utama",
                    table_headers=["ID", "Kes Penggunaan", "Aktor"],
                    table_rows=[
                        ["UC-01", "Muat Naik Audio Mesyuarat", "Urus Setia"],
                        ["UC-02", "Jana Minit Mesyuarat", "Urus Setia"],
                    ],
                ),
                ThesisSectionSpec(
                    heading="Carta Alir Proses",
                    description="Aliran kerja pemprosesan transkrip hingga penjanaan minit rasmi ditunjukkan di bawah.",
                    diagram_png_path=fc_res["png_path"],
                    figure_title="Carta Alir Pemprosesan Transkrip",
                    table_title="Jadual Logik Carta Alir",
                    table_headers=["Langkah", "Proses", "Output"],
                    table_rows=[
                        ["1", "Transkripsi Audio", "Fail WebVTT"],
                        ["2", "Jana Minit DBP", "JSON SVMeetingMinutes"],
                    ],
                ),
                ThesisSectionSpec(
                    heading="Seni Bina Saluran Paip",
                    description="Saluran paip memisahkan pemprosesan audio dan penjanaan dokumen bagi mematuhi had 4GB VRAM.",
                    diagram_png_path=pl_res["png_path"],
                    figure_title="Seni Bina Saluran Paip 2enAI-Suite",
                    table_title="Komponen Saluran Paip",
                    table_headers=["Peringkat", "Komponen", "Peranan"],
                    table_rows=[
                        ["1", "FastAPI", "Ingest fail mesyuarat"],
                        ["2", "docxtpl + Word COM", "Eksport DOCX & PDF"],
                    ],
                ),
            ],
            convert_to_pdf=True,
        )

        export_res = export_thesis_docx(thesis_req, docs_dir=self.docs_dir, pdfs_dir=self.pdfs_dir)
        self.assertTrue(export_res["success"])
        self.assertEqual(export_res["figures_count"], 3)
        self.assertEqual(export_res["tables_count"], 3)
        self.assertTrue(os.path.isfile(export_res["docx_path"]))

        # Verify python-docx formatting, margins, images, captions, and tables
        doc = Document(export_res["docx_path"])
        sec0 = doc.sections[0]
        self.assertAlmostEqual(sec0.left_margin.cm, 4.0, delta=0.1)
        self.assertAlmostEqual(sec0.top_margin.cm, 2.5, delta=0.1)
        self.assertAlmostEqual(sec0.right_margin.cm, 2.5, delta=0.1)
        self.assertAlmostEqual(sec0.bottom_margin.cm, 2.5, delta=0.1)
        self.assertGreaterEqual(len(doc.inline_shapes), 3)

        all_para_text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("BAB 3", all_para_text)
        self.assertIn("Rajah 3.1:", all_para_text)
        self.assertIn("Rajah 3.2:", all_para_text)
        self.assertIn("Rajah 3.3:", all_para_text)
        self.assertIn("Jadual 3.1:", all_para_text)
        self.assertIn("Jadual 3.2:", all_para_text)
        self.assertIn("Jadual 3.3:", all_para_text)
        self.assertEqual(len(doc.tables), 3)

        # Verify Hybrid PDF conversion
        print(f"\n[Thesis Export] renderer={uc_res['renderer_backend']}, pdf_backend={export_res['pdf_backend']}")
        if export_res["pdf_path"]:
            self.assertTrue(os.path.isfile(export_res["pdf_path"]))
            self.assertGreater(os.path.getsize(export_res["pdf_path"]), 500)

    def test_diagram_download_path_traversal_blocked_403(self):
        """Verify GET /api/v1/diagrams/{filename} blocks path traversal and disallowed extensions with HTTP 403."""
        client = TestClient(ai_main.app)
        resp_bad_ext = client.get("/api/v1/diagrams/secret.env")
        self.assertEqual(resp_bad_ext.status_code, 403)

        resp_trav = client.get("/api/v1/diagrams/..%5Cmain.py")
        self.assertEqual(resp_trav.status_code, 403)

    def test_qwen3_simplified_payload_auto_assembles_diagrams_and_tables(self):
        """
        Regression test for qwen3:4b simplified payload:
        After generating 3 diagrams, calling export_thesis_docx with simplified
        sections=[{'title': '...', 'content': '...'}] (no png_path or table_rows)
        must auto-assemble all 3 PNGs, Rajah captions, Jadual captions, and data tables + PDF.
        """
        build_usecase_drawio(
            UseCaseDiagramSpec(
                title="Kes Penggunaan Pengurusan Aset",
                system_name="Sistem Aset",
                actors=["Pegawai Aset", "Pengurus"],
                use_cases=[
                    {"id": "UC-1", "name": "Daftar Aset", "actors": ["Pegawai Aset"]},
                    {"id": "UC-2", "name": "Lulus Pelupusan", "actors": ["Pengurus"], "includes": ["UC-1"]},
                ],
            ),
            output_dir=self.diagrams_dir,
        )
        build_flowchart_drawio(
            FlowchartDiagramSpec(
                title="Carta Alir Pengesahan Aset",
                nodes=[
                    {"id": "S1", "label": "Mula", "type": "start"},
                    {"id": "P1", "label": "Semak Borang", "type": "process"},
                    {"id": "E1", "label": "Tamat", "type": "end"},
                ],
                edges=[
                    {"source": "S1", "target": "P1"},
                    {"source": "P1", "target": "E1"},
                ],
            ),
            output_dir=self.diagrams_dir,
        )
        build_pipeline_drawio(
            PipelineDiagramSpec(
                title="Saluran Paip Analitik Aset",
                stages=[
                    {"id": "ST1", "name": "Ingest", "component": "API", "inputs": ["CSV"], "outputs": ["JSON"]},
                    {"id": "ST2", "name": "Laporan", "component": "Exporter", "inputs": ["JSON"], "outputs": ["DOCX"]},
                ],
            ),
            output_dir=self.diagrams_dir,
        )

        # Simulate exact simplified qwen3:4b payload (no png_path, no table_rows, string chapter_number)
        simplified_payload = {
            "document_title": "Reka Bentuk Sistem Pengurusan Aset",
            "chapter_number": "3",
            "language": "ms",
            "introduction": "Bab ini menerangkan reka bentuk sistem.",
            "sections": [
                {"title": "Pengenalan Kes Penggunaan", "content": "Huraian ringkas daripada qwen3:4b."},
            ],
            "convert_to_pdf": True,
        }
        res = export_thesis_docx(
            simplified_payload,
            docs_dir=self.docs_dir,
            pdfs_dir=self.pdfs_dir,
            diagrams_dir=self.diagrams_dir,
        )
        self.assertTrue(res["success"])
        self.assertEqual(res["figures_count"], 3)
        self.assertEqual(res["tables_count"], 3)
        self.assertEqual(len(res["diagrams_included"]), 3)

        doc = Document(res["docx_path"])
        self.assertGreaterEqual(len(doc.inline_shapes), 3)
        all_text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("Rajah 3.1:", all_text)
        self.assertIn("Rajah 3.2:", all_text)
        self.assertIn("Rajah 3.3:", all_text)
        self.assertIn("Jadual 3.1:", all_text)
        self.assertIn("Jadual 3.2:", all_text)
        self.assertIn("Jadual 3.3:", all_text)
        self.assertEqual(len(doc.tables), 3)
        self.assertTrue(res["pdf_path"] and os.path.isfile(res["pdf_path"]))


if __name__ == "__main__":
    unittest.main()
