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
from contextlib import closing
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import chromadb
import docx
import httpx
from pypdf import PdfReader

from webdav_sync import NextcloudWebDAVSync

logger = logging.getLogger("nextcloud-rag.engine")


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

    if ext == ".txt":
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

    def embed_text(self, text: str) -> List[float]:
        """Generate vector embedding using local Ollama (/api/embeddings)."""
        with httpx.Client(timeout=60.0) as client:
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

                for idx, chunk in enumerate(chunks):
                    emb = self.embed_text(chunk)
                    ids.append(f"{filename}::chunk_{idx:04d}")
                    embeddings.append(emb)
                    documents.append(chunk)
                    metadatas.append(
                        {
                            "source_file": filename,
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

    def search_documents(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """Embed user query via Ollama and query ChromaDB for top_k grounded excerpts."""
        total = self.total_indexed_chunks()
        if total == 0 or not query.strip():
            return []

        n_results = max(1, min(int(top_k), total))
        query_emb = self.embed_text(query.strip())
        res = self._collection.query(
            query_embeddings=[query_emb],
            n_results=n_results,
            include=["documents", "metadatas", "distances"],
        )

        docs = (res.get("documents") or [[]])[0]
        metas = (res.get("metadatas") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]

        results: List[Dict[str, Any]] = []
        for doc_txt, meta, dist in zip(docs, metas, dists):
            # Chroma cosine distance is in [0, 2]; similarity = 1 - distance
            score = round(max(0.0, 1.0 - float(dist)), 4)
            results.append(
                {
                    "source_file": (meta or {}).get("source_file", "unknown"),
                    "nextcloud_url": (meta or {}).get("nextcloud_url", ""),
                    "chunk_index": int((meta or {}).get("chunk_index", 0)),
                    "score": score,
                    "excerpt": doc_txt,
                }
            )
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
