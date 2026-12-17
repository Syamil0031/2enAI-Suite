"""
Phase 2 Automated Verification Suite for KRISA MCP Microservice (:8003) & Dual-Engine Agent 3.
"""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

import pytest
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Pt

KRISA_DIR = Path(__file__).resolve().parent.parent
AI_SERVICE_DIR = KRISA_DIR.parent / "ai-service"

if str(KRISA_DIR) not in sys.path:
    sys.path.insert(0, str(KRISA_DIR))

import server as krisa_server
from linter import lint_krisa_document
from template_store import KrisaTemplateStore


@pytest.fixture(autouse=True)
def _default_skip_pdf_in_unit_tests(monkeypatch: pytest.MonkeyPatch):
    """Skip slow Word COM PDF conversion in unit tests unless explicitly enabled."""
    monkeypatch.setenv("KRISA_SKIP_PDF_EXPORT", "1")


@pytest.fixture()
def isolated_store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> KrisaTemplateStore:
    """Provide an isolated KrisaTemplateStore for each test."""
    test_store = KrisaTemplateStore(
        templates_dir=tmp_path / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", test_store)
    # Point RSI to unreachable local port by default so tests are deterministic & offline-safe
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")
    monkeypatch.setenv("PUBLIC_KRISA_BASE_URL", "http://localhost:8003")
    monkeypatch.setenv("KRISA_SKIP_PDF_EXPORT", "1")
    return test_store


# ---------------------------------------------------------------------------
# 1. Full 8-Tool Lifecycle + Exact 8 Tools Check
# ---------------------------------------------------------------------------


def test_full_8_tool_lifecycle_and_export(isolated_store: KrisaTemplateStore):
    assert len(krisa_server.KRISA_TOOL_FUNCTIONS) == 8

    # 1. list_krisa_templates
    tpl_res = krisa_server.list_krisa_templates()
    codes = {t["template_code"] for t in tpl_res["templates"]}
    assert {"BRS", "SRS", "SDS", "UAT_FAT", "KERTAS_KERJA"}.issubset(codes)

    # 2. init_krisa_doc
    init_res = krisa_server.init_krisa_doc(
        template_code="BRS",
        doc_title="Spesifikasi Keperluan Bisnes Sistem Perolehan",
        project_name="MyPerolehan 2.0",
        version="1.0",
    )
    doc_id = init_res["doc_id"]
    assert doc_id.startswith("krisa_brs_")

    # 3. add_heading (valid hierarchy: 1 -> 2 -> 3, no manual numbering)
    krisa_server.add_heading(doc_id, 1, "Pengenalan")
    krisa_server.add_heading(doc_id, 2, "Skop Projek")
    krisa_server.add_heading(doc_id, 3, "Objektif Utama")

    # 4. add_paragraph (body, bullet, note)
    krisa_server.add_paragraph(
        doc_id,
        "Dokumen ini menerangkan keperluan bisnes bagi pelaksanaan sistem perolehan kerajaan.",
        style_role="body",
    )
    krisa_server.add_paragraph(doc_id, "Meningkatkan ketelusan proses perolehan.", style_role="bullet")
    krisa_server.add_paragraph(doc_id, "Nota: Tertakluk kepada kelulusan jawatankuasa.", style_role="note")

    # 5. clone_and_fill_table
    tbl_res = krisa_server.clone_and_fill_table(
        doc_id,
        caption="Senarai Pemegang Taruh",
        headers=["Bil.", "Peranan", "Tanggungjawab"],
        rows=[
            ["1", "Pemilik Projek", "Meluluskan keperluan bisnes"],
            ["2", "Penganalisis Bisnes", "Menyediakan dokumen BRS"],
        ],
    )
    assert tbl_res["caption"] == "Jadual 1: Senarai Pemegang Taruh"
    assert tbl_res["columns"] == 3
    assert tbl_res["rows"] == 2

    # 6. clone_and_insert_figure
    fig_res = krisa_server.clone_and_insert_figure(
        doc_id,
        caption="Seni Bina Konteks Sistem",
        description="Rajah konteks aliran data antara pengguna dan sistem.",
    )
    assert fig_res["caption"] == "Rajah 1: Seni Bina Konteks Sistem"

    # 7. validate_krisa_doc
    val_res = krisa_server.validate_krisa_doc(doc_id)
    assert val_res["passed"] is True, f"Unexpected lint errors: {val_res['errors']}"
    assert val_res["errors"] == []

    # 8. export_krisa_doc
    exp_res = krisa_server.export_krisa_doc(doc_id, export_pdf=False)
    assert exp_res["exported"] is True
    assert exp_res["blocked"] is False
    assert exp_res["download_url"].startswith("http://localhost:8003/api/v1/krisa/files/")

    exported_path = isolated_store.resolve_export_file(exp_res["filename"])
    assert exported_path is not None and exported_path.is_file()

    # Re-lint exported .docx directly
    final_lint = lint_krisa_document(exported_path, rsi_service_url="http://127.0.0.1:19999")
    assert final_lint["passed"] is True


# ---------------------------------------------------------------------------
# 2. XML Cloning Verification (Borders, #1F4E79 Shading, Captions, Prototype Stripping)
# ---------------------------------------------------------------------------


def test_xml_cloning_preserves_borders_shading_and_strips_prototypes(isolated_store: KrisaTemplateStore):
    doc_id = krisa_server.init_krisa_doc("SRS", "Dokumen SRS Ujian XML")["doc_id"]
    krisa_server.add_heading(doc_id, 1, "Keperluan Fungsian")
    krisa_server.clone_and_fill_table(
        doc_id,
        caption="Matriks Keperluan",
        headers=["ID", "Keperluan", "Keutamaan", "Status"],
        rows=[["FR-01", "Log masuk pengguna", "Tinggi", "Aktif"]],
    )
    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True

    exported_path = isolated_store.resolve_export_file(exp["filename"])
    assert exported_path is not None
    doc = Document(str(exported_path))

    # Prototype Jadual 0 & Rajah 0 must be stripped
    all_texts = [p.text for p in doc.paragraphs]
    assert "Jadual 0: Contoh Jadual" not in all_texts
    assert "Rajah 0: Contoh Rajah" not in all_texts
    assert "Jadual 1: Matriks Keperluan" in all_texts

    # Only the 1 cloned table remains
    assert len(doc.tables) == 1
    tbl_el = doc.tables[0]._tbl
    assert tbl_el.find(f".//{qn('w:tblBorders')}") is not None

    # Header row preserves #1F4E79 shading and w:tblHeader
    hdr_tr = tbl_el.findall(qn("w:tr"))[0]
    assert hdr_tr.find(f".//{qn('w:tblHeader')}") is not None
    shd_fills = [el.get(qn("w:fill")) for el in hdr_tr.findall(f".//{qn('w:shd')}")]
    assert "1F4E79" in shd_fills
    assert len(hdr_tr.findall(qn("w:tc"))) == 4


# ---------------------------------------------------------------------------
# 3. Linter Rejection Tests (All 8 Rules Block export_krisa_doc)
# ---------------------------------------------------------------------------


def _new_valid_doc(isolated_store: KrisaTemplateStore) -> tuple[str, Path]:
    doc_id = krisa_server.init_krisa_doc("BRS", "Dokumen Ujian Linter")["doc_id"]
    krisa_server.add_heading(doc_id, 1, "Pengenalan")
    krisa_server.add_paragraph(doc_id, "Perenggan rasmi yang mematuhi KRISA.", style_role="body")
    session = isolated_store.get_session(doc_id)
    return doc_id, session.working_path


def test_linter_blocks_normal_style(isolated_store: KrisaTemplateStore):
    doc_id, path = _new_valid_doc(isolated_store)
    doc = Document(str(path))
    p = doc.add_paragraph("Teks menggunakan gaya Normal yang dilarang.")
    p.style = doc.styles["Normal"]
    doc.save(str(path))

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["blocked"] is True
    codes = {e["code"] for e in exp["lint_summary"]["errors"]}
    assert "FORBIDDEN_NORMAL_STYLE" in codes


def test_linter_blocks_direct_run_override(isolated_store: KrisaTemplateStore):
    doc_id, path = _new_valid_doc(isolated_store)
    doc = Document(str(path))
    p = doc.add_paragraph()
    p.style = doc.styles["KRISA_Body"]
    run = p.add_run("Teks dengan override saiz fon terus.")
    run.font.size = Pt(14)
    doc.save(str(path))

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["blocked"] is True
    codes = {e["code"] for e in exp["lint_summary"]["errors"]}
    assert "DIRECT_RUN_OVERRIDE" in codes


def test_linter_blocks_invalid_style_name(isolated_store: KrisaTemplateStore):
    doc_id, path = _new_valid_doc(isolated_store)
    doc = Document(str(path))
    custom_style = doc.styles.add_style("GayaTidakSah", WD_STYLE_TYPE.PARAGRAPH)
    p = doc.add_paragraph("Perenggan dengan gaya tidak diluluskan.")
    p.style = custom_style
    doc.save(str(path))

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["blocked"] is True
    codes = {e["code"] for e in exp["lint_summary"]["errors"]}
    assert "INVALID_STYLE_NAME" in codes


def test_linter_blocks_missing_caption(isolated_store: KrisaTemplateStore):
    doc_id, path = _new_valid_doc(isolated_store)
    doc = Document(str(path))
    tbl = doc.add_table(rows=1, cols=1)
    cell_p = tbl.rows[0].cells[0].paragraphs[0]
    cell_p.style = doc.styles["KRISA_TableText"]
    cell_p.text = "Jadual tanpa kapsyen"
    doc.save(str(path))

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["blocked"] is True
    codes = {e["code"] for e in exp["lint_summary"]["errors"]}
    assert "MISSING_CAPTION" in codes


def test_linter_blocks_skipped_heading_level(isolated_store: KrisaTemplateStore):
    doc_id, _path = _new_valid_doc(isolated_store)
    # Already has Heading 1; jump directly to Heading 3
    krisa_server.add_heading(doc_id, 3, "Subtajuk Melangkau")

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["blocked"] is True
    codes = {e["code"] for e in exp["lint_summary"]["errors"]}
    assert "SKIPPED_HEADING_LEVEL" in codes


def test_linter_blocks_manual_heading_numbering(isolated_store: KrisaTemplateStore):
    doc_id, _path = _new_valid_doc(isolated_store)
    krisa_server.add_heading(doc_id, 2, "1.1 Tajuk Dengan Nombor Manual")

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["blocked"] is True
    codes = {e["code"] for e in exp["lint_summary"]["errors"]}
    assert "MANUAL_HEADING_NUMBERING" in codes


def test_linter_blocks_unreplaced_placeholder(isolated_store: KrisaTemplateStore):
    doc_id, _path = _new_valid_doc(isolated_store)
    krisa_server.add_paragraph(doc_id, "Nama sistem ialah {{nama_sistem}}.", style_role="body")

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["blocked"] is True
    codes = {e["code"] for e in exp["lint_summary"]["errors"]}
    assert "UNREPLACED_PLACEHOLDER" in codes


def test_linter_blocks_indonesian_non_dbp_terminology(isolated_store: KrisaTemplateStore):
    doc_id, path = _new_valid_doc(isolated_store)
    # Inject raw unhealed Indonesian text directly into the .docx to verify strict linter blocking
    doc = Document(str(path))
    p = doc.add_paragraph("Dokumen resmi ini menerangkan kebijakan kantor dan anggaran tahunan.")
    p.style = doc.styles["KRISA_Body"]
    doc.save(str(path))

    exp = krisa_server.export_krisa_doc(doc_id, auto_fix=False)
    assert exp["blocked"] is True
    codes = {e["code"] for e in exp["lint_summary"]["errors"]}
    assert "NON_DBP_TERMINOLOGY" in codes


# ---------------------------------------------------------------------------
# 4. Fail-Open Test when RSI_SERVICE_URL is unreachable
# ---------------------------------------------------------------------------


def test_rsi_fail_open_when_offline(isolated_store: KrisaTemplateStore, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19998")
    doc_id, _path = _new_valid_doc(isolated_store)

    res = krisa_server.validate_krisa_doc(doc_id)
    assert res["rsi_checked"] is False
    assert res["passed"] is True
    warn_codes = {w["code"] for w in res["warnings"]}
    assert "RSI_SERVICE_UNAVAILABLE" in warn_codes


# ---------------------------------------------------------------------------
# 5. ai-service Dual-Engine Migration & Public Listing Check
# ---------------------------------------------------------------------------


def test_ai_service_dual_engine_migration_and_listing(tmp_path: Path):
    if str(AI_SERVICE_DIR) not in sys.path:
        sys.path.insert(0, str(AI_SERVICE_DIR))
    from template_manager import TemplateManager

    # Create a legacy SQLite DB without engine_type column
    db_path = tmp_path / "legacy_templates.db"
    conn = sqlite3.connect(str(db_path))
    conn.execute(
        """
        CREATE TABLE document_templates (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            use_case_code TEXT NOT NULL DEFAULT 'MEETING_MINUTES',
            docx_file_path TEXT NOT NULL,
            fields_schema TEXT NOT NULL DEFAULT '[]',
            created_at TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()

    # Initializing TemplateManager must idempotently add engine_type column
    tm = TemplateManager(
        upload_dir=str(tmp_path / "uploads"),
        db_path=str(db_path),
        preview_dir=str(tmp_path / "previews"),
    )

    conn = sqlite3.connect(str(db_path))
    cols = {row[1] for row in conn.execute("PRAGMA table_info(document_templates)").fetchall()}
    conn.close()
    assert "engine_type" in cols

    templates = tm.list_templates()
    engines = {t["id"]: t.get("engine_type") for t in templates}
    assert engines["default"] == "jinja2"
    krisa_ids = [f"krisa_d{i:02d}" for i in range(1, 19)]
    for kid in krisa_ids:
        assert engines.get(kid) == "krisa_mcp", f"Missing or wrong engine_type for {kid}"


def test_official_18_jdn_templates_discovery_and_lifecycle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify all 18 official JDN D01-D18 templates are discovered and D01/D02/D13 export cleanly."""
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    listed = krisa_server.list_krisa_templates()["templates"]
    codes = [t["template_code"] for t in listed]
    assert len(codes) == 18
    assert codes[0] == "D01" and codes[-1] == "D18"

    for code in ("D01", "D02", "D13"):
        doc_id = krisa_server.init_krisa_doc(code, f"Ujian Rasmi {code}", project_name="Projek Kerajaan")["doc_id"]
        krisa_server.add_heading(doc_id, 1, "Pengenalan")
        krisa_server.add_paragraph(doc_id, "Kandungan rasmi yang mematuhi piawaian KRISA.", style_role="body")
        krisa_server.clone_and_fill_table(
            doc_id,
            caption=f"Ringkasan {code}",
            headers=["Bil.", "Perkara", "Catatan"],
            rows=[["1", "Skop", "Diluluskan"]],
        )
        krisa_server.clone_and_insert_figure(
            doc_id,
            caption=f"Rajah Aliran {code}",
            description="Ilustrasi aliran proses rasmi.",
        )
        exp = krisa_server.export_krisa_doc(doc_id)
        assert exp["exported"] is True, f"{code} failed export: {exp}"
        out_path = official_store.resolve_export_file(exp["filename"])
        assert out_path is not None and out_path.is_file()


def test_hallucinated_and_omitted_doc_id_fallback_to_latest(isolated_store: KrisaTemplateStore):
    """Verify qwen3:4b parallel batch calls with hallucinated or omitted doc_id resolve to latest_doc_id."""
    init_res = krisa_server.init_krisa_doc(
        template_code="BRS",
        doc_title="Ujian Fallback Doc ID",
        project_name="MyKRISA",
    )
    real_doc_id = init_res["doc_id"]
    assert isolated_store.latest_doc_id == real_doc_id

    # Hallucinated doc_id ("doc_123456")
    h_res = krisa_server.add_heading(doc_id="doc_123456", level=1, text="Pengenalan")
    assert h_res["resolved_doc_id"] == real_doc_id

    # Omitted doc_id (defaults to "latest")
    p_res = krisa_server.add_paragraph(
        text="Perenggan rasmi yang dijana tanpa membekalkan doc_id sebenar.",
        style_role="body",
    )
    assert p_res["resolved_doc_id"] == real_doc_id

    # Hallucinated doc_id on table
    t_res = krisa_server.clone_and_fill_table(
        doc_id="doc_123456",
        caption="Senarai Keperluan",
        headers=["Bil.", "Keperluan"],
        rows=[["1", "Sokongan panggilan selari"]],
    )
    assert t_res["resolved_doc_id"] == real_doc_id

    # Validate & export with hallucinated / omitted doc_id
    val_res = krisa_server.validate_krisa_doc("doc_123456")
    assert val_res["passed"] is True
    assert val_res["resolved_doc_id"] == real_doc_id

    exp_res = krisa_server.export_krisa_doc()
    assert exp_res["exported"] is True
    assert exp_res["resolved_doc_id"] == real_doc_id
    out_path = isolated_store.resolve_export_file(exp_res["filename"])
    assert out_path is not None and out_path.is_file()


def test_d02_inplace_cover_section_fill_and_strict_linter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify official D02 cover page, Kawalan Dokumen, in-place section filling, table caption above table, and strict linter."""
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    init_res = krisa_server.init_krisa_doc(
        template_code="D02",
        doc_title="Spesifikasi Keperluan Bisnes MyPerolehan",
        project_name="Sistem MyPerolehan 2.0",
        version="1.2",
        agency_name="2en Apps Sdn Bhd",
        doc_date="17/12/2026",
    )
    doc_id = init_res["doc_id"]
    assert "Matlamat dan Objektif" in init_res["available_sections"]
    assert "Skop Bisnes" in init_res["available_sections"]
    assert "Keperluan Fungsi Bisnes" in init_res["available_sections"]

    # Insert in-place under official JDN headings
    p1 = krisa_server.add_paragraph(
        doc_id=doc_id,
        text="Objektif utama sistem ini adalah untuk mempercepat proses perolehan digital kerajaan.",
        style_role="body",
        target_section="Matlamat dan Objektif",
    )
    assert p1["matched_section"] == "Matlamat dan Objektif"

    p2 = krisa_server.add_paragraph(
        doc_id=doc_id,
        text="Skop bisnes merangkumi pengurusan sebut harga, penilaian pembekal, dan kelulusan kewangan.",
        style_role="body",
        target_section="Skop Bisnes",
    )
    assert p2["matched_section"] == "Skop Bisnes"

    t1 = krisa_server.clone_and_fill_table(
        doc_id=doc_id,
        caption="Senarai Keperluan Fungsi Bisnes",
        headers=["ID", "Fungsi Bisnes", "Keutamaan"],
        rows=[["BF-01", "Pendaftaran Pembekal", "Tinggi"]],
        target_section="Keperluan Fungsi Bisnes",
    )
    assert t1["matched_section"] == "Keperluan Fungsi Bisnes"
    assert t1["caption"] == "Jadual 1: Senarai Keperluan Fungsi Bisnes"

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True, f"D02 export unexpectedly blocked: {exp}"
    out_path = official_store.resolve_export_file(exp["filename"])
    assert out_path is not None and out_path.is_file()

    doc = Document(str(out_path))
    all_para_texts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]

    # 1. Cover page filled & no leftover NAMA SISTEM
    assert "Sistem MyPerolehan 2.0" in all_para_texts
    assert "NAMA SISTEM" not in all_para_texts
    cover_tbl_text = " ".join(c.text.strip() for r in doc.tables[0].rows for c in r.cells)
    assert "2en Apps Sdn Bhd" in cover_tbl_text
    assert "17/12/2026" in cover_tbl_text
    assert "1.2" in cover_tbl_text

    # 2. Content placed BEFORE LAMPIRAN and under the matched headings
    lampiran_idx = all_para_texts.index("LAMPIRAN")
    obj_idx = all_para_texts.index("Matlamat dan Objektif")
    obj_body_idx = all_para_texts.index(
        "Objektif utama sistem ini adalah untuk mempercepat proses perolehan digital kerajaan."
    )
    skop_idx = all_para_texts.index("Skop Bisnes")
    skop_body_idx = all_para_texts.index(
        "Skop bisnes merangkumi pengurusan sebut harga, penilaian pembekal, dan kelulusan kewangan."
    )
    assert obj_idx < obj_body_idx < lampiran_idx
    assert skop_idx < skop_body_idx < lampiran_idx

    # JDN boilerplate stripped directly under Matlamat dan Objektif & Skop Bisnes
    assert not all_para_texts[obj_idx + 1].lower().startswith("seksyen ini adalah ruangan untuk")
    assert not all_para_texts[skop_idx + 1].lower().startswith("seksyen ini adalah ruangan untuk")

    # 3. Table caption 'Jadual 1: ...' placed immediately ABOVE the cloned table before LAMPIRAN
    body_children = list(doc.element.body)
    cap_body_idx = next(
        i
        for i, el in enumerate(body_children)
        if el.tag == qn("w:p")
        and "".join(t.text or "" for t in el.findall(f".//{qn('w:t')}")).strip()
        == "Jadual 1: Senarai Keperluan Fungsi Bisnes"
    )
    assert body_children[cap_body_idx + 1].tag == qn("w:tbl")
    lampiran_body_idx = next(
        i
        for i, el in enumerate(body_children)
        if el.tag == qn("w:p")
        and "".join(t.text or "" for t in el.findall(f".//{qn('w:t')}")).strip() == "LAMPIRAN"
    )
    assert cap_body_idx < lampiran_body_idx

    # 4. Linter rejects empty headings & raw Indonesian terms (pengelolaan, kerangka waktu)
    doc_id_bad = krisa_server.init_krisa_doc("D02", "Ujian Linter Ketat")["doc_id"]
    krisa_server.add_heading(doc_id_bad, 1, "Tajuk Kosong Pertama")
    krisa_server.add_heading(doc_id_bad, 1, "Tajuk Kedua")
    bad_session = official_store.get_session(doc_id_bad)
    raw_doc = Document(str(bad_session.working_path))
    raw_p = raw_doc.add_paragraph("Pengelolaan projek ini memerlukan kerangka waktu yang jelas.")
    raw_p.style = raw_doc.styles["KRISA_Body"]
    raw_doc.save(str(bad_session.working_path))

    val_bad = krisa_server.validate_krisa_doc(doc_id_bad)
    assert val_bad["passed"] is False
    err_codes = {e["code"] for e in val_bad["errors"]}
    assert "empty_heading" in err_codes
    assert "NON_DBP_TERMINOLOGY" in err_codes
    flagged_terms = {e.get("term") for e in val_bad["errors"] if e["code"] == "NON_DBP_TERMINOLOGY"}
    assert "pengelolaan" in flagged_terms
    assert "kerangka waktu" in flagged_terms


def test_auto_healing_dbp_and_smart_heading_focus(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify smart heading focus on D02, DBP auto-normalization on write, and empty heading pruning on export."""
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")
    monkeypatch.setenv("PUBLIC_KRISA_BASE_URL", "http://localhost:8003")

    doc_id = krisa_server.init_krisa_doc("D02", "Ujian Auto-Healing D02", project_name="MyAset")["doc_id"]

    # 1. Calling add_heading('Skop Bisnes') focuses the existing JDN heading instead of duplicating it
    focus_res = krisa_server.add_heading(doc_id=doc_id, level=2, text="Skop Bisnes")
    assert focus_res["status"] == "focused_existing_section"
    assert focus_res["target_section"] == "Skop Bisnes"

    # 2. Indonesian terms auto-normalize to DBP Malay on write
    p_res = krisa_server.add_paragraph(
        doc_id=doc_id,
        text="Sistem ini mencakup kegiatan pengelolaan dan keamanan aset secara bersepadu.",
        style_role="body",
    )
    assert p_res["matched_section"] == "Skop Bisnes"
    fixed_map = {f["from"].lower(): f["to"].lower() for f in p_res["auto_fixes"]}
    assert fixed_map["mencakup"] == "merangkumi"
    assert fixed_map["kegiatan"] == "aktiviti"
    assert fixed_map["pengelolaan"] == "pengurusan"
    assert fixed_map["keamanan"] == "keselamatan"

    t_res = krisa_server.clone_and_fill_table(
        doc_id=doc_id,
        caption="Jadual Keamanan dan Pengelolaan",
        headers=["Kegiatan", "Status"],
        rows=[["Pengawasan keamanan", "Aktif"]],
        target_section="Keperluan Fungsi Bisnes",
    )
    assert any(f["to"].lower() == "keselamatan" for f in t_res["auto_fixes"])

    # 3. Add an intentionally empty custom AI heading — export_krisa_doc auto-prunes it and succeeds
    krisa_server.add_heading(doc_id=doc_id, level=2, text="Subseksyen Kosong Sementara")
    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True, f"Expected auto-healed export to succeed: {exp}"
    assert exp["download_url"].startswith("http://localhost:8003/api/v1/krisa/files/")
    assert "Subseksyen Kosong Sementara" in exp["auto_healed"]["pruned_empty_headings"]

    out_path = official_store.resolve_export_file(exp["filename"])
    assert out_path is not None and out_path.is_file()
    final_doc = Document(str(out_path))
    full_text = "\n".join(p.text for p in final_doc.paragraphs)
    assert "merangkumi aktiviti pengurusan dan keselamatan aset" in full_text
    assert "Subseksyen Kosong Sementara" not in full_text


def test_d02_full_width_table_contrast_dedup_and_default_date(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify full-width proportional 2-col table, #1F4E79 header contrast, caption dedup, and server default date."""
    from datetime import datetime

    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    today_str = datetime.now().strftime("%d/%m/%Y")
    init_res = krisa_server.init_krisa_doc(
        template_code="D02",
        doc_title="Ujian Jadual Penuh D02",
        project_name="MyAset 2.0",
        version="1.0",
        doc_date="",
    )
    doc_id = init_res["doc_id"]
    assert init_res["doc_date"] == today_str

    # Call clone_and_fill_table TWICE with leading 'Jadual 1:' prefix in the same section
    rows_data = [
        ["Pendaftaran Aset", "Membolehkan pegawai merekod maklumat aset baharu termasuk nombor siri dan lokasi."],
        ["Penyelenggaraan", "Menjadualkan kerja penyelenggaraan berkala serta merekod kos pembaikan aset."],
    ]
    res1 = krisa_server.clone_and_fill_table(
        doc_id=doc_id,
        caption="Jadual 1: Keperluan Fungsi Bisnes",
        headers=["Fungsi", "Keterangan"],
        rows=rows_data,
        target_section="Keperluan Fungsi Bisnes",
    )
    res2 = krisa_server.clone_and_fill_table(
        doc_id=doc_id,
        caption="Jadual 1: Keperluan Fungsi Bisnes",
        headers=["Fungsi", "Keterangan"],
        rows=rows_data,
        target_section="Keperluan Fungsi Bisnes",
    )
    assert res1["caption"] == "Jadual 1: Keperluan Fungsi Bisnes"
    assert res2["caption"] == "Jadual 1: Keperluan Fungsi Bisnes"
    assert res2["replaced_existing"] is True

    usable_w = res2["usable_width_dxa"]
    col_w = res2["col_widths_dxa"]
    assert len(col_w) == 2
    assert sum(col_w) == usable_w
    assert col_w[1] > int(0.55 * usable_w), f"Expected Keterangan > 55% of {usable_w}, got {col_w}"

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True, f"Export failed: {exp}"
    out_path = official_store.resolve_export_file(exp["filename"])
    assert out_path is not None and out_path.is_file()

    doc = Document(str(out_path))
    # 1. Verify default server date in cover page table and Kawalan Dokumen
    cover_text = " ".join(c.text.strip() for r in doc.tables[0].rows for c in r.cells)
    assert today_str in cover_text
    kawalan_text = " ".join(c.text.strip() for r in doc.tables[3].rows for c in r.cells)
    assert today_str in kawalan_text

    # 2. Verify only 1 cloned 'Jadual 1: Keperluan Fungsi Bisnes' caption (no double prefix / duplicate)
    cap_matches = [
        p.text.strip()
        for p in doc.paragraphs
        if "keperluan fungsi bisnes" in p.text.strip().lower() and p.text.strip().lower().startswith("jadual ")
    ]
    assert cap_matches == ["Jadual 1: Keperluan Fungsi Bisnes"]

    # 3. Verify XML table geometry & #1F4E79 header shading
    body_children = list(doc.element.body)
    cap_idx = next(
        i
        for i, el in enumerate(body_children)
        if el.tag == qn("w:p")
        and "".join(t.text or "" for t in el.findall(f".//{qn('w:t')}")).strip()
        == "Jadual 1: Keperluan Fungsi Bisnes"
    )
    tbl_el = body_children[cap_idx + 1]
    assert tbl_el.tag == qn("w:tbl")
    tbl_pr = tbl_el.find(qn("w:tblPr"))
    assert tbl_pr.find(qn("w:tblLayout")).get(qn("w:type")) == "fixed"
    assert int(tbl_pr.find(qn("w:tblW")).get(qn("w:w"))) == usable_w

    grid_cols = [int(gc.get(qn("w:w"))) for gc in tbl_el.find(qn("w:tblGrid")).findall(qn("w:gridCol"))]
    assert len(grid_cols) == 2
    assert sum(grid_cols) == usable_w
    assert grid_cols[1] > int(0.55 * usable_w)

    hdr_tr = tbl_el.findall(qn("w:tr"))[0]
    shd_fills = [el.get(qn("w:fill")) for el in hdr_tr.findall(f".//{qn('w:shd')}")]
    assert shd_fills == ["1F4E79", "1F4E79"]


def test_d02_cover_isolation_min_col_width_and_caption_routing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify D02 Page 1 cover isolation, 2-col >=24% floor, and caption-to-section routing fallback."""
    from xml_cloner import verify_docx_xml_integrity

    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    doc_id = krisa_server.init_krisa_doc(
        template_code="D02",
        doc_title="Ujian Pengasingan Muka Hadapan D02",
        project_name="MyAset Pro",
        version="1.0",
    )["doc_id"]

    # First set last_target_section to Skop Bisnes
    krisa_server.add_paragraph(
        doc_id=doc_id,
        text="Skop bisnes merangkumi pengurusan inventori aset ICT.",
        style_role="body",
        target_section="Skop Bisnes",
    )

    # Now call clone_and_fill_table with target_section="" but caption="Keperluan Fungsi Bisnes"
    t_res = krisa_server.clone_and_fill_table(
        doc_id=doc_id,
        caption="Keperluan Fungsi Bisnes",
        headers=["Fungsi", "Keterangan"],
        rows=[
            ["Pendaftaran", "Merekodkan aset baharu secara terperinci mengikut kategori dan lokasi."],
            ["Pelupusan", "Menguruskan permohonan pelupusan aset yang telah tamat tempoh hayat."],
        ],
        target_section="",
    )
    assert t_res["matched_section"] == "Keperluan Fungsi Bisnes"

    usable_w = t_res["usable_width_dxa"]
    col_w = t_res["col_widths_dxa"]
    assert len(col_w) == 2
    assert sum(col_w) == usable_w
    assert col_w[0] >= int(0.24 * usable_w), f"Expected Fungsi >= 24% of {usable_w}, got {col_w}"

    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True, f"Export failed: {exp}"
    out_path = official_store.resolve_export_file(exp["filename"])
    assert out_path is not None and out_path.is_file()
    assert verify_docx_xml_integrity(out_path, is_official=True, auto_repair=False) == []

    # Verify explicit pageBreakBefore (or explicit page break) before Keterangan Dokumen
    doc = Document(str(out_path))
    ket_el = next(
        el
        for el in doc.element.body
        if el.tag == qn("w:p")
        and "".join(t.text or "" for t in el.findall(f".//{qn('w:t')}")).strip().lower() == "keterangan dokumen"
    )
    p_pr = ket_el.find(qn("w:pPr"))
    has_pbb = p_pr is not None and p_pr.find(qn("w:pageBreakBefore")) is not None
    assert has_pbb, "Expected <w:pageBreakBefore/> on 'Keterangan Dokumen' to isolate Page 1 cover"

    # Verify table was placed after 'Keperluan Fungsi Bisnes', not under 'Skop Bisnes'
    para_texts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
    assert para_texts.index("Keperluan Fungsi Bisnes") < para_texts.index("Jadual 1: Keperluan Fungsi Bisnes")


def test_all_18_official_krisa_templates_integrity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Run init -> add_paragraph -> clone_and_fill_table -> export across ALL 18 official templates (D01-D18)."""
    from xml_cloner import verify_docx_xml_integrity

    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")
    monkeypatch.setenv("KRISA_SKIP_PDF_EXPORT", "1")

    all_codes = [f"D{i:02d}" for i in range(1, 19)]
    for code in all_codes:
        init_res = krisa_server.init_krisa_doc(
            template_code=code,
            doc_title=f"Dokumen Rasmi {code}",
            project_name=f"Sistem Kerajaan {code}",
            version="1.0",
        )
        doc_id = init_res["doc_id"]
        first_sec = init_res["available_sections"][0] if init_res["available_sections"] else ""
        krisa_server.add_paragraph(
            doc_id=doc_id,
            text=f"Kandungan rasmi bagi dokumen {code} yang mematuhi piawaian KRISA.",
            style_role="body",
            target_section=first_sec,
        )
        krisa_server.clone_and_fill_table(
            doc_id=doc_id,
            caption=f"Ringkasan Utama {code}",
            headers=["Perkara", "Keterangan"],
            rows=[["Skop", f"Pelaksanaan modul rasmi {code} mengikut garis panduan JDN."]],
            target_section=first_sec,
        )
        exp = krisa_server.export_krisa_doc(doc_id)
        assert exp["exported"] is True, f"{code} export failed: {exp}"
        out_path = official_store.resolve_export_file(exp["filename"])
        assert out_path is not None and out_path.is_file()
        integrity_errs = verify_docx_xml_integrity(out_path, is_official=True, auto_repair=False)
        assert integrity_errs == [], f"{code} integrity errors: {integrity_errs}"
        reopened = Document(str(out_path))
        assert len(reopened.paragraphs) > 0


def test_d02_libreoffice_headless_pdf_render(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Convert exported D02 .docx to PDF via LibreOffice headless (if installed) and verify non-empty PDF."""
    import shutil
    import subprocess

    soffice = (
        shutil.which("soffice")
        or shutil.which("libreoffice")
        or next(
            (
                p
                for p in (
                    r"C:\Program Files\LibreOffice\program\soffice.exe",
                    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
                )
                if Path(p).is_file()
            ),
            None,
        )
    )
    if not soffice:
        pytest.skip("LibreOffice (soffice) not installed on this machine")

    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    doc_id = krisa_server.init_krisa_doc("D02", "Ujian Render PDF D02", project_name="MyAset")["doc_id"]
    krisa_server.add_paragraph(doc_id, "Objektif sistem pengurusan aset digital.", target_section="Matlamat dan Objektif")
    krisa_server.clone_and_fill_table(
        doc_id,
        caption="Keperluan Fungsi Bisnes",
        headers=["Fungsi", "Keterangan"],
        rows=[["Pendaftaran", "Merekod aset baharu ke dalam pangkalan data berpusat."]],
    )
    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True
    docx_path = official_store.resolve_export_file(exp["filename"])
    assert docx_path is not None

    proc = subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(tmp_path), str(docx_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=60,
    )
    assert proc.returncode == 0, f"LibreOffice failed: {proc.stderr.decode(errors='ignore')}"
    pdf_path = tmp_path / f"{docx_path.stem}.pdf"
    assert pdf_path.is_file() and pdf_path.stat().st_size > 1000


def test_krisa_export_structured_payload_and_docx_only_default(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify export_krisa_doc defaults to .docx-only with Agent-2-compatible structured fields & markdown_response."""
    from fastapi.testclient import TestClient

    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")
    monkeypatch.setenv("PUBLIC_KRISA_BASE_URL", "http://localhost:8003")
    monkeypatch.delenv("KRISA_SKIP_PDF_EXPORT", raising=False)

    doc_id = krisa_server.init_krisa_doc(
        template_code="D02",
        doc_title="Spesifikasi Keperluan Bisnes MyAset",
        project_name="Sistem MyAset",
        version="1.0",
    )["doc_id"]
    krisa_server.add_paragraph(
        doc_id,
        "Sistem ini dibangunkan bagi menyelaraskan pengurusan aset digital secara berpusat.",
        target_section="Matlamat dan Objektif",
    )
    # Default call: .docx-only (export_pdf=False by default, no PDF generated)
    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True
    assert exp["title"] == "SPESIFIKASI KEPERLUAN BISNES MYASET"
    assert exp["summary"] and "KRISA (D02)" in exp["summary"]
    assert exp["docx_filename"].endswith(".docx")
    assert exp["docx_download_url"].startswith("http://localhost:8003/api/v1/krisa/files/")
    assert exp["pdf_filename"] is None
    assert exp["pdf_download_url"] is None
    assert exp["title"] in exp["markdown_response"]
    assert exp["docx_download_url"] in exp["markdown_response"]
    assert ".pdf" not in exp["markdown_response"].lower()

    client = TestClient(krisa_server.app)
    r_docx = client.get(f"/api/v1/krisa/files/{exp['docx_filename']}")
    assert r_docx.status_code == 200
    assert "wordprocessingml.document" in r_docx.headers["content-type"]
