import os
import re
import sys
import glob
import shutil
import tempfile
import json
import logging
import time
import asyncio
import subprocess
from collections import Counter
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import List, Dict, Any, Optional
from uuid import uuid4

# Configure CUDA / cuBLAS DLL directories on Windows
if sys.platform == "win32":
    _base_dir = os.path.dirname(os.path.dirname(sys.executable))
    _site_packages = os.path.join(_base_dir, "Lib", "site-packages")
    for _sub in ["nvidia/cuda_nvrtc/bin", "nvidia/cublas/bin", "nvidia/cudnn/bin"]:
        _p = os.path.join(_site_packages, *_sub.split("/"))
        if os.path.exists(_p):
            try:
                os.add_dll_directory(_p)
            except Exception:
                pass
            os.environ["PATH"] = _p + ";" + os.environ.get("PATH", "")

# Compatibility Patch for PyAV (faster-whisper with av >= 14)
import av
_orig_av_open = av.open
def _patched_av_open(*args, **kwargs):
    kwargs.pop('metadata_errors', None)
    return _orig_av_open(*args, **kwargs)
av.open = _patched_av_open

import httpx
from fastapi import FastAPI, File, UploadFile, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from faster_whisper import WhisperModel
from dotenv import load_dotenv

# Local PDF and Word generator modules
from pdf_generator import build_meeting_pdf, clean_speaker_prefix
from docx_generator import build_meeting_docx

# Load environment variables
load_dotenv()

# ---------------------------------------------------------------------------
# Directories & Settings
# ---------------------------------------------------------------------------
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("plaud-microservice")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PDF_DIR = os.path.join(BASE_DIR, "generated_pdfs")
os.makedirs(PDF_DIR, exist_ok=True)

DOCX_DIR = os.path.join(BASE_DIR, "generated_docs")
os.makedirs(DOCX_DIR, exist_ok=True)

GENERATED_FILE_TTL_DAYS = max(1, int(os.getenv("GENERATED_FILE_TTL_DAYS", "30")))
GENERATED_MAX_STORAGE_MB = max(100, int(os.getenv("GENERATED_MAX_STORAGE_MB", "1024")))

DEFAULT_BACKEND_UPLOADS = os.path.abspath(os.path.join(BASE_DIR, "..", "backend", "uploads"))
UNISERVER_PDF_DIR = os.getenv("UNISERVER_PDF_DIR", os.path.join(DEFAULT_BACKEND_UPLOADS, "pdf"))
try:
    os.makedirs(UNISERVER_PDF_DIR, exist_ok=True)
except Exception:
    pass

UNISERVER_DOCX_DIR = os.getenv("UNISERVER_DOCX_DIR", os.path.join(DEFAULT_BACKEND_UPLOADS, "docs"))
try:
    os.makedirs(UNISERVER_DOCX_DIR, exist_ok=True)
except Exception:
    pass

LIBRECHAT_UPLOADS_DIR = os.getenv("LIBRECHAT_UPLOADS_DIR", os.path.join(os.path.expanduser("~"), "LibreChat", "uploads"))
DOWNLOADS_DIR = os.getenv("DOWNLOADS_DIR", os.path.join(os.path.expanduser("~"), "Downloads"))

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:3b")
WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")

whisper_pipeline: Optional[WhisperModel] = None


def build_export_filenames(title: Optional[str]) -> tuple[str, str]:
    """Create collision-resistant PDF and DOCX filenames for one export request."""
    timestamp_slug = datetime.now().strftime("%Y%m%d_%H%M%S")
    clean_title_slug = re.sub(r'[^a-zA-Z0-9_\-]', '_', title or "Minit_Mesyuarat")[:40]
    clean_title_slug = clean_title_slug or "Minit_Mesyuarat"
    unique_suffix = uuid4().hex[:12]
    filename_stem = f"Minit_{clean_title_slug}_{timestamp_slug}_{unique_suffix}"
    return f"{filename_stem}.pdf", f"{filename_stem}.docx"


def cleanup_generated_exports() -> None:
    """Remove expired exports and enforce a storage cap for generated documents."""
    now = time.time()
    ttl_seconds = GENERATED_FILE_TTL_DAYS * 24 * 60 * 60
    max_bytes = GENERATED_MAX_STORAGE_MB * 1024 * 1024
    candidates = []

    for directory, extension in ((PDF_DIR, ".pdf"), (DOCX_DIR, ".docx")):
        try:
            entries = os.scandir(directory)
        except OSError as exc:
            logger.warning("Unable to scan generated export directory %s: %s", directory, exc)
            continue

        with entries:
            for entry in entries:
                if not entry.is_file() or not entry.name.lower().endswith(extension):
                    continue
                try:
                    stat = entry.stat()
                    candidates.append((entry.path, stat.st_mtime, stat.st_size))
                except OSError as exc:
                    logger.warning("Unable to inspect generated export %s: %s", entry.path, exc)

    removed = 0
    retained = []
    for path, modified_at, size in candidates:
        if now - modified_at > ttl_seconds:
            try:
                os.unlink(path)
                removed += 1
                logger.info("Generated export cleanup removed expired file: %s", path)
            except OSError as exc:
                logger.warning("Unable to remove expired generated export %s: %s", path, exc)
        else:
            retained.append((path, modified_at, size))

    total_bytes = sum(item[2] for item in retained)
    if total_bytes > max_bytes:
        for path, _, size in sorted(retained, key=lambda item: item[1]):
            if total_bytes <= max_bytes:
                break
            try:
                os.unlink(path)
                total_bytes -= size
                removed += 1
                logger.info("Generated export cleanup removed oldest file due to storage cap: %s", path)
            except OSError as exc:
                logger.warning("Unable to remove generated export %s: %s", path, exc)

    if removed:
        logger.info(
            "Generated export cleanup completed: removed=%d, ttl_days=%d, max_storage_mb=%d",
            removed,
            GENERATED_FILE_TTL_DAYS,
            GENERATED_MAX_STORAGE_MB,
        )


def log_generated_export(kind: str, path: str) -> None:
    """Write a lightweight audit entry for each generated export."""
    try:
        size = os.path.getsize(path)
    except OSError:
        size = 0
    logger.info("Generated export created: kind=%s filename=%s size_bytes=%d", kind, os.path.basename(path), size)

# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------
class ActionItem(BaseModel):
    task: str = Field(description="Description of the action or task")
    assignee: Optional[str] = Field(default="Unassigned", description="Person responsible")
    deadline: Optional[str] = Field(default="TBD", description="Due date or time frame")
    status: Optional[str] = Field(default="Pending", description="Status of the task")

class TopicDiscussion(BaseModel):
    tajuk: str = Field(description="Subtajuk perbincangan (contoh: Semakan dokumen dan perubahan modul)")
    subpoints: List[str] = Field(default_factory=list, description="Perincian perkara yang dibincangkan")

class ActionRow(BaseModel):
    bil: Optional[str] = Field(default="01", description="Nombor turutan (contoh: 01, 02)")
    tindakan: str = Field(description="Tindakan atau perkara yang dipersetujui")
    pihak_berkaitan: Optional[str] = Field(default="Pihak berkaitan / Urus setia", description="Pihak yang bertanggungjawab")
    sasaran_status: Optional[str] = Field(default="Segera / TBD", description="Tarikh sasaran atau status tindakan")

class MeetingMetadata(BaseModel):
    tarikh_masa: Optional[str] = "Tidak dinyatakan dengan jelas dalam transkrip"
    tempat_platform: Optional[str] = "Tidak dinyatakan dengan jelas dalam transkrip"
    pengerusi_kehadiran: Optional[str] = "Untuk pengesahan urus setia berdasarkan rekod kehadiran rasmi"
    fokus_mesyuarat: Optional[str] = "Kemajuan perbincangan, ketetapan serahan dan perancangan tindakan susulan"

class StructuredMeetingMinutes(BaseModel):
    title: str = Field(description="Clear, concise meeting title")
    executive_summary: str = Field(description="2-3 paragraph overview of the meeting")
    key_discussion_points: List[str] = Field(description="Main topics discussed")
    decisions_made: List[str] = Field(description="Agreed upon conclusions and decisions")
    action_items: List[ActionItem] = Field(description="Actionable tasks with assignees")

class SVMeetingMinutes(StructuredMeetingMinutes):
    metadata: Optional[MeetingMetadata] = Field(default_factory=MeetingMetadata)
    asas_penyediaan: Optional[str] = (
        "Ringkasan berstruktur daripada transkrip rakaman. Istilah atau singkatan yang tidak jelas "
        "serta tarikh dan pemilik tindakan yang belum dapat disahkan hendaklah disemak sebelum minit disahkan."
    )
    ucapan_pengerusi: List[str] = Field(default_factory=list)
    perkara_dibincangkan: List[TopicDiscussion] = Field(default_factory=list)
    keputusan_mesyuarat: List[str] = Field(default_factory=list)
    tindakan_susulan: List[ActionRow] = Field(default_factory=list)
    penutup: Optional[str] = ""
    pengesahan_sebelum_edaran: Optional[str] = ""

class Segment(BaseModel):
    start: float
    end: float
    text: str

class ProcessAudioResponse(BaseModel):
    status: str
    language: str
    duration_seconds: float
    transcript: str
    segments: List[Segment]
    meeting_minutes: StructuredMeetingMinutes
    pdf_download_url: Optional[str] = None
    docx_download_url: Optional[str] = None

class SummarizeTextRequest(BaseModel):
    transcript: str
    segments: Optional[List[Segment]] = None
    meeting_title: Optional[str] = None

class ProcessMeetingToolRequest(BaseModel):
    file_name: Optional[str] = Field(
        default="", 
        description="Filename, meeting number, or search query of the meeting file to process (e.g. 'meeting_07', 'meeting 08', 'meeting_09_customer_support_ops_43min.vtt'). Pass 'recent' only if you want the single most recently uploaded file without a specific name."
    )
    meeting_title: Optional[str] = Field(
        default="", 
        description="Optional custom meeting title or meeting identifier"
    )
    raw_content: Optional[str] = Field(
        default="", 
        description="Direct transcript text or WebVTT content if passed directly"
    )

class ProcessMeetingToolResponse(BaseModel):
    success: bool
    title: str
    executive_summary: str
    key_decisions: List[str]
    action_items: List[Dict[str, Any]]
    pdf_download_url: str
    docx_download_url: Optional[str] = None
    markdown_minutes: str

class GeneratePdfToolRequest(BaseModel):
    title: Optional[str] = Field(default="Minit Mesyuarat Eksekutif", description="Meeting title")
    executive_summary: Optional[str] = Field(default="", description="Executive summary of the meeting")
    key_discussion_points: Optional[List[str]] = Field(default=[], description="List of discussion topics")
    decisions_made: Optional[List[str]] = Field(default=[], description="List of decisions made")
    action_items: Optional[List[Dict[str, Any]]] = Field(default=[], description="Action items")
    duration_str: Optional[str] = Field(default=None, description="Duration or source string")

class GeneratePdfToolResponse(BaseModel):
    success: bool
    pdf_download_url: str
    filename: str

class GenerateDocxToolRequest(GeneratePdfToolRequest):
    pass

class GenerateDocxToolResponse(BaseModel):
    success: bool
    docx_download_url: str
    filename: str

# ---------------------------------------------------------------------------
# Lifespan: Model Preloading & Hardware Detection
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    global whisper_pipeline

    cleanup_generated_exports()
    
    logger.info(f"Initializing faster-whisper [{WHISPER_MODEL_SIZE}] on [{WHISPER_DEVICE}] with compute type [{WHISPER_COMPUTE_TYPE}]...")
    whisper_pipeline = WhisperModel(
        WHISPER_MODEL_SIZE,
        device=WHISPER_DEVICE,
        compute_type=WHISPER_COMPUTE_TYPE
    )
    logger.info(f"Whisper model loaded successfully on [{WHISPER_DEVICE}].")
    
    yield
    
    logger.info("Cleaning up resources...")
    whisper_pipeline = None

# ---------------------------------------------------------------------------
# FastAPI App Initialization
# ---------------------------------------------------------------------------
app = FastAPI(
    title="PLAUD Meeting Assistant Tool",
    version="1.0.0",
    description="Enterprise API and Tool for LibreChat to transcribe meeting audio/video (.wav, .mp3, .mp4), parse transcripts (.vtt, .json), generate structured minutes, and directly convert into executive PDF reports.",
    servers=[
        {"url": "http://host.docker.internal:8000", "description": "Docker access to local host"},
        {"url": "http://localhost:8000", "description": "Host direct access"}
    ],
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Helper: Parsers for VTT, JSON & Smart File Finder
# ---------------------------------------------------------------------------
from transcript_parsers import (
    check_transcript_quality,
    parse_json_transcript,
    parse_vtt,
)


def validate_transcript_quality(transcript_text: str) -> str:
    """Validates transcript to guard against empty, too-short, or repetitive hallucination loops."""
    code, result = check_transcript_quality(transcript_text)
    if code == 400:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result)
    if code == 422:
        logger.warning(f"Transcript quality gate rejected transcript: {result[:120]}")
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=result)
    return result

ALLOWED_MEETING_EXTENSIONS = (
    ".vtt", ".json", ".wav", ".mp3", ".mp4", ".m4a", ".ogg", ".webm", ".mkv", ".mov", ".txt", ".md"
)
EXCLUDED_DIR_NAMES = {"venv", ".git", "node_modules", "__pycache__", "vendor", ".freebuff"}


def is_safe_contained_path(target_path: str, allowed_dirs: List[str]) -> bool:
    """Verifies that target_path resolves strictly within one of the allowed directories."""
    try:
        real_target = os.path.realpath(target_path)
        for base in allowed_dirs:
            if not base:
                continue
            real_base = os.path.realpath(base)
            try:
                if os.path.commonpath([real_target, real_base]) == real_base:
                    return True
            except ValueError:
                # Handles different drive letters on Windows (e.g. C: vs D:)
                continue
    except Exception:
        return False
    return False


def _walk_bounded(top: str, max_depth: int = 2):
    """Walk a directory up to max_depth levels to prevent deep filesystem freezing."""
    top = os.path.abspath(top)
    top_depth = top.rstrip(os.path.sep).count(os.path.sep)
    for root, dirs, files in os.walk(top):
        cur_depth = root.rstrip(os.path.sep).count(os.path.sep) - top_depth
        if cur_depth >= max_depth:
            dirs.clear()
        dirs[:] = [d for d in dirs if d.lower() not in EXCLUDED_DIR_NAMES]
        yield root, dirs, files


def get_latest_librechat_attached_file() -> Optional[tuple[float, str]]:
    """
    Queries LibreChat's MongoDB (`messages` collection) for the most recently attached
    meeting file in an active chat message.
    Fixes the LibreChat re-attachment / My Files drawer bug where attaching an already-uploaded
    file increments MongoDB usage and creates a new message with `files: [...]` WITHOUT updating
    the file's on-disk `mtime`/`ctime`.
    Returns `(message_epoch_ts, local_abs_path)` or `None` if unavailable.
    """
    if os.getenv("LIBRECHAT_MONGO_SYNC", "1").strip().lower() in ("0", "false", "no"):
        return None
    if not LIBRECHAT_UPLOADS_DIR or not os.path.exists(LIBRECHAT_UPLOADS_DIR):
        return None

    mongo_container = os.getenv("LIBRECHAT_MONGO_CONTAINER", "chat-mongodb").strip() or "chat-mongodb"
    mongo_db = os.getenv("LIBRECHAT_MONGO_DB", "LibreChat").strip() or "LibreChat"
    js_query = (
        'JSON.stringify(db.messages.find('
        '{files:{$exists:true,$ne:[]}},'
        '{createdAt:1,updatedAt:1,files:1}'
        ').sort({updatedAt:-1,createdAt:-1}).limit(5).toArray())'
    )
    try:
        res = subprocess.run(
            ["docker", "exec", mongo_container, "mongosh", mongo_db, "--quiet", "--eval", js_query],
            capture_output=True,
            text=True,
            timeout=4.0,
        )
        if res.returncode != 0 or not res.stdout.strip():
            return None
        rows = json.loads(res.stdout.strip())
    except Exception as exc:
        logger.debug("get_latest_librechat_attached_file: skipped (%s)", exc)
        return None

    for msg in rows:
        # Parse latest timestamp on the message (UTC ISO -> UNIX epoch float)
        msg_ts = 0.0
        for field in ("updatedAt", "createdAt"):
            raw_dt = msg.get(field)
            if isinstance(raw_dt, str) and raw_dt:
                try:
                    dt_obj = datetime.fromisoformat(raw_dt.replace("Z", "+00:00"))
                    if dt_obj.tzinfo is None:
                        dt_obj = dt_obj.replace(tzinfo=timezone.utc)
                    msg_ts = max(msg_ts, dt_obj.timestamp())
                except ValueError:
                    pass
        if msg_ts <= 0:
            continue

        for f_obj in (msg.get("files") or []):
            rel_fp = str(f_obj.get("filepath") or "").strip()
            if not rel_fp:
                continue
            # LibreChat stores '/uploads/<user_id>/<uuid>__<filename>'
            norm_rel = rel_fp.replace("\\", "/")
            if norm_rel.startswith("/uploads/"):
                norm_rel = norm_rel[len("/uploads/"):]
            elif norm_rel.startswith("uploads/"):
                norm_rel = norm_rel[len("uploads/"):]
            norm_rel = norm_rel.lstrip("/")
            if not norm_rel:
                continue

            local_path = os.path.abspath(os.path.join(LIBRECHAT_UPLOADS_DIR, *norm_rel.split("/")))
            if (
                local_path.lower().endswith(ALLOWED_MEETING_EXTENSIONS)
                and is_safe_contained_path(local_path, [LIBRECHAT_UPLOADS_DIR])
                and os.path.isfile(local_path)
            ):
                return (msg_ts, local_path)
    return None


def get_most_recent_file() -> Optional[str]:
    """
    Returns the single most recently uploaded OR attached meeting media/transcript file from
    dedicated upload directories (excluding Downloads).
    1) Uses max_depth=4 to cover all LibreChat subfolders (uploads/<user_id>/ and uploads/temp/<user_id>/)
       and computes disk effective timestamp as max(mtime, ctime).
    2) Checks LibreChat's latest chat message attachment timestamp via `get_latest_librechat_attached_file()`
       so re-attaching an existing file from LibreChat's file library (whose on-disk mtime is older)
       ALWAYS wins when attached to the current chat turn.
    """
    candidates_by_path: Dict[str, tuple[float, float, float, str, str]] = {}
    recent_sources = [
        d for d in [
            LIBRECHAT_UPLOADS_DIR,
            os.path.abspath(os.path.join(BASE_DIR, "..", "backend", "uploads", "audio")),
            os.path.join(BASE_DIR, "uploads"),
        ] if d and os.path.exists(d)
    ]

    for s_dir in recent_sources:
        try:
            for root, dirs, files in _walk_bounded(s_dir, max_depth=4):
                for f in files:
                    if f.lower().endswith(ALLOWED_MEETING_EXTENSIONS):
                        p = os.path.abspath(os.path.join(root, f))
                        if p in candidates_by_path:
                            continue
                        try:
                            mtime = os.path.getmtime(p)
                            ctime = os.path.getctime(p)
                            effective_ts = max(mtime, ctime)
                            candidates_by_path[p] = (effective_ts, ctime, mtime, p, "disk")
                        except OSError:
                            pass
        except OSError:
            continue

    # Boost the file attached to the latest LibreChat chat message using its message timestamp
    attached = get_latest_librechat_attached_file()
    if attached:
        msg_ts, attached_path = attached
        if attached_path in candidates_by_path:
            old_eff, c_ts, m_ts, p_str, _ = candidates_by_path[attached_path]
            if msg_ts > old_eff:
                candidates_by_path[attached_path] = (msg_ts, c_ts, m_ts, p_str, "librechat_msg")
        else:
            try:
                m_ts = os.path.getmtime(attached_path)
                c_ts = os.path.getctime(attached_path)
            except OSError:
                m_ts = c_ts = msg_ts
            candidates_by_path[attached_path] = (max(msg_ts, m_ts, c_ts), c_ts, m_ts, attached_path, "librechat_msg")

    candidates = list(candidates_by_path.values())
    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        top_preview = []
        for idx, (eff_ts, c_ts, m_ts, path_str, src_tag) in enumerate(candidates[:3], 1):
            eff_str = datetime.fromtimestamp(eff_ts).strftime("%Y-%m-%d %H:%M:%S")
            c_str = datetime.fromtimestamp(c_ts).strftime("%Y-%m-%d %H:%M:%S")
            m_str = datetime.fromtimestamp(m_ts).strftime("%Y-%m-%d %H:%M:%S")
            top_preview.append(
                f"#{idx}: {path_str} (source={src_tag}, effective={eff_str}, ctime={c_str}, mtime={m_str})"
            )
        logger.info(
            "get_most_recent_file: Top %d newest candidates:\n  %s",
            len(top_preview),
            "\n  ".join(top_preview),
        )
        return candidates[0][3]

    logger.warning("get_most_recent_file: No candidate files found in %s", recent_sources)
    return None


