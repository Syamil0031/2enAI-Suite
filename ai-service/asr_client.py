"""
Client wrapper for the external Spring Boot `asr-api` + `asr-tools` (Temporal + MinIO) pipeline.
Uploads audio/video files to `asr-api`, polls until the Temporal job completes,
and fetches the resulting transcript (with speaker labels & timestamps) from MinIO.
"""

import json
import logging
import os
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urlparse

import httpx
try:
    from minio import Minio
except ImportError:
    Minio = None

logger = logging.getLogger(__name__)

ASR_API_BASE_URL = os.getenv("ASR_API_BASE_URL", "http://127.0.0.1:8081").rstrip("/")
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "minio").strip().lower()
MINIO_URL = os.getenv("MINIO_URL", "http://127.0.0.1:9000")
MINIO_ACCESS_KEY = os.getenv("MINIO_ACCESS_KEY", "asr-local")
MINIO_SECRET_KEY = os.getenv("MINIO_SECRET_KEY", "asr-local-secret-2026")
MINIO_BUCKET = os.getenv("MINIO_BUCKET", "asr-poc")
NEXTCLOUD_URL = os.getenv("NEXTCLOUD_URL", "http://127.0.0.1:8089").rstrip("/")
NEXTCLOUD_USERNAME = os.getenv("NEXTCLOUD_USERNAME", "admin")
NEXTCLOUD_APP_PASSWORD = os.getenv("NEXTCLOUD_APP_PASSWORD", "admin1234")
NEXTCLOUD_BASE_PATH = os.getenv("NEXTCLOUD_BASE_PATH", "asr-poc").strip("/")
ASR_POLL_INTERVAL_SECONDS = float(os.getenv("ASR_POLL_INTERVAL_SECONDS", "3.0"))
ASR_JOB_TIMEOUT_SECONDS = float(os.getenv("ASR_JOB_TIMEOUT_SECONDS", "1800.0"))


def _download_transcript_payload(target_bucket: str, object_key: str) -> str:
    if STORAGE_BACKEND == "nextcloud":
        base = (target_bucket or NEXTCLOUD_BASE_PATH).strip("/")
        clean_key = (object_key or "").replace("\\", "/").lstrip("/")
        full_rel = f"{base}/{clean_key}" if base else clean_key
        encoded_path = "/".join(quote(seg, safe="") for seg in full_rel.split("/") if seg)
        dav_url = f"{NEXTCLOUD_URL}/remote.php/dav/files/{quote(NEXTCLOUD_USERNAME, safe='')}/{encoded_path}"
        resp = httpx.get(dav_url, auth=(NEXTCLOUD_USERNAME, NEXTCLOUD_APP_PASSWORD), timeout=60.0)
        resp.raise_for_status()
        return resp.text

    minio_client = _build_minio_client()
    obj = minio_client.get_object(target_bucket, object_key)
    try:
        return obj.read().decode("utf-8", errors="replace")
    finally:
        obj.close()
        obj.release_conn()


def _build_minio_client() -> Minio:
    parsed = urlparse(MINIO_URL if "://" in MINIO_URL else f"http://{MINIO_URL}")
    endpoint = parsed.netloc or parsed.path
    secure = parsed.scheme == "https"
    return Minio(
        endpoint,
        access_key=MINIO_ACCESS_KEY,
        secret_key=MINIO_SECRET_KEY,
        secure=secure,
    )


def _extract_segments_and_text(raw_payload: str) -> Tuple[List[Dict[str, Any]], str, float, str]:
    """
    Normalize transcript payload returned by asr-tools (JSON or plain text) into
    the exact 4-tuple expected by ai-service/main.py:
        (segments_list, full_transcript_text, duration_seconds, detected_language)
    """
    raw_s = (raw_payload or "").strip()
    if not raw_s:
        return [], "", 0.0, "unknown"

    try:
        parsed = json.loads(raw_s)
    except Exception:
        return [], raw_s, 0.0, "unknown"

    detected_lang = "unknown"
    duration = 0.0
    raw_segments: List[Dict[str, Any]] = []

    if isinstance(parsed, dict):
        detected_lang = str(parsed.get("language") or parsed.get("detected_language") or "unknown")
        duration = float(parsed.get("duration") or parsed.get("duration_seconds") or 0.0)
        for key in ("segments", "utterances", "turns", "results", "transcript"):
            val = parsed.get(key)
            if isinstance(val, list):
                raw_segments = val
                break
        if not raw_segments and isinstance(parsed.get("text"), str):
            return [], parsed["text"].strip(), duration, detected_lang
    elif isinstance(parsed, list):
        raw_segments = parsed

    seg_list: List[Dict[str, Any]] = []
    text_lines: List[str] = []
    max_end = duration

    for item in raw_segments:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or item.get("transcript") or "").strip()
        if not text:
            continue
        start = float(item.get("start") or item.get("start_time") or 0.0)
        end = float(item.get("end") or item.get("end_time") or start)
        if end > max_end:
            max_end = end
        speaker = str(item.get("speaker") or item.get("speaker_id") or "").strip()

        seg_entry: Dict[str, Any] = {
            "start": round(start, 2),
            "end": round(end, 2),
            "text": text,
        }
        if speaker:
            seg_entry["speaker"] = speaker
            text_lines.append(f"{speaker}: {text}")
        else:
            text_lines.append(text)
        seg_list.append(seg_entry)

    full_text = "\n".join(text_lines).strip()
    return seg_list, full_text, float(max_end), detected_lang


