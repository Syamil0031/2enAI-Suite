"""
KRISA MCP Microservice (:8003, CPU-Only).

Exposes exactly 8 compact restricted semantic tools over FastMCP (streamable-http at /mcp),
plus GET /health and GET /api/v1/krisa/files/{filename} for downloading exported artifacts.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastmcp import FastMCP

from linter import lint_krisa_document
from template_store import KrisaTemplateStore
from xml_cloner import (
    _strip_caption_prefix,
    add_styled_heading,
    add_styled_paragraph,
    auto_heal_document,
    clone_and_fill_table as _xml_clone_table,
    clone_and_insert_figure as _xml_clone_figure,
    find_existing_section_heading,
    strip_prototype_blocks,
    verify_docx_xml_integrity,
)

SERVICE_VERSION = "1.0.0"

store = KrisaTemplateStore()
_session_lock = threading.Lock()
_word_com_lock = threading.Lock()


def _wait_for_session(doc_id: str = "latest", timeout_s: float = 1.5, poll_s: float = 0.05) -> None:
    """Wait briefly if a content tool arrives milliseconds before init_krisa_doc finishes in a parallel batch."""
    if store.latest_doc_id is not None:
        return
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if store.latest_doc_id is not None:
            return
        time.sleep(poll_s)


def _public_base_url() -> str:
    return os.environ.get("PUBLIC_KRISA_BASE_URL", "http://localhost:8003").strip().rstrip("/")


def _rsi_service_url() -> str:
    return os.environ.get("RSI_SERVICE_URL", "http://127.0.0.1:8002").strip().rstrip("/")


def _convert_docx_to_pdf_soffice(docx_path: Path, out_dir: Path) -> Optional[Path]:
    """Optional LibreOffice headless PDF export if soffice is installed."""
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return None
    try:
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(docx_path)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=60,
        )
        pdf_path = out_dir / f"{docx_path.stem}.pdf"
        return pdf_path if pdf_path.is_file() and pdf_path.stat().st_size > 0 else None
    except Exception:
        return None


def _convert_docx_to_pdf_word_com(docx_path: Path, out_dir: Path) -> Optional[Path]:
    """Windows Microsoft Word COM PDF export fallback (used when LibreOffice is absent)."""
    if os.name != "nt":
        return None
    pdf_path = (out_dir / f"{docx_path.stem}.pdf").resolve()
    with _word_com_lock:
        pythoncom = None
        word = None
        doc = None
        try:
            import pythoncom as _pythoncom  # type: ignore
            import win32com.client  # type: ignore

            pythoncom = _pythoncom
            pythoncom.CoInitialize()
            word = win32com.client.DispatchEx("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            doc = word.Documents.Open(str(docx_path.resolve()), ReadOnly=True)
            doc.SaveAs(str(pdf_path), FileFormat=17)  # 17 = wdFormatPDF
            return pdf_path if pdf_path.is_file() and pdf_path.stat().st_size > 0 else None
        except Exception:
            return None
        finally:
            try:
                if doc is not None:
                    doc.Close(False)
            except Exception:
                pass
            try:
                if word is not None:
                    word.Quit()
            except Exception:
                pass
            try:
                if pythoncom is not None:
                    pythoncom.CoUninitialize()
            except Exception:
                pass


def _convert_docx_to_pdf_hybrid(docx_path: Path, out_dir: Path) -> Optional[Path]:
    """Best-effort DOCX->PDF conversion (LibreOffice headless -> Windows Word COM)."""
    if os.environ.get("KRISA_SKIP_PDF_EXPORT") == "1":
        return None
    pdf_path = _convert_docx_to_pdf_soffice(docx_path, out_dir)
    if pdf_path is not None:
        return pdf_path
    return _convert_docx_to_pdf_word_com(docx_path, out_dir)


# ---------------------------------------------------------------------------
# Exactly 8 Compact Restricted KRISA MCP Tools (optimized for qwen3:4b)
# ---------------------------------------------------------------------------


def list_krisa_templates() -> Dict[str, Any]:
    """List official KRISA master templates (BRS, SRS, SDS, UAT_FAT, KERTAS_KERJA)."""
    return {
        "templates": store.list_templates(),
    }


def init_krisa_doc(
    template_code: str,
    doc_title: str,
    project_name: str = "",
    version: str = "1.0",
    agency_name: str = "2en Apps Sdn Bhd",
    doc_date: str = "",
) -> Dict[str, Any]:
    """Create a KRISA working document, auto-fill JDN cover & Kawalan Dokumen, and return doc_id + available_sections. doc_date: Optional DD/MM/YYYY; leave empty to use today's date."""
    with _session_lock:
        session = store.init_session(
            template_code=template_code,
            doc_title=doc_title,
            project_name=project_name,
            version=version,
            agency_name=agency_name,
            doc_date=doc_date,
        )
    return {
        "doc_id": session.doc_id,
        "resolved_doc_id": session.doc_id,
        "template_code": session.template_code,
        "doc_title": session.doc_title,
        "project_name": session.project_name,
        "version": session.version,
        "agency_name": session.agency_name,
        "doc_date": session.doc_date,
        "available_sections": session.available_sections,
        "allowed_heading_levels": [1, 2, 3],
        "allowed_paragraph_roles": ["body", "bullet", "note"],
    }