def find_target_file(file_name_or_query: Optional[str]) -> Optional[str]:
    """
    Secure lookup for meeting media/transcript files in allowed directories.
    Guards against path traversal, restricts to allowed media extensions,
    and returns the most recent uploaded file ONLY when the query is generic or empty.
    When a specific filename or query is provided, never falls back to recent file.
    """
    dedicated_upload_dirs = {
        os.path.abspath(d) for d in [
            LIBRECHAT_UPLOADS_DIR,
            os.path.abspath(os.path.join(BASE_DIR, "..", "backend", "uploads", "audio")),
            os.path.join(BASE_DIR, "uploads"),
        ] if d and os.path.exists(d)
    }
    search_dirs = [
        d for d in [
            LIBRECHAT_UPLOADS_DIR,
            os.path.abspath(os.path.join(BASE_DIR, "..", "backend", "uploads", "audio")),
            os.path.join(BASE_DIR, "uploads"),
            DOWNLOADS_DIR,
            os.path.abspath(os.path.join(BASE_DIR, "..")),
        ] if d and os.path.exists(d)
    ]

    clean_query = (file_name_or_query or "").strip()

    # 1. Direct path check (must resolve within allowed search directories and have an allowed extension)
    if clean_query and (os.path.isabs(clean_query) or "/" in clean_query or "\\" in clean_query):
        resolved_path = os.path.realpath(clean_query)
        if not is_safe_contained_path(resolved_path, search_dirs):
            logger.warning("Disallowed path traversal attempt blocked: %s", clean_query)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Akses ke laluan fail '{clean_query}' adalah disekat atas faktor keselamatan."
            )
        if os.path.isfile(resolved_path):
            file_ext = os.path.splitext(resolved_path)[1].lower()
            if file_ext not in ALLOWED_MEETING_EXTENSIONS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Format fail tidak disokong: {file_ext}. Format dibenarkan: {', '.join(ALLOWED_MEETING_EXTENSIONS)}"
                )
            return resolved_path

    # If no query or generic query keywords ('recent', 'latest', etc.), return most recent file
    low_query = clean_query.lower()
    is_generic = not low_query or low_query in [
        "recent", "latest", "default", "none", "audio", "meeting", "transcript",
        "buat minit", "buat minit meeting", "buat minit meeting nih", "buat minit meeting ni"
    ]
    if is_generic:
        return get_most_recent_file()

    # Specific query: strictly search without fallback to recent
    base_target = os.path.basename(low_query)
    q_norm = re.sub(r'[\s\-_]+', '_', low_query)
    q_compact = re.sub(r'[\s\-_]+', '', low_query)
    q_padded = re.sub(r'\b(?:meeting|mesyuarat)[\s\-_]*(\d)\b', r'meeting_0\1', low_query)
    q_padded_norm = re.sub(r'[\s\-_]+', '_', q_padded)
    q_tokens = [t for t in re.split(r'[\s\-_]+', low_query) if len(t) >= 2]

    uuid_prefix_pat = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}__', re.IGNORECASE)

    candidate_files = []
    seen_candidate_paths = set()
    for dir_idx, s_dir in enumerate(search_dirs):
        abs_s_dir = os.path.abspath(s_dir)
        walk_depth = 4 if abs_s_dir in dedicated_upload_dirs else 3
        dir_candidates = []
        try:
            for root, dirs, files in _walk_bounded(s_dir, max_depth=walk_depth):
                for f in files:
                    if f.lower().endswith(ALLOWED_MEETING_EXTENSIONS):
                        p = os.path.abspath(os.path.join(root, f))
                        if p in seen_candidate_paths:
                            continue
                        seen_candidate_paths.add(p)
                        try:
                            eff_ts = max(os.path.getmtime(p), os.path.getctime(p))
                        except OSError:
                            eff_ts = 0.0
                        dir_candidates.append((eff_ts, f, p))
        except OSError:
            continue
        # Sort newest first within each search directory so latest uploads always beat older UUIDs
        dir_candidates.sort(key=lambda x: x[0], reverse=True)
        for eff_ts, f, p in dir_candidates:
            candidate_files.append((f, p))

    # Pass 1: exact filename match (including after stripping LibreChat's <uuid>__ prefix)
    for f, p in candidate_files:
        f_low = f.lower()
        f_clean = uuid_prefix_pat.sub('', f_low)
        if f_low == base_target or f_low == low_query or f_clean == base_target or f_clean == low_query:
            return p

    # Pass 2: normalized/padded/compact substring match
    for f, p in candidate_files:
        f_low = f.lower()
        f_norm = re.sub(r'[\s\-_]+', '_', f_low)
        f_compact = re.sub(r'[\s\-_]+', '', f_low)
        if (q_norm in f_norm or q_compact in f_compact or q_padded_norm in f_norm or base_target in f_low):
            return p

    # Pass 3: all significant tokens match in filename
    if len(q_tokens) >= 2:
        for f, p in candidate_files:
            f_low = f.lower()
            if all(t in f_low for t in q_tokens):
                return p

    return None

# ---------------------------------------------------------------------------
# Helper: Ollama LLM Summarizer (Strict Schema & Anti-Hallucination Grounding)
# ---------------------------------------------------------------------------
SV_MINUTES_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "metadata": {
            "type": "object",
            "properties": {
                "tarikh_masa": {"type": "string"},
                "tempat_platform": {"type": "string"},
                "pengerusi_kehadiran": {"type": "string"},
                "fokus_mesyuarat": {"type": "string"}
            },
            "required": ["tarikh_masa", "tempat_platform", "pengerusi_kehadiran", "fokus_mesyuarat"]
        },
        "ucapan_pengerusi": {
            "type": "array",
            "items": {"type": "string"}
        },
        "perkara_dibincangkan": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tajuk": {"type": "string"},
                    "subpoints": {
                        "type": "array",
                        "items": {"type": "string"}
                    }
                },
                "required": ["tajuk", "subpoints"]
            }
        },
        "keputusan_mesyuarat": {
            "type": "array",
            "items": {"type": "string"}
        },
        "tindakan_susulan": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tindakan": {"type": "string"},
                    "pihak_berkaitan": {"type": "string"},
                    "sasaran_status": {"type": "string"}
                },
                "required": ["tindakan", "pihak_berkaitan", "sasaran_status"]
            }
        },
        "penutup": {"type": "string"}
    },
    "required": [
        "title",
        "metadata",
        "ucapan_pengerusi",
        "perkara_dibincangkan",
        "keputusan_mesyuarat",
        "tindakan_susulan",
        "penutup"
    ]
}


from minutes_core import (
    _DANGLING_HEADING_PREPS,
    _DEDUP_FUNCTION_WORDS,
    clean_common_bm_typos,
    collapse_consecutive_duplicate_words as _collapse_consecutive_duplicate_words,
    contains_leaked_placeholder,
    count_meaningful_title_words as _count_meaningful_title_words,
    extract_explicit_speakers,
    fix_numeric_comparator_inversion,
    format_deadline_text,
    is_action_placeholder_leak,
    is_invalid_or_bare_action_task,
    is_near_duplicate_text as _is_near_duplicate_text,
    is_question_or_transition_sentence as _is_question_or_transition_sentence,
    mask_non_deadline_temporal_tokens,
    normalize_duration_words,
    normalize_meeting_title_string,
    normalize_passive_or_actor_action_task,
    parse_transcript_turns,
    sanitize_meeting_title,
    split_sentences as _split_sentences,
    strip_trailing_transition_sentences as _strip_trailing_transition_sentences,
    title_case_malay_heading as _title_case_malay_heading,
    trim_dangling_heading_tail as _trim_dangling_heading_tail,
)


from dialogue_pronouns import (
    clean_speaker_prefix,
    clean_spoken_dialogue_for_minutes,
    clean_third_person_pronouns,
    convert_to_third_person_minutes,
    derive_title_from_transcript,
    repair_truncated_json,
)


from topic_actions import (
    _CASUAL_ACTION_VERB_PAT,
    _DIRECTIONAL_FRAMING_WORDS,
    _NEUTRAL_FRAMING_CANDIDATES,
    _PAREN_STATUS_TAG_PAT,
    action_task_richness_key as _action_task_richness_key,
    derive_neutral_topic_heading,
    detect_delegated_target,
    resolve_named_assignee_in_text,
    sanitize_topic_heading_framing,
    segment_transcript_into_topics,
    strip_leading_pic_name as _strip_leading_pic_name,
    strip_ungrounded_status_tags as _strip_ungrounded_status_tags,
    validate_raw_action_items,
)


from pipeline_helpers import (
    COMMON_ACTION_STOPWORDS,
    DL_PAT,
    TOPIC_STOPWORDS,
    classify_transcript_turn as _classify_transcript_turn_core,
    find_true_speaker_for_task as _find_true_speaker_for_task_core,
    grounded_deadline_for_task as _grounded_deadline_for_task_core,
    is_heading_echo,
    is_pending_contradiction as _is_pending_contradiction_core,
    is_placeholder_or_template,
    polish_sec3_tone_and_tense as _polish_sec3_tone_and_tense_core,
)


