"""
Governance Configuration, RBAC Permission Matrix & Append-Only Audit Trail
for 2enAI-Suite Admin & HOD Hub.

Persists to:
  - ai-service/config/governance_config.json (atomic write via temp file + os.replace)
  - ai-service/config/governance_audit.jsonl (append-only JSONL audit log)
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, Request, status

logger = logging.getLogger("2enai.governance")

BASE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = BASE_DIR / "config"
CONFIG_FILE = CONFIG_DIR / "governance_config.json"
AUDIT_FILE = CONFIG_DIR / "governance_audit.jsonl"

VALID_ROLES = ("admin", "hod", "staff")
VALID_LANGUAGES = ("ms", "en")
VALID_PDF_ENGINES = ("word_com_hybrid", "reportlab_only")

DEPARTMENTS_REGISTRY: Tuple[Dict[str, str], ...] = (
    {"code": "GLOBAL", "name": "Global (All Departments)"},
    {"code": "BA_SA", "name": "Business & System Analyst"},
    {"code": "QA", "name": "Quality Assurance"},
    {"code": "PM", "name": "Project Management"},
    {"code": "DEV", "name": "Software Development"},
)
VALID_DEPARTMENT_CODES: Tuple[str, ...] = tuple(d["code"] for d in DEPARTMENTS_REGISTRY)
DEPARTMENT_NAME_MAP: Dict[str, str] = {d["code"]: d["name"] for d in DEPARTMENTS_REGISTRY}

USE_CASE_KEYS: Tuple[str, ...] = (
    "rag_plus",
    "auto_redact_pdf",
    "doc_compliance_diff",
    "exec_summary_translate",
    "rfp_compliance",
    "scope_creep_cr",
    "uat_bug_triage",
    "brd_srs_sds_draft",
    "sop_iso_audit",
    "krisa_mcp",
)

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


class DepartmentValidationError(ValueError):
    """Raised when an unknown department code is supplied (maps to HTTP 422)."""


class RedactionRuleValidationError(ValueError):
    """Raised when a custom redaction rule has invalid or unsafe regex (maps to HTTP 422)."""


BUILTIN_REDACTION_RULE_KEYS: Tuple[str, ...] = (
    "mykad_ic",
    "bank_account",
    "phone_my",
    "email",
    "address_my",
)

_REDOS_NESTED_QUANTIFIER_RE = re.compile(r"\([^)]*[+*][^)]*\)\s*(?:[+*]|\{\d*,?\d*\})|[+*]\s*[+*]")


def _build_default_redaction_rules() -> Dict[str, Any]:
    return {
        "builtin": {k: True for k in BUILTIN_REDACTION_RULE_KEYS},
        "custom_rules": [],
    }


def validate_custom_redaction_rule(rule: Dict[str, Any], default_created_by: str = "") -> Dict[str, Any]:
    """Validate and normalize a custom redaction rule, rejecting invalid or ReDoS-prone regex."""
    if not isinstance(rule, dict):
        raise RedactionRuleValidationError("Peraturan penapisan tersuai mestilah objek JSON yang sah.")
    label = str(rule.get("label") or "").strip()
    pattern = str(rule.get("pattern") or "").strip()
    is_regex = bool(rule.get("is_regex", False))
    enabled = bool(rule.get("enabled", True))
    rule_id = str(rule.get("id") or "").strip() or f"cr_{uuid.uuid4().hex[:8]}"
    created_by = str(rule.get("created_by") or default_created_by or "").strip().lower()

    if not label:
        raise RedactionRuleValidationError("Label peraturan penapisan tidak boleh kosong.")
    if len(label) > 80:
        raise RedactionRuleValidationError("Label peraturan penapisan melebihi had 80 aksara.")
    if not pattern:
        raise RedactionRuleValidationError("Corak (pattern) penapisan tidak boleh kosong.")
    if len(pattern) > 300:
        raise RedactionRuleValidationError("Corak penapisan melebihi had 300 aksara.")

    if is_regex:
        if _REDOS_NESTED_QUANTIFIER_RE.search(pattern):
            raise RedactionRuleValidationError(
                f"Corak regex tidak selamat (potensi ReDoS): '{pattern}'."
            )
        try:
            re.compile(pattern)
        except re.error as exc:
            raise RedactionRuleValidationError(f"Corak regex tidak sah '{pattern}': {exc}") from exc

    return {
        "id": rule_id,
        "label": label,
        "pattern": pattern,
        "is_regex": is_regex,
        "enabled": enabled,
        "created_by": created_by,
    }


def can_manage_redaction_rules(user: Optional[Dict[str, Any]]) -> bool:
    """Strictly Admin OR HOD of QA department may modify redaction rules."""
    if user is None:
        return False
    role = str(user.get("role") or "").strip().lower()
    if role == "admin":
        return True
    if role == "hod":
        dept = str(user.get("department_code") or user.get("department_id") or "").strip().upper()
        return dept == "QA"
    return False


def validate_department_code(code: Optional[str], allow_empty_as_global: bool = True) -> str:
    """Validate and normalize a department code against DEPARTMENTS_REGISTRY."""
    raw = str(code or "").strip().upper()
    if not raw:
        if allow_empty_as_global:
            return "GLOBAL"
        raise DepartmentValidationError("Kod jabatan tidak boleh kosong.")
    if raw not in VALID_DEPARTMENT_CODES:
        raise DepartmentValidationError(
            f"Kod jabatan tidak sah: '{code}'. Kod sah: {', '.join(VALID_DEPARTMENT_CODES)}."
        )
    return raw


def validate_shared_departments(raw: Any) -> List[str]:
    """Validate and normalize shared_with_departments list against DEPARTMENTS_REGISTRY."""
    if raw is None:
        return []
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list):
                raw = parsed
            else:
                raw = [part.strip() for part in text.split(",") if part.strip()]
        except Exception:
            raw = [part.strip() for part in text.split(",") if part.strip()]
    if not isinstance(raw, (list, tuple, set)):
        raise DepartmentValidationError("shared_with_departments mestilah senarai kod jabatan yang sah.")
    seen = set()
    out: List[str] = []
    for item in raw:
        code = str(item or "").strip().upper()
        if not code:
            continue
        if code not in VALID_DEPARTMENT_CODES:
            raise DepartmentValidationError(
                f"Kod jabatan perkongsian tidak sah: '{item}'. Kod sah: {', '.join(VALID_DEPARTMENT_CODES)}."
            )
        if code == "GLOBAL":
            continue
        if code not in seen:
            seen.add(code)
            out.append(code)
    return out


def _build_default_department_use_cases() -> Dict[str, Dict[str, bool]]:
    matrix: Dict[str, Dict[str, bool]] = {}
    for dept in VALID_DEPARTMENT_CODES:
        matrix[dept] = {
            uc: (uc in ("rag_plus", "krisa_mcp"))
            for uc in USE_CASE_KEYS
        }
    return matrix

CAPABILITY_KEYS = (
    "can_edit_ai_config",
    "can_upload_templates",
    "can_delete_templates",
    "can_set_default_template",
    "can_preview_templates",
    "can_use_drawio_mcp",
    "can_export_thesis",
)

CAPABILITY_LABELS_MS: Dict[str, str] = {
    "can_edit_ai_config": "mengubah tetapan AI & kebenaran",
    "can_upload_templates": "memuat naik templat dokumen",
    "can_delete_templates": "memadam templat dokumen",
    "can_set_default_template": "menetapkan templat lalai (default)",
    "can_preview_templates": "melihat pratonton templat",
    "can_use_drawio_mcp": "menggunakan Draw.io MCP",
    "can_export_thesis": "mengeksport dokumen tesis",
}

DEFAULT_GOVERNANCE_CONFIG: Dict[str, Any] = {
    "ai_config": {
        "default_language": "ms",
        "pdf_engine": "word_com_hybrid",
        "default_model": "qwen3:4b-instruct-2507-q4_K_M",
        "default_template_id": "",
        "strict_malaysian_malay": True,
    },
    "permissions": {
        "admin": {
            "can_edit_ai_config": True,
            "can_upload_templates": True,
            "can_delete_templates": True,
            "can_set_default_template": True,
            "can_preview_templates": True,
            "can_use_drawio_mcp": True,
            "can_export_thesis": True,
        },
        "hod": {
            "can_edit_ai_config": False,
            "can_upload_templates": True,
            "can_delete_templates": True,
            "can_set_default_template": True,
            "can_preview_templates": True,
            "can_use_drawio_mcp": True,
            "can_export_thesis": True,
        },
        "staff": {
            "can_edit_ai_config": False,
            "can_upload_templates": False,
            "can_delete_templates": False,
            "can_set_default_template": False,
            "can_preview_templates": True,
            "can_use_drawio_mcp": True,
            "can_export_thesis": True,
        },
    },
    "demo_pins": {
        "admin": "2026",
        "hod": "1234",
    },
    "email_enrolments": [
        {
            "email": "admin@2enapps.com",
            "role": "admin",
            "department_id": "GLOBAL",
            "label": "Super Admin",
            "added_at": "2026-01-01T00:00:00+00:00",
        }
    ],
    "department_use_cases": _build_default_department_use_cases(),
    "redaction_rules": _build_default_redaction_rules(),
}

_CONFIG_LOCK = threading.Lock()
_AUDIT_LOCK = threading.Lock()


def _merge_with_defaults(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    """Deep-merge loaded JSON with defaults so missing keys never crash."""
    merged = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)
    if not isinstance(raw, dict):
        return merged

    raw_ai = raw.get("ai_config")
    if isinstance(raw_ai, dict):
        for k, default_val in merged["ai_config"].items():
            if k in raw_ai and raw_ai[k] is not None:
                merged["ai_config"][k] = raw_ai[k]

    # Normalize constrained fields
    if merged["ai_config"].get("default_language") not in VALID_LANGUAGES:
        merged["ai_config"]["default_language"] = "ms"
    if merged["ai_config"].get("pdf_engine") not in VALID_PDF_ENGINES:
        merged["ai_config"]["pdf_engine"] = "word_com_hybrid"
    merged["ai_config"]["strict_malaysian_malay"] = bool(
        merged["ai_config"].get("strict_malaysian_malay", True)
    )
    merged["ai_config"]["default_template_id"] = str(
        merged["ai_config"].get("default_template_id") or ""
    ).strip()
    merged["ai_config"]["default_model"] = str(
        merged["ai_config"].get("default_model") or "qwen3:4b-instruct-2507-q4_K_M"
    ).strip()

    raw_perms = raw.get("permissions")
    if isinstance(raw_perms, dict):
        for role in VALID_ROLES:
            role_perms = raw_perms.get(role)
            if isinstance(role_perms, dict):
                for cap in CAPABILITY_KEYS:
                    if cap in role_perms:
                        merged["permissions"][role][cap] = bool(role_perms[cap])

    # Always keep admin able to edit AI config so admin can never lock itself out
    merged["permissions"]["admin"]["can_edit_ai_config"] = True

    raw_pins = raw.get("demo_pins")
    if isinstance(raw_pins, dict):
        for role in ("admin", "hod"):
            if role in raw_pins and str(raw_pins[role]).strip():
                merged["demo_pins"][role] = str(raw_pins[role]).strip()

    raw_enrolments = raw.get("email_enrolments")
    if isinstance(raw_enrolments, list):
        cleaned: List[Dict[str, Any]] = []
        seen: set = set()
        for item in raw_enrolments:
            if not isinstance(item, dict):
                continue
            em = str(item.get("email") or "").strip().lower()
            rl = str(item.get("role") or "").strip().lower()
            if not em or "@" not in em or rl not in VALID_ROLES or em in seen:
                continue
            raw_dept = str(item.get("department_id") or item.get("department_code") or "GLOBAL").strip().upper()
            dept_code = raw_dept if raw_dept in VALID_DEPARTMENT_CODES else "GLOBAL"
            seen.add(em)
            cleaned.append(
                {
                    "email": em,
                    "role": rl,
                    "department_id": dept_code,
                    "label": str(item.get("label") or "").strip(),
                    "added_at": str(item.get("added_at") or datetime.now(timezone.utc).isoformat()),
                }
            )
        merged["email_enrolments"] = cleaned

    raw_duc = raw.get("department_use_cases")
    if isinstance(raw_duc, dict):
        for dept_key, uc_map in raw_duc.items():
            dk = str(dept_key or "").strip().upper()
            if dk not in VALID_DEPARTMENT_CODES or not isinstance(uc_map, dict):
                continue
            for uc_key, uc_val in uc_map.items():
                uk = str(uc_key or "").strip().lower()
                if uk in USE_CASE_KEYS:
                    merged["department_use_cases"][dk][uk] = bool(uc_val)

    raw_rr = raw.get("redaction_rules")
    if isinstance(raw_rr, dict):
        raw_builtin = raw_rr.get("builtin")
        if isinstance(raw_builtin, dict):
            for rk in BUILTIN_REDACTION_RULE_KEYS:
                if rk in raw_builtin:
                    merged["redaction_rules"]["builtin"][rk] = bool(raw_builtin[rk])
        raw_custom = raw_rr.get("custom_rules")
        if isinstance(raw_custom, list):
            cleaned_custom: List[Dict[str, Any]] = []
            seen_ids: set = set()
            for item in raw_custom:
                try:
                    norm = validate_custom_redaction_rule(item)
                except RedactionRuleValidationError:
                    continue
                if norm["id"] not in seen_ids:
                    seen_ids.add(norm["id"])
                    cleaned_custom.append(norm)
            merged["redaction_rules"]["custom_rules"] = cleaned_custom

    return merged


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Atomically persist JSON using a temp file in the same directory + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=".gov_cfg_",
        suffix=".tmp",
        dir=str(path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
        except OSError:
            pass
        raise


def load_governance_config() -> Dict[str, Any]:
    """Load full governance config (including server-only demo_pins), creating file if absent."""
    with _CONFIG_LOCK:
        if not CONFIG_FILE.is_file():
            cfg = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)
            try:
                _atomic_write_json(CONFIG_FILE, cfg)
            except Exception as exc:
                logger.warning("Failed to initialize governance_config.json: %s", exc)
            return cfg
        try:
            raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception as exc:
            logger.warning("Failed to parse governance_config.json (%s); using defaults.", exc)
            raw = None
        return _merge_with_defaults(raw)


def get_public_governance_config(audit_limit: int = 15) -> Dict[str, Any]:
    """Return client-safe governance config (NEVER includes demo_pins) + departments + use-case matrix + enrolments + redaction_rules + recent audit."""
    cfg = load_governance_config()
    return {
        "ai_config": copy.deepcopy(cfg["ai_config"]),
        "permissions": copy.deepcopy(cfg["permissions"]),
        "departments": [dict(d) for d in DEPARTMENTS_REGISTRY],
        "use_case_keys": list(USE_CASE_KEYS),
        "department_use_cases": copy.deepcopy(cfg.get("department_use_cases") or _build_default_department_use_cases()),
        "email_enrolments": copy.deepcopy(cfg.get("email_enrolments") or []),
        "redaction_rules": copy.deepcopy(cfg.get("redaction_rules") or _build_default_redaction_rules()),
        "recent_audit": get_recent_audit(limit=audit_limit),
    }


def get_redaction_rules() -> Dict[str, Any]:
    """Return current built-in and custom PDF redaction rules."""
    cfg = load_governance_config()
    return copy.deepcopy(cfg.get("redaction_rules") or _build_default_redaction_rules())


def save_redaction_rules(
    builtin: Optional[Dict[str, Any]] = None,
    custom_rules: Optional[List[Dict[str, Any]]] = None,
    actor: str = "admin",
) -> Dict[str, Any]:
    """Validate and atomically save PDF redaction rules and append an audit entry."""
    validated_custom: Optional[List[Dict[str, Any]]] = None
    if custom_rules is not None:
        if not isinstance(custom_rules, list):
            raise RedactionRuleValidationError("custom_rules mestilah senarai objek JSON.")
        validated_custom = []
        seen_ids: set = set()
        for item in custom_rules:
            norm = validate_custom_redaction_rule(item, default_created_by=actor)
            if norm["id"] not in seen_ids:
                seen_ids.add(norm["id"])
                validated_custom.append(norm)

    with _CONFIG_LOCK:
        if CONFIG_FILE.is_file():
            try:
                current = _merge_with_defaults(
                    json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                )
            except Exception:
                current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)
        else:
            current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)

        if builtin is not None:
            if not isinstance(builtin, dict):
                raise RedactionRuleValidationError("builtin mestilah objek JSON.")
            for rk, val in builtin.items():
                if rk in BUILTIN_REDACTION_RULE_KEYS:
                    current["redaction_rules"]["builtin"][rk] = bool(val)

        if validated_custom is not None:
            current["redaction_rules"]["custom_rules"] = validated_custom

        _atomic_write_json(CONFIG_FILE, current)
        saved = copy.deepcopy(current["redaction_rules"])

    append_audit_log(
        role=actor,
        action="update_redaction_rules",
        target="redaction_rules",
        details={
            "builtin": saved["builtin"],
            "custom_rules_count": len(saved["custom_rules"]),
        },
    )
    return saved


def get_email_enrolment(email: Optional[str]) -> Optional[Dict[str, Any]]:
    """Lookup an email enrolment entry (case-insensitive) from governance_config.json."""
    em = str(email or "").strip().lower()
    if not em:
        return None
    cfg = load_governance_config()
    for item in cfg.get("email_enrolments") or []:
        if str(item.get("email") or "").strip().lower() == em:
            return copy.deepcopy(item)
    return None


def get_enabled_use_cases_for_department(department_code: Optional[str]) -> List[str]:
    """Return list of enabled use-case keys for the given department code (falls back to GLOBAL)."""
    dept = str(department_code or "GLOBAL").strip().upper()
    if dept not in VALID_DEPARTMENT_CODES:
        dept = "GLOBAL"
    cfg = load_governance_config()
    matrix = cfg.get("department_use_cases") or _build_default_department_use_cases()
    dept_flags = matrix.get(dept) or matrix.get("GLOBAL") or {}
    return [uc for uc in USE_CASE_KEYS if bool(dept_flags.get(uc, False))]


def resolve_user_role(
    email: Optional[str] = None,
    librechat_role: Optional[str] = None,
) -> str:
    """
    Resolve effective 2enAI role ('admin' | 'hod' | 'staff') from LibreChat identity:
      1. Native LibreChat ADMIN is ALWAYS 'admin' (never locked out).
      2. Email present in email_enrolments -> enrolled role ('admin' | 'hod' | 'staff').
      3. Otherwise -> 'staff'.
    """
    if str(librechat_role or "").strip().upper() == "ADMIN":
        return "admin"
    em = str(email or "").strip().lower()
    if em:
        cfg = load_governance_config()
        for item in cfg.get("email_enrolments") or []:
            if str(item.get("email") or "").strip().lower() == em:
                r = str(item.get("role") or "").strip().lower()
                if r in VALID_ROLES:
                    return r
    return "staff"


def _count_enrolled_admins(enrolments: List[Dict[str, Any]]) -> int:
    return sum(1 for item in enrolments if str(item.get("role") or "").strip().lower() == "admin")


def upsert_email_enrolment(
    email: str,
    role: str,
    label: str = "",
    actor: str = "admin",
    department_id: str = "GLOBAL",
    allow_demote_last_admin: bool = False,
) -> List[Dict[str, Any]]:
    """Add or update an email enrolment atomically and log to audit trail."""
    em = str(email or "").strip().lower()
    rl = str(role or "").strip().lower()
    lbl = str(label or "").strip()
    if not em or not EMAIL_REGEX.match(em):
        raise ValueError("Alamat e-mel tidak sah.")
    if rl not in VALID_ROLES:
        raise ValueError("Peranan pendaftaran mestilah 'admin', 'hod', atau 'staff'.")
    dept_code = validate_department_code(department_id, allow_empty_as_global=True)

    with _CONFIG_LOCK:
        if CONFIG_FILE.is_file():
            try:
                current = _merge_with_defaults(
                    json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                )
            except Exception:
                current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)
        else:
            current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)

        enrolments = list(current.get("email_enrolments") or [])
        now_iso = datetime.now(timezone.utc).isoformat()
        updated_existing = False
        for item in enrolments:
            if str(item.get("email") or "").strip().lower() == em:
                prev_role = str(item.get("role") or "").strip().lower()
                if (
                    prev_role == "admin"
                    and rl != "admin"
                    and not allow_demote_last_admin
                    and _count_enrolled_admins(enrolments) <= 1
                ):
                    raise ValueError(
                        "Tidak boleh menurunkan taraf Admin terakhir yang didaftarkan tanpa sandaran Admin LibreChat."
                    )
                item["role"] = rl
                item["department_id"] = dept_code
                if lbl or "label" not in item:
                    item["label"] = lbl
                item["added_at"] = now_iso
                updated_existing = True
                break
        if not updated_existing:
            enrolments.append(
                {
                    "email": em,
                    "role": rl,
                    "department_id": dept_code,
                    "label": lbl,
                    "added_at": now_iso,
                }
            )
        current["email_enrolments"] = enrolments
        _atomic_write_json(CONFIG_FILE, current)

    append_audit_log(
        role=actor,
        action="upsert_email_enrolment",
        target=em,
        details={"enrolled_role": rl, "department_id": dept_code, "label": lbl},
    )
    return copy.deepcopy(enrolments)


def bulk_upsert_email_enrolments(
    emails_raw: str,
    role: str,
    department_id: str = "GLOBAL",
    actor: str = "admin",
    allow_demote_last_admin: bool = False,
) -> Dict[str, Any]:
    """Parse comma/semicolon/newline-separated emails, validate, deduplicate, and upsert atomically."""
    rl = str(role or "").strip().lower()
    if rl not in VALID_ROLES:
        raise ValueError("Peranan pendaftaran mestilah 'admin', 'hod', atau 'staff'.")
    dept_code = validate_department_code(department_id, allow_empty_as_global=True)

    raw_tokens = re.split(r"[,;\r\n]+", str(emails_raw or ""))
    seen_tokens: set = set()
    added: List[str] = []
    updated: List[str] = []
    invalid: List[str] = []

    with _CONFIG_LOCK:
        if CONFIG_FILE.is_file():
            try:
                current = _merge_with_defaults(
                    json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                )
            except Exception:
                current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)
        else:
            current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)

        enrolments = list(current.get("email_enrolments") or [])
        by_email: Dict[str, Dict[str, Any]] = {
            str(item.get("email") or "").strip().lower(): item for item in enrolments
        }
        now_iso = datetime.now(timezone.utc).isoformat()

        # Pre-check last-admin guardrail across the whole batch before mutating
        if rl != "admin" and not allow_demote_last_admin:
            batch_valid_emails = set()
            for tok in raw_tokens:
                cleaned = tok.strip().lower()
                if cleaned and EMAIL_REGEX.match(cleaned):
                    batch_valid_emails.add(cleaned)
            remaining_admins = [
                em_k
                for em_k, item in by_email.items()
                if str(item.get("role") or "").strip().lower() == "admin"
                and em_k not in batch_valid_emails
            ]
            if _count_enrolled_admins(enrolments) > 0 and len(remaining_admins) == 0:
                raise ValueError(
                    "Tidak boleh menurunkan taraf Admin terakhir yang didaftarkan tanpa sandaran Admin LibreChat."
                )

        for tok in raw_tokens:
            cleaned = tok.strip().lower()
            if not cleaned or cleaned in seen_tokens:
                continue
            seen_tokens.add(cleaned)
            if not EMAIL_REGEX.match(cleaned):
                invalid.append(cleaned)
                continue
            if cleaned in by_email:
                by_email[cleaned]["role"] = rl
                by_email[cleaned]["department_id"] = dept_code
                by_email[cleaned]["added_at"] = now_iso
                updated.append(cleaned)
            else:
                entry = {
                    "email": cleaned,
                    "role": rl,
                    "department_id": dept_code,
                    "label": "",
                    "added_at": now_iso,
                }
                enrolments.append(entry)
                by_email[cleaned] = entry
                added.append(cleaned)

        current["email_enrolments"] = enrolments
        _atomic_write_json(CONFIG_FILE, current)

    total_processed = len(added) + len(updated) + len(invalid)
    append_audit_log(
        role=actor,
        action="bulk_upsert_email_enrolment",
        target=f"{dept_code}:{rl}",
        details={
            "role": rl,
            "department_id": dept_code,
            "added": added,
            "updated": updated,
            "invalid": invalid,
            "total_processed": total_processed,
        },
    )
    return {
        "added": added,
        "updated": updated,
        "invalid": invalid,
        "total_processed": total_processed,
        "email_enrolments": copy.deepcopy(enrolments),
    }


def remove_email_enrolment(
    email: str,
    actor: str = "admin",
    allow_remove_last_admin: bool = False,
) -> List[Dict[str, Any]]:
    """Remove an email enrolment atomically and log to audit trail."""
    em = str(email or "").strip().lower()
    if not em:
        raise ValueError("Alamat e-mel tidak sah.")

    with _CONFIG_LOCK:
        if CONFIG_FILE.is_file():
            try:
                current = _merge_with_defaults(
                    json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                )
            except Exception:
                current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)
        else:
            current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)

        before = list(current.get("email_enrolments") or [])
        target_item = next(
            (item for item in before if str(item.get("email") or "").strip().lower() == em),
            None,
        )
        if target_item is None:
            raise KeyError(f"E-mel '{em}' tidak dijumpai dalam senarai pendaftaran.")
        if (
            str(target_item.get("role") or "").strip().lower() == "admin"
            and not allow_remove_last_admin
            and _count_enrolled_admins(before) <= 1
        ):
            raise ValueError(
                "Tidak boleh memadam Admin terakhir yang didaftarkan tanpa sandaran Admin LibreChat."
            )
        after = [
            item
            for item in before
            if str(item.get("email") or "").strip().lower() != em
        ]
        current["email_enrolments"] = after
        _atomic_write_json(CONFIG_FILE, current)

    append_audit_log(
        role=actor,
        action="remove_email_enrolment",
        target=em,
        details={},
    )
    return copy.deepcopy(after)


def save_governance_config(
    ai_config: Optional[Dict[str, Any]] = None,
    permissions: Optional[Dict[str, Any]] = None,
    actor_role: str = "admin",
    department_use_cases: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Validate and atomically save updated ai_config, permissions, and/or department_use_cases."""
    with _CONFIG_LOCK:
        if CONFIG_FILE.is_file():
            try:
                current = _merge_with_defaults(
                    json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                )
            except Exception:
                current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)
        else:
            current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)

        if ai_config is not None:
            if not isinstance(ai_config, dict):
                raise ValueError("Medan 'ai_config' mestilah objek JSON yang sah.")
            if "default_language" in ai_config:
                lang = str(ai_config["default_language"]).strip().lower()
                if lang not in VALID_LANGUAGES:
                    raise ValueError(f"Bahasa lalai tidak sah: '{lang}'. Pilih 'ms' atau 'en'.")
                current["ai_config"]["default_language"] = lang
            if "pdf_engine" in ai_config:
                eng = str(ai_config["pdf_engine"]).strip().lower()
                if eng not in VALID_PDF_ENGINES:
                    raise ValueError(
                        f"Enjin PDF tidak sah: '{eng}'. Pilih 'word_com_hybrid' atau 'reportlab_only'."
                    )
                current["ai_config"]["pdf_engine"] = eng
            if "default_model" in ai_config:
                model = str(ai_config["default_model"] or "").strip()
                if not model:
                    raise ValueError("Model lalai tidak boleh kosong.")
                current["ai_config"]["default_model"] = model
            if "default_template_id" in ai_config:
                tpl_id = str(ai_config["default_template_id"] or "").strip()
                if tpl_id == "default":
                    tpl_id = ""
                current["ai_config"]["default_template_id"] = tpl_id
            if "strict_malaysian_malay" in ai_config:
                current["ai_config"]["strict_malaysian_malay"] = bool(
                    ai_config["strict_malaysian_malay"]
                )

        if permissions is not None:
            if not isinstance(permissions, dict):
                raise ValueError("Medan 'permissions' mestilah objek JSON yang sah.")
            for role, role_map in permissions.items():
                r = str(role).strip().lower()
                if r not in VALID_ROLES or not isinstance(role_map, dict):
                    continue
                for cap, val in role_map.items():
                    if cap in CAPABILITY_KEYS:
                        current["permissions"][r][cap] = bool(val)
            # Admin must always retain config edit access
            current["permissions"]["admin"]["can_edit_ai_config"] = True

        if department_use_cases is not None:
            if not isinstance(department_use_cases, dict):
                raise ValueError("Medan 'department_use_cases' mestilah objek JSON yang sah.")
            for dept_key, uc_map in department_use_cases.items():
                dk = validate_department_code(dept_key, allow_empty_as_global=False)
                if not isinstance(uc_map, dict):
                    raise ValueError(f"Tetapan use-case bagi jabatan '{dk}' mestilah objek JSON.")
                if dk not in current["department_use_cases"]:
                    current["department_use_cases"][dk] = {uc: False for uc in USE_CASE_KEYS}
                for uc_key, uc_val in uc_map.items():
                    uk = str(uc_key or "").strip().lower()
                    if uk in USE_CASE_KEYS:
                        current["department_use_cases"][dk][uk] = bool(uc_val)

        _atomic_write_json(CONFIG_FILE, current)

    append_audit_log(
        role=actor_role,
        action="update_governance_config",
        target="governance_config.json",
        details={
            "default_language": current["ai_config"]["default_language"],
            "pdf_engine": current["ai_config"]["pdf_engine"],
            "default_template_id": current["ai_config"]["default_template_id"],
            "updated_use_cases": department_use_cases is not None,
        },
    )
    return {
        "ai_config": copy.deepcopy(current["ai_config"]),
        "permissions": copy.deepcopy(current["permissions"]),
        "departments": [dict(d) for d in DEPARTMENTS_REGISTRY],
        "use_case_keys": list(USE_CASE_KEYS),
        "department_use_cases": copy.deepcopy(current["department_use_cases"]),
        "email_enrolments": copy.deepcopy(current.get("email_enrolments") or []),
        "recent_audit": get_recent_audit(limit=15),
    }