def add_heading(
    doc_id: str = "latest",
    level: int = 1,
    text: str = "",
    target_section: str = "",
) -> Dict[str, Any]:
    """Add a styled KRISA heading (level 1-3, no manual numbering). On official JDN templates, focuses an existing matching section instead of duplicating it. doc_id defaults to 'latest'."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        if session.is_official and str(text or "").strip():
            existing_sec = find_existing_section_heading(session.working_path, text)
            if existing_sec:
                session.last_target_section = existing_sec
                return {
                    "status": "focused_existing_section",
                    "target_section": existing_sec,
                    "doc_id": session.doc_id,
                    "resolved_doc_id": session.doc_id,
                }
        eff_section = str(target_section or "").strip() or session.last_target_section
        res = add_styled_heading(
            session.working_path,
            level=level,
            text=text,
            target_section=eff_section,
        )
        if str(target_section or "").strip():
            session.last_target_section = str(target_section).strip()
    return {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **res}


def add_paragraph(
    doc_id: str = "latest",
    text: str = "",
    style_role: str = "body",
    target_section: str = "",
) -> Dict[str, Any]:
    """Add a styled KRISA paragraph (body/bullet/note) in-place under target_section (matching available_sections). doc_id defaults to 'latest'."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        eff_section = str(target_section or "").strip() or session.last_target_section
        res = add_styled_paragraph(
            session.working_path,
            text=text,
            style_role=style_role,
            target_section=eff_section,
        )
        if str(target_section or "").strip():
            session.last_target_section = str(target_section).strip()
    return {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **res}