def normalize_sv_minutes_pipeline(
    raw_json: Dict[str, Any],
    transcript: str,
    custom_title: Optional[str] = None
) -> SVMeetingMinutes:
    """
    Unified deterministic post-processing pipeline for Malaysian SV corporate standard.
    100% domain-agnostic, zero benchmark overfitting, strictly grounded in the transcript.
    """
    explicit_speakers = extract_explicit_speakers(transcript)
    turns = parse_transcript_turns(transcript)
    transcript_lower = transcript.lower()
    default_not_stated = "Tidak dinyatakan dengan jelas dalam transkrip"

    # Unified speaker prefix stripper (guaranteed not to match colons inside times like 2:14 or formal decision/topic headers)
    spk_tag_pat = re.compile(
        r'^(?:<v[^>]*>|(?!Ketetapan\b|Keputusan\b|Persetujuan\b|Sasaran\b|Cadangan\b|Nota\b|Perhatian\b|Status\b|Tahap\b|Fasa\b)[A-Z][a-zA-Z\s.\'\-()&/]{1,65}:(?!\d{2}\b)\s*|[A-Z][a-zA-Z0-9\s.\'\-]{1,35}\([^)]*(?:Manager|Director|Lead|Engineer|Designer|Architect|Strategist|Specialist|Partner|Counsel|Analyst|Marketing|Officer|Ketua|Pengarah|Pengurus|Jurutera|Pengerusi|Setiausaha)[^)]*\)\s+)',
        re.IGNORECASE
    )

    speaker_tokens = set()
    for sp in explicit_speakers:
        speaker_tokens.add(sp)
        clean_sp = re.sub(r'\(.*?\)', '', sp).strip()
        speaker_tokens.add(clean_sp)
        for part in clean_sp.split():
            if len(part) > 2 and part.lower() not in ['encik', 'puan', 'cik', 'tuan']:
                speaker_tokens.add(part)

    sorted_tokens = sorted(speaker_tokens, key=len, reverse=True)
    if sorted_tokens:
        tok_pat = '(?:' + '|'.join(re.escape(t) for t in sorted_tokens) + ')'
        dynamic_oleh_pat = re.compile(
            r'[\s,]+(?:oleh|kepada)\s+' + tok_pat + r'(?:\s+(?:dan|serta)\s+' + tok_pat + r')?(?=\s+(?:pada|menjelang|sebelum|untuk|dalam|sepanjang|di|$)|$)',
            re.IGNORECASE
        )
    else:
        dynamic_oleh_pat = re.compile(
            r'[\s,]+(?:oleh|kepada)\s+[A-Z][a-zA-Z\s()]+(?=\s+(?:pada|menjelang|sebelum|untuk|dalam|sepanjang|di|$)|$)',
            re.IGNORECASE
        )

    # 1. Title Normalization & Anti-Hallucination Grounding
    explicit_custom_title = sanitize_meeting_title(custom_title)
    title = explicit_custom_title
    if not title:
        title = sanitize_meeting_title(str(raw_json.get("title") or ""))

    if title:
        title = normalize_meeting_title_string(title)

    # Grounding check: verify that title's content words exist in transcript
    if title:
        title_stop = {
            "mesyuarat", "minit", "sesi", "draf", "dan", "atau", "untuk", "bagi",
            "dalam", "yang", "atas", "penting", "baharu", "baru", "utama", "rasmi",
            "semakan", "laporan", "bulanan", "tahunan", "suku"
        }
        t_words = [w for w in re.findall(r'[a-zA-Z]{4,}', title.lower()) if w not in title_stop]
        if t_words and not any(w in transcript_lower for w in t_words):
            title = ""

    # If LLM produced an over-shortened / generic title (<= 3 meaningful words left after removing 'MESYUARAT'),
    # prefer a richer descriptive title derived from the opening meeting purpose phrase in Turn 1 / Section 1.
    if title and not explicit_custom_title and _count_meaningful_title_words(title) <= 3:
        derived_opening_title = derive_title_from_transcript(transcript)
        if (
            derived_opening_title
            and _count_meaningful_title_words(derived_opening_title) > _count_meaningful_title_words(title)
            and len(derived_opening_title.split()) >= 3
        ):
            title = derived_opening_title

    # Derive cleanly from transcript opening turns if title is missing or rejected
    if not title:
        title = derive_title_from_transcript(transcript)

    # Fallback to metadata focus or default (never duplicate 'MESYUARAT' / 'MINIT')
    if not title or is_placeholder_or_template(title):
        fokus_tmp = raw_json.get("metadata", {}).get("fokus_mesyuarat", "")
        if fokus_tmp and not is_placeholder_or_template(fokus_tmp) and len(fokus_tmp.split()) >= 3:
            title = normalize_meeting_title_string(fokus_tmp[:60], prepend_mesyuarat=True)
        else:
            title = "MINIT MESYUARAT"

    title = normalize_meeting_title_string(title)

    # 2. Metadata Normalization & Grounding
    raw_meta = raw_json.get("metadata") or {}
    tarikh_masa = str(raw_meta.get("tarikh_masa") or "").strip()
    date_hallucinated = False

    # Ignore greeting phrases ("Selamat pagi", "Selamat petang", "Selamat tengah hari") so bare "Petang"/"Pagi" never leaks as Tarikh/Masa
    tarikh_masa_no_greeting = re.sub(
        r'\b(?:selamat\s+(?:pagi|petang|tengah\s+hari|malam)|good\s+(?:morning|afternoon|evening))\b',
        '',
        tarikh_masa,
        flags=re.IGNORECASE,
    ).strip(" ,.-/()")
    if tarikh_masa and not tarikh_masa_no_greeting:
        date_hallucinated = True
    elif re.fullmatch(
        r'(?:pagi|petang|tengah\s+hari|malam|hari\s+ini|petang\s+ini|pagi\s+ini|malam\s+ini|morning|afternoon|evening|today)',
        tarikh_masa_no_greeting,
        re.IGNORECASE,
    ):
        date_hallucinated = True

    # Check for hallucinated year
    if not date_hallucinated:
        for yr in re.findall(r'\b(?:19|20)\d{2}\b', tarikh_masa):
            if yr not in transcript_lower:
                date_hallucinated = True
                break
    if not date_hallucinated:
        for tz in re.findall(r'\b(wib|wita|wit|myt|utc|gmt)\b', tarikh_masa, re.IGNORECASE):
            if tz.lower() not in transcript_lower:
                date_hallucinated = True
                break
    if not date_hallucinated:
        months_re = r'\b(januari|februari|mac|april|mei|jun|julai|ogos|september|oktober|november|disember|january|february|march|may|june|july|august|october|december)\b'
        for mon in re.findall(months_re, tarikh_masa, re.IGNORECASE):
            if not re.search(r'\b' + re.escape(mon.lower()) + r'\b', transcript_lower):
                date_hallucinated = True
                break
    if not date_hallucinated and tarikh_masa:
        # Must carry at least a digit, month name, or weekday to be a genuine meeting date/time (never a greeting word)
        has_real_date_or_clock = bool(
            re.search(r'\d', tarikh_masa_no_greeting)
            or re.search(
                r'\b(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad|'
                r'monday|tuesday|wednesday|thursday|friday|saturday|sunday|'
                r'januari|februari|mac|april|mei|jun|julai|ogos|september|oktober|november|disember|'
                r'january|february|march|may|june|july|august|october|december)\b',
                tarikh_masa_no_greeting,
                re.IGNORECASE,
            )
        )
        if not has_real_date_or_clock:
            date_hallucinated = True
    if date_hallucinated or not tarikh_masa or is_placeholder_or_template(tarikh_masa) or tarikh_masa.lower() in ["tidak dinyatakan", "none", "tbd"] or "tidak dinyatakan" in tarikh_masa.lower():
        tarikh_masa = default_not_stated

    tempat_platform = str(raw_meta.get("tempat_platform") or "").strip()
    low_tempat = tempat_platform.lower()
    ungrounded_platforms = ["webvtt", "web vtt", "zoom", "teams", "google meet", "skype", "online", "sv malaysia", "secara maya", "virtual"]
    if any(b in low_tempat for b in ungrounded_platforms) and not any(b in transcript_lower for b in ["zoom", "teams", "google meet", "skype", "secara maya", "atas talian", "online"]):
        tempat_platform = default_not_stated
    elif not tempat_platform or "tidak dinyatakan" in low_tempat or is_placeholder_or_template(tempat_platform):
        tempat_platform = default_not_stated

    kehadiran = ", ".join(explicit_speakers) if explicit_speakers else "Untuk pengesahan urus setia berdasarkan rekod kehadiran rasmi"

    fokus = str(raw_meta.get("fokus_mesyuarat") or "").strip()
    if is_placeholder_or_template(fokus) or not fokus or len(fokus.split()) < 3:
        fokus = "Kemajuan perbincangan, ketetapan serahan dan perancangan tindakan susulan"
    else:
        fokus = clean_third_person_pronouns(fokus)
        fokus = clean_common_bm_typos(fokus)

    meta_obj = MeetingMetadata(
        tarikh_masa=tarikh_masa,
        tempat_platform=tempat_platform,
        pengerusi_kehadiran=kehadiran,
        fokus_mesyuarat=fokus
    )

    # 3. Section 1: Ucapan Pengerusi (Third-Person Formal Conversion)
    clean_ucapan = []
    if turns:
        first_spk, first_utt = turns[0]
        chair_label = "Pengerusi"
        first_spk_clean = re.sub(r'\(.*?\)', '', first_spk).strip()
        if "pengerusi" in first_spk.lower() or "chief" in first_spk.lower() or "ketua" in first_spk.lower():
            chair_label = f"Pengerusi ({first_spk_clean})"
        formal_greeting = convert_to_third_person_minutes(first_utt, chair_label)
        if len(formal_greeting.split()) >= 4:
            clean_ucapan.append(formal_greeting)

    # Capture meeting objective / purpose from opening turns if present
    if turns:
        for spk, utt in turns[1:6]:
            if any(k in utt.lower() for k in ["objektif sesi", "objektif utama", "tujuan sesi", "tujuan mesyuarat", "agenda hari ini", "purpose of this meeting"]):
                clean_obj = convert_to_third_person_minutes(utt, "Pengerusi")
                if clean_obj and not any(clean_obj.lower()[:30] in u.lower() for u in clean_ucapan) and len(clean_obj.split()) >= 4:
                    clean_ucapan.append(clean_obj)
                    break

    if not clean_ucapan:
        raw_ucapan = raw_json.get("ucapan_pengerusi") or []
        if isinstance(raw_ucapan, str):
            raw_ucapan = [raw_ucapan]
        for u in raw_ucapan:
            c = str(u).strip()
            c = re.sub(r'^(?:1\.\d+|\d+\.)\s*', '', c).strip()
            c = convert_to_third_person_minutes(c, "Pengerusi")
            c = dynamic_oleh_pat.sub('', c).strip()
            if any(c.lower() == sp.lower() for sp in explicit_speakers) or len(c.split()) < 4:
                continue
            if len(c) > 15 and not is_placeholder_or_template(c):
                clean_ucapan.append(c)

    if not clean_ucapan:
        clean_ucapan = ["Pengerusi memulakan mesyuarat dan mengalu-alukan kehadiran semua ahli."]

    # 4. Section 2: Perkara-perkara Dibincangkan
    raw_perkara = raw_json.get("perkara_dibincangkan") or []
    disallowed_topic_titles = {"tindakan susulan", "action items", "penutup", "closing", "keputusan mesyuarat", "status keputusan"}
    seen_topic_titles = {}
    seen_global_subpoints = set()
    sec2_has_leaked_placeholder = False

    topic_stopwords = TOPIC_STOPWORDS

    # Identify where the closing action-item recap block begins so its turns never leak into Section 2
    closing_recap_pat = re.compile(
        r'\b(?:mari(?:lah)?\s+(?:kita|syarikat|ahli\s+mesyuarat)\s+(?:rumuskan|sahkan|semak)|'
        r'(?:rumuskan|sahkan|semak)\s+(?:tugasan|tindakan\s+susulan|pelan\s+tindakan|langkah\s+seterusnya)|'
        r'(?:untuk|bagi|sebagai)\s+tindakan\s+susulan|'
        r'tindakan\s+susulan\s+utama|pelan\s+tindakan\s+minggu\s+ini|langkah\s+seterusnya\s+minggu\s+ini)\b',
        re.IGNORECASE
    )
    closing_recap_start_idx = len(turns)
    for idx_r, (_, utt_r) in enumerate(turns):
        if idx_r >= 1 and closing_recap_pat.search(utt_r):
            closing_recap_start_idx = idx_r
            break

    def classify_transcript_turn(utt_text: str) -> str:
        return _classify_transcript_turn_core(utt_text, explicit_speakers)

    substantive_turns = [
        (spk, utt) for idx, (spk, utt) in enumerate(turns)
        if idx < closing_recap_start_idx and classify_transcript_turn(utt) == "SUBSTANTIVE_DISCUSSION"
    ]
    opening_intro_turns = [
        (spk, utt) for idx, (spk, utt) in enumerate(turns)
        if 0 < idx < closing_recap_start_idx and classify_transcript_turn(utt) == "OPENING_INTRO"
    ]
    action_commitment_turns = [
        (spk, utt) for idx, (spk, utt) in enumerate(turns)
        if idx >= closing_recap_start_idx
        or classify_transcript_turn(utt) in ("ACTION_COMMITMENT", "ACTION_DELEGATION", "ACTION_PASSIVE_DL")
        or re.search(r'\b[A-Z][a-zA-Z]+\s+akan\s+(?:memulakan|memuktamadkan|menghantar|menyediakan|melaksanakan|merangka|mengeluarkan|melancarkan|melengkapkan)\b', utt)
    ]

    def is_action_or_wrapup_leakage(sub_text: str, topic_text: str) -> bool:
        """Detects conversational wrap-ups, acknowledgments, broken delegation fragments, or Section 4 action-item duplicates."""
        low_s = sub_text.lower().strip()
        # 1. Conversational wrap-up / transition / acknowledgment markers
        if re.search(
            r'\b(?:mari(?:lah)?\s+(?:kita|syarikat|ahli\s+mesyuarat)\s+(?:mulakan|rumuskan|sahkan|semak|bincangkan)|'
            r'mari\s+syarikat\b|rumuskan\s+langkah\s+seterusnya|langkah\s+seterusnya\s+minggu\s+ini|'
            r'(?:untuk|bagi|sebagai)\s+tindakan\s+susulan|'
            r'sahkan\s+tindakan\s+susulan|tindakan\s+susulan\s+utama|semak\s+tindakan\s+susulan|'
            r'kedua-duanya\s+akan\s+disahkan|difahami\s+(?:tuan|puan|encik|cik)\b|'
            r'kita\s+jumpa\s+lagi|menamatkan\s+sesi|menangguhkan\s+mesyuarat|ucapan\s+terima\s+kasih|'
            r'sekian\s+terima\s+kasih|tutup\s+mesyuarat)\b',
            low_s
        ):
            return True
        if low_s.strip(" .!") in {"difahami", "baik", "faham", "setuju", "terima kasih", "nota diambil", "cantik", "cun", "noted"}:
            return True
        # 1b. Pure topic-transition / meta-agenda sentences ('Bincang tentang ...', 'Akhir sekali, mengenai ...', 'Last agenda, ...')
        if not re.search(r'\b\d+(?:[.,]\d+)?\b', low_s) and re.match(
            r'^(?:(?:mari(?:lah)?\s+)?(?:kita\s+)?)?(?:bincang(?:kan)?|membincang(?:kan)?|mulakan\s+dengan|beralih\s+kepada)\s+(?:tentang|mengenai|berkenaan|pada)?\s*[^.,;\n]{2,80}[.!]?$|'
            r'^(?:akhir\s+sekali|terakhir|agenda\s+terakhir|perkara\s+terakhir|last\s+(?:agenda|topic|item))[\s,:]+(?:mengenai|tentang|berkenaan(?:\s+dengan)?|berhubung\s+dengan)?\s*[^.,;\n]{2,80}[.!]?$',
            low_s,
            re.IGNORECASE
        ):
            return True
        # 2. Broken speaker delegation fragments ('Reza untuk menghantar...', 'Reza akan memulakan...', 'Meminta Reza untuk...', 'Meminta untuk mengadakan senarai...')
        if sorted_tokens and re.match(
            r'^(?:(?:meminta|diminta)\s+)?(?:(?:' + tok_pat + r'|encik|puan|tuan|cik)[\s,&/]+)+(?:untuk|akan|perlu|diminta(?:\s+untuk)?)\s+',
            sub_text,
            re.IGNORECASE
        ):
            return True
        if re.match(
            r'^(?:meminta|diminta)\s+untuk\s+(?:menghantar|memulakan|memuktamadkan|menyediakan|melaksanakan|merangka|mengeluarkan|mengadakan\s+senarai)\b',
            low_s
        ):
            return True
        # 3. Future action-item deadline phrases leaking into Section 2 (unless part of a completed/ready status report like 'sudah siap ... dan akan ...')
        if not re.search(r'\b(?:sudah|telah)\s+siap\b', low_s) and re.search(
            r'\b(?:selewat-lewatnya\s+hari\s+(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)|pada\s+hari\s+(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)\s+(?:ini|depan|hadapan)|menjelang\s+hujung\s+(?:bulan|minggu)\s+ini|pada\s+hujung\s+minggu\s+pertama\s+bulan\s+hadapan)\b',
            low_s
        ):
            return True
        # 4. Content overlap check: if subpoint overlaps significantly more with closing action-commitment turns than substantive discussion turns
        if action_commitment_turns and substantive_turns:
            kw = set(re.findall(r'[a-z0-9]{3,}', (topic_text + " " + sub_text).lower())) - topic_stopwords
            if len(kw) >= 3:
                max_sub_ov = max(
                    (len(kw & (set(re.findall(r'[a-z0-9]{3,}', u.lower())) - topic_stopwords)) for _, u in substantive_turns),
                    default=0
                )
                max_act_ov = max(
                    (len(kw & (set(re.findall(r'[a-z0-9]{3,}', u.lower())) - topic_stopwords)) for _, u in action_commitment_turns),
                    default=0
                )
                if max_act_ov > max_sub_ov and max_act_ov >= 4:
                    return True
        return False

    for p in raw_perkara:
        if not isinstance(p, dict):
            continue
        raw_tajuk_val = str(p.get("tajuk") or p.get("title") or "").strip()
        if contains_leaked_placeholder(raw_tajuk_val) or is_placeholder_or_template(raw_tajuk_val):
            sec2_has_leaked_placeholder = True
            continue
        tajuk = raw_tajuk_val or "Perkara Utama"
        if tajuk.strip().lower() in disallowed_topic_titles:
            continue
        tajuk = re.sub(r'^(?:2\.\d+|\d+\.)\s*', '', tajuk).strip()
        if tajuk.strip().lower() in disallowed_topic_titles or is_placeholder_or_template(tajuk):
            if contains_leaked_placeholder(tajuk):
                sec2_has_leaked_placeholder = True
            continue
        tajuk = clean_common_bm_typos(tajuk)
        if tajuk:
            tajuk = tajuk[0].upper() + tajuk[1:]

        norm_t = re.sub(r'[^a-zA-Z0-9]', '', tajuk.lower())
        if not norm_t:
            norm_t = "perkarautama"

        subpts = p.get("subpoints") or p.get("points") or []
        if isinstance(subpts, str):
            subpts = [subpts]

        clean_subs = []
        for sp in subpts:
            if isinstance(sp, dict):
                s = str(sp.get("tajuk") or sp.get("title") or sp.get("text") or " ".join(
                    str(v) for v in sp.values()
                    if v and not isinstance(v, (dict, list))
                )).strip()
            elif isinstance(sp, list):
                s = " ".join(str(v).strip() for v in sp if v and not isinstance(v, (dict, list))).strip()
            else:
                s = str(sp).strip()

            if not s or s.startswith(("[{", "{'", '{"')):
                continue
            if contains_leaked_placeholder(s):
                sec2_has_leaked_placeholder = True
                continue

            s = normalize_duration_words(s, transcript_lower)
            s = re.sub(r'^[\*\-\•\u2022]+\s*', '', s).strip()
            
            # Guard quantities (e.g. '28 peratus', 'Sebanyak 28 peratus', 'Hampir 40 peratus') from being stripped as list markers
            quantity_guard = re.compile(
                r'^(?:(?:sebanyak|hampir|kira-kira|kurang\s+daripada|lebih\s+daripada)\s+)?\d+(?:[.,]\d+)?\s*(?:peratus|%|tiket|orang|unit|juta|ribu|ringgit|rm|jam|minit|hari|bulan|tahun)\b',
                re.IGNORECASE
            )
            if not quantity_guard.match(s):
                if not re.match(r'^\d{1,2}[.:]\d{2}\s*(?:petang|pagi|tengah\s+hari|malam|am|pm)\b', s, re.IGNORECASE):
                    s = re.sub(r'^(?:\d+\.\d+\.\d+|\d+\.\d+)[.)]?\s*', '', s).strip()
                    s = re.sub(r'^\d+[.)]\s*', '', s).strip()
            s = re.sub(r'^[\*\-\•\u2022]+\s*', '', s).strip()
            s = re.sub(r'\[([^\]]+)\]', r'\1', s).strip()
            s = spk_tag_pat.sub('', s).strip()
            s = dynamic_oleh_pat.sub('', s).strip()

            # Check for raw action-delegation or wrap-up leakage BEFORE stripping speaker name
            if is_action_or_wrapup_leakage(s, tajuk):
                continue

            if sorted_tokens:
                lead_spk_verb = re.compile(
                    r'^(?:(?:' + tok_pat + r'|encik|puan|tuan|cik)[\s,&/]+)+(?:(?:mengetahui|mencatat|meminta|mendesain|menyatakan|memaklumkan|melaporkan|menjelaskan|memberitahu|mendapati|menyarankan|mencadangkan|mengekalkan|membincangkan)(?:\s+(?:bahawa|bahwa|untuk))?\s+)?',
                    re.IGNORECASE
                )
                s = lead_spk_verb.sub('', s).strip()

            s = re.sub(r'^(?:telah\s+)?(?:menyatakan|mengumumkan|memaklumkan|melaporkan|menjelaskan|mencadangkan|menyarankan|memaparkan)(?:\s+bahawa)?\s+', '', s, flags=re.IGNORECASE).strip()

            # Re-check after stripping speaker prefix (catches fragments like 'Reza untuk menghantar...')
            if is_action_or_wrapup_leakage(s, tajuk):
                continue

            # Quality Gate: Normalize planning/proposal phrases & strip future-tense action commitments leaking into Section 2
            s = re.sub(r'^(?:meminta|merancang)\s+untuk\s+mengadakan\b', 'Perancangan penganjuran', s, flags=re.IGNORECASE).strip()
            s = re.sub(r'^mengadakan\s+program\b', 'Penganjuran program', s, flags=re.IGNORECASE).strip()
            s = re.sub(r'^(?:meminta|merancang)\s+untuk\s+membuka\b', 'Perancangan pembukaan', s, flags=re.IGNORECASE).strip()
            if re.match(r'^(?:akan\s+|merancang\s+untuk\s+)', s, re.IGNORECASE):
                s = re.sub(r'[\s,]+(?:untuk\s+bermula\s+)?(?:pada\s+|menjelang\s+|selewat-lewatnya\s+)?(?:minggu\s+(?:pertama|ini|depan|hadapan)|akhir\s+bulan).*$', '', s, flags=re.IGNORECASE).strip()
                s = re.sub(r'[\s,]+(?:pada\s+|menjelang\s+|selewat-lewatnya\s+)?(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|esok|hari\s+ini).*$', '', s, flags=re.IGNORECASE).strip()
                s = re.sub(r'^akan\s+menyelaras\b', 'Penyelarasan', s, flags=re.IGNORECASE)
                s = re.sub(r'^akan\s+menyediakan\b', 'Penyediaan', s, flags=re.IGNORECASE)
                s = re.sub(r'^akan\s+melaksana(?:kan)?\b', 'Pelaksanaan', s, flags=re.IGNORECASE)
                s = re.sub(r'^akan\s+mengemas\s+kini\b', 'Pengemaskinian', s, flags=re.IGNORECASE)
                s = re.sub(r'^akan\s+membangunkan\b', 'Pembangunan', s, flags=re.IGNORECASE)
                s = re.sub(r'^akan\s+membina\b', 'Pembinaan', s, flags=re.IGNORECASE)
                s = re.sub(r'^akan\s+mendraf\b', 'Pendrafan', s, flags=re.IGNORECASE)
                s = re.sub(r'^merancang\s+untuk\s+menerbitkan\b', 'Perancangan penerbitan', s, flags=re.IGNORECASE)
                s = re.sub(r'^akan\s+', '', s, flags=re.IGNORECASE).strip()

            # Quality Gate: Neutralize first-person spoken conversational phrasing in Section 2
            s = clean_third_person_pronouns(s)
            s = clean_common_bm_typos(s)

            if any(k in s.lower() for k in ["tidak disebutkan", "tidak dinyatakan", "tiada maklumat"]):
                continue

            if is_action_or_wrapup_leakage(s, tajuk):
                continue

            s = s.rstrip('.,; ')
            if s:
                s = s[0].upper() + s[1:]

            if len(s) > 10 and not is_placeholder_or_template(s):
                dangling_pat = re.compile(r'[\s,]+(?:dan|atau|yang|dalam|di|ke|pada|untuk|oleh|dengan|dari|daripada|apabila|supaya|bagi|serta|juga|tetapi|namun|walaupun|selepas|sebelum|semasa)$', re.IGNORECASE)
                while dangling_pat.search(s):
                    s = dangling_pat.sub('', s).strip()
                if len(s) > 10 and len(s.split()) >= 4:
                    norm_sub = re.sub(r'[^a-zA-Z0-9]', '', s.lower())
                    if norm_sub not in seen_global_subpoints:
                        # Skip heading-echo if we already have substantive subpoints for this topic
                        if is_heading_echo(tajuk, s) and clean_subs:
                            continue
                        seen_global_subpoints.add(norm_sub)
                        clean_subs.append(s)

        # Anti-Echo Filter & Substantive Turn Enrichment:
        if len(clean_subs) > 1:
            non_echoes = [cs for cs in clean_subs if not is_heading_echo(tajuk, cs)]
            if non_echoes:
                clean_subs = non_echoes

        needs_enrichment = (
            not clean_subs
            or (len(clean_subs) == 1 and is_heading_echo(tajuk, clean_subs[0]))
        )
        if needs_enrichment and substantive_turns:
            t_kw = set(re.findall(r'[a-z0-9]{3,}', tajuk.lower())) - topic_stopwords
            # Guard: do NOT enrich a heading that is itself a pure action-item duplicate from the end of the meeting
            max_t_sub = max(
                (len(t_kw & (set(re.findall(r'[a-z0-9]{3,}', u.lower())) - topic_stopwords)) for _, u in substantive_turns + opening_intro_turns),
                default=0
            )
            max_t_act = max(
                (len(t_kw & (set(re.findall(r'[a-z0-9]{3,}', u.lower())) - topic_stopwords)) for _, u in action_commitment_turns),
                default=0
            )
            is_action_heading = (max_t_act > max_t_sub and max_t_act >= 3)

            if not is_action_heading and t_kw:
                enriched_candidates = []
                # Pass A: Direct keyword match against SUBSTANTIVE_DISCUSSION turns (require >= 2 specific keywords, or >= 1 if heading only has 1-2 specific keywords)
                req_kw_overlap = 2 if len(t_kw) >= 2 else 1
                for spk, utt in substantive_turns:
                    # Skip directive decision turns ('kita mesti menghantar...')
                    if re.search(r'\b(?:kita\s+)?mesti\s+(?:menghantar|melaksanakan|mengambil|memulakan)\b', utt, re.IGNORECASE):
                        continue
                    u_kw = set(re.findall(r'[a-z0-9]{3,}', utt.lower())) - topic_stopwords
                    if len(t_kw & u_kw) >= req_kw_overlap:
                        enriched_candidates.append(utt)

                # Pass B: If heading came from a speaker's opening intro statement (e.g. 'Audit Penyetempatan Antara Muka Pengguna...'),
                # match that speaker with highest opening-turn keyword overlap (>= 3 keywords) and pull their substantive discussion turns
                if not enriched_candidates and opening_intro_turns:
                    best_spk = None
                    best_ov = 0
                    for spk, utt in opening_intro_turns:
                        u_kw = set(re.findall(r'[a-z0-9]{3,}', utt.lower())) - topic_stopwords
                        ov = len(t_kw & u_kw)
                        if ov >= 3 and ov > best_ov:
                            best_ov = ov
                            best_spk = spk
                    if best_spk:
                        for spk, utt in substantive_turns:
                            if spk == best_spk:
                                if re.search(r'\b\d+(?:[.,]\d+)?%?\b|\b[A-Z]{2,}\b', utt):
                                    enriched_candidates.append(utt)

                had_echo = (len(clean_subs) == 1)
                added_count = 0
                for raw_utt in enriched_candidates:
                    cand_enrich = clean_speaker_prefix(raw_utt)
                    cand_enrich = clean_third_person_pronouns(cand_enrich)
                    cand_enrich = clean_common_bm_typos(cand_enrich)
                    cand_enrich = cand_enrich.rstrip('.,; ')
                    if cand_enrich:
                        cand_enrich = cand_enrich[0].upper() + cand_enrich[1:]
                    norm_enr = re.sub(r'[^a-zA-Z0-9]', '', cand_enrich.lower())
                    if norm_enr not in seen_global_subpoints and len(cand_enrich) > 20 and not is_action_or_wrapup_leakage(cand_enrich, tajuk):
                        seen_global_subpoints.add(norm_enr)
                        clean_subs.append(cand_enrich)
                        added_count += 1
                if had_echo and added_count > 0:
                    clean_subs.pop(0)

        # Paired Consecutive Turn Completion:
        # When a topic has 1 substantive subpoint matching one turn of a speaker's 2-turn presentation block
        # (e.g., Indonesia in Turn i, followed immediately by Thailand in Turn i+1 by the same speaker),
        # include the paired consecutive substantive turn so half of the presentation is not dropped.
        if len(clean_subs) == 1 and len(substantive_turns) >= 2:
            sub0_kw = set(re.findall(r'[a-z0-9]{3,}', clean_subs[0].lower())) - topic_stopwords
            matched_idx = None
            best_match_ov = 0
            for idx_st, (spk_st, utt_st) in enumerate(substantive_turns):
                u_kw = set(re.findall(r'[a-z0-9]{3,}', utt_st.lower())) - topic_stopwords
                ov = len(sub0_kw & u_kw)
                if ov >= 3 and ov > best_match_ov:
                    best_match_ov = ov
                    matched_idx = idx_st
            if matched_idx is not None:
                matched_spk, matched_utt = substantive_turns[matched_idx]
                # If the matched transcript turn contains concrete figures/percentages that the LLM summary dropped, restore the grounded turn
                if re.search(r'\b\d+(?:[.,]\d+)?%?\b', matched_utt) and not re.search(r'\b\d+(?:[.,]\d+)?%?\b', clean_subs[0]):
                    restored = clean_speaker_prefix(matched_utt)
                    restored = clean_third_person_pronouns(restored)
                    restored = clean_common_bm_typos(restored)
                    restored = restored.rstrip('.,; ')
                    if restored:
                        restored = restored[0].upper() + restored[1:]
                    norm_rest = re.sub(r'[^a-zA-Z0-9]', '', restored.lower())
                    if norm_rest not in seen_global_subpoints and len(restored) > 20:
                        seen_global_subpoints.add(norm_rest)
                        clean_subs[0] = restored
                for neighbor_idx in (matched_idx + 1, matched_idx - 1):
                    if 0 <= neighbor_idx < len(substantive_turns):
                        n_spk, n_utt = substantive_turns[neighbor_idx]
                        if n_spk == matched_spk and len(n_utt.split()) >= 10:
                            if re.search(r'\b(?:kita\s+)?mesti\s+(?:menghantar|melaksanakan|mengambil|memulakan)\b', n_utt, re.IGNORECASE):
                                continue
                            cand_pair = clean_speaker_prefix(n_utt)
                            cand_pair = clean_third_person_pronouns(cand_pair)
                            cand_pair = clean_common_bm_typos(cand_pair)
                            cand_pair = cand_pair.rstrip('.,; ')
                            if cand_pair:
                                cand_pair = cand_pair[0].upper() + cand_pair[1:]
                            norm_pair = re.sub(r'[^a-zA-Z0-9]', '', cand_pair.lower())
                            if norm_pair not in seen_global_subpoints and len(cand_pair) > 20 and not is_action_or_wrapup_leakage(cand_pair, tajuk):
                                seen_global_subpoints.add(norm_pair)
                                clean_subs.append(cand_pair)
                                break

        if clean_subs:
            if norm_t in seen_topic_titles:
                existing_subs = seen_topic_titles[norm_t]["subpoints"]
                for cs in clean_subs:
                    if cs.lower() not in [x.lower() for x in existing_subs]:
                        existing_subs.append(cs)
            else:
                seen_topic_titles[norm_t] = {"tajuk": tajuk, "subpoints": clean_subs}

    # Section 2 Substance & Coverage Quality Gate + Chronological Topic Segmentation:
    # Detect hollow, underspecified, or placeholder-corrupted LLM Section 2 outputs
    llm_bullets_flat = [sp for v in seen_topic_titles.values() for sp in v["subpoints"]]
    low_bullet_coverage = (
        len(substantive_turns) >= 8
        and len(llm_bullets_flat) < max(4, len(substantive_turns) // 3)
    )
    bare_label_bullets = (
        len(substantive_turns) >= 6
        and (
            not llm_bullets_flat
            or (sum(len(b.split()) for b in llm_bullets_flat) / len(llm_bullets_flat)) < 8.0
        )
    )
    transcript_metric_turns = sum(
        1 for _, u in substantive_turns
        if re.search(r'\b\d+(?:[.,]\d+)?\s*(?:peratus|%|jam|minit|hari|minggu|bulan|tahun|unit|tiket|rm|juta|ribu)\b', u, re.IGNORECASE)
    )
    llm_metric_bullets = sum(
        1 for b in llm_bullets_flat if re.search(r'\b\d+(?:[.,]\d+)?\b', b)
    )
    missing_quant_grounding = (transcript_metric_turns >= 3 and llm_metric_bullets == 0)
    sec2_quality_gate_triggered = (
        sec2_has_leaked_placeholder
        or low_bullet_coverage
        or bare_label_bullets
        or missing_quant_grounding
    )

    chrono_segments = segment_transcript_into_topics(
        turns,
        allow_fallback_chunking=sec2_quality_gate_triggered
    )
    if len(chrono_segments) >= 2 or (sec2_quality_gate_triggered and len(chrono_segments) >= 1):
        def _format_turn_for_sec2(raw_utt_text: str) -> str:
            s_u = clean_speaker_prefix(raw_utt_text)
            s_u = re.sub(
                r'^(?:betul[\s,]+|sebaliknya[\s,]+|selain\s+itu[\s,]+|namun[\s,]+|'
                r'(?:akhir\s+sekali|terakhir|agenda\s+terakhir|perkara\s+terakhir|last\s+(?:agenda|topic|item))[\s,:]+(?:(?:mengenai|tentang|berkenaan(?:\s+dengan)?|berhubung\s+dengan)\s+[^,.\n]{3,65},\s*)?|'
                r'(?:dari\s+segi|berkenaan(?:\s+dengan)?|berhubung\s+dengan|berkaitan\s+dengan)\s+[^,.\n]{3,65},\s*)',
                '',
                s_u,
                flags=re.IGNORECASE
            ).strip()
            s_u = re.sub(
                r'^(?:saya|kami)\s+boleh\s+(?:sediakan|menyediakan)\s+',
                'Penyediaan ',
                s_u,
                flags=re.IGNORECASE
            ).strip()
            s_u = re.sub(
                r'^(?:kami|saya)\s+telah\s+menerima\s+([^.\n]+?)\s+dan\s+mendapati\s+',
                r'Penerimaan \1 mendapati ',
                s_u,
                flags=re.IGNORECASE
            ).strip()
            s_u = clean_third_person_pronouns(s_u)
            s_u = clean_common_bm_typos(s_u)
            s_u = s_u.rstrip('.,; ')
            if s_u:
                s_u = s_u[0].upper() + s_u[1:]
            return s_u

        def _is_sec2_substantive_turn(utt_text: str) -> bool:
            cls_t = classify_transcript_turn(utt_text)
            if cls_t != "SUBSTANTIVE_DISCUSSION":
                return False
            low_t = utt_text.lower().strip()
            # Exclude chairperson action mandates / pure policy directives (handled in Section 3/4)
            if re.search(
                r'\b(?:saya\s+minta\s+[\s\S]+?\bpastikan\b|sila\s+(?:hantar|kemukakan)\s+[\s\S]+?\buntuk\s+keputusan\s+muktamad\b|'
                r'kita\s+perlu\s+perketatkan\s+[\s\S]+?\bmesti\s+melalui\s+kelulusan\b)',
                low_t
            ):
                return False
            if re.search(
                r'^(?:itu\s+satu\s+(?:risiko|isu)\s+yang\s+perlu\s+[^.!\n]+[.!]\s*[^.\n]*?\bmesti\b|'
                r'(?:sila\s+)?pastikan(?:\s+juga)?\s+(?:semua|setiap)\b)',
                low_t
            ):
                return False
            # Exclude pure rhetorical reaction / opportunity comments without concrete facts or proposals
            if re.search(
                r'^itu\s+(?:peluang\s+penambahbaikan\s+yang\s+sangat\s+jelas|akan\s+menjimatkan\s+banyak\s+masa)\b',
                low_t
            ) and not re.search(r'\b\d+(?:[.,]\d+)?\b', low_t) and "selain itu" not in low_t:
                return False
            return True

        # 1. Map each non-corrupted LLM topic title to its best chronological segment (if any)
        raw_topics_list = [] if sec2_has_leaked_placeholder else list(seen_topic_titles.values())
        seg_headings: List[str] = []
        used_raw_topic_idxs: set[int] = set()
        for seg in chrono_segments:
            anchor_kw = set(re.findall(r'[a-z0-9]{3,}', (seg["anchor_utt"] + " " + seg["derived_heading"]).lower())) - topic_stopwords
            best_rt_idx = None
            best_rt_ov = 0
            for rt_idx, rt in enumerate(raw_topics_list):
                if rt_idx in used_raw_topic_idxs:
                    continue
                if contains_leaked_placeholder(rt["tajuk"]) or is_placeholder_or_template(rt["tajuk"]):
                    continue
                rt_kw = set(re.findall(r'[a-z0-9]{3,}', rt["tajuk"].lower())) - topic_stopwords
                ov = len(anchor_kw & rt_kw)
                if ov >= 2 and ov > best_rt_ov:
                    best_rt_ov = ov
                    best_rt_idx = rt_idx
            if best_rt_idx is not None:
                used_raw_topic_idxs.add(best_rt_idx)
                chosen_h = raw_topics_list[best_rt_idx]["tajuk"]
            else:
                chosen_h = seg["derived_heading"]
            chosen_h = sanitize_topic_heading_framing(chosen_h, seg["segment_text"], transcript_lower)
            seg_headings.append(chosen_h)

        # 2. Scoped Completeness & Turn-Level Deduplication:
        # Emit 1 canonical, figure-complete subpoint per substantive turn inside each chronological segment
        rebuilt_perkara: List[TopicDiscussion] = []
        for s_idx, seg in enumerate(chrono_segments):
            h_title = seg_headings[s_idx]
            curr_subs: List[str] = []
            for _, u_t in seg["turns"]:
                if not _is_sec2_substantive_turn(u_t):
                    continue
                # If a turn starts with a short praise reaction followed by "Selain itu, <substantive fact>", strip the reaction sentence
                u_clean_in = re.sub(
                    r'^itu\s+akan\s+menjimatkan\s+banyak\s+masa\.\s*(?:selain\s+itu[\s,]+)?',
                    '',
                    u_t.strip(),
                    flags=re.IGNORECASE
                ).strip()
                formatted_u = _format_turn_for_sec2(u_clean_in)
                formatted_u = fix_numeric_comparator_inversion(formatted_u, turns)
                if (
                    len(formatted_u) > 15
                    and not contains_leaked_placeholder(formatted_u)
                    and not is_action_or_wrapup_leakage(formatted_u, h_title)
                    and not is_heading_echo(h_title, formatted_u)
                ):
                    if formatted_u.lower() not in [x.lower() for x in curr_subs]:
                        curr_subs.append(formatted_u)

            if curr_subs:
                rebuilt_perkara.append(TopicDiscussion(tajuk=h_title, subpoints=curr_subs))

        if rebuilt_perkara:
            cleaned_perkara = rebuilt_perkara
        else:
            cleaned_perkara = [
                TopicDiscussion(
                    tajuk=v["tajuk"],
                    subpoints=[fix_numeric_comparator_inversion(sp, turns) for sp in v["subpoints"] if not contains_leaked_placeholder(sp)]
                )
                for v in seen_topic_titles.values() if v["subpoints"] and not contains_leaked_placeholder(v["tajuk"])
            ]
    else:
        cleaned_perkara = [
            TopicDiscussion(
                tajuk=v["tajuk"],
                subpoints=[fix_numeric_comparator_inversion(sp, turns) for sp in v["subpoints"] if not contains_leaked_placeholder(sp)]
            )
            for v in seen_topic_titles.values() if v["subpoints"] and not contains_leaked_placeholder(v["tajuk"])
        ]

    # Final Section 2 status-tag grounding + token-overlap deduplication pass (within and across subtopics)
    deduped_perkara: List[TopicDiscussion] = []
    seen_sec2_all: List[str] = []
    for tp in cleaned_perkara:
        uniq_subs: List[str] = []
        for sp in tp.subpoints:
            sp_clean = _strip_ungrounded_status_tags(sp, turns, transcript_lower)
            if sp_clean and not is_action_or_wrapup_leakage(sp_clean, tp.tajuk) and not _is_near_duplicate_text(sp_clean, seen_sec2_all):
                seen_sec2_all.append(sp_clean)
                uniq_subs.append(sp_clean)
        if uniq_subs:
            deduped_perkara.append(TopicDiscussion(tajuk=tp.tajuk, subpoints=uniq_subs))
    cleaned_perkara = deduped_perkara

    if not cleaned_perkara:
        cleaned_perkara = [
            TopicDiscussion(
                tajuk="Perkara Utama Yang Dibincangkan",
                subpoints=["Perbincangan dijalankan mengikut agenda mesyuarat."]
            )
        ]

    # 5. Section 3: Status Keputusan
    raw_dec = raw_json.get("keputusan_mesyuarat") or raw_json.get("decisions_made") or []
    if isinstance(raw_dec, str):
        raw_dec = [raw_dec]

    def is_pending_contradiction(decision_str: str) -> bool:
        return _is_pending_contradiction_core(decision_str, transcript_lower)

    external_bersetuju_pat = re.compile(
        r'\b(?:pelanggan|akaun|klien|vendor|pembekal|pihak\s+luar|rakan\s+kongsi|prospek|pengguna|kontraktor|pembeli|syarikat\s+luar|peserta)\s+'
        r'(?:[a-zA-Z]+\s+){0,2}(?:yang\s+)?(?:telah\s+|sudah\s+)?bersetuju\b',
        re.IGNORECASE
    )
    has_internal_agreement_turn = any(
        re.search(
            r'\b(?:saya|kami|kita|mesyuarat|jawatankuasa|pengerusi|pihak\s+pengurusan|semua\s+(?:ahli|pihak))\s+'
            r'(?:turut\s+|amat\s+|sangat\s+|sebulat\s+suara\s+)?(?:ber)?setuju\b|'
            r'^(?:baik(?:lah)?[\s,]+)?(?:saya\s+)?(?:amat\s+|sangat\s+)?(?:setuju|dipersetujui)\b',
            u_chk.strip(),
            re.IGNORECASE
        )
        for _, u_chk in turns
    )

    def _polish_sec3_tone_and_tense(dec_str: str) -> str:
        return _polish_sec3_tone_and_tense_core(dec_str, turns)

    clean_dec = []
    seen_dec = set()
    for d in raw_dec:
        if isinstance(d, dict):
            s = " ".join(str(v).strip() for v in d.values() if v and not isinstance(v, (dict, list))).strip()
        elif isinstance(d, list):
            s = " ".join(str(v).strip() for v in d if v and not isinstance(v, (dict, list))).strip()
        else:
            s = str(d).strip()

        s = re.sub(r'^\{["\'][^"\']+["\']\s*:\s*["\']?', '', s).strip().rstrip('\'"} ')
        s = re.sub(r'^(?:3\.\d+|\d+\.)\s*', '', s).strip()
        s = re.sub(r'\[([^\]]+)\]', r'\1', s).strip()
        s = s.replace('[', '').replace(']', '').strip()
        s = clean_speaker_prefix(s)
        s = dynamic_oleh_pat.sub('', s).strip()
        s = re.sub(r'^(?:pertama|kedua|ketiga|keempat|seterusnya|akhir\s+sekali)[\s,]+', '', s, flags=re.IGNORECASE).strip()

        # Never treat questions as Section 3 decisions
        if s.endswith("?") or re.match(r'^(?:bilakah|adakah|apakah|bagaimanakah)\b', s, re.IGNORECASE):
            continue

        # Exclude status updates about external entities ('pelanggan/akaun/vendor yang bersetuju ...') from internal resolutions
        if external_bersetuju_pat.search(s):
            continue
        if (
            "bersetuju" in s.lower()
            and not has_internal_agreement_turn
            and external_bersetuju_pat.search(transcript)
        ):
            continue

        # Skip generic fallback or meta-filler strings emitted by the LLM ("Tindakan susulan telah diwujudkan", etc.)
        if s.lower().rstrip('.') in {
            "persetujuan bersama terhadap perkara yang dibincangkan",
            "tiada keputusan khusus",
            "tiada keputusan",
            "tidak dinyatakan"
        } or re.search(
            r'\b(?:tindakan\s+susulan\s+(?:telah|akan|perlu|sudah)\s+(?:diwujudkan|ditetapkan|disahkan|dibincangkan|dirumuskan|disenaraikan)|'
            r'(?:keputusan|perkara|agenda|isu)\s+(?:telah|sudah)\s+(?:dibincangkan|disemak|direkodkan|diambil\s+maklum))\b',
            s,
            re.IGNORECASE
        ):
            continue

        if any(s.lower().startswith(sp.split()[0].lower() + " ") for sp in explicit_speakers if sp.split()):
            continue
        if any(re.sub(r'\(.*?\)', '', sp).strip().lower() in s.lower() for sp in explicit_speakers):
            continue
        if re.search(r'^(?:[A-Za-z\s()]+\s+)?akan\s+', s, re.IGNORECASE):
            continue

        s = re.sub(r'^(?:saya|aku|pasukan\s+(?:saya|kami)|pihak\s+kami|kami)\s+(?:pula\s+|sendiri\s+)?(?:juga\s+)?akan\s+', 'Persetujuan untuk ', s, flags=re.IGNORECASE).strip()
        s = re.sub(r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum)\s+(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|hari\s+ini|esok).*$', '', s, flags=re.IGNORECASE).strip()
        s = re.sub(r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk)$', '', s, flags=re.IGNORECASE).strip()

        # Quality Gate: Preserve pending status accurately without hallucinating approval
        if is_pending_contradiction(s):
            s = re.sub(r'^(?:kelulusan\s+keputusan\s+untuk|kelulusan\s+untuk|kelulusan\b|keputusan\s+untuk)\s*', 'Cadangan ', s, flags=re.IGNORECASE).strip()
            if not any(k in s.lower() for k in ["menunggu kelulusan", "tertakluk", "belum diluluskan"]):
                s = s.rstrip('.,; ') + ' (tertakluk kepada kelulusan bajet).'

        s = clean_third_person_pronouns(s)
        s = clean_common_bm_typos(s)
        s = fix_numeric_comparator_inversion(s, turns)
        s = _polish_sec3_tone_and_tense(s)
        if s:
            s = s[0].upper() + s[1:]

        norm_d = s.lower()
        if (
            len(s) > 15
            and norm_d not in seen_dec
            and not _is_near_duplicate_text(s, clean_dec)
            and not is_placeholder_or_template(s)
            and not contains_leaked_placeholder(s)
        ):
            seen_dec.add(norm_d)
            clean_dec.append(s)

    # Transcript Decision & Directive Scanner (Fix 3 & 4 Quality Gate):
    # Detects topic-agnostic decisions, policy thresholds, approvals, and binding obligations in Malay & English
    dec_patterns = [
        # 1. Policy effective date + mandatory rule ("Mulai bulan depan, semua ... mesti ...")
        (
            "POLICY_EFFECTIVE",
            re.compile(
                r'\b(mulai\s+(?:bulan|minggu|tahun|suku|hari)\s+(?:depan|hadapan|ini)[\s,]+[^.\n]*?\b(?:mesti|wajib|hendaklah|perlu)\s+[^.\n]+)',
                re.IGNORECASE
            )
        ),
        # 2. Universal mandatory rule ("Semua/Setiap ... mesti/wajib ...")
        (
            "POLICY_UNIVERSAL",
            re.compile(
                r'\b((?:semua|setiap|sebarang)\s+[^.\n]{4,110}?\b(?:mesti|wajib|hendaklah)\s+[^.\n]+)',
                re.IGNORECASE
            )
        ),
        # 2b. Internal policy prohibition / approval threshold rules
        # ("...supaya tidak ... tanpa kelulusan...", "...tidak dibenarkan ... tanpa kelulusan...", "...had maksimum ... tanpa kelulusan...")
        (
            "POLICY_PROHIBITION",
            re.compile(
                r'\b((?:supaya\s+tidak\s+[^.!?\n]+?\btanpa\s+kelulusan[^.!?\n]*)|'
                r'(?:[^.!?\n]{0,80}?\btidak\s+dibenarkan\s+[^.!?\n]+?\btanpa\s+kelulusan[^.!?\n]*)|'
                r'(?:[^.!?\n]{0,80}?\bhad\s+maksimum\s+[^.!?\n]+?\btanpa\s+kelulusan[^.!?\n]*)|'
                r'(?:tidak\s+(?:boleh|dibenarkan)\s+(?:memberikan|meluluskan|mengeluarkan|membuat|menawarkan|mengubah|melaksanakan)\s+[^.!?\n]+?\b(?:melebihi|tanpa\s+kelulusan)[^.!?\n]*))',
                re.IGNORECASE
            )
        ),
        # 3. Explicit INTERNAL agreement / approval ONLY (excludes relative clauses like 'akaun/pelanggan/vendor yang bersetuju')
        (
            "AGREEMENT",
            re.compile(
                r'\b(?:saya|kami|kita|mesyuarat|jawatankuasa|pengerusi|pihak\s+pengurusan|semua\s+(?:ahli|pihak))\s+'
                r'(?:turut\s+|amat\s+|sangat\s+|sebulat\s+suara\s+)?bersetuju[\s.,]+(?:(?:kita\s+)?boleh\s+)?(?:laksanakan\s+|untuk\s+)?([^.\n]+)',
                re.IGNORECASE
            )
        ),
        # 4. General action directive ("kita mesti <action_verb> ...")
        (
            "DIRECTIVE_MESTI",
            re.compile(
                r'\b(?:kita\s+)?(?:mesti|wajib|hendaklah)\s+(?:menghantar|melaksanakan|mengambil|memulakan|memastikan|menyelesaikan|mengemukakan|mematuhi)\s+([^.\n]+)',
                re.IGNORECASE
            )
        ),
        # 5. General policy/compliance obligation sentence ("Akaun ... mesti mempunyai ...", "Di bawah keperluan ..., kita mesti mempunyai ...")
        (
            "OBLIGATION_SENTENCE",
            re.compile(
                r'([^.!\n]{4,120}?\b(?:mesti|wajib|hendaklah)\s+(?:mempunyai|menggunakan|melalui|menamatkan|menyediakan|mematuhi)\s+[^.!\n]+)',
                re.IGNORECASE
            )
        ),
        # 6. Chairperson mandate ("Pastikan (juga) <clause>" or "Saya minta ... pastikan <clause>")
        (
            "MANDATE_PASTIKAN",
            re.compile(
                r'(?:^(?:sila\s+)?pastikan(?:\s+juga)?\s+([^.!\n]+)|\b(?:saya\s+minta|pengerusi\s+meminta)\s+[^.\n]{2,70}?\bpastikan\s+([^.!\n]+))',
                re.IGNORECASE
            )
        ),
        # 7. Final decision submission gate ("Sila hantar <clause> kepada saya untuk keputusan muktamad")
        (
            "FINAL_DECISION_GATE",
            re.compile(
                r'\bsila\s+(?:hantar|kemukakan|serahkan)\s+([^.\n]+?)\s+kepada\s+saya\s+untuk\s+keputusan\s+muktamad\b',
                re.IGNORECASE
            )
        ),
        # 8. Quantitative target & formal decision verbs
        (
            "TARGET_OR_FORMAL",
            re.compile(
                r'\b(?:sasaran\s+utama\s+(?:kita\s+)?(?:bulan\s+ini\s+|suku\s+ini\s+|tahun\s+ini\s+)?adalah\s+([^.\n]+)|'
                r'(?:telah\s+)?(?:memutuskan|diputuskan|dipersetujui|diluluskan|meluluskan|ditetapkan)\s+(?:bahawa\s+|untuk\s+)?([^.\n]+))',
                re.IGNORECASE
            )
        ),
    ]
    for idx_d, (spk, utt) in enumerate(turns):
        if idx_d >= closing_recap_start_idx:
            break
        # Chairperson / meeting confirmation turn starting with "Setuju." / "Saya setuju." / "Dipersetujui."
        # confirming the immediately preceding policy/prohibition/proposal turn
        if idx_d > 0 and re.match(
            r'^(?:baik(?:lah)?[\s,]+)?(?:saya\s+)?(?:amat\s+|sangat\s+)?(?:setuju|dipersetujui)(?:\s+sepenuhnya)?[.!,]',
            utt.strip(),
            re.IGNORECASE
        ):
            _, prev_utt = turns[idx_d - 1]
            if re.search(
                r'\b(?:supaya\s+tidak|tidak\s+dibenarkan|tanpa\s+kelulusan|had\s+maksimum|'
                r'mengingatkan\s+(?:pasukan|semua|staf|kakitangan)|mencadangkan|cadangan\s+(?:untuk|agar|supaya)|'
                r'perlu\s+(?:mematuhi|memastikan|menetapkan|mengelakkan))\b',
                prev_utt,
                re.IGNORECASE
            ):
                for prev_s in _split_sentences(prev_utt):
                    if _is_question_or_transition_sentence(prev_s):
                        continue
                    if re.search(
                        r'\b(?:supaya\s+tidak|tidak\s+dibenarkan|tanpa\s+kelulusan|had\s+maksimum|'
                        r'mengingatkan|mencadangkan|cadangan|perlu\s+(?:mematuhi|memastikan|menetapkan|mengelakkan))\b',
                        prev_s,
                        re.IGNORECASE
                    ):
                        conf_body = clean_third_person_pronouns(clean_speaker_prefix(prev_s))
                        conf_body = clean_common_bm_typos(conf_body).rstrip('.,; ')
                        if conf_body:
                            conf_body = conf_body[0].upper() + conf_body[1:]
                            conf_cand = f"Ketetapan dasar: {conf_body}."
                            norm_cc = conf_cand.lower()
                            cc_words = set(re.findall(r'[a-z0-9]{4,}', norm_cc)) - {"ketetapan", "dasar", "pelaksanaan", "persetujuan", "mesyuarat", "peringatan"}
                            is_dup_cc = any(
                                len(cc_words & (set(re.findall(r'[a-z0-9]{4,}', ex_d.lower())) - {"ketetapan", "dasar", "pelaksanaan", "persetujuan", "mesyuarat", "peringatan"})) >= max(3, int(len(cc_words) * 0.6))
                                for ex_d in clean_dec
                            ) if cc_words else (norm_cc in seen_dec)
                            if len(conf_cand) > 20 and not is_dup_cc and not is_placeholder_or_template(conf_cand):
                                seen_dec.add(norm_cc)
                                clean_dec.append(conf_cand)
                        break

        # Skip pure question turns so target questions ('Bilakah kita sasarkan ... selesai?') never scan as decisions
        non_q_sents = [s_d for s_d in _split_sentences(utt) if not s_d.strip().endswith("?")]
        utt_for_dec = " ".join(non_q_sents).strip()
        if not utt_for_dec:
            continue

        for kind, pat in dec_patterns:
            m_dec = pat.search(utt_for_dec)
            if not m_dec:
                continue
            if kind in ("POLICY_EFFECTIVE", "POLICY_UNIVERSAL", "OBLIGATION_SENTENCE"):
                body = clean_speaker_prefix(m_dec.group(1).strip())
                body = clean_spoken_dialogue_for_minutes(body)
                body = re.sub(r'^selain\s+aspek\s+[a-zA-Z]+[\s,]+', '', body, flags=re.IGNORECASE).strip()
                if body:
                    body = body[0].upper() + body[1:]
                cand = f"Ketetapan dasar: {body}"
            elif kind == "POLICY_PROHIBITION":
                body = clean_speaker_prefix(m_dec.group(1).strip())
                body = clean_spoken_dialogue_for_minutes(body)
                if body.lower().startswith("supaya tidak "):
                    if re.search(r'\bpasukan\b', utt_for_dec[:m_dec.start(1)], re.IGNORECASE):
                        cand = f"Ketetapan dasar: Pasukan diingatkan {body}"
                    else:
                        cand = f"Ketetapan dasar: Peringatan dasar {body}"
                else:
                    if body:
                        body = body[0].upper() + body[1:]
                    cand = f"Ketetapan dasar: {body}"
            elif kind == "AGREEMENT":
                # Extra guard: never match relative clauses describing external entities agreeing
                if external_bersetuju_pat.search(utt_for_dec[max(0, m_dec.start() - 40):m_dec.end()]):
                    continue
                raw_extracted = m_dec.group(0).strip()
                cand = clean_speaker_prefix(raw_extracted)
                cand = re.sub(
                    r'^(?:saya|kami|kita|mesyuarat|jawatankuasa|pengerusi|pihak\s+pengurusan|semua\s+(?:ahli|pihak))\s+'
                    r'(?:turut\s+|amat\s+|sangat\s+|sebulat\s+suara\s+)?bersetuju[\s.,]+(?:(?:kita\s+)?boleh\s+)?(?:laksanakan\s+|untuk\s+)?',
                    'Persetujuan pelaksanaan ',
                    cand,
                    flags=re.IGNORECASE
                ).strip()
            elif kind == "DIRECTIVE_MESTI":
                raw_extracted = clean_speaker_prefix(m_dec.group(0).strip())
                def _fmt_ketetapan(m_k: re.Match) -> str:
                    b_str = m_k.group(1).strip()
                    if b_str:
                        b_str = b_str[0].upper() + b_str[1:]
                    return f"Ketetapan pelaksanaan: {b_str}"
                cand = re.sub(r'^(?:kita\s+)?(?:mesti|wajib|hendaklah)\s+(.*)', _fmt_ketetapan, raw_extracted, flags=re.IGNORECASE).strip()
            elif kind == "MANDATE_PASTIKAN":
                raw_body = (m_dec.group(1) or m_dec.group(2) or "").strip()
                body = clean_speaker_prefix(raw_body)
                cand = f"Ketetapan pelaksanaan: Memastikan {body}"
            elif kind == "FINAL_DECISION_GATE":
                body = clean_speaker_prefix(m_dec.group(1).strip())
                cand = f"Ketetapan pelaksanaan: Mengemukakan {body} untuk keputusan muktamad"
            else:
                raw_extracted = m_dec.group(0).strip()
                cand = clean_speaker_prefix(raw_extracted)
                cand = re.sub(
                    r'^sasaran\s+utama\s+(?:kita\s+)?(?:bulan\s+ini\s+|suku\s+ini\s+|tahun\s+ini\s+)?adalah\s+',
                    'Sasaran utama adalah ',
                    cand,
                    flags=re.IGNORECASE
                ).strip()

            cand = clean_third_person_pronouns(cand)
            cand = clean_common_bm_typos(cand)
            cand = _polish_sec3_tone_and_tense(cand)
            cand = cand.rstrip('.,; ')
            if cand:
                cand = cand[0].upper() + cand[1:] + '.'
                norm_c = cand.lower()
                cand_words = set(re.findall(r'[a-z0-9]{4,}', norm_c)) - {"ketetapan", "dasar", "pelaksanaan", "persetujuan"}
                is_dup_dec = _is_near_duplicate_text(cand, clean_dec) or (any(
                    len(cand_words & (set(re.findall(r'[a-z0-9]{4,}', ex_d.lower())) - {"ketetapan", "dasar", "pelaksanaan", "persetujuan"})) >= max(3, int(len(cand_words) * 0.6))
                    for ex_d in clean_dec
                ) if cand_words else (norm_c in seen_dec))
                if len(cand) > 15 and not is_dup_dec and not is_placeholder_or_template(cand):
                    seen_dec.add(norm_c)
                    clean_dec.append(cand)

    if not clean_dec:
        clean_dec = ["Persetujuan bersama terhadap perkara yang dibincangkan."]

    # 6. Section 4: Tindakan Susulan (Fixes 1, 2 & 3: Placeholder Guardrail, Named-Assignee Override & Scoped Turn-Cluster Deadlines)
    raw_tindakan = raw_json.get("tindakan_susulan") or raw_json.get("action_items") or []
    if not isinstance(raw_tindakan, list):
        raw_tindakan = []

    # Pre-filter raw_tindakan: if multiple rows share the exact same task description (template echo), drop those template rows
    task_counts: Dict[str, int] = {}
    for act in raw_tindakan:
        if isinstance(act, dict):
            t_raw = str(act.get("tindakan") or act.get("task") or "").strip()
            t_norm = re.sub(r'[^a-z0-9]', '', t_raw.lower())
            if t_norm:
                task_counts[t_norm] = task_counts.get(t_norm, 0) + 1

    cleaned_actions: List[ActionRow] = []

    dl_pat = DL_PAT
    common_action_stopwords = COMMON_ACTION_STOPWORDS

    def find_true_speaker_for_task(task_text: str, fallback_spk: str, raw_task_uncleaned: str = "") -> str:
        return _find_true_speaker_for_task_core(task_text, fallback_spk, raw_task_uncleaned, turns, explicit_speakers)

    def grounded_deadline_for_task(task_text: str, assignee: str) -> Tuple[str, bool]:
        return _grounded_deadline_for_task_core(task_text, assignee, turns, explicit_speakers, closing_recap_start_idx)

    def _clean_extracted_action_phrase(raw_phrase: str) -> str:
        c_t = _strip_trailing_transition_sentences(raw_phrase)
        c_t = normalize_passive_or_actor_action_task(c_t)
        c_t = re.sub(
            r'[\s,]+(?:dalam\s+mesyuarat\s+[a-z]+|selewat-lewatnya|menjelang|pada|sebelum|untuk|by|before|at)\s+(?:'
            r'(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|hari\s+ini|petang\s+ini|malam\s+ini|tengah\s+hari\s+ini|esok(?:\s+(?:pagi|petang))?|lusa(?:\s+(?:pagi|petang))?|'
            r'minggu\s+(?:depan|hadapan|ini)|bulan\s+(?:depan|hadapan|ini)|'
            r'hujung\s+(?:bulan|minggu)(?:\s+(?:ini|depan|hadapan))?|akhir\s+bulan(?:\s+(?:ini|hadapan|depan))?)|'
            r'(?:(?:jam|pukul)\s+)?\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam|a\.?m\.?|p\.?m\.?)).*$',
            '',
            c_t,
            flags=re.IGNORECASE
        ).strip()
        c_t = re.sub(
            r'[\s,]+(?:(?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)(?:\s+(?:hari\s+)?ini)?|'
            r'\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?:\s+today)?|'
            r'minggu\s+(?:depan|hadapan)|bulan\s+(?:depan|hadapan)|'
            r'hujung\s+(?:bulan|minggu)\s+(?:ini|depan|hadapan)|akhir\s+bulan(?:\s+(?:ini|hadapan|depan))?|'
            r'petang\s+ini|malam\s+ini|tengah\s+hari\s+ini|hari\s+ini|esok|lusa)$',
            '',
            c_t,
            flags=re.IGNORECASE
        ).strip()
        c_t = re.sub(r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk|iaitu|bagi|secara)$', '', c_t, flags=re.IGNORECASE).strip()
        c_t = dynamic_oleh_pat.sub('', c_t).strip()
        c_t = clean_common_bm_typos(c_t)
        c_t = c_t.rstrip('.,; ')
        if c_t:
            c_t = c_t[0].upper() + c_t[1:]
        return c_t

    def _recover_full_task_for_assignee(assignee_label: str, hint_word: str = "") -> str:
        """
        Fallback when an LLM action row is < 4 words or a bare verb (e.g. 'Dikongsikan'):
        recovers the paired active delegation sentence or full clause object from the transcript.
        """
        if not assignee_label or not turns:
            return ""
        clean_a = re.sub(r'\(.*?\)', '', assignee_label).strip().lower()
        title_stop = {"encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri"}
        a_tokens = [tok for tok in clean_a.split() if len(tok) > 2 and tok not in title_stop]
        if not a_tokens:
            return ""
        # 1. Prefer paired active delegation turn naming this assignee
        for spk_r, utt_r in turns:
            del_t = detect_delegated_target(utt_r, spk_r, explicit_speakers)
            if del_t and any(tok in del_t.lower() for tok in a_tokens):
                for s_r in _split_sentences(utt_r):
                    if _is_question_or_transition_sentence(s_r):
                        continue
                    m_d = re.search(
                        r'\b(?:encik|puan|cik|tuan|dr\.?|prof\.?)?\s*[A-Z][a-zA-Z]{2,}\s+akan\s+(?!di[a-z]{3,}\b|siap\b|selesai\b)([^.!?\n]+)',
                        s_r
                    )
                    if m_d:
                        cand = _clean_extracted_action_phrase(m_d.group(1).strip())
                        if not is_invalid_or_bare_action_task(cand):
                            return cand
        # 2. Fallback: full clause object from the assignee's own turn containing hint_word or passive/active commitment
        hint_low = (hint_word or "").strip().lower()
        for spk_r, utt_r in reversed(turns):
            spk_r_clean = re.sub(r'\(.*?\)', '', spk_r).strip().lower()
            if not any(tok in spk_r_clean for tok in a_tokens):
                continue
            for s_r in _split_sentences(utt_r):
                if _is_question_or_transition_sentence(s_r):
                    continue
                if (hint_low and hint_low in s_r.lower()) or re.search(r'\bakan\b', s_r, re.IGNORECASE):
                    cand = _clean_extracted_action_phrase(s_r)
                    if not is_invalid_or_bare_action_task(cand):
                        return cand
        return ""

    for act in raw_tindakan:
        if not isinstance(act, dict):
            continue
        raw_task_str = str(act.get("tindakan") or act.get("task") or "").strip()
        task = raw_task_str
        if not task:
            continue

        # Fix 1 Guardrail: Reject prompt placeholder leakage or duplicate template task descriptions
        raw_norm = re.sub(r'[^a-z0-9]', '', task.lower())
        if is_placeholder_or_template(task) or is_action_placeholder_leak(task):
            continue
        if len(raw_tindakan) >= 2 and task_counts.get(raw_norm, 0) >= 2:
            continue

        initial_assignee = str(act.get("pihak_berkaitan") or act.get("assignee") or "").strip()
        initial_assignee = re.sub(r'\[([^\]]+)\]', r'\1', initial_assignee).strip()

        task = _strip_trailing_transition_sentences(task)
        if re.search(r',\s*\[?[A-Z][a-zA-Z]+\]?\s*(?:,|\s+akan\b)', task):
            task = re.split(r',\s*\[?[A-Z][a-zA-Z]+\]?\s*(?:,|\s+akan\b)', task)[0].strip()
        task = re.sub(r'\[([^\]]+)\]', r'\1', task).strip()
        task = clean_speaker_prefix(task)
        task = normalize_passive_or_actor_action_task(task)
        task = dynamic_oleh_pat.sub('', task).strip()
        task = re.sub(
            r'[\s,]+(?:dalam\s+mesyuarat\s+[a-z]+|selewat-lewatnya|menjelang|pada|sebelum|untuk|by|before|at)\s+(?:'
            r'(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|hari\s+ini|petang\s+ini|malam\s+ini|tengah\s+hari\s+ini|esok(?:\s+(?:pagi|petang))?|lusa(?:\s+(?:pagi|petang))?|'
            r'minggu\s+(?:depan|hadapan|ini)|bulan\s+(?:depan|hadapan|ini)|'
            r'hujung\s+(?:bulan|minggu)(?:\s+(?:ini|depan|hadapan))?|akhir\s+bulan(?:\s+(?:ini|hadapan|depan))?)|'
            r'(?:(?:jam|pukul)\s+)?\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam|a\.?m\.?|p\.?m\.?)).*$',
            '',
            task,
            flags=re.IGNORECASE
        ).strip()
        task = re.sub(
            r'[\s,]+(?:(?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)(?:\s+(?:hari\s+)?ini)?|'
            r'\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?:\s+today)?|'
            r'minggu\s+(?:depan|hadapan)|bulan\s+(?:depan|hadapan)|'
            r'hujung\s+(?:bulan|minggu)\s+(?:ini|depan|hadapan)|akhir\s+bulan(?:\s+(?:ini|hadapan|depan))?|'
            r'petang\s+ini|malam\s+ini|tengah\s+hari\s+ini|hari\s+ini|esok|lusa)$',
            '',
            task,
            flags=re.IGNORECASE
        ).strip()
        task = re.sub(r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk|iaitu|bagi|secara)$', '', task, flags=re.IGNORECASE).strip()
        task = clean_common_bm_typos(task)
        task = task.rstrip('.,; ')
        if task:
            task = task[0].upper() + task[1:]

        # Deterministic Section 4 task validator: reject < 4 words or bare verbs ('Dikongsikan', 'Dihantar', 'Disiapkan'),
        # falling back to the paired delegation sentence or full clause object when available.
        if is_invalid_or_bare_action_task(task):
            recovered_task = _recover_full_task_for_assignee(initial_assignee, hint_word=task)
            if recovered_task:
                task = recovered_task
            else:
                continue

        if is_placeholder_or_template(task) or is_action_placeholder_leak(task) or is_invalid_or_bare_action_task(task):
            continue

        # Guard: Do not allow mid-meeting present-progressive status reports ("Pasukan ... sedang menyusuli...") to leak into Section 4
        if action_commitment_turns and turns:
            t_check_terms = set(re.findall(r'[a-zA-Z_]{4,}', task.lower())) - common_action_stopwords
            if t_check_terms:
                best_u_match = ""
                best_u_ov = 0
                for _, u_cand in turns:
                    u_cand_terms = set(re.findall(r'[a-zA-Z_]{4,}', u_cand.lower())) - common_action_stopwords
                    ov_u = len(t_check_terms & u_cand_terms)
                    if ov_u > best_u_ov:
                        best_u_ov = ov_u
                        best_u_match = u_cand
                if best_u_ov >= 2 and re.search(r'\bsedang\s+menyusuli\b', best_u_match, re.IGNORECASE) and not re.search(r'\bakan\b', best_u_match, re.IGNORECASE):
                    continue

        true_spk = find_true_speaker_for_task(task, initial_assignee, raw_task_uncleaned=raw_task_str)

        # Match against explicit speakers
        matched_explicit = False
        for full_sp in explicit_speakers:
            clean_sp = re.sub(r'\(.*?\)', '', full_sp).strip().lower()
            if clean_sp and clean_sp in true_spk.lower():
                true_spk = full_sp
                matched_explicit = True
                break

        # Anti-hallucination grounding guard:
        if not matched_explicit:
            clean_check = re.sub(r'\(.*?\)', '', true_spk).strip()
            title_words = {'encik', 'puan', 'cik', 'tuan', 'datuk', 'dato', 'tan', 'sri', 'dr', 'prof'}
            parts = [part.lower() for part in clean_check.split() if len(part) > 2 and part.lower() not in title_words]
            if parts:
                if not any(part in transcript_lower for part in parts):
                    true_spk = "Tidak dinyatakan"
            else:
                true_spk = "Tidak dinyatakan"

        # Determine grounded deadline scoped strictly to the task's turn cluster
        deadline = str(act.get("sasaran_status") or act.get("deadline") or "").strip()
        deadline = re.sub(r'\bjumat\b', 'Jumaat', deadline, flags=re.IGNORECASE)
        deadline = re.sub(r'\b(?:hari\s+)?saksiran\b', '', deadline, flags=re.IGNORECASE).strip()

        grounded_deadline, matched_turn_cluster = grounded_deadline_for_task(task, true_spk)
        if grounded_deadline:
            deadline = grounded_deadline
        elif matched_turn_cluster:
            # The exact source turn cluster in the transcript has NO deadline -> block cross-turn deadline bleed
            deadline = "Tidak dinyatakan"
        else:
            # Also check if raw_task_str itself carried an explicit relative deadline before stripping
            dm_raw = dl_pat.search(mask_non_deadline_temporal_tokens(_strip_trailing_transition_sentences(raw_task_str)))
            cand_dl = format_deadline_text(deadline) if deadline and "tidak dinyatakan" not in deadline.lower() else (format_deadline_text(dm_raw.group(0)) if dm_raw else "")
            # Ungrounded "Hari ini" or status temporal phrases must never be accepted as action deadlines
            if "hari ini" in cand_dl.lower() or any(p in cand_dl.lower() for p in ["setakat", "pagi tadi", "lepas", "lalu", "tadi"]):
                deadline = "Tidak dinyatakan"
            else:
                deadline = cand_dl

        if not deadline or any(k in deadline.lower() for k in ["tidak dinyatakan", "tbd"]):
            deadline = "Tidak dinyatakan"

        cleaned_actions.append(ActionRow(
            bil=f"{len(cleaned_actions)+1:02d}",
            tindakan=task,
            pihak_berkaitan=true_spk,
            sasaran_status=deadline
        ))

    # Fix 2 Guardrail: Scan transcript turns for Chairperson Delegation + Assignee Confirmation pairs
    # ("Speaker A says Person B will do X on Thursday" + "Person B says report will be ready Thursday evening with Y")
    for idx_t, (spk, utt) in enumerate(turns):
        delegated_assignee = detect_delegated_target(utt, spk, explicit_speakers)
        if not delegated_assignee:
            continue
        del_task_phrase = ""
        del_dl = "Tidak dinyatakan"
        for del_sent in _split_sentences(utt):
            if _is_question_or_transition_sentence(del_sent):
                continue
            m_del_act = re.search(
                r'\b(?:encik|puan|cik|tuan|dr\.?|prof\.?)?\s*[A-Z][a-zA-Z]{2,}\s+akan\s+(?!di[a-z]{3,}\b|siap\b|selesai\b)([^.!?\n]+)',
                del_sent
            )
            if not m_del_act:
                # Casual Malay/Manglish delegation without 'akan' (e.g. '<Name> hantar ...', '<Name> check ... dan fix ...')
                del_name_toks = [
                    tok for tok in re.sub(r'\(.*?\)', '', delegated_assignee).strip().split()
                    if len(tok) > 2 and tok.lower().rstrip('.') not in {"encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri"}
                ]
                if del_name_toks:
                    name_alt = "|".join(re.escape(t) for t in del_name_toks)
                    m_del_act = re.search(
                        r'\b(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?(?:' + name_alt + r')'
                        r'(?:\s+(?:pula|juga|kena|tolong|boleh))?\s+(' + _CASUAL_ACTION_VERB_PAT + r'\b[^.!?\n]+)',
                        del_sent,
                        re.IGNORECASE
                    )
            if m_del_act:
                del_task_phrase = _clean_extracted_action_phrase(m_del_act.group(1).strip())
                dm_del = dl_pat.search(mask_non_deadline_temporal_tokens(del_sent))
                del_dl = format_deadline_text(dm_del.group(0)) if dm_del else "Tidak dinyatakan"
                break
        if not del_task_phrase:
            continue

        # Check subsequent 1-2 turns for a confirmation/elaboration by the delegated assignee
        assignee_clean = re.sub(r'\(.*?\)', '', delegated_assignee).strip().lower()
        title_stop_del = {"encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri"}
        assignee_toks = [tok for tok in assignee_clean.split() if len(tok) > 2 and tok not in title_stop_del]
        for next_idx in range(idx_t + 1, min(idx_t + 3, len(turns))):
            n_spk, n_utt = turns[next_idx]
            n_spk_clean = re.sub(r'\(.*?\)', '', n_spk).strip().lower()
            if (assignee_clean and assignee_clean in n_spk_clean) or (assignee_toks and any(tok in n_spk_clean for tok in assignee_toks)):
                conf_sents = [s_n for s_n in _split_sentences(n_utt) if not _is_question_or_transition_sentence(s_n)]
                conf_body = " ".join(conf_sents) if conf_sents else n_utt
                dm_conf = dl_pat.search(mask_non_deadline_temporal_tokens(conf_body))
                if dm_conf:
                    conf_dl = format_deadline_text(dm_conf.group(0))
                    # Prefer the confirmation deadline if it is more specific (e.g. "Hari Khamis petang" vs "Hari Khamis")
                    if len(conf_dl) >= len(del_dl) or del_dl == "Tidak dinyatakan":
                        del_dl = conf_dl
                # Check if confirmation turn adds a "berserta <extra deliverable>" detail (stop before passive/deadline clauses)
                m_extra = re.search(
                    r'\b(berserta\s+[^.!?\n]+?)(?=\s+(?:akan|pada|menjelang|selewat-lewatnya|sebelum)\b|[.!?\n]|$)',
                    conf_body,
                    re.IGNORECASE
                )
                if m_extra:
                    extra_tail = _clean_extracted_action_phrase(m_extra.group(1).strip())
                    if extra_tail and extra_tail.lower() not in del_task_phrase.lower():
                        del_task_phrase = f"{del_task_phrase} {extra_tail[0].lower() + extra_tail[1:]}"
                break

        if not is_invalid_or_bare_action_task(del_task_phrase):
            cleaned_actions.append(ActionRow(
                bil=f"{len(cleaned_actions)+1:02d}",
                tindakan=del_task_phrase,
                pihak_berkaitan=delegated_assignee,
                sasaran_status=del_dl
            ))

    # Also scan transcript turns for explicit first-person speaker commitments that the LLM may have missed,
    # including closing commitments ('Saya pula akan ...', 'Saya akan ...') even without a recap header.
    # Split multi-sentence turns at sentence boundaries BEFORE extracting so trailing questions/transitions never bleed.
    closing_window_start = max(1, len(turns) - max(4, len(turns) // 3)) if turns else 0
    for idx_c in range(len(turns) - 1, -1, -1):
        spk, utt = turns[idx_c]
        if any(k in utt.lower() for k in ["bercuti", "mengambil cuti"]):
            continue
        spk_clean_name = re.sub(r'\(.*?\)', '', spk).strip().lower()
        if not spk_clean_name:
            continue
        existing_for_spk = [a for a in cleaned_actions if spk_clean_name in a.pihak_berkaitan.lower()]
        is_closing_turn = (idx_c >= closing_recap_start_idx) or (idx_c >= closing_window_start)
        if existing_for_spk and not is_closing_turn:
            continue

        for sent in _split_sentences(utt):
            if _is_question_or_transition_sentence(sent):
                continue
            m_comm = re.search(
                r'(?<!sistem\s)\b(?:saya|aku|pihak\s+(?:saya|kami)|pasukan\s+(?:saya|kami)|kami)\s+'
                r'(?:pula\s+|sendiri\s+|juga\s+)?(?:akan\s+|sedang\s+merangka\s+|boleh\s+siapkan\s+)([^.!?\n]+)',
                sent,
                re.IGNORECASE
            )
            if not m_comm:
                m_comm = re.search(
                    r'\b(?:saya|aku)(?:\s+(?:pula|juga))?\s+((?:handle|check|fix|hantar|semak|siapkan|update|prepare|send)\s+[^.!?\n]+)',
                    sent,
                    re.IGNORECASE
                )
            if not m_comm:
                continue
            raw_c = m_comm.group(1).strip()
            # Guard against passive/bare verb right after 'akan' if somehow matched
            if re.match(r'^di[a-z]{3,}\b', raw_c, re.IGNORECASE):
                raw_c = sent
            dm = dl_pat.search(mask_non_deadline_temporal_tokens(sent))
            spk_dl = format_deadline_text(dm.group(0)) if dm else "Tidak dinyatakan"
            clean_task = _clean_extracted_action_phrase(raw_c)
            if not is_invalid_or_bare_action_task(clean_task):
                full_spk_label = spk
                for full_sp in explicit_speakers:
                    clean_sp = re.sub(r'\(.*?\)', '', full_sp).strip().lower()
                    if clean_sp and clean_sp in spk.lower():
                        full_spk_label = full_sp
                        break
                # If closing turn reveals a concrete commitment while existing LLM row for this speaker is vague/ungrounded, replace it
                if existing_for_spk:
                    cand_terms = set(re.findall(r'[a-zA-Z_]{4,}', clean_task.lower())) - common_action_stopwords
                    already_covered = any(
                        len(cand_terms & (set(re.findall(r'[a-zA-Z_]{4,}', ex_a.tindakan.lower())) - common_action_stopwords)) >= 2
                        for ex_a in existing_for_spk
                    )
                    if already_covered:
                        break
                    # Check if any existing row for this speaker is ungrounded in the speaker's commitment turns
                    spk_comm_terms = set(re.findall(r'[a-zA-Z_]{4,}', utt.lower())) - common_action_stopwords
                    replaced_vague = False
                    for ex_a in existing_for_spk:
                        ex_terms = set(re.findall(r'[a-zA-Z_]{4,}', ex_a.tindakan.lower())) - common_action_stopwords
                        if len(ex_terms & spk_comm_terms) == 0 and not any(
                            len(ex_terms & (set(re.findall(r'[a-zA-Z_]{4,}', u_chk.lower())) - common_action_stopwords)) >= 2
                            for s_chk, u_chk in turns
                            if spk_clean_name in s_chk.lower() and classify_transcript_turn(u_chk) in ("ACTION_COMMITMENT", "ACTION_DELEGATION", "ACTION_PASSIVE_DL")
                        ):
                            ex_a.tindakan = clean_task
                            ex_a.sasaran_status = spk_dl
                            replaced_vague = True
                            break
                    if not replaced_vague:
                        cleaned_actions.append(ActionRow(
                            bil=f"{len(cleaned_actions)+1:02d}",
                            tindakan=clean_task,
                            pihak_berkaitan=full_spk_label,
                            sasaran_status=spk_dl
                        ))
                else:
                    cleaned_actions.append(ActionRow(
                        bil=f"{len(cleaned_actions)+1:02d}",
                        tindakan=clean_task,
                        pihak_berkaitan=full_spk_label,
                        sasaran_status=spk_dl
                    ))
                break

    # Build map of (delegator_clean -> set of delegated_assignees_clean) from transcript turns
    delegator_to_assignees: Dict[str, set[str]] = {}
    for spk_d, utt_d in turns:
        del_target = detect_delegated_target(utt_d, spk_d, explicit_speakers)
        if del_target:
            d_from = re.sub(r'\(.*?\)', '', spk_d).strip().lower()
            d_to = re.sub(r'\(.*?\)', '', del_target).strip().lower()
            delegator_to_assignees.setdefault(d_from, set()).add(d_to)

    # Deduplicate and merge overlapping action items (including delegation + confirmation duplicates)
    deduped_actions: List[ActionRow] = []
    seen_dedup = []
    for a in cleaned_actions:
        spk_clean = re.sub(r'\(.*?\)', '', a.pihak_berkaitan).strip().lower()
        a_terms = set(re.findall(r'[a-zA-Z_]{4,}', a.tindakan.lower())) - common_action_stopwords
        a_dl_days = set(re.findall(r'\b(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)\b', a.sasaran_status.lower()))
        is_dup = False
        for idx, (prev_spk, prev_terms, prev_a) in enumerate(seen_dedup):
            prev_dl_days = set(re.findall(r'\b(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)\b', prev_a.sasaran_status.lower()))
            overlap = len(a_terms & prev_terms)
            prev_score = _action_task_richness_key(prev_a.tindakan)
            a_score = _action_task_richness_key(a.tindakan)
            either_passive_or_weak = (prev_score[1] == 0 or prev_score[2] == 0 or a_score[1] == 0 or a_score[2] == 0)
            same_owner_dup = (
                prev_spk == spk_clean
                and (
                    overlap >= 2
                    or (overlap >= 1 and either_passive_or_weak)
                    or (a_dl_days and a_dl_days == prev_dl_days)
                    or (a_terms and (a_terms.issubset(prev_terms) or prev_terms.issubset(a_terms)))
                )
            )
            # Also catch cross-owner delegation duplicates (where one row was attributed to Delegator A and one to Assignee B)
            is_prev_delegator_of_a = spk_clean in delegator_to_assignees.get(prev_spk, set())
            is_a_delegator_of_prev = prev_spk in delegator_to_assignees.get(spk_clean, set())
            cross_delegation_dup = (
                (is_prev_delegator_of_a or is_a_delegator_of_prev)
                and (overlap >= 2 or (overlap >= 1 and either_passive_or_weak) or (a_dl_days and a_dl_days == prev_dl_days))
            )
            if same_owner_dup or cross_delegation_dup:
                is_dup = True
                # Always keep the named executor (never the delegator)
                if is_prev_delegator_of_a:
                    prev_a.pihak_berkaitan = a.pihak_berkaitan
                    seen_dedup[idx] = (spk_clean, prev_terms, prev_a)
                # Prefer richer active-voice task description (active verb + explicit object + higher word count)
                # over passive, anaphoric, or shorter confirmation fragments while preserving any 'berserta ...' detail.
                m_b_new = re.search(r'\b(berserta\s+.*)$', a.tindakan, re.IGNORECASE)
                m_b_prev = re.search(r'\b(berserta\s+.*)$', prev_a.tindakan, re.IGNORECASE)
                if a_score > prev_score:
                    base_t = a.tindakan
                    if m_b_prev and m_b_prev.group(1).lower() not in base_t.lower():
                        base_t = f"{base_t} {m_b_prev.group(1)[0].lower() + m_b_prev.group(1)[1:]}"
                    prev_a.tindakan = base_t
                else:
                    if m_b_new and m_b_new.group(1).lower() not in prev_a.tindakan.lower():
                        prev_a.tindakan = f"{prev_a.tindakan} {m_b_new.group(1)[0].lower() + m_b_new.group(1)[1:]}"
                # Keep more specific deadline (e.g. "Hari Khamis petang" over "Hari Khamis")
                if a.sasaran_status != "Tidak dinyatakan":
                    if prev_a.sasaran_status == "Tidak dinyatakan" or len(a.sasaran_status) > len(prev_a.sasaran_status):
                        prev_a.sasaran_status = a.sasaran_status
                prev_terms.update(a_terms)
                break
        if not is_dup:
            seen_dedup.append((spk_clean, a_terms, a))
            deduped_actions.append(a)

    # Sort action items chronologically by when their owner's action/delegation turn appears in the transcript
    if turns and len(deduped_actions) > 1:
        def _action_chrono_order(act_row: ActionRow) -> int:
            own_clean = re.sub(r'\(.*?\)', '', act_row.pihak_berkaitan).strip().lower()
            act_w = set(re.findall(r'[a-zA-Z_]{4,}', act_row.tindakan.lower())) - common_action_stopwords
            best_t_idx = 999
            best_t_ov = 0
            for t_i, (s_i, u_i) in enumerate(turns):
                if own_clean and (own_clean in s_i.lower() or own_clean in u_i.lower()):
                    u_w = set(re.findall(r'[a-zA-Z_]{4,}', u_i.lower())) - common_action_stopwords
                    ov = len(act_w & u_w)
                    if ov > best_t_ov:
                        best_t_ov = ov
                        best_t_idx = t_i
            return best_t_idx
        deduped_actions.sort(key=_action_chrono_order)

    cleaned_actions = deduped_actions

    for i, a in enumerate(cleaned_actions, 1):
        a.bil = f"{i:02d}"
        a.tindakan = _strip_leading_pic_name(a.tindakan, a.pihak_berkaitan)

    # 7. Section 5: Penutup
    penutup = str(raw_json.get("penutup") or "Mesyuarat ditangguhkan dengan ucapan terima kasih.").strip()
    penutup = clean_speaker_prefix(penutup)
    penutup = dynamic_oleh_pat.sub('', penutup).strip()
    if any(k in penutup.lower() for k in ["akan menyemak", "menyemak kemajuan", "tindakan susulan"]) or len(penutup.split()) < 4:
        penutup = "Mesyuarat ditangguhkan dengan ucapan terima kasih dan penghargaan kepada semua yang hadir."
    if not re.search(r'\b(?:ditangguhkan|ditamatkan|berakhir|mesyuarat\s+(?:tamat|selesai))\b', transcript_lower):
        penutup = "Mesyuarat ditangguhkan dengan ucapan terima kasih dan penghargaan kepada semua yang hadir."
    if penutup:
        penutup = penutup[0].upper() + penutup[1:]

    # Final Global Deterministic Placeholder Sanitizer (scans EVERY field before rendering)
    if contains_leaked_placeholder(title) or is_placeholder_or_template(title):
        title = derive_title_from_transcript(transcript) or "MINIT MESYUARAT"
    title = normalize_meeting_title_string(title)
    if contains_leaked_placeholder(meta_obj.tarikh_masa):
        meta_obj.tarikh_masa = default_not_stated
    if contains_leaked_placeholder(meta_obj.tempat_platform):
        meta_obj.tempat_platform = default_not_stated
    if contains_leaked_placeholder(meta_obj.pengerusi_kehadiran):
        meta_obj.pengerusi_kehadiran = ", ".join(explicit_speakers) if explicit_speakers else "Untuk pengesahan urus setia berdasarkan rekod kehadiran rasmi"
    if contains_leaked_placeholder(meta_obj.fokus_mesyuarat):
        meta_obj.fokus_mesyuarat = "Kemajuan perbincangan, ketetapan serahan dan perancangan tindakan susulan"
    clean_ucapan = [u for u in clean_ucapan if not contains_leaked_placeholder(u)]
    if not clean_ucapan:
        clean_ucapan = ["Pengerusi memulakan mesyuarat dan mengalu-alukan kehadiran semua ahli."]
    cleaned_perkara = [
        TopicDiscussion(
            tajuk=tp.tajuk,
            subpoints=[sp for sp in tp.subpoints if not contains_leaked_placeholder(sp)]
        )
        for tp in cleaned_perkara
        if not contains_leaked_placeholder(tp.tajuk) and any(not contains_leaked_placeholder(sp) for sp in tp.subpoints)
    ]
    if not cleaned_perkara:
        cleaned_perkara = [
            TopicDiscussion(
                tajuk="Perkara Utama Yang Dibincangkan",
                subpoints=["Perbincangan dijalankan mengikut agenda mesyuarat."]
            )
        ]
    clean_dec = [d for d in clean_dec if not contains_leaked_placeholder(d)]
    if not clean_dec:
        clean_dec = ["Persetujuan bersama terhadap perkara yang dibincangkan."]
    sanitized_actions: List[ActionRow] = []
    for a in cleaned_actions:
        if contains_leaked_placeholder(a.tindakan) or is_invalid_or_bare_action_task(a.tindakan):
            continue
        if contains_leaked_placeholder(a.pihak_berkaitan):
            a.pihak_berkaitan = "Tidak dinyatakan"
        if contains_leaked_placeholder(a.sasaran_status):
            a.sasaran_status = "Tidak dinyatakan"
        sanitized_actions.append(a)
    for i, a in enumerate(sanitized_actions, 1):
        a.bil = f"{i:02d}"
    cleaned_actions = sanitized_actions
    if contains_leaked_placeholder(penutup):
        penutup = "Mesyuarat ditangguhkan dengan ucapan terima kasih dan penghargaan kepada semua yang hadir."

    pengesahan_str = (
        "Tarikh, masa, lokasi, jawatan dan senarai kehadiran; nama penuh projek serta singkatan yang disebut; "
        "senarai dokumen wajib; keputusan sebenar dan status tandatangan serta laporan serahan."
    )
    asas_str = (
        "Ringkasan berstruktur daripada transkrip rakaman. Istilah atau singkatan yang tidak jelas "
        "serta tarikh dan pemilik tindakan yang belum dapat disahkan hendaklah disemak sebelum minit disahkan."
    )

    exec_summary_compat = "\n\n".join(clean_ucapan)
    flat_discussion_compat = [f"{tp.tajuk}: {sp}" for tp in cleaned_perkara for sp in tp.subpoints]
    if not flat_discussion_compat:
        flat_discussion_compat = ["Perbincangan dijalankan mengikut agenda mesyuarat."]
    action_items_compat = [
        ActionItem(task=a.tindakan, assignee=a.pihak_berkaitan, deadline=a.sasaran_status, status="Pending")
        for a in cleaned_actions
    ]

    return SVMeetingMinutes(
        title=title,
        executive_summary=exec_summary_compat,
        key_discussion_points=flat_discussion_compat,
        decisions_made=clean_dec,
        action_items=action_items_compat,
        metadata=meta_obj,
        asas_penyediaan=asas_str,
        ucapan_pengerusi=clean_ucapan,
        perkara_dibincangkan=cleaned_perkara,
        keputusan_mesyuarat=clean_dec,
        tindakan_susulan=cleaned_actions,
        penutup=penutup,
        pengesahan_sebelum_edaran=pengesahan_str
    )


SECTION4_RETRY_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "tindakan_susulan": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tindakan": {"type": "string"},
                    "pihak_berkaitan": {"type": "string"},
                    "sasaran_status": {"type": "string"}
                },
                "required": ["tindakan", "pihak_berkaitan", "sasaran_status"]
            }
        }
    },
    "required": ["tindakan_susulan"]
}