def set_default_template_in_config(template_id: str, actor_role: str = "system") -> str:
    """Sync ai_config.default_template_id atomically (empty string = built-in default)."""
    normalized = "" if (not template_id or template_id == "default") else str(template_id).strip()
    with _CONFIG_LOCK:
        if CONFIG_FILE.is_file():
            try:
                current = _merge_with_defaults(
                    json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
                )
            except Exception:
                current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)
        else:
            current = copy.deepcopy(DEFAULT_GOVERNANCE_CONFIG)
        current["ai_config"]["default_template_id"] = normalized
        _atomic_write_json(CONFIG_FILE, current)
    return normalized


def verify_role_pin(role: str, pin: str) -> bool:
    """Verify PIN for 'admin' or 'hod' against server-side demo_pins."""
    r = (role or "").strip().lower()
    if r not in ("admin", "hod"):
        return False
    cfg = load_governance_config()
    expected = str(cfg.get("demo_pins", {}).get(r) or "")
    return bool(expected) and str(pin or "").strip() == expected


def get_request_role(request: Optional[Request]) -> Optional[str]:
    """
    Resolve effective role from request headers:
      1. If X-2enAI-Email or X-2enAI-LibreChat-Role is present -> resolve via email enrolment / LibreChat ADMIN.
      2. Else if legacy X-2enAI-Role is present -> use it directly.
      3. Else -> None (internal/CLI/E2E backwards-compatible mode).
    """
    if request is None:
        return None
    email = (request.headers.get("X-2enAI-Email") or request.headers.get("x-2enai-email") or "").strip()
    lc_role = (
        request.headers.get("X-2enAI-LibreChat-Role")
        or request.headers.get("x-2enai-librechat-role")
        or ""
    ).strip()
    if email or lc_role:
        return resolve_user_role(email=email, librechat_role=lc_role)
    raw = request.headers.get("X-2enAI-Role") or request.headers.get("x-2enai-role")
    if not raw or not str(raw).strip():
        return None
    return str(raw).strip().lower()