def clone_and_fill_table(
    doc_id: str = "latest",
    caption: str = "",
    headers: Optional[List[str]] = None,
    rows: Optional[List[List[str]]] = None,
    target_section: str = "",
) -> Dict[str, Any]:
    """Clone KRISA table XML with Jadual caption above it, inserted in-place under target_section (matching available_sections). doc_id defaults to 'latest'."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        raw_target = str(target_section or "").strip()
        if not raw_target and session.is_official and str(caption or "").strip():
            clean_cap = _strip_caption_prefix(caption, kind="table")
            cap_matched = find_existing_section_heading(session.working_path, clean_cap)
            if cap_matched:
                raw_target = cap_matched
        eff_section = raw_target or session.last_target_section
        session.table_count += 1
        res = _xml_clone_table(
            session.working_path,
            caption=caption,
            headers=headers or [],
            rows=rows or [],
            table_number=session.table_count,
            target_section=eff_section,
        )
        if raw_target:
            session.last_target_section = raw_target
    return {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **res}


def clone_and_insert_figure(
    doc_id: str = "latest",
    caption: str = "",
    image_path: str = "",
    description: str = "",
    target_section: str = "",
) -> Dict[str, Any]:
    """Clone KRISA figure block XML with Rajah caption below it, inserted in-place under target_section. doc_id defaults to 'latest'."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        raw_target = str(target_section or "").strip()
        if not raw_target and session.is_official and str(caption or "").strip():
            clean_cap = _strip_caption_prefix(caption, kind="figure")
            cap_matched = find_existing_section_heading(session.working_path, clean_cap)
            if cap_matched:
                raw_target = cap_matched
        eff_section = raw_target or session.last_target_section
        session.figure_count += 1
        res = _xml_clone_figure(
            session.working_path,
            caption=caption,
            figure_number=session.figure_count,
            image_path=image_path,
            description=description,
            target_section=eff_section,
        )
        if raw_target:
            session.last_target_section = raw_target
    return {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **res}


