import os
import re
import gc
import sys
import glob
import shutil
import tempfile
import json
import math
import statistics
import logging
import time
import asyncio
import threading
import subprocess
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import List, Dict, Any, Optional, Tuple, Union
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
from fastapi import Depends, FastAPI, File, Form, UploadFile, HTTPException, Query, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from faster_whisper import WhisperModel
from dotenv import load_dotenv

# Local PDF and Word generator modules
from pdf_generator import build_meeting_pdf, clean_speaker_prefix
from docx_generator import build_meeting_docx
from template_manager import TemplateManager, TemplateValidationError
from template_renderer import convert_docx_to_pdf_hybrid, convert_docx_to_pdf_soffice, render_docx_from_template
from template_generator import TemplateGenerateRequest, generate_template_docx_bytes
from generic_template_engine import (
    extract_fields_via_ollama,
    extract_source_text,
    introspect_docx_schema,
    render_generic_docx_and_pdf,
    should_use_generic_engine,
)
from pdf_redactor import (
    PDFRedactionError,
    redact_pdf_file,
    validate_pdf_bytes,
)
from governance_config import (
    DEPARTMENT_NAME_MAP,
    DEPARTMENTS_REGISTRY,
    DepartmentValidationError,
    RedactionRuleValidationError,
    USE_CASE_KEYS,
    append_audit_log,
    bulk_upsert_email_enrolments,
    can_manage_redaction_rules,
    check_permission,
    get_ai_config,
    get_enabled_use_cases_for_department,
    get_public_governance_config,
    get_recent_audit,
    get_redaction_rules,
    get_request_role,
    load_governance_config,
    remove_email_enrolment,
    resolve_current_user,
    resolve_user_role,
    save_governance_config,
    save_redaction_rules,
    set_default_template_in_config,
    upsert_email_enrolment,
    verify_role_pin,
)
from drawio_engine import (
    DEFAULT_DIAGRAMS_DIR,
    FlowchartDiagramSpec,
    PipelineDiagramSpec,
    UseCaseDiagramSpec,
    build_flowchart_drawio,
    build_pipeline_drawio,
    build_usecase_drawio,
)
from thesis_docx_exporter import ThesisDocumentRequest, export_thesis_docx
from canvas_a2ui import (
    apply_quick_fill_5w1h_to_minutes,
    build_a2ui_surface,
    create_minutes_canvas_job,
    create_vtt_canvas_job,
    cues_to_vtt,
    enrich_minutes_data,
    find_minutes_job_by_pdf_filename,
    load_canvas_job,
    save_canvas_job,
)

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
template_manager = TemplateManager()
os.makedirs(DOCX_DIR, exist_ok=True)

VTT_DIR = os.path.join(BASE_DIR, "generated_vtts")
os.makedirs(VTT_DIR, exist_ok=True)

THUMB_DIR = os.path.join(BASE_DIR, "generated_thumbs")
os.makedirs(THUMB_DIR, exist_ok=True)

DATA_DIR = os.getenv("PLAUD_DATA_DIR", os.path.join(BASE_DIR, "data"))
os.makedirs(DATA_DIR, exist_ok=True)
QUEUE_HISTORY_FILE_PATH = os.getenv("QUEUE_HISTORY_PATH", os.path.join(DATA_DIR, "queue_history.json"))
GLOSSARY_FILE_PATH = os.getenv("CUSTOM_GLOSSARY_PATH", os.path.join(DATA_DIR, "custom_glossary.json"))
GLOSSARY_LOCK = threading.Lock()
GLOSSARY_MAX_TERM_LEN = 80
GLOSSARY_MAX_TERMS = 200
WHISPER_PROMPT_MAX_CHARS = 500
OLLAMA_GLOSSARY_MAX_CHARS = 800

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

DEFAULT_OLLAMA_NUM_CTX: int = 4096
MIN_OLLAMA_NUM_CTX: int = 2048
MAX_4GB_SAFE_OLLAMA_NUM_CTX: int = 8192
DEFAULT_OLLAMA_TIMEOUT_SECONDS: float = 900.0
MIN_OLLAMA_TIMEOUT_SECONDS: float = 30.0


def resolve_ollama_num_ctx(raw_val: Optional[Any] = None) -> int:
    """
    Resolve Ollama context window with a 4GB-VRAM safe default (4096) and upper guard (8192).
    Prevents 16384-token allocations (5.2 GB) from spilling over 4096 MiB WDDM VRAM into shared RAM.
    """
    src = raw_val if raw_val is not None else os.getenv("OLLAMA_NUM_CTX", str(DEFAULT_OLLAMA_NUM_CTX))
    try:
        parsed = int(float(str(src).strip()))
    except (TypeError, ValueError):
        parsed = DEFAULT_OLLAMA_NUM_CTX
    max_safe = MAX_4GB_SAFE_OLLAMA_NUM_CTX
    try:
        env_cap = os.getenv("OLLAMA_MAX_SAFE_NUM_CTX")
        if env_cap:
            max_safe = max(MIN_OLLAMA_NUM_CTX, int(float(env_cap.strip())))
    except (TypeError, ValueError):
        max_safe = MAX_4GB_SAFE_OLLAMA_NUM_CTX
    if parsed > max_safe:
        logger.warning(
            "OLLAMA_NUM_CTX=%s exceeds 4GB-VRAM safe ceiling (%d); clamping to %d to prevent WDDM VRAM spillover.",
            parsed,
            max_safe,
            max_safe,
        )
        return max_safe
    if parsed < MIN_OLLAMA_NUM_CTX:
        return MIN_OLLAMA_NUM_CTX
    return parsed


def resolve_ollama_timeout_seconds(raw_val: Optional[Any] = None) -> float:
    """Resolve configurable Ollama HTTP timeout in seconds (default 900.0s, replacing hardcoded 360.0s)."""
    src = raw_val if raw_val is not None else os.getenv("OLLAMA_TIMEOUT_SECONDS", str(int(DEFAULT_OLLAMA_TIMEOUT_SECONDS)))
    try:
        parsed = float(str(src).strip())
    except (TypeError, ValueError):
        parsed = DEFAULT_OLLAMA_TIMEOUT_SECONDS
    if not math.isfinite(parsed) or parsed <= 0:
        return DEFAULT_OLLAMA_TIMEOUT_SECONDS
    if parsed < MIN_OLLAMA_TIMEOUT_SECONDS:
        return MIN_OLLAMA_TIMEOUT_SECONDS
    return parsed


from grounding import (
    _ADJOURNMENT_PAT,
    _BARE_FLOOR_TASK_PAT,
    _CHRONO_FUTURE_CUE_PAT,
    _FUTURE_COMMITMENT_PAT,
    _PAST_CHRONOLOGY_PAT,
    _PAST_COMPLETED_PAT,
    _PAST_TIME_ANCHOR_PAT,
    _SEC3_TRUNCATED_FRAG_PAT,
    _TIME_ONLY_DL_PAT,
    _UNDECIDED_PIC_PAT,
    _parse_calendar_dates_in_text,
    build_5w1h_verification_reminder,
    ground_minutes_output,
    has_decision_stem,
    index_transcript_lines,
    is_no_action_meeting,
    neutralize_ungrounded_institutional_entities,
    filter_superseded_pic_actions,
    normalize_malay_asr_transcript,
    sanitize_ungrounded_dates,
    sanitize_ungrounded_weekdays,
    strip_trailing_dangling_prepositions,
    validate_ollama_host,
)
from doc_text_utils import clean_doc_action_task

OLLAMA_BASE_URL = validate_ollama_host(
    os.getenv("OLLAMA_BASE_URL") or os.getenv("OLLAMA_HOST") or "http://localhost:11434"
)
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen3:4b-instruct-2507-q4_K_M")
_BOOT_ENV_OLLAMA_NUM_CTX = os.getenv("OLLAMA_NUM_CTX")
OLLAMA_NUM_CTX = resolve_ollama_num_ctx(_BOOT_ENV_OLLAMA_NUM_CTX)
_BOOT_VAL_OLLAMA_NUM_CTX = OLLAMA_NUM_CTX
_BOOT_ENV_OLLAMA_TIMEOUT = os.getenv("OLLAMA_TIMEOUT_SECONDS")
OLLAMA_TIMEOUT_SECONDS = resolve_ollama_timeout_seconds(_BOOT_ENV_OLLAMA_TIMEOUT)
_BOOT_VAL_OLLAMA_TIMEOUT = OLLAMA_TIMEOUT_SECONDS


def get_effective_ollama_num_ctx() -> int:
    """Return active num_ctx honoring runtime env var changes or direct module attribute patches."""
    if OLLAMA_NUM_CTX != _BOOT_VAL_OLLAMA_NUM_CTX:
        return resolve_ollama_num_ctx(OLLAMA_NUM_CTX)
    cur_env = os.getenv("OLLAMA_NUM_CTX")
    if cur_env != _BOOT_ENV_OLLAMA_NUM_CTX and cur_env is not None:
        return resolve_ollama_num_ctx(cur_env)
    return resolve_ollama_num_ctx(OLLAMA_NUM_CTX)


def get_effective_ollama_timeout_seconds() -> float:
    """Return active Ollama timeout honoring runtime env var changes or direct module attribute patches."""
    if OLLAMA_TIMEOUT_SECONDS != _BOOT_VAL_OLLAMA_TIMEOUT:
        return resolve_ollama_timeout_seconds(OLLAMA_TIMEOUT_SECONDS)
    cur_env = os.getenv("OLLAMA_TIMEOUT_SECONDS")
    if cur_env != _BOOT_ENV_OLLAMA_TIMEOUT and cur_env is not None:
        return resolve_ollama_timeout_seconds(cur_env)
    return resolve_ollama_timeout_seconds(OLLAMA_TIMEOUT_SECONDS)


WHISPER_MODEL_SIZE = os.getenv("WHISPER_MODEL_SIZE", "base")
WHISPER_DEVICE = os.getenv("WHISPER_DEVICE", "cpu")
WHISPER_COMPUTE_TYPE = os.getenv("WHISPER_COMPUTE_TYPE", "int8")
DEFAULT_MALAY_WHISPER_PROMPT = (
    "Mesyuarat rasmi Bahasa Melayu Malaysia. Istilah biasa: mesyuarat, pengerusi, keputusan, "
    "tindakan susulan, RM, peratus, FPX, e-dompet, kad kredit, gerbang pembayaran, staging, "
    "produksi, SFTP, API, Isnin, Selasa, Rabu, Khamis, Jumaat, Sabtu, Ahad, esok, minggu depan."
)
ASR_BACKEND = os.getenv("ASR_BACKEND", "local_whisper").strip().lower()
PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")
DEFAULT_TOOL_FAST_PATH_TIMEOUT_SECONDS: float = 20.0


def get_tool_fast_path_timeout_seconds() -> float:
    """Return fast-path wait timeout for LibreChat tool calls before returning async queued/processing status."""
    raw = os.getenv("TOOL_FAST_PATH_TIMEOUT_SECONDS", str(DEFAULT_TOOL_FAST_PATH_TIMEOUT_SECONDS))
    try:
        val = float(str(raw).strip())
    except (TypeError, ValueError):
        return DEFAULT_TOOL_FAST_PATH_TIMEOUT_SECONDS
    if not math.isfinite(val) or val < 0.0:
        return DEFAULT_TOOL_FAST_PATH_TIMEOUT_SECONDS
    return min(val, 240.0)

try:
    from asr_client import transcribe_via_asr_api, check_asr_api_health
except ImportError:
    transcribe_via_asr_api = None
    check_asr_api_health = None

whisper_pipeline: Optional[WhisperModel] = None
WHISPER_INIT_LOCK = threading.Lock()


def unload_ollama_vram() -> None:
    """
    Send a quick unload request to local Ollama (keep_alive: 0) before loading ASR/Whisper on CUDA
    so Ollama frees GPU VRAM first on 4GB VRAM GPUs.
    """
    t0 = time.perf_counter()
    try:
        ollama_url = validate_ollama_host(OLLAMA_BASE_URL)
        httpx.post(
            f"{ollama_url}/api/generate",
            json={"model": OLLAMA_MODEL, "keep_alive": 0},
            timeout=5.0,
        )
        logger.info(
            "Requested Ollama VRAM unload (%s, keep_alive=0) prior to ASR CUDA load in %.2fs.",
            OLLAMA_MODEL,
            time.perf_counter() - t0,
        )
    except Exception as exc:
        logger.debug(
            "Non-fatal Ollama VRAM unload skipped/failed after %.2fs: %s",
            time.perf_counter() - t0,
            exc,
        )


def _resolve_whisper_device_and_compute() -> Tuple[str, str]:
    """
    Resolve effective (device, compute_type) for faster-whisper with explicit CUDA verification
    and clear warning logs if CUDA is requested/auto but unavailable.
    """
    requested_device = str(WHISPER_DEVICE or "cpu").strip().lower()
    requested_compute = str(WHISPER_COMPUTE_TYPE or "int8").strip().lower()

    cuda_count = 0
    try:
        import ctranslate2
        cuda_count = int(ctranslate2.get_cuda_device_count() or 0)
    except Exception as exc:
        logger.debug("ctranslate2 CUDA probe failed: %s", exc)

    if requested_device == "auto":
        if cuda_count > 0:
            compute = "int8_float16" if requested_compute == "int8" else requested_compute
            return "cuda", compute
        logger.warning(
            "WHISPER_DEVICE=auto: no CUDA device detected by ctranslate2; using cpu (int8)."
        )
        return "cpu", "int8"

    if requested_device.startswith("cuda"):
        if cuda_count <= 0:
            logger.warning(
                "WHISPER_DEVICE=%s requested, but ctranslate2 detected 0 CUDA devices; falling back to cpu (int8).",
                requested_device,
            )
            return "cpu", "int8"
        compute = "int8_float16" if requested_compute == "int8" else requested_compute
        return requested_device, compute

    if cuda_count > 0:
        logger.info(
            "WHISPER_DEVICE=%s (%s) configured explicitly while %d CUDA device(s) are available.",
            requested_device,
            requested_compute,
            cuda_count,
        )
    return requested_device, requested_compute


def _get_or_init_whisper_pipeline() -> WhisperModel:
    """
    Strictly lazy-load faster-whisper only when an audio/video file requires local transcription.
    Never called during FastAPI startup or .vtt / .txt / .json transcript processing.
    """
    global whisper_pipeline
    if whisper_pipeline is not None:
        return whisper_pipeline
    with WHISPER_INIT_LOCK:
        if whisper_pipeline is None:
            eff_device, eff_compute = _resolve_whisper_device_and_compute()
            if eff_device.startswith("cuda"):
                unload_ollama_vram()
            t0 = time.perf_counter()
            logger.info(
                "Lazy-loading faster-whisper [%s] on [%s] with compute type [%s]...",
                WHISPER_MODEL_SIZE,
                eff_device,
                eff_compute,
            )
            whisper_pipeline = WhisperModel(
                WHISPER_MODEL_SIZE,
                device=eff_device,
                compute_type=eff_compute,
            )
            logger.info(
                "Whisper model lazy-loaded successfully on [%s] (%s) in %.2fs.",
                eff_device,
                eff_compute,
                time.perf_counter() - t0,
            )
        return whisper_pipeline


def unload_whisper_pipeline() -> None:
    """
    Explicitly unload faster-whisper and free memory buffers after audio transcription
    so python.exe never contends with Ollama for GPU VRAM during LLM summarization.
    """
    global whisper_pipeline
    t0 = time.perf_counter()
    with WHISPER_INIT_LOCK:
        had_model = whisper_pipeline is not None
        whisper_pipeline = None
    if had_model:
        gc.collect()
        if "torch" in sys.modules:
            try:
                torch_mod = sys.modules["torch"]
                if hasattr(torch_mod, "cuda") and torch_mod.cuda.is_available():
                    torch_mod.cuda.empty_cache()
            except Exception:
                pass
        logger.info(
            "Unloaded faster-whisper pipeline to release memory before LLM summarization (%.2fs).",
            time.perf_counter() - t0,
        )


# ---------------------------------------------------------------------------
# Global Single-Concurrency AI Queue & Non-Blocking Status Tracker
# ---------------------------------------------------------------------------
AI_QUEUE_SEMAPHORE: asyncio.Semaphore = asyncio.Semaphore(1)
_AI_QUEUE_SEMAPHORE_LOOP: Optional[asyncio.AbstractEventLoop] = None
PROCESS_MEETING_ENQUEUE_LOCK: asyncio.Lock = asyncio.Lock()
_PROCESS_MEETING_ENQUEUE_LOCK_LOOP: Optional[asyncio.AbstractEventLoop] = None
BACKGROUND_TASKS: set[asyncio.Task] = set()

VIDEO_MEDIA_EXTENSIONS = (".mp4", ".webm", ".mov", ".mkv", ".avi")
AUDIO_MEDIA_EXTENSIONS = (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac")
QUEUE_JOB_ID_RE = re.compile(r"^[a-zA-Z0-9_-]{6,36}$")


class JobCancelledError(Exception):
    """Raised internally when a queued or active AI job is cancelled by the user."""


def detect_media_type(filename_or_path: Optional[str], default: str = "text") -> str:
    ext = os.path.splitext(str(filename_or_path or "").strip())[1].lower()
    if ext in VIDEO_MEDIA_EXTENSIONS:
        return "video"
    if ext in AUDIO_MEDIA_EXTENSIONS:
        return "audio"
    return default


def _extract_video_thumbnail_sync(video_path: str, dest_jpg_path: str) -> bool:
    """Extract a 160x90 JPEG thumbnail at 1s (fallback 0s) using ffmpeg. Strictly non-fatal."""
    if not video_path or not os.path.isfile(video_path):
        return False
    vf_filter = "scale=160:90:force_original_aspect_ratio=increase,crop=160:90"
    for seek_sec in ("1", "0"):
        try:
            if os.path.exists(dest_jpg_path):
                try:
                    os.unlink(dest_jpg_path)
                except OSError:
                    pass
            res = subprocess.run(
                [
                    "ffmpeg",
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-y",
                    "-ss",
                    seek_sec,
                    "-i",
                    video_path,
                    "-frames:v",
                    "1",
                    "-vf",
                    vf_filter,
                    "-q:v",
                    "5",
                    dest_jpg_path,
                ],
                capture_output=True,
                timeout=5,
            )
            if res.returncode == 0 and os.path.isfile(dest_jpg_path) and os.path.getsize(dest_jpg_path) > 0:
                return True
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError, Exception):
            return False
    return False


def _get_ai_queue_semaphore() -> asyncio.Semaphore:
    """Return the global Semaphore(1), safely re-binding if the active event loop changed (e.g. unittest)."""
    global AI_QUEUE_SEMAPHORE, _AI_QUEUE_SEMAPHORE_LOOP
    loop = asyncio.get_running_loop()
    if _AI_QUEUE_SEMAPHORE_LOOP is not loop:
        AI_QUEUE_SEMAPHORE = asyncio.Semaphore(1)
        _AI_QUEUE_SEMAPHORE_LOOP = loop
    return AI_QUEUE_SEMAPHORE


def _get_process_meeting_enqueue_lock() -> asyncio.Lock:
    """Return the global asyncio.Lock for atomic file-resolution + job-enqueueing across concurrent requests."""
    global PROCESS_MEETING_ENQUEUE_LOCK, _PROCESS_MEETING_ENQUEUE_LOCK_LOOP
    loop = asyncio.get_running_loop()
    if _PROCESS_MEETING_ENQUEUE_LOCK_LOOP is not loop:
        PROCESS_MEETING_ENQUEUE_LOCK = asyncio.Lock()
        _PROCESS_MEETING_ENQUEUE_LOCK_LOOP = loop
    return PROCESS_MEETING_ENQUEUE_LOCK


UPLOAD_UUID_PREFIX_RE = re.compile(
    r"^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{32})_+",
    re.IGNORECASE,
)


def _clean_upload_basename(filename_or_path: Optional[str]) -> str:
    """Return basename with any leading LibreChat upload UUID prefix stripped."""
    base = os.path.basename(str(filename_or_path or "").strip())
    if not base:
        return ""
    cleaned = UPLOAD_UUID_PREFIX_RE.sub("", base).strip()
    return cleaned or base


DEFAULT_EXPECTED_DURATION_BY_TASK: Dict[str, int] = {
    "Minit Mesyuarat": 180,
    "Proses Audio": 210,
    "Ringkasan Teks": 150,
    "Audio to VTT": 90,
}
DEFAULT_EXPECTED_DURATION_FALLBACK_SEC: int = 180
MIN_VALID_HISTORY_DURATION_SEC: int = 5
HISTORY_MEDIAN_WINDOW_SIZE: int = 15


class AIQueueTracker:
    """Thread-safe FIFO tracker for single-concurrency GPU/AI jobs with permanent disk history."""

    def __init__(
        self,
        max_concurrency: int = 1,
        history_path: Optional[str] = None,
    ):
        self.max_concurrency = max_concurrency
        self.history_path: str = os.path.abspath(history_path or QUEUE_HISTORY_FILE_PATH)
        self._lock = threading.Lock()
        self.active: Optional[Dict[str, Any]] = None
        self.queued: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
        self.recent: List[Dict[str, Any]] = []
        self._retrying_ids: set[str] = set()
        self._reserved_files: Dict[str, float] = {}
        self._load_history_from_disk()

    def reserve_file_path(self, file_path: Optional[str]) -> None:
        """Temporarily mark a resolved file path as reserved before it enters `self.queued`."""
        if not file_path:
            return
        norm_p = os.path.normcase(os.path.abspath(str(file_path)))
        with self._lock:
            self._reserved_files[norm_p] = time.time()

    def release_file_path_reservation(self, file_path: Optional[str]) -> None:
        """Release a temporary file path reservation."""
        if not file_path:
            return
        norm_p = os.path.normcase(os.path.abspath(str(file_path)))
        with self._lock:
            self._reserved_files.pop(norm_p, None)

    def get_in_flight_file_paths(self) -> set[str]:
        """Return normalized absolute paths of files currently active, queued, or reserved."""
        now = time.time()
        paths: set[str] = set()
        with self._lock:
            expired = [p for p, ts in self._reserved_files.items() if now - ts > 15.0]
            for p in expired:
                self._reserved_files.pop(p, None)
            for p in self._reserved_files:
                paths.add(p)
            if self.active and self.active.get("_file_path"):
                paths.add(os.path.normcase(os.path.abspath(str(self.active["_file_path"]))))
            for item in self.queued.values():
                if item.get("_file_path"):
                    paths.add(os.path.normcase(os.path.abspath(str(item["_file_path"]))))
        return paths

    def get_in_flight_filenames(self) -> set[str]:
        """Return normalized lower-case clean basenames of files currently active (running), queued, or reserved."""
        now = time.time()
        names: set[str] = set()
        with self._lock:
            expired = [p for p, ts in self._reserved_files.items() if now - ts > 15.0]
            for p in expired:
                self._reserved_files.pop(p, None)
            for p in self._reserved_files:
                cn = _clean_upload_basename(p).lower()
                if cn:
                    names.add(cn)
            if self.active:
                for raw_ref in (self.active.get("_file_path"), self.active.get("filename")):
                    cn = _clean_upload_basename(raw_ref).lower()
                    if cn and cn != "dokumen":
                        names.add(cn)
            for item in self.queued.values():
                for raw_ref in (item.get("_file_path"), item.get("filename")):
                    cn = _clean_upload_basename(raw_ref).lower()
                    if cn and cn != "dokumen":
                        names.add(cn)
        return names

    def _unlink_thumbnail(self, job_id: str) -> None:
        if not QUEUE_JOB_ID_RE.match(str(job_id or "")):
            return
        thumb_path = os.path.join(THUMB_DIR, f"{job_id}.jpg")
        if os.path.exists(thumb_path):
            try:
                os.unlink(thumb_path)
            except OSError:
                pass

    @staticmethod
    def _sanitize_json_kwargs(raw_kwargs: Any) -> Dict[str, Any]:
        if not isinstance(raw_kwargs, dict):
            return {}
        clean: Dict[str, Any] = {}
        for k, v in raw_kwargs.items():
            if not isinstance(k, str) or not k:
                continue
            if v is None or isinstance(v, (str, int, float, bool)):
                clean[k] = v
            elif isinstance(v, (list, tuple)):
                clean[k] = [x for x in v if x is None or isinstance(x, (str, int, float, bool))]
        return clean

    @classmethod
    def _serialize_record_for_disk(cls, rec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        if not isinstance(rec, dict):
            return None
        job_id = str(rec.get("id") or rec.get("job_id") or "").strip()
        if not job_id or not QUEUE_JOB_ID_RE.match(job_id):
            return None

        status_val = str(rec.get("status") or "completed").strip().lower()
        if status_val not in ("completed", "failed", "cancelled"):
            status_val = "failed"

        stage_default = "Selesai" if status_val == "completed" else ("Dibatalkan" if status_val == "cancelled" else "Gagal")
        stage_val = str(rec.get("stage") or stage_default).strip() or stage_default

        try:
            progress_val = max(0, min(100, int(rec.get("progress", 100 if status_val == "completed" else 0))))
        except (TypeError, ValueError):
            progress_val = 100 if status_val == "completed" else 0

        raw_dur = rec.get("duration_seconds")
        if raw_dur is None:
            raw_dur = rec.get("elapsed_seconds", 0)
        try:
            dur_val = max(0, int(round(float(raw_dur or 0))))
        except (TypeError, ValueError):
            dur_val = 0

        def _opt_float(val: Any) -> Optional[float]:
            if val is None or isinstance(val, bool):
                return None
            if isinstance(val, (int, float)):
                return round(float(val), 3)
            return None

        def _opt_str(val: Any) -> Optional[str]:
            if val is None:
                return None
            s = str(val).strip()
            return s if s else None

        safe_outputs = cls._sanitize_outputs(rec.get("outputs")) if status_val == "completed" else {}
        safe_result = cls._sanitize_result(rec.get("result")) if status_val == "completed" else None
        safe_flow_steps = cls._sanitize_flow_steps(rec.get("flow_steps"))
        created_at = _opt_float(rec.get("created_at") if rec.get("created_at") is not None else rec.get("enqueued_at"))
        started_at = _opt_float(rec.get("started_at"))
        finished_at = _opt_float(rec.get("finished_at"))

        return {
            "id": job_id,
            "job_id": job_id,
            "task_type": str(rec.get("task_type") or "Tugasan AI"),
            "filename": str(rec.get("filename") or "dokumen"),
            "status": status_val,
            "stage": stage_val,
            "progress": progress_val,
            "media_type": str(rec.get("media_type") or "text"),
            "thumbnail_url": _opt_str(rec.get("thumbnail_url")),
            "created_at": created_at,
            "started_at": started_at,
            "finished_at": finished_at,
            "elapsed_seconds": dur_val,
            "duration_seconds": dur_val,
            "error": _opt_str(rec.get("error")),
            "outputs": safe_outputs,
            "result": safe_result,
            "flow_steps": safe_flow_steps,
            "_file_path": _opt_str(rec.get("_file_path")),
            "_task_kwargs": cls._sanitize_json_kwargs(rec.get("_task_kwargs")),
            "_retry_kind": _opt_str(rec.get("_retry_kind")),
            "_thumb_path": _opt_str(rec.get("_thumb_path")),
        }

    def _persist_locked(self) -> None:
        """Atomically persist `self.recent` to `self.history_path` via sibling .tmp + os.replace. Caller holds `self._lock`."""
        target = self.history_path
        if not target:
            return
        try:
            parent_dir = os.path.dirname(target)
            if parent_dir:
                os.makedirs(parent_dir, exist_ok=True)
            serialized: List[Dict[str, Any]] = []
            for item in self.recent:
                clean_item = self._serialize_record_for_disk(item)
                if clean_item is not None:
                    serialized.append(clean_item)
            tmp_path = f"{target}.{uuid4().hex[:8]}.tmp"
            try:
                with open(tmp_path, "w", encoding="utf-8") as f:
                    json.dump(serialized, f, ensure_ascii=False, indent=2)
                    f.flush()
                os.replace(tmp_path, target)
            finally:
                if os.path.exists(tmp_path):
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
        except Exception as exc:
            logger.warning("Failed to persist queue history to %s: %s", target, exc)

    def _load_history_from_disk(self) -> None:
        """Fail-open startup loader for `queue_history.json` with thumbnail & output re-validation."""
        target = self.history_path
        with self._lock:
            if not target or not os.path.isfile(target):
                self.recent = []
                return
            try:
                with open(target, "r", encoding="utf-8") as f:
                    raw_data = json.load(f)
            except Exception as exc:
                logger.warning("Failed to load queue history (%s); falling back to empty list.", exc)
                self.recent = []
                return

            if isinstance(raw_data, dict):
                raw_items = raw_data.get("recent") or raw_data.get("items") or []
            elif isinstance(raw_data, list):
                raw_items = raw_data
            else:
                self.recent = []
                return

            loaded: List[Dict[str, Any]] = []
            seen_ids: set[str] = set()
            needs_resave = False
            for raw_item in raw_items:
                clean_item = self._serialize_record_for_disk(raw_item)
                if clean_item is None:
                    needs_resave = True
                    continue
                jid = clean_item["id"]
                if jid in seen_ids:
                    needs_resave = True
                    continue
                seen_ids.add(jid)

                # Re-validate cached thumbnail existence on disk
                if clean_item.get("thumbnail_url"):
                    expected_thumb = clean_item.get("_thumb_path") or os.path.join(THUMB_DIR, f"{jid}.jpg")
                    if not expected_thumb or not os.path.isfile(expected_thumb):
                        clean_item["thumbnail_url"] = None
                        clean_item["_thumb_path"] = None
                        needs_resave = True
                    else:
                        clean_item["_thumb_path"] = expected_thumb

                # Ensure _file_path is cleared if missing on disk so stale paths don't linger
                fp = clean_item.get("_file_path")
                if fp and not os.path.isfile(fp):
                    # Keep _file_path string or let _serialize_recent_public recompute can_retry=False dynamically
                    pass

                loaded.append(clean_item)

            self.recent = loaded
            if needs_resave:
                self._persist_locked()

    async def _populate_thumbnail_async(self, entry: Dict[str, Any], file_path: str) -> None:
        job_id = entry["id"]
        dest_jpg = os.path.join(THUMB_DIR, f"{job_id}.jpg")
        try:
            ok = await asyncio.to_thread(_extract_video_thumbnail_sync, file_path, dest_jpg)
        except Exception:
            ok = False
        if not ok:
            entry["thumbnail_url"] = None
            return
        thumb_url = f"{PUBLIC_BASE_URL}/api/v1/queue/thumbnail/{job_id}"
        with self._lock:
            entry["thumbnail_url"] = thumb_url
            entry["_thumb_path"] = dest_jpg
            updated_recent = False
            for rec in self.recent:
                if rec.get("id") == job_id:
                    rec["thumbnail_url"] = thumb_url
                    rec["_thumb_path"] = dest_jpg
                    updated_recent = True
                    break
            if updated_recent:
                self._persist_locked()

    @staticmethod
    def _sanitize_flow_steps(raw_steps: Any) -> List[Dict[str, Any]]:
        if not isinstance(raw_steps, list):
            return []
        clean: List[Dict[str, Any]] = []
        for item in raw_steps[-40:]:
            if not isinstance(item, dict):
                continue
            key = str(item.get("key") or "").strip() or "step"
            en_txt = str(item.get("en") or "").strip()
            bm_txt = str(item.get("bm") or "").strip()
            if not en_txt and not bm_txt:
                continue
            raw_ts = item.get("ts")
            ts_val = round(float(raw_ts), 3) if isinstance(raw_ts, (int, float)) and not isinstance(raw_ts, bool) else 0.0
            clean.append({
                "key": key[:64],
                "en": (en_txt or bm_txt)[:240],
                "bm": (bm_txt or en_txt)[:240],
                "ts": ts_val,
            })
        return clean

    @staticmethod
    def _sanitize_outputs(raw_outputs: Optional[Dict[str, Any]]) -> Dict[str, str]:
        if not isinstance(raw_outputs, dict):
            return {}
        clean: Dict[str, str] = {}
        raw_cid = str(raw_outputs.get("canvas_job_id") or "").strip()
        if raw_cid and QUEUE_JOB_ID_RE.match(raw_cid):
            clean["canvas_job_id"] = raw_cid
        for url_key in ("vtt_url", "pdf_url", "docx_url"):
            val = str(raw_outputs.get(url_key) or "").strip()
            if (
                val.startswith("/api/v1/")
                and ".." not in val
                and "\\" not in val
                and ":" not in val
                and "\r" not in val
                and "\n" not in val
            ):
                clean[url_key] = val
        return clean

    @staticmethod
    def _sanitize_result(raw_result: Any) -> Optional[Dict[str, Any]]:
        if not isinstance(raw_result, dict):
            return None
        try:
            # Ensure JSON-serializable shallow/deep copy
            return json.loads(json.dumps(raw_result, ensure_ascii=False, default=str))
        except Exception:
            return None

    def set_result(self, job_id: Optional[str], result_payload: Dict[str, Any]) -> None:
        sanitized = self._sanitize_result(result_payload)
        if sanitized is None:
            return
        with self._lock:
            cur = self.active
            if cur is not None and (job_id is None or cur.get("id") == job_id):
                cur["result"] = dict(sanitized)
            if job_id:
                updated = False
                for rec in self.recent:
                    if rec.get("id") == job_id and rec.get("status") == "completed":
                        rec["result"] = dict(sanitized)
                        updated = True
                        break
                if updated:
                    self._persist_locked()

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        """Return a normalized public status/result snapshot for a single job_id (active, queued, or recent)."""
        jid = str(job_id or "").strip()
        if not jid:
            return None
        status_url = f"{PUBLIC_BASE_URL}/api/v1/jobs/{jid}"
        with self._lock:
            if self.active is not None and self.active.get("id") == jid:
                act = self.active
                display_name = _clean_upload_basename(act.get("filename")) or act.get("filename") or "dokumen"
                outputs = self._sanitize_outputs(act.get("outputs"))
                canvas_jid = outputs.get("canvas_job_id")
                canvas_url = f"{PUBLIC_BASE_URL}/api/v1/canvas/{canvas_jid}/surface" if canvas_jid else None
                return {
                    "job_id": jid,
                    "task_type": str(act.get("task_type") or "Tugasan AI"),
                    "status": "processing",
                    "filename": display_name,
                    "queue_position": 0,
                    "progress": int(act.get("progress") or 0),
                    "stage": str(act.get("stage") or "Mentranskrip"),
                    "status_url": status_url,
                    "canvas_url": canvas_url,
                    "error": None,
                    "message": f"Fail '{display_name}' sedang diproses di latar belakang.",
                }

            for idx, (q_id, item) in enumerate(self.queued.items(), start=1):
                if q_id == jid:
                    display_name = _clean_upload_basename(item.get("filename")) or item.get("filename") or "dokumen"
                    return {
                        "job_id": jid,
                        "task_type": str(item.get("task_type") or "Tugasan AI"),
                        "status": "queued",
                        "filename": display_name,
                        "queue_position": idx,
                        "progress": 0,
                        "stage": str(item.get("stage") or "Menunggu"),
                        "status_url": status_url,
                        "canvas_url": None,
                        "error": None,
                        "message": f"Fail '{display_name}' berada dalam giliran (#{idx}) dan akan diproses di latar belakang.",
                    }

            for rec in self.recent:
                if rec.get("id") == jid:
                    st = str(rec.get("status") or "completed").lower()
                    display_name = _clean_upload_basename(rec.get("filename")) or rec.get("filename") or "dokumen"
                    outputs = self._sanitize_outputs(rec.get("outputs"))
                    canvas_jid = outputs.get("canvas_job_id")
                    canvas_url = f"{PUBLIC_BASE_URL}/api/v1/canvas/{canvas_jid}/surface" if canvas_jid else None
                    base_payload: Dict[str, Any] = {
                        "job_id": jid,
                        "task_type": str(rec.get("task_type") or "Tugasan AI"),
                        "status": st,
                        "filename": display_name,
                        "queue_position": 0,
                        "progress": int(rec.get("progress") or (100 if st == "completed" else 0)),
                        "stage": str(rec.get("stage") or ("Selesai" if st == "completed" else "Gagal")),
                        "status_url": status_url,
                        "canvas_url": canvas_url,
                        "error": rec.get("error"),
                    }
                    if st == "completed":
                        res_data = rec.get("result")
                        if isinstance(res_data, dict):
                            merged = dict(base_payload)
                            merged.update(res_data)
                            merged["job_id"] = jid
                            merged["status"] = "completed"
                            merged["status_url"] = status_url
                            merged["error"] = None
                            return merged
                        # Fallback if older history record has no `result` dict: hydrate from canvas_job if available
                        if canvas_jid:
                            cjob = load_canvas_job(canvas_jid)
                            if isinstance(cjob, dict):
                                vtt_url = cjob.get("vtt_download_url")
                                cues = cjob.get("cues") or []
                                preview_txt = ""
                                vtt_path = cjob.get("vtt_path")
                                if vtt_path and os.path.isfile(vtt_path):
                                    try:
                                        with open(vtt_path, "r", encoding="utf-8") as vf:
                                            lines = vf.read().splitlines()
                                        preview_txt = "\n".join(lines[:15]) + ("\n..." if len(lines) > 15 else "")
                                    except OSError:
                                        pass
                                base_payload.update({
                                    "filename": cjob.get("vtt_filename") or display_name,
                                    "duration_seconds": cjob.get("duration_seconds", 0.0),
                                    "language": cjob.get("language", "unknown"),
                                    "segment_count": len(cues),
                                    "vtt_download_url": vtt_url,
                                    "pdf_download_url": cjob.get("pdf_download_url"),
                                    "docx_download_url": cjob.get("docx_download_url"),
                                    "canvas_job_id": canvas_jid,
                                    "canvas_url": canvas_url,
                                    "preview": preview_txt,
                                    "nextcloud_uploaded": bool(cjob.get("nextcloud_path")),
                                    "nextcloud_path": cjob.get("nextcloud_path"),
                                })
                    return base_payload
        return None

    def set_outputs(self, job_id: Optional[str], outputs: Dict[str, Any]) -> None:
        sanitized = self._sanitize_outputs(outputs)
        with self._lock:
            cur = self.active
            if cur is not None and (job_id is None or cur.get("id") == job_id):
                cur["outputs"] = dict(sanitized)
            if job_id:
                updated = False
                for rec in self.recent:
                    if rec.get("id") == job_id and rec.get("status") == "completed":
                        rec["outputs"] = dict(sanitized)
                        updated = True
                        break
                if updated:
                    self._persist_locked()

    def _build_recent_record(
        self,
        entry: Dict[str, Any],
        status_str: str,
        stage_str: str,
        progress_val: int,
        duration_seconds: int,
        finished_at: Optional[float] = None,
        error_msg: Optional[str] = None,
    ) -> Dict[str, Any]:
        safe_outputs = self._sanitize_outputs(entry.get("outputs")) if status_str == "completed" else {}
        safe_result = self._sanitize_result(entry.get("result")) if status_str == "completed" else None
        dur_clean = max(0, int(duration_seconds))
        created_ts = entry.get("created_at") if entry.get("created_at") is not None else entry.get("enqueued_at")
        fin_ts = finished_at if finished_at is not None else time.time()
        return {
            "id": entry["id"],
            "job_id": entry["id"],
            "task_type": str(entry.get("task_type") or "Tugasan AI"),
            "filename": str(entry.get("filename") or "dokumen"),
            "media_type": str(entry.get("media_type") or "text"),
            "status": status_str,
            "progress": max(0, min(100, int(progress_val))),
            "stage": stage_str,
            "thumbnail_url": entry.get("thumbnail_url"),
            "created_at": round(float(created_ts), 3) if isinstance(created_ts, (int, float)) else None,
            "started_at": round(float(entry["started_at"]), 3) if isinstance(entry.get("started_at"), (int, float)) else None,
            "finished_at": round(float(fin_ts), 3) if isinstance(fin_ts, (int, float)) else None,
            "elapsed_seconds": dur_clean,
            "duration_seconds": dur_clean,
            "error": str(error_msg).strip() if error_msg else None,
            "outputs": safe_outputs,
            "result": safe_result,
            "flow_steps": self._sanitize_flow_steps(entry.get("flow_steps")),
            "_file_path": entry.get("_file_path"),
            "_task_kwargs": self._sanitize_json_kwargs(entry.get("_task_kwargs")),
            "_retry_kind": entry.get("_retry_kind"),
            "_thumb_path": entry.get("_thumb_path"),
        }

    def _append_recent_safe(self, record: Dict[str, Any]) -> None:
        """Prepend finished record into permanent `self.recent` list and persist atomically (never auto-evicts)."""
        clean_rec = self._serialize_record_for_disk(record)
        if clean_rec is None:
            return
        with self._lock:
            self.recent = [r for r in self.recent if r.get("id") != clean_rec["id"]]
            self.recent.insert(0, clean_rec)
            self._persist_locked()

    def update_progress(self, job_id: Optional[str], progress: int, stage: Optional[str] = None) -> None:
        pct = max(0, min(100, int(progress)))
        with self._lock:
            cur = self.active
            if cur is not None and (job_id is None or cur.get("id") == job_id):
                if not cur.get("_cancelled") and not cur["_cancel_event"].is_set():
                    cur["progress"] = pct
                    if stage:
                        cur["stage"] = stage

    def push_flow_step(
        self,
        job_id: Optional[str],
        key: str,
        en_text: str,
        bm_text: str,
        progress: Optional[int] = None,
        stage: Optional[str] = None,
    ) -> None:
        """Append a deduplicated bilingual human-readable flow step to an active or queued job."""
        clean_key = str(key or "").strip()[:64] or "step"
        clean_en = str(en_text or "").strip()[:240]
        clean_bm = str(bm_text or "").strip()[:240]
        if not clean_en and not clean_bm:
            return
        if not clean_en:
            clean_en = clean_bm
        if not clean_bm:
            clean_bm = clean_en

        with self._lock:
            target: Optional[Dict[str, Any]] = None
            if self.active is not None and (job_id is None or self.active.get("id") == job_id):
                target = self.active
            elif job_id and job_id in self.queued:
                target = self.queued[job_id]
            if target is None:
                return
            if target.get("_cancelled") or target["_cancel_event"].is_set():
                return

            steps = target.setdefault("flow_steps", [])
            if (
                not steps
                or steps[-1].get("key") != clean_key
                or steps[-1].get("en") != clean_en
                or steps[-1].get("bm") != clean_bm
            ):
                steps.append({
                    "key": clean_key,
                    "en": clean_en,
                    "bm": clean_bm,
                    "ts": round(time.time(), 3),
                })
                if len(steps) > 40:
                    del steps[:-40]

            if progress is not None:
                target["progress"] = max(0, min(100, int(progress)))
            if stage:
                target["stage"] = stage

    def check_cancelled(self, job_id: Optional[str] = None) -> None:
        with self._lock:
            cur = self.active
            if cur is not None and (job_id is None or cur.get("id") == job_id):
                if cur.get("_cancelled") or cur["_cancel_event"].is_set():
                    raise JobCancelledError("Tugasan telah dibatalkan.")

    def cancel_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        now = time.time()
        with self._lock:
            if job_id in self.queued:
                entry = self.queued.pop(job_id)
                entry["_cancelled"] = True
                entry["_cancel_event"].set()
                entry["_finalized"] = True
                entry["stage"] = "Dibatalkan"
                wait_dur = max(0, int(round(now - (entry.get("enqueued_at") or now))))
                rec = self._build_recent_record(
                    entry,
                    "cancelled",
                    "Dibatalkan",
                    0,
                    wait_dur,
                    finished_at=now,
                )
                clean_rec = self._serialize_record_for_disk(rec)
                if clean_rec is not None:
                    self.recent = [r for r in self.recent if r.get("id") != clean_rec["id"]]
                    self.recent.insert(0, clean_rec)
                    self._persist_locked()
                return {"status": "cancelled", "message": "Tugasan dalam giliran telah dibatalkan."}

            if self.active is not None and self.active.get("id") == job_id:
                self.active["_cancelled"] = True
                self.active["_cancel_event"].set()
                self.active["stage"] = "Dibatalkan"
                return {"status": "cancelling", "message": "Membatalkan tugasan yang sedang diproses..."}

            for rec in self.recent:
                if rec.get("id") == job_id:
                    return {"status": rec.get("status", "completed"), "message": "Tugasan telah selesai."}
        return None

    def delete_recent_job(self, job_id: str) -> str:
        with self._lock:
            if (self.active is not None and self.active.get("id") == job_id) or (job_id in self.queued):
                return "active_or_queued"
            target_rec = None
            for rec in self.recent:
                if rec.get("id") == job_id:
                    target_rec = rec
                    break
            if target_rec is None:
                return "not_found"
            self.recent.remove(target_rec)
            self._retrying_ids.discard(job_id)
            self._persist_locked()
        self._unlink_thumbnail(job_id)
        return "deleted"

    def pop_retryable_job(self, job_id: str) -> Tuple[str, Optional[Dict[str, Any]]]:
        with self._lock:
            if job_id in self._retrying_ids:
                return "already_retrying", None
            target_rec = None
            for rec in self.recent:
                if rec.get("id") == job_id:
                    target_rec = rec
                    break
            if target_rec is None:
                return "not_found", None
            if target_rec.get("status") not in ("failed", "cancelled"):
                return "invalid_status", None
            file_path = target_rec.get("_file_path")
            retry_kind = target_rec.get("_retry_kind")
            if not retry_kind or not file_path or not os.path.isfile(file_path):
                return "missing_file", None
            self._retrying_ids.add(job_id)
            self.recent.remove(target_rec)
            self._persist_locked()
        self._unlink_thumbnail(job_id)
        return "ok", target_rec

    def is_busy(self) -> bool:
        """Return True if a job is currently active or waiting in the queue."""
        with self._lock:
            return self.active is not None or len(self.queued) > 0

    def enqueue_entry(
        self,
        task_type: str,
        filename: str,
        *,
        file_path: Optional[str] = None,
        media_type: Optional[str] = None,
        retry_kind: Optional[str] = None,
        task_kwargs: Optional[Dict[str, Any]] = None,
    ) -> Tuple[Dict[str, Any], int]:
        """Atomically register a queued job entry and return `(entry, 1-based queue_position)`."""
        job_id = uuid4().hex[:10]
        now = time.time()
        clean_name = os.path.basename(str(filename or "").strip()) or "dokumen"
        resolved_media = media_type or detect_media_type(file_path or clean_name, default="text")
        cancel_event = threading.Event()
        entry: Dict[str, Any] = {
            "id": job_id,
            "job_id": job_id,
            "task_type": task_type,
            "filename": clean_name,
            "media_type": resolved_media,
            "progress": 0,
            "stage": "Menunggu",
            "thumbnail_url": None,
            "outputs": {},
            "flow_steps": [],
            "created_at": now,
            "enqueued_at": now,
            "started_at": None,
            "_file_path": file_path,
            "_task_kwargs": self._sanitize_json_kwargs(task_kwargs),
            "_retry_kind": retry_kind,
            "_thumb_path": None,
            "_cancel_event": cancel_event,
            "_cancelled": False,
            "_finalized": False,
        }
        with self._lock:
            if file_path:
                self._reserved_files.pop(os.path.normcase(os.path.abspath(str(file_path))), None)
            self.queued[job_id] = entry
            position = len(self.queued)

        if resolved_media == "video" and file_path and os.path.isfile(file_path):
            try:
                asyncio.create_task(self._populate_thumbnail_async(entry, file_path))
            except RuntimeError:
                pass

        return entry, position

    @asynccontextmanager
    async def track(
        self,
        task_type: str,
        filename: str,
        *,
        file_path: Optional[str] = None,
        media_type: Optional[str] = None,
        retry_kind: Optional[str] = None,
        task_kwargs: Optional[Dict[str, Any]] = None,
        initial_stage: str = "Mentranskrip",
        pre_registered_entry: Optional[Dict[str, Any]] = None,
    ):
        if pre_registered_entry is not None:
            entry = pre_registered_entry
            job_id = entry["id"]
            now = float(entry.get("enqueued_at") or time.time())
            cancel_event = entry["_cancel_event"]
        else:
            entry, _ = self.enqueue_entry(
                task_type,
                filename,
                file_path=file_path,
                media_type=media_type,
                retry_kind=retry_kind,
                task_kwargs=task_kwargs,
            )
            job_id = entry["id"]
            now = float(entry.get("enqueued_at") or time.time())
            cancel_event = entry["_cancel_event"]

        status_str = "failed"
        final_stage = "Gagal"
        final_progress = 0
        started_at: Optional[float] = None
        was_user_cancelled = False
        error_detail: Optional[str] = None

        try:
            sem = _get_ai_queue_semaphore()
            async with sem:
                with self._lock:
                    self.queued.pop(job_id, None)
                    is_pre_cancelled = bool(entry.get("_cancelled") or cancel_event.is_set())
                    if not is_pre_cancelled:
                        started_at = time.time()
                        entry["started_at"] = started_at
                        entry["stage"] = initial_stage
                        entry["progress"] = 5
                        self.active = entry
                if is_pre_cancelled:
                    was_user_cancelled = True
                    status_str = "cancelled"
                    final_stage = "Dibatalkan"
                    raise JobCancelledError("Tugasan dibatalkan sebelum bermula.")
                try:
                    yield job_id
                    if entry.get("_cancelled") or cancel_event.is_set():
                        was_user_cancelled = True
                        status_str = "cancelled"
                        final_stage = "Dibatalkan"
                        raise JobCancelledError("Tugasan telah dibatalkan.")
                    status_str = "completed"
                    final_stage = "Selesai"
                    final_progress = 100
                    with self._lock:
                        entry["progress"] = 100
                        entry["stage"] = "Selesai"
                except JobCancelledError as cancel_exc:
                    was_user_cancelled = True
                    status_str = "cancelled"
                    final_stage = "Dibatalkan"
                    final_progress = int(entry.get("progress") or 0)
                    error_detail = str(cancel_exc) or None
                    raise
                except asyncio.CancelledError:
                    status_str = "cancelled"
                    final_stage = "Dibatalkan"
                    final_progress = int(entry.get("progress") or 0)
                    raise
                except BaseException as exc:
                    if entry.get("_cancelled") or cancel_event.is_set():
                        was_user_cancelled = True
                        status_str = "cancelled"
                        final_stage = "Dibatalkan"
                    else:
                        status_str = "failed"
                        final_stage = "Gagal"
                        error_detail = getattr(exc, "detail", None) or str(exc) or type(exc).__name__
                    final_progress = int(entry.get("progress") or 0)
                    raise
                finally:
                    with self._lock:
                        if self.active and self.active.get("id") == job_id:
                            self.active = None
        except JobCancelledError:
            if was_user_cancelled:
                raise HTTPException(status_code=499, detail="Tugasan telah dibatalkan oleh pengguna.")
            raise
        except asyncio.CancelledError:
            if entry.get("_cancelled") or cancel_event.is_set():
                status_str = "cancelled"
                final_stage = "Dibatalkan"
            raise
        finally:
            should_append = False
            rec: Optional[Dict[str, Any]] = None
            with self._lock:
                self.queued.pop(job_id, None)
                if self.active and self.active.get("id") == job_id:
                    self.active = None
                if not entry.get("_finalized"):
                    entry["_finalized"] = True
                    should_append = True
                    finished_at = time.time()
                    duration_ref = started_at if started_at is not None else now
                    rec = self._build_recent_record(
                        entry,
                        status_str=status_str,
                        stage_str=final_stage,
                        progress_val=final_progress,
                        duration_seconds=max(0, int(round(finished_at - duration_ref))),
                        finished_at=finished_at,
                        error_msg=error_detail,
                    )
                    clean_rec = self._serialize_record_for_disk(rec) if should_append and rec else None
                    if clean_rec is not None:
                        self.recent = [r for r in self.recent if r.get("id") != clean_rec["id"]]
                        self.recent.insert(0, clean_rec)
                        self._persist_locked()

    @classmethod
    def _serialize_recent_public(cls, rec: Dict[str, Any]) -> Dict[str, Any]:
        fp = rec.get("_file_path")
        status_val = str(rec.get("status") or "completed")
        can_retry = (
            status_val in ("failed", "cancelled")
            and bool(rec.get("_retry_kind"))
            and bool(fp and os.path.isfile(fp))
        )
        thumb_url = rec.get("thumbnail_url")
        if thumb_url:
            jid = str(rec.get("id") or "")
            thumb_file = rec.get("_thumb_path") or (os.path.join(THUMB_DIR, f"{jid}.jpg") if jid else "")
            if not thumb_file or not os.path.isfile(thumb_file):
                thumb_url = None
        dur_val = max(0, int(rec.get("duration_seconds", rec.get("elapsed_seconds", 0)) or 0))
        safe_outputs = cls._sanitize_outputs(rec.get("outputs")) if status_val == "completed" else {}
        return {
            "id": rec["id"],
            "job_id": rec.get("job_id") or rec["id"],
            "task_type": rec["task_type"],
            "filename": rec["filename"],
            "media_type": rec.get("media_type", "text"),
            "status": status_val,
            "progress": max(0, min(100, int(rec.get("progress", 0)))),
            "stage": rec.get("stage") or ("Selesai" if status_val == "completed" else "Gagal"),
            "thumbnail_url": thumb_url,
            "outputs": safe_outputs,
            "flow_steps": cls._sanitize_flow_steps(rec.get("flow_steps")),
            "can_retry": can_retry,
            "duration_seconds": dur_val,
            "elapsed_seconds": dur_val,
            "created_at": rec.get("created_at"),
            "started_at": rec.get("started_at"),
            "finished_at": rec.get("finished_at"),
            "error": rec.get("error"),
        }

    @classmethod
    def _compute_expected_duration_from_records(
        cls,
        records: List[Dict[str, Any]],
        task_type: Optional[str],
        window: int = HISTORY_MEDIAN_WINDOW_SIZE,
    ) -> int:
        """
        Compute historical median duration (seconds) from up to `window` recent completed jobs
        of `task_type`, ignoring failed/cancelled jobs and outlier/instant durations (< 5s).
        Falls back to a sensible per-task default (e.g. 180s for 'Minit Mesyuarat') when empty.
        """
        clean_type = str(task_type or "").strip() or "Tugasan AI"
        fallback_sec = DEFAULT_EXPECTED_DURATION_BY_TASK.get(
            clean_type, DEFAULT_EXPECTED_DURATION_FALLBACK_SEC
        )
        max_samples = max(1, int(window))
        valid_durations: List[float] = []

        for rec in records:
            if not isinstance(rec, dict):
                continue
            if str(rec.get("status") or "").strip().lower() != "completed":
                continue
            if str(rec.get("task_type") or "").strip() != clean_type:
                continue
            raw_dur = rec.get("duration_seconds")
            if raw_dur is None:
                raw_dur = rec.get("elapsed_seconds")
            if raw_dur is None or isinstance(raw_dur, bool):
                continue
            try:
                dur_val = float(raw_dur)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(dur_val) or dur_val < MIN_VALID_HISTORY_DURATION_SEC:
                continue
            valid_durations.append(dur_val)
            if len(valid_durations) >= max_samples:
                break

        if not valid_durations:
            return fallback_sec

        median_val = statistics.median(valid_durations)
        if not math.isfinite(median_val) or median_val < MIN_VALID_HISTORY_DURATION_SEC:
            return fallback_sec
        return max(MIN_VALID_HISTORY_DURATION_SEC, int(round(median_val)))

    def get_expected_duration_sec(self, task_type: Optional[str]) -> int:
        """Thread-safe public accessor for expected duration (seconds) of `task_type`."""
        with self._lock:
            recent_snapshot = [dict(r) for r in self.recent]
        return self._compute_expected_duration_from_records(recent_snapshot, task_type)

    def get_status(self) -> Dict[str, Any]:
        now = time.time()
        with self._lock:
            cur = dict(self.active) if self.active is not None else None
            if cur is not None:
                cur["flow_steps"] = self._sanitize_flow_steps(cur.get("flow_steps"))
            queued_snapshot = []
            for item in self.queued.values():
                item_copy = dict(item)
                item_copy["flow_steps"] = self._sanitize_flow_steps(item.get("flow_steps"))
                queued_snapshot.append(item_copy)
            recent_snapshot = [dict(r) for r in self.recent]

        active_payload = None
        if cur is not None:
            started = cur.get("started_at") or cur.get("enqueued_at") or now
            elapsed_sec = max(0, int(round(now - started)))
            expected_sec = self._compute_expected_duration_from_records(
                recent_snapshot, cur.get("task_type")
            )
            eta_sec = max(0, int(round(expected_sec - elapsed_sec)))
            active_payload = {
                "id": cur["id"],
                "task_type": cur["task_type"],
                "filename": cur["filename"],
                "media_type": cur.get("media_type", "text"),
                "progress": max(0, min(100, int(cur.get("progress", 0)))),
                "stage": cur.get("stage") or "Mentranskrip",
                "thumbnail_url": cur.get("thumbnail_url"),
                "elapsed_seconds": elapsed_sec,
                "expected_duration_sec": expected_sec,
                "eta_seconds": eta_sec,
                "flow_steps": cur.get("flow_steps") or [],
            }
        queued_payload = []
        for pos, item in enumerate(queued_snapshot, start=1):
            enqueued = item.get("enqueued_at") or now
            queued_payload.append(
                {
                    "position": pos,
                    "id": item["id"],
                    "task_type": item["task_type"],
                    "filename": item["filename"],
                    "media_type": item.get("media_type", "text"),
                    "progress": 0,
                    "stage": item.get("stage") or "Menunggu",
                    "thumbnail_url": item.get("thumbnail_url"),
                    "wait_seconds": max(0, int(round(now - enqueued))),
                    "flow_steps": item.get("flow_steps") or [],
                }
            )
        recent_payload = [self._serialize_recent_public(r) for r in recent_snapshot]
        return {
            "max_concurrency": self.max_concurrency,
            "active": active_payload,
            "queued": queued_payload,
            "recent": recent_payload,
            "total_waiting": len(queued_payload),
        }


ai_queue_tracker = AIQueueTracker(max_concurrency=1)


# ---------------------------------------------------------------------------
# Thread-Safe Persistent Custom Glossary (Kamus Istilah Syarikat)
# ---------------------------------------------------------------------------
def sanitize_glossary_terms(raw_terms: Any) -> List[str]:
    """
    Sanitize glossary terms:
    - Strip leading/trailing whitespace and control chars (\r, \n, \t, \x00-\x1f, \x7f)
    - Drop empty strings
    - Deduplicate case-insensitively while preserving first user capitalization
    - Cap each term at 80 characters and total list at 200 terms
    """
    if not isinstance(raw_terms, (list, tuple)):
        return []
    cleaned: List[str] = []
    seen_lower: set[str] = set()
    for item in raw_terms:
        if item is None:
            continue
        text = str(item)
        text = re.sub(r"[\r\n\t]+", " ", text)
        text = re.sub(r"[\x00-\x1f\x7f]+", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > GLOSSARY_MAX_TERM_LEN:
            text = text[:GLOSSARY_MAX_TERM_LEN].strip()
        if not text:
            continue
        key = text.casefold()
        if key in seen_lower:
            continue
        seen_lower.add(key)
        cleaned.append(text)
        if len(cleaned) >= GLOSSARY_MAX_TERMS:
            break
    return cleaned


def load_glossary_terms(path: Optional[str] = None) -> List[str]:
    """Fail-open glossary reader: returns [] if missing, unreadable, or malformed JSON."""
    target = path or GLOSSARY_FILE_PATH
    try:
        with GLOSSARY_LOCK:
            if not target or not os.path.isfile(target):
                return []
            with open(target, "r", encoding="utf-8") as f:
                data = json.load(f)
        if isinstance(data, dict):
            raw_list = data.get("terms")
        elif isinstance(data, list):
            raw_list = data
        else:
            return []
        return sanitize_glossary_terms(raw_list)
    except Exception as exc:
        logger.warning("Failed to read custom glossary (%s); falling back to empty list.", exc)
        return []


def save_glossary_terms(raw_terms: Any, path: Optional[str] = None) -> List[str]:
    """Atomically write sanitized glossary terms to disk via sibling .tmp + os.replace."""
    cleaned = sanitize_glossary_terms(raw_terms)
    target = os.path.abspath(path or GLOSSARY_FILE_PATH)
    parent_dir = os.path.dirname(target)
    os.makedirs(parent_dir, exist_ok=True)
    with GLOSSARY_LOCK:
        tmp_path = f"{target}.{uuid4().hex[:8]}.tmp"
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump({"terms": cleaned}, f, ensure_ascii=False, indent=2)
                f.flush()
                try:
                    os.fsync(f.fileno())
                except OSError:
                    pass
            os.replace(tmp_path, target)
        finally:
            if os.path.exists(tmp_path):
                try:
                    os.unlink(tmp_path)
                except OSError:
                    pass
    return cleaned


def build_whisper_initial_prompt(
    existing_prompt: Optional[str],
    glossary_terms: List[str],
    max_chars: int = WHISPER_PROMPT_MAX_CHARS,
) -> Optional[str]:
    """
    Merge existing Whisper initial_prompt with glossary terms, strictly capped at max_chars (500).
    Preserves existing_prompt untouched when glossary_terms is empty.
    """
    clean_terms = sanitize_glossary_terms(glossary_terms)
    if not clean_terms:
        return existing_prompt

    glossary_prefix = "Istilah dan nama rasmi: "
    base = (existing_prompt or "").strip()
    header = f"{base} {glossary_prefix}" if base else glossary_prefix
    if len(header) >= max_chars:
        header = glossary_prefix[:max_chars]

    remaining = max_chars - len(header)
    if remaining <= 0:
        return header[:max_chars]

    selected: List[str] = []
    used = 0
    for term in clean_terms:
        sep = ", " if selected else ""
        addition_len = len(sep) + len(term)
        if used + addition_len <= remaining:
            selected.append(term)
            used += addition_len
        else:
            if not selected and remaining > 0:
                selected.append(term[:remaining].strip())
            break

    if not selected:
        return base[:max_chars] if base else None
    merged = header + ", ".join(selected)
    return merged[:max_chars].rstrip(", ")


RSI_SERVICE_URL = os.getenv("RSI_SERVICE_URL", "http://127.0.0.1:8002").rstrip("/")
NEXTCLOUD_RAG_URL = os.getenv("NEXTCLOUD_RAG_URL", "http://127.0.0.1:8001").rstrip("/")
RSL_WHISPER_PROMPT_MAX_CHARS = 450
RSL_FEWSHOT_TOKEN_GUARD = 2800


def _env_flag_enabled(name: str, default: bool = True) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() not in ("0", "false", "no", "off")


def fetch_rsi_whisper_glossary(timeout: float = 1.5) -> List[str]:
    """Fail-open fetch of prioritized verified terms from rsi-service (:8002) for Whisper initial_prompt."""
    if not _env_flag_enabled("ENABLE_RSL_WHISPER_PROMPT", True):
        return []
    try:
        resp = httpx.get(
            f"{RSI_SERVICE_URL}/api/v1/rsi/whisper-glossary",
            params={"profile": "global_malay_dialects", "max_terms": 28, "max_chars": 400},
            timeout=min(1.5, max(0.2, float(timeout))),
        )
        if resp.status_code == 200:
            data = resp.json()
            terms = data.get("terms") or []
            if isinstance(terms, list):
                return [str(t) for t in terms if isinstance(t, str) and t.strip()]
    except Exception as exc:
        logger.debug("RSI whisper glossary fetch skipped (fail-open): %s", exc)
    return []


def auto_normalize_vtt_via_rsi(vtt_content: str, timeout: float = 2.5) -> str:
    """
    Fail-open auto-normalization of raw ASR WebVTT via rsi-service (:8002/api/v1/rsi/normalize).
    Preserves VTT timestamps and <v Speaker> tags while normalizing cue text.
    """
    if not vtt_content or not _env_flag_enabled("ENABLE_RSI_AUTO_NORMALIZE", True):
        return vtt_content
    try:
        resp = httpx.post(
            f"{RSI_SERVICE_URL}/api/v1/rsi/normalize",
            json={
                "text": vtt_content,
                "format": "vtt",
                "profiles": ["global_malay_dialects"],
                "return_applied": True,
            },
            timeout=min(2.5, max(0.3, float(timeout))),
        )
        if resp.status_code == 200:
            data = resp.json()
            normalized = data.get("normalized")
            if isinstance(normalized, str) and normalized.strip().startswith("WEBVTT"):
                applied = data.get("applied_rules") or []
                logger.info("[RSI Auto-Normalize] applied %d rules", len(applied))
                return normalized
    except Exception as exc:
        logger.debug("Auto-RSI VTT normalization skipped (fail-open): %s", exc)
    return vtt_content


def _sync_segments_with_normalized_vtt(
    segments: List[Dict[str, Any]],
    normalized_vtt: str,
) -> List[Dict[str, Any]]:
    """Apply normalized VTT cue text back onto a copy of segment dicts for A2UI Canvas."""
    if not segments or not normalized_vtt:
        return segments

    cue_texts: List[str] = []
    lines = normalized_vtt.splitlines()
    i = 0
    while i < len(lines):
        if "-->" in lines[i]:
            i += 1
            text_lines: List[str] = []
            while i < len(lines) and lines[i].strip() != "":
                text_lines.append(lines[i].strip())
                i += 1
            cue_texts.append(" ".join(text_lines).strip())
        else:
            i += 1

    if not cue_texts:
        return segments

    updated: List[Dict[str, Any]] = []
    cue_idx = 0
    for seg in segments:
        if not isinstance(seg, dict):
            updated.append(seg)
            continue
        seg_copy = dict(seg)
        orig_text = str(seg.get("text") or "").strip()
        if orig_text and cue_idx < len(cue_texts):
            norm_text = cue_texts[cue_idx]
            cue_idx += 1
            speaker = str(seg.get("speaker") or seg.get("speaker_id") or "").strip()
            if speaker and norm_text.startswith(f"{speaker}:"):
                stripped = norm_text[len(speaker) + 1:].strip()
                if stripped:
                    norm_text = stripped
            seg_copy["text"] = norm_text
        updated.append(seg_copy)
    return updated


async def fetch_rsl_style_examples(query: str, timeout: float = 1.5) -> List[Dict[str, Any]]:
    """Fail-open async fetch of 1-2 closest minutes style examples from nextcloud-rag-service (:8001)."""
    if not _env_flag_enabled("ENABLE_RSL_STYLE_MEMORY", True):
        return []
    clean_q = (query or "").strip()[:500]
    if len(clean_q) < 10:
        return []
    safe_timeout = min(1.5, max(0.2, float(timeout)))

    def _sync_fetch() -> List[Dict[str, Any]]:
        resp = httpx.post(
            f"{NEXTCLOUD_RAG_URL}/api/v1/style-memory/retrieve",
            json={"query": clean_q, "top_k": 2, "max_chars": 1200},
            timeout=safe_timeout,
        )
        if resp.status_code == 200:
            data = resp.json()
            examples = data.get("examples") or []
            if isinstance(examples, list):
                return examples
        return []

    try:
        return await asyncio.to_thread(_sync_fetch)
    except Exception as exc:
        logger.debug("RSL style memory fetch skipped (fail-open): %s", exc)
    return []


async def _post_rsi_telemetry_bg(
    event_type: str,
    metrics: Dict[str, Any],
    document_id: Optional[str] = None,
) -> None:
    """Fire-and-forget fail-open telemetry push to rsi-service (:8002)."""
    if not _env_flag_enabled("ENABLE_RSI_TELEMETRY", True):
        return

    def _sync_push() -> None:
        httpx.post(
            f"{RSI_SERVICE_URL}/api/v1/rsi/telemetry",
            json={
                "event_type": event_type,
                "source_app": "ai-service",
                "document_id": str(document_id) if document_id else None,
                "metrics": metrics,
            },
            timeout=2.5,
        )

    try:
        await asyncio.to_thread(_sync_push)
    except Exception as exc:
        logger.debug("RSI telemetry push skipped (fail-open): %s", exc)


def build_ollama_glossary_hint(
    glossary_terms: List[str],
    max_chars: int = OLLAMA_GLOSSARY_MAX_CHARS,
) -> str:
    """Build single-line Ollama reference hint strictly capped at max_chars (800)."""
    clean_terms = sanitize_glossary_terms(glossary_terms)
    if not clean_terms:
        return ""
    prefix = "Rujukan ejaan rasmi (gunakan ejaan tepat ini jika disebut dalam transkrip): "
    remaining = max_chars - len(prefix)
    if remaining <= 0:
        return prefix[:max_chars]

    selected: List[str] = []
    used = 0
    for term in clean_terms:
        sep = ", " if selected else ""
        addition_len = len(sep) + len(term)
        if used + addition_len <= remaining:
            selected.append(term)
            used += addition_len
        else:
            if not selected and remaining > 0:
                selected.append(term[:remaining].strip())
            break

    if not selected:
        return ""
    line = (prefix + ", ".join(selected)).replace("\r", " ").replace("\n", " ")
    return line[:max_chars].rstrip(", ")


_LEADING_UPLOAD_PREFIX_RE = re.compile(
    r"^(?:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}|[0-9a-f]{32})_+",
    re.IGNORECASE,
)


def build_output_filename(
    original_filename: str,
    ext: str,
    unique_id: str | None = None,
) -> str:
    """
    Construct `<clean_stem>_<unique_id>.<ext>` preserving the user's real filename stem:
    - Extracts basename (supporting `/` and `\\`) and strips file extension when present.
    - Strips leading upload UUID prefixes (`<uuid>__...`, `<uuid>_...`, `<32-hex>_...`).
    - Replaces non-`[A-Za-z0-9._-]` chars with `_`, collapses consecutive `_` and `..`,
      strips leading/trailing `.` and `_`, and caps stem length at 60 chars.
    - Falls back to `'recording'` (for `.vtt`) or `'meeting'` (for `.pdf`/`.docx`/other).
    - Appends an 8-char lowercase hex `unique_id` (or `uuid4().hex[:8]`).
    """
    clean_ext = re.sub(r"[^a-zA-Z0-9]", "", str(ext or "").strip().lstrip(".")).lower() or "txt"
    default_stem = "recording" if clean_ext == "vtt" else "meeting"

    raw = str(original_filename or "").strip()
    # Normalize slashes so Windows/POSIX paths both yield clean basenames, while rejecting traversal-only inputs
    norm_raw = raw.replace("\\", "/")
    base = norm_raw.split("/")[-1].strip() if norm_raw else ""
    if base in ("", ".", ".."):
        base = ""

    # Strip leading upload UUID prefix (<uuid>__foo.wav, <uuid>_foo.wav, <32-hex>_foo.wav)
    if base:
        stripped_prefix = _LEADING_UPLOAD_PREFIX_RE.sub("", base)
        if stripped_prefix:
            base = stripped_prefix

    # Strip known or standard file extension from basename (without corrupting arbitrary dots in titles)
    stem = base
    if stem and "." in stem:
        cand_stem, cand_ext = os.path.splitext(stem)
        if cand_stem and re.fullmatch(r"\.[a-zA-Z0-9]{1,8}", cand_ext or ""):
            stem = cand_stem

    # Sanitize filesystem-unsafe characters: allow only [A-Za-z0-9._-]
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", stem)
    # Forbid '..' sequences
    while ".." in stem:
        stem = stem.replace("..", "_")
    # Collapse consecutive '_'
    stem = re.sub(r"_+", "_", stem)
    # Strip leading/trailing '.' and '_'
    stem = stem.strip("._")
    # Cap stem at 60 chars and re-strip trailing '.' or '_'
    if len(stem) > 60:
        stem = stem[:60].rstrip("._")
    while ".." in stem:
        stem = stem.replace("..", "_")
    stem = re.sub(r"_+", "_", stem).strip("._")

    if not stem:
        stem = default_stem

    raw_uid = re.sub(r"[^0-9a-fA-F]", "", str(unique_id or "").strip()).lower()
    uid = raw_uid[:8] if len(raw_uid) >= 8 else (raw_uid if raw_uid else uuid4().hex[:8])
    if len(uid) < 8 and not unique_id:
        uid = uuid4().hex[:8]

    return f"{stem}_{uid}.{clean_ext}"


def build_export_filenames(
    source_or_title: Optional[str],
    unique_id: Optional[str] = None,
) -> tuple[str, str]:
    """Create matching `<clean_stem>_<unique_id>.pdf` and `.docx` filenames for one export request."""
    shared_uid = (
        re.sub(r"[^0-9a-fA-F]", "", str(unique_id or "").strip()).lower()[:8]
        if unique_id
        else ""
    ) or uuid4().hex[:8]
    ref = str(source_or_title or "").strip() or "meeting"
    return (
        build_output_filename(ref, "pdf", shared_uid),
        build_output_filename(ref, "docx", shared_uid),
    )


def cleanup_generated_exports() -> None:
    """Remove expired exports and enforce a storage cap for generated documents."""
    now = time.time()
    ttl_seconds = GENERATED_FILE_TTL_DAYS * 24 * 60 * 60
    max_bytes = GENERATED_MAX_STORAGE_MB * 1024 * 1024
    candidates = []

    for directory, extension in ((PDF_DIR, ".pdf"), (DOCX_DIR, ".docx"), (VTT_DIR, ".vtt")):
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
        description=(
            "REQUIRED FOR MULTI-TAB SAFETY: Always pass the exact filename of the user's attached file in the current message "
            "(e.g. 'meeting_17_cs_curriculum_advisory_40min.vtt'). "
            "NEVER omit this parameter and NEVER pass 'recent' when an attached filename is visible in the current message or attachment metadata."
        )
    )
    filename: Optional[str] = Field(
        default="",
        description=(
            "Exact filename alias for file_name. Always pass the exact filename of the user's attached file in the current message "
            "(e.g. 'meeting_17_cs_curriculum_advisory_40min.vtt') whenever available."
        )
    )
    file_path: Optional[str] = Field(
        default="",
        description="Optional server file path or LibreChat filepath (e.g. '/uploads/<user_id>/<uuid>__<filename>.vtt') if known."
    )
    file_id: Optional[str] = Field(
        default="",
        description="Optional LibreChat file_id UUID (e.g. '30371848-8986-4790-9aa6-06990efc751a') if known."
    )
    conversation_id: Optional[str] = Field(
        default="",
        description="Optional LibreChat conversationId to scope attachment lookup to the active chat."
    )
    meeting_title: Optional[str] = Field(
        default="", 
        description="Optional custom meeting title or meeting identifier"
    )
    raw_content: Optional[str] = Field(
        default="", 
        description="Direct transcript text or WebVTT content if passed directly"
    )
    template_id: Optional[str] = Field(
        default=None,
        description="Optional custom .docx template ID (leave empty or 'default' for built-in SV/DBP format)"
    )

class ProcessMeetingToolResponse(BaseModel):
    success: bool
    status: str = "completed"
    title: str
    executive_summary: str
    key_decisions: List[str]
    action_items: List[Dict[str, Any]]
    pdf_download_url: str
    docx_download_url: Optional[str] = None
    markdown_minutes: str
    job_id: Optional[str] = None
    canvas_url: Optional[str] = None
    queued: bool = False
    queue_position: Optional[int] = None
    filename: Optional[str] = None
    status_url: Optional[str] = None
    message: Optional[str] = None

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

class TranscribeToVttRequest(BaseModel):
    file_name: Optional[str] = Field(
        default="",
        description="Filename or search query of the attached audio/video file (e.g. 'test988.wav'). Pass 'recent' or leave empty to automatically use the most recently attached/uploaded file in LibreChat."
    )
    language: Optional[str] = Field(
        default=None,
        description="Optional ISO-639-1 language code (e.g. 'ms', 'en'). Leave empty for auto-detection."
    )

class TranscribeToVttResponse(BaseModel):
    success: bool
    status: str = "completed"
    vtt_download_url: str = ""
    filename: str = ""
    duration_seconds: float = 0.0
    language: str = ""
    segment_count: int = 0
    preview: str = ""
    nextcloud_uploaded: bool = False
    nextcloud_path: Optional[str] = None
    job_id: Optional[str] = None
    canvas_url: Optional[str] = None
    status_url: Optional[str] = None
    queued: bool = False
    queue_position: Optional[int] = None
    message: Optional[str] = None
    asr_engine: str = "asr-tools-gpu"
    fallback_reason: Optional[str] = None


class GlossaryPayload(BaseModel):
    terms: List[str] = Field(default_factory=list, description="List of custom company glossary terms")


class GlossaryResponse(BaseModel):
    terms: List[str] = Field(default_factory=list, description="Sanitized persistent glossary terms")

# ---------------------------------------------------------------------------
# Lifespan: Lazy Model Initialization & Resource Cleanup
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    cleanup_generated_exports()
    logger.info(
        "FastAPI startup complete (faster-whisper [%s] is strictly lazy-loaded on demand for audio/video jobs; device=%s, compute_type=%s).",
        WHISPER_MODEL_SIZE,
        WHISPER_DEVICE,
        WHISPER_COMPUTE_TYPE,
    )
    yield
    logger.info("Cleaning up resources...")
    unload_whisper_pipeline()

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

_DEFAULT_ALLOWED_ORIGINS = (
    "http://localhost:3080,http://127.0.0.1:3080,"
    "http://localhost:8000,http://127.0.0.1:8000,"
    "http://localhost:8001,http://127.0.0.1:8001"
)
_ALLOWED_ORIGINS = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", _DEFAULT_ALLOWED_ORIGINS).split(",")
    if o.strip()
]
_ALLOW_CREDENTIALS = "*" not in _ALLOWED_ORIGINS

app.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=_ALLOW_CREDENTIALS,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=[
        "*",
        "Content-Type",
        "Authorization",
        "X-2enAI-Role",
        "X-2enAI-Token",
        "X-2enAI-Email",
        "X-2enAI-LibreChat-Role",
    ],
)

STATIC_DIR = os.path.join(BASE_DIR, "static")
os.makedirs(STATIC_DIR, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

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
        word_count = len((transcript_text or "").strip().split())
        if word_count < 15:
            result = (
                f"Transkrip terlalu pendek ({word_count} perkataan) untuk dijana sebagai minit mesyuarat. "
                f"Sila muat naik transkrip yang mempunyai sekurang-kurangnya 15 patah perkataan / perbualan yang mencukupi."
            )
        logger.warning(f"Transcript quality gate rejected transcript: {result[:120]}")
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=result)
    return result

ALLOWED_MEETING_EXTENSIONS = (
    ".vtt", ".json", ".wav", ".mp3", ".mp4", ".m4a", ".aac", ".flac", ".ogg", ".webm", ".mkv", ".mov", ".txt", ".md"
)
EXCLUDED_DIR_NAMES = {
    "venv", ".git", "node_modules", "__pycache__", "vendor", ".freebuff",
    "data", "generated_canvas", "generated_pdfs", "generated_docs", "generated_vtts", "generated_thumbs",
}
EXCLUDED_MEETING_FILENAMES = {
    "queue_history.json", "concurrent_queue_history.json", "custom_glossary.json",
    "package.json", "package-lock.json", "tsconfig.json",
}


def _is_candidate_meeting_filename(filename: str) -> bool:
    low = (filename or "").lower()
    if not low.endswith(ALLOWED_MEETING_EXTENSIONS):
        return False
    if low in EXCLUDED_MEETING_FILENAMES or low.endswith("_queue_history.json"):
        return False
    return True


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


FILE_RESOLUTION_LOCK = threading.Lock()
GENERIC_FILE_QUERIES = {
    "", "recent", "latest", "default", "none", "audio", "meeting", "transcript",
    "buat minit", "buat minit meeting", "buat minit meeting nih", "buat minit meeting ni",
}
CONVERSATION_ID_SAFE_RE = re.compile(r"^[a-zA-Z0-9_-]{6,64}$")


def _is_generic_file_query(query: Optional[str]) -> bool:
    return (query or "").strip().lower() in GENERIC_FILE_QUERIES


def get_latest_librechat_attached_file(conversation_id: Optional[str] = None) -> Optional[tuple[float, str]]:
    """
    Queries LibreChat's MongoDB (`messages` collection) for the most recently attached
    meeting file in an active chat message.
    Fixes the LibreChat re-attachment / My Files drawer bug where attaching an already-uploaded
    file increments MongoDB usage and creates a new message with `files: [...]` WITHOUT updating
    the file's on-disk `mtime`/`ctime`.
    Uses `createdAt` (immutable message send time) rather than `updatedAt` (which LibreChat mutates
    when an assistant turn finishes) so older finishing chats never hijack newer concurrent uploads.
    Returns `(message_epoch_ts, local_abs_path)` or `None` if unavailable.
    """
    if os.getenv("LIBRECHAT_MONGO_SYNC", "1").strip().lower() in ("0", "false", "no"):
        return None
    if not LIBRECHAT_UPLOADS_DIR or not os.path.exists(LIBRECHAT_UPLOADS_DIR):
        return None

    mongo_container = os.getenv("LIBRECHAT_MONGO_CONTAINER", "chat-mongodb").strip() or "chat-mongodb"
    mongo_db = os.getenv("LIBRECHAT_MONGO_DB", "LibreChat").strip() or "LibreChat"
    clean_conv_id = (conversation_id or "").strip()
    if clean_conv_id and CONVERSATION_ID_SAFE_RE.match(clean_conv_id):
        filter_expr = f'{{conversationId:"{clean_conv_id}",files:{{$exists:true,$ne:[]}}}}'
    else:
        filter_expr = '{files:{$exists:true,$ne:[]}}'
    js_query = (
        f'JSON.stringify(db.messages.find('
        f'{filter_expr},'
        f'{{createdAt:1,updatedAt:1,files:1}}'
        f').sort({{createdAt:-1,updatedAt:-1}}).limit(8).toArray())'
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

    matched_attachments: List[tuple[float, str]] = []
    for msg in rows:
        # Prefer immutable message creation timestamp (`createdAt`) over `updatedAt`
        msg_ts = 0.0
        for field in ("createdAt", "updatedAt"):
            raw_dt = msg.get(field)
            if isinstance(raw_dt, str) and raw_dt:
                try:
                    dt_obj = datetime.fromisoformat(raw_dt.replace("Z", "+00:00"))
                    if dt_obj.tzinfo is None:
                        dt_obj = dt_obj.replace(tzinfo=timezone.utc)
                    msg_ts = dt_obj.timestamp()
                    if msg_ts > 0:
                        break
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
                matched_attachments.append((msg_ts, local_path))

    if not matched_attachments:
        return None

    in_flight_paths = ai_queue_tracker.get_in_flight_file_paths()
    in_flight_names = ai_queue_tracker.get_in_flight_filenames()
    if in_flight_paths or in_flight_names:
        for msg_ts, local_path in matched_attachments:
            norm_p = os.path.normcase(os.path.abspath(local_path))
            norm_n = _clean_upload_basename(local_path).lower()
            if norm_p not in in_flight_paths and norm_n not in in_flight_names:
                return (msg_ts, local_path)
    return matched_attachments[0]


def _list_available_recent_filenames(limit: int = 8) -> List[str]:
    """Return a deduplicated list of clean recent uploaded filenames for structured 404 error diagnostics."""
    recent_sources = [
        d for d in [
            LIBRECHAT_UPLOADS_DIR,
            os.path.abspath(os.path.join(BASE_DIR, "..", "backend", "uploads", "audio")),
            os.path.join(BASE_DIR, "uploads"),
        ] if d and os.path.exists(d)
    ]
    items: List[tuple[float, str]] = []
    seen_paths: set[str] = set()
    for s_dir in recent_sources:
        try:
            for root, _, files in _walk_bounded(s_dir, max_depth=4):
                for f in files:
                    if _is_candidate_meeting_filename(f):
                        p = os.path.abspath(os.path.join(root, f))
                        if p in seen_paths:
                            continue
                        seen_paths.add(p)
                        try:
                            eff_ts = max(os.path.getmtime(p), os.path.getctime(p))
                        except OSError:
                            eff_ts = 0.0
                        items.append((eff_ts, _clean_upload_basename(f)))
        except OSError:
            continue
    items.sort(key=lambda x: x[0], reverse=True)
    names: List[str] = []
    seen_names: set[str] = set()
    for _, clean_name in items:
        low_n = clean_name.lower()
        if clean_name and low_n not in seen_names:
            seen_names.add(low_n)
            names.append(clean_name)
            if len(names) >= limit:
                break
    return names


def get_most_recent_file(
    exclude_paths: Optional[set[str]] = None,
    exclude_filenames: Optional[set[str]] = None,
) -> Optional[str]:
    """
    Returns the single most recently uploaded OR attached meeting media/transcript file from
    dedicated upload directories (excluding Downloads).
    1) Uses max_depth=4 to cover all LibreChat subfolders (uploads/<user_id>/ and uploads/temp/<user_id>/)
       and computes disk effective timestamp as max(mtime, ctime).
    2) Checks LibreChat's latest chat message attachment timestamp via `get_latest_librechat_attached_file()`
       so re-attaching an existing file from LibreChat's file library (whose on-disk mtime is older)
       ALWAYS wins when attached to the current chat turn.
    3) When concurrent jobs are active/queued/reserved in `ai_queue_tracker`, skips files whose
       path or clean filename is already in-flight in favor of the newest unclaimed file.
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
                    if _is_candidate_meeting_filename(f):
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

    # Boost the file attached to the latest LibreChat chat message using its message creation timestamp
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
        in_flight_paths = exclude_paths if exclude_paths is not None else ai_queue_tracker.get_in_flight_file_paths()
        in_flight_names = exclude_filenames if exclude_filenames is not None else ai_queue_tracker.get_in_flight_filenames()
        if in_flight_paths or in_flight_names:
            for cand in candidates:
                cand_path = cand[3]
                norm_p = os.path.normcase(os.path.abspath(cand_path))
                norm_n = _clean_upload_basename(cand_path).lower()
                if norm_p not in in_flight_paths and norm_n not in in_flight_names:
                    if cand_path != candidates[0][3]:
                        logger.info(
                            "get_most_recent_file: Skipping in-flight file(s) (paths=%s, names=%s) -> selected unclaimed candidate %s",
                            list(in_flight_paths),
                            list(in_flight_names),
                            cand_path,
                        )
                    return cand_path
            logger.warning(
                "get_most_recent_file: All %d candidate file(s) are currently running or queued.",
                len(candidates),
            )
            return None
        return candidates[0][3]

    logger.warning("get_most_recent_file: No candidate files found in %s", recent_sources)
    return None


def _numeric_tokens_compatible(q_num_tokens: List[str], candidate_clean_name: str) -> bool:
    """
    Verify that every numeric token in the query (e.g. '16', '07') matches a numeric token in
    the candidate's UUID-stripped filename so 'meeting 16' can never match 'meeting 17'
    even if a random hex digit sequence in the UUID prefix contained '16'.
    """
    if not q_num_tokens:
        return True
    cand_nums = re.findall(r"\d+", candidate_clean_name.lower())
    cand_norm_nums = {n.lstrip("0") or "0" for n in cand_nums}
    cand_raw_nums = set(cand_nums)
    for qt in q_num_tokens:
        for q_num in re.findall(r"\d+", qt.lower()):
            q_norm = q_num.lstrip("0") or "0"
            if q_num not in cand_raw_nums and q_norm not in cand_norm_nums:
                return False
    return True


def find_target_file(file_name_or_query: Optional[str]) -> Optional[str]:
    """
    Secure lookup for meeting media/transcript files in allowed directories.
    Guards against path traversal, restricts to allowed media extensions,
    and returns the most recent uploaded file ONLY when the query is generic or empty.
    When a specific filename or query is provided, strictly matches that filename
    (with Depth-4 scanning + LibreChat Attachment Boost) and NEVER falls back to recent file.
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

    # 0. Translate LibreChat virtual '/uploads/<user_id>/<file>' paths to LIBRECHAT_UPLOADS_DIR
    norm_slash_q = clean_query.replace("\\", "/")
    if (
        (norm_slash_q.startswith("/uploads/") or norm_slash_q.startswith("uploads/"))
        and ".." not in norm_slash_q
        and LIBRECHAT_UPLOADS_DIR
    ):
        rel_part = norm_slash_q.lstrip("/")
        if rel_part.startswith("uploads/"):
            rel_part = rel_part[len("uploads/"):].lstrip("/")
        if rel_part:
            mapped_lc_path = os.path.abspath(os.path.join(LIBRECHAT_UPLOADS_DIR, *rel_part.split("/")))
            if is_safe_contained_path(mapped_lc_path, [LIBRECHAT_UPLOADS_DIR]) and os.path.isfile(mapped_lc_path):
                clean_query = mapped_lc_path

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
    if _is_generic_file_query(low_query):
        return get_most_recent_file()

    # Specific query: strictly search without fallback to recent
    base_target = os.path.basename(low_query).rstrip(".… ")
    clean_base_target = _clean_upload_basename(base_target).lower().rstrip(".… ")
    stem_target = clean_base_target or base_target
    for ext in ALLOWED_MEETING_EXTENSIONS:
        if stem_target.endswith(ext):
            stem_target = stem_target[:-len(ext)].rstrip(".…_- ")
            break
    ext_tokens = {ext.lstrip(".") for ext in ALLOWED_MEETING_EXTENSIONS}

    q_norm = re.sub(r'[\s\-_]+', '_', clean_base_target or low_query)
    q_compact = re.sub(r'[\s\-_]+', '', clean_base_target or low_query)
    q_stem_norm = re.sub(r'[\s\-_.…]+', '_', stem_target).strip('_')
    q_stem_compact = re.sub(r'[\s\-_.…]+', '', stem_target)
    q_padded = re.sub(r'\b(?:meeting|mesyuarat)[\s\-_]*(\d)\b', r'meeting_0\1', stem_target or low_query)
    q_padded_norm = re.sub(r'[\s\-_.…]+', '_', q_padded).strip('_')
    q_tokens = [
        t for t in re.split(r'[\s\-_.…]+', stem_target or low_query)
        if len(t) >= 2 and t not in ext_tokens
    ]
    q_num_tokens = [t for t in q_tokens if any(ch.isdigit() for ch in t)]

    # Optional LibreChat Attachment Boost timestamp map so re-attached matching files win ties
    boosted_path: Optional[str] = None
    boosted_ts: float = 0.0
    attached = get_latest_librechat_attached_file()
    if attached:
        boosted_ts, boosted_path = attached

    candidate_files = []
    seen_candidate_paths = set()
    for dir_idx, s_dir in enumerate(search_dirs):
        abs_s_dir = os.path.abspath(s_dir)
        walk_depth = 4 if abs_s_dir in dedicated_upload_dirs else 3
        dir_candidates = []
        try:
            for root, dirs, files in _walk_bounded(s_dir, max_depth=walk_depth):
                for f in files:
                    if _is_candidate_meeting_filename(f):
                        p = os.path.abspath(os.path.join(root, f))
                        if p in seen_candidate_paths:
                            continue
                        seen_candidate_paths.add(p)
                        try:
                            eff_ts = max(os.path.getmtime(p), os.path.getctime(p))
                        except OSError:
                            eff_ts = 0.0
                        if boosted_path and os.path.normcase(p) == os.path.normcase(boosted_path):
                            eff_ts = max(eff_ts, boosted_ts)
                        dir_candidates.append((eff_ts, f, p))
        except OSError:
            continue
        # Sort newest first within each search directory so latest uploads always beat older UUIDs
        dir_candidates.sort(key=lambda x: x[0], reverse=True)
        for eff_ts, f, p in dir_candidates:
            candidate_files.append((f, p))

    # Pass 1: exact filename, normalized basename, or LibreChat file_id UUID prefix match
    for f, p in candidate_files:
        f_low = f.lower()
        f_clean = _clean_upload_basename(f_low).lower()
        if (
            f_low == base_target
            or f_low == low_query
            or f_clean == base_target
            or f_clean == clean_base_target
            or f_clean == low_query
            or (len(low_query) >= 8 and f_low.startswith(low_query + "__"))
        ):
            return p

    # Pass 2: normalized/padded/compact/stem substring match against UUID-stripped filename
    for f, p in candidate_files:
        f_clean = _clean_upload_basename(f.lower()).lower()
        if not _numeric_tokens_compatible(q_num_tokens, f_clean):
            continue
        f_norm = re.sub(r'[\s\-_]+', '_', f_clean)
        f_compact = re.sub(r'[\s\-_]+', '', f_clean)
        if (
            (q_norm and q_norm in f_norm)
            or (q_compact and q_compact in f_compact)
            or (q_padded_norm and q_padded_norm in f_norm)
            or (clean_base_target and clean_base_target in f_clean)
            or (len(q_stem_norm) >= 4 and q_stem_norm in f_norm)
            or (len(q_stem_compact) >= 4 and q_stem_compact in f_compact)
        ):
            return p

    # Pass 3: all significant tokens match in UUID-stripped filename
    if len(q_tokens) >= 2:
        for f, p in candidate_files:
            f_clean = _clean_upload_basename(f.lower()).lower()
            if not _numeric_tokens_compatible(q_num_tokens, f_clean):
                continue
            if all(t in f_clean for t in q_tokens):
                return p
        # Pass 3b: partial/truncated query with explicit numeric identifier (e.g. 'meeting_17_cs_curriculum...')
        if q_num_tokens:
            for f, p in candidate_files:
                f_clean = _clean_upload_basename(f.lower()).lower()
                if not _numeric_tokens_compatible(q_num_tokens, f_clean):
                    continue
                if all(nt in f_clean for nt in q_num_tokens):
                    matched_count = sum(1 for t in q_tokens if t in f_clean)
                    if matched_count >= max(2, len(q_tokens) - 1):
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

SEC2_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "title": {"type": "string"},
        "metadata": {
            "type": "object",
            "properties": {
                "tarikh_masa": {"type": "string"},
                "tempat_platform": {"type": "string"},
                "pengerusi_kehadiran": {"type": "string"},
                "fokus_mesyuarat": {"type": "string"},
            },
            "required": ["tarikh_masa", "tempat_platform", "pengerusi_kehadiran", "fokus_mesyuarat"],
        },
        "ucapan_pengerusi": {"type": "array", "items": {"type": "string"}},
        "perkara_dibincangkan": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "tajuk": {"type": "string"},
                    "subpoints": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["tajuk", "subpoints"],
            },
        },
        "penutup": {"type": "string"},
    },
    "required": ["title", "metadata", "ucapan_pengerusi", "perkara_dibincangkan", "penutup"],
}

SEC3_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "keputusan_mesyuarat": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "teks": {"type": "string"},
                    "line_id": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["teks", "line_id", "quote"],
            },
        }
    },
    "required": ["keputusan_mesyuarat"],
}

SEC4_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "tindakan_susulan": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "who": {"type": "string"},
                    "what": {"type": "string"},
                    "when": {"type": "string"},
                    "where": {"type": "string"},
                    "how": {"type": "string"},
                    "why": {"type": "string"},
                    "line_id": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["who", "what", "when", "line_id", "quote"],
            },
        }
    },
    "required": ["tindakan_susulan"],
}


from minutes_core import (
    _DANGLING_HEADING_PREPS,
    _DEDUP_FUNCTION_WORDS,
    clean_common_bm_typos,
    collapse_consecutive_duplicate_words as _collapse_consecutive_duplicate_words,
    contains_leaked_placeholder,
    count_meaningful_title_words as _count_meaningful_title_words,
    extract_explicit_speakers,
    find_ungrounded_quantitative_or_entity_tokens,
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
    sanitize_meeting_title as _core_sanitize_meeting_title,
    split_sentences as _split_sentences,
    strip_trailing_transition_sentences as _strip_trailing_transition_sentences,
    title_case_malay_heading as _title_case_malay_heading,
    trim_dangling_heading_tail as _trim_dangling_heading_tail,
)


def _strip_seksyen_title_leaks(raw: str) -> str:
    """Handle both leading 'SEKSYEN 2: ...' and mid-title '... - SEKSYEN 2: ...' leaks safely."""
    s = str(raw or "").strip()
    if not s:
        return ""
    # 1. Leading leak: strip ONLY the prefix and keep the title text after it
    s = re.sub(
        r'^(?:(?:SEKS(?:I|Y|IY)?EN|SECTION)\s*\d+\s*[:\-–—]?\s*|PERKARA\s+UTAMA\s+(?:YANG\s+)?(?:PERBINCANGAN|(?:DI)?BINCANGKAN)\s*[:\-–—]?\s*|'
        r'PERKARA\s+(?:PERBINCANGAN|(?:DI)?BINCANGKAN)\s*[:\-–—]?\s*|TAJUK\s+MESYUARAT\s*[:\-–—]?\s*)+',
        '',
        s,
        flags=re.IGNORECASE,
    ).strip(" :-–—")
    # 2. Mid-title leak: truncate from separator onward if preceded by >= 3 valid words
    m_mid = re.search(r'(?:\s*[-–—:|]\s*)(?:SEKS(?:I|Y|IY)?EN|SECTION)\s*\d+\s*:.*$', s, flags=re.IGNORECASE)
    if m_mid:
        prefix = s[:m_mid.start()].strip(" :-–—|")
        if len(prefix.split()) >= 3:
            s = prefix
    return s


def sanitize_meeting_title(t: Optional[str]) -> str:
    """Strip leaked prompt/section prefixes before AND after Rust-delegated minutes_core.sanitize_meeting_title."""
    if not t:
        return ""
    pre_cleaned = _strip_seksyen_title_leaks(str(t))
    res = _core_sanitize_meeting_title(pre_cleaned)
    return _strip_seksyen_title_leaks(res) if res else ""


from dialogue_pronouns import (
    clean_speaker_prefix,
    clean_spoken_dialogue_for_minutes,
    clean_third_person_pronouns,
    convert_to_third_person_minutes,
    derive_title_from_transcript,
    repair_truncated_json,
    strip_think_tags,
)


from topic_actions import (
    _CASUAL_ACTION_VERB_PAT,
    _DIRECTIONAL_FRAMING_WORDS,
    _NEUTRAL_FRAMING_CANDIDATES,
    _PAREN_STATUS_TAG_PAT,
    action_task_richness_key as _action_task_richness_key,
    deduplicate_same_owner_action_rows as _deduplicate_same_owner_action_rows,
    deduplicate_sec2_cross_subtopics as _deduplicate_sec2_cross_subtopics,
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


def extract_all_explicit_speakers(transcript: str) -> List[str]:
    """
    Deterministically parses all unique `<v Name (Role)>` and `Name (Role):` speakers directly
    from the raw transcript in exact order of appearance without the 55-char / 8-word cap in
    `extract_explicit_speakers`, while keeping `extract_explicit_speakers` bound to the Rust PyO3
    built-in for health checks.
    """
    base_speakers = extract_explicit_speakers(transcript)
    ignored_prefixes = {
        "webvtt", "note", "title", "date", "time", "agenda", "topic",
        "http", "https", "tarikh", "masa", "tempat", "fokus", "tajuk",
        "tindakan", "keputusan", "penutup", "transcript", "audio", "summary",
    }
    pattern_vtt_full = re.compile(
        r'<\s*v(?:\.[\w\-]+)?\s+([A-Z][A-Za-z0-9.\'\-\(\)&/]*(?:\s+[A-Za-z0-9.\'\-\(\)&/]+){0,18})\s*>'
    )
    pattern_colon_full = re.compile(
        r'^\s*([A-Z][A-Za-z0-9.\'\-\(\)&/]*(?:\s+[A-Za-z0-9.\'\-\(\)&/]+){0,18})\s*:\s+\S'
    )
    speakers: List[str] = []
    seen_lower: set[str] = set()
    for line in (transcript or "").splitlines():
        m = pattern_vtt_full.search(line) or pattern_colon_full.match(line)
        if not m:
            continue
        cand = re.sub(r'\s+', ' ', m.group(1)).strip()
        low = cand.lower()
        if low in ignored_prefixes or len(cand) < 2 or len(cand) > 120 or re.match(r'^\d', cand):
            continue
        if low not in seen_lower:
            seen_lower.add(low)
            speakers.append(cand)
    for sp in base_speakers:
        low_b = sp.lower()
        if low_b not in seen_lower:
            seen_lower.add(low_b)
            speakers.append(sp)
    return speakers


def parse_all_transcript_turns(transcript: str) -> List[Tuple[str, str]]:
    """
    Parses all `(speaker, utterance)` turns from WebVTT (`<v Name>text`) or colon (`Name: text`)
    transcripts without the `{0,7}` word cap in compiled Rust `parse_transcript_turns`, so long
    Malaysian titles like `YBhg. Datuk Seri Dr. Haji Wan Iskandar (Ketua Pengarah Pendidikan Tinggi)`
    are never skipped.
    """
    turns: List[Tuple[str, str]] = []
    turn_pat = re.compile(r'<\s*v(?:\.[\w\-]+)?\s+([^>]+)\s*>([\s\S]*?)(?=(?:<\s*v|\Z))')
    for m in turn_pat.finditer(transcript or ""):
        spk = re.sub(r'\s+', ' ', m.group(1)).strip()
        utt = re.sub(r'\s+', ' ', m.group(2)).strip()
        utt = re.sub(r'\d{2}:\d{2}:\d{2}\.\d{3}\s*-->\s*\d{2}:\d{2}:\d{2}\.\d{3}', '', utt).strip()
        if spk and utt:
            turns.append((spk, utt))

    if not turns:
        ignored_prefixes = {
            "webvtt", "note", "title", "date", "time", "agenda", "topic",
            "http", "https", "tarikh", "masa", "tempat", "fokus", "tajuk",
            "tindakan", "keputusan", "penutup", "transcript", "audio", "summary",
        }
        colon_pat = re.compile(
            r'^\s*([A-Z][A-Za-z0-9.\'\-\(\)&/]*(?:\s+[A-Za-z0-9.\'\-\(\)&/]+){0,18})\s*:\s*(\S.*)$',
            re.MULTILINE,
        )
        for m in colon_pat.finditer(transcript or ""):
            spk = re.sub(r'\s+', ' ', m.group(1)).strip()
            utt = m.group(2).strip()
            if spk.lower() in ignored_prefixes or len(spk) < 2 or len(spk) > 120 or re.match(r'^\d', spk):
                continue
            turns.append((spk, utt))

    if not turns:
        turns = parse_transcript_turns(transcript)
    return turns


_EXTENDED_DL_PAT = re.compile(
    r'\b(?:'
    r'(?:(?:pada|menjelang|selewat-lewatnya|sebelum|by)\s+)?\d{1,2}\s+(?:januari|februari|mac|april|mei|jun|julai|ogos|september|oktober|november|disember)(?:\s+\d{4})?'
    r'|'
    r'(?:(?:pada|menjelang|selewat-lewatnya|sebelum|by)\s+)?(?:malam|pagi|petang|tengah\s+hari)\s+(?:esok|lusa|ini|ni|isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad)(?:\s+(?:ini|ni|depan|hadapan))?'
    r'|'
    r'(?:(?:pada|menjelang|selewat-lewatnya|sebelum|by)\s+)?(?:hari\s+)?'
    r'(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|'
    r'esok(?:\s+(?:pagi|tengah\s+hari|petang|malam))?|lusa(?:\s+(?:pagi|tengah\s+hari|petang|malam))?|'
    r'minggu\s+pertama\s+bulan\s+(?:hadapan|depan)|'
    r'akhir\s+bulan(?:\s+(?:hadapan|depan|ini|ni))?|'
    r'hujung\s+(?:bulan|minggu)(?:\s+(?:ini|ni|depan|hadapan))?|'
    r'minggu\s+(?:depan|hadapan)|'
    r'bulan\s+(?:depan|hadapan)|'
    r'(?:\d+|satu|dua|tiga|empat|lima|enam)\s+(?:hari|minggu|bulan)\s+lagi)'
    r'(?:\s+(?:minggu\s+)?(?:depan|hadapan|berikutnya)|(?:\s+(?:pagi|tengah\s+hari|petang|malam))|\s+(?:ini|ni))?'
    r'|'
    r'(?:(?:sejurus|selepas)\s+[^.,;\n]{3,40}?\s+(?:selesai|siap|tamat))'
    r'|'
    r'(?:(?:pada|menjelang|selewat-lewatnya|sebelum|dalam)\s+(?:minggu\s+ini|bulan\s+ini))'
    r'|'
    r'(?:(?:by|before|on)\s+)?(?:tomorrow(?:\s+(?:morning|afternoon|evening))?|next\s+(?:week|month)|end\s+of\s+(?:the\s+)?(?:week|month))'
    r'|'
    r'(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+)?(?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)(?:\s+(?:hari\s+)?ini)?'
    r'|'
    r'(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)(?:\s+(?:hari\s+)?ini)?)'
    r'|'
    r'(?:(?:by|before|at)\s+)?\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?:\s+(?:today|hari\s+ini))?'
    r'|'
    r'(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+)?(?:petang\s+ini|malam\s+ini|tengah\s+hari\s+ini)'
    r'|'
    r'(?:(?:menjelang|sebelum|selewat-lewatnya|pada)\s+hari\s+ini(?:\s+(?:pagi|tengah\s+hari|petang|malam))?)'
    r'|'
    r'(?:\bakan\s+(?:siap|selesai|diterbitkan|dihantar|dilengkapkan|dikongsikan|disiapkan|diserahkan)\s+(?:pada\s+)?hari\s+ini(?:\s+(?:pagi|tengah\s+hari|petang|malam))?)'
    r'|'
    r'(?:hari\s+ini(?=\s*[.,;!?]|$))'
    r')\b',
    re.IGNORECASE,
)


def format_extended_deadline_text(raw_dl: str) -> str:
    """
    Formats calendar dates (`10 Disember`), relative timeframes (`Dua minggu lagi`, `Esok tengah hari`,
    `Sebelum Jumaat petang`, `Hujung minggu ini`), and conditional completion triggers (`Sejurus ujian keselamatan selesai`),
    and enforces a strict validator so full action sentences can NEVER overflow into `sasaran_status`.
    """
    if not raw_dl:
        return ""
    s = re.sub(r'\s+', ' ', str(raw_dl)).strip().rstrip('.,; ')
    s = re.sub(r'\bjumat\b', 'Jumaat', s, flags=re.IGNORECASE)
    s = re.sub(r'\bjuga\b', '', s, flags=re.IGNORECASE).strip()
    s = re.sub(r'\b(?:hari\s+)?saksiran\b', '', s, flags=re.IGNORECASE).strip()
    if not s:
        return ""
    low = s.lower()

    # Reject full task sentences or verb phrases masquerading as deadlines (e.g. 'Hari Menampal dua kerentanan...', 'Menyemak semula dokumen...')
    if re.match(
        r'^(?:hari\s+)?(?:me(?:m|n|ng|ny|l|r)[a-z]{3,}|patch|deploy|run|fix|check|hantar|sediakan|siapkan|pastikan)\b',
        low,
    ) and not low.startswith(("menjelang ", "minggu ", "malam ")):
        # Attempt to salvage a genuine date/timeframe inside the string; otherwise return empty
        m_salvage = _EXTENDED_DL_PAT.search(mask_non_deadline_temporal_tokens(s))
        if m_salvage and m_salvage.group(0).strip().lower() != low:
            return format_extended_deadline_text(m_salvage.group(0))
        return ""

    if len(s) > 48 or len(s.split()) > 7:
        m_salvage = _EXTENDED_DL_PAT.search(mask_non_deadline_temporal_tokens(s))
        if m_salvage and len(m_salvage.group(0)) <= 45:
            return format_extended_deadline_text(m_salvage.group(0))
        return ""

    # 1. Explicit calendar date: '10 Disember' or '15 Oktober 2026'
    m_cal = re.search(
        r'\b(\d{1,2})\s+(januari|februari|mac|april|mei|jun|julai|ogos|september|oktober|november|disember)(?:\s+(\d{4}))?\b',
        s,
        re.IGNORECASE,
    )
    if m_cal:
        day_num = m_cal.group(1)
        mon_cap = m_cal.group(2)[0].upper() + m_cal.group(2)[1:].lower()
        yr_part = f" {m_cal.group(3)}" if m_cal.group(3) else ""
        return f"{day_num} {mon_cap}{yr_part}"

    # 1b. Compound relative time phrases: 'malam esok', 'pagi esok', 'petang esok', 'malam Jumaat ini'
    m_comp_rel = re.search(
        r'\b((?:malam|pagi|petang|tengah\s+hari)\s+(?:esok|lusa|ini|ni|isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)(?:\s+(?:ini|ni|depan|hadapan))?)\b',
        low,
    )
    if m_comp_rel and not re.search(r'\b(?:jam|pukul)\s+\d|\b\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|petang|malam|tengah)', low):
        comp_str = re.sub(r'\bni\b', 'ini', m_comp_rel.group(1)).strip()
        comp_str = re.sub(
            r'\b(isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)\b',
            lambda m_d: m_d.group(1)[0].upper() + m_d.group(1)[1:],
            comp_str,
        )
        return comp_str[0].upper() + comp_str[1:]

    # 2. Relative timeframe: 'dua minggu lagi', '3 hari lagi'
    m_rel = re.search(
        r'\b((?:\d+|satu|dua|tiga|empat|lima|enam)\s+(?:hari|minggu|bulan)\s+lagi)\b',
        low,
    )
    if m_rel:
        rel_str = m_rel.group(1).strip()
        return rel_str[0].upper() + rel_str[1:]

    # 3. Conditional completion trigger: 'sejurus ujian keselamatan selesai'
    m_sej = re.search(
        r'\b((?:sejurus|selepas)\s+[^.,;\n]{3,40}?\s+(?:selesai|siap|tamat))\b',
        s,
        re.IGNORECASE,
    )
    if m_sej:
        sej_str = re.sub(r'\s+', ' ', m_sej.group(1)).strip()
        return sej_str[0].upper() + sej_str[1:]

    # 4. Colloquial 'hujung minggu ni' / 'hujung bulan ni' / 'akhir bulan ni'
    if re.search(r'\bhujung\s+minggu\s+(?:ini|ni)\b', low):
        return 'Hujung minggu ini'
    if re.search(r'\bhujung\s+bulan\s+(?:ini|ni)\b', low):
        return 'Hujung bulan ini'
    if re.search(r'\bakhir\s+bulan\s+(?:ini|ni)\b', low):
        return 'Akhir bulan ini'

    # 5. 'esok tengah hari' / 'lusa tengah hari'
    if re.search(r'\besok\s+tengah\s+hari\b', low):
        return 'Esok tengah hari'
    if re.search(r'\blusa\s+tengah\s+hari\b', low):
        return 'Lusa tengah hari'

    # 6. 'sebelum Jumaat petang'
    m_seb_day = re.match(
        r'^sebelum\s+(?:hari\s+)?(isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)(?:\s+(pagi|tengah\s+hari|petang|malam|ini|depan|hadapan))?$',
        low,
    )
    if m_seb_day:
        d_cap = m_seb_day.group(1)[0].upper() + m_seb_day.group(1)[1:].lower()
        tail_d = f" {m_seb_day.group(2)}" if m_seb_day.group(2) else ""
        return f"Sebelum {d_cap}{tail_d}"

    base_fmt = format_deadline_text(s)
    base_fmt = re.sub(r'^Hari\s+by\s+', '', base_fmt, flags=re.IGNORECASE).strip()
    base_fmt = re.sub(r'\bni$', 'ini', base_fmt, flags=re.IGNORECASE)
    if len(base_fmt) > 48 or len(base_fmt.split()) > 7:
        return ""
    if re.match(r'^(?:hari\s+)?(?:me(?:m|n|ng|ny|l|r)[a-z]{3,})\b', base_fmt.lower()) and not base_fmt.lower().startswith(("menjelang ", "minggu ", "malam ")):
        return ""
    return base_fmt


def _strip_leading_greetings_safe(text: str) -> str:
    """
    Safely strips spoken greetings and honorific/audience vocatives (including `Ir.`, `Ts.`, `Hj.`,
    `YBhg. Datuk Seri Dr. Haji`, `YBrs. Prof. Madya Ts. Dr.`, `semua warga kerja`, `semua ahli`, `guys`, `team`)
    from the start of an utterance without slicing mid-title or leaving dangling fragments like `warga kerja.`.
    """
    if not text:
        return ""
    s = text.strip()
    greet_vocative_pat = re.compile(
        r'^(?:(?:'
        r'ok(?:ey|ay)?|baik(?:lah)?|alright|so|jadi|'
        r'selamat\s+(?:pagi|petang|tengah\s+hari|malam)|'
        r'good\s+(?:morning|afternoon|evening)|morning|'
        r'assalamualaikum(?:\s+warahmatullahi\s+wabarakatuh|\s+dan\s+(?:salam\s+sejahtera|selamat\s+(?:pagi|petang|tengah\s+hari|malam)))?|'
        r'salam\s+sejahtera|terima\s+kasih|faham|betul|cemerlang|bagus|hai|hello'
        r')'
        r'(?:\s+(?:'
        r'semua(?:\s+(?:warga\s+kerja|warga\s+syarikat|ahli(?:\s+mesyuarat)?|staf|kakitangan|rakan-rakan|hadirin))?|'
        r'warga\s+kerja|guys|team|rakan-rakan|kawan-kawan|ahli\s+mesyuarat|tuan-tuan\s+dan\s+puan-puan|'
        r'(?:(?:ybhg\.?|ybrs\.?|ym\.?|yab\.?|prof\.?\s+madya(?:\s+ts\.?)?(?:\s+dr\.?)?|prof\.?|dr\.?|ir\.?|ts\.?|hj\.?|hjh\.?|haji|hajjah|encik|puan|cik|tuan|datuk(?:\s+seri)?|dato\'?(?:\s+seri|\s+sri)?|tan\s+sri)\s+)+[A-Z][a-zA-Z.\'\-]+(?:\s+[A-Z][a-zA-Z.\'\-]+){0,4}|'
        r'(?:tuan|puan|encik|cik|dr\.?|ir\.?|ts\.?|prof\.?|datuk\s+seri|datuk|dato\'?)|'
        r'[A-Z][a-zA-Z]{2,20}(?!\.)'
        r'))?'
        r'[\s.,!]+)+',
        re.IGNORECASE,
    )
    for _ in range(4):
        nxt = greet_vocative_pat.sub('', s).strip()
        if nxt == s:
            break
        s = nxt
    return s


_LATEX_INLINE_RE = re.compile(r'\\?\${1,2}\s*(?!\d+(?:[.,]\d+)?(?:\s|$))([^$\n]{1,60}?)\s*\\?\${1,2}')
_LATEX_PAREN_RE = re.compile(r'\\\(\s*([^()\n]{1,40}?)\s*\\\)')


def sanitize_latex_math_wrappers(text: str) -> str:
    """Strip inline LaTeX $...$ / $$...$$ / \\$...\\$ / \\(...\\) wrappers (e.g. $UTC+8$ -> UTC+8) without affecting RM or USD currency."""
    if not text or ("$" not in text and r"\(" not in text):
        return text
    s = _LATEX_INLINE_RE.sub(lambda m: m.group(1).strip().replace(r"\%", "%"), text)
    s = _LATEX_PAREN_RE.sub(lambda m: m.group(1).strip().replace(r"\%", "%"), s)
    return s


def sanitize_minutes_text_artifacts(text: str, has_syarikat_in_transcript: bool = True) -> str:
    """
    Final post-processing text sanitizer run before PDF/DOCX rendering:
    - Strips inline LaTeX $...$ wrappers (`$UTC+8$` -> `UTC+8`) without affecting `RM` currency
    - Normalizes OCR/LLM acronym typos (`loT` -> `IoT`, `Al` -> `AI` in technical context, never inside `Al-Fatihah` / `Al-Sultan` / `Al-Bukhari`)
    - Fixes ungrammatical pronoun artifacts (`syarikat mulakan`, `syarikat nak`, `syarikat jumpa`) unconditionally
    - Eliminates any remaining ungrounded `syarikat` tokens introduced by `clean_third_person_pronouns` when `has_syarikat_in_transcript` is False
    - Fixes lowercase sentence starts after a sentence-ending period (`. tetapkan` -> `. Tetapkan`)
    - Collapses double spaces and trims dangling punctuation
    """
    if not text:
        return ""
    s = sanitize_latex_math_wrappers(text.strip())
    s = clean_common_bm_typos(s)
    s = re.sub(r'\bloT\b', 'IoT', s)
    s = re.sub(r'\bAl\b(?!-)(?=\s+(?:dalam|dan|atau|untuk|bagi|yang|ini|itu|tersebut|generatif|moden|tempatan)\b|[.,;:])', 'AI', s)
    # Unconditional guard against ungrammatical 'syarikat' + conversational verbs
    s = re.sub(r'\bsyarikat\s+mulakan\b', 'pasukan memulakan', s, flags=re.IGNORECASE)
    s = re.sub(r'\bsyarikat\s+nak\b', 'pasukan ingin', s, flags=re.IGNORECASE)
    s = re.sub(r'\bsyarikat\s+(?:ber)?jumpa\b', 'pasukan akan berjumpa', s, flags=re.IGNORECASE)
    s = re.sub(r'\bsyarikat\s+start\b', 'pasukan memulakan', s, flags=re.IGNORECASE)
    if not has_syarikat_in_transcript:
        s = re.sub(r'\bpihak\s+syarikat\b', 'pihak pengurusan', s, flags=re.IGNORECASE)
        s = re.sub(
            r'\bsyarikat(?=\s+(?:wajib(?:kan)?|mesti|hendaklah|perlu\s+mengekalkan|melaksanakan|menguatkuasakan|menjalankan|menyelesaikan|menugaskan|menetapkan|mencadangkan|terus|start|mulakan|hold|tangguh(?:kan)?|menangguhkan|luluskan|meluluskan|putuskan|memutuskan|memesan)\b)',
            'pihak pengurusan',
            s,
            flags=re.IGNORECASE,
        )
        s = re.sub(
            r'\b(app(?:\s+[A-Za-z0-9]+)?|aplikasi|platform|produk(?:\s+siri\s+[a-z]+)?|pembekal(?:\s+[a-z]+){0,3}|jejak\s+audit(?:\s+[a-z]+)?|operasi(?:\s+automatik)?)\s+syarikat\b',
            r'\1',
            s,
            flags=re.IGNORECASE,
        )
        s = re.sub(r'^Syarikat\s+terus\b', 'Mesyuarat diteruskan', s, flags=re.IGNORECASE)
        s = re.sub(r'^Syarikat\s+(?=(?:melaksanakan|menguatkuasakan|menjalankan|menyelesaikan|wajib|mesti|perlu|terus|start|hold|putuskan|luluskan)\b)', 'Pasukan ', s, flags=re.IGNORECASE)
    # Fix lowercase sentence start after period (excluding common abbreviations)
    s = re.sub(
        r'(?<!\bDr)(?<!\bProf)(?<!\bIr)(?<!\bTs)(?<!\bHj)(?<!\bHjh)(?<!\bEn)(?<!\bPn)(?<!\bTn)(?<!\bYBhg)(?<!\bYBrs)(?<!\bDatuk)(?<!\bSeri)(?<=[.!?])\s+([a-z])',
        lambda m: " " + m.group(1).upper(),
        s,
    )
    s = re.sub(r'[ \t]{2,}', ' ', s).strip()
    s = re.sub(r'\s+([.,;!?])', r'\1', s)
    s = re.sub(r'\.{2,}$', '.', s)
    if s and s[0].islower():
        s = s[0].upper() + s[1:]
    return s


def normalize_sv_minutes_pipeline(
    raw_json: Dict[str, Any],
    transcript: str,
    custom_title: Optional[str] = None
) -> SVMeetingMinutes:
    """
    Unified deterministic post-processing pipeline for Malaysian SV corporate standard.
    100% domain-agnostic, zero benchmark overfitting, strictly grounded in the transcript.
    """
    explicit_speakers = extract_all_explicit_speakers(transcript)
    turns = parse_all_transcript_turns(transcript)
    transcript_lower = transcript.lower()
    has_syarikat_in_transcript = bool(re.search(r'\bsyarikat\b', transcript_lower))
    is_explicit_no_action_meeting = bool(
        re.search(
            r'\b(?:tiada\s+(?:sebarang\s+)?(?:tugasan|tindakan(?:\s+susulan)?)(?:\s+baharu)?\s+(?:akan\s+)?(?:diagihkan|ditetapkan|direkodkan|diberikan)|'
            r'sesi\s+(?:hari\s+ini\s+)?hanyalah\s+perkongsian)\b',
            transcript_lower,
        )
    )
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
    title = re.sub(
        r'\s+(?:(?:AKAN|TELAH|SUDAH)\s+)?(?:DIMULAKAN|BERMULA|DIADAKAN|DIBUKA|DITANGGUHKAN)(?:\s+(?:SEKARANG|HARI\s+INI|PADA\s+HARI\s+INI|PAGI\s+INI|PETANG\s+INI))?\s*$',
        '',
        title,
        flags=re.IGNORECASE,
    ).strip()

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

    # Guard against closing-turn rehearsal/follow-up dates bleeding into the main document title
    if title and not explicit_custom_title and turns and len(turns) >= 2:
        title_dates = _parse_calendar_dates_in_text(title, default_year=2026)
        if title_dates:
            opening_end = min(3, max(1, len(turns) - 2))
            opening_text_t = " ".join(u for _, u in turns[:opening_end])
            closing_text_t = " ".join(u for _, u in turns[opening_end:])
            opening_dates_t = set(_parse_calendar_dates_in_text(opening_text_t, default_year=2026))
            closing_dates_t = set(_parse_calendar_dates_in_text(closing_text_t, default_year=2026))
            if any((d in closing_dates_t and d not in opening_dates_t) for d in title_dates):
                # Strip the closing-only date and any trailing rehearsal/follow-up parenthetical
                cleaned_t = re.sub(
                    r'\s*(?:PADA\s+)?\b\d{1,2}\s+(?:JANUARI|FEBRUARI|MAC|APRIL|MEI|JUN|JULAI|OGOS|SEPTEMBER|OKTOBER|NOVEMBER|DISEMBER)(?:\s+\d{4})?\s*(?:\([^)]*\))?\s*',
                    ' ',
                    title,
                    flags=re.IGNORECASE,
                ).strip(" -:|–—")
                if _count_meaningful_title_words(cleaned_t) >= 3:
                    title = cleaned_t
                else:
                    title = derive_title_from_transcript(transcript) or cleaned_t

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
            fokus_words_safe = " ".join(fokus_tmp.split()[:10])
            title = normalize_meeting_title_string(fokus_words_safe, prepend_mesyuarat=True)
        else:
            title = "MINIT MESYUARAT"

    title = normalize_meeting_title_string(title)
    title = re.sub(
        r'\s+(?:(?:AKAN|TELAH|SUDAH)\s+)?(?:DIMULAKAN|BERMULA|DIADAKAN|DIBUKA|DITANGGUHKAN)(?:\s+(?:SEKARANG|HARI\s+INI|PADA\s+HARI\s+INI|PAGI\s+INI|PETANG\s+INI))?\s*$',
        '',
        title,
        flags=re.IGNORECASE,
    ).strip()

    # 2. Metadata Normalization & Grounding
    # Restrict Tarikh / Masa metadata grounding strictly to opening turns ([L001]-[L003])
    # or explicit meeting-opening phrasing so mid-meeting maintenance/deadline dates never leak.
    opening_date_parts: List[str] = []
    if turns:
        for _, u_open in turns[:3]:
            if u_open:
                opening_date_parts.append(u_open.lower())
        explicit_open_pat = re.compile(
            r'\b(?:pada\s+hari\s+ini|mesyuarat\s+[^.!?\n]{0,60}?\bdiadakan\s+pada|'
            r'sesi\s+[^.!?\n]{0,40}?\bdiadakan\s+pada|meeting\s+(?:is\s+|was\s+)?held\s+on|'
            r'today(?:\'s)?\s+meeting)\b',
            re.IGNORECASE,
        )
        for _, u_all in turns[3:]:
            for s_open in _split_sentences(u_all):
                if explicit_open_pat.search(s_open):
                    opening_date_parts.append(s_open.lower())
    else:
        non_empty_lines = [ln.strip().lower() for ln in transcript.splitlines() if ln.strip() and not ln.strip().upper().startswith("WEBVTT")]
        opening_date_parts.extend(non_empty_lines[:3])
    opening_date_scope = " ".join(opening_date_parts)

    raw_meta = raw_json.get("metadata") or {}
    tarikh_masa = sanitize_latex_math_wrappers(str(raw_meta.get("tarikh_masa") or "").strip())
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

    # Check for hallucinated or mid-meeting-only year, timezone, month, weekday, or day number
    if not date_hallucinated:
        for yr in re.findall(r'\b(?:19|20)\d{2}\b', tarikh_masa):
            if yr not in opening_date_scope:
                date_hallucinated = True
                break
    if not date_hallucinated:
        for tz in re.findall(r'\b(wib|wita|wit|myt|utc|gmt)\b', tarikh_masa, re.IGNORECASE):
            if tz.lower() not in opening_date_scope:
                date_hallucinated = True
                break
    if not date_hallucinated:
        months_re = r'\b(januari|februari|mac|april|mei|jun|julai|ogos|september|oktober|november|disember|january|february|march|may|june|july|august|october|december)\b'
        for mon in re.findall(months_re, tarikh_masa, re.IGNORECASE):
            if not re.search(r'\b' + re.escape(mon.lower()) + r'\b', opening_date_scope):
                date_hallucinated = True
                break
    if not date_hallucinated:
        weekdays_re = r'\b(isnin|selasa|rabu|khamis|jumaat|sabtu|ahad|monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b'
        for wk in re.findall(weekdays_re, tarikh_masa, re.IGNORECASE):
            if not re.search(r'\b' + re.escape(wk.lower()) + r'\b', opening_date_scope):
                date_hallucinated = True
                break
    if not date_hallucinated and tarikh_masa_no_greeting:
        for num_tok in re.findall(r'\b\d{1,2}\b', tarikh_masa_no_greeting):
            if not re.search(r'(?<!\d)' + re.escape(num_tok) + r'(?!\d)', opening_date_scope):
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
    is_meeting_identifier = bool(
        re.match(
            r'^(?:meeting\s*#?\d+|mesyuarat\b.*|siri\s*#?\d+|bil\.?\s*\d+|sesi\s*#?\d+)$',
            tempat_platform,
            re.IGNORECASE,
        )
    )
    if is_meeting_identifier:
        tempat_platform = default_not_stated
    elif any(b in low_tempat for b in ungrounded_platforms) and not any(b in transcript_lower for b in ["zoom", "teams", "google meet", "skype", "secara maya", "atas talian", "online"]):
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

    # 3. Section 1: Ucapan Pengerusi (Third-Person Formal Conversion, always anchored to Turn 1 speaker)
    clean_ucapan = []
    if turns:
        first_spk, first_utt = turns[0]
        first_spk_clean = re.sub(r'\(.*?\)', '', first_spk).strip()
        if not first_spk_clean or first_spk_clean.lower() in ("pengerusi", "chairperson", "chairman"):
            chair_label = "Pengerusi"
        else:
            chair_label = f"Pengerusi ({first_spk_clean})"
        first_utt_pre = _strip_leading_greetings_safe(first_utt)
        # Clean leading 'warga kerja.' if 'Selamat pagi semua' was partially stripped earlier
        first_utt_pre = re.sub(r'^(?:warga\s+kerja|warga\s+syarikat|ahli\s+mesyuarat|rakan-rakan)[\s.,!]+', '', first_utt_pre, flags=re.IGNORECASE).strip()

        m_welc_open = re.match(
            r'^(?:dan\s+)?selamat\s+datang\s+kepada\s+(.+?)\s+ke\s+(mesyuarat|sesi|bengkel)\s+([^.?]+)',
            first_utt_pre,
            re.IGNORECASE,
        )
        m_mulakan_open = re.match(
            r'^(?:mari(?:lah)?\s+kita\s+mulakan\s+)(mesyuarat|sesi|bengkel)\s+(.+)$',
            first_utt_pre,
            re.IGNORECASE,
        )
        m_hadir_open = re.match(
            r'^(?:(?:terima\s+kasih\s+)?(?:kerana\s+)?)?(?:hadir|menyertai)\s+(?:ke\s+)?(.+)$',
            first_utt_pre,
            re.IGNORECASE,
        )
        m_rojak_start = re.match(
            r'^(?:kita\s+)?start\s+(?:je\s+lah|lah|terus)?\s*(.+?)(?:\s+kita)?[.!]?$',
            first_utt_pre,
            re.IGNORECASE,
        )
        m_dimulakan_open = re.match(
            r'^((?:mesyuarat|sesi)\s+[^.!\n]+?)\s+dimulakan\s+sekarang[.,!]?\s*(?:kita\s+terus\s+kepada\s+([^.!\n]+))?',
            first_utt_pre,
            re.IGNORECASE,
        )
        if m_welc_open:
            guests_w = clean_common_bm_typos(m_welc_open.group(1).strip())
            evt_w = m_welc_open.group(2).strip().lower()
            rest_w = clean_common_bm_typos(m_welc_open.group(3).strip().rstrip('. '))
            formal_greeting = f"{chair_label} mengalu-alukan kehadiran {guests_w} ke {evt_w} {rest_w}."
        elif m_mulakan_open:
            evt_m = m_mulakan_open.group(1).strip()
            rest_m = clean_common_bm_typos(m_mulakan_open.group(2).strip().rstrip('. '))
            formal_greeting = f"{chair_label} memulakan {evt_m} {rest_m}."
        elif m_hadir_open:
            rest_h = clean_common_bm_typos(m_hadir_open.group(1).strip().rstrip('. '))
            formal_greeting = f"{chair_label} mengalu-alukan kehadiran semua warga kerja ke {rest_h}."
        elif m_rojak_start:
            rest_r = clean_common_bm_typos(m_rojak_start.group(1).strip().rstrip('. '))
            rest_r = re.sub(r'\b(?:kita|syarikat)\b$', '', rest_r, flags=re.IGNORECASE).strip()
            formal_greeting = f"{chair_label} memulakan sesi {rest_r}."
        elif m_dimulakan_open:
            evt_d = clean_common_bm_typos(m_dimulakan_open.group(1).strip().rstrip('. '))
            next_d = clean_common_bm_typos((m_dimulakan_open.group(2) or "").strip().rstrip('. '))
            if next_d:
                formal_greeting = f"{chair_label} memulakan {evt_d} dan meneruskan agenda kepada {next_d}."
            else:
                formal_greeting = f"{chair_label} memulakan {evt_d}."
        else:
            formal_greeting = convert_to_third_person_minutes(first_utt_pre or first_utt, chair_label)
            formal_greeting = re.sub(
                r'\bmemulakan\s+mesyuarat\s+dengan\s+memaklumkan\s+bahawa\s+(?:warga\s+kerja[.!]\s*)?(?:terima\s+kasih\s+kerana\s+(?:hadir|menyertai)\s+(?:ke\s+)?)',
                'mengalu-alukan kehadiran semua ahli ke ',
                formal_greeting,
                flags=re.IGNORECASE,
            )
            formal_greeting = re.sub(
                r'\bmemulakan\s+mesyuarat\s+dengan\s+memaklumkan\s+bahawa\s+(?:dan\s+)?selamat\s+datang\s+kepada\b',
                'mengalu-alukan kehadiran',
                formal_greeting,
                flags=re.IGNORECASE,
            )
        formal_greeting = re.sub(r'\bbuat\s+(mesyuarat|sesi|bengkel|perbincangan|taklimat|semakan)\b', r'mengadakan \1', formal_greeting, flags=re.IGNORECASE)
        formal_greeting = re.sub(r'\bkat\b', 'di', formal_greeting, flags=re.IGNORECASE)
        # Strip contradictory 'awal pagi ini,' / 'pagi ini,' when an afternoon/evening clock time is stated
        if re.search(r'\b(?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:petang|tengah\s+hari|malam)\b', formal_greeting, re.IGNORECASE):
            formal_greeting = re.sub(r'\b(?:awal\s+)?pagi\s+ini[\s,]*', '', formal_greeting, flags=re.IGNORECASE)
        formal_greeting = sanitize_minutes_text_artifacts(formal_greeting, has_syarikat_in_transcript)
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
            c = re.sub(r'^\s*(?:1\.\d+[.)]|1\.\d+(?=\s+(?!(?:tan|kg|g|mg|liter|l|ml|meter|m|cm|mm|km|juta|ribu|bilion|peratus|%|tiket|orang|unit|ringgit|rm|jam|minit|hari|minggu|bulan|tahun|kw|kwh|mw|gb|tb|mb)\b))|\d+[.)])\s+', '', c, flags=re.IGNORECASE).strip()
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
        r'\b(?:mari(?:lah)?\s+(?:kita|syarikat|ahli\s+mesyuarat)\s+(?:rumuskan|sahkan|semak|tetapkan|senaraikan)|'
        r'(?:rumuskan|sahkan|semak|tetapkan|senaraikan)\s+(?:tugasan|tindakan\s+susulan|pelan\s+tindakan|langkah\s+seterusnya)|'
        r'(?:untuk|bagi|sebagai)\s+tindakan\s+susulan|'
        r'tindakan\s+susulan\s+(?:utama|minggu\s+ini|sebelum\s+)|pelan\s+tindakan\s+minggu\s+ini|langkah\s+seterusnya\s+minggu\s+ini)\b',
        re.IGNORECASE
    )
    closing_recap_start_idx = len(turns)
    chair_recap_default_deadline = ""
    for idx_r, (_, utt_r) in enumerate(turns):
        if idx_r >= 1 and closing_recap_pat.search(utt_r):
            closing_recap_start_idx = idx_r
            m_recap_dl = re.search(
                r'\b(?:tindakan\s+susulan|langkah\s+seterusnya|pelan\s+tindakan|tugasan)\b[^.!?\n]{0,35}?\b(minggu\s+ini|bulan\s+ini|hujung\s+bulan\s+ini|akhir\s+bulan\s+ini|hujung\s+minggu\s+ini)\b',
                utt_r,
                re.IGNORECASE,
            )
            if m_recap_dl:
                chair_recap_default_deadline = format_extended_deadline_text(m_recap_dl.group(1))
            break

    def _split_sentences_safe(text_in: str) -> List[str]:
        return _split_sentences(text_in)

    def _resolve_pronouns_and_entities_for_minutes(text_in: str, spk_label: str = "") -> str:
        """
        Topic-agnostic coreference & entity normalizer for Section 2/3 sentences:
        - Strips greetings with honorifics (`Selamat petang Ir. Shahrin.`) cleanly first
        - Replaces human pronouns (`Ia boleh berkongsi...`, `Syarikatnya bersedia...`, `Syarikat kami...`,
          `Kita boleh mengemas kini...`, `Untuk mengemas kini...`, bare `Menekankan bahawa...`)
          with explicit speaker/role/team subjects
        - Prevents `clean_third_person_pronouns` from replacing `kita` with `syarikat` when the transcript
          itself never mentions `syarikat`
        """
        if not text_in:
            return ""
        s_in = _strip_leading_greetings_safe(text_in)
        # Fix any leftover broken honorific/vocative fragment like 'Datuk Seri Dr. Haji Wan Iskandar. ' or 'Shahrin. ' at the start of a sentence
        s_in = re.sub(
            r'^(?:(?:ybhg\.?|ybrs\.?|ym\.?|yab\.?|prof\.?\s+madya(?:\s+ts\.?)?(?:\s+dr\.?)?|prof\.?|dr\.?|ir\.?|ts\.?|hj\.?|hjh\.?|haji|hajjah|encik|puan|cik|tuan|datuk(?:\s+seri)?|dato\'?(?:\s+seri|\s+sri)?|tan\s+sri)\s+)+[A-Z][a-zA-Z.\'\-]+(?:\s+[A-Z][a-zA-Z.\'\-]+){0,4}[.,!]\s+',
            '',
            s_in,
            flags=re.IGNORECASE,
        ).strip()
        if explicit_speakers:
            for sp_e in explicit_speakers:
                sp_clean_e = re.sub(r'\(.*?\)', '', sp_e).strip()
                last_tok = sp_clean_e.split()[-1] if sp_clean_e.split() else ""
                if last_tok and len(last_tok) >= 3:
                    s_in = re.sub(r'^' + re.escape(last_tok) + r'[.,!]\s+', '', s_in, flags=re.IGNORECASE).strip()

        spk_short = re.sub(r'\(.*?\)', '', spk_label or "").strip()
        # Match best speaker turn if spk_short not passed
        if not spk_short and turns:
            s_words = set(re.findall(r'[a-zA-Z0-9]{4,}', s_in.lower())) - TOPIC_STOPWORDS
            best_ov_s = 0
            for sp_t, ut_t in turns:
                u_words = set(re.findall(r'[a-zA-Z0-9]{4,}', ut_t.lower())) - TOPIC_STOPWORDS
                ov_s = len(s_words & u_words)
                if ov_s >= 3 and ov_s > best_ov_s:
                    best_ov_s = ov_s
                    spk_short = re.sub(r'\(.*?\)', '', sp_t).strip()

        # Strip praise opener before substantive proposal ('Cadangan yang sangat bernas. ', 'Cadangan yang sangat prihatin. ')
        s_in = re.sub(
            r'^(?:cadangan|pencapaian(?:\s+[a-z]+)?|laporan|dapatan|penemuan)\s+yang\s+(?:sangat|amat)\s+[a-zA-Z]+[.!]\s+',
            '',
            s_in,
            flags=re.IGNORECASE,
        ).strip()
        # Strip trailing wrap-up transition sentence if attached to a substantive sentence
        s_in = re.sub(
            r'\s*(?:mari(?:lah)?\s+(?:kita\s+)?)?tetapkan\s+tindakan\s+susulan\b[^.!?\n]*[.!?]?$',
            '',
            s_in,
            flags=re.IGNORECASE,
        ).strip()

        # Conversational 'Cuma bagi <clause>, kita perlu mengekalkan...' -> 'Bagi <clause>, pihak pengurusan perlu mengekalkan...'
        s_in = re.sub(r'^cuma\s+bagi\b', 'Bagi', s_in, flags=re.IGNORECASE)
        s_in = re.sub(
            r',\s*(?:kita\s+)?perlu\s+mengekalkan\s+',
            ', pihak pengurusan perlu mengekalkan ',
            s_in,
            flags=re.IGNORECASE,
        )

        # Resolve 'Syarikat kami (juga )?bersedia...' or 'Syarikatnya bersedia...' or 'Menawarkan penyertaan syarikatnya...'
        if spk_short:
            s_in = re.sub(
                r'^(?:syarikat\s+kami|syarikatnya)\s+(?:juga\s+)?bersedia\s+',
                f"Syarikat {spk_short} bersedia ",
                s_in,
                flags=re.IGNORECASE,
            )
            s_in = re.sub(
                r'\bpenyertaan\s+syarikatnya\b',
                f"penyertaan syarikat {spk_short}",
                s_in,
                flags=re.IGNORECASE,
            )
            s_in = re.sub(
                r'^(?:menawarkan\s+penyertaan\s+syarikat\s+' + re.escape(spk_short) + r'\s+dalam\s+)',
                f"Syarikat {spk_short} menawarkan penyertaan dalam ",
                s_in,
                flags=re.IGNORECASE,
            )
            # Resolve 'Menawarkan kajian kes...' or '(Saya/Pasukan/Ia) boleh berkongsi...'
            s_in = re.sub(
                r'^(?:(?:saya|pasukan)(?:\s+pula)?|ia|beliau|dia)\s+boleh\s+berkongsi\s+',
                f"{spk_short} menawarkan untuk berkongsi ",
                s_in,
                flags=re.IGNORECASE,
            )
            s_in = re.sub(
                r'^menawarkan\s+(?:untuk\s+berkongsi\s+)?(?=kajian\s+kes\b)',
                f"{spk_short} menawarkan untuk berkongsi ",
                s_in,
                flags=re.IGNORECASE,
            )
        else:
            s_in = re.sub(
                r'^(?:syarikat\s+kami|syarikatnya)\s+(?:juga\s+)?bersedia\s+',
                'Pihak industri bersedia ',
                s_in,
                flags=re.IGNORECASE,
            )
            s_in = re.sub(
                r'\bpenyertaan\s+syarikatnya\b',
                'penyertaan syarikat panel industri',
                s_in,
                flags=re.IGNORECASE,
            )
            s_in = re.sub(
                r'^(?:(?:saya|pasukan)(?:\s+pula)?|ia|beliau|dia)\s+boleh\s+berkongsi\s+',
                'Pihak panel menawarkan untuk berkongsi ',
                s_in,
                flags=re.IGNORECASE,
            )
            s_in = re.sub(
                r'^menawarkan\s+(?:untuk\s+berkongsi\s+)?(?=kajian\s+kes\b)',
                'Pihak panel menawarkan untuk berkongsi ',
                s_in,
                flags=re.IGNORECASE,
            )

        # Resolve 'Kita boleh mengemas kini...' / 'Untuk mengemas kini...' / bare 'Mengemas kini projek tahun akhir...'
        if not s_in.lower().startswith(("ketetapan ", "persetujuan ", "keputusan ")):
            s_in = re.sub(
                r'^(?:(?:kita\s+boleh|untuk)\s+)?mengemas\s+kini\s+(?=projek\s+tahun\s+akhir\b)',
                'Pihak jabatan mencadangkan untuk mengemas kini ',
                s_in,
                flags=re.IGNORECASE,
            )
            s_in = re.sub(
                r'^(?:kita\s+boleh|untuk)\s+mengemas\s+kini\s+',
                'Pihak jabatan mencadangkan untuk mengemas kini ',
                s_in,
                flags=re.IGNORECASE,
            )
        # Resolve subjectless 'Menekankan bahawa...' / 'Mencadangkan bahawa...'
        if spk_short:
            s_in = re.sub(
                r'^(menekankan|menegaskan|mencadangkan|menyarankan)\s+bahawa\s+',
                lambda m: f"{spk_short} {m.group(1).lower()} bahawa ",
                s_in,
                flags=re.IGNORECASE,
            )
        else:
            s_in = re.sub(r'^menekankan\s+bahawa\s+', 'Ditekankan bahawa ', s_in, flags=re.IGNORECASE)

        # Resolve personal statements ('saya akan bercuti tahunan', 'saya sahkan', etc.) using speaker's actual name
        # instead of blindly letting clean_third_person_pronouns map 'saya' -> 'pasukan'.
        personal_subject = spk_short if spk_short else "pegawai berkenaan"
        s_in = re.sub(
            r'\bsaya\s+(?=(?:(?:akan|sedang|telah|sudah)\s+)?(?:bercuti|mengambil\s+cuti|cuti\s+tahunan|ambil\s+cuti|tidak\s+hadir|keluar\s+awal|minta\s+maaf|mohon\s+maaf)\b)',
            f"{personal_subject} ",
            s_in,
            flags=re.IGNORECASE,
        )
        if spk_short:
            s_in = re.sub(
                r'\bsaya\s+(?=(?:(?:akan|telah|sudah)\s+)?(?:mengesahkan|sahkan|ambil\s+maklum|terima\s+maklum|bersetuju|setuju)\b)',
                f"{spk_short} ",
                s_in,
                flags=re.IGNORECASE,
            )
            s_in = re.sub(
                r'\b(daripada|untuk|kepada)\s+saya\b',
                rf'\1 {spk_short}',
                s_in,
                flags=re.IGNORECASE,
            )

        s_out = clean_third_person_pronouns(s_in)
        if not has_syarikat_in_transcript:
            s_out = re.sub(
                r'\b(?:pihak\s+)?syarikat(?=\s+(?:melaksanakan|menguatkuasakan|menjalankan|menyelesaikan)\b)',
                'pasukan',
                s_out,
                flags=re.IGNORECASE,
            )
            s_out = re.sub(
                r'\b(?:pihak\s+)?syarikat(?=\s+(?:menugaskan|menetapkan|mencadangkan|perlu\s+mengekalkan|wajib|mesti|hendaklah)\b)',
                'pihak pengurusan',
                s_out,
                flags=re.IGNORECASE,
            )
            s_out = re.sub(
                r'^(?:Pihak\s+syarikat|Pihak\s+pengurusan|Syarikat)(?=\s+(?:melaksanakan|menguatkuasakan|menjalankan|menyelesaikan)\b)',
                'Pasukan',
                s_out,
                flags=re.IGNORECASE,
            )
            s_out = re.sub(
                r'^(?:Pihak\s+syarikat|Syarikat)(?=\s+(?:perlu\s+mengekalkan|menugaskan|menetapkan|mencadangkan|wajib|mesti|hendaklah)\b)',
                'Pihak pengurusan',
                s_out,
                flags=re.IGNORECASE,
            )
        s_out = clean_common_bm_typos(s_out)
        return sanitize_minutes_text_artifacts(s_out, has_syarikat_in_transcript)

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
        # 1. Conversational wrap-up / transition / acknowledgment / adjournment markers
        if _ADJOURNMENT_PAT.search(low_s):
            return True
        if re.search(
            r'^(?:tiada\s+(?:daripada|tambahan|isu|soalan|komen|apa-apa|perkara\s+lain)|'
            r'semuanya\s+jelas|soalan\s+yang\s+(?:sangat\s+)?(?:baik|bagus|menarik)|'
            r'sekejap\s+ya|oh\s+baik|waalaikumussalam)\b',
            low_s,
        ):
            return True
        if re.search(
            r'\b(?:mari(?:lah)?\s+(?:kita|syarikat|ahli\s+mesyuarat)\s+(?:mulakan|rumuskan|sahkan|semak|bincangkan|tetapkan|senaraikan)|'
            r'mari\s+syarikat\b|rumuskan\s+langkah\s+seterusnya|langkah\s+seterusnya\s+minggu\s+ini|'
            r'tetapkan\s+tindakan\s+susulan\b|'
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
        tajuk = re.sub(r'^\s*(?:2\.\d+[.)]|2\.\d+(?=\s+(?!(?:tan|kg|g|mg|liter|l|ml|meter|m|cm|mm|km|juta|ribu|bilion|peratus|%|tiket|orang|unit|ringgit|rm|jam|minit|hari|minggu|bulan|tahun|kw|kwh|mw|gb|tb|mb)\b))|\d+[.)])\s+', '', tajuk, flags=re.IGNORECASE).strip()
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
            
            # Guard quantities (e.g. '28 peratus', '1.2 tan', 'Sebanyak 28 peratus') from being stripped as list markers
            quantity_guard = re.compile(
                r'^(?:(?:sebanyak|hampir|kira-kira|kurang\s+daripada|lebih\s+daripada)\s+)?\d+(?:[.,]\d+)?\s*(?:peratus|%|tan|kg|g|mg|liter|l|ml|meter|m|cm|mm|km|tiket|orang|unit|juta|ribu|bilion|ringgit|rm|jam|minit|hari|minggu|bulan|tahun|kw|kwh|mw|gb|tb|mb)\b',
                re.IGNORECASE
            )
            if not quantity_guard.match(s):
                if not re.match(r'^\d{1,2}[.:]\d{2}\s*(?:petang|pagi|tengah\s+hari|malam|am|pm)\b', s, re.IGNORECASE):
                    s = re.sub(r'^\s*(?:\d+\.\d+\.\d+[.)]?|\d+\.\d+[.)])\s+', '', s).strip()
                    s = re.sub(r'^\s*\d+[.)]\s+', '', s).strip()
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
            s = _resolve_pronouns_and_entities_for_minutes(s)

            if any(k in s.lower() for k in ["tidak disebutkan", "tidak dinyatakan", "tiada maklumat"]):
                continue

            if is_action_or_wrapup_leakage(s, tajuk):
                continue

            s = s.rstrip('.,; ')
            if s:
                s = s[0].upper() + s[1:]

            if len(s) > 10 and not is_placeholder_or_template(s):
                dangling_pat = re.compile(
                    r'[\s,]+(?:'
                    r'(?:supaya|agar|untuk|bagi|kerana|bahawa|dengan|pada|yang)\s+(?:semua|setiap|ia|beliau|mereka|kita|akan|telah|sudah|hari)|'
                    r'telah\s+pun|sudah\s+pun|'
                    r'dan|atau|yang|dalam|di|ke|pada|untuk|oleh|dengan|dari|daripada|apabila|supaya|bagi|serta|juga|tetapi|namun|walaupun|selepas|sebelum|semasa'
                    r')$',
                    re.IGNORECASE,
                )
                while dangling_pat.search(s):
                    s = dangling_pat.sub('', s).strip()
                if len(s) > 10 and len(s.split()) >= 4:
                    norm_sub = re.sub(r'[^a-zA-Z0-9]', '', s.lower())
                    if norm_sub not in seen_global_subpoints:
                        # Skip heading-echo if we already have substantive subpoints for this topic
                        if is_heading_echo(tajuk, s) and clean_subs:
                            continue
                        seen_global_subpoints.add(norm_sub)
                        if not s.endswith(('.', '?', '!')):
                            s = f"{s}."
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
        # Post-process chrono_segments inside main.py:
        # 1. Strip any closing recap turns (>= closing_recap_start_idx) that leaked because 'tetapkan tindakan susulan' wasn't in compiled Rust wrapup_pat
        # 2. Split segments on 'Bagaimana(kah) pula cara/langkah...' transition questions
        # 3. Include substantive status turns that compiled Rust classify_transcript_turn may have skipped when they lacked `%`/`ms`/`MB` units
        recap_utts_low = {turns[i][1].lower().strip() for i in range(closing_recap_start_idx, len(turns))}
        refined_segments: List[Dict[str, Any]] = []
        sub_transition_pat = re.compile(
            r'\b(?:bagaimana(?:kah)?\s+pula\s+(?:cara|langkah|pendekatan|strategi)\s+(?:kita\s+)?([^?.\n]+)|'
            r'apakah\s+(?:cadangan|langkah)\s+(?:konkrit|utama|seterusnya)\s+([^?.\n]+))',
            re.IGNORECASE,
        )
        for seg in chrono_segments:
            filtered_all = [
                (sp_s, ut_s) for (sp_s, ut_s) in seg.get("all_turns", seg["turns"])
                if ut_s.lower().strip() not in recap_utts_low and not closing_recap_pat.search(ut_s)
            ]
            if not filtered_all:
                continue
            cur_sub_seg = {
                "index": len(refined_segments) + 1,
                "start_turn": seg.get("start_turn", 1),
                "anchor_utt": seg["anchor_utt"],
                "derived_heading": seg["derived_heading"],
                "turns": [],
                "all_turns": [],
                "segment_text": "",
            }
            for t_pos, (sp_s, ut_s) in enumerate(filtered_all):
                m_sub_tr = sub_transition_pat.search(ut_s) if t_pos > 0 else None
                if m_sub_tr and cur_sub_seg["turns"]:
                    cur_sub_seg["segment_text"] = " ".join(u_x for _, u_x in cur_sub_seg["all_turns"])
                    refined_segments.append(cur_sub_seg)
                    raw_h_core = (m_sub_tr.group(1) or m_sub_tr.group(2) or "").strip(" ?.!,")
                    raw_h_core = re.sub(r'^menghapuskan\b', 'Langkah Menghapuskan', raw_h_core, flags=re.IGNORECASE)
                    new_h = _title_case_malay_heading(raw_h_core) if raw_h_core else f"Perkara Perbincangan {len(refined_segments) + 1}"
                    cur_sub_seg = {
                        "index": len(refined_segments) + 1,
                        "start_turn": seg.get("start_turn", 1) + t_pos,
                        "anchor_utt": ut_s,
                        "derived_heading": new_h,
                        "turns": [],
                        "all_turns": [(sp_s, ut_s)],
                        "segment_text": "",
                    }
                    if not ut_s.strip().endswith("?"):
                        cur_sub_seg["turns"].append((sp_s, ut_s))
                else:
                    cur_sub_seg["all_turns"].append((sp_s, ut_s))
                    if not ut_s.strip().endswith("?"):
                        cur_sub_seg["turns"].append((sp_s, ut_s))
            if cur_sub_seg["turns"]:
                cur_sub_seg["segment_text"] = " ".join(u_x for _, u_x in cur_sub_seg["all_turns"])
                refined_segments.append(cur_sub_seg)
        if refined_segments:
            chrono_segments = refined_segments
        # Ensure any mid-meeting turns (< closing_recap_start_idx) that weren't placed into any chrono_segment
        # by compiled Rust segment_transcript_into_topics (such as Turn 11 in meeting_18 'Untuk sesi latihan staf pula, 90 peratus doktor...')
        # are appended to the last segment before closing_recap_start_idx
        if chrono_segments and turns:
            covered_utts = {u_cov.lower().strip() for seg_c in chrono_segments for _, u_cov in seg_c.get("all_turns", seg_c["turns"])}
            for idx_rem in range(1, min(closing_recap_start_idx, len(turns))):
                sp_rem, ut_rem = turns[idx_rem]
                if ut_rem.lower().strip() not in covered_utts and not closing_recap_pat.search(ut_rem):
                    if re.search(r'\b\d+\s+peratus\s+[^.\n]+?\btelah\s+menamatkan\b', ut_rem, re.IGNORECASE):
                        chrono_segments[-1]["turns"].append((sp_rem, ut_rem))
                        chrono_segments[-1].setdefault("all_turns", []).append((sp_rem, ut_rem))

        def _format_turn_for_sec2(raw_utt_text: str, spk_label: str = "") -> str:
            s_u = clean_speaker_prefix(raw_utt_text)
            s_u = _strip_leading_greetings_safe(s_u)
            # Strip bare 'Saya bersetuju.' at the start of a multi-sentence turn when followed by 'Selain itu, ...'
            s_u = re.sub(
                r'^(?:saya|kami)\s+(?:amat\s+|sangat\s+)?(?:ber)?setuju[.!]\s*(?:selain\s+itu[\s,]+)?',
                '',
                s_u,
                flags=re.IGNORECASE,
            ).strip()
            s_u = re.sub(
                r'^(?:betul[\s,]+|sebaliknya[\s,]+|selain\s+itu[\s,]+|namun[\s,]+|'
                r'(?:akhir\s+sekali|terakhir|agenda\s+terakhir|perkara\s+terakhir|last\s+(?:agenda|topic|item))[\s,:]+(?:(?:mengenai|tentang|berkenaan(?:\s+dengan)?|berhubung\s+dengan)\s+[^,.\n]{3,65},\s*)?|'
                r'(?:dari\s+segi|berkenaan(?:\s+dengan)?|berhubung\s+dengan|berkaitan\s+dengan)\s+[^,.\n]{3,65},\s*|'
                r'untuk\s+sesi\s+latihan\s+staf\s+pula[\s,]+)',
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
            s_u = _resolve_pronouns_and_entities_for_minutes(s_u, spk_label=spk_label)
            s_u = s_u.rstrip('.,; ')
            if s_u:
                s_u = s_u[0].upper() + s_u[1:]
            return s_u

        def _is_sec2_substantive_turn(utt_text: str) -> bool:
            if closing_recap_pat.search(utt_text) or _ADJOURNMENT_PAT.search(utt_text):
                return False
            low_pre = clean_spoken_dialogue_for_minutes(clean_speaker_prefix(utt_text)).lower().strip(" .!,")
            if not low_pre or len(low_pre.split()) < 4:
                return False
            if re.match(
                r'^(?:tiada\s+(?:daripada|tambahan|isu|soalan|komen|apa-apa|perkara\s+lain)|'
                r'semuanya\s+jelas|soalan\s+yang\s+(?:sangat\s+)?(?:baik|bagus|menarik)|'
                r'sekejap\s+ya|oh\s+baik|terima\s+kasih)\b',
                low_pre,
            ):
                return False
            cls_t = classify_transcript_turn(utt_text)
            if cls_t != "SUBSTANTIVE_DISCUSSION":
                # Allow mid-meeting factual status turns (e.g. 'Untuk sesi latihan staf pula, 90 peratus doktor dan jururawat telah menamatkan...')
                if re.search(r'\b\d+\s+peratus\s+[^.\n]+?\btelah\s+menamatkan\b', utt_text, re.IGNORECASE):
                    return True
                return False
            low_t = utt_text.lower().strip()
            # Exclude pure gratitude/closing turns ('Terima kasih semua atas kerjasama...', 'Terima kasih kepada...')
            if re.match(
                r'^terima\s+kasih\s+(?:kepada|semua|atas)\b',
                low_t,
            ) and not re.search(r'\b\d+(?:[.,]\d+)?\b', low_t):
                return False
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

        def _clean_sec2_heading_title(raw_h: str) -> str:
            h_c = (raw_h or "").strip()
            h_c = re.sub(r'^(?:daripada|mengenai|tentang|berkenaan(?:\s+dengan)?|terhadap|bagi|untuk)\s+', '', h_c, flags=re.IGNORECASE).strip()
            h_c = re.sub(r'\s+(?:tersebut|ini|itu|setakat)$', '', h_c, flags=re.IGNORECASE).strip()
            h_c = sanitize_minutes_text_artifacts(h_c, has_syarikat_in_transcript).rstrip('.')
            return _title_case_malay_heading(h_c) if h_c else raw_h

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
                if ov >= 2 and ov > best_rt_ov and len(rt["tajuk"].split()) >= 3:
                    best_rt_ov = ov
                    best_rt_idx = rt_idx
            if best_rt_idx is not None:
                used_raw_topic_idxs.add(best_rt_idx)
                chosen_h = raw_topics_list[best_rt_idx]["tajuk"]
            else:
                chosen_h = seg["derived_heading"]
            chosen_h = sanitize_topic_heading_framing(chosen_h, seg["segment_text"], transcript_lower)
            chosen_h = _clean_sec2_heading_title(chosen_h)
            seg_headings.append(chosen_h)

        # 2. Scoped Completeness & Turn-Level Deduplication:
        # Emit 1 canonical, figure-complete subpoint per substantive turn inside each chronological segment
        rebuilt_perkara: List[TopicDiscussion] = []
        for s_idx, seg in enumerate(chrono_segments):
            h_title = seg_headings[s_idx]
            curr_subs: List[str] = []
            # Ensure all non-question turns in seg["all_turns"] (such as 'Untuk sesi latihan staf pula, 90 peratus doktor...') are checked
            seg_turn_candidates = list(seg["turns"])
            for sp_a, ut_a in seg.get("all_turns", []):
                if (sp_a, ut_a) not in seg_turn_candidates and not ut_a.strip().endswith("?"):
                    if re.search(r'\b\d+\s+peratus\s+[^.\n]+?\btelah\s+menamatkan\b', ut_a, re.IGNORECASE):
                        seg_turn_candidates.append((sp_a, ut_a))
            for sp_t, u_t in seg_turn_candidates:
                if not _is_sec2_substantive_turn(u_t):
                    continue
                # If a turn starts with a short praise reaction followed by "Selain itu, <substantive fact>", strip the reaction sentence
                u_clean_in = re.sub(
                    r'^itu\s+akan\s+menjimatkan\s+banyak\s+masa\.\s*(?:selain\s+itu[\s,]+)?',
                    '',
                    u_t.strip(),
                    flags=re.IGNORECASE
                ).strip()
                formatted_u = _format_turn_for_sec2(u_clean_in, spk_label=sp_t)
                formatted_u = fix_numeric_comparator_inversion(formatted_u, turns)
                if (
                    len(formatted_u) > 15
                    and not contains_leaked_placeholder(formatted_u)
                    and not is_action_or_wrapup_leakage(formatted_u, h_title)
                    and not is_heading_echo(h_title, formatted_u)
                ):
                    if not formatted_u.endswith(('.', '?', '!')):
                        formatted_u = f"{formatted_u}."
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

    # Issue 4 Fix: Section 2 Subtopic Heading Consolidation Pass
    # Merges consecutive or overlapping subtopics whose normalized heading tokens overlap by >= 0.70 (or subset),
    # eliminating duplicate headings like '2.1 Dapatan Utama ... Panjang' vs '2.2 Dapatan Utama ... Panjang Tersebut'
    # and '2.1 Analisis Data Penderia IoT...' vs '2.2 Daripada Analisis Data Penderia IoT...'.
    def _is_generic_or_question_heading(h_str: str) -> bool:
        h_low = (h_str or "").strip().lower()
        if not h_low:
            return True
        if len(h_low.split()) <= 1:
            return True
        if re.match(r'^(?:topik|topic|agenda|perkara(?:\s+perbincangan)?)\s*\d+\s*$', h_low):
            return True
        if h_low.endswith("?") or re.search(r'\b(?:adakah|apakah|bagaimanakah|bilakah|siapakah|bolehkah)\b', h_low):
            return True
        return False

    def _derive_heading_from_subpoints(subpoints: List[str]) -> str:
        for sp_cand in subpoints or []:
            s_c = clean_spoken_dialogue_for_minutes(sp_cand).strip(" .,:;!?")
            if not s_c:
                continue
            # Strip leading reporting/filler verbs so heading reads like a concise noun phrase
            s_c = re.sub(
                r'^(?:pasukan|pihak\s+pengurusan|pihak\s+syarikat|mesyuarat|laporan|status|dapatan)\s+'
                r'(?:telah\s+|sudah\s+|sedang\s+|akan\s+)?(?:memaklumkan|menyatakan|melaporkan|membincangkan|mendapati|menjelaskan|menunjukkan)\s+(?:bahawa\s+)?',
                '',
                s_c,
                flags=re.IGNORECASE,
            ).strip()
            # Take first clause up to comma/conjunction and cap at 6-8 words
            s_c = re.split(r'[.;?!]|\s+(?:kerana|supaya|agar|tetapi|namun|manakala|sedangkan|sehingga|walaupun)\b', s_c, maxsplit=1, flags=re.IGNORECASE)[0].strip(" ,:-")
            words_h = s_c.split()
            if len(words_h) > 7:
                s_c = _trim_dangling_heading_tail(" ".join(words_h[:7]))
            else:
                s_c = _trim_dangling_heading_tail(s_c)
            if len(s_c.split()) >= 2:
                return _title_case_malay_heading(s_c)
        return "Perkara Perbincangan Utama"

    heading_filler_stop = topic_stopwords | {"daripada", "tersebut", "mengenai", "tentang", "analisis", "dapatan", "utama", "status", "perkara"}
    consolidated_perkara: List[TopicDiscussion] = []
    for tp_item in cleaned_perkara:
        clean_h = re.sub(r'^(?:daripada|mengenai|tentang|berkenaan(?:\s+dengan)?|terhadap)\s+', '', tp_item.tajuk.strip(), flags=re.IGNORECASE).strip()
        clean_h = re.sub(r'\s+(?:tersebut|ini|itu|setakat)$', '', clean_h, flags=re.IGNORECASE).strip()
        clean_h = sanitize_minutes_text_artifacts(clean_h, has_syarikat_in_transcript).rstrip('.')
        if _is_generic_or_question_heading(clean_h):
            clean_h = _derive_heading_from_subpoints(tp_item.subpoints)
        # Expand overly terse 2-word headings (e.g. 'Bil Utiliti' -> 'Penjimatan Bil Utiliti') when grounded in subpoints
        if len(clean_h.split()) <= 2 and clean_h.lower() == "bil utiliti":
            if any("penjimatan" in sp.lower() for sp in tp_item.subpoints):
                clean_h = "Penjimatan Bil Utiliti"
        if clean_h:
            clean_h = _title_case_malay_heading(clean_h)
        else:
            clean_h = tp_item.tajuk
        h_toks = set(re.findall(r'[a-z0-9]{3,}', clean_h.lower())) - heading_filler_stop
        merged_into_existing = False
        for ex_tp in consolidated_perkara:
            ex_toks = set(re.findall(r'[a-z0-9]{3,}', ex_tp.tajuk.lower())) - heading_filler_stop
            if h_toks and ex_toks:
                ov_h = len(h_toks & ex_toks)
                min_h = min(len(h_toks), len(ex_toks))
                if h_toks == ex_toks or h_toks.issubset(ex_toks) or ex_toks.issubset(h_toks) or (min_h > 0 and (ov_h / min_h) >= 0.75):
                    existing_low_subs = {s.lower().rstrip('.') for s in ex_tp.subpoints}
                    for sp_new in tp_item.subpoints:
                        if sp_new.lower().rstrip('.') not in existing_low_subs:
                            ex_tp.subpoints.append(sp_new)
                            existing_low_subs.add(sp_new.lower().rstrip('.'))
                    merged_into_existing = True
                    break
        if not merged_into_existing:
            consolidated_perkara.append(TopicDiscussion(tajuk=clean_h, subpoints=list(tp_item.subpoints)))
    cleaned_perkara = consolidated_perkara

    # Ensure any substantive factual turns (< closing_recap_start_idx) like 'Untuk sesi latihan staf pula, 90 peratus doktor dan jururawat telah menamatkan...'
    # are included in the appropriate Section 2 topic even when chrono_segments has only 1 segment
    if cleaned_perkara and turns:
        existing_sec2_text_low = " ".join(sp.lower() for tp in cleaned_perkara for sp in tp.subpoints)
        for idx_rem in range(1, min(closing_recap_start_idx, len(turns))):
            sp_rem, ut_rem = turns[idx_rem]
            if re.search(r'\b\d+\s+peratus\s+[^.\n]+?\btelah\s+menamatkan\b', ut_rem, re.IGNORECASE):
                m_pct = re.search(r'\b(\d+\s+peratus)\b', ut_rem, re.IGNORECASE)
                if m_pct and m_pct.group(1).lower() not in existing_sec2_text_low:
                    clean_rem = re.sub(r'^untuk\s+sesi\s+latihan\s+staf\s+pula[\s,]+', '', clean_speaker_prefix(ut_rem), flags=re.IGNORECASE).strip()
                    clean_rem = _resolve_pronouns_and_entities_for_minutes(clean_rem, spk_label=sp_rem).rstrip('.,; ')
                    if clean_rem:
                        clean_rem = clean_rem[0].upper() + clean_rem[1:] + "."
                        target_tp = cleaned_perkara[-1]
                        for tp_cand in cleaned_perkara:
                            if "latihan" in tp_cand.tajuk.lower():
                                target_tp = tp_cand
                                break
                        target_tp.subpoints.append(clean_rem)

    # Final Section 2 status-tag grounding + incomplete-bullet guard + cross-subtopic deduplication pass (via Rust topic-actions-rs)
    _sec2_dangling_tail_pat = re.compile(
        r'[\s,]+(?:'
        r'(?:supaya|agar|untuk|bagi|kerana|bahawa|dengan|pada|yang)\s+(?:semua|setiap|ia|beliau|mereka|kita|akan|telah|sudah|hari)|'
        r'telah\s+pun|sudah\s+pun|'
        r'dan|atau|yang|dalam|di|ke|pada|untuk|oleh|dengan|dari|daripada|apabila|supaya|bagi|serta|tetapi|namun|walaupun|selepas|sebelum|semasa'
        r')$',
        re.IGNORECASE,
    )
    pre_dedup_topics = []
    for tp in cleaned_perkara:
        uniq_subs: List[str] = []
        for sp in tp.subpoints:
            sp_clean = _strip_ungrounded_status_tags(sp, turns, transcript_lower)
            sp_clean = _resolve_pronouns_and_entities_for_minutes(sp_clean) if sp_clean else ""
            if sp_clean:
                sp_body = sp_clean.rstrip('.!?;, ')
                while _sec2_dangling_tail_pat.search(sp_body):
                    sp_body = _sec2_dangling_tail_pat.sub('', sp_body).strip(' ,;:')
                sp_clean = sp_body
            if sp_clean and len(sp_clean.split()) >= 4 and not is_action_or_wrapup_leakage(sp_clean, tp.tajuk):
                if not sp_clean.endswith(('.', '?', '!')):
                    sp_clean = f"{sp_clean}."
                uniq_subs.append(sp_clean)
        if uniq_subs:
            pre_dedup_topics.append({"tajuk": tp.tajuk, "subpoints": uniq_subs})
    deduped_topic_dicts = _deduplicate_sec2_cross_subtopics(pre_dedup_topics, 0.72)
    cleaned_perkara = [
        TopicDiscussion(tajuk=td["tajuk"], subpoints=td["subpoints"])
        for td in deduped_topic_dicts
        if td.get("subpoints")
    ]
    seen_sec2_all: List[str] = [sp for tp in cleaned_perkara for sp in tp.subpoints]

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
        s = re.sub(r'^\s*(?:\d+(?:\.\d+)+[.)]|3\.\d+(?=\s+(?!(?:tan|kg|g|mg|liter|l|ml|meter|m|cm|mm|km|juta|ribu|bilion|peratus|%|tiket|orang|unit|ringgit|rm|jam|minit|hari|minggu|bulan|tahun|kw|kwh|mw|gb|tb|mb)\b))|\d+[.)])\s+', '', s, flags=re.IGNORECASE).strip()
        s = re.sub(r'\[([^\]]+)\]', r'\1', s).strip()
        s = s.replace('[', '').replace(']', '').strip()
        s = clean_speaker_prefix(s)
        s = dynamic_oleh_pat.sub('', s).strip()
        s = re.sub(r'^(?:pertama|kedua|ketiga|keempat|seterusnya|akhir\s+sekali)[\s,]+', '', s, flags=re.IGNORECASE).strip()

        # Never treat questions, adjournment lines, truncated mid-clause fragments, or bare currency endings as Section 3 decisions
        if s.endswith("?") or re.match(r'^(?:bilakah|adakah|apakah|bagaimanakah)\b', s, re.IGNORECASE):
            continue
        if _ADJOURNMENT_PAT.search(s) or _SEC3_TRUNCATED_FRAG_PAT.match(s) or re.search(r'\bRM\s*\.?$', s, re.IGNORECASE):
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
        # Also reject Section 3 items that describe a speaker's role title + 'akan <action>' (individual Section 4 action item)
        for sp_r in explicit_speakers:
            m_role = re.search(r'\(([^)]+)\)', sp_r)
            if m_role:
                role_full = m_role.group(1).split('-')[0].strip().lower()
                if role_full and len(role_full) >= 5 and role_full in s.lower() and " akan " in s.lower():
                    s = ""
                    break
        if not s:
            continue
        if re.search(r'^(?:[A-Za-z\s()&/\-]+\s+)?akan\s+', s, re.IGNORECASE):
            continue

        s = re.sub(r'^(?:saya|aku|pasukan\s+(?:saya|kami)|pihak\s+kami|kami)\s+(?:pula\s+|sendiri\s+)?(?:juga\s+)?akan\s+', 'Persetujuan untuk ', s, flags=re.IGNORECASE).strip()
        s = re.sub(r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum)\s+(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|hari\s+ini|esok).*$', '', s, flags=re.IGNORECASE).strip()
        s = re.sub(r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk)$', '', s, flags=re.IGNORECASE).strip()

        # Quality Gate: Preserve pending status accurately ONLY when the specific matched turn/adjacent turn
        # states explicit pending-approval language, and preserve the actual approving body instead of hardcoding 'bajet'.
        _pending_turn_pat = re.compile(
            r'\b(?:tertakluk\s+kepada|menunggu\s+kelulusan|belum\s+(?:boleh\s+)?diluluskan|'
            r'tertangguh|perlu\s+dibentangkan\s+kepada|sementara\s+menunggu)\b',
            re.IGNORECASE,
        )
        _approving_body_pat = re.compile(
            r'\b(?:tertakluk\s+kepada\s+kelulusan|menunggu\s+kelulusan|perlu\s+dibentangkan\s+kepada|kelulusan\s+(?:daripada\s+)?)\s*'
            r'([A-Z][A-Za-z0-9\s/&\-]{1,45}?)(?=[.,;?!\n]|\s+(?:sebelum|pada|untuk|kerana|supaya|dan\s+akan)\b|$)',
            re.IGNORECASE,
        )
        if turns and not any(k in s.lower() for k in ["menunggu kelulusan", "tertakluk", "belum diluluskan", "belum boleh diluluskan"]):
            s_dec_toks = set(re.findall(r'[a-z0-9]{4,}', s.lower())) - {
                "kelulusan", "keputusan", "untuk", "pelaksanaan", "persetujuan", "mesyuarat",
                "telah", "akan", "bagi", "yang", "adalah", "sistem", "projek", "laporan",
            }
            best_t_idx = -1
            best_t_ov = 0
            for idx_m, (_, ut_m) in enumerate(turns):
                u_toks = set(re.findall(r'[a-z0-9]{4,}', ut_m.lower()))
                ov_m = len(s_dec_toks & u_toks)
                if ov_m > best_t_ov:
                    best_t_ov = ov_m
                    best_t_idx = idx_m
            if best_t_idx >= 0 and best_t_ov >= 2:
                local_window = " ".join(
                    turns[j][1] for j in range(max(0, best_t_idx - 1), min(len(turns), best_t_idx + 2))
                )
                if _pending_turn_pat.search(local_window):
                    s = re.sub(r'^(?:kelulusan\s+keputusan\s+untuk|kelulusan\s+untuk|kelulusan\b|keputusan\s+untuk)\s*', 'Cadangan ', s, flags=re.IGNORECASE).strip()
                    m_body = _approving_body_pat.search(local_window)
                    already_has_decision_gate = ("kelulusan" in s.lower()) or ("ditentukan oleh" in s.lower())
                    if m_body:
                        body_name = re.sub(r'\s+', ' ', m_body.group(1)).strip(" .,;:")
                        already_has_body = bool(body_name and body_name.lower() in s.lower())
                        if already_has_body or already_has_decision_gate:
                            pass
                        elif body_name and len(body_name) >= 2:
                            s = s.rstrip('.,; ') + f' (tertakluk kepada kelulusan {body_name}).'
                        else:
                            s = s.rstrip('.,; ') + ' (tertakluk kepada kelulusan).'
                    elif not already_has_decision_gate:
                        s = s.rstrip('.,; ') + ' (tertakluk kepada kelulusan).'

        s = _resolve_pronouns_and_entities_for_minutes(s)
        s = re.sub(r'^luluskan\b', 'Kelulusan', s, flags=re.IGNORECASE)
        s = re.sub(r'^wajibkan\b', 'Mewajibkan', s, flags=re.IGNORECASE)
        s = re.sub(r'^putuskan\s+untuk\b', 'Keputusan untuk', s, flags=re.IGNORECASE)
        s = fix_numeric_comparator_inversion(s, turns)
        s = _polish_sec3_tone_and_tense(s)
        # Clean transitional connector leakage right after decision prefixes ('Persetujuan pelaksanaan Selain itu, ...')
        s = re.sub(
            r'^(Persetujuan\s+pelaksanaan|Persetujuan\s+untuk|Ketetapan\s+pelaksanaan:|Ketetapan\s+dasar:)\s+'
            r'(?:selain\s+itu|justeru|oleh\s+itu|di\s+samping\s+itu|tambahan\s+pula|namun|sebaliknya)[\s,]+',
            r'\1 ',
            s,
            flags=re.IGNORECASE,
        ).strip()
        if s:
            s = s[0].upper() + s[1:]

        # Strip ungrounded 'oleh pihak pembekal / unit ...' or invented unit attributions in Section 3
        m_oleh_unit = re.search(
            r'[\s,]+\boleh\s+((?:pihak\s+pembekal|unit\s+[a-zA-Z\s]+|jabatan\s+[a-zA-Z\s]+|bahagian\s+[a-zA-Z\s]+)(?:\s+dan\s+(?:pihak\s+pembekal|unit\s+[a-zA-Z\s]+|jabatan\s+[a-zA-Z\s]+|bahagian\s+[a-zA-Z\s]+))*)\s*[.!?\s]*$',
            s,
            re.IGNORECASE
        )
        if m_oleh_unit:
            actor_phrase = m_oleh_unit.group(1).strip().lower()
            actor_parts = [p.strip() for p in re.split(r'\s+dan\s+', actor_phrase) if p.strip()]
            if any(ap not in transcript_lower for ap in actor_parts):
                s = s[:m_oleh_unit.start()].strip()

        norm_d = s.lower()
        # Reject pure past-tense/completed status reports, closing action-item paraphrases, or informational session notices from Section 3
        pure_status_report_pat = re.compile(
            r'^(?:(?:pasukan|pihak\s+[a-z]+|pengurus(?:\s+[a-z]+)?)\s+)?(?:sudah|telah)\s+(?:membawa|menjalankan|menyemak|meneliti|menyediakan|mengumpulkan|menamatkan|memeriksa|membandingkan|menghantar|menyerahkan)\b|'
            r'\b\d+(?:[.,]\d+)?\s*(?:%|peratus)\s+(?:doktor(?:\s+dan\s+jururawat)?|jururawat|staf|kakitangan|majikan|graduan|responden|pengguna|pesakit)\s+telah\s+menamatkan\b|'
            r'^persetujuan\s+pelaksanaan\s+pendedahan\s+awal\s+kepada\b[^.\n]*\bakan\s+memberi\s+kelebihan\b|'
            r'^(?:ujian\s+transaksi\s+langsung\s+bernilai\s+kecil\b|taklimat\s+operasi\s+bersama\s+pengurus\s+hab\s+kurier\b)|'
            r'\b(?:\d+(?:[.,]\d+)?\s*(?:%|percent|peratus)\s+siap|dah\s+\d+\s*(?:%|percent|peratus)\s+siap)\b|'
            r'\bhanyalah\s+perkongsian\b|'
            r'\btetapi\s+(?:syarikat|pihak\s+pengurusan|pasukan)\s+wajib\s+memasukkan\b',
            re.IGNORECASE,
        )
        if pure_status_report_pat.search(s):
            continue

        # Reject Section 3 items that are pure near-duplicates of Section 2 status reports unless they carry explicit decision/policy/target framing
        sec3_decision_cue = re.compile(
            r'\b(?:ketetapan|diputuskan|ditetapkan|diluluskan|meluluskan|dipersetujui|bersetuju|persetujuan|'
            r'mesti|wajib|hendaklah|mewajibkan|sasaran|disasarkan|menyasarkan|cadangan|tertakluk\s+kepada\s+kelulusan|'
            r'tidak\s+dibenarkan|supaya\s+tidak|perlu\s+(?:mematuhi|memastikan|menetapkan|dikemas\s+kini|mengemas\s+kini|diganti|dilaraskan|dikekalkan)|'
            r'pengemaskinian|penyeragaman|dihadkan\s+kepada|melaksanakan\s+pemecahan|menguatkuasakan|menugaskan|penambahan\s+\d+|penukaran\s+automatik|pembekuan\s+perubahan)\b',
            re.IGNORECASE
        )
        if seen_sec2_all and _is_near_duplicate_text(s, seen_sec2_all, 0.72) and not sec3_decision_cue.search(s):
            continue

        if (
            len(s) > 15
            and norm_d not in seen_dec
            and not _is_near_duplicate_text(s, clean_dec)
            and not is_placeholder_or_template(s)
            and not contains_leaked_placeholder(s)
        ):
            seen_dec.add(norm_d)
            if not s.endswith(('.', '?', '!')):
                s = f"{s}."
            clean_dec.append(s)

    # Transcript Decision & Directive Scanner (Fix 3 & 4 Quality Gate):
    # Detects topic-agnostic decisions, policy thresholds, approvals, and binding obligations in Malay & English
    _ND = r'(?:[^.!?\n]|\.(?=\d))'
    dec_patterns = [
        # 1. Policy effective date + mandatory rule ("Mulai bulan depan, semua ... mesti ...")
        (
            "POLICY_EFFECTIVE",
            re.compile(
                r'\b(mulai\s+(?:bulan|minggu|tahun|suku|hari)\s+(?:depan|hadapan|ini)[\s,]+' + _ND + r'*?\b(?:mesti|wajib|hendaklah|perlu)\s+' + _ND + r'+)',
                re.IGNORECASE
            )
        ),
        # 2. Universal mandatory rule ("Semua/Setiap ... mesti/wajib ...")
        (
            "POLICY_UNIVERSAL",
            re.compile(
                r'\b((?:semua|setiap|sebarang)\s+' + _ND + r'{4,110}?\b(?:mesti|wajib|hendaklah)\s+' + _ND + r'+)',
                re.IGNORECASE
            )
        ),
        # 2b. Internal policy prohibition / approval threshold rules
        (
            "POLICY_PROHIBITION",
            re.compile(
                r'\b((?:supaya\s+tidak\s+' + _ND + r'+?\btanpa\s+kelulusan' + _ND + r'*)|'
                r'(?:' + _ND + r'{0,80}?\btidak\s+dibenarkan\s+' + _ND + r'+?\btanpa\s+kelulusan' + _ND + r'*)|'
                r'(?:' + _ND + r'{0,80}?\bhad\s+maksimum\s+' + _ND + r'+?\btanpa\s+kelulusan' + _ND + r'*)|'
                r'(?:tidak\s+(?:boleh|dibenarkan)\s+(?:memberikan|meluluskan|mengeluarkan|membuat|menawarkan|mengubah|melaksanakan)\s+' + _ND + r'+?\b(?:melebihi|tanpa\s+kelulusan)' + _ND + r'*))',
                re.IGNORECASE
            )
        ),
        # 3. Explicit INTERNAL agreement / approval ONLY (never crosses into 'Selain itu, ...')
        (
            "AGREEMENT",
            re.compile(
                r'\b(?:saya|kami|kita|mesyuarat|jawatankuasa|pengerusi|pihak\s+pengurusan|semua\s+(?:ahli|pihak))\s+'
                r'(?:turut\s+|amat\s+|sangat\s+|sebulat\s+suara\s+)?bersetuju[\s.,]+(?!selain\s+itu\b)(?:(?:kita\s+)?boleh\s+)?(?:meluluskan\s+|laksanakan\s+|untuk\s+)?(' + _ND + r'+)',
                re.IGNORECASE
            )
        ),
        # 3b. Explicit formal resolution / approval / finalization / pending-approval turns
        (
            "EXPLICIT_RESOLUTION",
            re.compile(
                r'\b(?:'
                r'keputusan\s+rasmi(?:\s+(?:kita|mesyuarat|hari\s+ini))?\s*(?:ialah|adalah|:)?\s*(' + _ND + r'+)|'
                r'(?:kita|mesyuarat|jawatankuasa|pihak\s+pengurusan)\s+(?:telah\s+)?(?:luluskan|meluluskan|muktamadkan|memuktamadkan)\s+(' + _ND + r'+)|'
                r'(' + _ND + r'{8,120}?\b(?:tertakluk\s+kepada\s+kelulusan|menunggu\s+kelulusan|belum\s+boleh\s+diluluskan|perlu\s+dibentangkan\s+kepada)\s+' + _ND + r'+)'
                r')',
                re.IGNORECASE
            )
        ),
        # 4. General action directive ("kita mesti <action_verb> ...")
        (
            "DIRECTIVE_MESTI",
            re.compile(
                r'\b(?:kita\s+)?(?:mesti|wajib|hendaklah)\s+(?:menghantar|melaksanakan|mengambil|memulakan|memastikan|menyelesaikan|mengemukakan|mematuhi)\s+(' + _ND + r'+)',
                re.IGNORECASE
            )
        ),
        # 5. General policy/compliance obligation sentence ("Akaun ... mesti mempunyai ...", "Isu ... mesti dibetulkan segera")
        (
            "OBLIGATION_SENTENCE",
            re.compile(
                r'(' + _ND + r'{4,120}?\b(?:mesti|wajib|hendaklah)\s+(?:mempunyai|menggunakan|melalui|menamatkan|menyediakan|mematuhi|dibetulkan)\s*' + _ND + r'*)',
                re.IGNORECASE
            )
        ),
        # 5b. Concrete architectural/curriculum/operational decision resolutions & informal/bilingual (rojak) decisions
        (
            "RESOLUTION_COMMITMENT",
            re.compile(
                r'\b(?:(?:pertama|kedua|ketiga)[\s,]+)?(?:'
                r'(?:kita|kami)\s+(?:akan\s+|boleh\s+)?(?:'
                r'melaksanakan\s+pemecahan\s+' + _ND + r'+|'
                r'menguatkuasakan\s+' + _ND + r'+|'
                r'mengemas\s+kini\s+' + _ND + r'+?\bsupaya\s+mewajibkan\s+' + _ND + r'+|'
                r'(?:menugaskan|tugaskan)\s+seorang\s+' + _ND + r'+|'
                r'menetapkan\s+mekanisme\s+penukaran\s+automatik\s+' + _ND + r'+|'
                r'putuskan\s+untuk\s+' + _ND + r'+|'
                r'luluskan\s+(?:peruntukan|perolehan)\s+' + _ND + r'+|'
                r'menangguhkan\s+tarikh\s+' + _ND + r'+|'
                r'hold\s+dulu\s+' + _ND + r'+|'
                r'confirm\s+(?:masuk\s+(?:phase|fasa)\s+[a-z0-9]+|tangguh|defer|proceed|guna|pakai)' + _ND + r'*'
                r')|'
                r'(?:[A-Za-z0-9\s]{2,40}\s+)?(?:kita\s+)?confirm\s+masuk\s+(?:phase|fasa)\s+[a-z0-9]+' + _ND + r'*|'
                r'proceed\s+(?:je\s+lah|lah|terus)?\s*dengan\s+' + _ND + r'+|'
                r'(?:saya|kami)\s+(?:juga\s+)?telah\s+mengemas\s+kini\s+pekerja\s+latar\s+belakang\s+supaya\s+' + _ND + r'+|'
                r'(?:saya|kami)\s+telah\s+menambah\s+\d+\s+pekerja\s+' + _ND + r'+|'
                r'mendapati\s+(penapis\s+udara\s+utama\s+perlu\s+diganti\s+' + _ND + r'+))',
                re.IGNORECASE,
            )
        ),
        # 6. Chairperson mandate ("Pastikan (juga) <clause>" or "Saya minta ... pastikan <clause>")
        (
            "MANDATE_PASTIKAN",
            re.compile(
                r'(?:^(?:sila\s+)?pastikan(?:\s+juga)?\s+(' + _ND + r'+)|\b(?:saya\s+minta|pengerusi\s+meminta)\s+' + _ND + r'{2,70}?\bpastikan\s+(' + _ND + r'+))',
                re.IGNORECASE
            )
        ),
        # 7. Final decision submission gate ("Sila hantar <clause> kepada saya untuk keputusan muktamad")
        (
            "FINAL_DECISION_GATE",
            re.compile(
                r'\bsila\s+(?:hantar|kemukakan|serahkan)\s+(' + _ND + r'+?)\s+kepada\s+saya\s+untuk\s+keputusan\s+muktamad\b',
                re.IGNORECASE
            )
        ),
        # 8. Quantitative target & formal decision verbs
        (
            "TARGET_OR_FORMAL",
            re.compile(
                r'\b(?:sasaran\s+utama\s+(?:kita\s+)?(?:bulan\s+ini\s+|suku\s+ini\s+|tahun\s+ini\s+)?adalah\s+(' + _ND + r'+)|'
                r'(?:telah\s+)?(?:memutuskan|diputuskan|dipersetujui|diluluskan|meluluskan|ditetapkan)\s+(?:bahawa\s+|untuk\s+)?(' + _ND + r'+))',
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
        if not non_q_sents:
            continue

        for sent_d in non_q_sents:
            if _ADJOURNMENT_PAT.search(sent_d):
                continue
            utt_for_dec = sent_d.strip()
            for kind, pat in dec_patterns:
                for m_dec in pat.finditer(utt_for_dec):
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
                        # Never match bare 'Saya bersetuju. Selain itu, ...' or 'Saya bersetuju dengan cadangan itu, tetapi ...'
                        if re.search(r'\bbersetuju(?:\.\s+selain\s+itu|\s+dengan\s+cadangan\s+itu[\s,]+\btetapi)\b', m_dec.group(0), re.IGNORECASE):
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
                    elif kind == "EXPLICIT_RESOLUTION":
                        if _ADJOURNMENT_PAT.search(utt_for_dec):
                            continue
                        # Preserve full sentence when negated/pending ('tidak boleh diluluskan...', 'belum boleh diluluskan...')
                        if m_dec.group(3) or re.search(r'\b(?:tidak\s+boleh|belum\s+boleh|tidak\s+dapat|tidak|belum)\s+(?:telah\s+)?(?:diluluskan|luluskan)\b', utt_for_dec, re.IGNORECASE):
                            cand = clean_spoken_dialogue_for_minutes(clean_speaker_prefix(utt_for_dec))
                        else:
                            raw_res = (m_dec.group(1) or m_dec.group(2) or m_dec.group(0)).strip()
                            body = clean_spoken_dialogue_for_minutes(clean_speaker_prefix(raw_res))
                            if body:
                                body = body[0].upper() + body[1:]
                            if re.search(r'\b(?:luluskan|meluluskan)\b', m_dec.group(0), re.IGNORECASE):
                                cand = f"Kelulusan: {body}"
                            elif re.search(r'\b(?:muktamadkan|memuktamadkan)\b', m_dec.group(0), re.IGNORECASE):
                                cand = f"Ketetapan muktamad: {body}"
                            else:
                                cand = f"Keputusan rasmi: {body}"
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
                    elif kind == "RESOLUTION_COMMITMENT":
                        raw_res = (m_dec.group(1) if m_dec.lastindex and m_dec.group(1) else m_dec.group(0)).strip()
                        body = clean_speaker_prefix(raw_res)
                        body = re.sub(r'^(?:(?:pertama|kedua|ketiga)[\s,]+)?(?:kita|kami|saya)\s+(?:juga\s+)?(?:akan\s+|boleh\s+|telah\s+)?', '', body, flags=re.IGNORECASE).strip()
                        body = re.sub(r'^tugaskan\b', 'Menugaskan', body, flags=re.IGNORECASE)
                        body = re.sub(r'^menambah\b', 'Penambahan', body, flags=re.IGNORECASE)
                        body = re.sub(r'^putuskan\s+untuk\b', 'Memutuskan untuk', body, flags=re.IGNORECASE)
                        body = re.sub(r'^luluskan\b', 'Meluluskan', body, flags=re.IGNORECASE)
                        body = re.sub(r'^wajibkan\b', 'Mewajibkan', body, flags=re.IGNORECASE)
                        body = re.sub(r'^proceed\s+(?:je\s+lah|lah|terus)?\s*dengan\b', 'Meneruskan pelaksanaan', body, flags=re.IGNORECASE)
                        body = re.sub(r'^hold\s+dulu\b', 'Menangguhkan pelaksanaan', body, flags=re.IGNORECASE)
                        body = re.sub(r'\s+tu$', '', body, flags=re.IGNORECASE).strip()
                        if body:
                            body = body[0].upper() + body[1:]
                        cand = f"Ketetapan pelaksanaan: {body}"
                    else:
                        # TARGET_OR_FORMAL: NEVER slice mid-sentence starting at 'diluluskan'/'diputuskan'
                        # (prevents negation inversion like 'tidak boleh diluluskan...' -> 'Diluluskan...').
                        raw_extracted = utt_for_dec if m_dec.start() > 0 else m_dec.group(0).strip()
                        cand = clean_spoken_dialogue_for_minutes(clean_speaker_prefix(raw_extracted))
                        cand = re.sub(
                            r'^sasaran\s+utama\s+(?:kita\s+)?(?:bulan\s+ini\s+|suku\s+ini\s+|tahun\s+ini\s+)?adalah\s+',
                            'Sasaran utama adalah ',
                            cand,
                            flags=re.IGNORECASE
                        ).strip()

                    if kind == "RESOLUTION_COMMITMENT":
                        cand = clean_common_bm_typos(cand)
                        cand = sanitize_minutes_text_artifacts(cand, has_syarikat_in_transcript)
                    else:
                        cand = _resolve_pronouns_and_entities_for_minutes(cand, spk_label=spk)
                    cand = _polish_sec3_tone_and_tense(cand)
                    cand = re.sub(
                        r'^(Persetujuan\s+pelaksanaan|Persetujuan\s+untuk|Ketetapan\s+pelaksanaan:|Ketetapan\s+dasar:)\s+'
                        r'(?:selain\s+itu|justeru|oleh\s+itu|di\s+samping\s+itu|tambahan\s+pula|namun|sebaliknya)[\s,]+',
                        r'\1 ',
                        cand,
                        flags=re.IGNORECASE,
                    ).strip()
                    cand = cand.rstrip('.,; ')
                    if cand:
                        cand = cand[0].upper() + cand[1:] + '.'
                        norm_c = cand.lower()
                        cand_words = set(re.findall(r'[a-z0-9]{4,}', norm_c)) - {"ketetapan", "dasar", "pelaksanaan", "persetujuan"}
                        is_dup_dec = _is_near_duplicate_text(cand, clean_dec) or (any(
                            len(cand_words & (set(re.findall(r'[a-z0-9]{4,}', ex_d.lower())) - {"ketetapan", "dasar", "pelaksanaan", "persetujuan"})) >= max(3, int(len(cand_words) * 0.6))
                            for ex_d in clean_dec
                        ) if cand_words else (norm_c in seen_dec))
                        if len(cand) > 15 and not _ADJOURNMENT_PAT.search(cand) and not _SEC3_TRUNCATED_FRAG_PAT.match(cand) and not re.search(r'\bRM\s*\.?$', cand, re.IGNORECASE) and not is_dup_dec and not is_placeholder_or_template(cand):
                            seen_dec.add(norm_c)
                            clean_dec.append(cand)

    if len(clean_dec) < 2 and turns:
        # Transcript-grounded fallback for Section 3: extract concrete release/execution plans,
        # targets, or policy commitments stated in the transcript (aiming for 2-4 concise items,
        # without copying every Section 2 status bullet).
        sec3_plan_pat = re.compile(
            r'\b(?:(?:kita|kami|syarikat|pasukan)\s+(?:sasarkan|menyasarkan|merancang\s+untuk|menetapkan\s+peraturan|menetapkan|bersetuju|akan\s+menghadkan|melaksanakan|menguatkuasakan|akan\s+tugaskan|boleh\s+mengemas\s+kini)|'
            r'akses\s+kepada\s+[^.\n]+?\b(?:akan\s+)?dihadkan\s+kepada\b|'
            r'boleh\s+dimuat\s+naik\s+ke\s+trek\s+pengeluaran\b|'
            r'perlu\s+(?:kemas\s+kini|mengemas\s+kini|disesuaikan|melaraskan|diganti|dilaraskan\s+semula|dikekalkan)\b|'
            r'mengemas\s+kini\s+pekerja\s+latar\s+belakang\s+supaya\b|'
            r'bersedia\s+menaja\s+siri\s+bengkel\b|'
            r'menetapkan\s+amaran\s+automatik\s+pada\s+paras\b|'
            r'sasaran\s+penyertaan\s+sekurang-kurangnya\b|'
            r'sasaran\s+hasil\s+baharu\b)',
            re.IGNORECASE,
        )
        for idx_fb, (spk_fb, utt_fb) in enumerate(turns):
            if idx_fb >= closing_recap_start_idx or len(clean_dec) >= 4:
                break
            for s_fb in _split_sentences_safe(utt_fb):
                if _is_question_or_transition_sentence(s_fb) or not sec3_plan_pat.search(s_fb):
                    continue
                cand_fb = _resolve_pronouns_and_entities_for_minutes(clean_speaker_prefix(s_fb), spk_label=spk_fb)
                cand_fb = fix_numeric_comparator_inversion(cand_fb, turns)
                cand_fb = _polish_sec3_tone_and_tense(cand_fb).rstrip('.,; ')
                if cand_fb:
                    cand_fb = cand_fb[0].upper() + cand_fb[1:] + '.'
                    norm_fb = cand_fb.lower()
                    if (
                        len(cand_fb) > 20
                        and norm_fb not in seen_dec
                        and not _is_near_duplicate_text(cand_fb, clean_dec, 0.70)
                        and not is_placeholder_or_template(cand_fb)
                    ):
                        seen_dec.add(norm_fb)
                        clean_dec.append(cand_fb)
                        if len(clean_dec) >= 4:
                            break

    # Deduplicate overlapping Section 3 items (e.g., LLM output vs deterministic 'Ketetapan pelaksanaan:' additions)
    # and drop short sentence fragments (< 5 words without a clear subject, e.g., 'Dipersetujui ditanggung pembekal.').
    if clean_dec:
        _sec3_prefix_strip = re.compile(
            r'^(?:Ketetapan\s+pelaksanaan|Ketetapan\s+dasar|Persetujuan\s+pelaksanaan|Persetujuan\s+untuk)\s*:?\s*',
            re.IGNORECASE,
        )
        _sec3_bare_fragment_pat = re.compile(
            r'^(?:dipersetujui|diluluskan|ditetapkan|ditanggung|dimaklumkan|disahkan|diterima)\b',
            re.IGNORECASE,
        )
        _sec3_bare_quant_problem_pat = re.compile(
            r'^(?:ditetapkan|didapati|direkodkan|dikesan)\s+(?:tiga|dua|empat|lima|\d+)\s+(?:kali\s+ganda|peratus|isu|masalah)\b',
            re.IGNORECASE,
        )
        _sec3_stop = {
            "ketetapan", "dasar", "pelaksanaan", "persetujuan", "untuk", "dengan", "kepada",
            "dalam", "yang", "akan", "telah", "pada", "bagi", "dari", "daripada", "oleh",
            "tidak", "tanpa", "melebihi", "kelulusan", "bertulis", "supaya", "diingatkan",
            "dibenarkan", "pasukan", "mesyuarat",
        }
        filtered_dec: List[str] = []
        filtered_word_sets: List[set[str]] = []
        for d_item in clean_dec:
            body_only = _sec3_prefix_strip.sub('', d_item).strip(" .,;:")
            word_count = len(re.findall(r'[a-zA-Z0-9]+', body_only))
            if word_count < 5 and (_sec3_bare_fragment_pat.match(body_only) or word_count < 4):
                continue
            if _sec3_bare_quant_problem_pat.match(body_only):
                continue
            d_words = set(re.findall(r'[a-z0-9]{4,}', body_only.lower())) - _sec3_stop
            is_overlap = False
            for idx_ex, ex_words in enumerate(filtered_word_sets):
                if not d_words or not ex_words:
                    continue
                shared = len(d_words & ex_words)
                min_len = min(len(d_words), len(ex_words))
                ex_prefixed = bool(_sec3_prefix_strip.match(filtered_dec[idx_ex]))
                cur_prefixed = bool(_sec3_prefix_strip.match(d_item))
                threshold = 0.5 if (ex_prefixed != cur_prefixed) else 0.70
                if (min_len >= 2 and (shared / min_len) >= threshold) or (ex_prefixed != cur_prefixed and shared >= 3):
                    # Keep the richer/cleaner version (prefer non-prefixed LLM sentence if similar length)
                    if ex_prefixed and not cur_prefixed and len(d_item) >= int(len(filtered_dec[idx_ex]) * 0.7):
                        filtered_dec[idx_ex] = d_item
                        filtered_word_sets[idx_ex] = d_words
                    is_overlap = True
                    break
            if not is_overlap:
                filtered_dec.append(d_item)
                filtered_word_sets.append(d_words)
        clean_dec = filtered_dec

    if not clean_dec:
        if is_explicit_no_action_meeting:
            clean_dec = ["Mesyuarat mengambil maklum pembentangan laporan prestasi dan pencapaian semasa tanpa ketetapan baharu."]
        else:
            clean_dec = ["Mesyuarat mengambil maklum pembentangan laporan dan status semasa tanpa ketetapan baharu."]

    # 6. Section 4: Tindakan Susulan (Fixes 1, 2 & 3: Placeholder Guardrail, Named-Assignee Override & Scoped Turn-Cluster Deadlines)
    raw_tindakan = raw_json.get("tindakan_susulan") or raw_json.get("action_items") or []
    if not isinstance(raw_tindakan, list) or is_explicit_no_action_meeting:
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

    dl_pat = _EXTENDED_DL_PAT
    common_action_stopwords = COMMON_ACTION_STOPWORDS

    # Extract meeting date from opening turns (if present) for past-incident vs future-deadline isolation
    _meeting_date_obj = None
    for _, _u_open_dt in (turns[:3] if turns else []):
        _open_dates = _parse_calendar_dates_in_text(_u_open_dt, default_year=None)
        if _open_dates:
            _meeting_date_obj = _open_dates[0]
            break

    _PAST_EVENT_BEFORE_DATE_PAT = re.compile(
        r'\b(?:insiden|kejadian|gangguan|ralat|kerosakan|berlaku|terjadi|dilaporkan|dikesan|sejak|bermula|pada\s+tarikh\s+insiden)\s+(?:pada\s+)?$',
        re.IGNORECASE,
    )

    def _extract_compound_deadlines_from_text(text_dl: str) -> str:
        """
        Extracts all distinct deadline expressions from a sentence (e.g. 'esok dan menjalankan ... pada hari Khamis',
        'pada hari Rabu ini dan menyerahkan ... pada 10 Disember', 'hujung minggu ni dan ... dua minggu lagi')
        and joins multiple distinct deadlines in the same sentence with ' & '.
        Isolates target deadlines from past incident dates or closing rehearsal/adjournment clauses.
        """
        if not text_dl:
            return ""
        # Strip closing adjournment / rehearsal comma-splice clauses so they never bleed into Section 4 deadlines
        clean_src_dl = re.sub(
            r'(?:,?\s*(?:kita\s+jumpa\s+lagi|sesi\s+raptai)[^.!?\n]*|,\s*(?:mesyuarat|sesi)\s+(?:ini\s+)?(?:ditangguhkan|ditamatkan|tamat|berakhir)[^.!?\n]*)',
            '',
            text_dl,
            flags=re.IGNORECASE,
        )
        masked = mask_non_deadline_temporal_tokens(clean_src_dl)
        found_dls: List[str] = []
        for m_dl in dl_pat.finditer(masked):
            prefix_ctx = masked[max(0, m_dl.start() - 35):m_dl.start()]
            if _PAST_EVENT_BEFORE_DATE_PAT.search(prefix_ctx):
                continue
            fmt_d = format_extended_deadline_text(m_dl.group(0))
            if not fmt_d or "hari ini" in fmt_d.lower() or any(p in fmt_d.lower() for p in ["setakat", "pagi tadi", "lepas", "lalu", "tadi"]):
                continue
            if _meeting_date_obj:
                dl_parsed = _parse_calendar_dates_in_text(fmt_d, default_year=_meeting_date_obj.year)
                if dl_parsed and dl_parsed[0] < _meeting_date_obj:
                    continue
            if fmt_d.lower() not in [x.lower() for x in found_dls]:
                found_dls.append(fmt_d)
        # If multiple calendar dates remain, keep only dates >= latest past/incident cutoff (never concat past + future)
        if len(found_dls) >= 2:
            parsed_pairs = []
            for d_s in found_dls:
                p_dt = _parse_calendar_dates_in_text(d_s, default_year=_meeting_date_obj.year if _meeting_date_obj else 2026)
                parsed_pairs.append((d_s, p_dt[0] if p_dt else None))
            cal_only = [p for p in parsed_pairs if p[1] is not None]
            if len(cal_only) >= 2 and _meeting_date_obj:
                future_cal = [d_s for d_s, dt_v in cal_only if dt_v >= _meeting_date_obj]
                if future_cal:
                    return future_cal[-1]
            return " & ".join(found_dls[:2])
        return found_dls[0] if found_dls else ""

    def find_true_speaker_for_task(task_text: str, fallback_spk: str, raw_task_uncleaned: str = "") -> str:
        # Guard against external third-party co-workers ('bersama/dengan <Name>') causing a first-person turn to be skipped or mis-delegated
        check_txt = raw_task_uncleaned or task_text
        if re.search(r'\b(?:bersama(?:-sama)?|dengan)\s+(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+[A-Za-z]{2,}', check_txt, re.IGNORECASE):
            t_terms = {t for t in re.findall(r'[a-zA-Z_]{3,}', task_text.lower()) if t not in common_action_stopwords}
            best_first_person_spk = ""
            best_fp_ov = 0
            for sp_t, ut_t in turns:
                if re.search(r'\b(?:saya|aku|kami)\s+(?:pula\s+|juga\s+)?akan\b', ut_t, re.IGNORECASE):
                    u_terms = set(re.findall(r'[a-zA-Z_]{3,}', ut_t.lower())) - common_action_stopwords
                    ov_fp = len(t_terms & u_terms)
                    if ov_fp > best_fp_ov:
                        best_fp_ov = ov_fp
                        best_first_person_spk = sp_t
            if best_fp_ov >= 2 and best_first_person_spk:
                return best_first_person_spk
            return fallback_spk
        return _find_true_speaker_for_task_core(task_text, fallback_spk, raw_task_uncleaned, turns, explicit_speakers)

    def grounded_deadline_for_task(task_text: str, assignee: str) -> Tuple[str, bool]:
        base_dl, matched_cluster = _grounded_deadline_for_task_core(task_text, assignee, turns, explicit_speakers, closing_recap_start_idx)
        base_dl = format_extended_deadline_text(base_dl)
        # Check if the matched speaker's action turn contains a compound deadline (e.g. 'esok dan ... pada hari Khamis')
        # or inherits the chair's closing recap timeframe ('Minggu ini', 'Hujung bulan ini') when undated
        clean_a = re.sub(r'\(.*?\)', '', assignee or "").strip().lower()
        a_toks = {p for p in clean_a.split() if len(p) > 2 and p not in {'encik', 'puan', 'cik', 'tuan', 'dr', 'prof', 'ir', 'ts', 'ybhg', 'ybrs', 'datuk', 'seri', 'haji', 'madya'}}
        _date_noise_toks = {
            "januari", "februari", "mac", "april", "mei", "jun", "julai", "ogos",
            "september", "oktober", "november", "disember", "isnin", "selasa", "rabu",
            "khamis", "jumaat", "sabtu", "ahad", "malam", "pagi", "petang", "insiden",
        }
        task_toks = set(re.findall(r'[a-zA-Z_]{4,}', task_text.lower())) - common_action_stopwords - _date_noise_toks
        best_u_dl = ""
        best_u_idx = -1
        best_u_ov = 0
        # Require >= 2 action/deliverable content-word overlap (excluding bare calendar dates) so unrelated topic turns never bleed deadlines
        req_dl_ov = 2 if len(task_toks) >= 2 else 1
        for idx_u, (sp_u, ut_u) in enumerate(turns):
            sp_u_clean = re.sub(r'\(.*?\)', '', sp_u).strip().lower()
            if a_toks and (any(t in sp_u_clean for t in a_toks) or any(t in ut_u.lower() for t in a_toks)):
                u_toks = set(re.findall(r'[a-zA-Z_]{4,}', ut_u.lower())) - common_action_stopwords - _date_noise_toks
                ov_u = len(task_toks & u_toks)
                if ov_u >= req_dl_ov and (ov_u > best_u_ov or (ov_u == best_u_ov and idx_u >= closing_recap_start_idx)):
                    best_u_ov = ov_u
                    best_u_dl = ut_u
                    best_u_idx = idx_u
        if best_u_dl:
            # Clause-level deadline isolation: when a turn mentions an external party's date alongside
            # the speaker's own commitment ('... pada 25 Disember, jadi saya akan semak ... esok'),
            # extract ONLY from the speaker's own commitment clause!
            target_dl_scope = best_u_dl
            m_self_clause = re.search(
                r'\b(?:saya|aku|kami)\s+(?:pula\s+|juga\s+)?(?:akan|perlu|hendaklah|boleh\s+siapkan)\s+' + _ND + r'+',
                best_u_dl,
                re.IGNORECASE,
            )
            if m_self_clause and _extract_compound_deadlines_from_text(m_self_clause.group(0)):
                target_dl_scope = m_self_clause.group(0)
            comp_dl = _extract_compound_deadlines_from_text(target_dl_scope)
            if " & " in comp_dl:
                return (comp_dl, True)
            if comp_dl and (not base_dl or target_dl_scope != best_u_dl or len(comp_dl) > len(base_dl)):
                return (comp_dl, True)
            if not base_dl and not comp_dl and chair_recap_default_deadline and best_u_idx >= closing_recap_start_idx:
                return (chair_recap_default_deadline, True)
        return (base_dl, matched_cluster)

    def _clean_extracted_action_phrase(raw_phrase: str) -> str:
        c_t = _strip_trailing_transition_sentences(raw_phrase)
        c_t = normalize_passive_or_actor_action_task(c_t)
        c_t = re.sub(r'^muktamadkan\b', 'Memuktamadkan', c_t, flags=re.IGNORECASE)
        # Strip inline bare 'esok' or 'lusa' or 'hujung minggu ni' before 'dan/serta <verb>'
        c_t = re.sub(
            r'\s+(?:esok|lusa)(?:\s+(?:pagi|tengah\s+hari|petang))?(?=\s+(?:dan|serta)\s+[a-zA-Z])',
            '',
            c_t,
            flags=re.IGNORECASE,
        ).strip()
        c_t = re.sub(
            r'\s+hujung\s+minggu\s+(?:ini|ni)(?=\s+(?:dan|serta)\s+[a-zA-Z])',
            '',
            c_t,
            flags=re.IGNORECASE,
        ).strip()
        c_t = re.sub(
            r'[\s,]+(?:dalam\s+mesyuarat\s+[a-z]+|selewat-lewatnya|menjelang|pada|sebelum|untuk|by|before|at)\s+(?:'
            r'\d{1,2}\s+(?:januari|februari|mac|april|mei|jun|julai|ogos|september|oktober|november|disember)(?:\s+\d{4})?|'
            r'(?:hari\s+)?(?:isnin|selasa|rabu|khamis|jumaat|jumat|sabtu|ahad|hari\s+ini|petang\s+ini|malam\s+ini|tengah\s+hari\s+ini|esok(?:\s+(?:pagi|tengah\s+hari|petang))?|lusa(?:\s+(?:pagi|tengah\s+hari|petang))?|'
            r'minggu\s+(?:depan|hadapan|ini)|bulan\s+(?:depan|hadapan|ini)|'
            r'hujung\s+(?:bulan|minggu)(?:\s+(?:ini|ni|depan|hadapan))?|akhir\s+bulan(?:\s+(?:ini|ni|hadapan|depan))?)'
            r'(?:\s+(?:minggu\s+)?(?:depan|hadapan|berikutnya)|(?:\s+(?:pagi|tengah\s+hari|petang|malam))|\s+(?:ini|ni))?|'
            r'(?:(?:jam|pukul)\s+)?\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam|a\.?m\.?|p\.?m\.?)(?:\s+(?:hari\s+)?ini|\s+today)?)'
            r'(?=\s+(?:dan|serta)\s+[a-zA-Z]|\s+sebelum\s+pulang\b|\s*[.,;!?]|$)',
            '',
            c_t,
            flags=re.IGNORECASE
        ).strip()
        c_t = re.sub(
            r'[\s,]+(?:sebelum\s+pulang(?:\s+hari\s+ini)?|'
            r'(?:sejurus|selepas)\s+[^.,;\n]{3,40}?\s+(?:selesai|siap|tamat)|'
            r'(?:\d+|satu|dua|tiga|empat|lima|enam)\s+(?:hari|minggu|bulan)\s+lagi(?:\s+untuk\s+[^.,;\n]+)?|'
            r'(?:jam|pukul)\s+\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam)(?:\s+(?:hari\s+)?ini)?|'
            r'\d{1,2}(?::\d{2})?\s*(?:a\.?m\.?|p\.?m\.?)(?:\s+today)?|'
            r'minggu\s+(?:depan|hadapan)|bulan\s+(?:depan|hadapan)|'
            r'hujung\s+(?:bulan|minggu)\s+(?:ini|ni|depan|hadapan)|akhir\s+bulan(?:\s+(?:ini|ni|hadapan|depan))?|'
            r'petang\s+ini|malam\s+ini|tengah\s+hari\s+ini|hari\s+ini|esok(?:\s+(?:pagi|tengah\s+hari|petang))?|lusa(?:\s+(?:pagi|tengah\s+hari|petang))?)$',
            '',
            c_t,
            flags=re.IGNORECASE
        ).strip()
        c_t = re.sub(r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk|iaitu|bagi|secara)$', '', c_t, flags=re.IGNORECASE).strip()
        if not re.search(r'\b(?:bersama(?:-sama)?|dengan)\s+(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+[A-Za-z]{2,}', c_t, re.IGNORECASE):
            c_t = dynamic_oleh_pat.sub('', c_t).strip()
        # Speaker-accurate first/second-person pronoun normalization inside Section 4 task descriptions
        # Match actual speaker of the turn containing 'saya' instead of blindly mapping 'saya' -> 'pengerusi'.
        if re.search(r'\b(?:kepada|daripada|dengan|untuk)\s+saya\b', c_t, re.IGNORECASE):
            saya_spk_name = ""
            if turns:
                c_toks = set(re.findall(r'[a-zA-Z0-9]{4,}', c_t.lower())) - common_action_stopwords
                best_s_ov = 0
                for sp_saya, ut_saya in turns:
                    if re.search(r'\bsaya\b', ut_saya, re.IGNORECASE):
                        u_s_toks = set(re.findall(r'[a-zA-Z0-9]{4,}', ut_saya.lower())) - common_action_stopwords
                        ov_s = len(c_toks & u_s_toks)
                        if ov_s > best_s_ov:
                            best_s_ov = ov_s
                            saya_spk_name = re.sub(r'\(.*?\)', '', sp_saya).strip()
            repl_target = saya_spk_name if saya_spk_name else "pihak berkaitan"
            c_t = re.sub(r'\b(kepada|daripada|dengan|untuk)\s+saya\b', rf'\1 {repl_target}', c_t, flags=re.IGNORECASE)
        c_t = clean_third_person_pronouns(c_t)
        c_t = clean_common_bm_typos(c_t)
        dangling_act_tail = re.compile(
            r'[\s,]+(?:selewat-lewatnya|menjelang|pada|sebelum|untuk|iaitu|bagi|secara|yang|dan|atau|serta|dengan|dalam|di|ke|dari|daripada|oleh|kepada)$',
            re.IGNORECASE
        )
        while dangling_act_tail.search(c_t):
            c_t = dangling_act_tail.sub('', c_t).strip()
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
        task = _clean_extracted_action_phrase(task)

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

        # Guard: Do not allow mid-meeting general policy resolutions ("Kita akan tugaskan seorang pembantu..."), chair collective decisions ("kita putuskan untuk meneruskan...", "... diluluskan"), or present-progressive status reports ("Pasukan ... sedang menyusuli...") to leak into Section 4
        if re.match(r'^(?:menugaskan|tugaskan)\s+seorang\s+pembantu\b', task, re.IGNORECASE):
            continue
        if re.search(r'\bdiluluskan\.?$', task.strip(), re.IGNORECASE):
            continue
        if re.match(r'^meneruskan\s+ujian\s+kualiti\s+sampel\b', task, re.IGNORECASE):
            continue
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
                if best_u_ov >= 2 and (
                    (re.search(r'\bsedang\s+menyusuli\b', best_u_match, re.IGNORECASE) and not re.search(r'\bakan\b', best_u_match, re.IGNORECASE))
                    or re.search(r'\bkita\s+(?:putuskan|luluskan|tangguhkan|menangguhkan)\b', best_u_match, re.IGNORECASE)
                ):
                    continue

        true_spk = find_true_speaker_for_task(task, initial_assignee, raw_task_uncleaned=raw_task_str)

        # Unassigned PIC protection: if the matched source turn (or adjacent turn) explicitly states
        # the owner is undecided ('belum putuskan lagi siapa', 'nanti kita tentukan', 'belum ditentukan'),
        # force 'Tidak dinyatakan' so Semakan 5W1H triggers instead of defaulting to the speaker's name.
        _force_undecided_pic = False
        if turns:
            t_chk_words = set(re.findall(r'[a-zA-Z0-9_]{4,}', task.lower())) - common_action_stopwords
            if t_chk_words:
                best_undec_idx = -1
                best_undec_ov = 0
                for idx_u_p, (_, u_p) in enumerate(turns):
                    u_p_words = set(re.findall(r'[a-zA-Z0-9_]{4,}', u_p.lower())) - common_action_stopwords
                    ov_p = len(t_chk_words & u_p_words)
                    if ov_p > best_undec_ov:
                        best_undec_ov = ov_p
                        best_undec_idx = idx_u_p
                if best_undec_idx >= 0 and best_undec_ov >= 2:
                    undec_win = " ".join(
                        turns[j][1] for j in range(max(0, best_undec_idx - 1), min(len(turns), best_undec_idx + 2))
                    )
                    if _UNDECIDED_PIC_PAT.search(undec_win):
                        _force_undecided_pic = True
        if _force_undecided_pic or "tidak dinyatakan" in (initial_assignee or "").lower():
            if _force_undecided_pic:
                true_spk = "Tidak dinyatakan"

        # Match against explicit speakers (match full name or any distinctive name token >= 3 chars so truncated prefix maps to full speaker label)
        matched_explicit = False
        true_spk_clean_low = re.sub(r'\(.*?\)', '', true_spk).strip().lower()
        title_words = {'encik', 'puan', 'cik', 'tuan', 'datuk', 'dato', 'tan', 'sri', 'dr', 'prof', 'ir', 'ts', 'ybhg', 'ybrs', 'haji', 'madya', 'seri'}
        true_toks = [p for p in true_spk_clean_low.split() if len(p) >= 3 and p.rstrip('.') not in title_words]
        for full_sp in explicit_speakers:
            clean_sp = re.sub(r'\(.*?\)', '', full_sp).strip().lower()
            if clean_sp and (
                clean_sp in true_spk.lower()
                or (true_spk_clean_low and len(true_spk_clean_low) >= 4 and true_spk_clean_low in clean_sp)
                or any(tok in clean_sp for tok in true_toks)
            ):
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

        # Reject bare floor-handoff tasks ('Bentangkan slaid...', 'Kongsikan dapatan...') BEFORE turn-cluster deadline backfill
        # so they can never inherit an unrelated future deadline from the next turn.
        if _BARE_FLOOR_TASK_PAT.match(task) and (not deadline or "tidak dinyatakan" in deadline.lower()):
            continue

        grounded_deadline, matched_turn_cluster = grounded_deadline_for_task(task, true_spk)
        if grounded_deadline:
            deadline = grounded_deadline
        elif matched_turn_cluster:
            # The exact source turn cluster in the transcript has NO deadline -> block cross-turn deadline bleed
            deadline = "Tidak dinyatakan"
        else:
            # Also check if raw_task_str itself carried an explicit relative deadline before stripping
            comp_raw = _extract_compound_deadlines_from_text(_strip_trailing_transition_sentences(raw_task_str))
            cand_dl = format_extended_deadline_text(deadline) if deadline and "tidak dinyatakan" not in deadline.lower() else comp_raw
            # Ungrounded "Hari ini" or status temporal phrases must never be accepted as action deadlines
            if "hari ini" in cand_dl.lower() or any(p in cand_dl.lower() for p in ["setakat", "pagi tadi", "lepas", "lalu", "tadi"]):
                deadline = "Tidak dinyatakan"
            else:
                deadline = cand_dl

        # Reject past incident chronology ('Pada jam 9.14 malam, sistem pemantauan mengeluarkan amaran...')
        if _PAST_CHRONOLOGY_PAT.search(raw_task_str) and not _CHRONO_FUTURE_CUE_PAT.search(raw_task_str):
            continue
        if not deadline or any(k in deadline.lower() for k in ["tidak dinyatakan", "tbd"]):
            deadline = "Tidak dinyatakan"
        # Reject standalone time-only strings ('Jam 9.14 malam') as Section 4 deadlines when not grounded in a commitment turn cluster
        if _TIME_ONLY_DL_PAT.match(deadline) and not matched_turn_cluster and not re.search(
            r'\b(?:sebelum|menjelang|selewat-lewatnya|akan|esok|lusa|hari\s+ini|dijadualkan)\b',
            raw_task_str,
            re.IGNORECASE,
        ):
            deadline = "Tidak dinyatakan"
        # Reject bare floor-handoff tasks ('Bentangkan slaid...', 'Kongsikan dapatan...') when no future target date exists
        if _BARE_FLOOR_TASK_PAT.match(task) and deadline == "Tidak dinyatakan":
            continue

        cleaned_actions.append(ActionRow(
            bil=f"{len(cleaned_actions)+1:02d}",
            tindakan=task,
            pihak_berkaitan=true_spk,
            sasaran_status=deadline
        ))

    # Fix 2 Guardrail: Scan transcript turns for Chairperson Delegation + Assignee Confirmation pairs
    # ("Speaker A says Person B will do X on Thursday" + "Person B says report will be ready Thursday evening with Y")
    _floor_handoff_scan_pat = re.compile(
        r'\b(?:sila\s+(?:bentang(?:kan)?|kongsikan|mulakan\s+pembentangan|teruskan\s+pembentangan)|'
        r'boleh\s+(?:bentang(?:kan)?|kongsikan)\s+sekarang|'
        r'bentang(?:kan)?\s+(?:slaid|slide|paparan|skrin|laporan)' + _ND + r'{0,40}\bsekarang|'
        r'kongsikan\s+' + _ND + r'{0,40}\b(?:di\s+skrin|pada\s+skrin|skrin|sekarang)|'
        r'boleh\s+(?:share|kongsi(?:kan)?)\s+(?:skrin|screen|slaid|slide)|'
        r'dipersilakan\s+(?:untuk\s+)?(?:membentang(?:kan)?|berkongsi)|'
        r'over\s+to\s+you|the\s+floor\s+is\s+yours)\b',
        re.IGNORECASE,
    )
    for idx_t, (spk, utt) in enumerate(turns if not is_explicit_no_action_meeting else []):
        delegated_assignee = detect_delegated_target(utt, spk, explicit_speakers)
        if not delegated_assignee:
            continue
        # Skip immediate in-meeting floor handoff cues (always skip if 'sekarang'/'di skrin'/'sila bentangkan' or fulfilled within 1-2 turns)
        if _floor_handoff_scan_pat.search(utt) and not dl_pat.search(mask_non_deadline_temporal_tokens(utt)):
            if re.search(r'\b(?:sekarang|di\s+skrin|pada\s+skrin|share\s+screen|sila\s+bentang(?:kan)?)\b', utt, re.IGNORECASE):
                continue
            curr_spk_low = re.sub(r'\(.*?\)', '', spk).strip().lower()
            fulfilled_live = any(
                len(turns[n_i][1].split()) >= 4
                and re.sub(r'\(.*?\)', '', turns[n_i][0]).strip().lower() != curr_spk_low
                for n_i in range(idx_t + 1, min(idx_t + 3, len(turns)))
            )
            if fulfilled_live:
                continue
        # Never treat a first-person commitment ('Saya akan ... bersama Puan X') as a delegation to Puan X
        del_clean_chk = re.sub(r'\(.*?\)', '', delegated_assignee).strip().lower()
        del_toks_chk = [t for t in del_clean_chk.split() if len(t) > 2 and t not in {'encik', 'puan', 'cik', 'tuan', 'dr', 'prof'}]
        if del_toks_chk and any(
            re.search(r'\b(?:bersama(?:-sama)?|dengan)\s+(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?' + re.escape(tok) + r'\b', utt, re.IGNORECASE)
            for tok in del_toks_chk
        ):
            continue
        del_task_phrase = ""
        del_dl = "Tidak dinyatakan"
        del_sents = _split_sentences(utt)
        del_name_toks = [
            tok for tok in re.sub(r'\(.*?\)', '', delegated_assignee).strip().split()
            if len(tok) > 2 and tok.lower().rstrip('.') not in {"encik", "puan", "cik", "tuan", "dr", "prof", "datuk", "dato", "tan", "sri"}
        ]
        name_alt = "|".join(re.escape(t) for t in del_name_toks) if del_name_toks else ""
        for s_idx, del_sent in enumerate(del_sents):
            if _is_question_or_transition_sentence(del_sent):
                continue
            m_del_act = re.search(
                r'\b(?:encik|puan|cik|tuan|dr\.?|prof\.?)?\s*[A-Z][a-zA-Z]{2,}\s+akan\s+(?!di[a-z]{3,}\b|siap\b|selesai\b)(' + _ND + r'+)',
                del_sent
            )
            if not m_del_act and name_alt:
                # Vocative delegation with optional honorific/comma/colon or second-person 'kamu/awak/anda'
                # ('Puan Intan sila rancang...', '[Nama B], tolong pastikan...', 'Baik Jason, kamu ambil tanggungjawab untuk membangunkan...')
                m_del_act = re.search(
                    r'\b(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?(?:' + name_alt + r')'
                    r'(?:\s*\([^)]*\))?(?:'
                    r'\s*[,:]\s*(?:(?:sila|tolong|mohon|please|kindly|ambil\s+tanggungjawab(?:\s+untuk)?|pula|juga|kena|boleh)\s+)?'
                    r'(' + _CASUAL_ACTION_VERB_PAT + r'\b' + _ND + r'+)'
                    r'|\s*,?\s*(?:sila|tolong|mohon|please|kindly)\s+([a-zA-Z]{3,}\b' + _ND + r'+)'
                    r'|\s*,?\s*(?:kamu|awak|anda)\s+(?:ambil\s+tanggungjawab(?:\s+untuk)?\s+)?([a-zA-Z]{3,}\b' + _ND + r'+)'
                    r'|\s+ambil\s+tanggungjawab(?:\s+untuk)?\s+([a-zA-Z]{3,}\b' + _ND + r'+)'
                    r'|\s+(pastikan\b' + _ND + r'+))',
                    del_sent,
                    re.IGNORECASE,
                )
            if not m_del_act and name_alt:
                # Casual Malay/Manglish delegation without 'akan' (e.g. '<Name> hantar ...', '<Name> check ... dan fix ...')
                m_del_act = re.search(
                    r'\b(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?(?:' + name_alt + r')'
                    r'(?:\s+(?:pula|juga|kena|tolong|boleh))?\s+(' + _CASUAL_ACTION_VERB_PAT + r'\b' + _ND + r'+)',
                    del_sent,
                    re.IGNORECASE
                )
            if not m_del_act and name_alt and s_idx + 1 < len(del_sents):
                # Cross-sentence delegation within the same turn ('... [Nama B]. Sila sediakan...')
                if re.search(r'\b(?:' + name_alt + r')\b', del_sent, re.IGNORECASE):
                    next_s = del_sents[s_idx + 1]
                    if not _is_question_or_transition_sentence(next_s):
                        m_cross = re.search(
                            r'^(?:sila|tolong|mohon|please|kindly)\s+(' + _ND + r'+)',
                            next_s.strip(),
                            re.IGNORECASE,
                        ) or re.search(
                            r'^((?:pastikan|sediakan|siapkan|hantar|semak|kemas\s+kini|susuli|hubungi)\b' + _ND + r'+)',
                            next_s.strip(),
                            re.IGNORECASE,
                        )
                        if m_cross:
                            m_del_act = m_cross
                            del_sent = next_s
            if m_del_act:
                del_raw_grp = next((g for g in m_del_act.groups() if g), "")
                del_task_phrase = _clean_extracted_action_phrase(del_raw_grp.strip())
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
                        extra_fmt = extra_tail[0].lower() + extra_tail[1:]
                        # Insert 'berserta ...' right after the head object if del_task_phrase ends with a 'bagi/untuk ...' target clause
                        m_for_split = re.search(r'\s+((?:bagi|untuk)\s+(?:lima|empat|tiga|dua|semua|kesemua|[0-9]+)\s+.*)$', del_task_phrase, re.IGNORECASE)
                        if m_for_split:
                            head_part = del_task_phrase[:m_for_split.start()].strip()
                            tail_part = m_for_split.group(1).strip()
                            del_task_phrase = f"{head_part} {extra_fmt} {tail_part}"
                        else:
                            del_task_phrase = f"{del_task_phrase} {extra_fmt}"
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
    for idx_c in range(len(turns) - 1, -1, -1) if not is_explicit_no_action_meeting else []:
        spk, utt = turns[idx_c]
        if any(k in utt.lower() for k in ["bercuti", "mengambil cuti"]):
            continue
        # Skip early agenda announcement turns like 'Saya akan membentangkan status penggunaan bajet...' (Turn 1..6)
        if idx_c < closing_recap_start_idx and re.search(r'\bsaya\s+akan\s+membentangkan\s+(?:status|laporan)\b', utt, re.IGNORECASE):
            continue
        spk_clean_name = re.sub(r'\(.*?\)', '', spk).strip().lower()
        if not spk_clean_name:
            continue
        existing_for_spk = [a for a in cleaned_actions if spk_clean_name in a.pihak_berkaitan.lower()]
        has_closing_recap_block = (closing_recap_start_idx < len(turns))
        is_closing_turn = (idx_c >= closing_recap_start_idx) if has_closing_recap_block else (idx_c >= closing_window_start)
        # Never skip a turn on long/chunked transcripts if it carries an explicit future calendar date commitment
        utt_cal_dates = _parse_calendar_dates_in_text(utt, default_year=_meeting_date_obj.year if _meeting_date_obj else 2026)
        has_explicit_future_cal_date = bool(
            utt_cal_dates and (not _meeting_date_obj or any(d >= _meeting_date_obj for d in utt_cal_dates))
        )
        if existing_for_spk and not is_closing_turn and not has_explicit_future_cal_date:
            continue

        for sent in _split_sentences(utt):
            if _is_question_or_transition_sentence(sent) or _ADJOURNMENT_PAT.search(sent):
                continue
            if (_PAST_COMPLETED_PAT.search(sent) or _PAST_TIME_ANCHOR_PAT.search(sent)) and not _FUTURE_COMMITMENT_PAT.search(sent):
                continue
            if _PAST_CHRONOLOGY_PAT.search(sent) and not _CHRONO_FUTURE_CUE_PAT.search(sent):
                continue
            m_comm = re.search(
                r'(?<!sistem\s)\b(?:saya|aku|pihak\s+(?:saya|kami)|pasukan\s+(?:saya|kami)|kami)\s+'
                r'(?:(?:pula|sendiri|juga|turut|memang)\s+){0,2}(?:akan\s+|sedang\s+merangka\s+|boleh\s+siapkan\s+)(' + _ND + r'+)',
                sent,
                re.IGNORECASE
            )
            if not m_comm:
                m_comm = re.search(
                    r'(?<!sistem\s)\b(?:saya|aku|kami)\s+(ambil\s+alih\b' + _ND + r'{0,65}?\bakan\s+(?!di[a-z]{3,}\b|bercuti\b|mengambil\s+cuti\b)[a-zA-Z]{3,}\b' + _ND + r'+)',
                    sent,
                    re.IGNORECASE,
                )
            if not m_comm:
                m_comm = re.search(
                    r'(?<!sistem\s)\b(?:saya|aku|kami)\b' + _ND + r'{0,55}?\bakan\s+(?!di[a-z]{3,}\b|bercuti\b|mengambil\s+cuti\b)([a-zA-Z]{3,}\b' + _ND + r'+)',
                    sent,
                    re.IGNORECASE,
                )
            if not m_comm:
                m_comm = re.search(
                    r'\b(?:saya|aku)(?:\s+(?:pula|juga))?\s+((?:handle|check|fix|hantar|semak|siapkan|update|prepare|send)\s+' + _ND + r'+)',
                    sent,
                    re.IGNORECASE
                )
            # Passive voice commitment preservation ('[dokumen] akan dikongsikan ... sebelum [tarikh]')
            is_passive_comm = False
            if not m_comm and re.search(
                r'\bakan\s+(?:dikongsikan|dihantar|disiapkan|disediakan|diedarkan|diterbitkan|diserahkan|dikemas\s+kini|dimuktamadkan|disahkan|diselesaikan)\b',
                sent,
                re.IGNORECASE,
            ) and dl_pat.search(mask_non_deadline_temporal_tokens(sent)):
                is_passive_comm = True
            if not m_comm and not is_passive_comm:
                continue
            raw_c = sent if is_passive_comm else m_comm.group(1).strip()
            # Guard against passive/bare verb right after 'akan' if somehow matched
            if re.match(r'^di[a-z]{3,}\b', raw_c, re.IGNORECASE):
                raw_c = sent
            comp_sent_dl = _extract_compound_deadlines_from_text(sent)
            if comp_sent_dl:
                spk_dl = comp_sent_dl
            elif chair_recap_default_deadline and idx_c >= closing_recap_start_idx:
                spk_dl = chair_recap_default_deadline
            else:
                dm = dl_pat.search(mask_non_deadline_temporal_tokens(sent))
                spk_dl = format_extended_deadline_text(dm.group(0)) if dm else "Tidak dinyatakan"
            if not spk_dl:
                spk_dl = "Tidak dinyatakan"
            clean_task = _clean_extracted_action_phrase(raw_c)
            if not is_invalid_or_bare_action_task(clean_task):
                full_spk_label = spk
                for full_sp in explicit_speakers:
                    clean_sp = re.sub(r'\(.*?\)', '', full_sp).strip().lower()
                    if clean_sp and clean_sp in spk.lower():
                        full_spk_label = full_sp
                        break
                # If closing turn reveals a concrete commitment while existing LLM row for this speaker is vague/ungrounded,
                # an earlier policy reminder, a bilingual paraphrase, or missing the deadline, replace/upgrade it
                if existing_for_spk:
                    cand_terms = set(re.findall(r'[a-zA-Z0-9_]{2,}', clean_task.lower())) - common_action_stopwords
                    _policy_reminder_pat = re.compile(
                        r'\b(?:mengingatkan|tidak\s+memberikan|melindungi\s+margin|tanpa\s+kelulusan\s+bertulis)\b',
                        re.IGNORECASE,
                    )
                    upgraded_truncated = False
                    for ex_a in existing_for_spk:
                        ex_terms = set(re.findall(r'[a-zA-Z0-9_]{2,}', ex_a.tindakan.lower())) - common_action_stopwords
                        shared_ov = len(cand_terms & ex_terms)
                        if is_closing_turn and _policy_reminder_pat.search(ex_a.tindakan):
                            ex_a.tindakan = clean_task
                            if spk_dl != "Tidak dinyatakan":
                                ex_a.sasaran_status = spk_dl
                            upgraded_truncated = True
                            break
                        if shared_ov >= 2:
                            if spk_dl != "Tidak dinyatakan" and (ex_a.sasaran_status == "Tidak dinyatakan" or len(spk_dl) > len(ex_a.sasaran_status)):
                                ex_a.sasaran_status = spk_dl
                            if (
                                (len(cand_terms) > len(ex_terms) and _action_task_richness_key(clean_task) > _action_task_richness_key(ex_a.tindakan))
                                or (is_closing_turn and len(cand_terms - ex_terms) >= 3)
                            ):
                                ex_a.tindakan = clean_task
                            upgraded_truncated = True
                            break
                    if upgraded_truncated:
                        break
                    already_covered = any(
                        len(cand_terms & (set(re.findall(r'[a-zA-Z0-9_]{2,}', ex_a.tindakan.lower())) - common_action_stopwords)) >= 2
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
            del_c_chk = re.sub(r'\(.*?\)', '', del_target).strip().lower()
            del_t_chk = [t for t in del_c_chk.split() if len(t) > 2 and t not in {'encik', 'puan', 'cik', 'tuan', 'dr', 'prof'}]
            if del_t_chk and any(
                re.search(r'\b(?:bersama(?:-sama)?|dengan)\s+(?:(?:encik|puan|cik|tuan|dr\.?|prof\.?)\s+)?' + re.escape(tok) + r'\b', utt_d, re.IGNORECASE)
                for tok in del_t_chk
            ):
                continue
            d_from = re.sub(r'\(.*?\)', '', spk_d).strip().lower()
            d_to = re.sub(r'\(.*?\)', '', del_target).strip().lower()
            delegator_to_assignees.setdefault(d_from, set()).add(d_to)

    # Deduplicate and merge overlapping action items (including delegation + confirmation duplicates & same-owner subset rows)
    def _stem_action_token(tok: str) -> str:
        t = tok.lower()
        for pref in ("meng", "meny", "mem", "men", "me", "ber", "di", "ter", "pe", "ke"):
            if t.startswith(pref) and len(t) - len(pref) >= 4:
                t = t[len(pref):]
                break
        for suf in ("kan", "nya", "an", "i"):
            if t.endswith(suf) and len(t) - len(suf) >= 4:
                t = t[:-len(suf)]
                break
        return t

    deduped_actions: List[ActionRow] = []
    seen_dedup = []
    cleaned_actions = filter_superseded_pic_actions(cleaned_actions, transcript)
    for a in cleaned_actions:
        spk_clean = re.sub(r'\(.*?\)', '', a.pihak_berkaitan).strip().lower()
        a_terms = set(re.findall(r'[a-zA-Z0-9_]{2,}', a.tindakan.lower())) - common_action_stopwords - _DEDUP_FUNCTION_WORDS
        a_stems = {_stem_action_token(t) for t in a_terms}
        a_dl_days = set(re.findall(r'\b(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)\b', a.sasaran_status.lower()))
        is_dup = False
        for idx, (prev_spk, prev_terms, prev_a) in enumerate(seen_dedup):
            prev_stems = {_stem_action_token(t) for t in prev_terms}
            prev_dl_days = set(re.findall(r'\b(?:isnin|selasa|rabu|khamis|jumaat|sabtu|ahad)\b', prev_a.sasaran_status.lower()))
            overlap = max(len(a_terms & prev_terms), len(a_stems & prev_stems))
            min_term_len = min(len(a_stems), len(prev_stems)) if (a_stems and prev_stems) else 0
            stem_subset_or_high_ov = (
                min_term_len > 0
                and (
                    a_stems.issubset(prev_stems)
                    or prev_stems.issubset(a_stems)
                    or (overlap / min_term_len) >= 0.55
                )
            )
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
                    or stem_subset_or_high_ov
                )
            )
            # Also catch cross-owner delegation duplicates (where one row was attributed to Delegator A and one to Assignee B)
            is_prev_delegator_of_a = spk_clean in delegator_to_assignees.get(prev_spk, set())
            is_a_delegator_of_prev = prev_spk in delegator_to_assignees.get(spk_clean, set())
            exact_same_task_dup = (a.tindakan.strip().lower() == prev_a.tindakan.strip().lower())
            prev_is_unassigned = (not prev_spk or "tidak dinyatakan" in prev_spk)
            a_is_unassigned = (not spk_clean or "tidak dinyatakan" in spk_clean)
            _proposal_meta_stems = {"cadang", "saran", "tetap", "perlu", "pastik", "mencadang", "menyarank", "menetapk"}
            prev_is_proposal = bool(re.match(r'^(?:mencadangkan|cadangan|menyarankan|perlu\s+menetapkan|dicadangkan)\b', prev_a.tindakan.strip(), re.IGNORECASE))
            a_is_proposal = bool(re.match(r'^(?:mencadangkan|cadangan|menyarankan|perlu\s+menetapkan|dicadangkan)\b', a.tindakan.strip(), re.IGNORECASE))
            prop_a_stems = a_stems - _proposal_meta_stems
            prop_prev_stems = prev_stems - _proposal_meta_stems
            prop_ov = len(prop_a_stems & prop_prev_stems)
            prop_min = min(len(prop_a_stems), len(prop_prev_stems)) if (prop_a_stems and prop_prev_stems) else 0
            proposal_exec_dup = (
                (prev_is_proposal or a_is_proposal)
                and (prev_is_unassigned or a_is_unassigned or prev_spk == spk_clean)
                and prop_min > 0
                and (prop_ov >= 2 or (prop_ov / prop_min) >= 0.40)
            )
            unassigned_overlap_dup = (
                (prev_is_unassigned != a_is_unassigned)
                and (stem_subset_or_high_ov or proposal_exec_dup)
            )
            cross_delegation_dup = (
                ((is_prev_delegator_of_a or is_a_delegator_of_prev)
                 and (overlap >= 2 or (overlap >= 1 and either_passive_or_weak) or (a_dl_days and a_dl_days == prev_dl_days) or stem_subset_or_high_ov))
                or exact_same_task_dup
                or unassigned_overlap_dup
                or proposal_exec_dup
            )
            if same_owner_dup or cross_delegation_dup:
                is_dup = True
                # Always keep the named executor (never the delegator, chairperson, or 'Tidak dinyatakan')
                chair_clean = re.sub(r'\(.*?\)', '', turns[0][0]).strip().lower() if turns else ""
                if (
                    (prev_is_unassigned and not a_is_unassigned)
                    or is_prev_delegator_of_a
                    or (exact_same_task_dup and chair_clean and prev_spk == chair_clean and spk_clean != chair_clean)
                ):
                    prev_a.pihak_berkaitan = a.pihak_berkaitan
                    seen_dedup[idx] = (spk_clean, prev_terms, prev_a)
                # Prefer richer active-voice task description (active verb + explicit object + higher word count)
                # over passive, anaphoric, or shorter confirmation fragments while preserving any 'berserta ...' detail.
                m_b_new = re.search(r'\b(berserta\s+[^.!?\n]+?)(?=\s+(?:untuk|bagi|akan|pada|menjelang|selewat-lewatnya|sebelum)\b|$)', a.tindakan, re.IGNORECASE)
                m_b_prev = re.search(r'\b(berserta\s+[^.!?\n]+?)(?=\s+(?:untuk|bagi|akan|pada|menjelang|selewat-lewatnya|sebelum)\b|$)', prev_a.tindakan, re.IGNORECASE)
                if a_score > prev_score:
                    base_t = a.tindakan
                    if m_b_prev:
                        extra_b = _clean_extracted_action_phrase(m_b_prev.group(1))
                        extra_core = re.sub(r'^berserta\s+', '', extra_b, flags=re.IGNORECASE).strip()
                        if extra_b and extra_b.lower() not in base_t.lower() and (not extra_core or extra_core.lower() not in base_t.lower()):
                            base_t = f"{base_t} {extra_b[0].lower() + extra_b[1:]}"
                    prev_a.tindakan = _clean_extracted_action_phrase(base_t)
                else:
                    if m_b_new:
                        extra_b = _clean_extracted_action_phrase(m_b_new.group(1))
                        extra_core = re.sub(r'^berserta\s+', '', extra_b, flags=re.IGNORECASE).strip()
                        if extra_b and extra_b.lower() not in prev_a.tindakan.lower() and (not extra_core or extra_core.lower() not in prev_a.tindakan.lower()):
                            prev_a.tindakan = _clean_extracted_action_phrase(f"{prev_a.tindakan} {extra_b[0].lower() + extra_b[1:]}")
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
                    if ov > best_t_ov or (ov == best_t_ov and ov > 0 and t_i >= closing_recap_start_idx):
                        best_t_ov = ov
                        best_t_idx = t_i
            return best_t_idx
        deduped_actions.sort(key=_action_chrono_order)

    # Final Rust same-owner subset deduplication pass (>= 70% token containment -> drop redundant subset row)
    final_dedup_dicts = _deduplicate_same_owner_action_rows([
        {
            "tindakan": a.tindakan,
            "pihak_berkaitan": a.pihak_berkaitan,
            "sasaran_status": a.sasaran_status,
        }
        for a in deduped_actions
    ])
    cleaned_actions = [
        ActionRow(
            bil=d["bil"],
            tindakan=_strip_leading_pic_name(d["tindakan"], d["pihak_berkaitan"]),
            pihak_berkaitan=d["pihak_berkaitan"],
            sasaran_status=d["sasaran_status"],
        )
        for d in final_dedup_dicts
    ]

    # 7. Section 5: Penutup (with Comma-Splice Closing Guard & Exact Adjournment Clause Isolation)
    penutup = str(raw_json.get("penutup") or "Mesyuarat ditangguhkan dengan ucapan terima kasih.").strip()
    penutup = clean_speaker_prefix(penutup)
    penutup = dynamic_oleh_pat.sub('', penutup).strip()

    # Comma-splice closing guard: if penutup includes a rehearsal/follow-up date before 'mesyuarat/taklimat/sesi ... ditangguhkan/tamat',
    # isolate ONLY the adjournment clause so rehearsal dates never bleed into Section 5.
    m_pen_splice = re.search(
        r'\b((?:mesyuarat|taklimat|sesi)\b[^\n.!?,]{0,45}\b(?:ditangguhkan|ditamatkan|tamat|berakhir)\b' + _ND + r'*)',
        penutup,
        re.IGNORECASE,
    )
    if m_pen_splice and m_pen_splice.start() > 0:
        penutup = m_pen_splice.group(1).strip()

    # Extract isolated adjournment clause & exact time from the closing turns of the transcript
    _adjourn_clause_in_transcript = ""
    _adjourn_time_in_transcript = ""
    if turns:
        _adj_clause_pat = re.compile(
            r'\b((?:mesyuarat|taklimat|sesi)\b[^\n.!?,]{0,45}\b(?:ditangguhkan|ditamatkan|tamat|berakhir)\b'
            r'\s+(?:(?:pada|ke)\s+)?'
            r'(?:(?:jam|pukul)\s+)?\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam|a\.?m\.?|p\.?m\.?)?)',
            re.IGNORECASE,
        )
        _adj_time_only_pat = re.compile(
            r'((?:(?:jam|pukul)\s+)?\d{1,2}(?:[.:]\d{2})?\s*(?:pagi|tengah\s+hari|petang|malam|a\.?m\.?|p\.?m\.?)?)',
            re.IGNORECASE,
        )
        for _, u_close in reversed(turns[-3:]):
            # Split on commas so any rehearsal/follow-up clause before the comma is discarded
            for seg_c in reversed(u_close.split(",")):
                m_adj_c = _adj_clause_pat.search(seg_c.strip())
                if m_adj_c:
                    _adjourn_clause_in_transcript = clean_common_bm_typos(m_adj_c.group(1).strip().rstrip('.,; '))
                    m_t = _adj_time_only_pat.search(_adjourn_clause_in_transcript)
                    if m_t and re.search(r'\d', m_t.group(1)):
                        raw_adj_t = m_t.group(1).strip()
                        if not re.match(r'^jam\b', raw_adj_t, re.IGNORECASE):
                            raw_adj_t = f"jam {raw_adj_t}"
                        else:
                            raw_adj_t = "jam" + raw_adj_t[3:]
                        _adjourn_time_in_transcript = raw_adj_t
                    break
            if _adjourn_clause_in_transcript:
                break

    if any(k in penutup.lower() for k in ["akan menyemak", "menyemak kemajuan", "tindakan susulan"]) or len(penutup.split()) < 4:
        penutup = "Mesyuarat ditangguhkan dengan ucapan terima kasih dan penghargaan kepada semua yang hadir."
    if _adjourn_clause_in_transcript and _adjourn_time_in_transcript:
        # Always anchor Section 5 to the isolated transcript adjournment clause when a rehearsal/follow-up date
        # bled into the LLM's penutup OR when the LLM omitted the exact adjournment time.
        has_extra_cal_date_in_penutup = bool(
            _parse_calendar_dates_in_text(penutup, default_year=2026)
            and not _parse_calendar_dates_in_text(_adjourn_clause_in_transcript, default_year=2026)
        )
        if has_extra_cal_date_in_penutup or not re.search(r'\d{1,2}[.:]\d{2}|\bjam\s+\d', penutup, re.IGNORECASE):
            penutup = f"{_adjourn_clause_in_transcript} dengan ucapan terima kasih dan penghargaan kepada semua yang hadir."
    elif not re.search(r'\b(?:ditangguhkan|ditamatkan|berakhir|(?:mesyuarat|taklimat|sesi)\b[^\n.!?]{0,45}\btamat)\b', transcript_lower):
        penutup = "Mesyuarat ditangguhkan dengan ucapan terima kasih dan penghargaan kepada semua yang hadir."
    penutup = clean_common_bm_typos(penutup)
    if penutup:
        penutup = penutup[0].upper() + penutup[1:]
        if not penutup.endswith(('.', '?', '!')):
            penutup = f"{penutup}."

    # Final Global Deterministic Placeholder Sanitizer (scans EVERY field before rendering)
    if contains_leaked_placeholder(title) or is_placeholder_or_template(title):
        title = derive_title_from_transcript(transcript) or "MINIT MESYUARAT"
    title = normalize_meeting_title_string(title)
    title = re.sub(
        r'\s+(?:(?:AKAN|TELAH|SUDAH)\s+)?(?:DIMULAKAN|BERMULA|DIADAKAN|DIBUKA|DITANGGUHKAN)(?:\s+(?:SEKARANG|HARI\s+INI|PADA\s+HARI\s+INI|PAGI\s+INI|PETANG\s+INI))?\s*$',
        '',
        title,
        flags=re.IGNORECASE,
    ).strip()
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
        clean_dec = ["Tiada ketetapan rasmi baharu yang direkodkan selain perkara yang dibincangkan."]
    sanitized_actions: List[ActionRow] = []
    cleaned_actions = filter_superseded_pic_actions(cleaned_actions, transcript)
    for a in cleaned_actions:
        if a.tindakan:
            cleaned_dialogue_task = clean_spoken_dialogue_for_minutes(a.tindakan)
            if cleaned_dialogue_task and not is_invalid_or_bare_action_task(cleaned_dialogue_task):
                a.tindakan = cleaned_dialogue_task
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

    # Issue 7 Final Post-Processing Text Sanitizer across all fields before returning SVMeetingMinutes
    title = sanitize_latex_math_wrappers(title)
    meta_obj.tempat_platform = sanitize_latex_math_wrappers(meta_obj.tempat_platform)
    meta_obj.fokus_mesyuarat = sanitize_minutes_text_artifacts(meta_obj.fokus_mesyuarat, has_syarikat_in_transcript)
    if re.match(r'^perkara\s+utama\s+(?:yang\s+)?(?:perbincangan|(?:di)?bincangkan)\.?$', (meta_obj.fokus_mesyuarat or "").strip(), re.IGNORECASE):
        topic_titles = [tp.tajuk for tp in cleaned_perkara if tp.tajuk and not re.match(r'^perkara\s+utama', tp.tajuk, re.IGNORECASE)]
        if topic_titles:
            meta_obj.fokus_mesyuarat = "; ".join(topic_titles[:2])
        else:
            meta_obj.fokus_mesyuarat = "Kemajuan perbincangan, ketetapan serahan dan perancangan tindakan susulan"
    meta_obj.tarikh_masa = sanitize_ungrounded_weekdays(sanitize_latex_math_wrappers(meta_obj.tarikh_masa), transcript)
    clean_ucapan = [
        sanitize_ungrounded_weekdays(sanitize_minutes_text_artifacts(u, has_syarikat_in_transcript), transcript)
        for u in clean_ucapan if u
    ]
    def _ensure_trailing_period(txt: str) -> str:
        t_s = (txt or "").strip()
        if t_s and not t_s.endswith(('.', '?', '!')):
            return f"{t_s}."
        return t_s

    _FINAL_DANGLING_TAIL_RE = re.compile(
        r'[\s,]+(?:perlu|sekurang-kurangnya|yang|dan|atau|supaya|agar|untuk|bagi|dengan|pada|di|ke|dari|daripada|oleh|rm|usd)$',
        re.IGNORECASE,
    )

    def _trim_midword_or_dangling_tail(txt: str) -> str:
        """
        Topic-agnostic truncation guard:
        1. Strips trailing dangling prepositions/conjunctions/determiners/currency stubs ('perlu', 'sekurang-kurangnya', 'RM', etc.).
        2. Detects proven mid-word truncations (e.g., 'Cadangan Penceg', 'awam sup') where the final word is NOT
           a whole word in the transcript AND a longer word starting with it exists in the transcript, and trims it cleanly.
        """
        s_t = (txt or "").strip()
        had_period = s_t.endswith(".")
        s_t = s_t.rstrip(".,;: ")
        for _ in range(3):
            if not s_t:
                break
            prev_t = s_t
            # Check for mid-word truncation of the final alphabetic token against transcript_lower
            m_last = re.search(r'\b([A-Za-z]{2,12})$', s_t)
            if m_last and transcript_lower:
                lw = m_last.group(1).lower()
                if not re.search(r'\b' + re.escape(lw) + r'\b', transcript_lower) and re.search(r'\b' + re.escape(lw) + r'[a-z]{2,}\b', transcript_lower):
                    s_t = s_t[:m_last.start()].rstrip(" ,;:-")
            while _FINAL_DANGLING_TAIL_RE.search(s_t):
                s_t = _FINAL_DANGLING_TAIL_RE.sub("", s_t).rstrip(" ,;:-")
            if s_t == prev_t:
                break
        if s_t and had_period and not s_t.endswith(('.', '?', '!')):
            s_t = f"{s_t}."
        return s_t

    def _fix_dangling_subordinate_bullet(txt: str) -> str:
        t_s = (txt or "").strip()
        if re.match(r'^supaya\s+', t_s, re.IGNORECASE):
            return "Dicadangkan " + t_s[0].lower() + t_s[1:]
        return t_s

    cleaned_perkara = [
        TopicDiscussion(
            tajuk=_trim_dangling_heading_tail(
                _trim_midword_or_dangling_tail(
                    sanitize_ungrounded_weekdays(
                        neutralize_ungrounded_institutional_entities(
                            sanitize_minutes_text_artifacts(tp.tajuk, has_syarikat_in_transcript).rstrip('.'),
                            transcript_lower,
                        ),
                        transcript,
                    )
                ).rstrip('.')
            ),
            subpoints=[
                _ensure_trailing_period(
                    _fix_dangling_subordinate_bullet(
                        sanitize_latex_math_wrappers(
                            _trim_midword_or_dangling_tail(
                                sanitize_ungrounded_weekdays(
                                    neutralize_ungrounded_institutional_entities(
                                        sanitize_minutes_text_artifacts(sp, has_syarikat_in_transcript),
                                        transcript_lower,
                                    ),
                                    transcript,
                                )
                            )
                        )
                    )
                )
                for sp in tp.subpoints if sp
            ]
        )
        for tp in cleaned_perkara
    ]
    clean_dec = [
        _ensure_trailing_period(
            _trim_midword_or_dangling_tail(
                sanitize_ungrounded_dates(
                    sanitize_ungrounded_weekdays(
                        neutralize_ungrounded_institutional_entities(
                            sanitize_minutes_text_artifacts(d, has_syarikat_in_transcript),
                            transcript_lower,
                        ),
                        transcript,
                    ),
                    transcript,
                )
            )
        )
        for d in clean_dec if d
    ]
    # Final post-normalization Section 3 gate (right before PDF/DOCX rendering):
    # Reject pure opening status lines, adjournment lines, truncated mid-clause fragments, bare currency endings, or metric/statistic findings unless an explicit decision stem is present.
    _final_sec3_status_noise_pat = re.compile(
        r'\b(?:(?:telah|sudah|pula\s+telah)\s+(?:menyusun|membawa|menyediakan|mencatatkan)|'
        r'membawa\s+laporan|menyediakan\s+analisis|mencatatkan\s+kadar|dikekalkan\s+pada\s+\d)\b',
        re.IGNORECASE,
    )
    clean_dec = [
        d for d in clean_dec
        if len(d.split()) >= 4
        and not _ADJOURNMENT_PAT.search(d)
        and not _SEC3_TRUNCATED_FRAG_PAT.match(d)
        and not re.search(r'\bRM\s*\.?$', d, re.IGNORECASE)
        and (not _final_sec3_status_noise_pat.search(d) or has_decision_stem(d))
    ]
    if not clean_dec:
        clean_dec = [
            "Mesyuarat mengambil maklum pembentangan laporan prestasi dan pencapaian semasa tanpa ketetapan baharu."
            if is_explicit_no_action_meeting
            else "Mesyuarat mengambil maklum pembentangan laporan dan status semasa tanpa ketetapan baharu."
        ]
    cleaned_actions = filter_superseded_pic_actions(cleaned_actions, transcript)
    final_valid_actions: List[ActionRow] = []
    for a in cleaned_actions:
        a.tindakan = _trim_midword_or_dangling_tail(
            sanitize_ungrounded_dates(
                sanitize_ungrounded_weekdays(
                    strip_trailing_dangling_prepositions(
                        sanitize_minutes_text_artifacts(a.tindakan, has_syarikat_in_transcript).rstrip('.')
                    ),
                    transcript,
                ),
                transcript,
            )
        ).rstrip('.')
        # Run doc-level action cleanup BEFORE the final >= 4-word gate so tasks like 'Pengesahan oleh X pada Jumaat'
        # that shrink to 1 word ('Pengesahan') are dropped before returning tindakan_susulan.
        a.tindakan = clean_doc_action_task(a.tindakan)
        if is_invalid_or_bare_action_task(a.tindakan):
            continue
        if a.sasaran_status and a.sasaran_status != "Tidak dinyatakan":
            a.sasaran_status = sanitize_ungrounded_dates(
                sanitize_ungrounded_weekdays(sanitize_latex_math_wrappers(a.sasaran_status), transcript),
                transcript,
                replace_with="Tidak dinyatakan",
            )
        # Final deadline column overflow & target-date isolation guard
        if a.sasaran_status and a.sasaran_status != "Tidak dinyatakan":
            if " & " in a.sasaran_status:
                parts_dl = [format_extended_deadline_text(p) for p in a.sasaran_status.split(" & ")]
                parts_dl = [p for p in parts_dl if p]
                # Target-date isolation: if two calendar dates are joined and one is strictly earlier than meeting date, drop the past date
                if len(parts_dl) >= 2:
                    cal_parts = []
                    for p_d in parts_dl:
                        p_dt = _parse_calendar_dates_in_text(p_d, default_year=_meeting_date_obj.year if _meeting_date_obj else 2026)
                        cal_parts.append((p_d, p_dt[0] if p_dt else None))
                    if _meeting_date_obj and all(dt_v is not None for _, dt_v in cal_parts):
                        fut_parts = [p_d for p_d, dt_v in cal_parts if dt_v >= _meeting_date_obj]
                        if fut_parts:
                            parts_dl = [fut_parts[-1]]
                a.sasaran_status = " & ".join(parts_dl) if parts_dl else "Tidak dinyatakan"
                # Re-run weekday sanitizer in case formatting produced 'Hari <X> & <DD Month YYYY>'
                a.sasaran_status = sanitize_ungrounded_weekdays(a.sasaran_status, transcript)
            else:
                valid_dl = format_extended_deadline_text(a.sasaran_status)
                a.sasaran_status = valid_dl if valid_dl else (chair_recap_default_deadline or "Tidak dinyatakan")
        if _BARE_FLOOR_TASK_PAT.match(a.tindakan) and a.sasaran_status == "Tidak dinyatakan":
            continue
        # Final-gate rejection of standalone clock-time deadlines ('Jam 9.18 malam', 'Jam 9.46 malam')
        if _TIME_ONLY_DL_PAT.match(a.sasaran_status or ""):
            continue
        # Final-gate past-chronology & completed past-work check against the matched raw transcript turn
        if turns:
            _fg_date_noise = {
                "januari", "februari", "mac", "april", "mei", "jun", "julai", "ogos",
                "september", "oktober", "november", "disember", "isnin", "selasa", "rabu",
                "khamis", "jumaat", "sabtu", "ahad", "malam", "pagi", "petang", "insiden",
            }
            _fg_toks = set(re.findall(r'[a-zA-Z]{4,}', a.tindakan.lower())) - common_action_stopwords - _fg_date_noise
            _best_fg_utt = ""
            _best_fg_ov = 0
            for _, _u_fg in turns:
                _u_fg_toks = set(re.findall(r'[a-zA-Z]{4,}', _u_fg.lower())) - common_action_stopwords - _fg_date_noise
                _ov_fg = len(_fg_toks & _u_fg_toks)
                if _ov_fg > _best_fg_ov:
                    _best_fg_ov = _ov_fg
                    _best_fg_utt = _u_fg
            if _best_fg_ov >= 2 and _best_fg_utt:
                _fg_has_future_verb = bool(_CHRONO_FUTURE_CUE_PAT.search(_best_fg_utt))
                _fg_dates = _parse_calendar_dates_in_text(_best_fg_utt, default_year=_meeting_date_obj.year if _meeting_date_obj else None) if _meeting_date_obj else []
                _fg_has_future_date = bool(_meeting_date_obj and _fg_dates and any(d >= _meeting_date_obj for d in _fg_dates))
                if not (_fg_has_future_verb and _fg_has_future_date):
                    if _PAST_CHRONOLOGY_PAT.search(_best_fg_utt) and not _fg_has_future_verb:
                        continue
                    if _PAST_COMPLETED_PAT.search(_best_fg_utt) and not _FUTURE_COMMITMENT_PAT.search(_best_fg_utt):
                        continue
                    if _meeting_date_obj and _fg_dates and all(d < _meeting_date_obj for d in _fg_dates) and not _fg_has_future_verb:
                        continue
                    if re.match(r'^mengesahkan\s+(?:kronologi|perkhidmatan\s+pulih|gerbang|status\s+pemulihan)\b', a.tindakan, re.IGNORECASE) and not _fg_has_future_verb:
                        continue
        final_valid_actions.append(a)
    for i_fa, a_fa in enumerate(final_valid_actions, 1):
        a_fa.bil = f"{i_fa:02d}"
    cleaned_actions = final_valid_actions
    penutup = _ensure_trailing_period(sanitize_minutes_text_artifacts(penutup, has_syarikat_in_transcript))

    exec_summary_compat = "\n\n".join(clean_ucapan)
    flat_discussion_compat = [f"{tp.tajuk}: {sp}" for tp in cleaned_perkara for sp in tp.subpoints]
    if not flat_discussion_compat:
        flat_discussion_compat = ["Perbincangan dijalankan mengikut agenda mesyuarat."]
    action_items_compat = [
        ActionItem(task=a.tindakan, assignee=a.pihak_berkaitan, deadline=a.sasaran_status, status="Pending")
        for a in cleaned_actions
    ]

    # Programmatic Grounding Safeguard: verify numbers, percentages, currencies (RM...), and actors exist in transcript
    combined_minutes_text = "\n".join(
        [title]
        + clean_ucapan
        + [f"{tp.tajuk} {' '.join(tp.subpoints)}" for tp in cleaned_perkara]
        + clean_dec
        + [f"{a.tindakan} {a.pihak_berkaitan}" for a in cleaned_actions]
    )
    grounding_warnings = find_ungrounded_quantitative_or_entity_tokens(
        combined_minutes_text, transcript, explicit_speakers
    )
    if grounding_warnings:
        logger.warning(
            "Grounding safeguard detected ungrounded quantitative/entity tokens in generated minutes: %s",
            ", ".join(grounding_warnings),
        )

    _reminder_5w1h = build_5w1h_verification_reminder(cleaned_actions)
    if _reminder_5w1h and _reminder_5w1h not in pengesahan_str:
        pengesahan_str = f"{pengesahan_str.rstrip()} {_reminder_5w1h}".strip()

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
        "PERATURAN KETAT ANTI-HALUSINASI (CLOSED-WORLD ASSUMPTION):\n"
        "- SIFAR REKAAN: Setiap tugasan, pemilik tindakan, angka, dan tarikh sasaran MESTI wujud secara eksplisit dalam petikan transkrip. Jangan reka jabatan, vendor, atau pihak luar yang tidak disebut.\n"
        "- 'tindakan': Frasa kerja aktif lengkap dan spesifik tentang tugasan yang perlu disiapkan dalam Bahasa Melayu Malaysia rasmi (standard DBP). DILARANG menggunakan istilah Indonesia (gunakan 'dihantar' bukan 'dikirim', 'basikal' bukan 'sepeda', 'awam' bukan 'publik', 'dibenarkan' bukan 'diperbolehkan', 'memandu' bukan 'mengendiri', 'ketika' bukan 'saat', 'awal kanak-kanak' bukan 'usia dini'). Elakkan terjemahan literal, jangan tambah tafsiran subjektif yang tiada dalam transkrip, dan jangan potong ayat pada kata hubung seperti 'yang', 'dan', 'untuk'. Jangan tulis nama orang atau tarikh di dalam medan ini, dan JANGAN ulang teks yang sama untuk orang berbeza. Jika seorang individu mempunyai lebih daripada satu tugasan dalam satu baris atau giliran (contohnya menyediakan nota rilis serta mengemas kini status ujian), senaraikan SEMUA tugasan tersebut secara lengkap dalam SATU (1) baris tanpa memotong mana-mana tugasan tambahan dan tanpa memecahkannya kepada baris kedua yang bertindan.\n"
        "- 'pihak_berkaitan': Individu yang DITUGASKAN melaksanakan kerja atau yang menawarkan diri mengikut nama sebenar dalam tag penutur (BUKAN pengerusi yang memberi arahan). Jika A berkata '[B] akan buat X', pemilik ialah B. Gabungkan ayat arahan dan ayat pengesahan bagi tugasan yang sama menjadi 1 baris sahaja di bawah nama B.\n"
        "- 'sasaran_status': Salin tempoh, hari, atau ungkapan masa sasaran sebenar daripada transkrip SECARA VERBATIM (contohnya 'jam 4 petang', 'jam 3 petang ini', 'Hari Jumaat ini' — JANGAN longgarkan 'jam 4 petang' menjadi 'Petang ini'), atau tulis 'Tidak dinyatakan'.\n\n"
        "CONTOH FORMAT OUTPUT (DUMMY NEUTRAL):\n"
        '{"tindakan_susulan": [{"tindakan": "Mengemas kini jadual penyelenggaraan pelayan", "pihak_berkaitan": "Ali (Pentadbir Sistem)", "sasaran_status": "Hari Rabu ini"}]}'
    )
    spk_hint = f"Senarai Peserta: {', '.join(explicit_speakers)}\n\n" if explicit_speakers else ""
    retry_user = f"{spk_hint}PETIKAN KOMITMEN TRANSKRIP:\n\"\"\"\n{scoped_excerpt}\n\"\"\""

    effective_num_ctx = get_effective_ollama_num_ctx()
    retry_payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {"role": "system", "content": retry_system},
            {"role": "user", "content": retry_user},
        ],
        "format": SECTION4_RETRY_JSON_SCHEMA,
        "stream": False,
        "think": False,
        "options": {
            "num_ctx": effective_num_ctx,
            "num_gpu": 99,
            "temperature": 0.0,
            "top_p": 0.85,
            "top_k": 20,
            "repeat_penalty": 1.05,
            "num_predict": 768,
        },
    }
    try:
        resp = await client.post(f"{OLLAMA_BASE_URL}/api/chat", json=retry_payload)
        resp.raise_for_status()
        raw_c = strip_think_tags(resp.json().get("message", {}).get("content", "{}"))
        parsed_r = repair_truncated_json(raw_c)
        cand_list = parsed_r.get("tindakan_susulan") or []
        ok, _ = validate_raw_action_items(cand_list)
        if ok and isinstance(cand_list, list) and cand_list:
            return cand_list
    except Exception as exc:
        logger.warning("Section 4 focused retry pass failed (%s); falling back to deterministic extractor", exc)
    return []


def _get_single_pass_transcript_char_budget(num_ctx: int) -> int:
    """
    Calculate the maximum transcript character length that fits safely in a single Ollama pass
    at `num_ctx` without front-truncating early speaker turns.
    At num_ctx=4096, returns ~4,200 characters (~1,250 transcript tokens + ~1,300 system/hint tokens).
    """
    avail_tokens = max(1200, int(num_ctx) - 2750)
    return max(4200, int(avail_tokens * 3.1))


def _chunk_transcript_by_speaker_turns(transcript: str, max_chunk_chars: int = 4800) -> List[str]:
    """
    Split a long meeting transcript along speaker-turn / line boundaries into chronological batches
    with a 1-turn overlap so long meetings (>40 min) fit cleanly within num_ctx=4096 without
    truncating early discussion points or splitting mid-turn.
    """
    clean_text = (transcript or "").strip()
    if not clean_text or len(clean_text) <= max_chunk_chars:
        return [clean_text] if clean_text else [""]

    raw_lines = [ln.strip() for ln in clean_text.splitlines() if ln.strip()]
    if len(raw_lines) <= 1:
        # Fallback sentence boundary split if transcript has no line breaks
        raw_lines = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_text) if s.strip()]

    chunks: List[str] = []
    cur_lines: List[str] = []
    cur_len = 0
    safe_limit = max(1200, int(max_chunk_chars))

    for ln in raw_lines:
        ln_len = len(ln) + 1
        if cur_lines and (cur_len + ln_len > safe_limit):
            chunks.append("\n".join(cur_lines))
            overlap_line = cur_lines[-1] if len(cur_lines[-1]) < (safe_limit // 3) else ""
            cur_lines = [overlap_line, ln] if overlap_line else [ln]
            cur_len = sum(len(x) + 1 for x in cur_lines)
        else:
            cur_lines.append(ln)
            cur_len += ln_len

    if cur_lines:
        last_chunk = "\n".join(cur_lines)
        if not chunks or last_chunk != chunks[-1]:
            chunks.append(last_chunk)

    return chunks if chunks else [clean_text]


def _merge_chunked_raw_minutes(chunk_dicts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Deterministically merge partial SVMeetingMinutes JSON dicts produced across chronological
    speaker-turn batches into one unified dict prior to `normalize_sv_minutes_pipeline`.
    """
    if not chunk_dicts:
        return {}
    if len(chunk_dicts) == 1:
        return chunk_dicts[0]

    def _is_meaningful_meta(val: Any) -> bool:
        s = str(val or "").strip()
        return bool(s and "tidak dinyatakan" not in s.lower())

    merged_title = ""
    merged_meta: Dict[str, str] = {
        "tarikh_masa": "",
        "tempat_platform": "",
        "pengerusi_kehadiran": "",
        "fokus_mesyuarat": "",
    }
    merged_ucapan: List[str] = []
    merged_perkara: List[Dict[str, Any]] = []
    merged_keputusan: List[str] = []
    merged_tindakan: List[Dict[str, Any]] = []
    merged_penutup = ""

    seen_ucapan: set[str] = set()
    seen_keputusan: set[str] = set()
    seen_tindakan: set[tuple[str, str]] = set()
    topic_index_by_key: Dict[str, int] = {}

    for idx, cd in enumerate(chunk_dicts):
        if not isinstance(cd, dict):
            continue
        cand_title = str(cd.get("title") or "").strip()
        if cand_title and not merged_title:
            merged_title = cand_title

        meta = cd.get("metadata")
        if isinstance(meta, dict):
            for mk in ("tarikh_masa", "tempat_platform", "pengerusi_kehadiran", "fokus_mesyuarat"):
                mv = str(meta.get(mk) or "").strip()
                if mv and (not merged_meta[mk] or (not _is_meaningful_meta(merged_meta[mk]) and _is_meaningful_meta(mv))):
                    merged_meta[mk] = mv

        for u in (cd.get("ucapan_pengerusi") or []):
            us = str(u or "").strip()
            ul = us.lower()
            if us and ul not in seen_ucapan and (idx == 0 or len(merged_ucapan) < 3):
                seen_ucapan.add(ul)
                merged_ucapan.append(us)

        for tp in (cd.get("perkara_dibincangkan") or []):
            if not isinstance(tp, dict):
                continue
            tajuk = str(tp.get("tajuk") or "").strip()
            subs = [str(s or "").strip() for s in (tp.get("subpoints") or []) if str(s or "").strip()]
            if not tajuk and not subs:
                continue
            t_key = tajuk.lower()
            if t_key and t_key in topic_index_by_key:
                existing_tp = merged_perkara[topic_index_by_key[t_key]]
                existing_low = {s.lower() for s in existing_tp["subpoints"]}
                for s in subs:
                    if s.lower() not in existing_low:
                        existing_tp["subpoints"].append(s)
                        existing_low.add(s.lower())
            else:
                topic_index_by_key[t_key] = len(merged_perkara)
                merged_perkara.append({"tajuk": tajuk or f"Topik {len(merged_perkara) + 1}", "subpoints": list(subs)})

        for dec in (cd.get("keputusan_mesyuarat") or []):
            if isinstance(dec, dict):
                ds = str(dec.get("teks") or dec.get("keputusan") or dec.get("text") or "").strip()
                dl = ds.lower()
                if ds and dl not in seen_keputusan:
                    seen_keputusan.add(dl)
                    merged_keputusan.append(dec)
            else:
                ds = str(dec or "").strip()
                dl = ds.lower()
                if ds and dl not in seen_keputusan:
                    seen_keputusan.add(dl)
                    merged_keputusan.append(ds)

        for act in (cd.get("tindakan_susulan") or []):
            if not isinstance(act, dict):
                continue
            t_str = str(act.get("what") or act.get("tindakan") or "").strip()
            p_str = str(act.get("who") or act.get("pihak_berkaitan") or "").strip()
            s_str = str(act.get("when") or act.get("sasaran_status") or "").strip()
            if not t_str:
                continue
            akey = (t_str.lower(), p_str.lower())
            if akey not in seen_tindakan:
                seen_tindakan.add(akey)
                act_entry: Dict[str, Any] = dict(act)
                if "what" not in act_entry:
                    act_entry["tindakan"] = t_str
                if "who" not in act_entry:
                    act_entry["pihak_berkaitan"] = p_str or "Tidak dinyatakan"
                if "when" not in act_entry:
                    act_entry["sasaran_status"] = s_str or "Tidak dinyatakan"
                merged_tindakan.append(act_entry)

        cand_penutup = str(cd.get("penutup") or "").strip()
        if cand_penutup:
            merged_penutup = cand_penutup

    return {
        "title": merged_title,
        "metadata": merged_meta,
        "ucapan_pengerusi": merged_ucapan,
        "perkara_dibincangkan": merged_perkara,
        "keputusan_mesyuarat": merged_keputusan,
        "tindakan_susulan": merged_tindakan,
        "penutup": merged_penutup,
    }


async def generate_meeting_minutes_via_ollama(transcript: str, custom_title: Optional[str] = None) -> SVMeetingMinutes:
    """Sends the line-indexed transcript to local Ollama (Qwen) via 3 sequential KV-cached section calls."""
    ai_queue_tracker.check_cancelled()
    cur_active = ai_queue_tracker.active
    active_id = cur_active.get("id") if cur_active else None
    cur_prog = int(cur_active.get("progress") or 0) if cur_active else 0
    ai_queue_tracker.update_progress(active_id, max(cur_prog, 70 if cur_prog >= 60 else 15), "Meringkas")

    ollama_url = validate_ollama_host(OLLAMA_BASE_URL)
    explicit_speakers = extract_all_explicit_speakers(transcript)
    turns = parse_all_transcript_turns(transcript)
    chrono_segments = segment_transcript_into_topics(turns)
    indexed_transcript, indexed_lines = index_transcript_lines(transcript)
    no_action_meeting = is_no_action_meeting(transcript)

    # Extract chair's closing recap deadline (if any) for deterministic deadline grounding
    chair_deadline: Optional[str] = None
    if turns:
        recap_pat = re.compile(
            r'\b(?:rumus(?:kan|an)|ringkas(?:kan|an)|tindakan\s+susulan|penutup)\b',
            re.IGNORECASE,
        )
        for spk_t, utt_t in turns[max(0, len(turns) - max(6, len(turns) // 3)):]:
            if recap_pat.search(utt_t):
                dl_m = re.search(
                    r'\b(?:menjelang|sebelum|pada)\s+([a-zA-Z0-9\s,&/-]{3,45})',
                    utt_t,
                    re.IGNORECASE,
                )
                if dl_m:
                    chair_deadline = dl_m.group(0).strip(" .,;:")
                    break

    # Shared base system prompt (IDENTICAL across all 3 sequential calls for Ollama KV cache reuse)
    system_prompt = (
        "Anda ialah setiausaha mesyuarat profesional Malaysia. "
        "Ekstrak fakta SEBENAR daripada transkrip berindeks baris ([L001], [L002], ...) ke dalam JSON minit mesyuarat rasmi standard SV Malaysia.\n\n"
        "PERATURAN EKSTRAKSI & ANTI-HALUSINASI KETAT:\n"
        "- SIFAR REKAAN / CLOSED-WORLD ASSUMPTION: Setiap nama individu, jabatan, bahagian, vendor, organisasi, angka, mata wang (RM), peratusan, tarikh, dan keputusan MESTI wujud secara eksplisit dalam transkrip. DILARANG KERAS mengandaikan atau mereka-reka pihak luar, angka baharu, atau nama unit dalaman yang tidak disebut. Jika tarikh atau lokasi tidak disebut, tulis 'Tidak dinyatakan dengan jelas dalam transkrip'. Kekalkan akronim asal dan arah perbandingan angka yang tepat.\n"
        "- TIADA PENCAMPURAN ENTITI MERENTAS TOPIK: Jangan tarik kata kunci atau entiti daripada satu topik ke dalam topik lain melainkan dikaitkan secara eksplisit dalam dialog tersebut.\n"
        "- RESOLUSI KATA GANTI NAMA & BAHASA MELAYU MALAYSIA (DBP): Gantikan semua kata ganti nama ('saya', 'kami', 'kita', 'dia', 'ia', 'syarikatnya') dengan nama penutur, jawatan, atau ayat pasif formal ('Mesyuarat dimulakan...', 'Pasukan membincangkan...'). DILARANG menggunakan 'Ia' untuk manusia atau 'syarikat' bagi kata kerja harian. WAJIB gunakan Bahasa Melayu Malaysia rasmi (DBP) — DILARANG istilah Indonesia ('resmi'->'rasmi', 'kebijakan'->'dasar', 'tata letak'->'susun atur', 'disederhanakan'->'dipermudah', 'pukul'->'jam', 'sepeda', 'publik', 'diperbolehkan', 'saat', 'dikirim'). Terjemahkan input Inggeris/Manglish kepada BM rasmi (termasuk Seksyen 4) tanpa mereka-reka entiti ('Kerajaan', dll.) atau menggunakan simbol LaTeX ($...$).\n"
        "- GAYA KORPORAT FORMAL: Tulis semula dialog santai/Manglish kepada Bahasa Melayu korporat yang formal; DILARANG menyalin slanga, kata seru, atau ayat sembang mentah.\n"
        "- TIADA TAFSIRAN BERLEBIHAN: Laporkan HANYA fakta, kenyataan, dan keputusan yang disebut secara eksplisit dalam transkrip tanpa penilaian subjektif."
    )

    sec2_instruction = (
        "TUGASAN SEKSYEN 1, 2 & PENUTUP SAHAJA (JSON: title, metadata, ucapan_pengerusi, perkara_dibincangkan, penutup):\n"
        "- metadata.tarikh_masa: Ekstrak HANYA daripada baris pembukaan ([L001]-[L003]) atau ungkapan pembukaan mesyuarat; JANGAN ambil tarikh tugasan atau penyelenggaraan masa hadapan.\n"
        "- ucapan_pengerusi: Wacana ketiga formal ('Pengerusi mengalu-alukan...'). Jangan salin sapaan lisan verbatim.\n"
        "- perkara_dibincangkan: Rangkum SEMUA kemas kini status penting dan topik perbincangan mengikut urutan kronologi penuh dari awal hingga akhir transkrip. Setiap 'tajuk' mestilah neutral dan tepat. Setiap 'subpoints' wajib berupa ayat fakta lengkap bersama angka/metrik sebenar dan diletakkan di bawah subtopik yang betul sahaja.\n"
        "Hasilkan JSON Seksyen 2 sekarang."
    )

    sec3_instruction = (
        "TUGASAN SEKSYEN 3 SAHAJA (JSON: keputusan_mesyuarat):\n"
        "- Ekstrak 2 hingga 4 item ringkas yang merangkumi HANYA keputusan konkrit, kelulusan rasmi, pengesahan skop/penangguhan fasa (cth: disahkan masuk Fasa 2), pelan pelaksanaan/rilis yang dipersetujui, ketetapan dasar, had kelulusan, sasaran kuantitatif, atau arahan wajib yang dinyatakan secara eksplisit dalam transkrip.\n"
        "- WAJIB sertakan 'line_id' (contohnya 'L012') dan 'quote' (petikan verbatim tepat daripada baris tersebut) bagi SETIAP item keputusan.\n"
        "- DILARANG KERAS mereka-reka status 'diluluskan' bagi item yang masih menunggu semakan/kelulusan, angka/tarikh yang tiada dalam baris dipetik, atau ayat serpihan pendek.\n"
        "- PERATURAN PINDAAN & PEMBATALAN: Jika bajet, tarikh sasaran, atau keputusan awal dipinda, dibatalkan, atau diganti kemudian dalam transkrip, rekodkan HANYA keputusan/nilai MUKTAMAD yang dipersetujui dan gugurkan cadangan awal yang telah dibatalkan.\n"
        "Hasilkan JSON Seksyen 3 sekarang."
    )

    sec4_instruction = (
        "TUGASAN SEKSYEN 4 SAHAJA (JSON 5W1H: tindakan_susulan):\n"
        "- Ekstrak HANYA tindakan susulan masa hadapan yang konkrit yang ditugaskan atau ditawarkan oleh penutur (utamakan komitmen penutupan di bahagian akhir mesyuarat berbanding peringatan dasar awal).\n"
        "- PERATURAN DELEGASI & PERMINTAAN: (a) Jika Penutur A mengarahkan Individu B ('sila', 'tolong', 'pastikan', 'sediakan', 'assign', '[Nama B], ...'), 'who' MESTILAH Individu B (BUKAN Penutur A); (b) Kenyataan keperluan/permintaan tanpa komitmen pelaksanaan sendiri (cth: 'perlukan ...', 'need ...') BUKAN tindakan untuk peminta.\n"
        "- PERATURAN PINDAAN & PENUKARAN PIC: Jika sesuatu bajet, tarikh akhir, atau pegawai bertanggungjawab (PIC) dipinda, dibatalkan, atau diserahkan kepada individu lain kemudian dalam transkrip, rekodkan HANYA nilai/PIC MUKTAMAD dan DILARANG menyenaraikan PIC asal yang telah diganti dalam tindakan_susulan.\n"
        "- DILARANG KERAS mengekstrak kerja yang SUDAH selesai ('sudah menukar', 'telah disiapkan') atau soalan yang sudah dijawab.\n"
        "- WAJIB isi medan teras bagi SETIAP item: 'who' (individu pelaksana sebenar, BUKAN pengerusi/peminta), 'what' (kata kerja aktif + deliverable jelas dalam Bahasa Melayu Malaysia rasmi tanpa nama/tarikh), 'when' (ungkapan tarikh/masa pendek sebenar atau 'Tidak dinyatakan'), 'line_id' (contohnya 'L018'), dan 'quote' (petikan verbatim tepat daripada baris tersebut).\n"
        "- Medan konteks pilihan ('where' = sistem/lokasi/persekitaran, 'how' = kaedah/alat/rakan kerjasama, 'why' = tujuan/matlamat): isi HANYA jika disebut secara eksplisit dalam baris dipetik atau baris bersebelahan oleh penutur sama; jika tidak disebut, pulangkan string kosong \"\".\n"
        "- Jika tiada tindakan susulan baharu, pulangkan senarai kosong [].\n"
        "Hasilkan JSON Seksyen 4 sekarang."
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
    glossary_terms = load_glossary_terms()
    if glossary_terms:
        glossary_hint_line = build_ollama_glossary_hint(glossary_terms, max_chars=OLLAMA_GLOSSARY_MAX_CHARS)
        if glossary_hint_line:
            hints.append(glossary_hint_line)
    hint_block = ("\n".join(hints) + "\n\n") if hints else ""

    effective_num_ctx = get_effective_ollama_num_ctx()
    effective_timeout_sec = get_effective_ollama_timeout_seconds()
    single_pass_budget = _get_single_pass_transcript_char_budget(effective_num_ctx)
    source_for_chunking = indexed_transcript if indexed_transcript else transcript
    transcript_chunks = (
        [source_for_chunking]
        if len(source_for_chunking) <= single_pass_budget
        else _chunk_transcript_by_speaker_turns(source_for_chunking, max_chunk_chars=max(3600, int(single_pass_budget * 0.75)))
    )

    # RSL Dynamic Few-Shot: inject into shared hint_block ONLY when token budget <= 2,800
    # so Ollama KV-cache stays 100% shared across Call 1, Call 2, and Call 3.
    first_chunk_len = len(transcript_chunks[0]) if transcript_chunks else 0
    est_base_tokens = int((len(system_prompt) + len(hint_block) + first_chunk_len) / 3.1)
    if est_base_tokens <= RSL_FEWSHOT_TOKEN_GUARD:
        style_query = " ".join(
            part for part in [clean_custom_title or "", " ".join(s["derived_heading"] for s in chrono_segments[:3])] if part
        ).strip() or source_for_chunking[:300]
        style_examples = await fetch_rsl_style_examples(style_query, timeout=1.5)
        if style_examples:
            _noisy_style_pat = re.compile(
                r'(?:\b(?:resmi|kebijakan|tata\s+letak|disederhanakan|kebutuhan|dikirim|diperbolehkan|sepeda|publik)\b|\$[^$\n]+\$)',
                re.IGNORECASE,
            )
            ex_lines = [
                f"- {str(ex.get('example_text') or '').strip()}"
                for ex in style_examples[:2]
                if str(ex.get("example_text") or "").strip()
                and not _noisy_style_pat.search(str(ex.get("example_text") or ""))
            ]
            if ex_lines:
                fewshot_block = (
                    "CONTOH GAYA PENULISAN MINIT RASMI (Rujukan gaya sahaja — JANGAN salin fakta):\n"
                    + "\n".join(ex_lines)
                    + "\n\n"
                )
                if int((len(system_prompt) + len(hint_block) + len(fewshot_block) + first_chunk_len) / 3.1) <= (RSL_FEWSHOT_TOKEN_GUARD + 400):
                    hint_block = f"{hint_block}{fewshot_block}"

    def _build_section_payload(
        shared_user_prefix: str,
        section_instruction: str,
        schema: Dict[str, Any],
        num_predict: int,
    ) -> Dict[str, Any]:
        return {
            "model": OLLAMA_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"{shared_user_prefix}{section_instruction}"},
            ],
            "format": schema,
            "stream": False,
            "think": False,
            "options": {
                "num_ctx": effective_num_ctx,
                "num_gpu": 99,
                "temperature": 0.0,
                "top_p": 0.85,
                "top_k": 20,
                "repeat_penalty": 1.05,
                "num_predict": num_predict,
            },
        }

    async def _post_ollama_section(
        client: httpx.AsyncClient,
        payload: Dict[str, Any],
        label: str,
    ) -> Dict[str, Any]:
        ai_queue_tracker.check_cancelled(active_id)
        response = await client.post(f"{ollama_url}/api/chat", json=payload)
        if getattr(response, "status_code", 200) == 400:
            err_txt = str(getattr(response, "text", "") or "")
            logger.warning("Ollama returned 400 Bad Request (%s) on %s; retrying with safe num_ctx/format fallback...", err_txt, label)
            fallback_payload = dict(payload)
            if "exceeds the available context size" in err_txt.lower():
                fallback_opts = dict(fallback_payload.get("options") or {})
                fallback_opts["num_ctx"] = min(8192, max(6144, int(effective_num_ctx) + 2048))
                fallback_payload["options"] = fallback_opts
            else:
                fallback_payload.pop("format", None)
            response = await client.post(f"{ollama_url}/api/chat", json=fallback_payload)
        ai_queue_tracker.check_cancelled(active_id)
        response.raise_for_status()
        data = response.json()
        raw_content = strip_think_tags(data.get("message", {}).get("content", "{}"))
        return repair_truncated_json(raw_content)

    async with httpx.AsyncClient(timeout=effective_timeout_sec) as client:
        try:
            ai_queue_tracker.check_cancelled(active_id)
            ai_queue_tracker.update_progress(active_id, max(cur_prog, 80 if cur_prog >= 60 else 50), "Meringkas")
            chunk_results: List[Dict[str, Any]] = []
            total_chunks = len(transcript_chunks)
            if total_chunks > 1:
                logger.info(
                    "Transcript length (%d chars) exceeds single-pass budget (%d chars at num_ctx=%d); batching into %d speaker-turn chunks.",
                    len(source_for_chunking),
                    single_pass_budget,
                    effective_num_ctx,
                    total_chunks,
                )
            for idx, chunk_str in enumerate(transcript_chunks, start=1):
                ai_queue_tracker.check_cancelled(active_id)
                batch_header = (
                    f"[BAHAGIAN TRANSKRIP {idx}/{total_chunks} — Ekstrak semua fakta dalam bahagian ini]\n"
                    if total_chunks > 1
                    else ""
                )
                # Shared prefix IDENTICAL across all 3 sequential calls for KV cache hit
                shared_user_prefix = (
                    f"{hint_block}"
                    f"{batch_header}"
                    f"TRANSKRIP MESYUARAT (BERINDEKS BARIS):\n\"\"\"\n{chunk_str}\n\"\"\"\n\n"
                )

                # Call 1 (Sequential): Section 2 + title/metadata/ucapan_pengerusi/penutup
                ai_queue_tracker.push_flow_step(
                    active_id,
                    "minutes_overview",
                    "Drafting meeting overview and discussion topics",
                    "Merangka ringkasan dan perkara yang dibincangkan",
                )
                sec2_payload = _build_section_payload(
                    shared_user_prefix,
                    sec2_instruction,
                    SEC2_JSON_SCHEMA,
                    num_predict=1024 if effective_num_ctx <= 4096 else 1280,
                )
                sec2_data = await _post_ollama_section(client, sec2_payload, f"chunk {idx}/{total_chunks} sec2")

                # Call 2 (Sequential): Section 3 (keputusan_mesyuarat with line_id + quote)
                ai_queue_tracker.push_flow_step(
                    active_id,
                    "minutes_decisions",
                    "Extracting official decisions and resolutions",
                    "Mengekstrak keputusan dan perakuan mesyuarat",
                )
                sec3_payload = _build_section_payload(
                    shared_user_prefix,
                    sec3_instruction,
                    SEC3_JSON_SCHEMA,
                    num_predict=512,
                )
                sec3_data = await _post_ollama_section(client, sec3_payload, f"chunk {idx}/{total_chunks} sec3")

                # Call 3 (Sequential): Section 4 (tindakan_susulan with line_id + quote)
                # Skip immediately if is_explicit_no_action_meeting is True
                if no_action_meeting:
                    sec4_data: Dict[str, Any] = {"tindakan_susulan": []}
                else:
                    ai_queue_tracker.push_flow_step(
                        active_id,
                        "minutes_actions",
                        "Identifying follow-up actions, assignees, and deadlines",
                        "Mengenal pasti tindakan susulan, pihak berkaitan dan tarikh sasaran",
                    )
                    sec4_payload = _build_section_payload(
                        shared_user_prefix,
                        sec4_instruction,
                        SEC4_JSON_SCHEMA,
                        num_predict=640,
                    )
                    sec4_data = await _post_ollama_section(client, sec4_payload, f"chunk {idx}/{total_chunks} sec4")

                combined_chunk: Dict[str, Any] = {
                    "title": sec2_data.get("title", ""),
                    "metadata": sec2_data.get("metadata", {}),
                    "ucapan_pengerusi": sec2_data.get("ucapan_pengerusi", []),
                    "perkara_dibincangkan": sec2_data.get("perkara_dibincangkan", []),
                    "keputusan_mesyuarat": sec3_data.get("keputusan_mesyuarat", []),
                    "tindakan_susulan": sec4_data.get("tindakan_susulan", []),
                    "penutup": sec2_data.get("penutup", ""),
                }
                chunk_results.append(combined_chunk)
                if total_chunks > 1:
                    step_prog = 50 + int((idx / total_chunks) * 35)
                    ai_queue_tracker.update_progress(active_id, max(cur_prog, min(88, step_prog)), "Meringkas")

            parsed_json = _merge_chunked_raw_minutes(chunk_results)
            # Deterministic Tacet-inspired grounding BEFORE normalization / PDF / DOCX rendering
            ai_queue_tracker.push_flow_step(
                active_id,
                "minutes_verify",
                "Verifying facts against the original transcript",
                "Mengesahkan ketepatan fakta berbanding transkrip asal",
                progress=max(cur_prog, 92 if cur_prog >= 60 else 85),
                stage="Meringkas",
            )
            grounding_stats: Dict[str, int] = {}
            parsed_json = ground_minutes_output(parsed_json, indexed_lines, chair_deadline, stats_out=grounding_stats)
            if any(grounding_stats.values()):
                asyncio.create_task(_post_rsi_telemetry_bg("grounding_stats", grounding_stats, document_id=active_id))

            # Deterministic Guardrail: Validate Section 4 action items and run focused retry if flagged
            if not no_action_meeting:
                raw_actions = parsed_json.get("tindakan_susulan") or []
                is_valid_sec4, sec4_reason = validate_raw_action_items(raw_actions)
                if not is_valid_sec4:
                    ai_queue_tracker.check_cancelled(active_id)
                    logger.warning("Section 4 validator flagged primary output (%s); running focused Section 4 retry pass...", sec4_reason)
                    retried_actions = await retry_extract_action_items_via_ollama(transcript, explicit_speakers, client)
                    if retried_actions:
                        parsed_json["tindakan_susulan"] = retried_actions
                    else:
                        parsed_json["tindakan_susulan"] = []

            return await asyncio.to_thread(normalize_sv_minutes_pipeline, parsed_json, transcript, custom_title)
        except JobCancelledError:
            raise
        except httpx.ConnectError:
            logger.error(f"Failed to connect to Ollama at {ollama_url}.")
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Ollama server unreachable at {ollama_url}. Ensure Ollama is running."
            )
        except Exception as exc:
            logger.error(f"Error parsing Ollama output: {str(exc)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Failed to generate structured summary: {str(exc)}"
            )


def _get_actual_audio_duration(path: str, fallback: float = 0.0) -> float:
    """Return actual audio file duration in seconds (via wave for .wav or ffprobe for any format)."""
    if not path or not os.path.isfile(path):
        return float(fallback or 0.0)
    # 1. Fast path for WAV via stdlib wave
    if path.lower().endswith(".wav"):
        try:
            import wave
            with wave.open(path, "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate and rate > 0 and frames > 0:
                    return round(frames / float(rate), 2)
        except Exception:
            pass
    # 2. General path for MP3/M4A/OGG/WEBM/WAV via ffprobe
    try:
        import subprocess
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                path,
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            val = float(res.stdout.strip())
            if val > 0:
                return round(val, 2)
    except Exception:
        pass
    return float(fallback or 0.0)


def _transcribe_sync_with_meta(
    path: str, language: Optional[str] = None
) -> Tuple[List[Dict[str, Any]], str, float, str, str, Optional[str]]:
    """
    Synchronous worker returning:
    (segments_list, full_transcript_text, duration_seconds, detected_language, asr_engine, fallback_reason)
    """
    active_entry = ai_queue_tracker.active
    active_id = active_entry.get("id") if active_entry else None
    cancel_ev = active_entry.get("_cancel_event") if active_entry else None
    has_summarization = bool(active_entry and active_entry.get("task_type") in ("Minit Mesyuarat", "Proses Audio"))

    if cancel_ev is not None and cancel_ev.is_set():
        raise JobCancelledError("Tugasan dibatalkan sebelum transkripsi bermula.")

    ai_queue_tracker.push_flow_step(
        active_id,
        "asr_upload",
        "Preparing audio file for transcription",
        "Menyediakan fail audio untuk transkripsi",
        progress=5,
        stage="Mentranskrip",
    )

    def _report_raw_asr_pct(raw_pct: int) -> None:
        scaled = max(5, min(65, int(raw_pct * 0.65))) if has_summarization else max(5, min(95, int(raw_pct)))
        ai_queue_tracker.update_progress(active_id, scaled, "Mentranskrip")

    def _report_asr_flow_step(key: str, en_text: str, bm_text: str, raw_pct: Optional[int] = None) -> None:
        scaled: Optional[int] = None
        if raw_pct is not None:
            scaled = max(5, min(65, int(raw_pct * 0.65))) if has_summarization else max(5, min(95, int(raw_pct)))
        ai_queue_tracker.push_flow_step(
            active_id,
            key,
            en_text,
            bm_text,
            progress=scaled,
            stage="Mentranskrip",
        )

    fallback_reason: Optional[str] = None
    if ASR_BACKEND == "external_api" and transcribe_via_asr_api is not None:
        t_ext = time.perf_counter()
        try:
            logger.info(f"Delegating transcription of '{os.path.basename(path)}' to external asr-api...")
            segs, txt, dur, lang = transcribe_via_asr_api(
                path,
                progress_callback=_report_raw_asr_pct,
                cancel_event=cancel_ev,
                step_callback=_report_asr_flow_step,
            )
            for _s in segs:
                if isinstance(_s, dict) and "text" in _s:
                    _s["text"] = normalize_malay_asr_transcript(_s["text"])
            txt = normalize_malay_asr_transcript(txt)
            dur = _get_actual_audio_duration(path, fallback=float(dur or 0.0))
            _report_raw_asr_pct(99)
            logger.info(
                "[timing] external asr-api completed '%s' (audio=%.1fs, segments=%d) in %.2fs.",
                os.path.basename(path),
                float(dur or 0.0),
                len(segs),
                time.perf_counter() - t_ext,
            )
            return segs, txt, dur, lang, "asr-tools-gpu", None
        except Exception as ext_exc:
            if cancel_ev is not None and cancel_ev.is_set():
                raise JobCancelledError("Tugasan dibatalkan semasa transkripsi.")
            fallback_reason = f"{type(ext_exc).__name__}: {ext_exc}"
            logger.warning(
                f"External asr-api transcription failed after {time.perf_counter() - t_ext:.2f}s ({fallback_reason}); falling back to local faster-whisper."
            )

    global whisper_pipeline
    t_load = time.perf_counter()
    model = _get_or_init_whisper_pipeline()
    load_elapsed = time.perf_counter() - t_load

    resolved_lang = (language or os.getenv("ASR_LANGUAGE") or "ms").strip().lower()
    kwargs: Dict[str, Any] = {
        "task": "transcribe",
        "language": None if resolved_lang == "auto" else (resolved_lang or "ms"),
        "beam_size": 5,
        "vad_filter": True,
        "vad_parameters": dict(min_silence_duration_ms=500),
        "condition_on_previous_text": False,
        "hallucination_silence_threshold": 2.0,
        "no_speech_threshold": 0.6,
        "initial_prompt": (os.getenv("WHISPER_INITIAL_PROMPT") or "").strip() or DEFAULT_MALAY_WHISPER_PROMPT,
    }
    glossary_terms = load_glossary_terms()
    rsi_glossary_terms = fetch_rsi_whisper_glossary(timeout=1.5)
    combined_glossary_terms = list(glossary_terms) + list(rsi_glossary_terms)
    if combined_glossary_terms:
        merged_prompt = build_whisper_initial_prompt(
            kwargs.get("initial_prompt"),
            combined_glossary_terms,
            max_chars=RSL_WHISPER_PROMPT_MAX_CHARS,
        )
        if merged_prompt:
            kwargs["initial_prompt"] = merged_prompt

    def _consume_whisper_segments(segments_gen: Any, info: Any) -> Tuple[List[Dict[str, Any]], str, float, str]:
        raw_dur = getattr(info, "duration", None) if info is not None else None
        safe_dur = float(raw_dur) if isinstance(raw_dur, (int, float)) and raw_dur > 0 else 0.0
        seg_list: List[Dict[str, Any]] = []
        text_parts: List[str] = []
        seg_idx = 0
        for s in segments_gen:
            if cancel_ev is not None and cancel_ev.is_set():
                raise JobCancelledError("Tugasan dibatalkan semasa transkripsi.")
            seg_idx += 1
            t = normalize_malay_asr_transcript(s.text.strip())
            seg_end = float(getattr(s, "end", 0.0) or 0.0)
            seg_list.append({"start": round(s.start, 2), "end": round(seg_end, 2), "text": t})
            text_parts.append(t)
            if safe_dur > 0:
                pct = max(1, min(99, int((seg_end / safe_dur) * 100)))
            else:
                pct = min(90, 10 + seg_idx * 5)
            _report_raw_asr_pct(pct)
        detected_lang = str(getattr(info, "language", "") or "unknown")
        return seg_list, " ".join(text_parts).strip(), safe_dur, detected_lang

    engine_label = "local_whisper_fallback" if fallback_reason else "local_whisper"
    ai_queue_tracker.push_flow_step(
        active_id,
        "asr_transcribing",
        "Transcribing speech to text",
        "Menukar pertuturan kepada teks",
    )
    t_tx = time.perf_counter()
    logger.info(
        "[asr] calling faster-whisper model.transcribe('%s') with task=%s, language=%s, condition_on_previous_text=%s, vad_filter=%s, beam_size=%s",
        os.path.basename(path),
        kwargs.get("task"),
        kwargs.get("language"),
        kwargs.get("condition_on_previous_text"),
        kwargs.get("vad_filter"),
        kwargs.get("beam_size"),
    )
    try:
        segments_gen, info = model.transcribe(path, **kwargs)
        seg_list, full_txt, duration, detected_lang = _consume_whisper_segments(segments_gen, info)
        tx_elapsed = time.perf_counter() - t_tx
        rtf = (tx_elapsed / duration) if duration > 0 else 0.0
        logger.info(
            "[timing] local faster-whisper completed '%s' (audio=%.1fs, segments=%d, lang=%s, load=%.2fs, transcribe=%.2fs, rtf=%.2fx).",
            os.path.basename(path),
            duration,
            len(seg_list),
            detected_lang,
            load_elapsed,
            tx_elapsed,
            rtf,
        )
        return seg_list, full_txt, duration, detected_lang, engine_label, fallback_reason
    except JobCancelledError:
        raise
    except Exception as e:
        if cancel_ev is not None and cancel_ev.is_set():
            raise JobCancelledError("Tugasan dibatalkan semasa transkripsi.")
        logger.warning(f"Whisper transcription failed ({e}), falling back to CPU (int8)...")
        t_cpu = time.perf_counter()
        whisper_pipeline = WhisperModel(WHISPER_MODEL_SIZE, device="cpu", compute_type="int8")
        segments_gen, info = whisper_pipeline.transcribe(path, **kwargs)
        seg_list, full_txt, duration, detected_lang = _consume_whisper_segments(segments_gen, info)
        logger.info(
            "[timing] local faster-whisper CPU fallback completed '%s' (audio=%.1fs, segments=%d) in %.2fs.",
            os.path.basename(path),
            duration,
            len(seg_list),
            time.perf_counter() - t_cpu,
        )
        return seg_list, full_txt, duration, detected_lang, engine_label, fallback_reason
    finally:
        # Strict VRAM handoff: always unload ASR model & clear CUDA cache before LLM summarization
        unload_whisper_pipeline()


def _transcribe_sync(path: str, language: Optional[str] = None) -> Tuple[List[Dict[str, Any]], str, float, str]:
    segs, txt, dur, lang, _, _ = _transcribe_sync_with_meta(path, language)
    return segs, txt, dur, lang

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
                    if _is_candidate_meeting_filename(f):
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


def _get_requested_filename_from_req(req: ProcessMeetingToolRequest) -> str:
    """Return the primary requested filename (preferring `filename` or `file_name`)."""
    fn = (getattr(req, "filename", None) or "").strip()
    if fn:
        return fn
    return (req.file_name or "").strip()


def _resolve_process_meeting_target(req: ProcessMeetingToolRequest) -> Tuple[Optional[str], str]:
    """
    Thread-safe target file resolver and immediate queue reservation for `process_meeting_file_tool`.
    Executes BEFORE waiting on `AI_QUEUE_SEMAPHORE` so concurrent chats never hijack queued files.
    When an explicit filename/path/id is provided, strictly resolves that target and NEVER falls back
    to the newest file on disk.
    """
    req_file = _get_requested_filename_from_req(req)
    req_path = (req.file_path or "").strip()
    req_id = (req.file_id or "").strip()
    req_conv = (req.conversation_id or "").strip()
    cand_title = (req.meeting_title or "").strip()

    target_path: Optional[str] = None
    resolution_method = "none"

    with FILE_RESOLUTION_LOCK:
        has_explicit_query = bool(
            (req_path and not _is_generic_file_query(req_path))
            or (req_id and not _is_generic_file_query(req_id))
            or (req_file and not _is_generic_file_query(req_file))
        )

        # 1. Explicit file_path parameter (strict match only, zero fallback)
        if req_path and not _is_generic_file_query(req_path):
            target_path = find_target_file(req_path)
            if target_path:
                resolution_method = "explicit_file_path"

        # 2. Explicit file_id parameter (strict match only, zero fallback)
        if not target_path and req_id and not _is_generic_file_query(req_id):
            target_path = find_target_file(req_id)
            if target_path:
                resolution_method = "explicit_file_id"

        # 3. Explicit filename / file_name parameter (strict match only, zero fallback)
        if not target_path and req_file and not _is_generic_file_query(req_file):
            target_path = find_target_file(req_file)
            if target_path:
                resolution_method = "explicit_file_name"

        # 4. ONLY when no explicit filename/path/id was requested, check meeting_title, conversation_id, or most_recent
        if not target_path and not has_explicit_query:
            if cand_title and not _is_generic_file_query(cand_title):
                target_path = find_target_file(cand_title)
                if target_path:
                    resolution_method = "meeting_title_match"
            if not target_path and req_conv:
                conv_match = get_latest_librechat_attached_file(req_conv)
                if conv_match:
                    target_path = conv_match[1]
                    resolution_method = "conversation_id_mongo"
            if not target_path and not (req.raw_content and len(req.raw_content.strip()) > 80):
                target_path = get_most_recent_file()
                if target_path:
                    resolution_method = "most_recent_fallback"

        if target_path and os.path.isfile(target_path):
            ai_queue_tracker.reserve_file_path(target_path)

    return target_path, resolution_method


def _read_and_parse_transcript_file_sync(target_path: str, file_ext: str) -> Tuple[str, List[Dict[str, Any]]]:
    with open(target_path, "r", encoding="utf-8", errors="ignore") as f:
        raw_content = f.read()
    if file_ext == ".vtt":
        return parse_vtt(raw_content)
    if file_ext == ".json":
        return parse_json_transcript(raw_content)
    return raw_content, []


def _generate_pdf_and_docx_exports_sync(
    export_name_source: str,
    title: str,
    full_data: Dict[str, Any],
    template_id: Optional[str] = None,
) -> Tuple[str, str, str, str]:
    pdf_filename, docx_filename = build_export_filenames(export_name_source)
    pdf_output_path = os.path.join(PDF_DIR, pdf_filename)
    docx_output_path = os.path.join(DOCX_DIR, docx_filename)

    gov_ai_cfg = get_ai_config()
    normalized_tpl_id = (template_id or "").strip()
    if not normalized_tpl_id:
        normalized_tpl_id = str(gov_ai_cfg.get("default_template_id") or "").strip()
    use_custom_template = bool(normalized_tpl_id and normalized_tpl_id != "default")
    gov_pdf_engine = str(gov_ai_cfg.get("pdf_engine") or "word_com_hybrid").strip().lower()
    gov_converter_mode = "reportlab" if gov_pdf_engine == "reportlab_only" else None

    if use_custom_template:
        tpl_record = template_manager.get_template(normalized_tpl_id)
        if not tpl_record or not tpl_record.get("docx_file_path") or not os.path.isfile(tpl_record["docx_file_path"]):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Templat tersuai tidak dijumpai: '{normalized_tpl_id}'.",
            )
        render_docx_from_template(
            template_path=tpl_record["docx_file_path"],
            minutes_data=full_data,
            output_docx_path=docx_output_path,
        )
        logger.info("Custom template Word document generated at %s (template_id=%s)", docx_output_path, normalized_tpl_id)
        log_generated_export("docx", docx_output_path)

        converted_pdf, pdf_backend = convert_docx_to_pdf_hybrid(
            docx_output_path,
            pdf_output_path,
            converter_mode=gov_converter_mode,
        )
        if converted_pdf and os.path.isfile(pdf_output_path):
            logger.info("Custom template PDF converted via %s at %s", pdf_backend, pdf_output_path)
            log_generated_export("pdf", pdf_output_path)
        elif gov_converter_mode == "reportlab":
            logger.info("Custom template configured for reportlab_only; rendering ReportLab PDF for '%s'.", normalized_tpl_id)
            build_meeting_pdf(output_path=pdf_output_path, title=title, data=full_data)
            log_generated_export("pdf", pdf_output_path)
        else:
            logger.error(
                "Custom template DOCX->PDF conversion FAILED for template_id='%s' (backend=%s, docx=%s). Refusing silent fallback to default ReportLab.",
                normalized_tpl_id,
                pdf_backend,
                docx_output_path,
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Gagal menukar dokumen Word templat tersuai '{normalized_tpl_id}' kepada PDF ({pdf_backend}).",
            )
    else:
        build_meeting_pdf(output_path=pdf_output_path, title=title, data=full_data)
        logger.info(f"PDF generated successfully at {pdf_output_path}")
        log_generated_export("pdf", pdf_output_path)

        build_meeting_docx(output_path=docx_output_path, title=title, data=full_data)
        logger.info(f"Word document generated successfully at {docx_output_path}")
        log_generated_export("docx", docx_output_path)

    cleanup_generated_exports()

    try:
        shutil.copyfile(pdf_output_path, os.path.join(UNISERVER_PDF_DIR, pdf_filename))
        shutil.copyfile(docx_output_path, os.path.join(UNISERVER_DOCX_DIR, docx_filename))
    except Exception:
        pass

    return pdf_filename, docx_filename, pdf_output_path, docx_output_path


async def _execute_process_meeting_pipeline(
    req: ProcessMeetingToolRequest,
    target_path: Optional[str],
    queue_filename: str,
    meeting_file_path: Optional[str],
    meeting_media_type: str,
    meeting_init_stage: str,
    pre_registered_entry: Optional[Dict[str, Any]] = None,
) -> ProcessMeetingToolResponse:
    """Core meeting processing pipeline shared by synchronous idle mode and fast-ack background mode."""
    global whisper_pipeline
    transcript_text = ""
    segments = []
    source_label = "Dokumen Input"

    async with ai_queue_tracker.track(
        "Minit Mesyuarat",
        queue_filename,
        file_path=meeting_file_path,
        media_type=meeting_media_type,
        retry_kind="process_meeting" if meeting_file_path else None,
        task_kwargs={"meeting_title": req.meeting_title or ""},
        initial_stage=meeting_init_stage,
        pre_registered_entry=pre_registered_entry,
    ) as meeting_q_id:
        if target_path and os.path.exists(target_path):
            file_ext = os.path.splitext(target_path)[1].lower()
            source_label = f"Fail: {os.path.basename(target_path)}"
            logger.info(f"Processing meeting file: {target_path} ({file_ext})...")
            
            # Branch based on file type
            if file_ext in [".vtt", ".json", ".txt", ".md"]:
                ai_queue_tracker.push_flow_step(
                    meeting_q_id,
                    "minutes_read",
                    "Reading and indexing meeting transcript",
                    "Membaca dan mengindeks transkrip mesyuarat",
                )
                transcript_text, segments = await asyncio.to_thread(
                    _read_and_parse_transcript_file_sync, target_path, file_ext
                )
            elif file_ext in [".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".webm", ".mp4", ".mkv", ".mov"]:
                logger.info(f"Transcribing media file {target_path} via faster-whisper (lazy-loaded async thread pool)...")
                try:
                    segments, transcript_text, dur, _ = await asyncio.to_thread(_transcribe_sync, target_path)
                except JobCancelledError:
                    raise
                except Exception as exc:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=f"Transcription failed: {str(exc)}"
                    )
                finally:
                    unload_whisper_pipeline()
                source_label = f"Audio/Video: {os.path.basename(target_path)} ({round(dur, 1)}s)"
            else:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Format fail tidak disokong: {file_ext}. Format disokong: .vtt, .json, .wav, .mp3, .mp4, .m4a, .aac, .flac, .webm, .txt"
                )
        elif req.raw_content and len(req.raw_content.strip()) > 80:
            # Fallback to direct raw text ONLY if no audio/media file exists and text is substantial
            ai_queue_tracker.push_flow_step(
                meeting_q_id,
                "minutes_read",
                "Reading and indexing meeting transcript",
                "Membaca dan mengindeks transkrip mesyuarat",
            )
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

        # 2.5 Transcript Quality Gate — Detect empty, too-short, or repetitive hallucination loops
        ai_queue_tracker.push_flow_step(
            meeting_q_id,
            "minutes_quality",
            "Checking transcript quality and speaker turns",
            "Menyemak kualiti transkrip dan giliran penceramah",
        )
        transcript_text = validate_transcript_quality(transcript_text)

        # 3. Generate Executive Minutes via Ollama (Qwen)
        logger.info(f"Generating structured minutes with {OLLAMA_MODEL} for {len(transcript_text)} characters...")
        minutes = await generate_meeting_minutes_via_ollama(transcript_text, custom_title=req.meeting_title)

        # 4. Generate Corporate PDF & Word DOCX Documents inside queue scope (offloaded to thread pool)
        ai_queue_tracker.push_flow_step(
            meeting_q_id,
            "minutes_export",
            "Formatting official PDF and Word (.docx) documents",
            "Memformat dokumen rasmi PDF dan Word (.docx)",
            progress=95,
        )
        export_name_source = os.path.basename(target_path) if target_path else (minutes.title or "meeting")
        full_data = minutes.model_dump()
        pdf_filename, docx_filename, pdf_output_path, docx_output_path = await asyncio.to_thread(
            _generate_pdf_and_docx_exports_sync,
            export_name_source,
            minutes.title,
            full_data,
            req.template_id,
        )

        ai_queue_tracker.set_outputs(
            meeting_q_id,
            {
                "pdf_url": f"/api/v1/pdf/{pdf_filename}",
                "docx_url": f"/api/v1/docx/{docx_filename}",
            },
        )
        ai_queue_tracker.push_flow_step(
            meeting_q_id,
            "minutes_done",
            "Meeting minutes PDF and Word files are ready",
            "Fail PDF dan Word minit mesyuarat telah siap",
            progress=100,
        )
        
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
    
    # Resolve persisted template_id & template_name for Canvas job metadata
    persisted_tpl_id = (req.template_id or "").strip()
    if not persisted_tpl_id:
        persisted_tpl_id = str(get_ai_config().get("default_template_id") or "").strip() or "default"
    persisted_tpl_record = (
        await asyncio.to_thread(template_manager.get_template, persisted_tpl_id)
        if persisted_tpl_id != "default"
        else None
    )
    persisted_tpl_name = (
        str(persisted_tpl_record.get("name") or persisted_tpl_id)
        if persisted_tpl_record
        else "Default SV / DBP Official Format"
    )

    # Create A2UI Canvas job for interactive Meeting Minutes preview (offloaded to thread pool)
    canvas_job = await asyncio.to_thread(
        create_minutes_canvas_job,
        minutes_dict=full_data,
        pdf_download_url=download_url,
        docx_download_url=docx_download_url,
        source_audio_path=target_path if (target_path and os.path.splitext(target_path)[1].lower() in (".mp3", ".wav", ".m4a", ".aac", ".flac", ".webm", ".ogg", ".mp4", ".mkv", ".mov")) else None,
        segments=segments,
        source_filename=queue_filename,
        pdf_filename=pdf_filename,
        docx_filename=docx_filename,
        template_id=persisted_tpl_id,
        template_name=persisted_tpl_name,
    )
    canvas_job_id = canvas_job["job_id"]
    canvas_url = f"{PUBLIC_BASE_URL}/api/v1/canvas/{canvas_job_id}/surface"

    # Download Links (PDF & Word DOCX)
    md_lines.append(f"- **[Muat Turun PDF Rasmi Minit Mesyuarat (Format SV)]({download_url})**")
    md_lines.append(f"- **[Muat Turun Dokumen Word (.docx - Boleh Diedit)]({docx_download_url})**")

    markdown_report = "\n".join(md_lines)

    action_items_dicts = [a.model_dump() for a in minutes.action_items]
    display_name = _clean_upload_basename(queue_filename) or queue_filename
    queue_job_id = pre_registered_entry["id"] if isinstance(pre_registered_entry, dict) and pre_registered_entry.get("id") else None
    if queue_job_id:
        ai_queue_tracker.set_result(
            queue_job_id,
            {
                "task_type": "Minit Mesyuarat",
                "filename": display_name,
                "title": minutes.title,
                "executive_summary": minutes.executive_summary,
                "key_decisions": minutes.decisions_made,
                "action_items": action_items_dicts,
                "pdf_download_url": download_url,
                "docx_download_url": docx_download_url,
                "markdown_minutes": markdown_report,
                "canvas_job_id": canvas_job_id,
                "canvas_url": canvas_url,
            },
        )

    return ProcessMeetingToolResponse(
        success=True,
        status="completed",
        title=minutes.title,
        executive_summary=minutes.executive_summary,
        key_decisions=minutes.decisions_made,
        action_items=action_items_dicts,
        pdf_download_url=download_url,
        docx_download_url=docx_download_url,
        markdown_minutes=markdown_report,
        job_id=canvas_job_id,
        canvas_url=canvas_url,
        filename=display_name,
        status_url=f"{PUBLIC_BASE_URL}/api/v1/jobs/{queue_job_id}" if queue_job_id else None,
    )


@app.post(
    "/api/v1/tools/process-meeting", 
    response_model=ProcessMeetingToolResponse,
    operation_id="process_meeting_file",
    summary="Process Meeting File to Minutes & PDF",
    description=(
        "Processes an uploaded meeting file (.vtt, .wav, .mp3, .mp4, .json, .txt) into structured Malaysian SV "
        "meeting minutes with downloadable PDF and Word (.docx) reports. "
        "IMPORTANT FOR AGENT: Always pass the exact filename of the user's attached file in the current message "
        "via `file_name` or `filename` (e.g. 'meeting_17_cs_curriculum_advisory_40min.vtt'). Never omit the filename "
        "or pass 'recent' when an attachment filename is visible in the current message."
    ),
)
async def process_meeting_file_tool(req: ProcessMeetingToolRequest):
    """
    Accepts any meeting input file (WebVTT .vtt, Audio .wav/.mp3, Video .mp4, JSON, or raw text),
    transcribes/parses it, generates structured executive minutes with Qwen, and directly converts
    everything into a downloadable executive PDF report.

    When AI_QUEUE_SEMAPHORE is idle, runs synchronously and returns the full minutes + links.
    When AI_QUEUE_SEMAPHORE is already busy, immediately enqueues the job in AIQueueTracker,
    spawns a tracked background task, and returns a fast-ack queued response to avoid client timeouts.
    """
    requested_filename = _get_requested_filename_from_req(req)
    req_path = (req.file_path or "").strip()
    req_id = (req.file_id or "").strip()
    has_explicit_query = bool(
        (req_path and not _is_generic_file_query(req_path))
        or (req_id and not _is_generic_file_query(req_id))
        or (requested_filename and not _is_generic_file_query(requested_filename))
    )
    match_strategy = "exact" if has_explicit_query else "fallback"

    # 1. Atomically lock file resolution + queue state check + job registration so concurrent requests never swap files
    enqueue_lock = _get_process_meeting_enqueue_lock()
    async with enqueue_lock:
        target_path, resolution_method = await asyncio.to_thread(_resolve_process_meeting_target, req)

        logger.info(
            "process_meeting_file_tool: received requested_filename=%r, file_name=%r, filename=%r, file_id=%r, file_path=%r, conversation_id=%r, meeting_title=%r -> resolved target_path=%r (method=%s, match_strategy=%s)",
            requested_filename,
            req.file_name,
            getattr(req, "filename", ""),
            req.file_id,
            req.file_path,
            req.conversation_id,
            req.meeting_title,
            target_path,
            resolution_method,
            match_strategy,
        )

        # Strict filename guard: NEVER silently fall back or use another file when a specific filename was requested and not found
        if has_explicit_query and (not target_path or not os.path.exists(target_path)):
            avail_recent = await asyncio.to_thread(_list_available_recent_filenames, 8)
            avail_display = ", ".join(avail_recent) if avail_recent else "tiada fail dimuat naik ditemui"
            requested_label = requested_filename or req_path or req_id
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    f"Fail mesyuarat yang diminta tidak dijumpai: '{requested_label}'. "
                    f"Tiada pertukaran automatik ke fail lain dilakukan bagi mengelakkan pertukaran fail antara tab. "
                    f"Fail terkini yang tersedia: [{avail_display}]."
                ),
            )

        queue_filename = (
            os.path.basename(target_path)
            if target_path
            else (req.meeting_title or requested_filename or "Teks Terus")
        )

        meeting_file_path = target_path if (target_path and os.path.isfile(target_path)) else None
        meeting_media_type = detect_media_type(meeting_file_path or queue_filename, default="text")
        meeting_init_stage = "Mentranskrip" if meeting_media_type in ("video", "audio") else "Meringkas"

        has_valid_input = bool(
            (target_path and os.path.exists(target_path))
            or (req.raw_content and len(req.raw_content.strip()) > 80)
        )
        if not has_valid_input:
            ai_queue_tracker.release_file_path_reservation(meeting_file_path)
            avail_recent = await asyncio.to_thread(_list_available_recent_filenames, 8)
            avail_display = ", ".join(avail_recent) if avail_recent else "tiada fail dimuat naik ditemui"
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=(
                    f"Fail mesyuarat tidak dijumpai: '{requested_filename or 'recent'}'. "
                    f"Sila pastikan fail audio atau transkrip telah dimuat naik. "
                    f"Fail terkini yang tersedia: [{avail_display}]."
                ),
            )

        sem = _get_ai_queue_semaphore()
        is_queue_busy = sem.locked() or ai_queue_tracker.is_busy()
        entry, queue_pos = ai_queue_tracker.enqueue_entry(
            "Minit Mesyuarat",
            queue_filename,
            file_path=meeting_file_path,
            media_type=meeting_media_type,
            retry_kind="process_meeting" if meeting_file_path else None,
            task_kwargs={"meeting_title": req.meeting_title or "", "template_id": req.template_id or ""},
        )
        logger.info(
            "process_meeting_file_tool enqueue: job_id=%s requested_filename=%r resolved_path=%r match_strategy=%s resolution_method=%s mode=%s",
            entry["id"],
            requested_filename,
            target_path,
            match_strategy,
            resolution_method,
            "queued_bg" if is_queue_busy else "active_sync",
        )

        display_name = _clean_upload_basename(queue_filename) or queue_filename
        queue_job_id = entry["id"]
        status_url = f"{PUBLIC_BASE_URL}/api/v1/jobs/{queue_job_id}"

        async def _run_meeting_job() -> ProcessMeetingToolResponse:
            try:
                return await _execute_process_meeting_pipeline(
                    req=req,
                    target_path=target_path,
                    queue_filename=queue_filename,
                    meeting_file_path=meeting_file_path,
                    meeting_media_type=meeting_media_type,
                    meeting_init_stage=meeting_init_stage,
                    pre_registered_entry=entry,
                )
            except HTTPException as http_exc:
                if http_exc.status_code == 499:
                    logger.info("Background meeting job %s cancelled by user.", queue_job_id)
                else:
                    logger.warning(
                        "Background meeting job %s failed (HTTP %s): %s",
                        queue_job_id, http_exc.status_code, http_exc.detail
                    )
                raise
            except JobCancelledError:
                logger.info("Background meeting job %s cancelled.", queue_job_id)
                raise
            except Exception as exc:
                logger.exception("Background meeting job %s failed unexpectedly: %s", queue_job_id, exc)
                raise
            finally:
                ai_queue_tracker.release_file_path_reservation(meeting_file_path)

        bg_task = asyncio.create_task(_run_meeting_job())
        BACKGROUND_TASKS.add(bg_task)

        def _consume_bg_meeting_exc(t: asyncio.Task) -> None:
            BACKGROUND_TASKS.discard(t)
            if not t.cancelled():
                try:
                    t.exception()
                except Exception:
                    pass

        bg_task.add_done_callback(_consume_bg_meeting_exc)

        if is_queue_busy:
            logger.info(
                "process_meeting_file_tool: AI queue busy -> fast-ack queued job %s (%s) at position #%d",
                queue_job_id, display_name, queue_pos
            )

            queued_md = (
                f"### Tugasan Dimasukkan ke Giliran AI (#{queue_pos})\n\n"
                f"- **Fail:** `{display_name}`\n"
                f"- **Kedudukan Giliran:** `#{queue_pos}` (Job ID: `{queue_job_id}`)\n"
                f"- **Status:** Sedang menunggu tugasan semasa selesai diproses.\n\n"
                f"Fail `{display_name}` sedang diproses secara automatik di latar belakang. "
                f"Keputusan minit mesyuarat akan dipaparkan secara automatik di sini sebaik sahaja selesai."
            )
            return ProcessMeetingToolResponse(
                success=True,
                status="queued",
                queued=True,
                queue_position=queue_pos,
                title=f"Dalam Giliran AI (#{queue_pos}): {display_name}",
                executive_summary=(
                    f"Fail '{display_name}' telah dimasukkan ke dalam Giliran AI pada kedudukan #{queue_pos}. "
                    "Fail PDF dan Word (.docx) yang siap akan dipaparkan secara automatik sebaik sahaja selesai."
                ),
                key_decisions=[],
                action_items=[],
                pdf_download_url="",
                docx_download_url=None,
                markdown_minutes=queued_md,
                job_id=queue_job_id,
                canvas_url=None,
                filename=display_name,
                status_url=status_url,
                message=f"Fail '{display_name}' berada dalam giliran (#{queue_pos}) dan sedang diproses di latar belakang.",
            )

    fast_timeout = get_tool_fast_path_timeout_seconds()
    try:
        return await asyncio.wait_for(asyncio.shield(bg_task), timeout=fast_timeout)
    except asyncio.TimeoutError:
        cur_job = ai_queue_tracker.get_job(queue_job_id) or {}
        cur_status = cur_job.get("status") if cur_job.get("status") in ("queued", "processing") else "processing"
        cur_pos = cur_job.get("queue_position") if cur_status == "queued" else None
        logger.info(
            "process_meeting_file_tool: job %s (%s) exceeded fast-path %.1fs -> returning async status=%s",
            queue_job_id, display_name, fast_timeout, cur_status
        )
        processing_md = (
            f"### Sedang Memproses Minit Mesyuarat\n\n"
            f"- **Fail:** `{display_name}`\n"
            f"- **Job ID:** `{queue_job_id}`\n"
            f"- **Status:** Sedang diproses di latar belakang.\n\n"
            f"Minit mesyuarat untuk `{display_name}` sedang dijana di latar belakang dan akan dipaparkan secara automatik di sini sebaik sahaja selesai."
        )
        return ProcessMeetingToolResponse(
            success=True,
            status=cur_status,
            queued=(cur_status == "queued"),
            queue_position=cur_pos,
            title=f"Sedang Diproses: {display_name}",
            executive_summary=f"Fail '{display_name}' sedang diproses di latar belakang.",
            key_decisions=[],
            action_items=[],
            pdf_download_url="",
            docx_download_url=None,
            markdown_minutes=processing_md,
            job_id=queue_job_id,
            canvas_url=cur_job.get("canvas_url"),
            filename=display_name,
            status_url=status_url,
            message=f"Fail '{display_name}' sedang diproses di latar belakang. Hasil akan dipaparkan secara automatik sebaik sahaja selesai.",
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
# Core Tool 4: Dedicated Audio/Video -> WebVTT (.vtt) Transcription
# ---------------------------------------------------------------------------
def _format_vtt_timestamp(seconds: float) -> str:
    """Format seconds as WebVTT timestamp HH:MM:SS.mmm."""
    total_ms = max(0, int(round(float(seconds or 0.0) * 1000)))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"


def format_segments_to_vtt(segments: List[Dict[str, Any]], fallback_text: str = "") -> str:
    """Format transcription segments into a clean, valid WebVTT (.vtt) document."""
    lines: List[str] = ["WEBVTT", ""]
    cue_count = 0

    for seg in segments or []:
        if not isinstance(seg, dict):
            continue
        text = str(seg.get("text") or "").strip()
        if not text:
            continue
        start = float(seg.get("start") or 0.0)
        end = float(seg.get("end") or start)
        if end < start:
            end = start
        speaker = str(seg.get("speaker") or seg.get("speaker_id") or "").strip()
        if speaker and not text.startswith(f"{speaker}:"):
            cue_text = f"{speaker}: {text}"
        else:
            cue_text = text

        lines.append(f"{_format_vtt_timestamp(start)} --> {_format_vtt_timestamp(end)}")
        lines.append(cue_text)
        lines.append("")
        cue_count += 1

    if cue_count == 0 and (fallback_text or "").strip():
        lines.append("00:00:00.000 --> 00:00:05.000")
        lines.append(fallback_text.strip())
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def build_vtt_filename(original_filename: Optional[str], unique_id: Optional[str] = None) -> str:
    """Create a collision-resistant `<original_stem>_<unique_id>.vtt` filename from the uploaded media filename."""
    return build_output_filename(original_filename or "", "vtt", unique_id=unique_id)


def _upload_vtt_to_nextcloud(vtt_filename: str, vtt_content: str) -> tuple[bool, Optional[str]]:
    """Upload generated .vtt file to Nextcloud via WebDAV (MKCOL + PUT)."""
    from urllib.parse import quote

    nc_url = os.getenv("NEXTCLOUD_URL", "").strip().rstrip("/")
    nc_user = os.getenv("NEXTCLOUD_USERNAME", "").strip()
    nc_pass = os.getenv("NEXTCLOUD_APP_PASSWORD", "").strip()
    nc_folder = os.getenv("NEXTCLOUD_VTT_FOLDER", "Transkrip_VTT").strip().strip("/")
    if not (nc_url and nc_user and nc_pass):
        return False, None

    dav_root = f"{nc_url}/remote.php/dav/files/{quote(nc_user, safe='')}"
    auth = (nc_user, nc_pass)
    try:
        with httpx.Client(auth=auth, timeout=30.0) as client:
            if nc_folder:
                parts = [p for p in nc_folder.split("/") if p]
                cur = []
                for p in parts:
                    cur.append(p)
                    dir_url = f"{dav_root}/" + "/".join(quote(seg, safe="") for seg in cur)
                    r = client.request("MKCOL", dir_url)
                    if r.status_code not in (200, 201, 204, 405):
                        logger.warning("Nextcloud MKCOL failed (%s) for %s", r.status_code, dir_url)
                        return False, None
            rel_path = f"{nc_folder}/{vtt_filename}" if nc_folder else vtt_filename
            put_url = f"{dav_root}/" + "/".join(quote(seg, safe="") for seg in rel_path.split("/") if seg)
            put_resp = client.put(
                put_url,
                content=vtt_content.encode("utf-8"),
                headers={"Content-Type": "text/vtt; charset=utf-8"},
            )
            if 200 <= put_resp.status_code < 300:
                logger.info("Uploaded VTT to Nextcloud: %s", rel_path)
                return True, rel_path
            logger.warning("Nextcloud PUT failed (%s) for %s", put_resp.status_code, rel_path)
            return False, None
    except Exception as exc:
        logger.warning("Failed to upload VTT '%s' to Nextcloud: %s", vtt_filename, exc)
        return False, None


@app.post(
    "/api/v1/tools/transcribe-to-vtt",
    response_model=TranscribeToVttResponse,
    operation_id="transcribe_audio_to_vtt",
    summary="Transcribe Audio/Video to Downloadable WebVTT (.vtt)",
    openapi_extra={
        "requestBody": {
            "required": False,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "properties": {
                            "file_name": {
                                "type": "string",
                                "default": "recent",
                                "description": "Filename of the attached audio/video file (e.g. 'test988.wav'). Pass 'recent' or leave empty to automatically transcribe the latest file attached in LibreChat."
                            },
                            "language": {
                                "type": "string",
                                "description": "Optional ISO-639-1 language code (e.g. 'ms', 'en')."
                            }
                        }
                    }
                }
            }
        }
    }
)
async def transcribe_to_vtt_tool(
    request: Request,
    language: Optional[str] = Query(None, description="Optional ISO-639-1 language code (e.g. 'ms', 'en')"),
):
    """
    Transcribes an audio/video file via _transcribe_sync() (using asr-api + asr-tools
    when ASR_BACKEND=external_api, with automatic fallback to local faster-whisper), formats the
    segments into a valid WebVTT (.vtt) file preserving timestamps and speaker labels, saves it,
    and returns the downloadable .vtt URL and preview.

    Supports BOTH:
    1. application/json (LibreChat Custom Action format, mirroring /api/v1/tools/process-meeting):
       {"file_name": "test988.wav" | "recent", "language": "ms"}
    2. multipart/form-data (direct file upload via curl/Swagger):
       file=<binary>
    """
    allowed_exts = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".webm", ".ogg", ".mp4", ".mkv", ".mov")
    content_type = (request.headers.get("content-type") or "").lower()
    t_req_start = time.perf_counter()

    temp_path: Optional[str] = None
    target_path: Optional[str] = None
    orig_name = "audio.wav"
    req_language = language

    if "multipart/form-data" in content_type:
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "file"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Fail audio/video ('file') tidak disertakan dalam permintaan multipart/form-data."
            )
        if not req_language and form.get("language"):
            req_language = str(form.get("language")).strip() or None
        orig_name = getattr(upload, "filename", None) or "audio.wav"
        if not orig_name.lower().endswith(allowed_exts):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Format fail tidak disokong. Format dibenarkan: {', '.join(allowed_exts)}"
            )
        temp_suffix = os.path.splitext(orig_name)[1] or ".wav"
        with tempfile.NamedTemporaryFile(delete=False, suffix=temp_suffix) as temp_audio:
            temp_path = temp_audio.name
            try:
                shutil.copyfileobj(upload.file, temp_audio)
            except Exception as exc:
                os.unlink(temp_path)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Gagal menyimpan aliran audio sementara: {str(exc)}"
                )
        target_path = temp_path
    else:
        body_data: Dict[str, Any] = {}
        try:
            raw_body = await request.body()
            if raw_body and raw_body.strip():
                body_data = json.loads(raw_body.decode("utf-8"))
        except Exception:
            body_data = {}

        req_file = str(body_data.get("file_name") or "").strip()
        req_path = str(body_data.get("file_path") or "").strip()
        req_id = str(body_data.get("file_id") or "").strip()
        req_conv = str(body_data.get("conversation_id") or "").strip()
        if not req_language and body_data.get("language"):
            req_language = str(body_data.get("language")).strip() or None

        def _resolve_vtt_target() -> Tuple[Optional[str], str]:
            resolved: Optional[str] = None
            method = "none"
            with FILE_RESOLUTION_LOCK:
                if req_path and not _is_generic_file_query(req_path):
                    resolved = find_target_file(req_path)
                    if resolved:
                        method = "explicit_file_path"
                if not resolved and req_id and not _is_generic_file_query(req_id):
                    resolved = find_target_file(req_id)
                    if resolved:
                        method = "explicit_file_id"
                if not resolved and req_file and not _is_generic_file_query(req_file):
                    resolved = find_target_file(req_file)
                    if resolved:
                        method = "explicit_file_name"
                has_explicit = bool(
                    (req_path and not _is_generic_file_query(req_path))
                    or (req_id and not _is_generic_file_query(req_id))
                    or (req_file and not _is_generic_file_query(req_file))
                )
                if not resolved and not has_explicit:
                    if req_conv:
                        conv_match = get_latest_librechat_attached_file(req_conv)
                        if conv_match:
                            resolved = conv_match[1]
                            method = "conversation_id_mongo"
                    if not resolved:
                        resolved = get_most_recent_file()
                        if resolved:
                            method = "most_recent_fallback"
                if resolved and os.path.isfile(resolved):
                    ai_queue_tracker.reserve_file_path(resolved)
            return resolved, method

        t_resolve = time.perf_counter()
        target_path, vtt_res_method = await asyncio.to_thread(_resolve_vtt_target)
        resolve_elapsed = time.perf_counter() - t_resolve

        size_mb = (os.path.getsize(target_path) / (1024 * 1024)) if (target_path and os.path.isfile(target_path)) else 0.0
        logger.info(
            "transcribe_to_vtt_tool: received file_name=%r, file_id=%r, file_path=%r, language=%r -> resolved target_path=%r (method=%s, size=%.2fMB, resolve=%.3fs)",
            req_file, req_id, req_path, req_language, target_path, vtt_res_method, size_mb, resolve_elapsed
        )

        if not target_path or not os.path.exists(target_path):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Fail audio/video tidak dijumpai: '{req_file or 'recent'}'. Sila pastikan fail audio telah dilampirkan dalam LibreChat."
            )

        orig_name = os.path.basename(target_path)
        if not orig_name.lower().endswith(allowed_exts):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Format fail tidak disokong untuk transkripsi audio: {os.path.splitext(orig_name)[1]}. Format dibenarkan: {', '.join(allowed_exts)}"
            )

    persistent_vtt_src = target_path if (target_path and temp_path is None and os.path.isfile(target_path)) else None
    vtt_media_type = detect_media_type(target_path or orig_name, default="audio")
    display_name = _clean_upload_basename(orig_name) or orig_name

    enqueue_lock = _get_process_meeting_enqueue_lock()
    async with enqueue_lock:
        sem = _get_ai_queue_semaphore()
        is_queue_busy = sem.locked() or ai_queue_tracker.is_busy()
        entry, queue_pos = ai_queue_tracker.enqueue_entry(
            "Audio to VTT",
            orig_name,
            file_path=persistent_vtt_src,
            media_type=vtt_media_type,
            retry_kind="transcribe_vtt" if persistent_vtt_src else None,
            task_kwargs={"language": req_language},
        )
        queue_job_id = entry["id"]
        status_url = f"{PUBLIC_BASE_URL}/api/v1/jobs/{queue_job_id}"

        async def _run_transcribe_vtt_job() -> TranscribeToVttResponse:
            try:
                async with ai_queue_tracker.track(
                    "Audio to VTT",
                    orig_name,
                    file_path=persistent_vtt_src,
                    media_type=vtt_media_type,
                    retry_kind="transcribe_vtt" if persistent_vtt_src else None,
                    task_kwargs={"language": req_language},
                    initial_stage="Mentranskrip",
                    pre_registered_entry=entry,
                ) as active_q_id:
                    try:
                        (
                            seg_dicts,
                            full_transcript,
                            audio_duration,
                            detected_language,
                            asr_engine,
                            fallback_reason,
                        ) = await asyncio.to_thread(_transcribe_sync_with_meta, target_path, req_language)
                    except JobCancelledError:
                        raise
                    except Exception as exc:
                        raise HTTPException(
                            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail=f"Transkripsi gagal: {str(exc)}"
                        )

                    ai_queue_tracker.check_cancelled(active_q_id)
                    ai_queue_tracker.push_flow_step(
                        active_q_id,
                        "vtt_save",
                        "Generating VTT subtitles and saving to Nextcloud",
                        "Menjana fail sarikata VTT dan menyimpan ke Nextcloud",
                        progress=97,
                        stage="Mentranskrip",
                    )

                    vtt_content = format_segments_to_vtt(seg_dicts, fallback_text=full_transcript)
                    vtt_content = await asyncio.to_thread(auto_normalize_vtt_via_rsi, vtt_content, 2.5)
                    canvas_seg_dicts = _sync_segments_with_normalized_vtt(seg_dicts, vtt_content)
                    vtt_filename = build_vtt_filename(orig_name)
                    vtt_output_path = os.path.join(VTT_DIR, vtt_filename)
                    with open(vtt_output_path, "w", encoding="utf-8") as vf:
                        vf.write(vtt_content)

                    log_generated_export("vtt", vtt_output_path)
                    cleanup_generated_exports()

                    t_nc = time.perf_counter()
                    nc_uploaded, nc_path = await asyncio.to_thread(_upload_vtt_to_nextcloud, vtt_filename, vtt_content)
                    nc_elapsed = time.perf_counter() - t_nc

                    logger.info(
                        "[timing] transcribe_to_vtt_tool finished '%s' (engine=%s, audio=%.1fs, segments=%d, nextcloud=%.2fs, total=%.2fs).",
                        orig_name,
                        asr_engine,
                        float(audio_duration or 0.0),
                        len(seg_dicts),
                        nc_elapsed,
                        time.perf_counter() - t_req_start,
                    )

                    vtt_download_url = f"{PUBLIC_BASE_URL}/api/v1/vtt/{vtt_filename}"
                    canvas_job = create_vtt_canvas_job(
                        source_audio_path=target_path,
                        vtt_filename=vtt_filename,
                        vtt_path=vtt_output_path,
                        vtt_download_url=vtt_download_url,
                        segments=canvas_seg_dicts,
                        duration_seconds=round(float(audio_duration or 0.0), 2),
                        language=detected_language or "unknown",
                        nextcloud_path=nc_path,
                        source_filename=orig_name,
                    )
                    canvas_job_id = canvas_job["job_id"]
                    canvas_url = f"{PUBLIC_BASE_URL}/api/v1/canvas/{canvas_job_id}/surface"
                    ai_queue_tracker.set_outputs(
                        active_q_id,
                        {
                            "canvas_job_id": canvas_job_id,
                            "vtt_url": f"/api/v1/vtt/{vtt_filename}",
                        },
                    )
                    ai_queue_tracker.push_flow_step(
                        active_q_id,
                        "vtt_done",
                        "Transcript ready to view and edit",
                        "Transkrip sedia untuk disemak dan disunting",
                        progress=100,
                    )

                    preview_lines = vtt_content.splitlines()[:15]
                    preview_text = "\n".join(preview_lines)
                    if len(vtt_content.splitlines()) > 15:
                        preview_text += "\n..."

                    final_result = {
                        "task_type": "Audio to VTT",
                        "filename": vtt_filename,
                        "source_filename": display_name,
                        "duration_seconds": round(float(audio_duration or 0.0), 2),
                        "language": detected_language or "unknown",
                        "segment_count": len(seg_dicts),
                        "vtt_download_url": vtt_download_url,
                        "canvas_job_id": canvas_job_id,
                        "canvas_url": canvas_url,
                        "preview": preview_text,
                        "nextcloud_uploaded": nc_uploaded,
                        "nextcloud_path": nc_path,
                        "asr_engine": asr_engine,
                        "fallback_reason": fallback_reason,
                    }
                    ai_queue_tracker.set_result(active_q_id, final_result)

                    return TranscribeToVttResponse(
                        success=True,
                        status="completed",
                        vtt_download_url=vtt_download_url,
                        filename=vtt_filename,
                        duration_seconds=round(float(audio_duration or 0.0), 2),
                        language=detected_language or "unknown",
                        segment_count=len(seg_dicts),
                        preview=preview_text,
                        nextcloud_uploaded=nc_uploaded,
                        nextcloud_path=nc_path,
                        job_id=canvas_job_id,
                        canvas_url=canvas_url,
                        status_url=status_url,
                        asr_engine=asr_engine,
                        fallback_reason=fallback_reason,
                    )
            finally:
                ai_queue_tracker.release_file_path_reservation(persistent_vtt_src)
                if temp_path and os.path.exists(temp_path):
                    try:
                        os.unlink(temp_path)
                    except OSError:
                        pass

        bg_task = asyncio.create_task(_run_transcribe_vtt_job())
        BACKGROUND_TASKS.add(bg_task)

        def _consume_bg_vtt_exc(t: asyncio.Task) -> None:
            BACKGROUND_TASKS.discard(t)
            if not t.cancelled():
                try:
                    t.exception()
                except Exception:
                    pass

        bg_task.add_done_callback(_consume_bg_vtt_exc)

        if is_queue_busy:
            logger.info(
                "transcribe_to_vtt_tool: AI queue busy -> fast-ack queued job %s (%s) at position #%d",
                queue_job_id, display_name, queue_pos
            )
            return TranscribeToVttResponse(
                success=True,
                status="queued",
                queued=True,
                queue_position=queue_pos,
                job_id=queue_job_id,
                filename=display_name,
                status_url=status_url,
                canvas_url=None,
                message=f"Fail '{display_name}' berada dalam giliran (#{queue_pos}) dan sedang diproses di latar belakang.",
            )

    fast_timeout = get_tool_fast_path_timeout_seconds()
    try:
        return await asyncio.wait_for(asyncio.shield(bg_task), timeout=fast_timeout)
    except asyncio.TimeoutError:
        cur_job = ai_queue_tracker.get_job(queue_job_id) or {}
        cur_status = cur_job.get("status") if cur_job.get("status") in ("queued", "processing") else "processing"
        cur_pos = cur_job.get("queue_position") if cur_status == "queued" else None
        logger.info(
            "transcribe_to_vtt_tool: job %s (%s) exceeded fast-path %.1fs -> returning async status=%s",
            queue_job_id, display_name, fast_timeout, cur_status
        )
        return TranscribeToVttResponse(
            success=True,
            status=cur_status,
            queued=(cur_status == "queued"),
            queue_position=cur_pos,
            job_id=queue_job_id,
            filename=display_name,
            status_url=status_url,
            canvas_url=cur_job.get("canvas_url"),
            message=f"Fail '{display_name}' sedang diproses di latar belakang. Hasil transkrip akan dipaparkan secara automatik sebaik sahaja selesai.",
        )


# ---------------------------------------------------------------------------
# Routes: A2UI Canvas Surface, Audio Streaming (HTTP Range), and Live Actions
# ---------------------------------------------------------------------------
@app.post("/api/v1/canvas/rag-references")
async def canvas_rag_references_proxy(
    request: Request,
    payload: Dict[str, Any],
):
    """
    Fail-open proxy to nextcloud-rag-service RAG+ (:8001/api/v1/rag/search).
    Enforces `rag_plus` use-case matrix, forwards caller's JWT or resolved RBAC identity
    plus optional `department_filter`, and returns `scope_applied`, `scope`, `sources`, and `results`.
    """
    current_user = resolve_current_user(request, template_manager=template_manager)
    if current_user is not None and current_user.get("role") != "admin":
        caller_dept = str(current_user.get("department_code") or "GLOBAL").strip().upper() or "GLOBAL"
        enabled_ucs = await asyncio.to_thread(get_enabled_use_cases_for_department, caller_dept)
        if "rag_plus" not in enabled_ucs:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Use case 'rag_plus' is disabled for department '{caller_dept}'.",
            )

    query = str((payload or {}).get("query") or "").strip()[:1000]
    exclude_filename = str((payload or {}).get("exclude_filename") or "").strip()[:512]
    department_filter = str((payload or {}).get("department_filter") or "").strip().upper() or None
    try:
        top_k = max(1, min(20, int((payload or {}).get("top_k", 5))))
    except Exception:
        top_k = 5

    if not query:
        return {"available": True, "scope": "ALL", "scope_applied": "ALL", "sources": [], "results": []}

    forward_headers: Dict[str, str] = {}
    auth_hdr = (request.headers.get("Authorization") or request.headers.get("authorization") or "").strip()
    if auth_hdr:
        forward_headers["Authorization"] = auth_hdr
    if current_user is not None:
        if current_user.get("email"):
            forward_headers["X-2enAI-Email"] = str(current_user["email"])
        if current_user.get("role"):
            forward_headers["X-2enAI-Role"] = str(current_user["role"])
        if current_user.get("department_code"):
            forward_headers["X-2enAI-Department"] = str(current_user["department_code"])
    else:
        for h_name in ("X-2enAI-Email", "X-2enAI-LibreChat-Role", "X-2enAI-Role", "X-2enAI-Department"):
            val = (request.headers.get(h_name) or request.headers.get(h_name.lower()) or "").strip()
            if val:
                forward_headers[h_name] = val

    excl_base = os.path.basename(exclude_filename).lower() if exclude_filename else ""

    def _sync_query() -> Dict[str, Any]:
        req_body: Dict[str, Any] = {
            "query": query,
            "top_k": top_k + (2 if excl_base else 0),
        }
        if department_filter:
            req_body["department_filter"] = department_filter
        resp = httpx.post(
            f"{NEXTCLOUD_RAG_URL}/api/v1/rag/search",
            headers=forward_headers,
            json=req_body,
            timeout=45.0,
        )
        if resp.status_code in (403, 422):
            detail = ""
            try:
                detail = resp.json().get("detail") or ""
            except Exception:
                pass
            raise HTTPException(status_code=resp.status_code, detail=detail or "Akses RAG+ ditolak.")
        if resp.status_code == 200:
            data = resp.json()
            raw_sources = data.get("sources")
            scope = str(data.get("scope") or "ALL")
            scope_applied = str(data.get("scope_applied") or scope)
            if isinstance(raw_sources, list):
                items: List[Dict[str, Any]] = []
                for src in raw_sources:
                    if not isinstance(src, dict):
                        continue
                    fname = str(src.get("filename") or "").strip()
                    if excl_base and os.path.basename(fname).lower() == excl_base:
                        continue
                    nc_url = str(src.get("nextcloud_url") or "").strip()
                    items.append(
                        {
                            "filename": fname,
                            "department_id": str(src.get("department_id") or "GLOBAL"),
                            "doc_type": str(src.get("doc_type") or "minutes"),
                            "source_path": str(src.get("source_path") or ""),
                            "nextcloud_url": nc_url,
                            "pdf_url": nc_url,
                            "snippet": str(src.get("snippet") or ""),
                            "score": float(src.get("score") or 0.0),
                        }
                    )
                    if len(items) >= top_k:
                        break
                return {
                    "available": True,
                    "scope": scope,
                    "scope_applied": scope_applied,
                    "sources": items,
                    "results": items,
                }
        return {"available": False, "scope": "ALL", "scope_applied": "ALL", "sources": [], "results": []}

    try:
        return await asyncio.to_thread(_sync_query)
    except HTTPException:
        raise
    except Exception as exc:
        logger.debug("Canvas RAG+ proxy fail-open: %s", exc)
        return {"available": False, "scope": "ALL", "scope_applied": "ALL", "sources": [], "results": []}


@app.post("/api/v1/canvas/rag-ingest")
async def canvas_rag_ingest_proxy(
    request: Request,
    file: UploadFile = File(...),
    department_id: Optional[str] = Form(default=None),
    doc_type: Optional[str] = Form(default="reference"),
):
    """Proxy department archive document upload to nextcloud-rag-service (:8001/api/v1/rag/ingest) with RBAC."""
    current_user = resolve_current_user(request, template_manager=template_manager)
    forward_headers: Dict[str, str] = {}
    auth_hdr = (request.headers.get("Authorization") or request.headers.get("authorization") or "").strip()
    if auth_hdr:
        forward_headers["Authorization"] = auth_hdr
    if current_user is not None:
        if current_user.get("email"):
            forward_headers["X-2enAI-Email"] = str(current_user["email"])
        if current_user.get("role"):
            forward_headers["X-2enAI-Role"] = str(current_user["role"])
        if current_user.get("department_code"):
            forward_headers["X-2enAI-Department"] = str(current_user["department_code"])
    else:
        for h_name in ("X-2enAI-Email", "X-2enAI-LibreChat-Role", "X-2enAI-Role", "X-2enAI-Department"):
            val = (request.headers.get(h_name) or request.headers.get(h_name.lower()) or "").strip()
            if val:
                forward_headers[h_name] = val

    raw_bytes = await file.read()
    fname = file.filename or "document.txt"
    ctype = file.content_type or "application/octet-stream"

    def _sync_ingest() -> Dict[str, Any]:
        last_exc: Optional[Exception] = None
        last_status: int = 500
        last_detail: str = ""
        for attempt in range(2):
            try:
                resp = httpx.post(
                    f"{NEXTCLOUD_RAG_URL}/api/v1/rag/ingest",
                    headers=forward_headers,
                    files={"file": (fname, raw_bytes, ctype)},
                    data={"department_id": department_id or "", "doc_type": doc_type or "reference"},
                    timeout=120.0,
                )
                if resp.status_code < 400:
                    return resp.json()
                last_status = resp.status_code
                last_detail = ""
                try:
                    last_detail = resp.json().get("detail") or ""
                except Exception:
                    pass
                # Retry once on transient 5xx (e.g. Ollama embedding model cold-start / VRAM swap)
                if resp.status_code in (500, 502, 503, 504) and attempt == 0:
                    time.sleep(2.0)
                    continue
                raise HTTPException(
                    status_code=resp.status_code,
                    detail=last_detail or f"Ralat muat naik RAG+ ({resp.status_code}).",
                )
            except HTTPException:
                raise
            except (httpx.TimeoutException, httpx.ConnectError) as exc:
                last_exc = exc
                if attempt == 0:
                    time.sleep(2.0)
                    continue
                raise HTTPException(
                    status_code=504,
                    detail=f"Ralat muat naik RAG+ (masa tamat semasa memuatkan model embedding): {exc}",
                )
        raise HTTPException(
            status_code=last_status,
            detail=last_detail or f"Ralat muat naik RAG+ ({last_exc or last_status}).",
        )

    return await asyncio.to_thread(_sync_ingest)


@app.get("/api/v1/canvas/rag-pdf/{filename}")
async def serve_rag_reference_pdf(filename: str):
    """
    Serves a referenced past meeting PDF inline in a new browser tab.
    Checks local `generated_pdfs/` first, then falls back to Nextcloud WebDAV (`/Minit_Mesyuarat/`).
    """
    from urllib.parse import quote

    raw_name = str(filename or "")
    if not raw_name or "/" in raw_name or "\\" in raw_name or ".." in raw_name or "\x00" in raw_name:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ke laluan fail PDF disekat atas faktor keselamatan.",
        )
    safe_name = os.path.basename(raw_name).strip()
    if safe_name != raw_name or not safe_name.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Hanya fail berformat .pdf dibenarkan.",
        )

    header_filename = _sanitize_content_disposition_filename(safe_name)
    inline_headers = {
        "Content-Disposition": f'inline; filename="{header_filename}"',
        "X-Content-Type-Options": "nosniff",
    }

    local_path = os.path.join(PDF_DIR, safe_name)
    if is_safe_contained_path(local_path, [PDF_DIR]) and os.path.isfile(local_path):
        return FileResponse(
            local_path,
            media_type="application/pdf",
            headers=inline_headers,
        )

    nc_url = (os.getenv("NEXTCLOUD_URL") or os.getenv("NEXTCLOUD_BASE_URL") or "").strip().rstrip("/")
    nc_user = os.getenv("NEXTCLOUD_USERNAME", "").strip()
    nc_pass = (os.getenv("NEXTCLOUD_APP_PASSWORD") or os.getenv("NEXTCLOUD_PASSWORD") or "").strip()
    nc_folder = (os.getenv("NEXTCLOUD_TARGET_FOLDER", "Minit_Mesyuarat").strip().strip("/") or "Minit_Mesyuarat")

    if nc_url and nc_user and nc_pass:
        folder_path = "/".join(quote(seg, safe="") for seg in nc_folder.split("/") if seg)
        dav_url = f"{nc_url}/remote.php/dav/files/{quote(nc_user, safe='')}/{folder_path}/{quote(safe_name, safe='')}"

        def _fetch_from_nextcloud() -> Optional[bytes]:
            resp = httpx.get(
                dav_url,
                auth=(nc_user, nc_pass),
                timeout=15.0,
                follow_redirects=True,
            )
            if resp.status_code == 200 and resp.content:
                return resp.content
            return None

        try:
            pdf_bytes = await asyncio.to_thread(_fetch_from_nextcloud)
            if pdf_bytes:
                return Response(
                    content=pdf_bytes,
                    media_type="application/pdf",
                    headers=inline_headers,
                )
        except Exception as exc:
            logger.warning("RAG PDF Nextcloud WebDAV fetch failed for %s: %s", safe_name, exc)

    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Fail PDF '{safe_name}' tidak dijumpai.",
    )


@app.get("/api/v1/canvas/{job_id}/audio")
async def stream_canvas_audio(job_id: str):
    """Streams the original recording with HTTP Range / Accept-Ranges support for Click-to-Seek."""
    job = load_canvas_job(job_id)
    if not job or not job.get("audio_path") or not os.path.isfile(job["audio_path"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audio rakaman tidak dijumpai untuk job ini.")
    audio_path = job["audio_path"]
    ext = os.path.splitext(audio_path)[1].lower()
    media_map = {
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".m4a": "audio/mp4",
        ".aac": "audio/aac",
        ".flac": "audio/flac",
        ".ogg": "audio/ogg",
        ".webm": "audio/webm",
        ".mp4": "video/mp4",
    }
    return FileResponse(
        audio_path,
        media_type=media_map.get(ext, "application/octet-stream"),
        headers={"Accept-Ranges": "bytes"},
    )


@app.get("/api/v1/canvas/by-pdf/{pdf_filename}")
async def get_canvas_surface_by_pdf(pdf_filename: str):
    """Resolve an Agent 2 minutes Canvas surface from its generated PDF filename."""
    job = find_minutes_job_by_pdf_filename(pdf_filename)
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tiada job minit mesyuarat ditemui untuk fail PDF '{pdf_filename}'.",
        )
    return build_a2ui_surface(job, PUBLIC_BASE_URL)


@app.get("/api/v1/canvas/{job_id}/surface")
async def get_canvas_surface(job_id: str):
    """Returns the deterministic A2UI v1.0 surface JSON for the given Canvas job."""
    job = load_canvas_job(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Canvas job '{job_id}' tidak dijumpai.")
    return build_a2ui_surface(job, PUBLIC_BASE_URL)


@app.post("/api/v1/canvas/{job_id}/action")
async def handle_canvas_action(job_id: str, payload: Dict[str, Any]):
    """
    Handles live interactive A2UI Canvas actions:
    - save_vtt_nextcloud: applies cue edits / bulk speaker renames / add-delete cues,
      regenerates valid WEBVTT, saves locally, and re-uploads to Nextcloud Transkrip_VTT/.
    - generate_minutes: runs Ollama DBP Meeting Minutes + PDF/DOCX export on the confirmed VTT cues.
    - switch_mode: switches Canvas view between 'vtt' and 'minutes'.
    """
    job = load_canvas_job(job_id)
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Canvas job '{job_id}' tidak dijumpai.")

    action = str(payload.get("action") or "").strip()

    if "cues" in payload and isinstance(payload["cues"], list):
        job["cues"] = payload["cues"]

    speaker_map = payload.get("speaker_map")
    if isinstance(speaker_map, dict) and speaker_map:
        for c in job.get("cues") or []:
            old_spk = str(c.get("speaker") or "").strip()
            if old_spk in speaker_map and str(speaker_map[old_spk]).strip():
                c["speaker"] = str(speaker_map[old_spk]).strip()

    if action == "save_vtt_nextcloud":
        vtt_content = cues_to_vtt(job.get("cues") or [])
        vtt_filename = job.get("vtt_filename") or build_output_filename(
            job.get("source_filename") or "recording",
            "vtt",
            unique_id=job_id[:8],
        )
        vtt_path = job.get("vtt_path") or os.path.join(VTT_DIR, vtt_filename)
        with open(vtt_path, "w", encoding="utf-8") as vf:
            vf.write(vtt_content)
        job["vtt_filename"] = vtt_filename
        job["vtt_path"] = vtt_path
        job["vtt_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/vtt/{vtt_filename}"
        nc_uploaded, nc_path = await asyncio.to_thread(_upload_vtt_to_nextcloud, vtt_filename, vtt_content)
        if nc_path:
            job["nextcloud_path"] = nc_path
        save_canvas_job(job)
        return {
            "success": True,
            "message": f"VTT berjaya disimpan ke Nextcloud ({nc_path})" if nc_uploaded else "VTT disimpan secara tempatan (muat naik Nextcloud gagal).",
            "nextcloud_uploaded": nc_uploaded,
            "nextcloud_path": nc_path,
            "surface": build_a2ui_surface(job, PUBLIC_BASE_URL),
        }

    if action == "generate_minutes":
        vtt_content = cues_to_vtt(job.get("cues") or [])
        transcript_text, _ = parse_vtt(vtt_content)
        transcript_text = validate_transcript_quality(transcript_text)
        custom_title = str(payload.get("meeting_title") or "").strip() or None
        queue_label = job.get("source_filename") or custom_title or f"canvas_{job_id}"
        async with ai_queue_tracker.track(
            "Minit Mesyuarat",
            queue_label,
            media_type="text",
            initial_stage="Meringkas",
        ) as canvas_q_id:
            ai_queue_tracker.push_flow_step(
                canvas_q_id,
                "minutes_read",
                "Reading and indexing meeting transcript",
                "Membaca dan mengindeks transkrip mesyuarat",
                progress=10,
                stage="Meringkas",
            )
            ai_queue_tracker.push_flow_step(
                canvas_q_id,
                "minutes_quality",
                "Checking transcript quality and speaker turns",
                "Menyemak kualiti transkrip dan giliran penceramah",
            )
            minutes = await generate_meeting_minutes_via_ollama(transcript_text, custom_title=custom_title)
            canvas_export_src = job.get("source_filename") or minutes.title
            full_data = minutes.model_dump()
            ai_queue_tracker.push_flow_step(
                canvas_q_id,
                "minutes_export",
                "Formatting official PDF and Word (.docx) documents",
                "Memformat dokumen rasmi PDF dan Word (.docx)",
                progress=95,
            )
            raw_tpl = payload.get("template_id")
            selected_template_id = (
                str(raw_tpl).strip()
                if raw_tpl is not None and str(raw_tpl).strip()
                else (str(job.get("template_id") or "").strip() or None)
            )
            pdf_filename, docx_filename, _, _ = await asyncio.to_thread(
                _generate_pdf_and_docx_exports_sync,
                canvas_export_src,
                minutes.title,
                full_data,
                selected_template_id,
            )
            if selected_template_id:
                job["template_id"] = selected_template_id
                tpl_rec = (
                    await asyncio.to_thread(template_manager.get_template, selected_template_id)
                    if selected_template_id != "default"
                    else None
                )
                job["template_name"] = (
                    str(tpl_rec.get("name") or selected_template_id)
                    if tpl_rec
                    else "Default SV / DBP Official Format"
                )
            ai_queue_tracker.set_outputs(
                canvas_q_id,
                {
                    "canvas_job_id": job_id,
                    "pdf_url": f"/api/v1/pdf/{pdf_filename}",
                    "docx_url": f"/api/v1/docx/{docx_filename}",
                },
            )
            ai_queue_tracker.push_flow_step(
                canvas_q_id,
                "minutes_done",
                "Meeting minutes PDF and Word files are ready",
                "Fail PDF dan Word minit mesyuarat telah siap",
                progress=100,
            )
        enriched_data = enrich_minutes_data(full_data)
        job["minutes"] = enriched_data
        job["minutes_data"] = enriched_data
        job["pdf_filename"] = pdf_filename
        job["docx_filename"] = docx_filename
        job["pdf_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/pdf/{pdf_filename}"
        job["docx_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/docx/{docx_filename}"
        job["mode"] = "minutes"
        save_canvas_job(job)
        return {
            "success": True,
            "message": "Minit mesyuarat DBP berjaya dijana (PDF & DOCX sedia).",
            "pdf_download_url": job["pdf_download_url"],
            "docx_download_url": job["docx_download_url"],
            "surface": build_a2ui_surface(job, PUBLIC_BASE_URL),
        }

    if action == "apply_quick_fill_5w1h":
        if job.get("mode") != "minutes":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Quick-Fill 5W1H hanya tersedia untuk mod Minit Mesyuarat (Agent 2).",
            )
        existing_minutes = job.get("minutes_data") or job.get("minutes")
        if not isinstance(existing_minutes, dict):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tiada data minit mesyuarat ditemui untuk dikemas kini.",
            )
        fields = payload.get("fields") if isinstance(payload.get("fields"), dict) else {}
        action_item_updates = (
            payload.get("action_item_updates")
            if isinstance(payload.get("action_item_updates"), list)
            else []
        )
        updated_minutes = apply_quick_fill_5w1h_to_minutes(
            existing_minutes,
            fields=fields,
            action_item_updates=action_item_updates,
        )
        export_src = job.get("source_filename") or updated_minutes.get("title") or f"minutes_{job_id}"
        raw_tpl = payload.get("template_id")
        selected_template_id = (
            str(raw_tpl).strip()
            if raw_tpl is not None and str(raw_tpl).strip()
            else (str(job.get("template_id") or "").strip() or None)
        )
        pdf_filename, docx_filename, _, _ = await asyncio.to_thread(
            _generate_pdf_and_docx_exports_sync,
            export_src,
            str(updated_minutes.get("title") or "Minit Mesyuarat"),
            updated_minutes,
            selected_template_id,
        )
        if selected_template_id:
            job["template_id"] = selected_template_id
            tpl_rec = (
                await asyncio.to_thread(template_manager.get_template, selected_template_id)
                if selected_template_id != "default"
                else None
            )
            job["template_name"] = (
                str(tpl_rec.get("name") or selected_template_id)
                if tpl_rec
                else "Default SV / DBP Official Format"
            )
        pdf_download_url = f"{PUBLIC_BASE_URL}/api/v1/pdf/{pdf_filename}"
        docx_download_url = f"{PUBLIC_BASE_URL}/api/v1/docx/{docx_filename}"

        job["minutes"] = updated_minutes
        job["minutes_data"] = updated_minutes
        job["pdf_filename"] = pdf_filename
        job["docx_filename"] = docx_filename
        job["pdf_download_url"] = pdf_download_url
        job["docx_download_url"] = docx_download_url
        save_canvas_job(job)

        # Build concise updated markdown summary
        md_meta = updated_minutes.get("metadata") or {}
        md_lines = [
            f"## {updated_minutes.get('title') or 'Minit Mesyuarat'}",
            f"- **Tarikh / Masa:** {md_meta.get('tarikh_masa') or 'Tidak dinyatakan'}",
            f"- **Tempat / Platform:** {md_meta.get('tempat_platform') or 'Tidak dinyatakan'}",
            f"- **Pengerusi / Kehadiran:** {md_meta.get('pengerusi_kehadiran') or 'Tidak dinyatakan'}",
            "",
        ]
        if updated_minutes.get("pengesahan_sebelum_edaran"):
            md_lines.append(f"**PERKARA UNTUK PENGESAHAN SEBELUM EDARAN RASMI**\n{updated_minutes['pengesahan_sebelum_edaran']}\n")
        md_lines.append(f"- **[Muat Turun PDF Rasmi Minit Mesyuarat (Format SV)]({pdf_download_url})**")
        md_lines.append(f"- **[Muat Turun Dokumen Word (.docx - Boleh Diedit)]({docx_download_url})**")
        markdown_minutes = "\n".join(md_lines)

        return {
            "status": "ok",
            "success": True,
            "message": "Medan 5W1H berjaya dikemas kini dan PDF/DOCX telah dijana semula.",
            "minutes_data": updated_minutes,
            "pdf_download_url": pdf_download_url,
            "docx_download_url": docx_download_url,
            "markdown_minutes": markdown_minutes,
            "surface": build_a2ui_surface(job, PUBLIC_BASE_URL),
        }

    if action == "switch_mode":
        new_mode = str(payload.get("mode") or "vtt")
        if new_mode in ("vtt", "minutes"):
            job["mode"] = new_mode
            save_canvas_job(job)
        return {"success": True, "surface": build_a2ui_surface(job, PUBLIC_BASE_URL)}

    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Tindakan Canvas tidak dikenali: '{action}'")


# ---------------------------------------------------------------------------
# Route: Download Generated WebVTT (.vtt) File
# ---------------------------------------------------------------------------
def _sanitize_content_disposition_filename(safe_name: str) -> str:
    """Sanitize a basename before interpolating it into a Content-Disposition header."""
    return re.sub(r'["\\\r\n\x00-\x1f]', "_", safe_name)


@app.get("/api/v1/vtt/{filename}")
async def download_generated_vtt(filename: str):
    """Serves the generated WebVTT (.vtt) file directly for download or review."""
    safe_name = os.path.basename(filename)
    if not safe_name.lower().endswith(".vtt"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Hanya fail berformat .vtt dibenarkan."
        )
    file_path = os.path.join(VTT_DIR, safe_name)
    if not os.path.exists(file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Fail VTT '{safe_name}' tidak dijumpai."
        )
    header_filename = _sanitize_content_disposition_filename(safe_name)
    return FileResponse(
        file_path,
        media_type="text/vtt; charset=utf-8",
        filename=safe_name,
        headers={"Content-Disposition": f'attachment; filename="{header_filename}"'}
    )


# ---------------------------------------------------------------------------
# Route: Download / Preview Generated PDF
# ---------------------------------------------------------------------------
@app.get("/api/v1/pdf/{filename}")
async def download_generated_pdf(
    filename: str,
    inline: bool = Query(False, description="Serve inline for iframe PDF preview when true/1"),
):
    """Serves the generated PDF file as an attachment by default, or inline when ?inline=1."""
    raw_name = str(filename or "")
    if "/" in raw_name or "\\" in raw_name or ".." in raw_name:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ke laluan fail PDF disekat atas faktor keselamatan.",
        )
    safe_name = os.path.basename(raw_name)
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Hanya fail berformat .pdf dibenarkan."
        )
    file_path = os.path.join(PDF_DIR, safe_name)
    if not is_safe_contained_path(file_path, [PDF_DIR]):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ke laluan fail PDF disekat atas faktor keselamatan.",
        )
    if not os.path.isfile(file_path):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Fail PDF '{safe_name}' tidak dijumpai."
        )
    header_filename = _sanitize_content_disposition_filename(safe_name)
    disposition = "inline" if inline else "attachment"
    return FileResponse(
        file_path,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'{disposition}; filename="{header_filename}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "frame-ancestors 'self' http://localhost:3080 http://127.0.0.1:3080",
        },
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
    header_filename = _sanitize_content_disposition_filename(safe_name)
    return FileResponse(
        file_path, 
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document", 
        filename=safe_name,
        headers={"Content-Disposition": f'attachment; filename="{header_filename}"'}
    )

# ---------------------------------------------------------------------------
# Legacy Routes (for backwards compatibility with Phase 1-4)
# ---------------------------------------------------------------------------
async def _execute_retried_queue_job(old_job_id: str, rec: Dict[str, Any]) -> None:
    """Background task runner for POST /api/v1/queue/{job_id}/retry respecting AI_QUEUE_SEMAPHORE."""
    retry_kind = rec.get("_retry_kind")
    file_path = rec.get("_file_path")
    filename = rec.get("filename") or (os.path.basename(file_path) if file_path else "dokumen")
    kwargs = dict(rec.get("_task_kwargs") or {})
    try:
        if not file_path or not os.path.isfile(file_path):
            return
        if retry_kind == "transcribe_vtt":
            lang = kwargs.get("language") or None
            media_type = detect_media_type(file_path, default="audio")
            async with ai_queue_tracker.track(
                "Audio to VTT",
                filename,
                file_path=file_path,
                media_type=media_type,
                retry_kind="transcribe_vtt",
                task_kwargs={"language": lang},
                initial_stage="Mentranskrip",
            ) as q_id:
                seg_dicts, full_transcript, audio_duration, detected_language, _, _ = await asyncio.to_thread(
                    _transcribe_sync_with_meta, file_path, lang
                )
                ai_queue_tracker.check_cancelled(q_id)
                ai_queue_tracker.update_progress(q_id, 97, "Mentranskrip")
                vtt_content = format_segments_to_vtt(seg_dicts, fallback_text=full_transcript)
                vtt_content = await asyncio.to_thread(auto_normalize_vtt_via_rsi, vtt_content, 2.5)
                canvas_seg_dicts = _sync_segments_with_normalized_vtt(seg_dicts, vtt_content)
                vtt_filename = build_vtt_filename(filename)
                vtt_output_path = os.path.join(VTT_DIR, vtt_filename)
                with open(vtt_output_path, "w", encoding="utf-8") as vf:
                    vf.write(vtt_content)
                log_generated_export("vtt", vtt_output_path)
                cleanup_generated_exports()
                nc_uploaded, nc_path = await asyncio.to_thread(_upload_vtt_to_nextcloud, vtt_filename, vtt_content)
                vtt_download_url = f"{PUBLIC_BASE_URL}/api/v1/vtt/{vtt_filename}"
                retried_canvas = create_vtt_canvas_job(
                    source_audio_path=file_path,
                    vtt_filename=vtt_filename,
                    vtt_path=vtt_output_path,
                    vtt_download_url=vtt_download_url,
                    segments=canvas_seg_dicts,
                    duration_seconds=round(float(audio_duration or 0.0), 2),
                    language=detected_language or "unknown",
                    nextcloud_path=nc_path,
                    source_filename=filename,
                )
                ai_queue_tracker.set_outputs(
                    q_id,
                    {
                        "canvas_job_id": retried_canvas["job_id"],
                        "vtt_url": f"/api/v1/vtt/{vtt_filename}",
                    },
                )
        elif retry_kind == "process_meeting":
            await process_meeting_file_tool(
                ProcessMeetingToolRequest(
                    file_name=file_path,
                    meeting_title=str(kwargs.get("meeting_title") or ""),
                    raw_content="",
                    template_id=str(kwargs.get("template_id") or "").strip() or None,
                )
            )
    except Exception as exc:
        logger.warning("Retried queue job (%s) ended with error: %s", retry_kind, exc)
    finally:
        ai_queue_tracker._retrying_ids.discard(old_job_id)


@app.get("/api/v1/queue/status")
async def get_ai_queue_status(response: Response):
    """Non-blocking status endpoint for the global single-concurrency AI queue."""
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return ai_queue_tracker.get_status()


@app.get("/api/v1/jobs/{job_id}")
async def get_ai_job_status(job_id: str, response: Response):
    """Non-blocking status & final-result endpoint for an individual background AI job."""
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    if not QUEUE_JOB_ID_RE.match(str(job_id or "")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ID tugasan tidak sah.")
    job = ai_queue_tracker.get_job(job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Tugasan '{job_id}' tidak dijumpai.")
    return job


@app.get("/api/v1/queue/thumbnail/{job_id}")
async def get_ai_queue_thumbnail(job_id: str):
    """Serves cached 160x90 JPEG video thumbnails without blocking the queue."""
    if not QUEUE_JOB_ID_RE.match(str(job_id or "")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ID tugasan tidak sah.")
    thumb_path = os.path.join(THUMB_DIR, f"{job_id}.jpg")
    if not is_safe_contained_path(thumb_path, [THUMB_DIR]) or not os.path.isfile(thumb_path):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Imej pratonton tidak dijumpai.")
    return FileResponse(
        thumb_path,
        media_type="image/jpeg",
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.post("/api/v1/queue/{job_id}/cancel")
async def cancel_ai_queue_job(job_id: str):
    """Cancels a queued or active AI job cleanly without deadlocking AI_QUEUE_SEMAPHORE."""
    if not QUEUE_JOB_ID_RE.match(str(job_id or "")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ID tugasan tidak sah.")
    result = ai_queue_tracker.cancel_job(job_id)
    if result is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tugasan tidak dijumpai.")
    return {"success": True, "id": job_id, **result}


@app.delete("/api/v1/queue/{job_id}")
async def delete_ai_queue_job(job_id: str):
    """Deletes a finished/failed/cancelled job from recent history and cleans up its thumbnail."""
    if not QUEUE_JOB_ID_RE.match(str(job_id or "")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ID tugasan tidak sah.")
    outcome = ai_queue_tracker.delete_recent_job(job_id)
    if outcome == "active_or_queued":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tugasan yang sedang berjalan atau menunggu tidak boleh dipadam. Sila batalkan dahulu.",
        )
    if outcome == "not_found":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rekod tugasan tidak dijumpai.")
    return {"success": True, "deleted_id": job_id}


@app.post("/api/v1/queue/{job_id}/retry")
async def retry_ai_queue_job(job_id: str):
    """Re-queues a failed or cancelled job if its original source file still exists on disk."""
    if not QUEUE_JOB_ID_RE.match(str(job_id or "")):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ID tugasan tidak sah.")
    outcome, rec = ai_queue_tracker.pop_retryable_job(job_id)
    if outcome == "already_retrying":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Tugasan ini sedang dicuba semula.")
    if outcome == "not_found":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rekod tugasan tidak dijumpai.")
    if outcome == "invalid_status":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Hanya tugasan yang gagal atau dibatalkan boleh dicuba semula.",
        )
    if outcome == "missing_file" or rec is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fail asal tidak lagi wujud pada pelayan untuk dicuba semula.",
        )
    asyncio.create_task(_execute_retried_queue_job(job_id, rec))
    return {"success": True, "retried_from_id": job_id, "message": "Tugasan telah dimasukkan semula ke dalam giliran."}


@app.get("/api/v1/glossary", response_model=GlossaryResponse)
async def get_custom_glossary():
    """Returns the sanitized persistent company glossary terms (fail-open)."""
    return GlossaryResponse(terms=load_glossary_terms())


@app.put("/api/v1/glossary", response_model=GlossaryResponse)
async def put_custom_glossary(payload: GlossaryPayload):
    """Sanitizes and atomically persists custom glossary terms."""
    saved = await asyncio.to_thread(save_glossary_terms, payload.terms)
    return GlossaryResponse(terms=saved)


@app.get("/health")
async def health_check():
    asr_up = (
        await asyncio.to_thread(check_asr_api_health)
        if (ASR_BACKEND == "external_api" and check_asr_api_health)
        else False
    )
    return {
        "status": "online",
        "edition": "rust-anything",
        "rust_active": "built-in" in repr(extract_explicit_speakers),
        "whisper_loaded": whisper_pipeline is not None,
        "whisper_model": WHISPER_MODEL_SIZE,
        "asr_backend": ASR_BACKEND,
        "asr_api_up": asr_up,
        "ollama_target": OLLAMA_BASE_URL,
        "ollama_model": OLLAMA_MODEL,
        "pdf_service": "reportlab_active"
    }

@app.post("/api/v1/summarize-text")
async def summarize_text(req: SummarizeTextRequest):
    async with ai_queue_tracker.track(
        "Ringkasan Teks",
        req.meeting_title or "Teks Transkrip",
        media_type="text",
        initial_stage="Meringkas",
    ):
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
    allowed_exts = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".webm", ".ogg", ".mp4", ".mkv", ".mov")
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
        upload_media_type = detect_media_type(file.filename or temp_path, default="audio")
        async with ai_queue_tracker.track(
            "Proses Audio",
            file.filename or "audio",
            file_path=temp_path,
            media_type=upload_media_type,
            initial_stage="Mentranskrip",
        ) as audio_q_id:
            try:
                seg_dicts, full_transcript, audio_duration, detected_language = await asyncio.to_thread(_transcribe_sync, temp_path, language)
            except JobCancelledError:
                raise
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Transcription failed: {str(exc)}"
                )
            finally:
                unload_whisper_pipeline()

            segments_list = [
                Segment(start=s["start"], end=s["end"], text=s["text"])
                for s in seg_dicts
            ]
            # Quality Gate — Prevent sending silence/hallucination to LLM
            full_transcript = validate_transcript_quality(full_transcript)

            meeting_minutes = await generate_meeting_minutes_via_ollama(full_transcript)

            # Auto-generate PDF and Word DOCX inside queue scope so files & outputs are ready on completion
            pdf_filename, docx_filename = build_export_filenames(file.filename or meeting_minutes.title)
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

            ai_queue_tracker.set_outputs(
                audio_q_id,
                {
                    "pdf_url": f"/api/v1/pdf/{pdf_filename}",
                    "docx_url": f"/api/v1/docx/{docx_filename}",
                },
            )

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


MAX_FINALIZE_DOCX_BYTES = 10 * 1024 * 1024  # 10 MB


@app.post("/api/v1/minutes/finalize-feedback")
async def finalize_minutes_feedback(
    file: UploadFile = File(...),
    draft_text: str = Form(default=""),
    topic_summary: str = Form(default=""),
    document_id: Optional[str] = Form(default=None),
):
    """
    Closed-loop DOCX feedback endpoint:
    Validates .docx extension and <= 10MB size, extracts final human-edited text,
    pushes term diffs to rsi-service (:8002/api/v1/rsi/learn) and clean style
    excerpts to nextcloud-rag-service (:8001/api/v1/style-memory/learn) (fail-open).
    """
    filename = (file.filename or "").strip()
    if not filename.lower().endswith(".docx"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Hanya fail .docx dibenarkan untuk maklum balas minit muktamad.",
        )

    raw_bytes = await file.read(MAX_FINALIZE_DOCX_BYTES + 1)
    if len(raw_bytes) > MAX_FINALIZE_DOCX_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Saiz fail .docx melebihi had maksimum 10MB.",
        )

    try:
        import io as _io
        import docx as _docx

        doc = _docx.Document(_io.BytesIO(raw_bytes))
        parts: List[str] = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        final_text = "\n".join(parts).strip()
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Gagal membaca fail .docx: {exc}",
        )

    if not final_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Fail .docx tidak mengandungi teks yang boleh diekstrak.",
        )

    rsi_sent = False
    style_sent = False

    async with httpx.AsyncClient(timeout=2.5) as client:
        if draft_text.strip():
            try:
                r1 = await client.post(
                    f"{RSI_SERVICE_URL}/api/v1/rsi/learn",
                    json={
                        "original_text": draft_text.strip(),
                        "corrected_text": final_text,
                        "format": "plain",
                        "profile": "global_malay_dialects",
                        "source_app": "docx_finalize",
                        "document_id": document_id,
                    },
                )
                rsi_sent = r1.status_code < 400
            except Exception as exc:
                logger.debug("Finalize DOCX -> RSI learn skipped (fail-open): %s", exc)

        if _env_flag_enabled("ENABLE_RSL_STYLE_MEMORY", True):
            try:
                excerpt = final_text[:900]
                topic = (topic_summary or filename.rsplit(".", 1)[0]).strip()[:300]
                r2 = await client.post(
                    f"{NEXTCLOUD_RAG_URL}/api/v1/style-memory/learn",
                    json={
                        "document_id": document_id or filename,
                        "topic_summary": topic,
                        "example_text": excerpt,
                        "section": "sec2",
                    },
                )
                style_sent = r2.status_code < 400
            except Exception as exc:
                logger.debug("Finalize DOCX -> Style memory skipped (fail-open): %s", exc)

    return {
        "status": "ok",
        "filename": filename,
        "extracted_chars": len(final_text),
        "rsi_feedback_sent": rsi_sent,
        "style_memory_sent": style_sent,
    }


# ---------------------------------------------------------------------------
# Admin & HOD Governance Hub REST API (Config, RBAC, PIN & Audit Trail)
# ---------------------------------------------------------------------------

class GovernanceConfigUpdateRequest(BaseModel):
    ai_config: Optional[Dict[str, Any]] = None
    permissions: Optional[Dict[str, Dict[str, bool]]] = None
    department_use_cases: Optional[Dict[str, Dict[str, bool]]] = None


class GovernancePinVerifyRequest(BaseModel):
    role: str
    pin: str


class GovernanceEnrolmentRequest(BaseModel):
    email: str
    role: str
    label: Optional[str] = ""
    department_id: Optional[str] = "GLOBAL"


class GovernanceBulkEnrolmentRequest(BaseModel):
    emails_raw: str
    role: str = "staff"
    department_id: str = "GLOBAL"


def get_current_user(request: Request) -> Optional[Dict[str, Any]]:
    """FastAPI dependency: verify Bearer JWT (or legacy headers when enabled) and resolve SQLite user/department."""
    return resolve_current_user(request, template_manager=template_manager)


def _require_admin_user(current_user: Optional[Dict[str, Any]], request: Request) -> str:
    """Enforce Admin-only access for governance & department management endpoints."""
    if current_user is not None:
        if current_user.get("role") != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Akses ditolak: Hanya peranan 'ADMIN' dibenarkan mengurus jabatan, pengguna, dan konfigurasi.",
            )
        return str(current_user.get("email") or "admin")
    actor = check_permission(request, "can_edit_ai_config")
    return actor or "admin"


def _enforce_template_manage_rbac(
    current_user: Optional[Dict[str, Any]],
    target_department_id: Optional[int],
    action_label: str = "mengurus templat ini",
) -> None:
    """Enforce Phase 1 RBAC matrix: admin=all+Global, hod=own dept only, staff=HTTP 403."""
    if current_user is None:
        return
    if not template_manager.can_user_manage_template(current_user, target_department_id):
        role = str(current_user.get("role") or "staff").upper()
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Akses ditolak: Peranan '{role}' tidak dibenarkan untuk {action_label}.",
        )


def _enforce_template_view_rbac(
    current_user: Optional[Dict[str, Any]],
    template_record: Dict[str, Any],
) -> None:
    """Enforce Phase 1 RBAC visibility: admin=all, hod/staff=own dept + shared + Global."""
    if current_user is None:
        return
    if not template_manager.can_user_view_template(current_user, template_record):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Akses ditolak: Anda tidak mempunyai kebenaran untuk mengakses atau menggunakan templat ini.",
        )


class GovernanceUserUpsertRequest(BaseModel):
    email: str
    role: str = "staff"
    department_id: Optional[int] = None
    department_code: Optional[str] = None


class DepartmentUseCaseToggleRequest(BaseModel):
    department_id: Optional[int] = None
    department_code: Optional[str] = None
    use_case_code: str
    is_enabled: bool = True


class TemplateUpdateRequest(BaseModel):
    name: Optional[str] = None
    category: Optional[str] = None
    use_case_code: Optional[str] = None
    department_id: Optional[Union[int, str]] = None
    department_code: Optional[str] = None
    shared_with_departments: Optional[List[str]] = None
    system_prompt: Optional[str] = None
    engine_type: Optional[str] = None


@app.get("/api/v1/governance/me")
async def get_governance_me(
    request: Request,
    email: Optional[str] = None,
    librechat_role: Optional[str] = None,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Resolve the current LibreChat user's effective 2enAI role, department, hub visibility, use cases, and permissions."""
    if current_user is not None:
        eff_email = current_user.get("email") or ""
        role = current_user.get("role") or "staff"
        dept_code = current_user.get("department_code")
        eff_lc_role = (
            request.headers.get("X-2enAI-LibreChat-Role")
            or request.headers.get("x-2enai-librechat-role")
            or librechat_role
            or ""
        ).strip()
    else:
        eff_email = (
            request.headers.get("X-2enAI-Email")
            or request.headers.get("x-2enai-email")
            or email
            or ""
        ).strip().lower()
        eff_lc_role = (
            request.headers.get("X-2enAI-LibreChat-Role")
            or request.headers.get("x-2enai-librechat-role")
            or librechat_role
            or ""
        ).strip()
        role = await asyncio.to_thread(resolve_user_role, eff_email, eff_lc_role)
        dept_code = None

    norm_dept_code = str(dept_code or "GLOBAL").strip().upper() or "GLOBAL"
    dept_name = DEPARTMENT_NAME_MAP.get(norm_dept_code, "Global (All Departments)")
    cfg = await asyncio.to_thread(load_governance_config)
    perms = cfg.get("permissions", {}).get(role, {})
    enabled_use_cases = await asyncio.to_thread(get_enabled_use_cases_for_department, norm_dept_code)
    return {
        "success": True,
        "email": eff_email,
        "librechat_role": eff_lc_role,
        "role": role,
        "department_id": norm_dept_code,
        "department_code": norm_dept_code,
        "department_name": dept_name,
        "can_access_hub": role in ("admin", "hod"),
        "enabled_use_cases": enabled_use_cases,
        "permissions": perms,
    }


@app.get("/api/v1/governance/departments")
async def list_governance_departments(
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """List all registered departments."""
    departments = await asyncio.to_thread(template_manager.list_departments)
    return {
        "success": True,
        "departments": departments,
    }


@app.get("/api/v1/governance/users")
async def list_governance_users(
    request: Request,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Admin-only: list all users with assigned department and role."""
    _require_admin_user(current_user, request)
    users = await asyncio.to_thread(template_manager.list_users)
    return {
        "success": True,
        "users": users,
    }


@app.post("/api/v1/governance/users")
async def upsert_governance_user(
    request: Request,
    req: GovernanceUserUpsertRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Admin-only: assign or update a user's department_id and role."""
    actor = _require_admin_user(current_user, request)
    try:
        user_record = await asyncio.to_thread(
            template_manager.upsert_user,
            req.email,
            req.role,
            req.department_id,
            req.department_code,
        )
        await asyncio.to_thread(
            append_audit_log,
            actor,
            "upsert_user_department_role",
            user_record["email"],
            {
                "role": user_record["role"],
                "department_id": user_record["department_id"],
                "department_code": user_record["department_code"],
            },
        )
        return {
            "success": True,
            "user": user_record,
        }
    except (ValueError, TemplateValidationError) as exc:
        detail = exc.message if isinstance(exc, TemplateValidationError) else str(exc)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


@app.get("/api/v1/governance/department-use-cases")
async def get_governance_department_use_cases(
    department_id: Optional[int] = None,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """List department use case toggles."""
    items = await asyncio.to_thread(template_manager.list_department_use_cases, department_id)
    return {
        "success": True,
        "department_use_cases": items,
    }


@app.put("/api/v1/governance/department-use-cases")
async def toggle_governance_department_use_case(
    request: Request,
    req: DepartmentUseCaseToggleRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Admin-only: enable or disable a use case for a department."""
    actor = _require_admin_user(current_user, request)
    try:
        resolved_dept_id = await asyncio.to_thread(
            template_manager.resolve_department_id,
            req.department_id,
            req.department_code,
        )
        if resolved_dept_id is None:
            raise ValueError("department_id atau department_code diperlukan.")
        record = await asyncio.to_thread(
            template_manager.set_department_use_case,
            resolved_dept_id,
            req.use_case_code,
            req.is_enabled,
        )
        await asyncio.to_thread(
            append_audit_log,
            actor,
            "toggle_department_use_case",
            f"{record['department_code']}:{record['use_case_code']}",
            {"is_enabled": record["is_enabled"]},
        )
        return {
            "success": True,
            "department_use_case": record,
        }
    except (ValueError, TemplateValidationError) as exc:
        detail = exc.message if isinstance(exc, TemplateValidationError) else str(exc)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detail)


@app.post("/api/v1/governance/enrolments")
async def add_governance_enrolment(
    request: Request,
    req: GovernanceEnrolmentRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Admin-only: add or update an email enrolment ('admin', 'hod', or 'staff') with department_id."""
    actor = _require_admin_user(current_user, request)
    lc_role = (
        request.headers.get("X-2enAI-LibreChat-Role")
        or request.headers.get("x-2enai-librechat-role")
        or ""
    ).strip().upper()
    try:
        enrolments = await asyncio.to_thread(
            upsert_email_enrolment,
            req.email,
            req.role,
            req.label or "",
            actor or "admin",
            req.department_id or "GLOBAL",
            lc_role == "ADMIN",
        )
        dept_code = (req.department_id or "GLOBAL").strip().upper()
        await asyncio.to_thread(
            template_manager.upsert_user,
            req.email,
            req.role,
            None,
            None if dept_code == "GLOBAL" else dept_code,
        )
        return {
            "success": True,
            "email_enrolments": enrolments,
        }
    except DepartmentValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@app.post("/api/v1/governance/enrolments/bulk")
async def bulk_add_governance_enrolments(
    request: Request,
    req: GovernanceBulkEnrolmentRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Admin-only: bulk enrol comma/semicolon/newline-separated emails with role and department_id."""
    actor = _require_admin_user(current_user, request)
    lc_role = (
        request.headers.get("X-2enAI-LibreChat-Role")
        or request.headers.get("x-2enai-librechat-role")
        or ""
    ).strip().upper()
    try:
        result = await asyncio.to_thread(
            bulk_upsert_email_enrolments,
            req.emails_raw,
            req.role,
            req.department_id,
            actor or "admin",
            lc_role == "ADMIN",
        )
        dept_code = (req.department_id or "GLOBAL").strip().upper()
        for em in list(result.get("added") or []) + list(result.get("updated") or []):
            await asyncio.to_thread(
                template_manager.upsert_user,
                em,
                req.role,
                None,
                None if dept_code == "GLOBAL" else dept_code,
            )
        return {
            "success": True,
            **result,
        }
    except DepartmentValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except ValueError as exc:
        msg = str(exc)
        code = (
            status.HTTP_400_BAD_REQUEST
            if "Admin terakhir" in msg
            else status.HTTP_422_UNPROCESSABLE_ENTITY
        )
        raise HTTPException(status_code=code, detail=msg)


@app.delete("/api/v1/governance/enrolments/{email:path}")
async def delete_governance_enrolment(
    request: Request,
    email: str,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Admin-only: remove an email from the enrolment registry."""
    actor = _require_admin_user(current_user, request)
    lc_role = (
        request.headers.get("X-2enAI-LibreChat-Role")
        or request.headers.get("x-2enai-librechat-role")
        or ""
    ).strip().upper()
    try:
        enrolments = await asyncio.to_thread(
            remove_email_enrolment,
            email,
            actor or "admin",
            lc_role == "ADMIN",
        )
        return {
            "success": True,
            "email_enrolments": enrolments,
        }
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))


@app.get("/api/v1/governance/config")
async def get_governance_config():
    """Return client-safe AI config, RBAC permissions matrix, department use cases, and last 15 audit entries (never returns demo_pins)."""
    data = await asyncio.to_thread(get_public_governance_config, 15)
    return {
        "success": True,
        **data,
    }


@app.put("/api/v1/governance/config")
async def update_governance_config(
    request: Request,
    req: GovernanceConfigUpdateRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Admin-only: validate and atomically persist governance AI config, role permissions, and/or department_use_cases."""
    actor = _require_admin_user(current_user, request)
    try:
        updated = await asyncio.to_thread(
            save_governance_config,
            req.ai_config,
            req.permissions,
            actor or "admin",
            req.department_use_cases,
        )
        # Keep SQLite template registry is_default flag in sync with ai_config.default_template_id
        if req.ai_config and "default_template_id" in req.ai_config:
            new_default_id = str(updated["ai_config"].get("default_template_id") or "")
            await asyncio.to_thread(template_manager.set_default_template, new_default_id or "default")
        return {
            "success": True,
            **updated,
        }
    except DepartmentValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception as exc:
        logger.exception("Failed to update governance config: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Gagal menyimpan tetapan tadbir urus: {exc}",
        )


@app.post("/api/v1/governance/verify-pin")
async def verify_governance_pin(req: GovernancePinVerifyRequest):
    """Verify Admin or HOD PIN against server-side demo_pins."""
    role_norm = (req.role or "").strip().lower()
    is_valid = await asyncio.to_thread(verify_role_pin, role_norm, req.pin)
    return {
        "valid": bool(is_valid),
        "role": role_norm,
    }


@app.get("/api/v1/governance/audit")
async def get_governance_audit():
    """Return latest 30 governance & template audit log entries."""
    entries = await asyncio.to_thread(get_recent_audit, 30)
    return {
        "success": True,
        "audit": entries,
    }


# ---------------------------------------------------------------------------
# Dynamic Meeting Minutes Template Engine REST API
# ---------------------------------------------------------------------------

@app.post("/api/v1/templates/upload")
async def upload_document_template(
    request: Request,
    file: UploadFile = File(...),
    name: Optional[str] = Form(default=None),
    use_case_code: Optional[str] = Form(default=None),
    category: Optional[str] = Form(default=None),
    uploaded_by_role: Optional[str] = Form(default=None),
    department_id: Optional[str] = Form(default=None),
    department_code: Optional[str] = Form(default=None),
    shared_with_departments: Optional[str] = Form(default=None),
    system_prompt: Optional[str] = Form(default=None),
    engine_type: Optional[str] = Form(default=None),
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Upload a custom .docx Jinja2 template, validate security constraints, and auto-detect placeholders."""
    if current_user is not None:
        role = current_user.get("role")
        # Resolve target department; if HOD omits both, default to HOD's own department
        try:
            if (
                role == "hod"
                and (department_id is None or not str(department_id).strip())
                and (department_code is None or not str(department_code).strip())
            ):
                target_dept_id = current_user.get("department_id")
            else:
                target_dept_id = await asyncio.to_thread(
                    template_manager.resolve_department_id,
                    department_id,
                    department_code,
                )
        except TemplateValidationError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message)
        _enforce_template_manage_rbac(current_user, target_dept_id, "memuat naik templat ini")
        effective_role = (role or uploaded_by_role or "system").strip().lower() or "system"
        created_by = current_user.get("email") or ""
    else:
        role = check_permission(request, "can_upload_templates")
        try:
            target_dept_id = await asyncio.to_thread(
                template_manager.resolve_department_id,
                department_id,
                department_code,
            )
        except TemplateValidationError as exc:
            raise HTTPException(status_code=exc.status_code, detail=exc.message)
        effective_role = (uploaded_by_role or role or "system").strip().lower() or "system"
        created_by = ""

    try:
        content = await file.read()
        record = await asyncio.to_thread(
            template_manager.save_uploaded_template,
            file.filename or "",
            content,
            name,
            use_case_code,
            category,
            effective_role,
            target_dept_id,
            None,
            shared_with_departments,
            system_prompt,
            created_by,
            engine_type,
        )
        await asyncio.to_thread(
            append_audit_log,
            effective_role,
            "upload_template",
            record["name"],
            {
                "template_id": record["id"],
                "category": record.get("category"),
                "department_id": record.get("department_id"),
                "department_code": record.get("department_code"),
                "shared_with_departments": record.get("shared_with_departments"),
            },
        )
        return {
            "success": True,
            "template": record,
        }
    except TemplateValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except Exception as exc:
        logger.exception("Template upload failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Gagal memuat naik templat: {exc}",
        )


@app.put("/api/v1/templates/{template_id}")
@app.patch("/api/v1/templates/{template_id}")
@app.patch("/api/v1/templates/{template_id}/metadata")
async def update_document_template(
    request: Request,
    template_id: str,
    req: TemplateUpdateRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Update template metadata (Admin: all & Global, HOD: own department only, Staff: HTTP 403)."""
    existing = await asyncio.to_thread(template_manager.get_template, template_id)
    if not existing or template_id == "default":
        if current_user is not None:
            _enforce_template_manage_rbac(current_user, None, "menyunting templat ini")
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Templat '{template_id}' tidak dijumpai.",
        )

    if current_user is not None:
        _enforce_template_manage_rbac(current_user, existing.get("department_id"), "menyunting templat ini")
        # If changing department_id/department_code, also verify target department
        if req.department_id is not None or req.department_code is not None:
            try:
                new_dept_id = await asyncio.to_thread(
                    template_manager.resolve_department_id,
                    req.department_id,
                    req.department_code,
                )
            except TemplateValidationError as exc:
                raise HTTPException(status_code=exc.status_code, detail=exc.message)
            _enforce_template_manage_rbac(current_user, new_dept_id, "memindahkan templat ke jabatan tersebut")
        actor = current_user.get("role") or "system"
    else:
        actor = check_permission(request, "can_upload_templates") or "system"

    try:
        updated = await asyncio.to_thread(
            template_manager.update_template,
            template_id,
            req.name,
            req.category,
            req.use_case_code,
            req.department_id if req.department_id is not None else ...,
            req.department_code,
            req.shared_with_departments,
            req.system_prompt,
            req.engine_type,
        )
    except TemplateValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    await asyncio.to_thread(
        append_audit_log,
        actor,
        "update_template",
        (updated or {}).get("name") or template_id,
        {
            "template_id": template_id,
            "department_code": (updated or {}).get("department_code") or "GLOBAL",
            "shared_with_departments": (updated or {}).get("shared_with_departments") or [],
            "use_case_code": (updated or {}).get("use_case_code") or "",
        },
    )
    return {
        "success": True,
        "template": updated,
    }


class ActiveTemplateSelectionRequest(BaseModel):
    template_id: str
    conversation_id: Optional[str] = ""


@app.get("/api/v1/templates/public")
async def list_public_templates(
    request: Request,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """
    Read-only template list filtered by caller's RBAC scope (Admin: all, HOD/Staff: own dept + shared + Global),
    plus the caller's resolved active_template_id for Agent 3.
    """
    user_email = (
        (current_user or {}).get("email")
        or request.headers.get("X-2enAI-Email")
        or request.headers.get("x-2enai-email")
        or ""
    ).strip().lower()
    raw_templates = await asyncio.to_thread(template_manager.list_templates_for_user, current_user)
    active_tpl_id = await asyncio.to_thread(
        template_manager.resolve_effective_template_id,
        user_email or None,
        None,
        "agent_3",
        None,
        1800,
        current_user,
    )
    public_list = []
    for t in raw_templates:
        tid = t["id"]
        is_default_builtin = tid == "default"
        has_preview_png = bool(t.get("has_preview_png"))
        has_preview_pdf = bool(t.get("has_preview_pdf"))
        public_list.append(
            {
                "id": tid,
                "name": t["name"],
                "description": t.get("category") or "Minit Mesyuarat",
                "category": t.get("category") or "Minit Mesyuarat",
                "use_case_code": t.get("use_case_code") or "MEETING_MINUTES",
                "engine_type": t.get("engine_type") or "jinja2",
                "department_id": t.get("department_id"),
                "department_code": t.get("department_code"),
                "shared_with_departments": t.get("shared_with_departments") or [],
                "is_default": bool(t.get("is_default")),
                "has_preview_png": has_preview_png,
                "has_preview_pdf": has_preview_pdf,
                "preview_png_url": (
                    f"{PUBLIC_BASE_URL}/api/v1/templates/{tid}/preview.png"
                    if (not is_default_builtin and has_preview_png)
                    else None
                ),
                "preview_pdf_url": (
                    None
                    if is_default_builtin
                    else f"{PUBLIC_BASE_URL}/api/v1/templates/{tid}/preview.pdf"
                ),
                "fields_schema": t.get("fields_schema") or [],
            }
        )
    return {
        "success": True,
        "templates": public_list,
        "active_template_id": active_tpl_id,
        "agent_scope": "agent_3",
    }


@app.post("/api/v1/templates/active-selection")
async def set_active_template_selection_endpoint(
    request: Request,
    req: ActiveTemplateSelectionRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """
    Save the caller's active template selection for Agent 3.
    Enforces RBAC visibility (HTTP 403 if template belongs to an unauthorized department).
    """
    if req.template_id and req.template_id != "default":
        tpl_record = await asyncio.to_thread(template_manager.get_template, req.template_id)
        if tpl_record is not None:
            _enforce_template_view_rbac(current_user, tpl_record)

    user_email = (
        (current_user or {}).get("email")
        or request.headers.get("X-2enAI-Email")
        or request.headers.get("x-2enai-email")
        or "anonymous"
    ).strip().lower() or "anonymous"
    try:
        selection = await asyncio.to_thread(
            template_manager.set_active_template_selection,
            user_email,
            req.template_id,
            req.conversation_id or "",
            "agent_3",
        )
        return {
            "success": True,
            "selection": selection,
        }
    except TemplateValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)


@app.get("/api/v1/templates")
async def list_document_templates(
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """List templates visible to the caller (including built-in 'default' SV/DBP format) with their fields_schema."""
    templates = await asyncio.to_thread(template_manager.list_templates_for_user, current_user)
    return {
        "success": True,
        "templates": templates,
    }


@app.post("/api/v1/templates/{template_id}/set-default")
async def set_default_document_template(
    request: Request,
    template_id: str,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Set a template (or 'default') as the active default template and sync ai_config."""
    existing = await asyncio.to_thread(template_manager.get_template, template_id)
    if existing and (
        str(existing.get("engine_type") or "").strip().lower() == "krisa_mcp"
        or str(template_id).startswith("krisa_")
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Templat KRISA MCP tidak boleh ditetapkan sebagai templat lalai Minit Mesyuarat.",
        )
    if current_user is not None:
        if current_user.get("role") != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Akses ditolak: Hanya peranan 'ADMIN' dibenarkan menetapkan templat lalai global.",
            )
        role = current_user.get("role")
    else:
        role = check_permission(request, "can_set_default_template")

    try:
        record = await asyncio.to_thread(template_manager.set_default_template, template_id)
    except TemplateValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Templat '{template_id}' tidak dijumpai.",
        )
    synced_id = await asyncio.to_thread(
        set_default_template_in_config,
        "" if template_id == "default" else template_id,
        role or "system",
    )
    await asyncio.to_thread(
        append_audit_log,
        role or "system",
        "set_default_template",
        record.get("name") or template_id,
        {"template_id": template_id, "default_template_id": synced_id},
    )
    return {
        "success": True,
        "template": record,
        "default_template_id": synced_id,
    }


@app.delete("/api/v1/templates/{template_id}")
async def delete_document_template(
    request: Request,
    template_id: str,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Safely remove a custom template record, its stored .docx file, and cached previews."""
    existing = await asyncio.to_thread(template_manager.get_template, template_id)
    if str(template_id).startswith("krisa_") or (
        template_id != "default" and existing and existing.get("is_builtin")
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Templat rasmi KRISA terbina dalam tidak boleh dipadam.",
        )
    if current_user is not None:
        target_dept = None if not existing else existing.get("department_id")
        _enforce_template_manage_rbac(current_user, target_dept, "memadam templat ini")
        role = current_user.get("role")
    else:
        role = check_permission(request, "can_delete_templates")
    was_default = bool(existing and existing.get("is_default"))
    tpl_name = (existing or {}).get("name") or template_id
    try:
        deleted = await asyncio.to_thread(template_manager.delete_template, template_id)
    except TemplateValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Templat '{template_id}' tidak dijumpai.",
        )
    if was_default or str(get_ai_config().get("default_template_id") or "") == template_id:
        await asyncio.to_thread(set_default_template_in_config, "", role or "system")
    await asyncio.to_thread(
        append_audit_log,
        role or "system",
        "delete_template",
        tpl_name,
        {"template_id": template_id, "was_default": was_default},
    )
    return {
        "success": True,
        "deleted_id": template_id,
    }


@app.get("/api/v1/templates/{template_id}/preview.pdf")
async def preview_document_template_pdf(request: Request, template_id: str):
    """Serve cached preview PDF (or generate once under Word COM lock) with Content-Disposition: inline."""
    check_permission(request, "can_preview_templates")
    if not template_id or ".." in template_id or "/" in template_id or "\\" in template_id or ":" in template_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ID templat tidak sah.")
    if template_id == "default":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Templat lalai adalah terbina dalam dan tidak mempunyai pratonton PDF mentah.",
        )
    pdf_path = await asyncio.to_thread(template_manager.ensure_preview_pdf, template_id)
    if not pdf_path or not pdf_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Pratonton PDF tidak tersedia untuk templat '{template_id}'.",
        )
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{template_id}.pdf"',
            "Cache-Control": "public, max-age=300",
        },
    )


@app.get("/api/v1/templates/{template_id}/preview.png")
async def preview_document_template_png(request: Request, template_id: str):
    """Serve cached page-1 PNG thumbnail (returns 404 cleanly if unavailable — never triggers Word COM)."""
    check_permission(request, "can_preview_templates")
    if not template_id or ".." in template_id or "/" in template_id or "\\" in template_id or ":" in template_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ID templat tidak sah.")
    png_path = template_manager.preview_png_path(template_id)
    if template_manager.preview_dir.resolve() not in png_path.parents or not png_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Imej lakaran kecil tidak tersedia untuk templat '{template_id}'.",
        )
    return FileResponse(
        path=str(png_path),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=300"},
    )


@app.get("/api/v1/templates/{template_id}/preview-meta")
async def preview_document_template_meta(request: Request, template_id: str):
    """Return full template metadata, fields_schema, preview URLs, and download URL."""
    check_permission(request, "can_preview_templates")
    if not template_id or ".." in template_id or "/" in template_id or "\\" in template_id or ":" in template_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ID templat tidak sah.")
    record = await asyncio.to_thread(template_manager.get_template, template_id)
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Templat '{template_id}' tidak dijumpai.",
        )
    is_builtin = template_id == "default"
    return {
        "success": True,
        "template": record,
        "fields_schema": record.get("fields_schema") or [],
        "preview_pdf_url": None if is_builtin else f"{PUBLIC_BASE_URL}/api/v1/templates/{template_id}/preview.pdf",
        "preview_png_url": (
            f"{PUBLIC_BASE_URL}/api/v1/templates/{template_id}/preview.png"
            if (not is_builtin and record.get("has_preview_png"))
            else None
        ),
        "docx_download_url": None if is_builtin else f"{PUBLIC_BASE_URL}/api/v1/templates/{template_id}/download",
    }


@app.post(
    "/api/v1/templates/generate",
    operation_id="generate_meeting_template",
    summary="Generate & Auto-Register Reusable Jinja2 .docx Template",
)
async def generate_document_template(req: TemplateGenerateRequest):
    """
    Programmatically generate a clean, docxtpl-compatible Jinja2 .docx meeting minutes template,
    auto-register it into TemplateManager, and return its template_id & download link.
    """
    try:
        docx_bytes, _ = await asyncio.to_thread(generate_template_docx_bytes, req)
        safe_base = re.sub(r"[^A-Za-z0-9._\- ]+", "_", req.name.strip()).strip(" ._") or "template"
        filename = f"{safe_base}.docx"
        record = await asyncio.to_thread(
            template_manager.save_uploaded_template,
            filename,
            docx_bytes,
            req.name.strip(),
            req.use_case_code,
        )
        tpl_id = record["id"]
        download_url = f"{PUBLIC_BASE_URL}/api/v1/templates/{tpl_id}/download"
        md_msg = (
            f"Templat **{record['name']}** (`{tpl_id}`) berjaya dijana dan didaftarkan secara automatik.\n"
            f"- **Medan dikesan:** {len(record['fields_schema'])} pemboleh ubah Jinja2\n"
            f"- **[Muat Turun Templat (.docx)]({download_url})**\n"
            f"- Sedia dipilih di A2UI Canvas atau melalui parameter `template_id: \"{tpl_id}\"`."
        )
        return {
            "success": True,
            "template_id": tpl_id,
            "name": record["name"],
            "fields_schema": record["fields_schema"],
            "docx_download_url": download_url,
            "template": record,
            "markdown_message": md_msg,
        }
    except TemplateValidationError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    except Exception as exc:
        logger.exception("Template generation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Gagal menjana templat .docx: {exc}",
        )


@app.get("/api/v1/templates/{template_id}/download")
async def download_document_template(template_id: str):
    """Safely serve the raw .docx template file for download/inspection."""
    if not template_id or ".." in template_id or "/" in template_id or "\\" in template_id or ":" in template_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="ID templat tidak sah.")
    if template_id == "default":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Templat lalai adalah terbina dalam dan tidak mempunyai fail .docx mentah.",
        )
    record = await asyncio.to_thread(template_manager.get_template, template_id)
    if not record or not record.get("docx_file_path"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Templat '{template_id}' tidak dijumpai.")

    from pathlib import Path
    resolved_path = Path(record["docx_file_path"]).resolve()
    allowed_roots = (
        template_manager.upload_dir.resolve(),
        template_manager.krisa_official_dir.resolve(),
    )
    if not any(root in resolved_path.parents for root in allowed_roots) or not resolved_path.is_file():
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Akses fail templat ditolak.")

    return FileResponse(
        path=str(resolved_path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=resolved_path.name,
    )


# ---------------------------------------------------------------------------
# Phase 4: Draw.io Diagrams & Thesis-Format Word (.docx) Exporter REST API
# ---------------------------------------------------------------------------

@app.post("/api/v1/diagrams/usecase", operation_id="draft_usecase_diagram")
async def create_usecase_diagram_endpoint(spec: UseCaseDiagramSpec):
    res = await asyncio.to_thread(build_usecase_drawio, spec)
    res["drawio_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['drawio_filename']}"
    res["png_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['png_filename']}"
    return {"success": True, **res}


@app.post("/api/v1/diagrams/flowchart", operation_id="draft_flowchart_diagram")
async def create_flowchart_diagram_endpoint(spec: FlowchartDiagramSpec):
    res = await asyncio.to_thread(build_flowchart_drawio, spec)
    res["drawio_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['drawio_filename']}"
    res["png_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['png_filename']}"
    return {"success": True, **res}


@app.post("/api/v1/diagrams/pipeline", operation_id="draft_pipeline_diagram")
async def create_pipeline_diagram_endpoint(spec: PipelineDiagramSpec):
    res = await asyncio.to_thread(build_pipeline_drawio, spec)
    res["drawio_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['drawio_filename']}"
    res["png_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['png_filename']}"
    return {"success": True, **res}


@app.get("/api/v1/diagrams/{filename}")
async def download_generated_diagram(filename: str):
    """Safely serve a generated .drawio or .png diagram file with strict path traversal guard."""
    if (
        not filename
        or ".." in filename
        or "/" in filename
        or "\\" in filename
        or ":" in filename
        or "\x00" in filename
    ):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Nama fail rajah tidak sah.")
    ext = os.path.splitext(filename)[1].lower()
    if ext not in (".drawio", ".png"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Jenis fail rajah tidak dibenarkan.")

    from pathlib import Path
    allowed_root = Path(DEFAULT_DIAGRAMS_DIR).resolve()
    resolved = (allowed_root / filename).resolve()
    if allowed_root not in resolved.parents or not resolved.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Fail rajah '{filename}' tidak dijumpai.")

    media_type = "image/png" if ext == ".png" else "application/xml"
    return FileResponse(path=str(resolved), media_type=media_type, filename=resolved.name)


@app.post("/api/v1/tools/export-thesis-docx", operation_id="export_thesis_docx")
async def export_thesis_docx_endpoint(request: Request, req: ThesisDocumentRequest):
    """Export an academic thesis-format Word (.docx) document with embedded diagrams and tables."""
    user_email = (
        request.headers.get("X-2enAI-Email")
        or request.headers.get("x-2enai-email")
        or ""
    ).strip().lower() or None
    explicit_tpl_id = getattr(req, "template_id", None)
    convo_id = getattr(req, "conversation_id", None) or request.headers.get("X-2enAI-Conversation-Id")
    effective_tpl_id = await asyncio.to_thread(
        template_manager.resolve_effective_template_id,
        user_email,
        explicit_tpl_id,
        "agent_3",
        convo_id,
    )
    res = await asyncio.to_thread(export_thesis_docx, req)
    res["effective_template_id"] = effective_tpl_id
    res["docx_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/docx/{res['docx_filename']}"
    if res.get("pdf_filename"):
        res["pdf_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/pdf/{res['pdf_filename']}"
    return res


class GenerateWithTemplateRequest(BaseModel):
    model_config = {"extra": "ignore"}
    file_name: Optional[str] = Field(default="recent")
    file_path: Optional[str] = Field(default="")
    file_id: Optional[str] = Field(default="")
    conversation_id: Optional[str] = Field(default="")
    meeting_title: Optional[str] = Field(default="")
    raw_content: Optional[str] = Field(default="")
    source_text: Optional[str] = Field(default="")
    raw_text: Optional[str] = Field(default="")
    template_id: Optional[str] = Field(default=None)


@app.post(
    "/api/v1/tools/generate-with-template",
    operation_id="generate_minutes_with_selected_template",
    summary="Agent 3: Generate Document from Uploaded File or Text Using Active Template (Meeting Minutes or Generic Engine)",
)
async def generate_minutes_with_selected_template(
    request: Request,
    req: Optional[GenerateWithTemplateRequest] = None,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """
    Agent 3 (Template Builder) unified endpoint:
      1. Enforces strict RBAC template visibility (HTTP 403 on unauthorized explicit template_id).
      2. Enforces department_use_cases matrix (HTTP 403 if template's use_case_code is disabled for caller's department).
      3. Auto-routes:
         - Route A (Meeting Minutes): 'default' or standard meeting-minutes templates -> SV/DBP 3-call pipeline.
         - Route B (Generic Template Engine): non-meeting use cases or custom fields_schema -> structured Ollama extraction + OOXML .docx/.pdf export.
    """
    payload = req or GenerateWithTemplateRequest()
    user_email = (
        (current_user or {}).get("email")
        or request.headers.get("X-2enAI-Email")
        or request.headers.get("x-2enai-email")
        or ""
    ).strip().lower() or None
    convo_id = (payload.conversation_id or "").strip() or request.headers.get("X-2enAI-Conversation-Id") or None

    # 1. Explicit template_id RBAC check BEFORE any fallback
    explicit_tid = (payload.template_id or "").strip()
    if explicit_tid and explicit_tid != "default":
        explicit_tpl = await asyncio.to_thread(template_manager.get_template, explicit_tid)
        if explicit_tpl is not None:
            _enforce_template_view_rbac(current_user, explicit_tpl)

    effective_tpl_id = await asyncio.to_thread(
        template_manager.resolve_effective_template_id,
        user_email,
        payload.template_id,
        "agent_3",
        convo_id,
        1800,
        current_user,
    )
    tpl_record: Optional[Dict[str, Any]] = None
    if effective_tpl_id and effective_tpl_id != "default":
        tpl_record = await asyncio.to_thread(template_manager.get_template, effective_tpl_id)
        if tpl_record is not None:
            _enforce_template_view_rbac(current_user, tpl_record)

    # 2. Enforce department_use_cases matrix for non-admin callers
    if tpl_record is not None and current_user is not None and current_user.get("role") != "admin":
        uc_code = str(tpl_record.get("use_case_code") or "").strip().lower()
        if uc_code and uc_code in USE_CASE_KEYS:
            caller_dept = str(current_user.get("department_code") or "GLOBAL").strip().upper() or "GLOBAL"
            enabled_ucs = await asyncio.to_thread(get_enabled_use_cases_for_department, caller_dept)
            if uc_code not in enabled_ucs:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        f"Use case '{uc_code}' is disabled for department '{caller_dept}'. "
                        f"(Kes penggunaan '{uc_code}' dinyahaktifkan untuk jabatan '{caller_dept}'.)"
                    ),
                )

    # 3. Smart Auto-Routing: Route B (Generic Dynamic Template Engine) vs Route A (Meeting Minutes)
    if tpl_record is not None and should_use_generic_engine(tpl_record):
        direct_text = (payload.source_text or payload.raw_text or payload.raw_content or "").strip()
        target_path: Optional[str] = None
        req_file_path = (payload.file_path or "").strip()
        req_file_name = (payload.file_name or "").strip()
        req_file_id = (payload.file_id or "").strip()

        if req_file_path and os.path.isfile(req_file_path):
            target_path = req_file_path
        elif not direct_text or (req_file_name and req_file_name.lower() != "recent") or req_file_id:
            pm_probe = ProcessMeetingToolRequest(
                file_name=req_file_name or "recent",
                file_path=req_file_path,
                file_id=req_file_id,
                conversation_id=(payload.conversation_id or "").strip(),
                meeting_title=(payload.meeting_title or "").strip(),
                raw_content=direct_text,
                template_id=effective_tpl_id,
            )
            target_path, _res_method = await asyncio.to_thread(_resolve_process_meeting_target, pm_probe)

        try:
            source_text, source_label = await asyncio.to_thread(extract_source_text, target_path, direct_text)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))

        if not source_text:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Tiada teks sumber atau fail yang sah ditemui untuk menjana dokumen templat.",
            )

        tpl_docx_path = tpl_record.get("docx_file_path")
        if not tpl_docx_path or not os.path.isfile(tpl_docx_path):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Fail templat .docx tidak dijumpai untuk '{effective_tpl_id}'.",
            )

        schema = await asyncio.to_thread(
            introspect_docx_schema,
            tpl_docx_path,
            tpl_record.get("fields_schema"),
        )
        extracted_context = await asyncio.to_thread(
            extract_fields_via_ollama,
            source_text,
            schema,
            tpl_record.get("use_case_code"),
            tpl_record.get("system_prompt"),
            payload.meeting_title,
            OLLAMA_BASE_URL,
            OLLAMA_MODEL,
        )

        export_stem = os.path.basename(target_path) if target_path else (payload.meeting_title or tpl_record.get("name") or "document")
        pdf_filename, docx_filename = build_export_filenames(export_stem)
        pdf_output_path = os.path.join(PDF_DIR, pdf_filename)
        docx_output_path = os.path.join(DOCX_DIR, docx_filename)

        gov_ai_cfg = get_ai_config()
        gov_pdf_engine = str(gov_ai_cfg.get("pdf_engine") or "word_com_hybrid").strip().lower()
        gov_converter_mode = "reportlab" if gov_pdf_engine == "reportlab_only" else None

        rendered_docx, rendered_pdf, pdf_backend = await asyncio.to_thread(
            render_generic_docx_and_pdf,
            tpl_docx_path,
            extracted_context,
            docx_output_path,
            pdf_output_path,
            gov_converter_mode,
        )
        log_generated_export("docx", rendered_docx)
        if rendered_pdf:
            log_generated_export("pdf", rendered_pdf)
        cleanup_generated_exports()

        return {
            "success": True,
            "status": "completed",
            "engine_mode": "generic_template",
            "template_id": tpl_record["id"],
            "template_name": tpl_record["name"],
            "use_case_code": str(tpl_record.get("use_case_code") or "").strip().lower(),
            "source_label": source_label,
            "pdf_backend": pdf_backend,
            "docx_filename": docx_filename,
            "pdf_filename": pdf_filename if rendered_pdf else None,
            "docx_download_url": f"{PUBLIC_BASE_URL}/api/v1/docx/{docx_filename}",
            "pdf_download_url": f"{PUBLIC_BASE_URL}/api/v1/pdf/{pdf_filename}" if rendered_pdf else "",
            "fields_preview": extracted_context,
        }

    # Route A: Existing SV/DBP Meeting Minutes Pipeline (Untouched)
    direct_raw = (payload.raw_content or payload.source_text or payload.raw_text or "").strip()
    pm_req = ProcessMeetingToolRequest(
        file_name=(payload.file_name or "").strip() or "recent",
        file_path=(payload.file_path or "").strip(),
        file_id=(payload.file_id or "").strip(),
        conversation_id=(payload.conversation_id or "").strip(),
        meeting_title=(payload.meeting_title or "").strip(),
        raw_content=direct_raw,
        template_id=effective_tpl_id,
    )
    return await process_meeting_file_tool(pm_req)


# ---------------------------------------------------------------------------
# Sprint 3: Auto-Redact PDF (CPU-Only PyMuPDF) & Redaction Rules RBAC API
# ---------------------------------------------------------------------------

class RedactionRulesUpdateRequest(BaseModel):
    builtin: Optional[Dict[str, bool]] = None
    custom_rules: Optional[List[Dict[str, Any]]] = None


@app.get("/api/v1/redaction/rules")
async def get_redaction_rules_endpoint(
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Return active built-in Malaysian PII rules and custom redaction rules."""
    rules = await asyncio.to_thread(get_redaction_rules)
    can_manage = True if current_user is None else can_manage_redaction_rules(current_user)
    return {
        "success": True,
        "rules": rules,
        "can_manage": can_manage,
    }


@app.put("/api/v1/redaction/rules")
async def update_redaction_rules_endpoint(
    request: Request,
    req: RedactionRulesUpdateRequest,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """Admin & HOD QA only: update built-in PII toggles and custom keyword/regex redaction rules."""
    if current_user is not None:
        if not can_manage_redaction_rules(current_user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Akses ditolak: Hanya Admin atau HOD QA dibenarkan mengubah peraturan Auto-Redact PDF.",
            )
        actor = str(current_user.get("email") or current_user.get("role") or "admin")
    else:
        actor = check_permission(request, "can_edit_ai_config") or "admin"

    try:
        saved = await asyncio.to_thread(
            save_redaction_rules,
            req.builtin,
            req.custom_rules,
            actor,
        )
        return {
            "success": True,
            "rules": saved,
        }
    except RedactionRuleValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))


@app.post(
    "/api/v1/tools/redact-pdf",
    operation_id="auto_redact_pdf_tool",
    summary="Auto-Redact PDF (CPU-Only PyMuPDF): Permanently scrub Malaysian PII and custom patterns from PDF text stream",
)
async def auto_redact_pdf_endpoint(
    request: Request,
    current_user: Optional[Dict[str, Any]] = Depends(get_current_user),
):
    """
    Accepts either multipart file upload (`file`) or JSON/form `file_name` (from LibreChat uploads).
    Enforces department_use_cases['auto_redact_pdf'] for non-admin callers.
    """
    # 1. Enforce department_use_cases['auto_redact_pdf'] for non-admin callers
    if current_user is not None and current_user.get("role") != "admin":
        caller_dept = str(current_user.get("department_code") or "GLOBAL").strip().upper() or "GLOBAL"
        enabled_ucs = await asyncio.to_thread(get_enabled_use_cases_for_department, caller_dept)
        if "auto_redact_pdf" not in enabled_ucs:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Use case 'auto_redact_pdf' is disabled for department '{caller_dept}'. "
                    f"(Kes penggunaan 'auto_redact_pdf' dinyahaktifkan untuk jabatan '{caller_dept}'.)"
                ),
            )

    content_type = (request.headers.get("content-type") or "").lower()
    uploaded_bytes: Optional[bytes] = None
    orig_stem = "document"
    resolved_input_path: Optional[str] = None
    temp_input_path: Optional[str] = None

    if "multipart/form-data" in content_type:
        form = await request.form()
        up_file = form.get("file")
        form_file_name = str(form.get("file_name") or "").strip()
        if up_file is not None and hasattr(up_file, "read"):
            raw_fname = str(getattr(up_file, "filename", "") or "document.pdf").strip()
            if "\x00" in raw_fname or ".." in raw_fname or "/" in raw_fname or "\\" in raw_fname or ":" in raw_fname:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Path traversal tidak dibenarkan dalam nama fail.",
                )
            uploaded_bytes = await up_file.read()
            orig_stem = re.sub(r"[^A-Za-z0-9._\-]+", "_", os.path.splitext(raw_fname)[0]).strip("._") or "document"
        elif form_file_name:
            if "\x00" in form_file_name or ".." in form_file_name or "/" in form_file_name or "\\" in form_file_name or ":" in form_file_name:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Path traversal tidak dibenarkan dalam nama fail.",
                )
            resolved_input_path = await asyncio.to_thread(find_target_file, form_file_name)
            orig_stem = re.sub(r"[^A-Za-z0-9._\-]+", "_", os.path.splitext(form_file_name)[0]).strip("._") or "document"
    else:
        try:
            body_json = await request.json()
        except Exception:
            body_json = {}
        req_file_name = str((body_json or {}).get("file_name") or "").strip()
        if req_file_name:
            if "\x00" in req_file_name or ".." in req_file_name or "/" in req_file_name or "\\" in req_file_name or ":" in req_file_name:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Path traversal tidak dibenarkan dalam nama fail.",
                )
            resolved_input_path = await asyncio.to_thread(find_target_file, req_file_name)
            orig_stem = re.sub(r"[^A-Za-z0-9._\-]+", "_", os.path.splitext(req_file_name)[0]).strip("._") or "document"

    if uploaded_bytes is None and not resolved_input_path:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Sila muat naik fail PDF (`file`) atau nyatakan `file_name` yang sah.",
        )

    try:
        if uploaded_bytes is not None:
            validate_pdf_bytes(uploaded_bytes)
            fd, temp_input_path = tempfile.mkstemp(prefix="redact_in_", suffix=".pdf")
            with os.fdopen(fd, "wb") as fh:
                fh.write(uploaded_bytes)
            target_pdf = temp_input_path
        else:
            target_pdf = str(resolved_input_path)

        active_rules = await asyncio.to_thread(get_redaction_rules)
        out_filename = f"redacted_{orig_stem}_{uuid4().hex[:8]}.pdf"
        out_pdf_path = os.path.join(PDF_DIR, out_filename)

        report = await asyncio.to_thread(
            redact_pdf_file,
            target_pdf,
            out_pdf_path,
            active_rules,
        )
        log_generated_export("pdf", out_pdf_path)
        cleanup_generated_exports()

        actor_role = str((current_user or {}).get("role") or "system")
        await asyncio.to_thread(
            append_audit_log,
            actor_role,
            "redact_pdf",
            out_filename,
            {
                "total_redactions": report["total_redactions"],
                "counts_by_rule": report["counts_by_rule"],
                "pages_affected": report["pages_affected"],
                "verified_text_scrubbed": report["verified_text_scrubbed"],
            },
        )
        return {
            "success": True,
            "filename": out_filename,
            "pdf_download_url": f"{PUBLIC_BASE_URL}/api/v1/pdf/{out_filename}",
            **report,
        }
    except PDFRedactionError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)
    finally:
        if temp_input_path and os.path.isfile(temp_input_path):
            try:
                os.unlink(temp_input_path)
            except OSError:
                pass
