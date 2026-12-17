"""
Isolated Nextcloud Auto-Sync & Local RAG Microservice (Port 8001).

Zero-Touch against ai-service:
- Watches ai-service/generated_pdfs (read-only) every POLL_INTERVAL_SECONDS
- Uploads new/modified PDFs to Nextcloud /Minit_Mesyuarat via WebDAV PUT
- Indexes Nextcloud /Minit_Mesyuarat documents into persistent ChromaDB via Ollama nomic-embed-text
- Exposes clean OpenAPI 3.0 endpoints for LibreChat Actions/Tools
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from rag_engine import NextcloudRAGEngine
from webdav_sync import NextcloudWebDAVSync

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("nextcloud-rag.app")

NEXTCLOUD_BASE_URL = os.getenv("NEXTCLOUD_BASE_URL", "http://localhost:8088").rstrip("/")
NEXTCLOUD_USERNAME = os.getenv("NEXTCLOUD_USERNAME", "").strip()
NEXTCLOUD_PASSWORD = os.getenv("NEXTCLOUD_PASSWORD", "").strip()
if not NEXTCLOUD_USERNAME or not NEXTCLOUD_PASSWORD:
    logger.warning(
        "NEXTCLOUD_USERNAME or NEXTCLOUD_PASSWORD is not set in environment; "
        "Nextcloud WebDAV sync will fail until configured in .env."
    )
NEXTCLOUD_TARGET_FOLDER = os.getenv("NEXTCLOUD_TARGET_FOLDER", "/Minit_Mesyuarat")
NEXTCLOUD_VERIFY_TLS = os.getenv("NEXTCLOUD_VERIFY_TLS", "true").strip().lower() not in ("0", "false", "no")

REPO_ROOT = os.path.dirname(BASE_DIR)
WATCH_PDF_DIR = os.getenv(
    "WATCH_PDF_DIR",
    os.path.join(REPO_ROOT, "ai-service", "generated_pdfs"),
)
POLL_INTERVAL_SECONDS = max(3, int(os.getenv("POLL_INTERVAL_SECONDS", "10")))

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")

CHROMA_PERSIST_DIR = os.path.abspath(
    os.path.join(BASE_DIR, os.getenv("CHROMA_PERSIST_DIR", "./chroma_db"))
)
SYNC_STATE_DB = os.path.abspath(
    os.path.join(BASE_DIR, os.getenv("SYNC_STATE_DB", "./sync_state.sqlite3"))
)
RAG_COLLECTION_NAME = os.getenv("RAG_COLLECTION_NAME", "nextcloud_minit_mesyuarat")
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "900"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "180"))

sync_client = NextcloudWebDAVSync(
    base_url=NEXTCLOUD_BASE_URL,
    username=NEXTCLOUD_USERNAME,
    password=NEXTCLOUD_PASSWORD,
    target_folder=NEXTCLOUD_TARGET_FOLDER,
    watch_pdf_dir=WATCH_PDF_DIR,
    state_db_path=SYNC_STATE_DB,
    verify_tls=NEXTCLOUD_VERIFY_TLS,
)

rag_engine = NextcloudRAGEngine(
    ollama_base_url=OLLAMA_BASE_URL,
    embed_model=OLLAMA_EMBED_MODEL,
    chroma_persist_dir=CHROMA_PERSIST_DIR,
    state_db_path=SYNC_STATE_DB,
    collection_name=RAG_COLLECTION_NAME,
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
)

sync_lock = asyncio.Lock()


async def run_full_sync_cycle() -> Dict[str, Any]:
    """Run PDF folder -> Nextcloud upload, then Nextcloud -> ChromaDB incremental indexing."""
    async with sync_lock:
        upload_stats = await asyncio.to_thread(sync_client.sync_pdf_folder_to_nextcloud)
        index_stats = await asyncio.to_thread(rag_engine.index_nextcloud_documents, sync_client)
        return {
            "success": not (upload_stats.get("errors") or index_stats.get("errors")),
            "upload": upload_stats,
            "indexing": index_stats,
        }


async def _background_poller(stop_event: asyncio.Event) -> None:
    logger.info(
        "Background watcher started: polling '%s' every %ds -> %s%s",
        WATCH_PDF_DIR,
        POLL_INTERVAL_SECONDS,
        NEXTCLOUD_BASE_URL,
        NEXTCLOUD_TARGET_FOLDER,
    )
    while not stop_event.is_set():
        try:
            res = await run_full_sync_cycle()
            up = res["upload"].get("uploaded", 0)
            idx = res["indexing"].get("indexed", 0)
            if up or idx:
                logger.info("Background sync completed: uploaded=%d, indexed=%d", up, idx)
        except Exception as exc:
            logger.warning("Background sync cycle error: %s", exc)
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=POLL_INTERVAL_SECONDS)
        except asyncio.TimeoutError:
            continue


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop_event = asyncio.Event()
    poller_task = asyncio.create_task(_background_poller(stop_event))
    try:
        yield
    finally:
        stop_event.set()
        poller_task.cancel()
        try:
            await poller_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Nextcloud Meeting Minutes RAG Tool API",
    description=(
        "Zero-Touch Nextcloud WebDAV Auto-Archive & Local RAG Search API for LibreChat. "
        "Searches archived meeting minutes stored in Nextcloud and returns grounded excerpts with source links."
    ),
    version="1.0.0",
    lifespan=lifespan,
    servers=[
        {"url": "http://host.docker.internal:8001", "description": "Docker (LibreChat) Access"},
        {"url": "http://localhost:8001", "description": "Local Host Access"},
    ],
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
    allow_methods=["*"],
    allow_headers=["*"],
)


class HealthResponse(BaseModel):
    status: str
    nextcloud_reachable: bool
    nextcloud_detail: str
    ollama_reachable: bool
    embed_model: str
    embed_model_available: bool
    total_indexed_documents: int
    total_indexed_chunks: int


class SyncNowResponse(BaseModel):
    success: bool
    upload: Dict[str, Any]
    indexing: Dict[str, Any]


class SearchNextcloudRequest(BaseModel):
    query: str = Field(
        ...,
        min_length=2,
        description="Soalan atau kata kunci carian dalam Bahasa Melayu atau Bahasa Inggeris mengenai minit mesyuarat yang disimpan dalam Nextcloud.",
    )
    top_k: int = Field(
        default=5,
        ge=1,
        le=20,
        description="Bilangan petikan relevan maksimum untuk dipulangkan (lalai: 5).",
    )


class SearchNextcloudResultItem(BaseModel):
    source_file: str = Field(description="Nama fail minit mesyuarat dalam Nextcloud.")
    nextcloud_url: str = Field(description="Pautan terus ke fail tersebut dalam Nextcloud.")
    chunk_index: int = Field(description="Indeks bahagian teks dokumen.")
    score: float = Field(description="Skor persamaan semantik (0.0 hingga 1.0).")
    excerpt: str = Field(description="Petikan teks asal daripada dokumen minit mesyuarat.")


class SearchNextcloudResponse(BaseModel):
    success: bool
    query: str
    total_indexed_chunks: int
    results: List[SearchNextcloudResultItem]


@app.get("/health", response_model=HealthResponse, operation_id="health_check", summary="Check Nextcloud, Ollama, and RAG Index Health")
async def health_check():
    nc_ok, nc_detail = await asyncio.to_thread(sync_client.check_reachable)
    ol_ok, model_ok, _ = await asyncio.to_thread(rag_engine.check_ollama_reachable)
    total_docs = await asyncio.to_thread(rag_engine.total_indexed_documents)
    total_chunks = await asyncio.to_thread(rag_engine.total_indexed_chunks)

    overall = "ok" if (nc_ok and ol_ok and model_ok) else "degraded"
    return HealthResponse(
        status=overall,
        nextcloud_reachable=nc_ok,
        nextcloud_detail=nc_detail,
        ollama_reachable=ol_ok,
        embed_model=OLLAMA_EMBED_MODEL,
        embed_model_available=model_ok,
        total_indexed_documents=total_docs,
        total_indexed_chunks=total_chunks,
    )


@app.post(
    "/api/v1/sync-now",
    response_model=SyncNowResponse,
    operation_id="sync_nextcloud_now",
    summary="Trigger Immediate PDF Upload to Nextcloud and RAG Indexing",
)
async def sync_now():
    result = await run_full_sync_cycle()
    return SyncNowResponse(**result)


def _rag_is_truthy(val: Optional[str]) -> bool:
    return str(val or "").strip().lower() in ("1", "true", "yes", "on")


def _rag_jwt_secret() -> str:
    return str(os.getenv("LIBRECHAT_JWT_SECRET") or "").strip()


def _rag_jwt_algorithm() -> str:
    return str(os.getenv("LIBRECHAT_JWT_ALGORITHM") or "HS256").strip() or "HS256"


def _rag_allow_legacy_headers() -> bool:
    raw = os.getenv("ALLOW_LEGACY_IDENTITY_HEADERS")
    if raw is not None and str(raw).strip() != "":
        return _rag_is_truthy(raw)
    return not bool(_rag_jwt_secret())


def resolve_rag_user(request: Request) -> Optional[Dict[str, Any]]:
    """
    Verify Bearer JWT (using LIBRECHAT_JWT_SECRET) or fall back to legacy identity headers
    when ALLOW_LEGACY_IDENTITY_HEADERS is enabled.
    Returns None only when legacy mode is active and no identity headers are provided.
    """
    auth_header = (request.headers.get("Authorization") or request.headers.get("authorization") or "").strip()
    if auth_header:
        if not auth_header.lower().startswith("bearer "):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Format header Authorization mestilah 'Bearer <token>'.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        token = auth_header[7:].strip()
        secret = _rag_jwt_secret()
        if not token or not secret:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Token JWT tidak sah atau LIBRECHAT_JWT_SECRET tidak dikonfigurasi.",
                headers={"WWW-Authenticate": "Bearer"},
            )
        try:
            import jwt  # PyJWT

            claims = jwt.decode(
                token,
                secret,
                algorithms=[_rag_jwt_algorithm()],
                options={"require": ["exp"]},
            )
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=f"Token JWT tidak sah atau tamat tempoh: {exc}",
                headers={"WWW-Authenticate": "Bearer"},
            ) from exc
        role = str(claims.get("role") or claims.get("librechat_role") or "staff").strip().lower()
        if role not in ("admin", "hod", "staff"):
            role = "admin" if role == "administrator" else "staff"
        dept_code = str(claims.get("department_code") or claims.get("department") or "").strip().upper() or None
        email = str(claims.get("email") or claims.get("sub") or "").strip().lower()
        return {
            "email": email,
            "role": role,
            "department_code": dept_code,
            "auth_source": "jwt",
        }

    if not _rag_allow_legacy_headers():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Pengesahan JWT diperlukan (Authorization: Bearer <token>).",
            headers={"WWW-Authenticate": "Bearer"},
        )

    role_hdr = (
        request.headers.get("X-2enAI-Role")
        or request.headers.get("x-2enai-role")
        or request.headers.get("X-2enAI-LibreChat-Role")
        or request.headers.get("x-2enai-librechat-role")
        or ""
    ).strip().lower()
    dept_hdr = (
        request.headers.get("X-2enAI-Department")
        or request.headers.get("x-2enai-department")
        or ""
    ).strip().upper()
    email_hdr = (
        request.headers.get("X-2enAI-Email")
        or request.headers.get("x-2enai-email")
        or ""
    ).strip().lower()

    if not role_hdr and not dept_hdr and not email_hdr:
        return None

    eff_role = "admin" if role_hdr == "admin" else ("hod" if role_hdr == "hod" else "staff")
    return {
        "email": email_hdr,
        "role": eff_role,
        "department_code": dept_hdr or None,
        "auth_source": "legacy_header",
    }


class RagPlusSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)


class RagPlusSourceItem(BaseModel):
    filename: str
    department_id: str
    source_path: str
    nextcloud_url: str
    snippet: str
    score: float


class RagPlusSearchResponse(BaseModel):
    success: bool
    query: str
    scope: str
    sources: List[RagPlusSourceItem]


@app.post(
    "/api/v1/rag/search",
    response_model=RagPlusSearchResponse,
    operation_id="rag_plus_search",
    summary="RAG+ Department-Scoped Semantic Search with Structured Sources",
)
async def rag_plus_search(
    req: RagPlusSearchRequest,
    current_user: Optional[Dict[str, Any]] = Depends(resolve_rag_user),
):
    """
    In-place RAG+ semantic search enforcing department + Global RBAC isolation.
    Admin searches all collections; HOD/Staff automatically filtered to own department + Global.
    """
    user_role = current_user.get("role") if current_user else None
    user_dept = current_user.get("department_code") if current_user else None
    try:
        hits = await asyncio.to_thread(
            rag_engine.search_documents,
            req.query,
            req.top_k,
            user_role,
            user_dept,
        )
    except Exception as exc:
        logger.exception("RAG+ search failed for query=%r", req.query)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ralat carian RAG+: {exc}",
        )

    scope_label = "ALL" if (user_role in (None, "admin")) else (f"{user_dept}+GLOBAL" if user_dept else "GLOBAL")
    return RagPlusSearchResponse(
        success=True,
        query=req.query,
        scope=scope_label,
        sources=[
            RagPlusSourceItem(
                filename=h["filename"],
                department_id=h["department_id"],
                source_path=h["source_path"],
                nextcloud_url=h["nextcloud_url"],
                snippet=h["snippet"],
                score=h["score"],
            )
            for h in hits
        ],
    )


@app.post(
    "/api/v1/tools/search-nextcloud",
    response_model=SearchNextcloudResponse,
    operation_id="search_nextcloud_minutes",
    summary="Search Archived Meeting Minutes in Nextcloud (RAG)",
)
async def search_nextcloud(
    req: SearchNextcloudRequest,
    current_user: Optional[Dict[str, Any]] = Depends(resolve_rag_user),
):
    """
    Mencari petikan minit mesyuarat yang disimpan dalam Nextcloud berdasarkan soalan pengguna
    menggunakan carian semantik tempatan (Ollama nomic-embed-text + ChromaDB).
    """
    user_role = current_user.get("role") if current_user else None
    user_dept = current_user.get("department_code") if current_user else None
    try:
        hits = await asyncio.to_thread(
            rag_engine.search_documents,
            req.query,
            req.top_k,
            user_role,
            user_dept,
        )
        total_chunks = await asyncio.to_thread(rag_engine.total_indexed_chunks)
    except Exception as exc:
        logger.exception("Search failed for query=%r", req.query)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ralat carian RAG Nextcloud: {exc}",
        )

    return SearchNextcloudResponse(
        success=True,
        query=req.query,
        total_indexed_chunks=total_chunks,
        results=[
            SearchNextcloudResultItem(
                source_file=h["source_file"],
                nextcloud_url=h["nextcloud_url"],
                chunk_index=h["chunk_index"],
                score=h["score"],
                excerpt=h["excerpt"],
            )
            for h in hits
        ],
    )


class SearchReferencesRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    exclude_filename: str = Field(default="", max_length=512)
    top_k: int = Field(default=3, ge=1, le=10)


class SearchReferenceItem(BaseModel):
    filename: str
    score: float
    snippet: str
    pdf_url: str


class SearchReferencesResponse(BaseModel):
    results: List[SearchReferenceItem]


@app.post(
    "/api/v1/rag/search-references",
    response_model=SearchReferencesResponse,
    operation_id="search_rag_references",
    summary="Search Past Meeting Minutes References (excluding current document)",
)
async def search_rag_references(
    req: SearchReferencesRequest,
    current_user: Optional[Dict[str, Any]] = Depends(resolve_rag_user),
):
    """
    Lightweight semantic search against `nextcloud_minit_mesyuarat` using Ollama `nomic-embed-text`.
    Excludes chunks belonging to `exclude_filename` and respects the caller's department/Global scope.
    """
    user_role = current_user.get("role") if current_user else None
    user_dept = current_user.get("department_code") if current_user else None
    try:
        hits = await asyncio.to_thread(
            rag_engine.search_references,
            req.query,
            req.exclude_filename,
            req.top_k,
            user_role,
            user_dept,
        )
    except Exception as exc:
        logger.warning("RAG search-references failed for query=%r: %s", req.query[:80], exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"RAG reference search unavailable: {exc}",
        )

    return SearchReferencesResponse(
        results=[SearchReferenceItem(**h) for h in hits],
    )


# ------------------------------------------------------------------
# RSL Style Memory Endpoints (Isolated `minutes_style_fewshot` Collection)
# ------------------------------------------------------------------


class StyleMemoryLearnRequest(BaseModel):
    document_id: str = Field(default="unknown", max_length=128)
    topic_summary: str = Field(..., min_length=5, max_length=500)
    example_text: str = Field(..., min_length=10, max_length=1500)
    section: str = Field(default="sec2", max_length=32)


class StyleMemoryRetrieveRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=1000)
    top_k: int = Field(default=2, ge=1, le=3)
    max_chars: int = Field(default=1200, ge=100, le=1600)


@app.post(
    "/api/v1/style-memory/learn",
    operation_id="learn_style_memory",
    summary="Store a PII-filtered meeting minutes style example for RSL Dynamic Few-Shot",
)
async def style_memory_learn(req: StyleMemoryLearnRequest):
    if os.getenv("ENABLE_RSL_STYLE_MEMORY", "true").strip().lower() in ("0", "false", "no"):
        return {"stored": False, "reason": "style_memory_disabled"}
    try:
        return await asyncio.to_thread(
            rag_engine.learn_style_example,
            req.document_id,
            req.topic_summary,
            req.example_text,
            req.section,
        )
    except Exception as exc:
        logger.warning("Style memory learn failed (fail-open): %s", exc)
        return {"stored": False, "reason": "embed_error"}


@app.post(
    "/api/v1/style-memory/retrieve",
    operation_id="retrieve_style_memory",
    summary="Retrieve 1-2 closest minutes style examples from isolated minutes_style_fewshot collection",
)
async def style_memory_retrieve(req: StyleMemoryRetrieveRequest):
    if os.getenv("ENABLE_RSL_STYLE_MEMORY", "true").strip().lower() in ("0", "false", "no"):
        return {"examples": []}
    try:
        examples = await asyncio.to_thread(
            rag_engine.retrieve_style_examples,
            req.query,
            req.top_k,
            req.max_chars,
        )
        return {"examples": examples}
    except Exception as exc:
        logger.warning("Style memory retrieve failed (fail-open): %s", exc)
        return {"examples": []}