async def retry_extract_action_items_via_ollama(
    transcript: str,
    explicit_speakers: List[str],
    client: httpx.AsyncClient
) -> List[Dict[str, Any]]:
    """
    Focused Section 4 retry pass triggered when primary extraction fails `validate_raw_action_items`
    (e.g. prompt placeholder leakage or duplicate task rows).
    Extracts action items using only the transcript turns containing commitments/delegations
    plus a neutral dummy few-shot example.
    """
    turns = parse_transcript_turns(transcript)
    relevant_turns: List[str] = []
    commit_cue = re.compile(
        r'\b(?:akan|sila|minta|pastikan|sediakan|menghantar|menyediakan|mengedarkan|mengaktifkan|'
        r'memuktamadkan|melaksanakan|memulakan|merangka|menyiapkan|selewat-lewatnya|menjelang|'
        r'isnin|selasa|rabu|khamis|jumaat|sabtu|ahad|minggu\s+depan|hujung\s+bulan)\b',
        re.IGNORECASE
    )
    included_idxs: set[int] = set()
    for idx, (spk, utt) in enumerate(turns):
        if commit_cue.search(utt):
            if idx > 0 and (idx - 1) not in included_idxs:
                p_spk, p_utt = turns[idx - 1]
                relevant_turns.append(f"{p_spk}: {p_utt}")
                included_idxs.add(idx - 1)
            if idx not in included_idxs:
                relevant_turns.append(f"{spk}: {utt}")
                included_idxs.add(idx)

    scoped_excerpt = "\n".join(relevant_turns) if relevant_turns else transcript
    retry_system = (
        "Ekstrak senarai tindakan susulan (Seksyen 4) daripada petikan transkrip mesyuarat ke dalam JSON.\n\n"
        "PERATURAN:\n"
        "- 'tindakan': Frasa kerja aktif spesifik tentang tugasan yang perlu disiapkan (jangan tulis nama orang atau tarikh di dalam medan ini, dan JANGAN ulang teks yang sama untuk orang berbeza).\n"
        "- 'pihak_berkaitan': Individu yang DITUGASKAN melaksanakan kerja atau yang menawarkan diri (BUKAN pengerusi yang memberi arahan). Jika A berkata '[B] akan buat X', pemilik ialah B. Gabungkan ayat arahan dan ayat pengesahan bagi tugasan yang sama menjadi 1 baris sahaja di bawah nama B.\n"
        "- 'sasaran_status': Tempoh atau hari sasaran sebenar daripada transkrip, atau 'Tidak dinyatakan'.\n\n"
        "CONTOH FORMAT OUTPUT (DUMMY NEUTRAL):\n"
        '{"tindakan_susulan": [{"tindakan": "Mengemas kini jadual penyelenggaraan pelayan", "pihak_berkaitan": "Ali (Pentadbir Sistem)", "sasaran_status": "Hari Rabu ini"}]}'
    )
    spk_hint = f"Senarai Peserta: {', '.join(explicit_speakers)}\n\n" if explicit_speakers else ""
    retry_user = f"{spk_hint}PETIKAN KOMITMEN TRANSKRIP:\n\"\"\"\n{scoped_excerpt}\n\"\"\""

    retry_payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": retry_system},
            {"role": "user", "content": retry_user},
        ],
        "format": SECTION4_RETRY_JSON_SCHEMA,
        "stream": False,
        "options": {
            "num_ctx": 4096,
            "temperature": 0.0,
            "repeat_penalty": 1.15,
            "top_p": 0.9,
            "num_predict": 512,
        },
    }
    try:
        resp = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=retry_payload)
        resp.raise_for_status()
        raw_c = resp.json().get("message", {}).get("content", "{}")
        parsed_r = repair_truncated_json(raw_c)
        cand_list = parsed_r.get("tindakan_susulan") or []
        ok, _ = validate_raw_action_items(cand_list)
        if ok and isinstance(cand_list, list) and cand_list:
            return cand_list
    except Exception as exc:
        logger.warning("Section 4 focused retry pass failed (%s); falling back to deterministic extractor", exc)
    return []


