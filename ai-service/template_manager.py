"""
Dynamic Meeting Minutes Template Manager.

Stores uploaded .docx Jinja2 templates under ai-service/templates/uploaded/,
cached visual previews under ai-service/templates/previews/,
and tracks metadata + auto-detected placeholders in SQLite.
"""

from __future__ import annotations

import contextlib
import io
import json
import logging
import os
import re
import sqlite3
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from docxtpl import DocxTemplate

logger = logging.getLogger("2enai.template_manager")

MAX_TEMPLATE_SIZE_BYTES = 15 * 1024 * 1024  # 15 MB

VALID_CATEGORIES = (
    "Minit Mesyuarat",
    "Memo Rasmi",
    "Laporan",
    "Dokumen KRISA",
    "Lain-lain",
)

DEFAULT_TEMPLATE_ENTRY: Dict[str, Any] = {
    "id": "default",
    "name": "Default SV / DBP Official Format",
    "use_case_code": "SV_DBP_DEFAULT",
    "category": "Minit Mesyuarat",
    "uploaded_by_role": "system",
    "file_size_bytes": 0,
    "docx_file_path": None,
    "fields_schema": [
        "tajuk_mesyuarat",
        "tarikh_masa",
        "tempat_platform",
        "pengerusi_kehadiran",
        "fokus_mesyuarat",
        "ucapan_pengerusi",
        "perkara_dibincangkan",
        "keputusan_mesyuarat",
        "tindakan_susulan",
        "penutup",
    ],
    "is_default": True,
    "has_preview_pdf": False,
    "has_preview_png": False,
    "created_at": "built-in",
}


