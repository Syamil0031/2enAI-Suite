"""
Template & Working Session Store for KRISA MCP Microservice.

Auto-discovers all 18 official JDN KRISA .docx templates (D01-D18) from
krisa-mcp-service/templates/official/ (falling back to sample templates only if
official/ is empty). Also maps legacy aliases (BRS->D02, SRS->D03, SDS->D04,
UAT_FAT->D13) so existing callers and tests remain 100% compatible.
"""

from __future__ import annotations

import os
import re
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from docx import Document
from docx.oxml.ns import qn

from build_sample_templates import (
    KRISA_TEMPLATES,
    _configure_krisa_styles,
    ensure_sample_templates,
)
from xml_cloner import extract_available_sections, fill_official_cover_and_control

# Official D01-D18 metadata: code -> (readable Malaysian title, recommended department role)
OFFICIAL_KRISA_META: Dict[str, Tuple[str, str]] = {
    "D01": ("D01 - Dokumen Pelan Pembangunan Sistem (PPS)", "PM"),
    "D02": ("D02 - Dokumen Spesifikasi Keperluan Bisnes (BRS)", "BA_SA"),
    "D03": ("D03 - Dokumen Spesifikasi Keperluan Sistem (SRS)", "BA_SA"),
    "D04": ("D04 - Dokumen Spesifikasi Rekabentuk Sistem (SDS)", "DEV"),
    "D05": ("D05 - Dokumen Pelan Migrasi Data", "DEV"),
    "D06": ("D06 - Dokumen Spesifikasi Migrasi Data", "DEV"),
    "D07": ("D07 - Dokumen Pelan Integrasi Sistem", "DEV"),
    "D08": ("D08 - Dokumen Spesifikasi Integrasi Data", "DEV"),
    "D09": ("D09 - Dokumentasi Pangkalan Data", "DEV"),
    "D10": ("D10 - Dokumentasi Kod Sumber", "DEV"),
    "D11": ("D11 - Dokumen Laporan Ujian Sistem", "QA"),
    "D12": ("D12 - Dokumen Pelan Induk Pengujian", "QA"),
    "D13": ("D13 - Dokumen Pelan Ujian Penerimaan (UAT/PAT)", "QA"),
    "D14": ("D14 - Dokumen Laporan Ujian Penerimaan (UAT/PAT)", "QA"),
    "D15": ("D15 - Dokumen Laporan Migrasi Data", "DEV"),
    "D16": ("D16 - Dokumen Laporan Penamatan Ujian", "QA"),
    "D17": ("D17 - Dokumen Manual Pengguna Sistem", "BA_SA"),
    "D18": ("D18 - Dokumen Laporan Serahan Sistem", "PM"),
}

LEGACY_CODE_ALIASES: Dict[str, str] = {
    "BRS": "D02",
    "SRS": "D03",
    "SDS": "D04",
    "UAT_FAT": "D13",
}

_OFFICIAL_FILE_RE = re.compile(r"^(D\d{2})_.*\.docx$", re.IGNORECASE)


@dataclass
class KrisaSession:
    doc_id: str
    template_code: str
    doc_title: str
    project_name: str
    version: str
    working_path: Path
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    table_count: int = 0
    figure_count: int = 0
    is_official: bool = False
    baseline_body_count: int = 0
    agency_name: str = "2en Apps Sdn Bhd"
    doc_date: str = ""
    available_sections: List[str] = field(default_factory=list)
    last_target_section: str = ""
    filled_sections: Set[str] = field(default_factory=set)
    export_block_count: int = 0
    source_text: str = ""
    grounding_warnings: List[str] = field(default_factory=list)


def _normalize_doc_date(doc_date: str = "") -> str:
    """Normalize doc_date to DD/MM/YYYY; default to server's current date if empty or invalid."""
    raw = str(doc_date or "").strip()
    if not raw:
        return datetime.now().strftime("%d/%m/%Y")
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(raw, fmt).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return datetime.now().strftime("%d/%m/%Y")


def _count_body_children(doc: Document) -> int:
    """Count top-level body children excluding trailing <w:sectPr>."""
    return sum(1 for el in doc.element.body if el.tag != qn("w:sectPr"))