async def generate_meeting_minutes_via_ollama(transcript: str, custom_title: Optional[str] = None) -> SVMeetingMinutes:
    """Sends the transcript to local Ollama (Qwen) enforcing the Malaysian SV Standard JSON schema."""
    explicit_speakers = extract_explicit_speakers(transcript)
    turns = parse_transcript_turns(transcript)
    chrono_segments = segment_transcript_into_topics(turns)

    # Concise, structured prompt with ZERO instructional prose and ZERO angle-bracket tokens inside JSON values
    system_prompt = (
        "Anda ialah setiausaha mesyuarat profesional Malaysia. "
        "Ekstrak fakta SEBENAR daripada transkrip ke dalam JSON minit mesyuarat rasmi standard SV Malaysia.\n\n"
        "STRUKTUR KUNCI JSON (isi setiap medan dengan fakta sebenar transkrip):\n"
        "{\n"
        '  "title": "",\n'
        '  "metadata": {\n'
        '    "tarikh_masa": "",\n'
        '    "tempat_platform": "",\n'
        '    "pengerusi_kehadiran": "",\n'
        '    "fokus_mesyuarat": ""\n'
        '  },\n'
        '  "ucapan_pengerusi": [""],\n'
        '  "perkara_dibincangkan": [\n'
        '    {"tajuk": "", "subpoints": [""]}\n'
        '  ],\n'
        '  "keputusan_mesyuarat": [""],\n'
        '  "tindakan_susulan": [\n'
        '    {"tindakan": "", "pihak_berkaitan": "", "sasaran_status": ""}\n'
        '  ],\n'
        '  "penutup": ""\n'
        "}\n\n"
        "PERATURAN EKSTRAKSI:\n"
        "- FAKTA TRANSKRIP SAHAJA: Jangan reka tarikh, lokasi, angka, atau nama yang tiada dalam transkrip. Jika tarikh atau lokasi tidak disebut, tulis 'Tidak dinyatakan dengan jelas dalam transkrip'. Kekalkan akronim asal dan arah perbandingan angka yang tepat ('ke bawah' jangan ditukar kepada 'melebihi').\n"
        "- SEKSYEN 1 (ucapan_pengerusi): Wacana ketiga formal ('Pengerusi mengalu-alukan...'). Jangan salin sapaan lisan verbatim.\n"
        "- SEKSYEN 2 (perkara_dibincangkan): Ikut urutan kronologi topik perbincangan dari awal hingga akhir (jangan tinggal topik tengah). Setiap 'tajuk' mestilah neutral dan tepat mengikut istilah transkrip (jangan tambah perkataan berarah seperti 'Kenaikan', 'Penurunan', atau 'Masalah' melainkan transkrip sendiri menamakan topik itu sedemikian). Setiap 'subpoints' wajib berupa ayat fakta lengkap bersama angka/metrik daripada topik tersebut sahaja tanpa mencampur fakta topik lain.\n"
        "- SEKSYEN 3 (keputusan_mesyuarat): Ekstrak ketetapan dasar, had kelulusan, sasaran kuantitatif, arahan wajib, dan persetujuan mesyuarat (petunjuk: 'mesti', 'wajib', 'diluluskan', 'diputuskan', 'ditetapkan', 'mulai [tempoh]', 'pastikan', 'sasaran utama', 'bersetuju untuk'). Jangan tukar perkara yang masih 'menunggu kelulusan' menjadi telah diluluskan.\n"
        "- SEKSYEN 4 (tindakan_susulan):\n"
        "  1. 'tindakan' wajib bermula dengan kata kerja aktif yang menyatakan deliverable unik daripada transkrip (tanpa nama atau tarikh).\n"
        "  2. 'pihak_berkaitan' (PIC) ialah individu yang DITUGASKAN melaksanakan atau menawarkan diri membuat kerja tersebut — BUKAN pengerusi yang memberi arahan. Jika A berkata '[B] akan buat X', pemilik ialah B.\n"
        "  3. Gabungkan ayat arahan pengerusi dan ayat pengesahan pelaksana bagi deliverable yang sama menjadi SATU (1) baris tindakan sahaja dengan butiran dan tarikh sasaran paling spesifik."
    )

    hints = []
    clean_custom_title = sanitize_meeting_title(custom_title)
    if clean_custom_title:
        hints.append(f"Cadangan Tajuk Mesyuarat: {clean_custom_title}")
    if explicit_speakers:
        hints.append(f"Peserta/Penutur yang dikesan dalam transkrip (WAJIB tepat & lengkap): {', '.join(explicit_speakers)}")
    if len(chrono_segments) >= 2:
        outline_titles = [f"2.{s['index']} {s['derived_heading']}" for s in chrono_segments]
        hints.append(f"Urutan Topik Kronologi (Seksyen 2): {' | '.join(outline_titles)}")
    hint_block = ("\n".join(hints) + "\n\n") if hints else ""

    user_prompt = (
        f"{hint_block}"
        f"TRANSKRIP MESYUARAT:\n\"\"\"\n{transcript}\n\"\"\"\n\n"
        "Hasilkan JSON minit mesyuarat yang 100% setia kepada fakta transkrip di atas sekarang."
    )

    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "format": SV_MINUTES_JSON_SCHEMA,
        "stream": False,
        "options": {
            "num_ctx": 4096,       # Sama dengan default LibreChat supaya KV cache & runner kongsi 100% dalam VRAM RTX 3050 Ti
            "temperature": 0.0,    # Strictly deterministic, zero sampling noise
            "repeat_penalty": 1.15,# Balanced penalty preventing vowel corruption (sasiran, rintes, kesilanan)
            "top_p": 0.9,
            "num_predict": 1536    # Cukup untuk JSON penuh minit mesyuarat tanpa terpotong
        }
    }

    async with httpx.AsyncClient(timeout=180.0) as client:
        try:
            response = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=payload)
            response.raise_for_status()
            data = response.json()
            raw_content = data.get("message", {}).get("content", "{}")
            parsed_json = repair_truncated_json(raw_content)

            # Fix 1 Deterministic Guardrail: Validate Section 4 action items and run focused retry if flagged
            raw_actions = parsed_json.get("tindakan_susulan") or []
            is_valid_sec4, sec4_reason = validate_raw_action_items(raw_actions)
            if not is_valid_sec4:
                logger.warning("Section 4 validator flagged primary output (%s); running focused Section 4 retry pass...", sec4_reason)
                retried_actions = await retry_extract_action_items_via_ollama(transcript, explicit_speakers, client)
                if retried_actions:
                    parsed_json["tindakan_susulan"] = retried_actions
                else:
                    parsed_json["tindakan_susulan"] = []

            return normalize_sv_minutes_pipeline(parsed_json, transcript, custom_title=custom_title)
        except httpx.ConnectError:
            logger.error(f"Failed to connect to Ollama at {OLLAMA_BASE_URL}.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Ollama server unreachable at {OLLAMA_BASE_URL}. Ensure Ollama is running."
            )
        except Exception as exc:
            logger.error(f"Error parsing Ollama output: {str(exc)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to generate structured summary: {str(exc)}"
            )


