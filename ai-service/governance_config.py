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
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException, Request, status

logger = logging.getLogger("2enai.governance")

BASE_DIR = Path(__file__).resolve().parent
CONFIG_DIR = BASE_DIR / "config"
CONFIG_FILE = CONFIG_DIR / "governance_config.json"
AUDIT_FILE = CONFIG_DIR / "governance_audit.jsonl"

VALID_ROLES = ("admin", "hod", "staff")
VALID_LANGUAGES = ("ms", "en")
VALID_PDF_ENGINES = ("word_com_hybrid", "reportlab_only")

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
            "label": "Super Admin",
            "added_at": "2026-01-01T00:00:00+00:00",
        }
    ],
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
            if not em or "@" not in em or rl not in ("admin", "hod") or em in seen:
                continue
            seen.add(em)
            cleaned.append(
                {
                    "email": em,
                    "role": rl,
                    "label": str(item.get("label") or "").strip(),
                    "added_at": str(item.get("added_at") or datetime.now(timezone.utc).isoformat()),
                }
            )
        merged["email_enrolments"] = cleaned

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
    """Return client-safe governance config (NEVER includes demo_pins) + email_enrolments + recent audit."""
    cfg = load_governance_config()
    return {
        "ai_config": copy.deepcopy(cfg["ai_config"]),
        "permissions": copy.deepcopy(cfg["permissions"]),
        "email_enrolments": copy.deepcopy(cfg.get("email_enrolments") or []),
        "recent_audit": get_recent_audit(limit=audit_limit),
    }


def resolve_user_role(
    email: Optional[str] = None,
    librechat_role: Optional[str] = None,
) -> str:
    """
    Resolve effective 2enAI role ('admin' | 'hod' | 'staff') from LibreChat identity:
      1. Native LibreChat ADMIN is ALWAYS 'admin' (never locked out).
      2. Email present in email_enrolments -> enrolled role ('admin' | 'hod').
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
                if r in ("admin", "hod"):
                    return r
    return "staff"


def upsert_email_enrolment(
    email: str,
    role: str,
    label: str = "",
    actor: str = "admin",
) -> List[Dict[str, Any]]:
    """Add or update an email enrolment atomically and log to audit trail."""
    em = str(email or "").strip().lower()
    rl = str(role or "").strip().lower()
    lbl = str(label or "").strip()
    if not em or "@" not in em or "." not in em.split("@", 1)[-1]:
        raise ValueError("Alamat e-mel tidak sah.")
    if rl not in ("admin", "hod"):
        raise ValueError("Peranan pendaftaran mestilah 'admin' atau 'hod'.")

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
                item["role"] = rl
                item["label"] = lbl
                item["added_at"] = now_iso
                updated_existing = True
                break
        if not updated_existing:
            enrolments.append(
                {
                    "email": em,
                    "role": rl,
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
        details={"enrolled_role": rl, "label": lbl},
    )
    return copy.deepcopy(enrolments)


def remove_email_enrolment(email: str, actor: str = "admin") -> List[Dict[str, Any]]:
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
        after = [
            item
            for item in before
            if str(item.get("email") or "").strip().lower() != em
        ]
        if len(after) == len(before):
            raise KeyError(f"E-mel '{em}' tidak dijumpai dalam senarai pendaftaran.")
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
) -> Dict[str, Any]:
    """Validate and atomically save updated ai_config and/or permissions."""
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

        _atomic_write_json(CONFIG_FILE, current)

    append_audit_log(
        role=actor_role,
        action="update_governance_config",
        target="governance_config.json",
        details={
            "default_language": current["ai_config"]["default_language"],
            "pdf_engine": current["ai_config"]["pdf_engine"],
            "default_template_id": current["ai_config"]["default_template_id"],
        },
    )
    return {
        "ai_config": copy.deepcopy(current["ai_config"]),
        "permissions": copy.deepcopy(current["permissions"]),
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
            return {
                "email": db_user["email"],
                "role": db_user["role"],
                "department_id": db_user["department_id"],
                "department_code": db_user["department_code"],
                "auth_source": "jwt",
            }

        # Fallback: resolve role from governance enrolments / claim, and dept from claim
        if lc_role.lower() in VALID_ROLES:
            eff_role = lc_role.lower()
        else:
            eff_role = resolve_user_role(email=email, librechat_role=lc_role)

        eff_dept_id: Optional[int] = None
        eff_dept_code: Optional[str] = claim_dept_code
        if template_manager is not None:
            if claim_dept_id is not None:
                dept = template_manager.get_department_by_id(int(claim_dept_id))
                if dept:
                    eff_dept_id = dept["id"]
                    eff_dept_code = dept["code"]
            elif claim_dept_code:
                dept = template_manager.get_department_by_code(claim_dept_code)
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
        return {
            "email": db_user["email"],
            "role": db_user["role"],
            "department_id": db_user["department_id"],
            "department_code": db_user["department_code"],
            "auth_source": "legacy_header",
        }

    if email or lc_role:
        eff_role = resolve_user_role(email=email, librechat_role=lc_role)
    else:
        eff_role = legacy_role or "staff"

    eff_dept_id = None
    eff_dept_code = legacy_dept or None
    if template_manager is not None and legacy_dept:
        dept = template_manager.get_department_by_code(legacy_dept)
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