def check_permission(request: Optional[Request], capability: str) -> Optional[str]:
    """
    Enforce RBAC capability when X-2enAI-Role header is present.
    - If X-2enAI-Role is omitted (internal/CLI/MCP/existing E2E calls), allow for backwards compatibility.
    - If present and the role lacks `capability`, raise HTTP 403 Forbidden in Malaysian Malay.
    Returns the normalized role (or None if omitted).
    """
    role = get_request_role(request)
    if role is None:
        return None
    if role not in VALID_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Peranan '{role}' tidak dikenali. Akses ditolak.",
        )
    cfg = load_governance_config()
    allowed = bool(cfg.get("permissions", {}).get(role, {}).get(capability, False))
    if not allowed:
        action_ms = CAPABILITY_LABELS_MS.get(capability, capability)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Akses ditolak: Peranan '{role.upper()}' tidak mempunyai kebenaran untuk "
                f"{action_ms}."
            ),
        )
    return role


def append_audit_log(
    role: Optional[str],
    action: str,
    target: str,
    details: Optional[Dict[str, Any]] = None,
) -> None:
    """Append a single audit event to ai-service/config/governance_audit.jsonl."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "role": (role or "system").lower(),
        "action": str(action),
        "target": str(target),
        "details": details or {},
    }
    line = json.dumps(entry, ensure_ascii=False) + "\n"
    with _AUDIT_LOCK:
        try:
            AUDIT_FILE.parent.mkdir(parents=True, exist_ok=True)
            with AUDIT_FILE.open("a", encoding="utf-8") as fh:
                fh.write(line)
        except Exception as exc:
            logger.warning("Failed to append governance audit log: %s", exc)


def get_recent_audit(limit: int = 15) -> List[Dict[str, Any]]:
    """Return the latest `limit` audit entries (newest first)."""
    if limit <= 0 or not AUDIT_FILE.is_file():
        return []
    with _AUDIT_LOCK:
        try:
            lines = AUDIT_FILE.read_text(encoding="utf-8").splitlines()
        except Exception as exc:
            logger.warning("Failed to read governance_audit.jsonl: %s", exc)
            return []
    entries: List[Dict[str, Any]] = []
    for raw_line in reversed(lines):
        raw_line = raw_line.strip()
        if not raw_line:
            continue
        try:
            entries.append(json.loads(raw_line))
        except Exception:
            continue
        if len(entries) >= limit:
            break
    return entries


def get_ai_config() -> Dict[str, Any]:
    """Convenience getter for current ai_config dict."""
    return load_governance_config()["ai_config"]


# ---------------------------------------------------------------------------
# Phase 1: JWT Authentication & Department-Aware User Resolution
# ---------------------------------------------------------------------------

def _is_truthy(val: Optional[str]) -> bool:
    return str(val or "").strip().lower() in ("1", "true", "yes", "on")


def get_jwt_secret() -> str:
    return str(os.getenv("LIBRECHAT_JWT_SECRET") or "").strip()


def get_jwt_algorithm() -> str:
    return str(os.getenv("LIBRECHAT_JWT_ALGORITHM") or "HS256").strip() or "HS256"


def allow_legacy_identity_headers() -> bool:
    """
    Default to True ONLY when LIBRECHAT_JWT_SECRET is unset (local/legacy test suites),
    or when ALLOW_LEGACY_IDENTITY_HEADERS is explicitly set to true.
    """
    raw = os.getenv("ALLOW_LEGACY_IDENTITY_HEADERS")
    if raw is not None and str(raw).strip() != "":
        return _is_truthy(raw)
    return not bool(get_jwt_secret())


def decode_bearer_jwt(token: str) -> Dict[str, Any]:
    """Verify a Bearer JWT using LIBRECHAT_JWT_SECRET and return its claims, or raise HTTP 401."""
    secret = get_jwt_secret()
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="LIBRECHAT_JWT_SECRET tidak dikonfigurasi pada pelayan.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        import jwt  # PyJWT
    except ImportError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Pustaka PyJWT tidak dipasang pada pelayan.",
        ) from exc

    alg = get_jwt_algorithm()
    try:
        payload = jwt.decode(
            token,
            secret,
            algorithms=[alg],
            options={"require": ["exp"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token JWT telah tamat tempoh.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token JWT tidak sah: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Muatan token JWT tidak sah.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def resolve_current_user(
    request: Optional[Request],
    template_manager: Any = None,
) -> Optional[Dict[str, Any]]:
    """
    Resolve the authenticated user (email, role, department_id, department_code, auth_source).

    1. If `Authorization: Bearer <token>` is present -> verify JWT strictly (HTTP 401 on failure).
    2. Else if `ALLOW_LEGACY_IDENTITY_HEADERS` is False -> raise HTTP 401.
    3. Else -> inspect legacy `X-2enAI-Email` / `X-2enAI-LibreChat-Role` / `X-2enAI-Role` / `X-2enAI-Department`.
       If no identity headers are present at all, return None (internal/CLI/E2E backwards-compatible mode).
    """
    if request is None:
        return None

    auth_header = (request.headers.get("Authorization") or request.headers.get("authorization") or "").strip()
    if auth_header:
        if not auth_header.lower().startswith("bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Format header Authorization mestilah 'Bearer <token>'.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = auth_header[7:].strip()
        if not token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token JWT kosong.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        claims = decode_bearer_jwt(token)
        email = str(claims.get("email") or claims.get("sub") or "").strip().lower()
        lc_role = str(claims.get("librechat_role") or claims.get("role") or "").strip()
        claim_dept_id = claims.get("department_id")
        claim_dept_code = str(claims.get("department_code") or claims.get("department") or "").strip().upper() or None

        db_user = template_manager.get_user_by_email(email) if (template_manager is not None and email) else None
        if db_user:
            eff_role = "admin" if lc_role.upper() == "ADMIN" else db_user["role"]
            return {
                "email": db_user["email"],
                "role": eff_role,
                "department_id": db_user["department_id"],
                "department_code": db_user["department_code"],
                "auth_source": "jwt",
            }

        # Fallback: resolve role & department from governance enrolments / claim
        enrolment = get_email_enrolment(email) if email else None
        if lc_role.upper() == "ADMIN":
            eff_role = "admin"
        elif enrolment and str(enrolment.get("role") or "").strip().lower() in VALID_ROLES:
            eff_role = str(enrolment["role"]).strip().lower()
        elif lc_role.lower() in VALID_ROLES:
            eff_role = lc_role.lower()
        else:
            eff_role = resolve_user_role(email=email, librechat_role=lc_role)

        eff_dept_id: Optional[int] = None
        enrol_dept = (
            str(enrolment.get("department_id") or "").strip().upper()
            if enrolment
            else ""
        )
        eff_dept_code: Optional[str] = claim_dept_code or (enrol_dept if enrol_dept and enrol_dept != "GLOBAL" else None)
        if template_manager is not None:
            if claim_dept_id is not None:
                try:
                    dept = template_manager.get_department_by_id(int(claim_dept_id))
                except (TypeError, ValueError):
                    dept = template_manager.get_department_by_code(str(claim_dept_id))
                if dept:
                    eff_dept_id = dept["id"]
                    eff_dept_code = dept["code"]
            elif eff_dept_code:
                dept = template_manager.get_department_by_code(eff_dept_code)
                if dept:
                    eff_dept_id = dept["id"]
                    eff_dept_code = dept["code"]

        return {
            "email": email,
            "role": eff_role,
            "department_id": eff_dept_id,
            "department_code": eff_dept_code,
            "auth_source": "jwt",
        }

    # No Authorization header
    if not allow_legacy_identity_headers():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pengesahan JWT diperlukan (Authorization: Bearer <token>).",
            headers={"WWW-Authenticate": "Bearer"},
        )

    email = (request.headers.get("X-2enAI-Email") or request.headers.get("x-2enai-email") or "").strip().lower()
    lc_role = (
        request.headers.get("X-2enAI-LibreChat-Role")
        or request.headers.get("x-2enai-librechat-role")
        or ""
    ).strip()
    legacy_role = (request.headers.get("X-2enAI-Role") or request.headers.get("x-2enai-role") or "").strip().lower()
    legacy_dept = (
        request.headers.get("X-2enAI-Department")
        or request.headers.get("x-2enai-department")
        or ""
    ).strip().upper()

    if not email and not lc_role and not legacy_role and not legacy_dept:
        return None

    db_user = template_manager.get_user_by_email(email) if (template_manager is not None and email) else None
    if db_user:
        eff_role = "admin" if lc_role.upper() == "ADMIN" else db_user["role"]
        return {
            "email": db_user["email"],
            "role": eff_role,
            "department_id": db_user["department_id"],
            "department_code": db_user["department_code"],
            "auth_source": "legacy_header",
        }

    enrolment = get_email_enrolment(email) if email else None
    if email or lc_role:
        eff_role = resolve_user_role(email=email, librechat_role=lc_role)
    else:
        eff_role = legacy_role or "staff"

    enrol_dept = (
        str(enrolment.get("department_id") or "").strip().upper()
        if enrolment
        else ""
    )
    eff_dept_id = None
    eff_dept_code = (
        (enrol_dept if enrol_dept and enrol_dept != "GLOBAL" else None)
        or (legacy_dept if legacy_dept and legacy_dept != "GLOBAL" else None)
    )
    if template_manager is not None and eff_dept_code:
        dept = template_manager.get_department_by_code(eff_dept_code)
        if dept:
            eff_dept_id = dept["id"]
            eff_dept_code = dept["code"]

    return {
        "email": email,
        "role": eff_role,
        "department_id": eff_dept_id,
        "department_code": eff_dept_code,
        "auth_source": "legacy_header",
    }