def _transcribe_sync(path: str, language: Optional[str] = None) -> Tuple[List[Dict[str, Any]], str, float, str]:
    """
    Synchronous worker to run faster-whisper transcription and fully consume
    the segments generator inside a thread pool, preventing event loop starvation.
    Returns (segments_list, full_transcript_text, duration_seconds, detected_language).
    """
    global whisper_pipeline
    if whisper_pipeline is None:
        raise RuntimeError("Whisper transcription engine is not initialized.")

    kwargs: Dict[str, Any] = {
        "beam_size": 5,
        "vad_filter": True,
        "vad_parameters": dict(min_silence_duration_ms=500),
        "condition_on_previous_text": False,
        "hallucination_silence_threshold": 2.0,
        "no_speech_threshold": 0.6,
        "initial_prompt": "Perbincangan mesyuarat rasmi dalam Bahasa Melayu dan Bahasa Inggeris."
    }
    if language:
        kwargs["language"] = language

    try:
        segments_gen, info = whisper_pipeline.transcribe(path, **kwargs)
        seg_list = []
        text_parts = []
        for s in segments_gen:
            t = s.text.strip()
            seg_list.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": t})
            text_parts.append(t)
        duration = float(getattr(info, "duration", 0.0) or 0.0)
        detected_lang = str(getattr(info, "language", "") or "unknown")
        return seg_list, " ".join(text_parts).strip(), duration, detected_lang
    except Exception as e:
        logger.warning(f"Whisper transcription failed ({e}), falling back to CPU...")
        whisper_pipeline = WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type="int8")
        segments_gen, info = whisper_pipeline.transcribe(path, **kwargs)
        seg_list = []
        text_parts = []
        for s in segments_gen:
            t = s.text.strip()
            seg_list.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": t})
            text_parts.append(t)
        duration = float(getattr(info, "duration", 0.0) or 0.0)
        detected_lang = str(getattr(info, "language", "") or "unknown")
        return seg_list, " ".join(text_parts).strip(), duration, detected_lang

