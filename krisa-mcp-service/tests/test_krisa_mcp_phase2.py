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
    """Skip slow Word COM PDF conversion and relax min-section guard in legacy single-section unit tests."""
    monkeypatch.setenv("KRISA_SKIP_PDF_EXPORT", "1")
    monkeypatch.setenv("KRISA_MIN_SECTIONS", "1")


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
    assert len(krisa_server.KRISA_TOOL_FUNCTIONS) == 11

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


# ---------------------------------------------------------------------------
# 6. Express Mode: read_recent_attachment (Formats, VTT Stripping, Security)
# ---------------------------------------------------------------------------


def test_read_recent_attachment_vtt_stripping_and_formats(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify read_recent_attachment extracts VTT (stripped), TXT, JSON, DOCX, picks most recent, and truncates."""
    import time

    uploads_root = tmp_path / "uploads"
    user_dir = uploads_root / "user_abc123"
    user_dir.mkdir(parents=True)
    monkeypatch.setenv("LIBRECHAT_UPLOADS_DIR", str(uploads_root))

    # 1. Create older .txt, .json, .docx, unsupported .wav, and newest .vtt
    txt_file = user_dir / "1111__notes.txt"
    txt_file.write_text("Nota mesyuarat sistem MyAset.\n\n\nBaris kedua.", encoding="utf-8")

    json_file = user_dir / "2222__spec.json"
    json_file.write_text('{"projek": "MyAset 2.0", "modul": ["Pendaftaran", "Pelupusan"]}', encoding="utf-8")

    docx_file = user_dir / "3333__brief.docx"
    d = Document()
    d.add_paragraph("Ringkasan Eksekutif MyAset 2.0")
    t = d.add_table(rows=2, cols=2)
    t.rows[0].cells[0].text = "Modul"
    t.rows[0].cells[1].text = "Status"
    t.rows[1].cells[0].text = "Pendaftaran"
    t.rows[1].cells[1].text = "Selesai"
    d.save(str(docx_file))

    vtt_file = user_dir / "4444__KRISA_DUMMY.vtt"
    vtt_file.write_text(
        "\ufeffWEBVTT\nKind: captions\nLanguage: ms\n\n"
        "NOTE komentar dalaman yang mesti dibuang\n\n"
        "1\n00:00:00.000 --> 00:00:12.500\n"
        "<v Puan Hajah Rohani> Selamat pagi semua untuk projek <b>MyAset 2.0</b>.</v>\n\n"
        "2\n00:00:12.500 --> 00:00:25.000\n"
        "<v Encik Hafiz> Skop projek merangkumi empat modul utama.</v>\n",
        encoding="utf-8",
    )

    # Unsupported audio file with newer mtime must be ignored
    wav_file = user_dir / "5555__audio.wav"
    wav_file.write_bytes(b"RIFF....WAVE")

    now = time.time()
    os.utime(txt_file, (now - 40, now - 40))
    os.utime(json_file, (now - 30, now - 30))
    os.utime(docx_file, (now - 20, now - 20))
    os.utime(vtt_file, (now - 10, now - 10))
    os.utime(wav_file, (now, now))

    # Default 'recent' picks the newest supported file (KRISA_DUMMY.vtt, ignoring .wav)
    res_vtt = krisa_server.read_recent_attachment()
    assert res_vtt["ok"] is True
    assert res_vtt["file_name"] == "KRISA_DUMMY.vtt"
    assert res_vtt["extension"] == ".vtt"
    assert res_vtt["truncated"] is False
    assert "WEBVTT" not in res_vtt["content"]
    assert "00:00:00.000" not in res_vtt["content"]
    assert "komentar dalaman" not in res_vtt["content"]
    assert "<b>" not in res_vtt["content"]
    assert "Puan Hajah Rohani: Selamat pagi semua untuk projek MyAset 2.0." in res_vtt["content"]
    assert "Encik Hafiz: Skop projek merangkumi empat modul utama." in res_vtt["content"]

    # Named lookup for .json (exact clean name)
    res_json = krisa_server.read_recent_attachment(file_name="spec.json")
    assert res_json["ok"] is True
    assert res_json["file_name"] == "spec.json"
    assert '"projek":"MyAset 2.0"' in res_json["content"]

    # Named lookup for .docx (substring match)
    res_docx = krisa_server.read_recent_attachment(file_name="brief")
    assert res_docx["ok"] is True
    assert res_docx["file_name"] == "brief.docx"
    assert "Ringkasan Eksekutif MyAset 2.0" in res_docx["content"]
    assert "Pendaftaran | Selesai" in res_docx["content"]

    # Named lookup for .txt + max_chars truncation (clamped floor 200)
    long_txt = user_dir / "6666__long.txt"
    long_txt.write_text("A" * 1500, encoding="utf-8")
    res_trunc = krisa_server.read_recent_attachment(file_name="long.txt", max_chars=500)
    assert res_trunc["ok"] is True
    assert res_trunc["truncated"] is True
    assert res_trunc["char_count"] == 500
    assert len(res_trunc["content"]) == 500

    # Default max_chars=4000 truncates >4000-char file safely for qwen3:4b 4096-ctx
    big_txt = user_dir / "7777__big.txt"
    big_txt.write_text("B" * 6000, encoding="utf-8")
    res_def_trunc = krisa_server.read_recent_attachment(file_name="big.txt")
    assert res_def_trunc["ok"] is True
    assert res_def_trunc["truncated"] is True
    assert res_def_trunc["char_count"] == 4000
    assert len(res_def_trunc["content"]) == 4000

    # Explicit max_chars=6000 is honored (up to 12000 ceiling)
    res_exp_trunc = krisa_server.read_recent_attachment(file_name="big.txt", max_chars=6000)
    assert res_exp_trunc["ok"] is True
    assert res_exp_trunc["truncated"] is False
    assert res_exp_trunc["char_count"] == 6000

    # Missing file returns available_files hint
    res_miss = krisa_server.read_recent_attachment(file_name="does_not_exist.vtt")
    assert res_miss["ok"] is False
    assert "KRISA_DUMMY.vtt" in res_miss.get("available_files", [])


def test_read_recent_attachment_security_blocks_traversal_and_symlinks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify strict realpath boundary checks block ../, absolute paths, and escaping symlinks."""
    uploads_root = tmp_path / "uploads"
    uploads_root.mkdir()
    outside_secret = tmp_path / "secret.txt"
    outside_secret.write_text("TOP SECRET OUTSIDE ROOT", encoding="utf-8")
    monkeypatch.setenv("LIBRECHAT_UPLOADS_DIR", str(uploads_root))

    # 1. Traversal & absolute path strings must be rejected immediately
    for bad_name in (
        "../secret.txt",
        "..\\secret.txt",
        "/etc/passwd",
        r"C:\Windows\win.ini",
        "sub/file.vtt",
        "good.vtt\x00.txt",
    ):
        res = krisa_server.read_recent_attachment(file_name=bad_name)
        assert res["ok"] is False, f"Expected traversal block for {bad_name!r}"
        assert "blocked" in res["error"].lower() or "invalid" in res["error"].lower()

    # 2. Direct realpath containment helper must reject outside paths
    assert krisa_server._is_within_root(str(outside_secret), str(uploads_root)) is False

    # 3. Symlink inside uploads pointing outside must be ignored/blocked (if OS permits creating symlinks)
    symlink_path = uploads_root / "escape.txt"
    try:
        os.symlink(str(outside_secret), str(symlink_path))
    except (OSError, NotImplementedError):
        return  # Windows without Developer Mode / SeCreateSymbolicLinkPrivilege
    res_sym = krisa_server.read_recent_attachment(file_name="recent")
    assert res_sym["ok"] is False
    assert "TOP SECRET" not in str(res_sym)


def test_template_picker_express_mode_contract():
    """Verify ai-service/static/template-picker.js & a2ui-canvas.js Express Mode, live select sync, and dynamic steps."""
    js_path = AI_SERVICE_DIR / "static" / "template-picker.js"
    src = js_path.read_text(encoding="utf-8")
    assert "expressSubmitting" in src
    assert "HTMLTextAreaElement.prototype" in src
    assert "via read_recent_attachment" not in src
    assert "selectEl && selectEl.value" in src
    assert "extractKrisaCode" in src
    assert "generate_krisa_from_attachment" in src
    assert "[EXPRESS MODE] Process the attached file and generate the document using the active template" in src
    assert "isAgent3Active()" in src
    assert "e.shiftKey || e.ctrlKey" in src
    assert "e.isComposing" in src

    canvas_src = (AI_SERVICE_DIR / "static" / "a2ui-canvas.js").read_text(encoding="utf-8")
    assert "isInsideChatMessageThread" in canvas_src
    assert "generate_krisa_from_attachment" in canvas_src
    assert "fill_krisa_sections" in canvas_src
    assert "resolveDynamicKrisaTurnState" in canvas_src
    assert "recordObservedKrisaTool" in canvas_src
    assert "KRISA_TOOL_STEP_MAP" in canvas_src
    assert "if (exportDone && !isRunning)" in canvas_src
    assert "[role='dialog']" in canvas_src
    assert "[data-radix-popper-content-wrapper]" in canvas_src
    assert "[data-testid*='sidebar']" in canvas_src


def test_d01_batch_fill_min_sections_agency_split_and_example_table_strip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify fill_krisa_sections, default min-3-section export guard, agency/parent split, and JDN Contoh table stripping on D01."""
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")
    # Unset KRISA_MIN_SECTIONS to verify production default (3 sections minimum)
    monkeypatch.delenv("KRISA_MIN_SECTIONS", raising=False)

    init_res = krisa_server.init_krisa_doc(
        template_code="D01",
        doc_title="Pelan Pembangunan Sistem MyAset 2.0",
        project_name="MyAset 2.0",
        version="1.0",
        agency_name="Bahagian Pengurusan Maklumat, Kementerian Digital",
    )
    doc_id = init_res["doc_id"]

    # 1. Single paragraph fill must be BLOCKED by production min-3-section guard
    krisa_server.add_paragraph(
        doc_id=doc_id,
        text="Pelan ini merangkumi pembangunan Sistem Pengurusan Aset dan Inventori Bersepadu MyAset 2.0.",
        target_section="Skop Projek",
    )
    blocked_exp = krisa_server.export_krisa_doc(doc_id)
    assert blocked_exp["exported"] is False
    assert blocked_exp["blocked"] is True
    assert blocked_exp["reason"] == "INSUFFICIENT_SECTIONS_FILLED"
    assert blocked_exp["filled_count"] == 1
    assert blocked_exp["required_min"] == 3
    assert len(blocked_exp["missing_sections"]) > 0

    # 2. Single batch call to fill_krisa_sections populates remaining key sections + risk table
    batch_res = krisa_server.fill_krisa_sections(
        doc_id=doc_id,
        sections=[
            {
                "target_section": "Skop Projek",
                "bullets": [
                    "Pendaftaran Aset",
                    "Peminjaman Aset",
                    "Penyelenggaraan",
                    "Laporan Eksekutif",
                ],
            },
            {
                "target_section": "Pengurusan Risiko",
                "text": "Risiko utama projek ialah kelewatan kelulusan integrasi agensi luar dengan kebarangkalian sederhana dan impak besar.",
                "table": {
                    "caption": "Daftar Risiko Utama Projek MyAset 2.0",
                    "headers": ["Risiko", "Kebarangkalian", "Impak", "Mitigasi"],
                    "rows": [
                        [
                            "Kelewatan kelulusan integrasi agensi luar",
                            "Sederhana",
                            "Besar",
                            "Sesi walkthrough awal bersama pasukan teknikal agensi terlibat",
                        ]
                    ],
                },
            },
            {
                "target_section": "Peruntukan Kos",
                "text": "Peruntukan keseluruhan projek kekal RM 1.8 juta.",
            },
            {
                "target_section": "Jadual Perancangan",
                "text": "Tempoh pelaksanaan keseluruhan projek adalah selama dua belas bulan.",
            },
        ],
    )
    assert batch_res["ok"] is True
    assert batch_res["sections_processed"] == 4
    assert batch_res["paragraphs_added"] >= 7
    assert batch_res["tables_added"] == 1
    assert len(batch_res["filled_sections"]) >= 3

    # 3. Export now succeeds cleanly
    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True, f"D01 batch export unexpectedly blocked: {exp}"
    out_path = official_store.resolve_export_file(exp["filename"])
    assert out_path is not None and out_path.is_file()

    doc = Document(str(out_path))

    # 4. Cover table splits NAMA AGENSI vs NAMA AGENSI INDUK without duplication
    cover_rows = {
        (r.cells[0].text or "").strip().lower(): (r.cells[-1].text or "").strip()
        for r in doc.tables[0].rows
        if len(r.cells) >= 2
    }
    assert cover_rows.get("nama agensi") == "Bahagian Pengurusan Maklumat"
    assert cover_rows.get("nama agensi induk") == "Kementerian Digital"

    # 5. All source facts present & leftover JDN Contoh / KKM / MAMPU example tables stripped
    all_text = "\n".join(p.text for p in doc.paragraphs)
    all_tbl_text = "\n".join(
        c.text for tbl in doc.tables for row in tbl.rows for c in row.cells
    )
    assert "RM 1.8 juta" in all_text
    assert "dua belas bulan" in all_text
    assert "Pendaftaran Aset" in all_text
    assert "Kelewatan kelulusan integrasi agensi luar" in all_tbl_text
    assert "Contoh Peranan dan Fungsi" not in all_text
    assert "Contoh Borang Penilaian Risiko" not in all_text
    assert "Contoh Pakej Kerja Personel" not in all_text
    assert "Bahagian Pengurusan Perubahan" not in all_tbl_text
    assert "MAMPU" not in all_tbl_text


def test_export_krisa_doc_anti_loop_valve_allows_second_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify export_krisa_doc blocks under-filled export at most once, then allows 2nd attempt with warning."""
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")
    monkeypatch.delenv("KRISA_MIN_SECTIONS", raising=False)

    doc_id = krisa_server.init_krisa_doc(
        template_code="D01",
        doc_title="Ujian Anti-Loop D01",
        project_name="MyAset 2.0",
    )["doc_id"]
    krisa_server.add_paragraph(
        doc_id=doc_id,
        text="Skop ringkas projek MyAset 2.0.",
        target_section="Skop Projek",
    )

    # 1st attempt: blocked once with INSUFFICIENT_SECTIONS_FILLED
    first = krisa_server.export_krisa_doc(doc_id)
    assert first["exported"] is False
    assert first["blocked"] is True
    assert first["reason"] == "INSUFFICIENT_SECTIONS_FILLED"

    # 2nd attempt without additional fills: anti-loop valve allows export with warning
    second = krisa_server.export_krisa_doc(doc_id)
    assert second["exported"] is True
    assert second["blocked"] is False
    assert "min_sections_warning" in second
    assert "1/3" in second["min_sections_warning"]


# ---------------------------------------------------------------------------
# 7. Deterministic Source Grounding, Expanded DBP & Multi-Paragraph Boilerplate
# ---------------------------------------------------------------------------


def test_source_grounding_guard_catches_hallucinations_and_allows_grounded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify read_recent_attachment -> init_krisa_doc -> fill_krisa_sections flags ungrounded RM/headcount/%."""
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    src_vtt = uploads / "9999__KRISA_DUMMY_2.vtt"
    src_vtt.write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:10.000\n"
        "<v Encik Hafiz> Peruntukan keseluruhan projek kekal RM 1.8 juta dengan tempoh dua belas bulan "
        "dan sasaran peningkatan kecekapan empat puluh peratus.\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LIBRECHAT_UPLOADS_DIR", str(uploads))

    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    att = krisa_server.read_recent_attachment()
    assert att["ok"] is True

    doc_id = krisa_server.init_krisa_doc("D01", "Ujian Grounding D01", project_name="MyAset 2.0")["doc_id"]

    # Grounded facts (RM 1.8 juta, 40% matching "empat puluh peratus") -> zero warnings
    ok_res = krisa_server.fill_krisa_sections(
        doc_id=doc_id,
        sections=[
            {
                "target_section": "Peruntukan Kos",
                "text": "Peruntukan projek ialah RM 1.8 juta dengan sasaran peningkatan 40%.",
            }
        ],
    )
    assert "grounding_warnings" not in ok_res

    # Hallucinated facts (RM 2.5 juta, 5 orang, 75%) -> flagged immediately
    bad_res = krisa_server.fill_krisa_sections(
        doc_id=doc_id,
        sections=[
            {
                "target_section": "Skop Projek",
                "text": "Kos dianggarkan RM 2.5 juta melibatkan 5 orang pembangun untuk sasaran 75%.",
            }
        ],
    )
    gw = bad_res.get("grounding_warnings") or []
    assert any("RM 2.5 juta" in w for w in gw)
    assert any("5 orang" in w for w in gw)
    assert any("75%" in w for w in gw)
    assert "grounding_hint" in bad_res

    val_res = krisa_server.validate_krisa_doc(doc_id)
    assert any("RM 2.5 juta" in w for w in val_res.get("grounding_warnings", []))


def test_expanded_dbp_normalization_and_word_deduplication():
    """Verify expanded Indonesian->DBP rules, typo fixes, and duplicate word collapsing."""
    from linter import auto_normalize_dbp

    raw = (
        "Pengembangan perangkat lunak ini diperkirakan berjalan secara otomatis bagi menjamin "
        "keberlanjutan sistem sistem yang mengawal dan mengawal Kompnen teras mengikut peraturan berlaku "
        "dengan kebarangkalian sedang dan impak sedang."
    )
    norm, fixes = auto_normalize_dbp(raw)
    assert "Pembangunan perisian" in norm
    assert "dianggarkan" in norm
    assert "automatik" in norm
    assert "kesinambungan" in norm
    assert "sistem sistem" not in norm
    assert "mengawal dan mengawal" not in norm
    assert "Komponen teras" in norm
    assert "peraturan berkuat kuasa" in norm
    assert "kebarangkalian sederhana" in norm
    assert "impak sederhana" in norm
    assert len(fixes) >= 10

    raw2 = (
        "Sistem ini dikembangkan untuk mengelola alur kerja sumber daya yang dikerjakan dan "
        "dilaksanasakan oleh pihak berwenang yang bertanggung jawab berdasarkan perkiraan pengerjaan "
        "yang mencakupkan semua modul."
    )
    norm2, _ = auto_normalize_dbp(raw2)
    for bad in ("dikembangkan", "mengelola", "alur kerja", "sumber daya", "dikerjakan", "dilaksanasakan", "pihak berwenang", "bertanggung jawab", "perkiraan", "pengerjaan", "mencakupkan"):
        assert bad not in norm2.lower(), f"Failed to normalize {bad!r} in {norm2!r}"
    assert "dibangunkan" in norm2
    assert "mengurus" in norm2
    assert "aliran kerja" in norm2
    assert "pihak berkuasa" in norm2
    assert "bertanggungjawab" in norm2


def test_d01_multi_paragraph_boilerplate_stripped_under_risiko_and_andaian(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify multi-paragraph JDN boilerplate under Andaian and Risiko is completely stripped on fill."""
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    doc_id = krisa_server.init_krisa_doc("D01", "Ujian Boilerplate D01", project_name="MyAset 2.0")["doc_id"]
    krisa_server.fill_krisa_sections(
        doc_id=doc_id,
        sections=[
            {
                "target_section": "Andaian, Kebergantungan dan Kekangan",
                "text": "Projek bergantung kepada kelulusan integrasi agensi luar melalui platform MyGDX.",
            },
            {
                "target_section": "Risiko",
                "text": "Risiko utama ialah kelewatan kelulusan integrasi agensi luar dengan kebarangkalian sederhana dan impak besar.",
            },
        ],
    )
    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True
    out_path = official_store.resolve_export_file(exp["filename"])
    assert out_path is not None

    doc = Document(str(out_path))
    full_text = "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())
    assert "Projek bergantung kepada kelulusan integrasi agensi luar melalui platform MyGDX." in full_text
    assert "Risiko utama ialah kelewatan kelulusan integrasi agensi luar" in full_text
    assert "Andaian, kebergantungan dan kekangan dalam pembangunan perisian perlu dikenal pasti" not in full_text
    assert "Risiko boleh dikategorikan kepada 3 kategori berikut" not in full_text


def test_generate_krisa_from_attachment_hard_grounding_filter_and_retry_dedup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify 1-shot generate_krisa_from_attachment drops hallucinated claims and fill_krisa_sections replaces without duplicates."""
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    src_vtt = uploads / "8888__KRISA_DUMMY_2.vtt"
    src_vtt.write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:10.000\n"
        "<v Encik Hafiz> Projek MyAset 2.0 di bawah Bahagian Pengurusan Maklumat, Kementerian Digital "
        "melibatkan empat modul iaitu Pendaftaran Aset, Peminjaman Aset, Penyelenggaraan, dan Laporan Eksekutif. "
        "Peruntukan kekal RM 1.8 juta dengan tempoh dua belas bulan.\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LIBRECHAT_UPLOADS_DIR", str(uploads))

    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    # Mock Ollama returning a mix of grounded facts and hallucinated numbers
    monkeypatch.setattr(
        krisa_server,
        "_call_ollama_krisa_extract",
        lambda **kwargs: {
            "doc_title": "Pelan Pembangunan Sistem MyAset 2.0",
            "project_name": "MyAset 2.0",
            "agency_name": "Bahagian Pengurusan Maklumat, Kementerian Digital",
            "version": "1.0",
            "sections": [
                {
                    "target_section": "Skop Projek",
                    "paragraphs": [
                        "Projek MyAset 2.0 melibatkan empat modul utama. Pasukan terdiri daripada 12 orang pembangun."
                    ],
                    "bullets": ["Pendaftaran Aset", "Peminjaman Aset"],
                },
                {
                    "target_section": "Peruntukan Kos",
                    "paragraphs": [
                        "Peruntukan keseluruhan projek kekal RM 1.8 juta. Kos tambahan RM 2.5 juta diperlukan."
                    ],
                },
                {
                    "target_section": "Jadual Perancangan",
                    "paragraphs": [
                        "Tempoh pelaksanaan projek ialah 12 bulan. Fasa lanjutan mengambil masa 18 bulan."
                    ],
                    "table": {
                        "caption": "Ringkasan Tempoh",
                        "headers": ["Perkara", "Tempoh"],
                        "rows": [
                            ["Pelaksanaan MyAset 2.0", "12 bulan"],
                            ["Fasa Rekaan", "18 bulan"],
                        ],
                    },
                },
            ],
        },
    )

    exp = krisa_server.generate_krisa_from_attachment(template_code="D01")
    assert exp["exported"] is True, f"1-shot export failed: {exp}"
    assert exp["source_file"] == "KRISA_DUMMY_2.vtt"
    dropped = exp.get("dropped_ungrounded_claims") or []
    assert any("12 orang" in d for d in dropped)
    assert any("RM 2.5 juta" in d for d in dropped)
    assert any("18 bulan" in d for d in dropped)

    out_path = official_store.resolve_export_file(exp["filename"])
    assert out_path is not None and out_path.is_file()
    doc = Document(str(out_path))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    all_tbl_text = "\n".join(c.text for tbl in doc.tables for row in tbl.rows for c in row.cells)

    # Grounded facts preserved; hallucinated sentences/rows hard-filtered out
    assert "RM 1.8 juta" in full_text
    assert "12 bulan" in full_text
    assert "RM 2.5 juta" not in full_text
    assert "12 orang" not in full_text
    assert "18 bulan" not in full_text
    assert "18 bulan" not in all_tbl_text
    assert "12 bulan" in all_tbl_text

    # Verify fill_krisa_sections retry replaces existing AI paragraphs instead of appending duplicates
    doc_id = exp["doc_id"]
    for _ in range(3):
        krisa_server.fill_krisa_sections(
            doc_id=doc_id,
            sections=[{"target_section": "Peruntukan Kos", "text": "Peruntukan keseluruhan projek kekal RM 1.8 juta."}],
        )
    sess = official_store.get_session(doc_id)
    reopened = Document(str(sess.working_path))
    occurrences = sum(1 for p in reopened.paragraphs if "Peruntukan keseluruhan projek kekal RM 1.8 juta." in p.text)
    assert occurrences == 1, f"Expected 1 paragraph after 3 retries, got {occurrences}"


def test_meta_source_stripper_final_dbp_and_subsection_remap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify meta-source line stripping, final 4 DBP terms (incl. dedup), and parent->sub-section remapping."""
    from linter import auto_normalize_dbp, strip_meta_source_lines

    # 1. Meta-source stripper removes meta-source leaks while preserving factual lines
    assert strip_meta_source_lines("Masa penyelenggaraan: tidak disebut secara eksplisit dalam SUMBER.") == ""
    mixed = (
        "Peruntukan projek kekal RM 1.8 juta. "
        "Butiran jadual tidak dinyatakan dalam sumber. "
        "Skop melibatkan empat modul utama."
    )
    cleaned = strip_meta_source_lines(mixed)
    assert "RM 1.8 juta" in cleaned
    assert "empat modul utama" in cleaned
    assert "sumber" not in cleaned.lower()

    # 2. Final 4 DBP terms + dedup guard for 'penyelenggaraan dan perawatan' -> 'penyelenggaraan'
    dbp_in = (
        "Modul pengembalian aset dan urusan lainnya membantu pengambilan keputusan "
        "serta penyelenggaraan dan perawatan sistem."
    )
    dbp_out, _ = auto_normalize_dbp(dbp_in)
    assert "pemulangan" in dbp_out
    assert "lain" in dbp_out and "lainnya" not in dbp_out
    assert "membuat keputusan" in dbp_out
    assert "perawatan" not in dbp_out
    assert "penyelenggaraan dan penyelenggaraan" not in dbp_out
    assert "penyelenggaraan" in dbp_out

    # 3. Parent -> sub-section remap inside generate_krisa_from_attachment on official D01
    uploads = tmp_path / "uploads"
    uploads.mkdir()
    (uploads / "7777__KRISA_DUMMY_2.vtt").write_text(
        "WEBVTT\n\n00:00:00.000 --> 00:00:10.000\n"
        "<v Puan Hajah Rohani> Peruntukan RM 1.8 juta bagi tempoh 12 bulan.\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("LIBRECHAT_UPLOADS_DIR", str(uploads))
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    monkeypatch.setattr(
        krisa_server,
        "_call_ollama_krisa_extract",
        lambda **kwargs: {
            "doc_title": "Pelan Pembangunan Sistem MyAset 2.0",
            "project_name": "MyAset 2.0",
            "agency_name": "Bahagian Pengurusan Maklumat, Kementerian Digital",
            "version": "1.0",
            "sections": [
                {
                    "target_section": "PROSES PENGURUSAN",
                    "paragraphs": ["Masa penyelenggaraan: tidak disebut secara eksplisit dalam SUMBER."],
                    "table": {
                        "caption": "Struktur Pasukan dan Peranan",
                        "headers": ["Nama", "Peranan"],
                        "rows": [["Puan Hajah Rohani", "Pengurus Projek"]],
                    },
                },
                {
                    "target_section": "PAKEJ KERJA, JADUAL DAN PERUNTUKAN",
                    "paragraphs": [
                        "Peruntukan keseluruhan projek kekal RM 1.8 juta.",
                        "Tempoh pelaksanaan projek ialah 12 bulan.",
                    ],
                },
            ],
        },
    )

    exp = krisa_server.generate_krisa_from_attachment(template_code="D01")
    assert exp["exported"] is True
    filled = set(exp["filled_sections"])
    assert "Peranan dan Tanggungjawab" in filled
    assert "Peruntukan Kos" in filled
    assert "Jadual Perancangan" in filled

    out_path = official_store.resolve_export_file(exp["filename"])
    assert out_path is not None
    doc = Document(str(out_path))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "tidak disebut secara eksplisit" not in full_text
    assert "SUMBER" not in full_text


# ---------------------------------------------------------------------------
# 8. Master Fix: D01-D18 Production-Readiness Regression Tests
# ---------------------------------------------------------------------------


def test_select_relevant_source_for_template_preserves_d17_and_d18_tail():
    """Verify template-aware context selector never clips D17 phone/helpdesk or D18 savings/audit tail."""
    vtt_path = KRISA_DIR.parent / "KRISA_DUMMY.vtt"
    assert vtt_path.is_file(), f"Missing sample VTT at {vtt_path}"
    stripped = krisa_server._strip_vtt_noise(vtt_path.read_text(encoding="utf-8"))
    # Pad middle so total length exceeds 5200 chars and triggers selective extraction
    lines = stripped.splitlines()
    padded = "\n".join(lines[:4] + [f"Perbincangan tambahan agenda {i}: penyelarasan modul teknikal." for i in range(60)] + lines[4:])
    assert len(padded) > 5200

    sel_d17 = krisa_server.select_relevant_source_for_template(padded, "D17", max_prompt_chars=5200)
    assert len(sel_d17) <= 5200
    assert "03-8888 1234" in sel_d17
    assert "Encik Faizal" in sel_d17
    assert "MyAset 2.0" in sel_d17

    sel_d18 = krisa_server.select_relevant_source_for_template(padded, "D18", max_prompt_chars=5200)
    assert len(sel_d18) <= 5200
    assert "30 peratus" in sel_d18
    assert "audit aset negara" in sel_d18
    assert "MyAset 2.0" in sel_d18


def test_d14_and_d16_cover_5col_pindaan_table_and_d14_section_matching(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify D14 cover replacement, D14/D16 5-col Pindaan Dokumen alignment, and D14 in-place section matching."""
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    # 1. D14 cover, 5-column table, and in-place section matching
    init14 = krisa_server.init_krisa_doc(
        template_code="D14",
        doc_title="D14 - Dokumen Laporan Ujian Penerimaan (UAT/PAT)",
        project_name="MyAset 2.0",
        version="1.0",
        agency_name="Bahagian Pengurusan Maklumat, Kementerian Digital",
        doc_date="22/12/2026",
    )
    doc_id_14 = init14["doc_id"]
    secs_14 = init14["available_sections"]
    assert "UJIAN YANG DIJALANKAN" in secs_14
    assert "PENGUKURAN HASIL UJIAN" in secs_14
    assert "LESSON LEARNED" in secs_14

    krisa_server.fill_krisa_sections(
        doc_id=doc_id_14,
        sections=[
            {
                "target_section": "UJIAN YANG DIJALANKAN",
                "text": "Sesi UAT dan PAT dijalankan selama dua minggu bersama pengguna akhir.",
            },
            {
                "target_section": "PENGUKURAN HASIL UJIAN",
                "text": "Dua isu Major berkaitan pengiraan susut nilai aset telah diselesaikan sepenuhnya.",
            },
        ],
    )
    exp14 = krisa_server.export_krisa_doc(doc_id_14)
    assert exp14["exported"] is True, f"D14 export failed: {exp14}"
    # Filename deduplication check (no D14_D14_...)
    assert exp14["filename"].startswith("D14_Dokumen_Laporan_Ujian_Penerimaan")
    assert not exp14["filename"].startswith("D14_D14")

    doc14 = Document(str(official_store.resolve_export_file(exp14["filename"])))
    paras14 = [p.text.strip() for p in doc14.paragraphs if p.text.strip()]

    # Cover placeholder replaced
    assert "MyAset 2.0" in paras14
    assert not any("sertakan nama modul" in p.lower() for p in paras14)

    # D14 content placed under its own headings (NOT dumped after LESSON LEARNED)
    idx_ujian = paras14.index("UJIAN YANG DIJALANKAN")
    idx_ujian_body = paras14.index("Sesi UAT dan PAT dijalankan selama dua minggu bersama pengguna akhir.")
    idx_pengukuran = paras14.index("PENGUKURAN HASIL UJIAN")
    idx_pengukuran_body = paras14.index("Dua isu Major berkaitan pengiraan susut nilai aset telah diselesaikan sepenuhnya.")
    idx_lesson = paras14.index("LESSON LEARNED")
    assert idx_ujian < idx_ujian_body < idx_pengukuran < idx_pengukuran_body < idx_lesson

    # D14 5-column Pindaan Dokumen table column alignment
    pindaan14 = next(
        t for t in doc14.tables
        if len(t.columns) == 5 and "seksyen" in t.rows[0].cells[1].text.lower()
    )
    row1 = [c.text.strip() for c in pindaan14.rows[1].cells]
    assert row1 == [
        "1.0",
        "Keseluruhan",
        "Penyediaan draf awal dokumen",
        "22/12/2026",
        "Bahagian Pengurusan Maklumat",
    ]

    # 2. D16 5-column Pindaan Dokumen table column alignment
    init16 = krisa_server.init_krisa_doc(
        template_code="D16",
        doc_title="D16 - Dokumen Laporan Penamatan Ujian",
        project_name="MyAset 2.0",
        version="1.0",
        agency_name="Bahagian Pengurusan Maklumat, Kementerian Digital",
        doc_date="22/12/2026",
    )
    krisa_server.add_paragraph(
        doc_id=init16["doc_id"],
        text="Tiada lagi isu Critical atau Major yang tertunggak.",
        target_section="HASIL UJIAN",
    )
    exp16 = krisa_server.export_krisa_doc(init16["doc_id"])
    assert exp16["exported"] is True
    doc16 = Document(str(official_store.resolve_export_file(exp16["filename"])))
    pindaan16 = next(
        t for t in doc16.tables
        if len(t.columns) == 5 and "seksyen" in t.rows[0].cells[1].text.lower()
    )
    row1_16 = [c.text.strip() for c in pindaan16.rows[1].cells]
    assert row1_16 == [
        "1.0",
        "Keseluruhan",
        "Penyediaan draf awal dokumen",
        "22/12/2026",
        "Bahagian Pengurusan Maklumat",
    ]


def test_frontmatter_prioritization_and_example_block_stripping(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify core body sections come first across D05/D06/D10/D12, admin sections excluded, and examples stripped."""
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    frontmatter_set = {"definisi dan akronim", "akronim", "definisi", "sumber rujukan", "glosari", "keterangan dokumen"}
    admin_set = {
        "semakan dan pengesahan dokumen", "kawalan dokumen", "pindaan dokumen",
        "kandungan", "senarai gambarajah", "senarai jadual", "lampiran", "penerimaan sistem",
    }

    for code in ("D05", "D06", "D10", "D12", "D16", "D18"):
        master_path, _, _ = official_store.get_master_template_path(code)
        raw_secs = krisa_server.extract_available_sections(Document(str(master_path)))
        ordered = krisa_server.prioritize_sections_for_extraction(raw_secs)
        assert ordered, f"{code} returned no prioritized sections"
        assert ordered[0].lower() not in frontmatter_set, f"{code} front-matter appeared first: {ordered[:4]}"
        assert not (set(s.lower() for s in ordered) & admin_set), f"{code} leaked admin section: {ordered}"

    # D10: <Nyatakan ...> stripped when PIAWAIAN KOD SUMBER is populated
    d10_id = krisa_server.init_krisa_doc("D10", "Dokumentasi Kod Sumber MyAset 2.0", project_name="MyAset 2.0")["doc_id"]
    krisa_server.fill_krisa_sections(
        doc_id=d10_id,
        sections=[
            {"target_section": "SKOP DOKUMEN", "text": "Skop merangkumi kod sumber Angular, FastAPI Python, dan Java Spring Boot."},
            {"target_section": "PIAWAIAN KOD SUMBER", "text": "Empat ruang indentation, panjang baris maksimum 80 aksara, dan 20 peratus komen dalam baris."},
        ],
    )
    exp10 = krisa_server.export_krisa_doc(d10_id)
    assert exp10["exported"] is True
    doc10_text = "\n".join(p.text for p in Document(str(official_store.resolve_export_file(exp10["filename"]))).paragraphs)
    assert "<Nyatakan" not in doc10_text
    assert "80 aksara" in doc10_text

    # D12: 'Tempahan bilik mesyuarat' stripped when Item ujian is populated, and Penetapan Tahap Severity exposed
    init12 = krisa_server.init_krisa_doc("D12", "Pelan Induk Pengujian MyAset 2.0", project_name="MyAset 2.0")
    assert "Penetapan Tahap Severity" in init12["available_sections"]
    krisa_server.fill_krisa_sections(
        doc_id=init12["doc_id"],
        sections=[
            {"target_section": "Item ujian", "text": "Empat modul utama MyAset 2.0 termasuk Pendaftaran dan Peminjaman Aset."},
            {"target_section": "Penetapan Tahap Severity", "text": "Tahap 1 Critical atau blocker, Tahap 2 Major, dan Tahap 3 Minor."},
        ],
    )
    exp12 = krisa_server.export_krisa_doc(init12["doc_id"])
    assert exp12["exported"] is True
    doc12_text = "\n".join(p.text for p in Document(str(official_store.resolve_export_file(exp12["filename"]))).paragraphs)
    assert "Tempahan bilik mesyuarat" not in doc12_text
    assert "Tahap 1 Critical" in doc12_text

    # D17: 'diedarkan pada disket' stripped when Log Masuk Sistem is populated
    d17_id = krisa_server.init_krisa_doc("D17", "Manual Pengguna MyAset 2.0", project_name="MyAset 2.0")["doc_id"]
    krisa_server.add_paragraph(
        doc_id=d17_id,
        text="Pengguna log masuk melalui Single Sign-On rasmi agensi.",
        target_section="Log Masuk Sistem",
    )
    exp17 = krisa_server.export_krisa_doc(d17_id)
    assert exp17["exported"] is True
    doc17_text = "\n".join(p.text for p in Document(str(official_store.resolve_export_file(exp17["filename"]))).paragraphs)
    assert "diedarkan pada disket" not in doc17_text.lower()
    assert "Single Sign-On" in doc17_text


def test_empty_placeholder_table_removal_preserves_protected_tables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify empty placeholder tables are stripped under populated sections (D01, D11) while protected tables stay."""
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    # D11: populating Serahan removes its empty 5x4 placeholder table ('1.' + blank cells), keeps Semakan/Pengesahan
    d11_id = krisa_server.init_krisa_doc("D11", "Laporan Ujian Sistem MyAset 2.0", project_name="MyAset 2.0")["doc_id"]
    krisa_server.fill_krisa_sections(
        doc_id=d11_id,
        sections=[
            {
                "target_section": "Serahan",
                "text": "Sebanyak 250 kes ujian dijalankan dan lulus 100 peratus pada ujian semula.",
                "table": {
                    "caption": "Ringkasan Ujian Sistem",
                    "headers": ["Modul", "Status"],
                    "rows": [["Pendaftaran Aset", "Lulus 100%"]],
                },
            }
        ],
    )
    exp11 = krisa_server.export_krisa_doc(d11_id)
    assert exp11["exported"] is True
    doc11 = Document(str(official_store.resolve_export_file(exp11["filename"])))
    tbl_texts_11 = [" ".join(c.text.strip() for r in t.rows for c in r.cells) for t in doc11.tables]
    assert any("Disemak Oleh" in t for t in tbl_texts_11)
    assert any("Disahkan Oleh" in t for t in tbl_texts_11)
    assert any("Pendaftaran Aset" in t for t in tbl_texts_11)
    assert not any("Status Pengujian (Lulus/Gagal)" in t and "Pendaftaran Aset" not in t for t in tbl_texts_11)

    # D01: populating Pakej Kerja removes empty placeholder table, keeps Kawalan Dokumen & Semakan/Pengesahan
    d01_id = krisa_server.init_krisa_doc("D01", "Pelan Pembangunan Sistem MyAset 2.0", project_name="MyAset 2.0")["doc_id"]
    krisa_server.add_paragraph(
        doc_id=d01_id,
        text="Pakej kerja merangkumi empat modul utama sistem MyAset 2.0.",
        target_section="Pakej Kerja",
    )
    exp01 = krisa_server.export_krisa_doc(d01_id)
    assert exp01["exported"] is True
    doc01 = Document(str(official_store.resolve_export_file(exp01["filename"])))
    tbl_texts_01 = [" ".join(c.text.strip() for r in t.rows for c in r.cells) for t in doc01.tables]
    assert any("Disemak Oleh" in t for t in tbl_texts_01)
    assert any("Disahkan Oleh" in t for t in tbl_texts_01)
    assert any("Ringkasan Pindaan" in t for t in tbl_texts_01)

    # D18: PENERIMAAN SISTEM signature table remains intact
    d18_id = krisa_server.init_krisa_doc("D18", "Laporan Serahan Sistem MyAset 2.0", project_name="MyAset 2.0")["doc_id"]
    krisa_server.add_paragraph(
        doc_id=d18_id,
        text="Penjimatan kos penyelenggaraan sebanyak 30 peratus setahun.",
        target_section="PENJIMATAN",
    )
    exp18 = krisa_server.export_krisa_doc(d18_id)
    assert exp18["exported"] is True
    doc18 = Document(str(official_store.resolve_export_file(exp18["filename"])))
    tbl_texts_18 = [" ".join(c.text.strip() for r in t.rows for c in r.cells) for t in doc18.tables]
    assert any("TANDATANGAN" in t.upper() for t in tbl_texts_18)


def test_filename_dedup_acronym_glossary_and_new_dbp_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify filename deduplication, official acronym corrections, 15 new DBP terms, and date preposition fix."""
    from linter import auto_normalize_dbp

    # 1. Filename deduplication
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    init01 = krisa_server.init_krisa_doc(
        "D01",
        "D01 - Dokumen Pelan Pembangunan Sistem (PPS)",
        project_name="MyAset 2.0",
    )
    krisa_server.add_paragraph(init01["doc_id"], "Skop projek MyAset 2.0.", target_section="Skop Projek")
    exp01 = krisa_server.export_krisa_doc(init01["doc_id"])
    assert exp01["exported"] is True
    assert exp01["filename"].startswith("D01_Dokumen_Pelan_Pembangunan_Sistem_PPS_")
    assert not exp01["filename"].startswith("D01_D01")

    # 2. Official acronym mis-expansion corrections
    acr_in = (
        "Pemetaan mengikut Data Dictionary Standard Approach, integrasi Sistem Maklumat Rakyat "
        "dan Sistem Maklumat Kode Bajet, serta ujian pemboleh ubah."
    )
    acr_out, _ = auto_normalize_dbp(acr_in)
    assert "Data Dictionary Sektor Awam" in acr_out
    assert "Human Resource Management Information System (HRMIS)" in acr_out
    assert "Integrated Government Financial and Management Accounting System (iGFMAS)" in acr_out
    assert "Ujian Penerimaan Sementara" in acr_out

    # 3. All 15 new DBP normalizations + date preposition fix
    dbp_in = (
        "Arsitektur dan kode mengikut metode rasmi dengan komentar, keakuratan, bagian, kontak, "
        "penanganan ralat, mengevaluasi keperluan non-fungsional secara komplit, sejalan dengan "
        "jadual yang dimulai di 22 Disember 2026 dan diuktik berdasarkan tahap keparikan."
    )
    dbp_out, _ = auto_normalize_dbp(dbp_in)
    expected_terms = (
        "Arkitektur", "kod", "kaedah", "komen", "ketepatan", "bahagian", "hubungan",
        "pengendalian", "menilai", "bukan fungsian", "lengkap", "selari",
        "dimulakan", "pada 22 Disember 2026", "disahkan", "keterukan",
    )
    for term in expected_terms:
        assert term in dbp_out, f"Missing expected DBP term {term!r} in: {dbp_out!r}"
    assert "di 22 Disember 2026" not in dbp_out


def test_d14_keterangan_dokumen_frontmatter_stop_guard_and_hambatan_dbp(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    """Verify filling Keterangan Dokumen in D14 stops before admin tables/labels and normalizes faktor hambatan."""
    from linter import auto_normalize_dbp

    # 1. DBP additions: faktor hambatan -> faktor penghalang, hambatan -> halangan
    out_dbp, _ = auto_normalize_dbp("Faktor hambatan utama serta hambatan teknikal telah dikenal pasti.")
    assert "Faktor penghalang utama" in out_dbp
    assert "halangan teknikal" in out_dbp
    assert "hambatan" not in out_dbp.lower()

    # 2. D14 Keterangan Dokumen front-matter stop-guard
    official_store = KrisaTemplateStore(
        templates_dir=KRISA_DIR / "templates",
        sessions_dir=tmp_path / "sessions",
        exports_dir=tmp_path / "exports",
    )
    monkeypatch.setattr(krisa_server, "store", official_store)
    monkeypatch.setenv("RSI_SERVICE_URL", "http://127.0.0.1:19999")

    init14 = krisa_server.init_krisa_doc(
        template_code="D14",
        doc_title="D14 - Dokumen Laporan Ujian Penerimaan (UAT/PAT)",
        project_name="MyAset 2.0",
        version="1.0",
        agency_name="Bahagian Pengurusan Maklumat, Kementerian Digital",
        doc_date="22/12/2026",
    )
    doc_id = init14["doc_id"]
    ket_text = "Dokumen ini merekodkan keputusan rasmi UAT dan PAT bagi sistem MyAset 2.0."
    ujian_text = "Sesi UAT dan PAT dijalankan selama dua minggu bersama pengguna akhir."

    krisa_server.fill_krisa_sections(
        doc_id=doc_id,
        sections=[
            {"target_section": "Keterangan Dokumen", "text": ket_text},
            {"target_section": "UJIAN YANG DIJALANKAN", "text": ujian_text},
        ],
    )
    exp = krisa_server.export_krisa_doc(doc_id)
    assert exp["exported"] is True, f"D14 export failed: {exp}"

    doc14 = Document(str(official_store.resolve_export_file(exp["filename"])))
    paras = [p.text.strip() for p in doc14.paragraphs if p.text.strip()]
    paras_low = [p.lower() for p in paras]

    # All 6 administrative front-matter labels must be preserved intact
    for label in (
        "dokumen disemak oleh",
        "dokumen disahkan oleh",
        "pindaan dokumen",
        "kandungan",
        "senarai gambarajah",
        "senarai jadual",
    ):
        assert label in paras_low, f"Front-matter label {label!r} was stripped!"

    # Keterangan Dokumen text must appear immediately after Keterangan Dokumen and BEFORE DOKUMEN DISEMAK OLEH / Pindaan Dokumen
    idx_ket_hdr = paras_low.index("keterangan dokumen")
    idx_ket_body = paras.index(ket_text)
    idx_disemak = paras_low.index("dokumen disemak oleh")
    idx_pindaan = paras_low.index("pindaan dokumen")
    idx_ujian = paras_low.index("ujian yang dijalankan")
    idx_ujian_body = paras.index(ujian_text)

    assert idx_ket_hdr < idx_ket_body < idx_disemak < idx_pindaan < idx_ujian < idx_ujian_body
