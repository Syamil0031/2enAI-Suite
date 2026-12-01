"""
Zero-Touch PDF Watcher & Nextcloud WebDAV Client.

Reads PDFs (read-only) from WATCH_PDF_DIR, tracks uploaded SHA-256 hashes in local SQLite,
uploads new/modified PDFs to Nextcloud via WebDAV PUT, and lists/downloads documents
from Nextcloud via WebDAV PROPFIND + GET.
"""

from __future__ import annotations

import hashlib
import logging
import os
import sqlite3
import xml.etree.ElementTree as ET
from contextlib import closing
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, unquote, urlparse

import httpx

logger = logging.getLogger("nextcloud-rag.webdav")

SUPPORTED_DOC_EXTENSIONS = (".pdf", ".docx", ".txt")


def compute_sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class NextcloudWebDAVSync:
    def __init__(
        self,
        base_url: str,
        username: str,
        password: str,
        target_folder: str,
        watch_pdf_dir: str,
        state_db_path: str,
        verify_tls: bool = True,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        cleaned_folder = "/" + target_folder.strip("/") if target_folder.strip("/") else ""
        self.target_folder = cleaned_folder
        self.watch_pdf_dir = watch_pdf_dir
        self.state_db_path = state_db_path
        self.verify_tls = verify_tls
        self._init_db()

    @property
    def dav_root(self) -> str:
        return f"{self.base_url}/remote.php/dav/files/{quote(self.username)}"

    @property
    def target_dav_url(self) -> str:
        if not self.target_folder:
            return self.dav_root
        encoded_segments = "/".join(quote(seg) for seg in self.target_folder.strip("/").split("/"))
        return f"{self.dav_root}/{encoded_segments}"

    def build_web_url(self, filename: str) -> str:
        folder_q = quote(self.target_folder or "/")
        file_q = quote(filename)
        return f"{self.base_url}/apps/files/?dir={folder_q}&scrollto={file_q}"

    def build_file_dav_url(self, filename: str) -> str:
        return f"{self.target_dav_url}/{quote(filename)}"

    def _client(self, timeout: float = 30.0) -> httpx.Client:
        return httpx.Client(
            auth=(self.username, self.password),
            verify=self.verify_tls,
            timeout=timeout,
            follow_redirects=True,
        )

    def _init_db(self) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(self.state_db_path)), exist_ok=True)
        with closing(sqlite3.connect(self.state_db_path)) as conn:
            with conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS uploaded_files (
                        filename TEXT PRIMARY KEY,
                        sha256 TEXT NOT NULL,
                        size_bytes INTEGER NOT NULL,
                        uploaded_at TEXT NOT NULL,
                        remote_url TEXT NOT NULL
                    )
                    """
                )

    def ensure_remote_folder(self) -> Tuple[bool, str]:
        """Ensure every segment of NEXTCLOUD_TARGET_FOLDER exists via WebDAV MKCOL."""
        if not self.target_folder:
            return True, "root"
        segments = [seg for seg in self.target_folder.strip("/").split("/") if seg]
        curr_url = self.dav_root
        try:
            with self._client(timeout=20.0) as client:
                for seg in segments:
                    curr_url = f"{curr_url}/{quote(seg)}"
                    resp = client.request("MKCOL", curr_url)
                    # 201 Created = newly created; 405 Method Not Allowed = already exists
                    if resp.status_code not in (200, 201, 204, 405):
                        return False, f"MKCOL {curr_url} failed with HTTP {resp.status_code}: {resp.text[:200]}"
            return True, self.target_dav_url
        except Exception as exc:
            return False, f"MKCOL error: {exc}"

    def check_reachable(self) -> Tuple[bool, str]:
        """Verify Nextcloud WebDAV reachability via PROPFIND Depth: 0."""
        try:
            with self._client(timeout=10.0) as client:
                resp = client.request(
                    "PROPFIND",
                    self.target_dav_url,
                    headers={"Depth": "0"},
                )
                if resp.status_code in (200, 207):
                    return True, f"WebDAV reachable ({self.target_dav_url})"
                if resp.status_code == 404:
                    ok_mk, mk_detail = self.ensure_remote_folder()
                    return ok_mk, mk_detail
                return False, f"HTTP {resp.status_code}"
        except Exception as exc:
            return False, str(exc)

    def sync_pdf_folder_to_nextcloud(self) -> Dict[str, Any]:
        """
        Read-only scan of WATCH_PDF_DIR for .pdf files.
        Uploads new or modified PDFs to Nextcloud via WebDAV PUT without duplicating unchanged hashes.
        """
        stats: Dict[str, Any] = {
            "watch_dir": self.watch_pdf_dir,
            "target_folder": self.target_folder,
            "scanned": 0,
            "uploaded": 0,
            "skipped": 0,
            "uploaded_files": [],
            "errors": [],
        }

        if not os.path.isdir(self.watch_pdf_dir):
            stats["errors"].append(f"Watch directory does not exist: {self.watch_pdf_dir}")
            return stats

        ok_dir, dir_msg = self.ensure_remote_folder()
        if not ok_dir:
            stats["errors"].append(dir_msg)
            return stats

        with closing(sqlite3.connect(self.state_db_path)) as conn:
            existing_map = {
                row[0]: row[1]
                for row in conn.execute("SELECT filename, sha256 FROM uploaded_files").fetchall()
            }

        pdf_entries = sorted(
            fn for fn in os.listdir(self.watch_pdf_dir)
            if fn.lower().endswith(".pdf") and os.path.isfile(os.path.join(self.watch_pdf_dir, fn))
        )
        stats["scanned"] = len(pdf_entries)

        if not pdf_entries:
            return stats

        with self._client(timeout=60.0) as client:
            for filename in pdf_entries:
                local_path = os.path.join(self.watch_pdf_dir, filename)
                try:
                    file_hash = compute_sha256_file(local_path)
                    if existing_map.get(filename) == file_hash:
                        stats["skipped"] += 1
                        continue

                    with open(local_path, "rb") as f:
                        payload = f.read()

                    remote_url = self.build_file_dav_url(filename)
                    resp = client.put(
                        remote_url,
                        content=payload,
                        headers={"Content-Type": "application/pdf"},
                    )
                    if resp.status_code not in (200, 201, 204):
                        err_msg = f"PUT {filename} failed: HTTP {resp.status_code} {resp.text[:200]}"
                        logger.error(err_msg)
                        stats["errors"].append(err_msg)
                        continue

                    now_iso = datetime.now(timezone.utc).isoformat()
                    with closing(sqlite3.connect(self.state_db_path)) as conn:
                        with conn:
                            conn.execute(
                                """
                                INSERT INTO uploaded_files (filename, sha256, size_bytes, uploaded_at, remote_url)
                                VALUES (?, ?, ?, ?, ?)
                                ON CONFLICT(filename) DO UPDATE SET
                                    sha256=excluded.sha256,
                                    size_bytes=excluded.size_bytes,
                                    uploaded_at=excluded.uploaded_at,
                                    remote_url=excluded.remote_url
                                """,
                                (filename, file_hash, len(payload), now_iso, remote_url),
                            )
                    stats["uploaded"] += 1
                    stats["uploaded_files"].append(filename)
                    logger.info("Uploaded PDF to Nextcloud: %s (%d bytes)", filename, len(payload))
                except Exception as exc:
                    err_msg = f"Failed syncing {filename}: {exc}"
                    logger.exception(err_msg)
                    stats["errors"].append(err_msg)

        return stats

    def list_remote_documents(self) -> List[Dict[str, Any]]:
        """
        Lists .pdf, .docx, and .txt files in Nextcloud NEXTCLOUD_TARGET_FOLDER via WebDAV PROPFIND.
        """
        propfind_body = (
            '<?xml version="1.0" encoding="utf-8"?>'
            '<d:propfind xmlns:d="DAV:">'
            "<d:prop>"
            "<d:getetag/>"
            "<d:getcontentlength/>"
            "<d:getlastmodified/>"
            "<d:resourcetype/>"
            "</d:prop>"
            "</d:propfind>"
        )
        with self._client(timeout=30.0) as client:
            resp = client.request(
                "PROPFIND",
                self.target_dav_url.rstrip("/") + "/",
                content=propfind_body.encode("utf-8"),
                headers={
                    "Depth": "1",
                    "Content-Type": "application/xml; charset=utf-8",
                },
            )
            if resp.status_code not in (200, 207):
                raise RuntimeError(f"WebDAV PROPFIND failed: HTTP {resp.status_code} {resp.text[:300]}")

        root = ET.fromstring(resp.text)
        ns = {"d": "DAV:"}
        target_path_norm = urlparse(self.target_dav_url).path.rstrip("/")

        documents: List[Dict[str, Any]] = []
        for response_el in root.findall("d:response", ns):
            href_el = response_el.find("d:href", ns)
            if href_el is None or not href_el.text:
                continue
            href_raw = href_el.text.strip()
            href_path = urlparse(href_raw).path.rstrip("/")
            # Skip the directory entry itself
            if href_path == target_path_norm:
                continue

            prop_el = response_el.find(".//d:prop", ns)
            if prop_el is None:
                continue
            # Skip subdirectories (collections)
            res_type = prop_el.find("d:resourcetype", ns)
            if res_type is not None and res_type.find("d:collection", ns) is not None:
                continue

            filename = unquote(href_path.rsplit("/", 1)[-1])
            if not filename.lower().endswith(SUPPORTED_DOC_EXTENSIONS):
                continue

            etag_el = prop_el.find("d:getetag", ns)
            size_el = prop_el.find("d:getcontentlength", ns)
            mod_el = prop_el.find("d:getlastmodified", ns)

            etag = (etag_el.text or "").strip().strip('"') if etag_el is not None else ""
            size_bytes = int(size_el.text) if (size_el is not None and size_el.text and size_el.text.isdigit()) else 0
            last_modified = (mod_el.text or "").strip() if mod_el is not None else ""

            documents.append(
                {
                    "filename": filename,
                    "etag": etag,
                    "size_bytes": size_bytes,
                    "last_modified": last_modified,
                    "download_url": self.build_file_dav_url(filename),
                    "web_url": self.build_web_url(filename),
                }
            )

        documents.sort(key=lambda d: d["filename"])
        return documents

    def download_remote_file(self, download_url: str) -> bytes:
        with self._client(timeout=60.0) as client:
            resp = client.get(download_url)
            resp.raise_for_status()
            return resp.content