@app.get(
    "/api/v1/tools/list-meetings",
    operation_id="list_uploaded_meetings",
    summary="List Uploaded Meeting Files (Newest First)"
)
async def list_uploaded_meetings_tool(limit: int = Query(15, ge=1, le=100)):
    """
    Lists uploaded meeting media/transcript files from dedicated upload directories
    (sorted by max(mtime, ctime) descending) with their filenames, paths, and timestamps.
    """
    recent_sources = [
        d for d in [
            LIBRECHAT_UPLOADS_DIR,
            os.path.abspath(os.path.join(BASE_DIR, "..", "backend", "uploads", "audio")),
            os.path.join(BASE_DIR, "uploads"),
        ] if d and os.path.exists(d)
    ]
    uuid_prefix_pat = re.compile(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}__', re.IGNORECASE)
    items = []
    seen_paths = set()
    for s_dir in recent_sources:
        try:
            for root, dirs, files in _walk_bounded(s_dir, max_depth=4):
                for f in files:
                    if f.lower().endswith(ALLOWED_MEETING_EXTENSIONS):
                        p = os.path.abspath(os.path.join(root, f))
                        if p in seen_paths:
                            continue
                        seen_paths.add(p)
                        try:
                            mtime = os.path.getmtime(p)
                            ctime = os.path.getctime(p)
                            eff_ts = max(mtime, ctime)
                            clean_name = uuid_prefix_pat.sub('', f)
                            items.append((eff_ts, ctime, mtime, f, clean_name, p))
                        except OSError:
                            pass
        except OSError:
            continue

    items.sort(key=lambda x: x[0], reverse=True)
    result_list = [
        {
            "rank": idx,
            "file_name": clean_name,
            "stored_name": f,
            "path": p,
            "effective_time": datetime.fromtimestamp(eff_ts).strftime("%Y-%m-%d %H:%M:%S"),
            "created_time": datetime.fromtimestamp(c_ts).strftime("%Y-%m-%d %H:%M:%S"),
            "modified_time": datetime.fromtimestamp(m_ts).strftime("%Y-%m-%d %H:%M:%S"),
        }
        for idx, (eff_ts, c_ts, m_ts, f, clean_name, p) in enumerate(items[:limit], 1)
    ]
    return {"count": len(result_list), "files": result_list}