class TemplateValidationError(Exception):
    """Raised when an uploaded template fails security or format validation."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def normalize_category(category: Optional[str]) -> str:
    """Normalize category to one of the supported values, defaulting to 'Minit Mesyuarat'."""
    raw = (category or "").strip()
    if raw in VALID_CATEGORIES:
        return raw
    for valid in VALID_CATEGORIES:
        if raw.lower() == valid.lower():
            return valid
    return "Minit Mesyuarat"


def validate_template_filename(filename: Optional[str]) -> str:
    """
    Strictly validate an uploaded template filename.
    - Blocks path traversal (.., /, \\, null bytes, drive letters) with HTTP 403.
    - Requires .docx extension (HTTP 400).
    Returns a safe sanitized basename.
    """
    if not filename or not isinstance(filename, str):
        raise TemplateValidationError("Nama fail templat tidak sah.", status_code=400)

    raw = filename.strip()
    if (
        "\x00" in raw
        or ".." in raw
        or "/" in raw
        or "\\" in raw
        or ":" in raw
    ):
        raise TemplateValidationError(
            "Path traversal atau aksara laluan tidak dibenarkan dalam nama fail.",
            status_code=403,
        )

    if not raw.lower().endswith(".docx"):
        raise TemplateValidationError(
            "Hanya fail Microsoft Word (.docx) yang dibenarkan.",
            status_code=400,
        )

    stem = Path(raw).stem
    safe_stem = re.sub(r"[^A-Za-z0-9._\- ]+", "_", stem).strip(" ._")
    if not safe_stem:
        safe_stem = "template"
    return f"{safe_stem}.docx"


def validate_template_bytes(content: bytes) -> None:
    """Validate template file size and valid .docx ZIP archive structure."""
    if not content:
        raise TemplateValidationError("Fail templat kosong.", status_code=400)
    if len(content) > MAX_TEMPLATE_SIZE_BYTES:
        raise TemplateValidationError(
            f"Saiz fail melebihi had maksimum 15MB ({len(content)} bait).",
            status_code=400,
        )
    # .docx files are ZIP archives starting with PK\x03\x04
    if not content[:4].startswith(b"PK\x03\x04"):
        raise TemplateValidationError(
            "Fail yang dimuat naik bukan arkib .docx yang sah.",
            status_code=400,
        )
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            names = set(zf.namelist())
            if "word/document.xml" not in names:
                raise TemplateValidationError(
                    "Fail .docx tidak mengandungi struktur 'word/document.xml' yang sah.",
                    status_code=400,
                )
    except TemplateValidationError:
        raise
    except Exception as exc:
        raise TemplateValidationError(
            f"Arkib .docx rosak atau tidak sah: {exc}",
            status_code=400,
        ) from exc


def extract_template_variables(docx_path: str) -> List[str]:
    """Inspect a .docx file with docxtpl and return sorted undeclared Jinja2 variables."""
    tpl = DocxTemplate(docx_path)
    undeclared = tpl.get_undeclared_template_variables()
    return sorted(str(v) for v in undeclared if v)


def _render_pdf_page1_thumbnail(pdf_path: Path, png_path: Path, max_width: int = 480) -> bool:
    """
    Render page 1 of a PDF to a lightweight PNG thumbnail (max width ~480px).
    Tries pypdfium2 + PIL first, then falls back to PyMuPDF (pymupdf/fitz).
    Never raises — returns True on success, False otherwise.
    """
    if not pdf_path.is_file() or pdf_path.stat().st_size <= 0:
        return False
    png_path.parent.mkdir(parents=True, exist_ok=True)

    # Strategy 1: pypdfium2 + PIL
    try:
        import pypdfium2 as pdfium  # type: ignore
        from PIL import Image  # type: ignore

        pdf = pdfium.PdfDocument(str(pdf_path))
        try:
            if len(pdf) > 0:
                page = pdf[0]
                bitmap = page.render(scale=1.5)
                pil_img = bitmap.to_pil()
                if pil_img.width > max_width:
                    ratio = max_width / float(pil_img.width)
                    new_h = max(1, int(pil_img.height * ratio))
                    pil_img = pil_img.resize((max_width, new_h), Image.Resampling.LANCZOS)
                pil_img.save(str(png_path), format="PNG", optimize=True)
                if png_path.is_file() and png_path.stat().st_size > 0:
                    return True
        finally:
            pdf.close()
    except Exception:
        pass

    # Strategy 2: PyMuPDF (pymupdf)
    try:
        import pymupdf  # type: ignore

        doc = pymupdf.open(str(pdf_path))
        try:
            if len(doc) > 0:
                page = doc[0]
                rect = page.rect
                scale = min(1.5, max_width / float(rect.width)) if rect.width > 0 else 1.0
                pix = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                pix.save(str(png_path))
                if png_path.is_file() and png_path.stat().st_size > 0:
                    return True
        finally:
            doc.close()
    except Exception:
        pass

    return False


class TemplateManager:
    """Manages custom .docx templates on disk, cached previews, and metadata in SQLite."""

    def __init__(
        self,
        upload_dir: Optional[str] = None,
        db_path: Optional[str] = None,
        preview_dir: Optional[str] = None,
    ):
        base_dir = Path(__file__).resolve().parent
        self.upload_dir = Path(upload_dir) if upload_dir else (base_dir / "templates" / "uploaded")
        self.preview_dir = Path(preview_dir) if preview_dir else (base_dir / "templates" / "previews")
        self.db_path = Path(db_path) if db_path else (base_dir / "data" / "templates.db")
        self.upload_dir.mkdir(parents=True, exist_ok=True)
        self.preview_dir.mkdir(parents=True, exist_ok=True)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextlib.contextmanager
    def _connect(self):
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS document_templates (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    use_case_code TEXT NOT NULL DEFAULT 'CUSTOM',
                    docx_file_path TEXT NOT NULL,
                    fields_schema TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Minit Mesyuarat',
                    uploaded_by_role TEXT NOT NULL DEFAULT 'system',
                    file_size_bytes INTEGER NOT NULL DEFAULT 0,
                    is_default INTEGER NOT NULL DEFAULT 0
                )
                """
            )
            # Backwards-compatible migration for existing SQLite databases
            existing_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(document_templates)").fetchall()
            }
            migrations = [
                ("category", "TEXT NOT NULL DEFAULT 'Minit Mesyuarat'"),
                ("uploaded_by_role", "TEXT NOT NULL DEFAULT 'system'"),
                ("file_size_bytes", "INTEGER NOT NULL DEFAULT 0"),
                ("is_default", "INTEGER NOT NULL DEFAULT 0"),
            ]
            for col_name, col_def in migrations:
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE document_templates ADD COLUMN {col_name} {col_def}")
            conn.commit()

    def preview_pdf_path(self, template_id: str) -> Path:
        return (self.preview_dir / f"{template_id}.pdf").resolve()

    def preview_png_path(self, template_id: str) -> Path:
        return (self.preview_dir / f"{template_id}.png").resolve()

    def _row_to_dict(self, row: sqlite3.Row) -> Dict[str, Any]:
        keys = set(row.keys())
        try:
            fields_schema = json.loads(row["fields_schema"] or "[]")
        except Exception:
            fields_schema = []
        tpl_id = row["id"]
        docx_path = row["docx_file_path"]
        file_size = int(row["file_size_bytes"]) if "file_size_bytes" in keys and row["file_size_bytes"] else 0
        if file_size <= 0 and docx_path:
            try:
                p = Path(docx_path)
                if p.is_file():
                    file_size = p.stat().st_size
            except OSError:
                pass
        pdf_p = self.preview_pdf_path(tpl_id)
        png_p = self.preview_png_path(tpl_id)
        return {
            "id": tpl_id,
            "name": row["name"],
            "use_case_code": row["use_case_code"],
            "category": normalize_category(row["category"] if "category" in keys else None),
            "uploaded_by_role": (row["uploaded_by_role"] if "uploaded_by_role" in keys and row["uploaded_by_role"] else "system"),
            "file_size_bytes": file_size,
            "docx_file_path": docx_path,
            "fields_schema": fields_schema,
            "is_default": bool(row["is_default"]) if "is_default" in keys else False,
            "has_preview_pdf": pdf_p.is_file() and pdf_p.stat().st_size > 0,
            "has_preview_png": png_p.is_file() and png_p.stat().st_size > 0,
            "created_at": row["created_at"],
        }

    def _render_docx_reportlab_preview(self, docx_path: str, pdf_path: Path) -> bool:
        """
        Lightweight ReportLab fallback preview renderer for .docx templates
        when both MS Word COM and LibreOffice are unavailable.
        """
        try:
            from docx import Document as DocxDocument
            from reportlab.lib.pagesizes import A4
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
            from xml.sax.saxutils import escape

            doc = DocxDocument(docx_path)
            pdf_path.parent.mkdir(parents=True, exist_ok=True)
            styles = getSampleStyleSheet()
            story = []
            for p in doc.paragraphs:
                txt = (p.text or "").strip()
                if not txt:
                    continue
                style_name = "Heading2" if (p.style and "heading" in (p.style.name or "").lower()) else "Normal"
                story.append(Paragraph(escape(txt), styles[style_name]))
                story.append(Spacer(1, 6))
            for tbl in doc.tables:
                for row in tbl.rows:
                    cells = [escape((c.text or "").strip()) for c in row.cells]
                    line = " | ".join(c for c in cells if c)
                    if line:
                        story.append(Paragraph(line, styles["Normal"]))
                        story.append(Spacer(1, 4))
            if not story:
                story.append(Paragraph(escape(Path(docx_path).name), styles["Heading2"]))
            rl_doc = SimpleDocTemplate(str(pdf_path), pagesize=A4)
            rl_doc.build(story)
            return pdf_path.is_file() and pdf_path.stat().st_size > 0
        except Exception as exc:
            logger.warning("ReportLab fallback preview failed for %s: %s", docx_path, exc)
            return False

    def generate_cached_preview(self, template_id: str, docx_path: str) -> Tuple[bool, bool]:
        """
        Best-effort generation of cached preview PDF (under Word COM lock, with ReportLab fallback)
        + page-1 PNG thumbnail. Never raises — returns (has_pdf, has_png).
        """
        pdf_p = self.preview_pdf_path(template_id)
        png_p = self.preview_png_path(template_id)
        has_pdf = False
        has_png = False
        try:
            from template_renderer import convert_docx_to_pdf_hybrid

            converted, _backend = convert_docx_to_pdf_hybrid(docx_path, str(pdf_p))
            if converted and pdf_p.is_file() and pdf_p.stat().st_size > 0:
                has_pdf = True
            else:
                has_pdf = self._render_docx_reportlab_preview(docx_path, pdf_p)
            if has_pdf:
                has_png = _render_pdf_page1_thumbnail(pdf_p, png_p, max_width=480)
        except Exception as exc:
            logger.warning("Cached preview generation skipped for %s: %s", template_id, exc)
        return has_pdf, has_png

    def ensure_preview_pdf(self, template_id: str) -> Optional[Path]:
        """Return cached preview PDF path, generating it once under the Word COM lock if missing."""
        record = self.get_template(template_id)
        if not record or not record.get("docx_file_path"):
            return None
        pdf_p = self.preview_pdf_path(template_id)
        if pdf_p.is_file() and pdf_p.stat().st_size > 0:
            return pdf_p
        has_pdf, _ = self.generate_cached_preview(template_id, record["docx_file_path"])
        return pdf_p if has_pdf and pdf_p.is_file() else None

    def save_uploaded_template(
        self,
        filename: str,
        content: bytes,
        name: Optional[str] = None,
        use_case_code: Optional[str] = None,
        category: Optional[str] = None,
        uploaded_by_role: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Validate, save to disk, inspect Jinja2 placeholders, generate cached preview, and persist metadata."""
        safe_filename = validate_template_filename(filename)
        validate_template_bytes(content)

        template_id = f"tpl_{uuid.uuid4().hex[:12]}"
        stored_name = f"{template_id}_{safe_filename}"
        dest_path = (self.upload_dir / stored_name).resolve()

        # Defense-in-depth containment check
        if self.upload_dir.resolve() not in dest_path.parents:
            raise TemplateValidationError(
                "Laluan destinasi templat tidak sah.",
                status_code=403,
            )

        dest_path.write_bytes(content)
        try:
            fields_schema = extract_template_variables(str(dest_path))
        except Exception as exc:
            try:
                dest_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise TemplateValidationError(
                f"Gagal membaca templat .docx dengan docxtpl: {exc}",
                status_code=400,
            ) from exc

        display_name = (name or "").strip() or Path(safe_filename).stem
        clean_code = re.sub(r"[^A-Za-z0-9_\-]+", "_", (use_case_code or "CUSTOM").strip()).upper() or "CUSTOM"
        clean_category = normalize_category(category)
        clean_role = (uploaded_by_role or "system").strip().lower() or "system"
        file_size_bytes = len(content)
        created_at = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO document_templates (
                    id, name, use_case_code, docx_file_path, fields_schema, created_at,
                    category, uploaded_by_role, file_size_bytes, is_default
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    template_id,
                    display_name,
                    clean_code,
                    str(dest_path),
                    json.dumps(fields_schema, ensure_ascii=False),
                    created_at,
                    clean_category,
                    clean_role,
                    file_size_bytes,
                ),
            )
            conn.commit()

        # Best-effort cached preview generation (never fails upload)
        has_pdf, has_png = self.generate_cached_preview(template_id, str(dest_path))

        logger.info(
            "Saved custom template id=%s name=%r category=%r vars=%d pdf=%s png=%s path=%s",
            template_id,
            display_name,
            clean_category,
            len(fields_schema),
            has_pdf,
            has_png,
            dest_path,
        )
        return {
            "id": template_id,
            "name": display_name,
            "use_case_code": clean_code,
            "category": clean_category,
            "uploaded_by_role": clean_role,
            "file_size_bytes": file_size_bytes,
            "docx_file_path": str(dest_path),
            "fields_schema": fields_schema,
            "is_default": False,
            "has_preview_pdf": has_pdf,
            "has_preview_png": has_png,
            "created_at": created_at,
        }

    def list_templates(self) -> List[Dict[str, Any]]:
        """List built-in default template plus all registered custom templates."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, use_case_code, docx_file_path, fields_schema, created_at, "
                "category, uploaded_by_role, file_size_bytes, is_default "
                "FROM document_templates ORDER BY created_at DESC"
            ).fetchall()
        custom_list = [self._row_to_dict(row) for row in rows]
        has_custom_default = any(item.get("is_default") for item in custom_list)
        default_entry = dict(DEFAULT_TEMPLATE_ENTRY)
        default_entry["is_default"] = not has_custom_default
        return [default_entry] + custom_list

    def get_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve a single template record by ID."""
        if not template_id or template_id == "default":
            with self._connect() as conn:
                row = conn.execute(
                    "SELECT COUNT(1) AS cnt FROM document_templates WHERE is_default = 1"
                ).fetchone()
            default_entry = dict(DEFAULT_TEMPLATE_ENTRY)
            default_entry["is_default"] = not (row and int(row["cnt"]) > 0)
            return default_entry
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, use_case_code, docx_file_path, fields_schema, created_at, "
                "category, uploaded_by_role, file_size_bytes, is_default "
                "FROM document_templates WHERE id = ?",
                (template_id,),
            ).fetchone()
        return self._row_to_dict(row) if row else None

    def set_default_template(self, template_id: str) -> Optional[Dict[str, Any]]:
        """Mark a template (or built-in 'default') as the active default template."""
        if template_id and (".." in template_id or "/" in template_id or "\\" in template_id):
            raise TemplateValidationError("ID templat tidak sah.", status_code=403)
        if not template_id or template_id == "default":
            with self._connect() as conn:
                conn.execute("UPDATE document_templates SET is_default = 0")
                conn.commit()
            return self.get_template("default")

        existing = self.get_template(template_id)
        if not existing:
            return None
        with self._connect() as conn:
            conn.execute("UPDATE document_templates SET is_default = 0")
            conn.execute("UPDATE document_templates SET is_default = 1 WHERE id = ?", (template_id,))
            conn.commit()
        return self.get_template(template_id)

    def delete_template(self, template_id: str) -> bool:
        """Delete a custom template record, its stored .docx file, and cached previews."""
        if not template_id or template_id == "default":
            raise TemplateValidationError(
                "Templat lalai (default) tidak boleh dipadam.",
                status_code=400,
            )
        if ".." in template_id or "/" in template_id or "\\" in template_id:
            raise TemplateValidationError("ID templat tidak sah.", status_code=403)

        record = self.get_template(template_id)
        if not record:
            return False

        file_path = record.get("docx_file_path")
        with self._connect() as conn:
            conn.execute("DELETE FROM document_templates WHERE id = ?", (template_id,))
            conn.commit()

        if file_path:
            try:
                p = Path(file_path).resolve()
                if self.upload_dir.resolve() in p.parents and p.is_file():
                    p.unlink()
            except OSError as exc:
                logger.warning("Failed to delete template file %s: %s", file_path, exc)

        for preview_file in (self.preview_pdf_path(template_id), self.preview_png_path(template_id)):
            try:
                if self.preview_dir.resolve() in preview_file.parents and preview_file.is_file():
                    preview_file.unlink()
            except OSError as exc:
                logger.warning("Failed to delete preview file %s: %s", preview_file, exc)

        return True