def validate_krisa_doc(doc_id: str = "latest") -> Dict[str, Any]:
    """Run KRISA compliance linter (styles, overrides, captions, headings, placeholders, DBP). doc_id defaults to 'latest'."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        result = lint_krisa_document(
            session.working_path,
            rsi_service_url=_rsi_service_url(),
            baseline_body_count=session.baseline_body_count,
        )
    return {"doc_id": session.doc_id, "resolved_doc_id": session.doc_id, **result}


def export_krisa_doc(
    doc_id: str = "latest",
    export_pdf: bool = False,
    auto_fix: bool = True,
) -> Dict[str, Any]:
    """Auto-heal empty headings/DBP terms, validate, and export the official KRISA .docx document (.docx-only by default). Output the returned markdown_response verbatim (zero emojis, zero filler). doc_id defaults to 'latest'."""
    _wait_for_session(doc_id)
    with _session_lock:
        session = store.get_session(doc_id)
        heal_info: Dict[str, Any] = {"pruned_empty_headings": [], "dbp_fixes": []}
        if auto_fix:
            heal_info = auto_heal_document(
                session.working_path,
                baseline_body_count=session.baseline_body_count,
            )
        lint_result = lint_krisa_document(
            session.working_path,
            rsi_service_url=_rsi_service_url(),
            baseline_body_count=session.baseline_body_count,
        )
        if not lint_result["passed"]:
            return {
                "exported": False,
                "blocked": True,
                "doc_id": session.doc_id,
                "resolved_doc_id": session.doc_id,
                "message": "Eksport disekat kerana dokumen gagal semakan pematuhan KRISA.",
                "auto_healed": heal_info,
                "lint_summary": lint_result,
            }

        export_docx = store.make_export_path(session, ext=".docx")
        strip_prototype_blocks(session.working_path, output_path=export_docx)
        integrity_errors = verify_docx_xml_integrity(
            export_docx,
            is_official=session.is_official,
            auto_repair=True,
        )
        if integrity_errors:
            return {
                "exported": False,
                "blocked": True,
                "doc_id": session.doc_id,
                "resolved_doc_id": session.doc_id,
                "message": "Eksport disekat kerana semakan integriti OOXML gagal.",
                "integrity_errors": integrity_errors,
                "auto_healed": heal_info,
                "lint_summary": lint_result,
            }

        base = _public_base_url()
        docx_url = f"{base}/api/v1/krisa/files/{export_docx.name}"
        pdf_filename: Optional[str] = None
        pdf_url: Optional[str] = None

        if export_pdf:
            pdf_path = _convert_docx_to_pdf_hybrid(export_docx, store.exports_dir)
            if pdf_path is not None:
                pdf_filename = pdf_path.name
                pdf_url = f"{base}/api/v1/krisa/files/{pdf_path.name}"

        clean_title = (session.doc_title or f"DOKUMEN KRISA {session.template_code}").strip().upper()
        proj_label = session.project_name or session.doc_title
        summary_text = (
            f"Dokumen rasmi KRISA ({session.template_code}) bagi {proj_label} "
            f"(Versi {session.version}, {session.agency_name}) telah dijana mengikut piawaian JDN "
            f"dan lulus semakan pematuhan struktur serta istilah Bahasa Melayu DBP."
        )

        md_lines = [f"**{clean_title}**", "", summary_text, ""]
        if pdf_url:
            md_lines.append(f"- **[Muat Turun PDF Rasmi KRISA]({pdf_url})**")
        md_lines.append(f"- **[Muat Turun Dokumen Word (.docx)]({docx_url})**")
        markdown_response = "\n".join(md_lines)

        payload: Dict[str, Any] = {
            "exported": True,
            "blocked": False,
            "doc_id": session.doc_id,
            "resolved_doc_id": session.doc_id,
            "title": clean_title,
            "summary": summary_text,
            "filename": export_docx.name,
            "download_url": docx_url,
            "docx_filename": export_docx.name,
            "docx_download_url": docx_url,
            "pdf_filename": pdf_filename,
            "pdf_download_url": pdf_url,
            "markdown_response": markdown_response,
            "auto_healed": heal_info,
            "lint_summary": lint_result,
        }

    return payload


KRISA_TOOL_FUNCTIONS = (
    list_krisa_templates,
    init_krisa_doc,
    add_heading,
    add_paragraph,
    clone_and_fill_table,
    clone_and_insert_figure,
    validate_krisa_doc,
    export_krisa_doc,
)


def build_mcp_server() -> FastMCP:
    mcp_server = FastMCP(
        name="krisa_mcp",
        instructions=(
            "Restricted KRISA government document builder. "
            "Always init_krisa_doc, add headings/paragraphs/tables/figures, "
            "validate_krisa_doc, then export_krisa_doc."
        ),
    )
    for fn in KRISA_TOOL_FUNCTIONS:
        mcp_server.tool()(fn)
    return mcp_server


mcp = build_mcp_server()


def create_app() -> FastAPI:
    mcp_asgi = mcp.http_app(path="/")

    fastapi_app = FastAPI(
        title="KRISA MCP Microservice",
        description="CPU-only FastMCP (streamable-http) server for KRISA government documents.",
        version=SERVICE_VERSION,
        lifespan=mcp_asgi.lifespan,
    )

    fastapi_app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @fastapi_app.get("/health")
    def health() -> Dict[str, Any]:
        return {
            "status": "ok",
            "service": "krisa-mcp-service",
            "version": SERVICE_VERSION,
            "tools_count": len(KRISA_TOOL_FUNCTIONS),
            "templates_available": len(store.list_templates()),
            "rsi_service_url": _rsi_service_url(),
        }

    @fastapi_app.get("/api/v1/krisa/files/{filename}")
    def download_krisa_file(filename: str, inline: int = 0):
        file_path = store.resolve_export_file(filename)
        if file_path is None:
            raise HTTPException(status_code=404, detail=f"Fail '{filename}' tidak dijumpai.")
        is_pdf = file_path.suffix.lower() == ".pdf"
        media_type = (
            "application/pdf"
            if is_pdf
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
        if is_pdf and inline == 1:
            return FileResponse(
                path=str(file_path),
                media_type=media_type,
                headers={
                    "Content-Disposition": f'inline; filename="{file_path.name}"',
                    "Cache-Control": "public, max-age=300",
                },
            )
        return FileResponse(path=str(file_path), filename=file_path.name, media_type=media_type)

    fastapi_app.mount("/mcp", mcp_asgi)
    return fastapi_app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("KRISA_PORT", "8003"))
    uvicorn.run("server:app", host="0.0.0.0", port=port, reload=False)