def check_asr_api_health(timeout: float = 5.0) -> bool:
    """Return True if the external asr-api actuator health endpoint reports UP."""
    try:
        resp = httpx.get(f"{ASR_API_BASE_URL}/actuator/health", timeout=timeout)
        if resp.status_code == 200:
            data = resp.json()
            return str(data.get("status", "")).upper() == "UP"
    except Exception:
        pass
    return False


def transcribe_via_asr_api(
    file_path: str,
    bucket: Optional[str] = None,
    poll_interval: float = ASR_POLL_INTERVAL_SECONDS,
    timeout: float = ASR_JOB_TIMEOUT_SECONDS,
    progress_callback: Optional[Any] = None,
    cancel_event: Optional[Any] = None,
) -> Tuple[List[Dict[str, Any]], str, float, str]:
    """
    Synchronous worker compatible with asyncio.to_thread() in ai-service/main.py.
    1. Uploads file_path to POST /jobs (multipart/form-data)
    2. Polls GET /jobs/{jobId} until COMPLETED
    3. Downloads transcriptObjectKey from MinIO
    4. Returns (segments_list, full_transcript_text, duration_seconds, detected_language)
    """
    if cancel_event is not None and cancel_event.is_set():
        raise RuntimeError("ASR_JOB_CANCELLED")

    target_bucket = bucket or MINIO_BUCKET
    filename = os.path.basename(file_path)

    logger.info(f"[asr-api] Uploading '{filename}' to {ASR_API_BASE_URL}/jobs ...")
    with open(file_path, "rb") as f:
        files = {"file": (filename, f)}
        data_parts = {"bucket": target_bucket} if target_bucket else None
        resp = httpx.post(
            f"{ASR_API_BASE_URL}/jobs",
            files=files,
            data=data_parts,
            timeout=120.0,
        )
    resp.raise_for_status()
    job_info = resp.json()
    job_id = job_info["jobId"]
    logger.info(f"[asr-api] Created job {job_id} (workflowId={job_info.get('workflowId')})")

    deadline = time.time() + timeout
    last_status = None
    while time.time() < deadline:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("ASR_JOB_CANCELLED")

        status_resp = httpx.get(f"{ASR_API_BASE_URL}/jobs/{job_id}", timeout=30.0)
        status_resp.raise_for_status()
        status_data = status_resp.json()
        state = str(status_data.get("status") or "").upper()
        raw_pct = status_data.get("progressPercent")
        if callable(progress_callback) and isinstance(raw_pct, (int, float)):
            try:
                progress_callback(max(1, min(99, int(raw_pct))))
            except Exception:
                pass

        if state != last_status:
            logger.info(
                f"[asr-api] Job {job_id} status={state} step={status_data.get('currentStep')} "
                f"progress={raw_pct}%"
            )
            last_status = state

        if state == "COMPLETED":
            object_key = status_data.get("transcriptObjectKey")
            if not object_key:
                raise RuntimeError(f"ASR job {job_id} completed without transcriptObjectKey.")
            raw_payload = _download_transcript_payload(target_bucket, object_key)
            return _extract_segments_and_text(raw_payload)

        if state in ("FAILED", "CANCELLED", "ERROR"):
            raise RuntimeError(
                f"ASR job {job_id} ended with status={state}: {status_data.get('errorMessage')}"
            )

        time.sleep(poll_interval)

    raise TimeoutError(f"ASR job {job_id} timed out after {timeout}s")