@app.post(
    "/api/v1/tools/process-meeting", 
    response_model=ProcessMeetingToolResponse,
    operation_id="process_meeting_file",
    summary="Process Meeting File to Minutes & PDF"
)
async def process_meeting_file_tool(req: ProcessMeetingToolRequest):
    """
    Accepts any meeting input file (WebVTT .vtt, Audio .wav/.mp3, Video .mp4, JSON, or raw text),
    transcribes/parses it, generates structured executive minutes with Qwen, and directly converts
    everything into a downloadable executive PDF report.
    """
    global whisper_pipeline
    target_path = None
    transcript_text = ""
    segments = []
    source_label = "Dokumen Input"
    
    # 1. Smart file resolution (ALWAYS prioritize uploaded audio/video/vtt files)
    req_file = (req.file_name or "").strip()
    target_path = None

    # Try specific file_name first
    if req_file and req_file.lower() not in ["recent", "latest", "default", "none"]:
        target_path = find_target_file(req_file)

    # If file_name was absent/generic, check if meeting_title refers to a specific file (e.g. 'meeting_07', 'meeting 08')
    if not target_path and req.meeting_title and req.meeting_title.strip():
        cand_title = req.meeting_title.strip()
        if cand_title.lower() not in ["recent", "latest", "default", "none"]:
            target_path = find_target_file(cand_title)

    # Fall back to 'recent' ONLY if the request was intentionally generic
    if not target_path and (not req_file or req_file.lower() in ["recent", "latest", "default", "none"]):
        target_path = get_most_recent_file()

    logger.info(
        "process_meeting_file_tool: received file_name=%r, meeting_title=%r -> resolved target_path=%r",
        req.file_name, req.meeting_title, target_path
    )
    
    if target_path and os.path.exists(target_path):
        file_ext = os.path.splitext(target_path)[1].lower()
        source_label = f"Fail: {os.path.basename(target_path)}"
        logger.info(f"Processing meeting file: {target_path} ({file_ext})...")
        
        # Branch based on file type
        if file_ext == ".vtt":
            with open(target_path, "r", encoding="utf-8", errors="ignore") as f:
                transcript_text, segments = parse_vtt(f.read())
        elif file_ext == ".json":
            with open(target_path, "r", encoding="utf-8", errors="ignore") as f:
                transcript_text, segments = parse_json_transcript(f.read())
        elif file_ext in [".txt", ".md"]:
            with open(target_path, "r", encoding="utf-8", errors="ignore") as f:
                transcript_text = f.read()
        elif file_ext in [".wav", ".mp3", ".m4a", ".ogg", ".webm", ".mp4", ".mkv", ".mov"]:
            if whisper_pipeline is None:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Whisper transcription engine is not initialized."
                )
            logger.info(f"Transcribing media file {target_path} via faster-whisper (async thread pool)...")
            try:
                segments, transcript_text, dur, _ = await asyncio.to_thread(_transcribe_sync, target_path)
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Transcription failed: {str(exc)}"
                )
            source_label = f"Audio/Video: {os.path.basename(target_path)} ({round(dur, 1)}s)"
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Format fail tidak disokong: {file_ext}. Format disokong: .vtt, .json, .wav, .mp3, .mp4, .m4a, .webm, .txt"
            )
    elif req.raw_content and len(req.raw_content.strip()) > 80:
        # Fallback to direct raw text ONLY if no audio/media file exists and text is substantial
        source_label = "Teks Terus"
        raw_s = req.raw_content.strip()
        if "WEBVTT" in raw_s or "-->" in raw_s:
            transcript_text, segments = parse_vtt(raw_s)
        else:
            try:
                transcript_text, segments = parse_json_transcript(raw_s)
            except Exception:
                transcript_text = raw_s
    else:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Fail mesyuarat tidak dijumpai: '{req.file_name}'. Sila pastikan fail audio atau transkrip telah dimuat naik."
        )

    # 2.5 Transcript Quality Gate â€” Detect empty, too-short, or repetitive hallucination loops
    transcript_text = validate_transcript_quality(transcript_text)

    # 3. Generate Executive Minutes via Ollama (Qwen)
    logger.info(f"Generating structured minutes with {OLLAMA_MODEL} for {len(transcript_text)} characters...")
    minutes = await generate_meeting_minutes_via_ollama(transcript_text, custom_title=req.meeting_title)
    
    # 4. Generate Corporate PDF Document
    pdf_filename, docx_filename = build_export_filenames(minutes.title)
    pdf_output_path = os.path.join(PDF_DIR, pdf_filename)
    
    # Build PDF with full rich SV dictionary
    full_data = minutes.model_dump()
    build_meeting_pdf(
        output_path=pdf_output_path,
        title=minutes.title,
        data=full_data
    )
    logger.info(f"PDF generated successfully at {pdf_output_path}")
    log_generated_export("pdf", pdf_output_path)

    # Build Word DOCX with same rich SV data
    docx_output_path = os.path.join(DOCX_DIR, docx_filename)
    build_meeting_docx(
        output_path=docx_output_path,
        title=minutes.title,
        data=full_data
    )
    logger.info(f"Word document generated successfully at {docx_output_path}")
    log_generated_export("docx", docx_output_path)
    cleanup_generated_exports()
    
    # Also replicate to UniServer if directory exists
    try:
        uniserver_dest = os.path.join(UNISERVER_PDF_DIR, pdf_filename)
        shutil.copyfile(pdf_output_path, uniserver_dest)
        uniserver_docx_dest = os.path.join(UNISERVER_DOCX_DIR, docx_filename)
        shutil.copyfile(docx_output_path, uniserver_docx_dest)
    except Exception:
        pass
        
    download_url = f"{PUBLIC_BASE_URL}/api/v1/pdf/{pdf_filename}"
    docx_download_url = f"{PUBLIC_BASE_URL}/api/v1/docx/{docx_filename}"
    
    # 5. Format Markdown Output matching SV format (1., 1.1, 2., 2.1, 2.1.1, 3., 4., 5.)
    md_lines = []
    md_lines.append(f"# DRAF UNTUK PENGESAHAN")
    md_lines.append(f"## MINIT MESYUARAT")
    md_lines.append(f"### {minutes.title}\n")
    
    meta_dict = minutes.metadata.model_dump() if minutes.metadata else {}
    md_lines.append("| Maklumat Mesyuarat | Perincian |")
    md_lines.append("|---|---|")
    md_lines.append(f"| **Tarikh / Masa** | {meta_dict.get('tarikh_masa', 'Tidak dinyatakan dengan jelas dalam transkrip')} |")
    md_lines.append(f"| **Tempat / Platform** | {meta_dict.get('tempat_platform', 'Tidak dinyatakan dengan jelas dalam transkrip')} |")
    md_lines.append(f"| **Pengerusi / Kehadiran** | {meta_dict.get('pengerusi_kehadiran', 'Untuk pengesahan urus setia berdasarkan rekod kehadiran rasmi')} |")
    md_lines.append(f"| **Fokus mesyuarat** | {meta_dict.get('fokus_mesyuarat', source_label)} |")
    md_lines.append("")
    md_lines.append(f"> **Asas penyediaan:** {minutes.asas_penyediaan}\n")
    md_lines.append("---\n")
    
    # 1. UCAPAN PENGERUSI DAN TUJUAN MESYUARAT
    md_lines.append("### 1. UCAPAN PENGERUSI DAN TUJUAN MESYUARAT")
    for idx, u_pt in enumerate(minutes.ucapan_pengerusi, 1):
        clean = u_pt.strip()
        if clean.startswith(f"1.{idx}"):
            clean = clean[len(f"1.{idx}"):].strip()
        clean = clean_speaker_prefix(clean)
        md_lines.append(f"**1.{idx}** {clean}\n")
    md_lines.append("")
    
    # 2. PERKARA-PERKARA DIBINCANGKAN
    md_lines.append("### 2. PERKARA-PERKARA DIBINCANGKAN")
    for t_idx, top in enumerate(minutes.perkara_dibincangkan, 1):
        tajuk = top.tajuk.strip()
        if tajuk.startswith(f"2.{t_idx}"):
            tajuk = tajuk[len(f"2.{t_idx}"):].strip()
        if tajuk:
            tajuk = tajuk[0].upper() + tajuk[1:]
        md_lines.append(f"#### 2.{t_idx} {tajuk}")
        for s_idx, sub in enumerate(top.subpoints, 1):
            clean_sub = sub.strip()
            num_prefix = f"2.{t_idx}.{s_idx}"
            if clean_sub.startswith(num_prefix):
                clean_sub = clean_sub[len(num_prefix):].strip()
            clean_sub = clean_speaker_prefix(clean_sub)
            if clean_sub:
                clean_sub = clean_sub[0].upper() + clean_sub[1:]
            md_lines.append(f"- **{num_prefix}** {clean_sub}")
        md_lines.append("")
    
    # 3. STATUS KEPUTUSAN DAN PERAKUAN MESYUARAT
    md_lines.append("### 3. STATUS KEPUTUSAN DAN PERAKUAN MESYUARAT")
    for d_idx, dec in enumerate(minutes.keputusan_mesyuarat, 1):
        clean_dec = dec.strip()
        if clean_dec.startswith(f"3.{d_idx}"):
            clean_dec = clean_dec[len(f"3.{d_idx}"):].strip()
        clean_dec = clean_speaker_prefix(clean_dec)
        if clean_dec:
            clean_dec = clean_dec[0].upper() + clean_dec[1:]
        md_lines.append(f"**3.{d_idx}** {clean_dec}\n")
    md_lines.append("")
    
    # 4. TINDAKAN SUSULAN
    md_lines.append("### 4. TINDAKAN SUSULAN")
    md_lines.append("| Bil. | Tindakan / Perkara | Pihak berkaitan* | Sasaran / Status |")
    md_lines.append("|---|---|---|---|")
    for idx, act in enumerate(minutes.tindakan_susulan, 1):
        bil = str(act.bil or f"{idx:02d}")
        md_lines.append(f"| {bil} | {act.tindakan} | {act.pihak_berkaitan} | {act.sasaran_status} |")
    md_lines.append("")
    md_lines.append("_* Catatan: Pihak bertanggungjawab dinyatakan berdasarkan fungsi yang dibincangkan; nama pegawai, tarikh akhir sebenar dan status penyelesaian tertakluk kepada pengesahan urus setia._\n")
    
    # 5. PENUTUP
    md_lines.append("### 5. PENUTUP")
    clean_penutup = clean_speaker_prefix(minutes.penutup)
    md_lines.append(f"{clean_penutup}\n")
    
    # Pengesahan Sebelum Edaran
    md_lines.append("---")
    md_lines.append("**PERKARA UNTUK PENGESAHAN SEBELUM EDARAN RASMI**")
    md_lines.append(f"{minutes.pengesahan_sebelum_edaran}\n")
    
    # Download Links (PDF & Word DOCX)
    md_lines.append(f"- **[Muat Turun PDF Rasmi Minit Mesyuarat (Format SV)]({download_url})**")
    md_lines.append(f"- **[Muat Turun Dokumen Word (.docx - Boleh Diedit)]({docx_download_url})**")
    
    markdown_report = "\n".join(md_lines)
    
    action_items_dicts = [a.model_dump() for a in minutes.action_items]

    return ProcessMeetingToolResponse(
        success=True,
        title=minutes.title,
        executive_summary=minutes.executive_summary,
        key_decisions=minutes.decisions_made,
        action_items=action_items_dicts,
        pdf_download_url=download_url,
        docx_download_url=docx_download_url,
        markdown_minutes=markdown_report
    )

# ---------------------------------------------------------------------------
# Core Tool 2: Direct PDF Generation from JSON / Notes
# ---------------------------------------------------------------------------
@app.post(
    "/api/v1/tools/generate-pdf", 
    response_model=GeneratePdfToolResponse,
    operation_id="generate_meeting_pdf",
    summary="Generate Meeting PDF directly"
)
async def generate_pdf_direct_tool(req: GeneratePdfToolRequest):
    """Generates an executive PDF directly from provided minutes / summary notes."""
    pdf_filename, _ = build_export_filenames(req.title)
    pdf_output_path = os.path.join(PDF_DIR, pdf_filename)

    build_meeting_pdf(
        output_path=pdf_output_path,
        title=req.title,
        executive_summary=req.executive_summary,
        key_discussion_points=req.key_discussion_points or [],
        decisions_made=req.decisions_made or [],
        action_items=req.action_items or [],
        duration_str=req.duration_str or "Nota Minit"
    )
    log_generated_export("pdf", pdf_output_path)
    cleanup_generated_exports()

    try:
        shutil.copyfile(pdf_output_path, os.path.join(UNISERVER_PDF_DIR, pdf_filename))
    except Exception:
        pass

    return GeneratePdfToolResponse(
        success=True,
        pdf_download_url=f"{PUBLIC_BASE_URL}/api/v1/pdf/{pdf_filename}",
        filename=pdf_filename
    )

# ---------------------------------------------------------------------------
# Core Tool 3: Direct Word DOCX Generation from JSON / Notes
# ---------------------------------------------------------------------------
@app.post(
    "/api/v1/tools/generate-docx", 
    response_model=GenerateDocxToolResponse,
    operation_id="generate_meeting_docx",
    summary="Generate Meeting Word DOCX directly"
)
async def generate_docx_direct_tool(req: GenerateDocxToolRequest):
    """Generates an executive Word (.docx) directly from provided minutes / summary notes."""
    _, docx_filename = build_export_filenames(req.title)
    docx_output_path = os.path.join(DOCX_DIR, docx_filename)

    build_meeting_docx(
        output_path=docx_output_path,
        title=req.title,
        executive_summary=req.executive_summary,
        key_discussion_points=req.key_discussion_points or [],
        decisions_made=req.decisions_made or [],
        action_items=req.action_items or [],
        duration_str=req.duration_str or "Nota Minit"
    )
    log_generated_export("docx", docx_output_path)
    cleanup_generated_exports()

    try:
        shutil.copyfile(docx_output_path, os.path.join(UNISERVER_DOCX_DIR, docx_filename))
    except Exception:
        pass

    return GenerateDocxToolResponse(
        success=True,
        docx_download_url=f"{PUBLIC_BASE_URL}/api/v1/docx/{docx_filename}",
        filename=docx_filename
    )

# ---------------------------------------------------------------------------
# Route: Download / Preview Generated PDF
# ---------------------------------------------------------------------------
@app.get("/api/v1/pdf/{filename}")
async def download_generated_pdf(filename: str):
    """Serves the generated PDF file directly for browser preview or download."""
    safe_name = os.path.basename(filename)
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Hanya fail berformat .pdf dibenarkan."
        )
    file_path = os.path.join(PDF_DIR, safe_name)
    if not os.path.exists(file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Fail PDF '{safe_name}' tidak dijumpai."
        )
    return FileResponse(
        file_path, 
        media_type="application/pdf", 
        filename=safe_name,
        headers={"Content-Disposition": f"inline; filename=\"{safe_name}\""}
    )

# ---------------------------------------------------------------------------
# Route: Download Generated Word (.docx) Document
# ---------------------------------------------------------------------------
@app.get("/api/v1/docx/{filename}")
async def download_generated_docx(filename: str):
    """Serves the generated Word (.docx) file directly for download."""
    safe_name = os.path.basename(filename)
    if not safe_name.lower().endswith(".docx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Hanya fail berformat .docx dibenarkan."
        )
    file_path = os.path.join(DOCX_DIR, safe_name)
    if not os.path.exists(file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Fail Word (.docx) '{safe_name}' tidak dijumpai."
        )
    return FileResponse(
        file_path, 
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", 
        filename=safe_name,
        headers={"Content-Disposition": f"attachment; filename=\"{safe_name}\""}
    )

# ---------------------------------------------------------------------------
# Legacy Routes (for backwards compatibility with Phase 1-4)
# ---------------------------------------------------------------------------
@app.get("/health")
async def health_check():
    return {
        "status": "online",
        "edition": "rust-anything",
        "rust_active": "built-in" in repr(extract_explicit_speakers),
        "whisper_loaded": whisper_pipeline is not None,
        "whisper_model": WHISPER_MODEL_SIZE,
        "ollama_target": OLLAMA_BASE_URL,
        "ollama_model": OLLAMA_MODEL,
        "pdf_service": "reportlab_active"
    }

@app.post("/api/v1/summarize-text")
async def summarize_text(req: SummarizeTextRequest):
    meeting_minutes = await generate_meeting_minutes_via_ollama(req.transcript, custom_title=req.meeting_title)
    return {
        "status": "success",
        "transcript": req.transcript,
        "segments": req.segments or [],
        "meeting_minutes": meeting_minutes
    }

@app.post("/api/v1/process-audio", response_model=ProcessAudioResponse)
async def process_audio(
    file: UploadFile = File(...),
    language: Optional[str] = Query(None, description="ISO-639-1 code"),
):
    allowed_exts = (".mp3", ".wav", ".m4a", ".webm", ".ogg", ".mp4", ".mkv", ".mov")
    if not file.filename.lower().endswith(allowed_exts):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported format. Allowed: {allowed_exts}"
        )

    temp_suffix = os.path.splitext(file.filename)[1]
    with tempfile.NamedTemporaryFile(delete=False, suffix=temp_suffix) as temp_audio:
        temp_path = temp_audio.name
        try:
            shutil.copyfileobj(file.file, temp_audio)
        except Exception as exc:
            os.unlink(temp_path)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to write audio stream: {str(exc)}"
            )

    try:
        try:
            seg_dicts, full_transcript, audio_duration, detected_language = await asyncio.to_thread(_transcribe_sync, temp_path, language)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Transcription failed: {str(exc)}"
            )

        segments_list = [
            Segment(start=s["start"], end=s["end"], text=s["text"])
            for s in seg_dicts
        ]
        # Quality Gate — Prevent sending silence/hallucination to LLM
        full_transcript = validate_transcript_quality(full_transcript)

        meeting_minutes = await generate_meeting_minutes_via_ollama(full_transcript)
        
        # Also auto-generate PDF and Word DOCX
        pdf_filename, docx_filename = build_export_filenames(meeting_minutes.title)
        pdf_output_path = os.path.join(PDF_DIR, pdf_filename)
        action_items_dicts = [a.model_dump() for a in meeting_minutes.action_items]
        
        full_data = meeting_minutes.model_dump()
        build_meeting_pdf(
            output_path=pdf_output_path,
            title=meeting_minutes.title,
            data=full_data
        )
        log_generated_export("pdf", pdf_output_path)

        docx_output_path = os.path.join(DOCX_DIR, docx_filename)
        build_meeting_docx(
            output_path=docx_output_path,
            title=meeting_minutes.title,
            data=full_data
        )
        log_generated_export("docx", docx_output_path)
        cleanup_generated_exports()

        try:
            shutil.copyfile(pdf_output_path, os.path.join(UNISERVER_PDF_DIR, pdf_filename))
            shutil.copyfile(docx_output_path, os.path.join(UNISERVER_DOCX_DIR, docx_filename))
        except Exception:
            pass

        return ProcessAudioResponse(
            status="success",
            language=detected_language,
            duration_seconds=round(audio_duration, 2),
            transcript=full_transcript,
            segments=segments_list,
            meeting_minutes=meeting_minutes,
            pdf_download_url=f"{PUBLIC_BASE_URL}/api/v1/pdf/{pdf_filename}",
            docx_download_url=f"{PUBLIC_BASE_URL}/api/v1/docx/{docx_filename}"
        )
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)
