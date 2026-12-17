"""
Dynamic Meeting Minutes Template Renderer.

Deterministically maps validated SVMeetingMinutes data into Jinja2 variables,
renders .docx via docxtpl, and converts to .pdf via LibreOffice Headless
with an isolated per-call user profile.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from docxtpl import DocxTemplate

logger = logging.getLogger("2enai.template_renderer")

_WORD_COM_LOCK = threading.Lock()
WD_FORMAT_PDF = 17


def _split_tarikh_masa(tarikh_masa: str) -> Tuple[str, str]:
    """Best-effort split of combined 'tarikh_masa' into (tarikh, masa)."""
    raw = (tarikh_masa or "").strip()
    if not raw:
        return "", ""
    # Common separators: " | ", " / ", ", ", " - "
    for sep in (" | ", " / ", " - ", "; "):
        if sep in raw:
            parts = [p.strip() for p in raw.split(sep, 1)]
            return parts[0], parts[1]
    # Try matching time pattern like 10:00 pagi / 2.30 petang / 14:00
    m = re.search(r"(\d{1,2}[:.]\d{2}\s*(?:pagi|petang|malam|tengah hari|am|pm)?.*)", raw, re.IGNORECASE)
    if m and m.start() > 0:
        return raw[: m.start()].strip(" ,|-/"), m.group(1).strip()
    return raw, raw


def _split_pengerusi_kehadiran(pengerusi_kehadiran: str) -> Tuple[str, str]:
    """Best-effort split of combined 'pengerusi_kehadiran' into (pengerusi, kehadiran)."""
    raw = (pengerusi_kehadiran or "").strip()
    if not raw:
        return "", ""
    for sep in (" | ", "; ", "\n"):
        if sep in raw:
            parts = [p.strip() for p in raw.split(sep, 1)]
            return parts[0], parts[1]
    return raw, raw


_MALAY_MONTHS = (
    "",
    "Januari",
    "Februari",
    "Mac",
    "April",
    "Mei",
    "Jun",
    "Julai",
    "Ogos",
    "September",
    "Oktober",
    "November",
    "Disember",
)


def _format_malay_date(dt: Optional[datetime] = None) -> str:
    now = dt or datetime.now()
    return f"{now.day} {_MALAY_MONTHS[now.month]} {now.year}"


def _split_top_level_commas(text: str) -> List[str]:
    """Split a comma-separated attendee list without splitting inside parentheses."""
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        if ch == "," and depth == 0:
            item = "".join(buf).strip()
            if item:
                parts.append(item)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _extract_chairperson_only(
    pengerusi_raw: str,
    ucapan_pengerusi: Optional[List[str]] = None,
) -> str:
    """
    Extract ONLY the chairperson (never the full comma-separated attendance list).
    Priority:
      1. Explicit 'Pengerusi (<Name>)' mentioned in ucapan_pengerusi matched against attendees.
      2. First attendee tagged with 'Pengerusi' / 'Ketua' / 'Pengarah' / 'Pengurus'.
      3. First entry before top-level comma.
    """
    cleaned = re.sub(r"^\s*pengerusi\s*:\s*", "", str(pengerusi_raw or "").strip(), flags=re.IGNORECASE).strip()
    if not cleaned:
        return ""
    entries = _split_top_level_commas(cleaned)
    if len(entries) <= 1:
        return cleaned

    # 1. Check ucapan_pengerusi for "Pengerusi (Name)"
    for line in ucapan_pengerusi or []:
        m = re.search(r"\bPengerusi\s*\(([^)]{2,80})\)", str(line), flags=re.IGNORECASE)
        if m:
            hint = m.group(1).strip().lower()
            for entry in entries:
                if hint in entry.lower():
                    return entry
            return m.group(1).strip()

    # 2. Check if any entry explicitly has "(Pengerusi)"
    for entry in entries:
        if "pengerusi" in entry.lower():
            return entry

    # 3. Fallback: first attendee entry only
    return entries[0]


def map_minutes_to_template_context(
    minutes_data: Dict[str, Any],
    undeclared_vars: Optional[Iterable[str]] = None,
    template_label: str = "",
) -> Dict[str, Any]:
    """
    Deterministically map validated SVMeetingMinutes dict into standard Malay & English
    Jinja2 context variables (covering all vault templates), log any unmapped variables,
    and provide graceful empty-string defaults for any custom undeclared variables.
    """
    data = minutes_data or {}
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}

    now = datetime.now()
    malay_today = _format_malay_date(now)

    title = str(data.get("title") or "Minit Mesyuarat").strip()
    tarikh_masa = str(meta.get("tarikh_masa") or "").strip()
    tarikh, masa = _split_tarikh_masa(tarikh_masa)
    if str(data.get("tarikh") or "").strip():
        tarikh = str(data.get("tarikh")).strip()
    if str(data.get("masa") or "").strip():
        masa = str(data.get("masa")).strip()
    tempat_platform = str(data.get("tempat") or meta.get("tempat_platform") or "").strip()
    ucapan_pengerusi: List[str] = [
        str(x).strip() for x in (data.get("ucapan_pengerusi") or []) if str(x).strip()
    ]

    pengerusi_kehadiran = str(meta.get("pengerusi_kehadiran") or "").strip()
    pengerusi_split, kehadiran = _split_pengerusi_kehadiran(pengerusi_kehadiran)
    if str(data.get("kehadiran") or "").strip():
        kehadiran = str(data.get("kehadiran")).strip()
    if not kehadiran and pengerusi_kehadiran:
        kehadiran = pengerusi_kehadiran

    raw_chair = str(data.get("pengerusi") or pengerusi_split or "").strip()
    pengerusi = _extract_chairperson_only(raw_chair, ucapan_pengerusi=ucapan_pengerusi)
    fokus_mesyuarat = str(meta.get("fokus_mesyuarat") or "").strip()

    organization_name = str(
        data.get("organization_name")
        or meta.get("organization_name")
        or "2enAI-Suite"
    ).strip()
    bil_mesyuarat = str(
        data.get("bil_mesyuarat")
        or meta.get("bil_mesyuarat")
        or f"Bil. 1/{now.year}"
    ).strip()
    raw_ruj = str(
        data.get("no_rujukan")
        or meta.get("no_rujukan")
        or f"RUJ/MM/{now.year}/{now.month:02d}"
    ).strip()
    # Normalize accidental 'RUJ/MM/202612/' -> 'RUJ/MM/2026/12'
    no_rujukan = re.sub(r"^(RUJ/MM/)(\d{4})(\d{2})/?$", r"\1\2/\3", raw_ruj)
    secretary = str(
        data.get("urusetia")
        or data.get("secretary")
        or meta.get("urusetia")
        or "Urus Setia Mesyuarat"
    ).strip()
    approved_by = str(
        data.get("approved_by")
        or meta.get("approved_by")
        or pengerusi
        or "Pengerusi Mesyuarat"
    ).strip()

    perkara_dibincangkan: List[Dict[str, Any]] = []
    for item in data.get("perkara_dibincangkan") or []:
        if isinstance(item, dict):
            tajuk_val = str(item.get("tajuk") or item.get("topic") or item.get("heading") or "").strip()
            subs = [
                str(sp).strip()
                for sp in (item.get("subpoints") or item.get("sub_points") or item.get("points") or [])
                if str(sp).strip()
            ]
            details_str = "\n".join(f"• {s}" for s in subs) if subs else (f"• {tajuk_val}" if tajuk_val else "")
            perkara_dibincangkan.append(
                {
                    "tajuk": tajuk_val,
                    "topic": tajuk_val,
                    "heading": tajuk_val,
                    "topik": tajuk_val,
                    "subpoints": subs,
                    "sub_points": subs,
                    "points": subs,
                    "details": details_str,
                    "butiran": details_str,
                    "isi": details_str,
                    "perincian": details_str,
                }
            )
        elif str(item).strip():
            s_val = str(item).strip()
            perkara_dibincangkan.append(
                {
                    "tajuk": s_val,
                    "topic": s_val,
                    "heading": s_val,
                    "topik": s_val,
                    "subpoints": [],
                    "sub_points": [],
                    "points": [],
                    "details": f"• {s_val}",
                    "butiran": f"• {s_val}",
                    "isi": f"• {s_val}",
                    "perincian": f"• {s_val}",
                }
            )

    keputusan_mesyuarat: List[str] = [
        str(x).strip()
        for x in (data.get("keputusan_mesyuarat") or data.get("decisions_made") or [])
        if str(x).strip()
    ]

    tindakan_susulan: List[Dict[str, str]] = []
    raw_tindakan = data.get("tindakan_susulan") or []
    raw_actions = data.get("action_items") or []
    source_rows = raw_tindakan if raw_tindakan else raw_actions
    for idx, row in enumerate(source_rows, start=1):
        if isinstance(row, dict):
            bil_val = str(row.get("bil") or f"{idx:02d}").strip()
            task_val = str(
                row.get("tindakan")
                or row.get("perkara")
                or row.get("task")
                or row.get("action")
                or row.get("what")
                or ""
            ).strip()
            owner_val = str(
                row.get("pihak_berkaitan")
                or row.get("tanggungjawab")
                or row.get("owner")
                or row.get("assignee")
                or row.get("pic")
                or row.get("who")
                or ""
            ).strip()
            deadline_val = str(
                row.get("sasaran_status")
                or row.get("tarikh_akhir")
                or row.get("deadline")
                or row.get("when")
                or row.get("sasaran")
                or row.get("target_date")
                or ""
            ).strip()
            status_val = str(row.get("status") or "Dalam Tindakan").strip()
            tindakan_susulan.append(
                {
                    "bil": bil_val,
                    "tindakan": task_val,
                    "perkara": task_val,
                    "task": task_val,
                    "what": task_val,
                    "action": task_val,
                    "pihak_berkaitan": owner_val,
                    "tanggungjawab": owner_val,
                    "owner": owner_val,
                    "assignee": owner_val,
                    "pic": owner_val,
                    "who": owner_val,
                    "sasaran_status": deadline_val,
                    "tarikh_akhir": deadline_val,
                    "deadline": deadline_val,
                    "when": deadline_val,
                    "sasaran": deadline_val,
                    "target_date": deadline_val,
                    "status": status_val,
                }
            )

    action_items: List[Dict[str, str]] = list(tindakan_susulan)

    key_discussion_points: List[str] = [
        str(x).strip() for x in (data.get("key_discussion_points") or []) if str(x).strip()
    ]

    exec_summary = str(data.get("executive_summary") or "").strip()

    context: Dict[str, Any] = {
        # Titles & Organization
        "tajuk": title,
        "tajuk_mesyuarat": title,
        "title": title,
        "meeting_title": title,
        "organization_name": organization_name,
        "bil_mesyuarat": bil_mesyuarat,
        "no_rujukan": no_rujukan,
        "rujukan": no_rujukan,
        # Date, Time, Venue
        "tarikh_masa": tarikh_masa,
        "tarikh": tarikh,
        "date": tarikh,
        "masa": masa,
        "time": masa,
        "tempat_platform": tempat_platform,
        "tempat": tempat_platform,
        "venue": tempat_platform,
        # Chair, Secretary, Attendance
        "pengerusi_kehadiran": pengerusi_kehadiran,
        "pengerusi": pengerusi,
        "chairman": pengerusi,
        "urusetia": secretary,
        "secretary": secretary,
        "prepared_by": secretary,
        "approved_by": approved_by,
        "kehadiran": kehadiran,
        "senarai_kehadiran": kehadiran,
        "attendees": kehadiran,
        "ahli_hadir": kehadiran,
        # Focus & Summary
        "fokus_mesyuarat": fokus_mesyuarat,
        "asas_penyediaan": str(data.get("asas_penyediaan") or "").strip(),
        "executive_summary": exec_summary,
        "ringkasan_eksekutif": exec_summary,
        # Sections 1 - 5
        "ucapan_pengerusi": ucapan_pengerusi,
        "perkara_dibincangkan": perkara_dibincangkan,
        "perbincangan": perkara_dibincangkan,
        "discussions": perkara_dibincangkan,
        "agenda_items": perkara_dibincangkan,
        "key_discussion_points": key_discussion_points,
        "keputusan_mesyuarat": keputusan_mesyuarat,
        "decisions_made": keputusan_mesyuarat,
        "tindakan_susulan": tindakan_susulan,
        "action_items": action_items,
        "penutup": str(data.get("penutup") or "").strip(),
        "pengesahan_sebelum_edaran": str(data.get("pengesahan_sebelum_edaran") or "").strip(),
        # Generation Date
        "tarikh_jana": malay_today,
        "generated_date": malay_today,
    }

    if undeclared_vars:
        missing_vars = sorted(str(v) for v in undeclared_vars if str(v) not in context)
        if missing_vars:
            logger.warning(
                "[TemplateRenderer] Unmapped Jinja2 vars for %s: %s",
                template_label or "custom_template",
                missing_vars,
            )
        for var_name in undeclared_vars:
            if var_name not in context:
                context[var_name] = ""

    return context


def _polish_rendered_docx_layout(docx_path: str) -> None:
    """
    Post-render python-docx OOXML layout polish before Word COM PDF conversion:
      1. Set keep_with_next=True on section/subsection headings (e.g. '3.1 ...', '4.0 ...', '5.0 ...')
         and on the closing line right after '5.0 PENUTUP' so signature blocks stay attached.
      2. Add <w:cantSplit/> to EVERY table row in the document so Word never slices a row mid-sentence.
      3. For data tables (header row containing Bil./Perkara/Tindakan/Tanggungjawab/Status),
         add <w:tblHeader/> on Row 0 and set keep_with_next=True on all Row 0 paragraphs so
         Section Heading + Table Header + Row 1 always stay together cleanly.
    """
    try:
        from docx import Document as DocxDocument
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        doc = DocxDocument(docx_path)
        modified = False
        in_closing_section = False

        for p in doc.paragraphs:
            txt = (p.text or "").strip()
            if not txt:
                continue
            if re.match(r"^(?:\d+\.\d+\b|\d+\.\s+[A-Z])", txt):
                p.paragraph_format.keep_with_next = True
                modified = True
                in_closing_section = bool(re.search(r"\bPENUTUP\b|\bPENGESAHAN\b", txt, flags=re.IGNORECASE))
            elif in_closing_section:
                p.paragraph_format.keep_with_next = True
                modified = True
                in_closing_section = False

        header_markers = (
            "bil.",
            "perkara",
            "tindakan",
            "tanggungjawab",
            "pihak berkaitan",
            "tarikh akhir",
            "sasaran",
            "status",
        )

        for table in doc.tables:
            if not table.rows:
                continue
            for row in table.rows:
                trPr = row._tr.get_or_add_trPr()
                if trPr.find(qn("w:cantSplit")) is None:
                    trPr.append(OxmlElement("w:cantSplit"))
                    modified = True

            if len(table.rows) >= 2:
                row0_text = " ".join(c.text.strip().lower() for c in table.rows[0].cells)
                if any(marker in row0_text for marker in header_markers):
                    trPr0 = table.rows[0]._tr.get_or_add_trPr()
                    if trPr0.find(qn("w:tblHeader")) is None:
                        trPr0.append(OxmlElement("w:tblHeader"))
                        modified = True
                    for cell in table.rows[0].cells:
                        for p in cell.paragraphs:
                            p.paragraph_format.keep_with_next = True
                            modified = True

        if modified:
            doc.save(docx_path)
    except Exception as exc:
        logger.warning("Post-render DOCX layout polish skipped for %s: %s", docx_path, exc)


def render_docx_from_template(
    template_path: str,
    minutes_data: Dict[str, Any],
    output_docx_path: str,
) -> str:
    """Render a .docx file from a Jinja2 .docx template using docxtpl."""
    tpl = DocxTemplate(template_path)
    undeclared = tpl.get_undeclared_template_variables()
    context = map_minutes_to_template_context(
        minutes_data,
        undeclared_vars=undeclared,
        template_label=os.path.basename(template_path),
    )
    tpl.render(context)
    os.makedirs(os.path.dirname(os.path.abspath(output_docx_path)), exist_ok=True)
    tpl.save(output_docx_path)
    _polish_rendered_docx_layout(output_docx_path)
    return output_docx_path


def find_soffice_executable() -> Optional[str]:
    """Locate LibreOffice soffice binary on PATH or standard Windows install locations."""
    found = shutil.which("soffice")
    if found:
        return found
    for candidate in (
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def convert_docx_to_pdf_soffice(
    docx_path: str,
    output_pdf_path: str,
    timeout_seconds: float = 120.0,
) -> Optional[str]:
    """
    Convert a rendered .docx to .pdf via LibreOffice Headless using an isolated
    per-call UserInstallation profile so concurrent conversions never lock.
    Returns output_pdf_path on success, or None if soffice is unavailable or fails.
    """
    soffice_bin = find_soffice_executable()
    if not soffice_bin:
        logger.warning(
            "LibreOffice (soffice) is not installed or not in PATH; skipping headless PDF conversion for %s.",
            docx_path,
        )
        return None

    out_dir = os.path.dirname(os.path.abspath(output_pdf_path))
    os.makedirs(out_dir, exist_ok=True)
    profile_dir = tempfile.mkdtemp(prefix="lo_profile_")
    try:
        profile_uri = Path(profile_dir).resolve().as_uri()
        cmd = [
            soffice_bin,
            f"-env:UserInstallation={profile_uri}",
            "--headless",
            "--convert-to",
            "pdf",
            "--outdir",
            out_dir,
            os.path.abspath(docx_path),
        ]
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
        if result.returncode != 0:
            logger.warning(
                "LibreOffice PDF conversion failed (rc=%s): %s",
                result.returncode,
                (result.stderr or result.stdout or "").strip(),
            )
            return None

        expected_pdf = os.path.join(
            out_dir,
            f"{Path(docx_path).stem}.pdf",
        )
        if os.path.isfile(expected_pdf):
            if os.path.abspath(expected_pdf) != os.path.abspath(output_pdf_path):
                shutil.move(expected_pdf, output_pdf_path)
            return output_pdf_path
        logger.warning("LibreOffice exited 0 but expected PDF was not found at %s", expected_pdf)
        return None
    except Exception as exc:
        logger.warning("LibreOffice headless PDF conversion error: %s", exc)
        return None
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)


def convert_docx_to_pdf_word_com(
    docx_path: str,
    output_pdf_path: str,
) -> Optional[str]:
    """
    Convert a rendered .docx to .pdf on Windows via Microsoft Word COM.
    Thread-safe: serialized with _WORD_COM_LOCK, initializes/uninitializes COM
    per call, and guarantees doc.Close(False) + word.Quit() in finally.
    """
    if sys.platform != "win32":
        return None
    try:
        import pythoncom  # type: ignore
        import win32com.client  # type: ignore
    except ImportError as exc:
        logger.error("pywin32 not available in active Python interpreter (%s); MS Word COM PDF conversion cannot run: %s", sys.executable, exc)
        return None

    abs_docx = os.path.abspath(docx_path)
    abs_pdf = os.path.abspath(output_pdf_path)
    os.makedirs(os.path.dirname(abs_pdf), exist_ok=True)

    with _WORD_COM_LOCK:
        pythoncom.CoInitialize()
        word = None
        doc = None
        try:
            word = win32com.client.DispatchEx("Word.Application")
            word.Visible = False
            word.DisplayAlerts = 0
            doc = word.Documents.Open(abs_docx, ReadOnly=True)
            doc.SaveAs(abs_pdf, FileFormat=WD_FORMAT_PDF)
            if os.path.isfile(abs_pdf) and os.path.getsize(abs_pdf) > 0:
                logger.info("[Template PDF] Converted via Microsoft Word COM: %s", abs_pdf)
                return abs_pdf
            logger.warning("Microsoft Word COM SaveAs completed but PDF file missing or empty: %s", abs_pdf)
            return None
        except Exception as exc:
            logger.exception("Microsoft Word COM PDF conversion failed for %s: %s", abs_docx, exc)
            return None
        finally:
            if doc is not None:
                try:
                    doc.Close(False)
                except Exception:
                    pass
            if word is not None:
                try:
                    word.Quit()
                except Exception:
                    pass
            try:
                pythoncom.CoUninitialize()
            except Exception:
                pass


def convert_docx_to_pdf_hybrid(
    docx_path: str,
    output_pdf_path: str,
    converter_mode: Optional[str] = None,
) -> Tuple[Optional[str], str]:
    """
    Hybrid PDF converter following priority chain:
      1. Windows + Microsoft Word COM (word_com)
      2. LibreOffice Headless (libreoffice)
      3. ReportLab fallback (reportlab_fallback -> returns None so caller falls back cleanly)

    Configurable via TEMPLATE_PDF_CONVERTER=auto|word|libreoffice|reportlab (default: auto).
    """
    mode = (converter_mode or os.getenv("TEMPLATE_PDF_CONVERTER", "auto") or "auto").strip().lower()
    if mode not in ("auto", "word", "libreoffice", "reportlab"):
        mode = "auto"

    if mode == "reportlab":
        logger.info("[Template PDF] Configured for ReportLab fallback.")
        return None, "reportlab_fallback"

    if mode in ("auto", "word"):
        pdf_path = convert_docx_to_pdf_word_com(docx_path, output_pdf_path)
        if pdf_path:
            return pdf_path, "word_com"
        if mode == "word":
            logger.warning("[Template PDF] MS Word COM requested but failed; falling back to ReportLab.")
            return None, "reportlab_fallback"

    if mode in ("auto", "libreoffice"):
        pdf_path = convert_docx_to_pdf_soffice(docx_path, output_pdf_path)
        if pdf_path:
            logger.info("[Template PDF] Converted via LibreOffice Headless: %s", pdf_path)
            return pdf_path, "libreoffice"

    logger.warning(
        "[Template PDF] Both MS Word COM and LibreOffice unavailable; falling back to ReportLab for %s.",
        docx_path,
    )
    return None, "reportlab_fallback"
