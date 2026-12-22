"""
Nextcloud -> Local Ollama Embeddings + Persistent ChromaDB RAG Engine.

Downloads .pdf / .docx / .txt files directly from Nextcloud via WebDAV, extracts text,
splits into overlapping chunks with metadata (source_file, nextcloud_url), embeds using
local Ollama (`nomic-embed-text`), and stores persistently in ChromaDB with incremental
ETag/SHA-256 skip tracking.
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import chromadb
import docx
import httpx
from pypdf import PdfReader

from webdav_sync import NextcloudWebDAVSync

logger = logging.getLogger("nextcloud-rag.engine")

CANONICAL_DEPARTMENTS = ("GLOBAL", "BA_SA", "QA", "PM", "DEV")
VALID_DEPARTMENT_SET = set(CANONICAL_DEPARTMENTS)
ALLOWED_INGEST_EXTENSIONS = (".pdf", ".docx", ".txt", ".md")


def trim_snippet_word_boundary(text: str, max_chars: int = 360) -> str:
    """Trim snippet cleanly on a word boundary and append ellipsis when truncated."""
    cleaned = " ".join((text or "").split()).strip()
    if len(cleaned) <= max_chars:
        return cleaned
    cut = cleaned[:max_chars]
    last_sp = cut.rfind(" ")
    if last_sp > max_chars // 2:
        cut = cut[:last_sp]
    return cut.rstrip(" ,;:-–—") + "…"


def extract_text_from_bytes(filename: str, data: bytes) -> str:
    """Extract clean plain text from PDF, DOCX, or TXT bytes."""
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".pdf":
        reader = PdfReader(io.BytesIO(data))
        pages: List[str] = []
        for page in reader.pages:
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append(txt)
        return "\n\n".join(pages).strip()

    if ext == ".docx":
        document = docx.Document(io.BytesIO(data))
        parts: List[str] = []
        for para in document.paragraphs:
            t = para.text.strip()
            if t:
                parts.append(t)
        for table in document.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts).strip()

    if ext in (".txt", ".md"):
        return data.decode("utf-8", errors="ignore").strip()

    return ""


def chunk_text(text: str, chunk_size: int = 900, chunk_overlap: int = 180) -> List[str]:
    """Split text into overlapping chunks preserving readability."""
    cleaned = re.sub(r"[ \t]+", " ", text or "")
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: List[str] = []
    start = 0
    n = len(cleaned)
    while start < n:
        end = min(start + chunk_size, n)
        if end < n:
            # Prefer breaking on paragraph, newline, or sentence boundary inside the latter half
            split_at = cleaned.rfind("\n\n", start + chunk_size // 2, end)
            if split_at == -1:
                split_at = cleaned.rfind("\n", start + chunk_size // 2, end)
            if split_at == -1:
                split_at = cleaned.rfind(". ", start + chunk_size // 2, end)
                if split_at != -1:
                    split_at += 1
            if split_at != -1 and split_at > start:
                end = split_at
        piece = cleaned[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= n:
            break
        next_start = max(end - chunk_overlap, start + 1)
        start = next_start
    return chunks


class NextcloudRAGEngine:
    def __init__(
        self,
        ollama_base_url: str,
        embed_model: str,
        chroma_persist_dir: str,
        state_db_path: str,
        collection_name: str = "nextcloud_minit_mesyuarat",
        chunk_size: int = 900,
        chunk_overlap: int = 180,
    ) -> None:
        self.ollama_base_url = ollama_base_url.rstrip("/")
        self.embed_model = embed_model
        self.chroma_persist_dir = chroma_persist_dir
        self.state_db_path = state_db_path
        self.collection_name = collection_name
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

        os.makedirs(self.chroma_persist_dir, exist_ok=True)
        self._init_db()
        self._chroma_client = chromadb.PersistentClient(path=self.chroma_persist_dir)
        self._collection = self._chroma_client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        self._style_collection = self._chroma_client.get_or_create_collection(
            name="minutes_style_fewshot",
            metadata={"hnsw:space": "cosine"},
        )
        self.backfill_legacy_department_metadata()

    def backfill_legacy_department_metadata(self) -> int:
        """
        Idempotent startup backfill: tag any legacy chunks in the archive collection
        that lack `department_id` or `is_global` as GLOBAL (`is_global=True`) so
        legacy synced PDFs remain searchable under strict ChromaDB `where` filters.
        Never touches `minutes_style_fewshot`.
        """
        updated = 0
        try:
            if not hasattr(self._collection, "get") or not hasattr(self._collection, "update"):
                return 0
            total = int(self._collection.count())
            if total <= 0:
                return 0
            res = self._collection.get(include=["metadatas"])
            ids = res.get("ids") or []
            metas = res.get("metadatas") or []
            upd_ids: List[str] = []
            upd_metas: List[Dict[str, Any]] = []
            for cid, meta in zip(ids, metas):
                m = dict(meta or {})
                dept = str(m.get("department_id") or "").strip().upper()
                has_is_global = "is_global" in m and isinstance(m["is_global"], bool)
                if not dept or not has_is_global:
                    eff_dept = dept if dept in VALID_DEPARTMENT_SET else "GLOBAL"
                    m["department_id"] = eff_dept
                    m["is_global"] = eff_dept == "GLOBAL"
                    if "doc_type" not in m:
                        m["doc_type"] = "minutes"
                    upd_ids.append(cid)
                    upd_metas.append(m)
            if upd_ids:
                self._collection.update(ids=upd_ids, metadatas=upd_metas)
                updated = len(upd_ids)
                logger.info("Backfilled legacy department metadata on %d ChromaDB chunks -> GLOBAL", updated)
        except Exception as exc:
            logger.debug("Legacy department metadata backfill skipped: %s", exc)
        return updated

    def _init_db(self) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.state_db_path)), exist_ok=True)
        with closing(sqlite3.connect(self.state_db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS indexed_documents (
                        filename TEXT PRIMARY KEY,
                        etag TEXT NOT NULL,
                        content_sha256 TEXT NOT NULL,
                        chunk_count INTEGER NOT NULL,
                        indexed_at TEXT NOT NULL,
                        nextcloud_url TEXT NOT NULL
                    )
                    """
                )

    def check_ollama_reachable(self) -> Tuple[bool, bool, str]:
        """Returns (ollama_ok, embed_model_present, detail)."""
        try:
            with httpx.Client(timeout=8.0) as client:
                resp = client.get(f"{self.ollama_base_url}/api/tags")
                resp.raise_for_status()
                models = [m.get("name", "") for m in resp.json().get("models", [])]
                has_model = any(
                    m == self.embed_model or m.startswith(f"{self.embed_model}:")
                    for m in models
                )
                return True, has_model, f"Ollama reachable; models={len(models)}"
        except Exception as exc:
            return False, False, str(exc)

    def embed_text(self, text: str, timeout: float = 90.0) -> List[float]:
        """Generate vector embedding using local Ollama (/api/embeddings) with cold-start retry."""
        last_err: Optional[Exception] = None
        for attempt in range(3):
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.post(
                        f"{self.ollama_base_url}/api/embeddings",
                        json={"model": self.embed_model, "prompt": text},
                    )
                    if resp.status_code == 200:
                        data = resp.json()
                        emb = data.get("embedding")
                        if emb:
                            return emb
                    # Fallback to newer /api/embed endpoint if needed
                    resp2 = client.post(
                        f"{self.ollama_base_url}/api/embed",
                        json={"model": self.embed_model, "input": text},
                    )
                    resp2.raise_for_status()
                    data2 = resp2.json()
                    embeddings = data2.get("embeddings") or []
                    if not embeddings:
                        raise RuntimeError(f"Ollama returned empty embedding for model {self.embed_model}")
                    return embeddings[0]
            except (httpx.TimeoutException, httpx.ConnectError, httpx.HTTPStatusError, RuntimeError) as exc:
                last_err = exc
                if attempt < 2:
                    time.sleep(2.0 * (attempt + 1))
                    continue
                raise
        raise RuntimeError(f"Failed to embed text with {self.embed_model}: {last_err}")

    def total_indexed_chunks(self) -> int:
        return int(self._collection.count())

    def total_indexed_documents(self) -> int:
        with closing(sqlite3.connect(self.state_db_path)) as conn:
            row = conn.execute("SELECT COUNT(*) FROM indexed_documents").fetchone()
            return int(row[0]) if row else 0

    def index_nextcloud_documents(self, sync_client: NextcloudWebDAVSync) -> Dict[str, Any]:
        """
        Incrementally pulls documents from Nextcloud WebDAV and indexes only new/changed files
        into persistent ChromaDB.
        """
        stats: Dict[str, Any] = {
            "remote_documents_found": 0,
            "indexed": 0,
            "skipped": 0,
            "chunks_added": 0,
            "indexed_files": [],
            "errors": [],
            "total_indexed_documents": 0,
            "total_indexed_chunks": 0,
        }

        try:
            remote_docs = sync_client.list_remote_documents()
        except Exception as exc:
            stats["errors"].append(str(exc))
            stats["total_indexed_documents"] = self.total_indexed_documents()
            stats["total_indexed_chunks"] = self.total_indexed_chunks()
            return stats

        stats["remote_documents_found"] = len(remote_docs)

        with closing(sqlite3.connect(self.state_db_path)) as conn:
            existing_rows = {
                row[0]: {"etag": row[1], "sha256": row[2], "chunks": row[3]}
                for row in conn.execute(
                    "SELECT filename, etag, content_sha256, chunk_count FROM indexed_documents"
                ).fetchall()
            }

        for doc_info in remote_docs:
            filename = doc_info["filename"]
            etag = doc_info["etag"]
            web_url = doc_info["web_url"]
            prev = existing_rows.get(filename)

            # Fast incremental skip when WebDAV ETag is unchanged and chunks exist
            if prev and etag and prev["etag"] == etag and prev["chunks"] > 0:
                stats["skipped"] += 1
                continue

            try:
                raw_bytes = sync_client.download_remote_file(doc_info["download_url"])
                content_sha = hashlib.sha256(raw_bytes).hexdigest()
                if prev and prev["sha256"] == content_sha and prev["chunks"] > 0:
                    # Update ETag metadata without re-embedding
                    with closing(sqlite3.connect(self.state_db_path)) as conn:
                        with conn:
                            conn.execute(
                                "UPDATE indexed_documents SET etag=?, nextcloud_url=? WHERE filename=?",
                                (etag, web_url, filename),
                            )
                    stats["skipped"] += 1
                    continue

                extracted_text = extract_text_from_bytes(filename, raw_bytes)
                chunks = chunk_text(extracted_text, self.chunk_size, self.chunk_overlap)
                if not chunks:
                    logger.warning("No extractable text found in Nextcloud document: %s", filename)
                    stats["skipped"] += 1
                    continue

                # Compute ALL embeddings in memory BEFORE mutating ChromaDB so a mid-loop
                # Ollama failure never wipes existing chunks while SQLite retains the old ETag.
                ids: List[str] = []
                embeddings: List[List[float]] = []
                metadatas: List[Dict[str, Any]] = []
                documents: List[str] = []

                source_path = str(doc_info.get("source_path") or f"/Minit_Mesyuarat/{filename}")
                dept_id, is_global = self.classify_folder_department(source_path)

                for idx, chunk in enumerate(chunks):
                    emb = self.embed_text(chunk)
                    ids.append(f"{filename}::chunk_{idx:04d}")
                    embeddings.append(emb)
                    documents.append(chunk)
                    metadatas.append(
                        {
                            "source_file": filename,
                            "filename": filename,
                            "source_path": source_path,
                            "department_id": dept_id,
                            "is_global": bool(is_global),
                            "doc_type": "minutes",
                            "uploaded_by": "nextcloud_sync",
                            "nextcloud_url": web_url,
                            "chunk_index": idx,
                            "total_chunks": len(chunks),
                        }
                    )

                # Replace stale chunks only after all new embeddings succeeded
                self._collection.delete(where={"source_file": filename})
                self._collection.upsert(
                    ids=ids,
                    embeddings=embeddings,
                    documents=documents,
                    metadatas=metadatas,
                )

                now_iso = datetime.now(timezone.utc).isoformat()
                with closing(sqlite3.connect(self.state_db_path)) as conn:
                    with conn:
                        conn.execute(
                            """
                            INSERT INTO indexed_documents (filename, etag, content_sha256, chunk_count, indexed_at, nextcloud_url)
                            VALUES (?, ?, ?, ?, ?, ?)
                            ON CONFLICT(filename) DO UPDATE SET
                                etag=excluded.etag,
                                content_sha256=excluded.content_sha256,
                                chunk_count=excluded.chunk_count,
                                indexed_at=excluded.indexed_at,
                                nextcloud_url=excluded.nextcloud_url
                            """,
                            (filename, etag, content_sha, len(chunks), now_iso, web_url),
                        )

                stats["indexed"] += 1
                stats["chunks_added"] += len(chunks)
                stats["indexed_files"].append(filename)
                logger.info("Indexed Nextcloud document: %s (%d chunks)", filename, len(chunks))
            except Exception as exc:
                err_msg = f"Failed indexing {filename}: {exc}"
                logger.exception(err_msg)
                stats["errors"].append(err_msg)

        stats["total_indexed_documents"] = self.total_indexed_documents()
        stats["total_indexed_chunks"] = self.total_indexed_chunks()
        return stats

    @staticmethod
    def classify_folder_department(source_path: str) -> tuple[str, bool]:
        """
        Map a Nextcloud folder path to (department_id, is_global):
          - /Global/... -> ("GLOBAL", True)
          - /Jabatan/<DEPT_CODE>/... or /Arkib_Jabatan/<DEPT_CODE>/... -> ("<DEPT_CODE>", False)
          - Any path segment matching a canonical department code (BA_SA, QA, PM, DEV) -> (CODE, False)
          - /Minit_Mesyuarat/... (default) -> ("GLOBAL", True)
        """
        norm = "/" + str(source_path or "").replace("\\", "/").strip("/")
        parts = [p for p in norm.split("/") if p]
        if len(parts) >= 1 and parts[0].lower() == "global":
            return "GLOBAL", True
        if len(parts) >= 2 and parts[0].lower() in ("jabatan", "arkib_jabatan", "departments"):
            dept_code = re.sub(r"[^A-Za-z0-9_\-]+", "_", parts[1].strip()).upper()
            if dept_code and dept_code != "GLOBAL":
                return dept_code, False
        # Inspect directory segments (excluding filename) for canonical department codes
        for seg in parts[:-1]:
            code = seg.strip().upper()
            if code in VALID_DEPARTMENT_SET and code != "GLOBAL":
                return code, False
        return "GLOBAL", True

    @staticmethod
    def build_department_where_filter(
        user_role: Optional[str] = None,
        user_dept_code: Optional[str] = None,
        department_filter: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        Build ChromaDB `where` filter for strict RBAC isolation:
          - admin (or None in legacy unauthenticated mode):
              * None if no department_filter (searches all departments + GLOBAL)
              * {"department_id": {"$eq": dept_filter}} if department_filter is provided
          - hod / staff:
              * If department_filter == "GLOBAL" -> {"is_global": {"$eq": True}}
              * If department_filter == user_dept -> {"department_id": {"$eq": user_dept}}
              * Default (no filter): {"$or": [{"department_id": {"$eq": dept}}, {"is_global": {"$eq": True}}]}
              * No user dept: {"is_global": {"$eq": True}}
        """
        filt = str(department_filter or "").strip().upper()
        if filt in ("ALL", "NONE"):
            filt = ""

        if user_role is None:
            if filt == "GLOBAL":
                return {"is_global": {"$eq": True}}
            if filt:
                return {"department_id": {"$eq": filt}}
            return None

        role = str(user_role).strip().lower()
        if role == "admin":
            if filt == "GLOBAL":
                return {"is_global": {"$eq": True}}
            if filt:
                return {"department_id": {"$eq": filt}}
            return None

        dept = str(user_dept_code or "").strip().upper()
        if dept == "GLOBAL":
            dept = ""

        if filt == "GLOBAL":
            return {"is_global": {"$eq": True}}
        if filt and dept and filt == dept:
            return {"department_id": {"$eq": dept}}

        if dept:
            return {
                "$or": [
                    {"department_id": {"$eq": dept}},
                    {"is_global": {"$eq": True}},
                ]
            }
        return {"is_global": {"$eq": True}}

    def index_text_document(
        self,
        filename: str,
        text: str,
        department_id: Optional[str] = None,
        is_global: Optional[bool] = None,
        source_path: str = "",
        nextcloud_url: str = "",
        doc_type: str = "reference",
        uploaded_by: str = "",
    ) -> int:
        """Index raw text chunks directly with standardized department metadata."""
        chunks = chunk_text(text, self.chunk_size, self.chunk_overlap)
        if not chunks:
            return 0
        if not source_path:
            if is_global is False and department_id:
                source_path = f"/Jabatan/{department_id.upper()}/{filename}"
            else:
                source_path = f"/Global/{filename}"
        if department_id is None or is_global is None:
            inferred_dept, inferred_global = self.classify_folder_department(source_path)
            dept_val = (department_id or inferred_dept).strip().upper()
            global_val = inferred_global if is_global is None else bool(is_global)
        else:
            dept_val = str(department_id).strip().upper() or "GLOBAL"
            global_val = bool(is_global)

        clean_doc_type = str(doc_type or "reference").strip().lower() or "reference"
        clean_uploaded_by = str(uploaded_by or "").strip().lower()

        ids: List[str] = []
        embeddings: List[List[float]] = []
        metadatas: List[Dict[str, Any]] = []
        documents: List[str] = []
        for idx, chunk in enumerate(chunks):
            emb = self.embed_text(chunk)
            ids.append(f"{dept_val}::{filename}::chunk_{idx:04d}")
            embeddings.append(emb)
            documents.append(chunk)
            metadatas.append(
                {
                    "source_file": filename,
                    "filename": filename,
                    "source_path": source_path,
                    "department_id": dept_val,
                    "is_global": global_val,
                    "doc_type": clean_doc_type,
                    "uploaded_by": clean_uploaded_by,
                    "nextcloud_url": nextcloud_url,
                    "chunk_index": idx,
                    "total_chunks": len(chunks),
                }
            )
        self._collection.delete(where={"source_file": filename})
        self._collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )
        return len(chunks)

    def delete_document(self, filename: str) -> None:
        """Remove all chunks belonging to filename from the archive collection (never touches style memory)."""
        clean = os.path.basename(str(filename or "").strip())
        if clean:
            self._collection.delete(where={"source_file": clean})

    def search_documents(
        self,
        query: str,
        top_k: int = 5,
        user_role: Optional[str] = None,
        user_dept_code: Optional[str] = None,
        department_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """Embed user query via Ollama and query ChromaDB for top_k grounded excerpts with strict RBAC filtering."""
        total = self.total_indexed_chunks()
        if total == 0 or not query.strip():
            return []

        where_filter = self.build_department_where_filter(
            user_role=user_role,
            user_dept_code=user_dept_code,
            department_filter=department_filter,
        )
        n_results = max(1, min(int(top_k), total))
        query_emb = self.embed_text(query.strip())
        query_kwargs: Dict[str, Any] = {
            "query_embeddings": [query_emb],
            "n_results": n_results,
            "include": ["documents", "metadatas", "distances"],
        }
        if where_filter is not None:
            query_kwargs["where"] = where_filter
        res = self._collection.query(**query_kwargs)

        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        results: List[Dict[str, Any]] = []
        for doc_txt, meta, dist in zip(docs, metas, dists):
            # Chroma cosine distance is in [0, 2]; similarity = 1 - distance
            score = round(max(0.0, 1.0 - float(dist)), 4)
            m = meta or {}
            fname = m.get("filename") or m.get("source_file") or "unknown"
            dept = str(m.get("department_id") or "GLOBAL").strip().upper()
            src_path = m.get("source_path") or f"/Minit_Mesyuarat/{fname}"
            results.append(
                {
                    "source_file": fname,
                    "filename": fname,
                    "department_id": dept,
                    "is_global": bool(m.get("is_global", dept == "GLOBAL")),
                    "doc_type": str(m.get("doc_type") or "minutes"),
                    "uploaded_by": str(m.get("uploaded_by") or ""),
                    "source_path": src_path,
                    "nextcloud_url": m.get("nextcloud_url", ""),
                    "chunk_index": int(m.get("chunk_index", 0)),
                    "score": score,
                    "excerpt": doc_txt,
                    "snippet": trim_snippet_word_boundary(doc_txt, max_chars=360),
                }
            )
        return results

    @staticmethod
    def _normalize_doc_stem(filename: str) -> str:
        base = os.path.basename((filename or "").strip()).lower()
        stem = os.path.splitext(base)[0]
        for prefix in ("minit_mesyuarat_", "transkrip_", "minutes_", "transcript_"):
            if stem.startswith(prefix):
                stem = stem[len(prefix):]
        return stem.strip(" _-")

    def search_references(
        self,
        query: str,
        exclude_filename: str = "",
        top_k: int = 3,
        user_role: Optional[str] = None,
        user_dept_code: Optional[str] = None,
        department_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Lightweight semantic search for past meeting minutes references in `nextcloud_minit_mesyuarat`.
        Filters out chunks belonging to `exclude_filename` and enforces caller's department/Global scope.
        """
        clean_query = (query or "").strip()
        total = self.total_indexed_chunks()
        if total == 0 or not clean_query:
            return []

        where_filter = self.build_department_where_filter(
            user_role=user_role,
            user_dept_code=user_dept_code,
            department_filter=department_filter,
        )
        limit = max(1, min(int(top_k), 10))
        fetch_n = max(1, min(total, max(limit * 6, limit + 12)))
        query_emb = self.embed_text(clean_query[:600], timeout=45.0)
        query_kwargs: Dict[str, Any] = {
            "query_embeddings": [query_emb],
            "n_results": fetch_n,
            "include": ["documents", "metadatas", "distances"],
        }
        if where_filter is not None:
            query_kwargs["where"] = where_filter
        res = self._collection.query(**query_kwargs)

        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        excl_base = os.path.basename((exclude_filename or "").strip()).lower()
        excl_stem = self._normalize_doc_stem(exclude_filename)

        results: List[Dict[str, Any]] = []
        seen_files = set()

        for doc_txt, meta, dist in zip(docs, metas, dists):
            source_file = str((meta or {}).get("source_file") or "unknown").strip()
            src_base = os.path.basename(source_file).lower()
            src_stem = self._normalize_doc_stem(source_file)

            if excl_base:
                if src_base == excl_base:
                    continue
                if excl_stem and len(excl_stem) >= 4 and src_stem == excl_stem:
                    continue

            if src_base in seen_files:
                continue
            seen_files.add(src_base)

            score = round(max(0.0, min(1.0, 1.0 - float(dist))), 4)
            snippet_clean = " ".join((doc_txt or "").split()).strip()
            if len(snippet_clean) > 340:
                snippet_clean = snippet_clean[:337].rstrip() + "..."

            results.append(
                {
                    "filename": source_file,
                    "score": score,
                    "snippet": snippet_clean,
                    "pdf_url": str((meta or {}).get("nextcloud_url") or "").strip(),
                }
            )
            if len(results) >= limit:
                break

        return results

    # ------------------------------------------------------------------
    # RSL Style Memory (Isolated ChromaDB Collection: minutes_style_fewshot)
    # ------------------------------------------------------------------

    _PII_PATTERNS = [
        re.compile(r"\b\d{6}-\d{2}-\d{4}\b"),
        re.compile(r"\b(?:\+?60|0)1\d[-\s]?\d{3,4}[-\s]?\d{4}\b|\b0[3-9][-\s]?\d{7,8}\b"),
        re.compile(r"\b\d{9,}\b"),
        re.compile(r"\b(?:RM|MYR|USD|SGD|EUR|GBP)\s?\d[\d,]*(?:\.\d{1,2})?\b", re.IGNORECASE),
        re.compile(r"https?://[^\s<>\"']+", re.IGNORECASE),
        re.compile(r"\bwww\.[^\s<>\"']+", re.IGNORECASE),
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        re.compile(r"[{}<>\[\]\x00-\x1f]"),
    ]

    @classmethod
    def contains_sensitive_pii_or_injection(cls, text: str) -> bool:
        s = text or ""
        return any(pat.search(s) for pat in cls._PII_PATTERNS)

    def learn_style_example(
        self,
        document_id: str,
        topic_summary: str,
        example_text: str,
        section: str = "sec2",
    ) -> Dict[str, Any]:
        """Store a PII-free, clean minutes style example in the isolated `minutes_style_fewshot` collection."""
        clean_topic = " ".join((topic_summary or "").split()).strip()[:300]
        clean_example = " ".join((example_text or "").split()).strip()[:1000]
        if len(clean_topic) < 10 or len(clean_example) < 20:
            return {"stored": False, "reason": "too_short"}
        if self.contains_sensitive_pii_or_injection(clean_topic) or self.contains_sensitive_pii_or_injection(clean_example):
            return {"stored": False, "reason": "pii_filtered"}

        emb = self.embed_text(clean_topic)
        doc_hash = hashlib.sha256(f"{section}|{clean_topic.lower()}|{clean_example.lower()}".encode("utf-8")).hexdigest()[:24]
        item_id = f"style::{section}::{doc_hash}"
        now_iso = datetime.now(timezone.utc).isoformat()
        self._style_collection.upsert(
            ids=[item_id],
            embeddings=[emb],
            documents=[clean_example],
            metadatas=[
                {
                    "document_id": (document_id or "unknown")[:128],
                    "topic_summary": clean_topic,
                    "section": section,
                    "created_at": now_iso,
                }
            ],
        )
        return {"stored": True, "id": item_id, "total_style_examples": int(self._style_collection.count())}

    def retrieve_style_examples(
        self,
        query: str,
        top_k: int = 2,
        max_chars: int = 1200,
        min_score: float = 0.55,
    ) -> List[Dict[str, Any]]:
        """Retrieve 1-2 closest style examples from `minutes_style_fewshot`, capped at max_chars."""
        total = int(self._style_collection.count())
        if total == 0 or not (query or "").strip():
            return []
        n_results = max(1, min(int(top_k), total, 3))
        query_emb = self.embed_text(query.strip()[:500])
        res = self._style_collection.query(
            query_embeddings=[query_emb],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )
        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        results: List[Dict[str, Any]] = []
        used_chars = 0
        for doc_txt, meta, dist in zip(docs, metas, dists):
            score = round(max(0.0, 1.0 - float(dist)), 4)
            if score < min_score:
                continue
            if used_chars + len(doc_txt) > max_chars:
                continue
            used_chars += len(doc_txt)
            results.append(
                {
                    "document_id": (meta or {}).get("document_id", "unknown"),
                    "topic_summary": (meta or {}).get("topic_summary", ""),
                    "section": (meta or {}).get("section", "sec2"),
                    "score": score,
                    "example_text": doc_txt,
                }
            )
        return results