class KrisaTemplateStore:
    """Manages KRISA master templates, working sessions, and exported files."""

    def __init__(
        self,
        templates_dir: Optional[str | Path] = None,
        sessions_dir: Optional[str | Path] = None,
        exports_dir: Optional[str | Path] = None,
    ) -> None:
        base_dir = Path(__file__).resolve().parent
        self.templates_dir = Path(
            templates_dir or os.environ.get("KRISA_TEMPLATES_DIR", base_dir / "templates")
        ).resolve()
        self.official_dir = (self.templates_dir / "official").resolve()
        self.sessions_dir = Path(
            sessions_dir or os.environ.get("KRISA_SESSIONS_DIR", base_dir / "sessions")
        ).resolve()
        self.exports_dir = Path(
            exports_dir or os.environ.get("KRISA_EXPORTS_DIR", base_dir / "exports")
        ).resolve()

        self.templates_dir.mkdir(parents=True, exist_ok=True)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.exports_dir.mkdir(parents=True, exist_ok=True)

        self._official_map: Dict[str, Path] = self._discover_official_templates()
        if not self._official_map:
            ensure_sample_templates(self.templates_dir, overwrite=False)
        self._sessions: Dict[str, KrisaSession] = {}
        self.latest_doc_id: Optional[str] = None
        self.latest_source_text: str = ""

    def _discover_official_templates(self) -> Dict[str, Path]:
        """Auto-discover D01..D18 .docx files in templates/official/."""
        discovered: Dict[str, Path] = {}
        if not self.official_dir.is_dir():
            return discovered
        for entry in sorted(self.official_dir.glob("*.docx")):
            m = _OFFICIAL_FILE_RE.match(entry.name)
            if m:
                code = m.group(1).upper()
                discovered[code] = entry.resolve()
        return discovered

    def list_templates(self) -> List[Dict[str, Any]]:
        """List available KRISA master templates concisely (optimized for qwen3:4b 4096 ctx)."""
        self._official_map = self._discover_official_templates()
        if self._official_map:
            items: List[Dict[str, Any]] = []
            for code in sorted(self._official_map.keys()):
                path = self._official_map[code]
                title, role = OFFICIAL_KRISA_META.get(code, (f"{code} - {path.stem}", "BA_SA"))
                items.append(
                    {
                        "template_code": code,
                        "name": title,
                        "role": role,
                    }
                )
            return items

        # Fallback to synthetic sample templates if official/ is empty
        items = []
        for code, (filename, description) in KRISA_TEMPLATES.items():
            path = self.templates_dir / filename
            items.append(
                {
                    "template_code": code,
                    "name": description,
                    "filename": filename,
                    "available": path.is_file(),
                }
            )
        return items

    def get_master_template_path(self, template_code: str) -> Tuple[Path, str, bool]:
        """Resolve template_code -> (path, normalized_code, is_official)."""
        raw = str(template_code or "").strip().upper()
        self._official_map = self._discover_official_templates()

        if self._official_map:
            resolved_code = LEGACY_CODE_ALIASES.get(raw, raw)
            if resolved_code in self._official_map:
                return self._official_map[resolved_code], resolved_code, True
            # Also allow fallback to sample KERTAS_KERJA if explicitly requested
            if raw in KRISA_TEMPLATES:
                ensure_sample_templates(self.templates_dir, overwrite=False)
                filename, _ = KRISA_TEMPLATES[raw]
                return self.templates_dir / filename, raw, False
            valid = ", ".join(sorted(self._official_map.keys()))
            raise ValueError(f"Kod templat KRISA tidak sah: '{template_code}'. Pilihan sah: {valid}")

        if raw not in KRISA_TEMPLATES:
            valid = ", ".join(KRISA_TEMPLATES.keys())
            raise ValueError(f"Kod templat KRISA tidak sah: '{template_code}'. Pilihan sah: {valid}")
        filename, _ = KRISA_TEMPLATES[raw]
        path = self.templates_dir / filename
        if not path.is_file():
            ensure_sample_templates(self.templates_dir, overwrite=False)
        return path, raw, False

    def init_session(
        self,
        template_code: str,
        doc_title: str,
        project_name: str = "",
        version: str = "1.0",
        agency_name: str = "2en Apps Sdn Bhd",
        doc_date: str = "",
    ) -> KrisaSession:
        """Clone master template into a new working session, fill official JDN cover & control table."""
        master_path, norm_code, is_official = self.get_master_template_path(template_code)

        clean_title = str(doc_title or "").strip()
        if not clean_title:
            raise ValueError("doc_title tidak boleh kosong.")

        clean_project = str(project_name or "").strip()
        clean_version = str(version or "1.0").strip() or "1.0"
        clean_agency = str(agency_name or "2en Apps Sdn Bhd").strip() or "2en Apps Sdn Bhd"
        clean_date = _normalize_doc_date(doc_date)

        doc_id = f"krisa_{norm_code.lower()}_{uuid.uuid4().hex[:10]}"
        working_path = (self.sessions_dir / f"{doc_id}.docx").resolve()
        shutil.copy2(master_path, working_path)

        doc = Document(str(working_path))
        # Ensure KRISA helper styles exist in styles.xml (without altering existing JDN styles)
        existing_style_names = {s.name for s in doc.styles}
        if "KRISA_Body" not in existing_style_names or "KRISA_Caption" not in existing_style_names:
            _configure_krisa_styles(doc)

        if is_official:
            fill_official_cover_and_control(
                doc,
                system_name=clean_project or clean_title,
                agency_name=clean_agency,
                doc_date=clean_date,
                version=clean_version,
            )
            baseline_count = _count_body_children(doc)
        else:
            baseline_count = 0
            # Synthetic sample template: write styled KRISA_Title & KRISA_Subtitle
            title_p = doc.add_paragraph(clean_title)
            title_p.style = doc.styles["KRISA_Title"]

            meta_parts = [f"Kod Templat: {norm_code}", f"Versi: {clean_version}"]
            if clean_project:
                meta_parts.insert(0, f"Projek: {clean_project}")
            sub_p = doc.add_paragraph(" | ".join(meta_parts))
            sub_p.style = doc.styles["KRISA_Subtitle"]

        available_sections = extract_available_sections(doc)
        doc.save(str(working_path))

        session = KrisaSession(
            doc_id=doc_id,
            template_code=norm_code,
            doc_title=clean_title,
            project_name=clean_project,
            version=clean_version,
            working_path=working_path,
            is_official=is_official,
            baseline_body_count=baseline_count,
            agency_name=clean_agency,
            doc_date=clean_date,
            available_sections=available_sections,
            source_text=self.latest_source_text,
        )
        self._sessions[doc_id] = session
        self.latest_doc_id = doc_id
        return session

    def get_session(self, doc_id: str = "latest") -> KrisaSession:
        clean_id = str(doc_id or "").strip()
        if clean_id and clean_id in self._sessions:
            target_id = clean_id
        elif self.latest_doc_id and self.latest_doc_id in self._sessions:
            target_id = self.latest_doc_id
        else:
            raise KeyError(f"Sesi dokumen KRISA '{doc_id}' tidak dijumpai. Sila panggil init_krisa_doc dahulu.")
        session = self._sessions[target_id]
        if not session.working_path.is_file():
            raise FileNotFoundError(f"Fail sesi '{session.working_path}' tidak dijumpai.")
        return session

    def make_export_path(self, session: KrisaSession, ext: str = ".docx") -> Path:
        raw_title = str(session.doc_title or "").strip()
        # Strip any leading duplicate template_code prefix (e.g. "D01 - ...", "D01_...", "D01 ...")
        code_pat = re.compile(
            rf"^\s*{re.escape(session.template_code)}(?:\s*[-–—:_]+\s*|\s+)",
            re.IGNORECASE,
        )
        dedup_title = code_pat.sub("", raw_title).strip()
        if dedup_title.upper() == session.template_code.upper():
            dedup_title = ""
        safe_title = re.sub(r"[^A-Za-z0-9_\-]+", "_", dedup_title)
        safe_title = re.sub(r"[_\-]+", "_", safe_title).strip("_")[:48] or "KRISA_Doc"
        filename = f"{session.template_code}_{safe_title}_{session.doc_id[-6:]}{ext}"
        dest = (self.exports_dir / filename).resolve()
        if self.exports_dir not in dest.parents:
            raise ValueError("Laluan eksport tidak sah.")
        return dest

    def resolve_export_file(self, filename: str) -> Optional[Path]:
        if not filename or ".." in filename or "/" in filename or "\\" in filename:
            return None
        candidate = (self.exports_dir / filename).resolve()
        if self.exports_dir not in candidate.parents or not candidate.is_file():
            return None
        return candidate
