"""SQLite (WAL mode) storage layer for the RSI Text Normalization Microservice."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

DEFAULT_DB_PATH = str(Path(__file__).resolve().parent / "rsi.db")
DEFAULT_SEED_PATH = str(Path(__file__).resolve().parent / "seed_rules.json")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_db_path() -> str:
    return os.environ.get("RSI_DB_PATH", DEFAULT_DB_PATH)


def get_promotion_threshold() -> int:
    try:
        val = int(os.environ.get("RSI_PROMOTION_THRESHOLD", "3"))
        return max(1, val)
    except ValueError:
        return 3


class RSIDatabase:
    """Thread-safe SQLite WAL-mode database for normalization rules, contexts, golden set, and logs."""

    def __init__(self, db_path: str | None = None, seed_path: str | None = None) -> None:
        self.db_path = db_path or get_db_path()
        self.seed_path = seed_path or DEFAULT_SEED_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA busy_timeout=5000;")
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS rules (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_text TEXT NOT NULL,
                    target_text TEXT NOT NULL,
                    profile TEXT NOT NULL DEFAULT 'global_malay_dialects',
                    category TEXT NOT NULL DEFAULT 'dialect',
                    is_regex INTEGER NOT NULL DEFAULT 0,
                    case_sensitive INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'candidate'
                        CHECK(status IN ('verified', 'candidate', 'blocked')),
                    confidence REAL NOT NULL DEFAULT 0.5
                        CHECK(confidence >= 0.0 AND confidence <= 1.0),
                    evidence_count INTEGER NOT NULL DEFAULT 1,
                    hit_count INTEGER NOT NULL DEFAULT 0,
                    reject_count INTEGER NOT NULL DEFAULT 0,
                    source_type TEXT NOT NULL DEFAULT 'learned'
                        CHECK(source_type IN ('seed', 'learned', 'manual')),
                    requires_context INTEGER NOT NULL DEFAULT 0,
                    context_threshold REAL NOT NULL DEFAULT 0.62,
                    last_replay_status TEXT NOT NULL DEFAULT 'untested',
                    last_replay_conflicts TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(source_text, profile, is_regex, case_sensitive)
                );

                CREATE INDEX IF NOT EXISTS idx_rules_status_profile
                    ON rules(status, profile);

                CREATE TABLE IF NOT EXISTS rule_contexts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    rule_id INTEGER NOT NULL,
                    polarity TEXT NOT NULL CHECK(polarity IN ('positive', 'negative')),
                    example_text TEXT NOT NULL,
                    embedding_json TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (rule_id) REFERENCES rules(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_rule_contexts_rule_id
                    ON rule_contexts(rule_id);

                CREATE TABLE IF NOT EXISTS golden_set (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL UNIQUE,
                    profile TEXT NOT NULL DEFAULT 'global_malay_dialects',
                    source_app TEXT NOT NULL DEFAULT 'seed',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_golden_set_profile
                    ON golden_set(profile);

                CREATE TABLE IF NOT EXISTS learning_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dedup_hash TEXT NOT NULL UNIQUE,
                    document_id TEXT,
                    source_app TEXT NOT NULL DEFAULT 'api',
                    profile TEXT NOT NULL,
                    source_text TEXT NOT NULL,
                    target_text TEXT NOT NULL,
                    action TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_learning_logs_profile
                    ON learning_logs(profile);

                CREATE TABLE IF NOT EXISTS rsi_telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_type TEXT NOT NULL,
                    source_app TEXT NOT NULL DEFAULT 'ai-service',
                    document_id TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_rsi_telemetry_type_date
                    ON rsi_telemetry(event_type, created_at);
                """
            )

            # Idempotent migrations for existing Phase 1/2 databases
            existing_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(rules)").fetchall()
            }
            migrations = [
                ("requires_context", "INTEGER NOT NULL DEFAULT 0"),
                ("context_threshold", "REAL NOT NULL DEFAULT 0.62"),
                ("last_replay_status", "TEXT NOT NULL DEFAULT 'untested'"),
                ("last_replay_conflicts", "TEXT NOT NULL DEFAULT '[]'"),
            ]
            for col_name, col_def in migrations:
                if col_name not in existing_cols:
                    conn.execute(f"ALTER TABLE rules ADD COLUMN {col_name} {col_def}")

            # Idempotent migrations for golden_set (Phase 4: Auto-Growing Golden Set)
            golden_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(golden_set)").fetchall()
            }
            golden_migrations = [
                ("source_type", "TEXT NOT NULL DEFAULT 'seed'"),
                ("normalized_hash", "TEXT NOT NULL DEFAULT ''"),
            ]
            for col_name, col_def in golden_migrations:
                if col_name not in golden_cols:
                    conn.execute(f"ALTER TABLE golden_set ADD COLUMN {col_name} {col_def}")

            # Clean up erroneous "Oleh -> oleh" seed rule if present
            conn.execute(
                "DELETE FROM rules WHERE source_text = 'Oleh' AND target_text = 'oleh' AND source_type = 'seed'"
            )

        self.seed_if_empty()
        self.seed_golden_set_if_empty()

    def seed_if_empty(self) -> int:
        """Auto-seed curated starter rules (and lazy starter contexts) if the rules table is empty."""
        seed_file = Path(self.seed_path)
        if not seed_file.exists():
            return 0

        with self.connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0]
            if count > 0:
                return 0

            with seed_file.open("r", encoding="utf-8") as fh:
                seed_data = json.load(fh)

            now = _utc_now()
            inserted = 0
            for item in seed_data:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO rules (
                        source_text, target_text, profile, category, is_regex, case_sensitive,
                        status, confidence, evidence_count, hit_count, reject_count,
                        source_type, requires_context, context_threshold,
                        last_replay_status, last_replay_conflicts, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 'seed', ?, ?, 'untested', '[]', ?, ?)
                    """,
                    (
                        item["source_text"],
                        item["target_text"],
                        item.get("profile", "global_malay_dialects"),
                        item.get("category", "dialect"),
                        1 if item.get("is_regex", False) else 0,
                        1 if item.get("case_sensitive", False) else 0,
                        item.get("status", "verified"),
                        float(item.get("confidence", 0.95)),
                        int(item.get("evidence_count", 5)),
                        1 if item.get("requires_context", False) else 0,
                        float(item.get("context_threshold", 0.62)),
                        now,
                        now,
                    ),
                )
                rule_id = cur.lastrowid
                if rule_id and item.get("contexts"):
                    for ctx in item["contexts"]:
                        conn.execute(
                            """
                            INSERT INTO rule_contexts (rule_id, polarity, example_text, embedding_json, created_at)
                            VALUES (?, ?, ?, '', ?)
                            """,
                            (rule_id, ctx["polarity"], ctx["example_text"], now),
                        )
                inserted += 1
            return inserted

    def seed_golden_set_if_empty(self) -> int:
        """Idempotently seed starter golden_set sentences if table is empty."""
        from replay import STARTER_GOLDEN_SET

        with self.connect() as conn:
            count = conn.execute("SELECT COUNT(*) FROM golden_set").fetchone()[0]
            if count > 0:
                return 0
            now = _utc_now()
            for item in STARTER_GOLDEN_SET:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO golden_set (text, profile, source_app, notes, created_at)
                    VALUES (?, ?, 'seed', ?, ?)
                    """,
                    (item["text"], item["profile"], item.get("notes", ""), now),
                )
            return len(STARTER_GOLDEN_SET)

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["is_regex"] = bool(d["is_regex"])
        d["case_sensitive"] = bool(d["case_sensitive"])
        d["requires_context"] = bool(d.get("requires_context", 0))
        d["context_threshold"] = float(d.get("context_threshold", 0.62))
        d["last_replay_status"] = str(d.get("last_replay_status") or "untested")
        raw_conflicts = d.get("last_replay_conflicts") or "[]"
        try:
            d["last_replay_conflicts"] = json.loads(raw_conflicts) if isinstance(raw_conflicts, str) else raw_conflicts
        except ValueError:
            d["last_replay_conflicts"] = []
        return d

    def get_rules_by_status(
        self,
        status: str,
        profiles: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        target_profiles = list(dict.fromkeys(profiles or ["global_malay_dialects"]))
        placeholders = ",".join("?" for _ in target_profiles)
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM rules
                WHERE status = ? AND profile IN ({placeholders})
                ORDER BY
                    LENGTH(source_text) DESC,
                    confidence DESC,
                    id ASC
                """,
                (status, *target_profiles),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def list_rules(
        self,
        status: str | None = None,
        profile: str | None = None,
        search: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = ?")
            params.append(status)
        if profile:
            clauses.append("profile = ?")
            params.append(profile)
        if search:
            clauses.append("(LOWER(source_text) LIKE ? OR LOWER(target_text) LIKE ?)")
            like = f"%{search.strip().lower()}%"
            params.extend([like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.extend([limit, offset])
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT * FROM rules
                {where}
                ORDER BY
                    CASE status WHEN 'candidate' THEN 0 WHEN 'verified' THEN 1 ELSE 2 END,
                    id DESC
                LIMIT ? OFFSET ?
                """,
                params,
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def get_rule(self, rule_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    def create_rule(
        self,
        source_text: str,
        target_text: str,
        profile: str = "global_malay_dialects",
        category: str = "dialect",
        is_regex: bool = False,
        case_sensitive: bool = False,
        status: str = "verified",
        confidence: float = 0.95,
        source_type: str = "manual",
        requires_context: bool = False,
        context_threshold: float = 0.62,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO rules (
                    source_text, target_text, profile, category, is_regex, case_sensitive,
                    status, confidence, evidence_count, hit_count, reject_count,
                    source_type, requires_context, context_threshold,
                    last_replay_status, last_replay_conflicts, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, 0, 0, ?, ?, ?, 'untested', '[]', ?, ?)
                """,
                (
                    source_text,
                    target_text,
                    profile,
                    category,
                    1 if is_regex else 0,
                    1 if case_sensitive else 0,
                    status,
                    confidence,
                    source_type,
                    1 if requires_context else 0,
                    float(context_threshold),
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM rules WHERE id = ?", (cur.lastrowid,)).fetchone()
        return self._row_to_dict(row)

    def update_rule(self, rule_id: int, **fields: Any) -> dict[str, Any] | None:
        allowed = {
            "target_text",
            "status",
            "confidence",
            "profile",
            "category",
            "case_sensitive",
            "is_regex",
            "requires_context",
            "context_threshold",
            "last_replay_status",
            "last_replay_conflicts",
        }
        updates = {k: v for k, v in fields.items() if k in allowed and v is not None}
        if not updates:
            return self.get_rule(rule_id)

        for bool_col in ("case_sensitive", "is_regex", "requires_context"):
            if bool_col in updates:
                updates[bool_col] = 1 if updates[bool_col] else 0
        if "last_replay_conflicts" in updates and not isinstance(updates["last_replay_conflicts"], str):
            updates["last_replay_conflicts"] = json.dumps(updates["last_replay_conflicts"])
        updates["updated_at"] = _utc_now()

        set_clause = ", ".join(f"{k} = ?" for k in updates)
        params = list(updates.values()) + [rule_id]
        with self.connect() as conn:
            cur = conn.execute(f"UPDATE rules SET {set_clause} WHERE id = ?", params)
            if cur.rowcount == 0:
                return None
            row = conn.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()
        return self._row_to_dict(row) if row else None

    def delete_rule(self, rule_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM rules WHERE id = ?", (rule_id,))
            return cur.rowcount > 0

    def record_rule_hits(self, hit_counts: dict[int, int]) -> None:
        if not hit_counts:
            return
        now = _utc_now()
        with self.connect() as conn:
            conn.executemany(
                "UPDATE rules SET hit_count = hit_count + ?, updated_at = ? WHERE id = ?",
                [(count, now, rule_id) for rule_id, count in hit_counts.items()],
            )

    # ------------------------------------------------------------------
    # Rule Contexts (Phase 3)
    # ------------------------------------------------------------------

    def get_rule_contexts(self, rule_id: int) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM rule_contexts WHERE rule_id = ? ORDER BY id ASC",
                (rule_id,),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            raw = d.get("embedding_json") or ""
            try:
                d["embedding"] = json.loads(raw) if raw else None
            except ValueError:
                d["embedding"] = None
            out.append(d)
        return out

    def add_rule_context(
        self,
        rule_id: int,
        polarity: str,
        example_text: str,
        embedding: list[float] | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        emb_json = json.dumps(embedding) if embedding else ""
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO rule_contexts (rule_id, polarity, example_text, embedding_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (rule_id, polarity, example_text, emb_json, now),
            )
            row = conn.execute("SELECT * FROM rule_contexts WHERE id = ?", (cur.lastrowid,)).fetchone()
        d = dict(row)
        d["embedding"] = embedding
        return d

    def update_rule_context_embedding(self, context_id: int, embedding: list[float]) -> None:
        with self.connect() as conn:
            conn.execute(
                "UPDATE rule_contexts SET embedding_json = ? WHERE id = ?",
                (json.dumps(embedding), context_id),
            )

    # ------------------------------------------------------------------
    # Golden Set (Phase 3)
    # ------------------------------------------------------------------

    def list_golden_set(self, profile: str | None = None) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if profile:
                rows = conn.execute(
                    "SELECT * FROM golden_set WHERE profile = ? ORDER BY id DESC",
                    (profile,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM golden_set ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]

    def add_golden_sentence(
        self,
        text: str,
        profile: str = "global_malay_dialects",
        source_app: str = "ui",
        notes: str = "",
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO golden_set (text, profile, source_app, notes, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (text.strip(), profile, source_app, notes.strip(), now),
            )
            row = conn.execute("SELECT * FROM golden_set WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)

    def delete_golden_sentence(self, golden_id: int) -> bool:
        with self.connect() as conn:
            cur = conn.execute("DELETE FROM golden_set WHERE id = ?", (golden_id,))
            return cur.rowcount > 0

    def log_event(
        self,
        profile: str,
        source_text: str,
        target_text: str,
        action: str,
        source_app: str = "api",
        document_id: str | None = None,
    ) -> None:
        now = _utc_now()
        dedup_hash = hashlib.sha256(
            f"evt|{action}|{profile}|{source_text}|{target_text}|{now}".encode("utf-8")
        ).hexdigest()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO learning_logs
                    (dedup_hash, document_id, source_app, profile, source_text, target_text, action, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (dedup_hash, document_id, source_app, profile, source_text, target_text, action, now),
            )

    # ------------------------------------------------------------------
    # Feedback & Learning with Automatic Self-Replay Gate
    # ------------------------------------------------------------------

    def apply_feedback(
        self,
        rule_id: int,
        decision: str,
        force_verify: bool = False,
        override_replay: bool = False,
        source_app: str = "ui",
        promotion_threshold: int | None = None,
    ) -> dict[str, Any] | None:
        from replay import run_self_replay

        threshold = promotion_threshold if promotion_threshold is not None else get_promotion_threshold()
        rule = self.get_rule(rule_id)
        if rule is None:
            return None

        evidence_count = int(rule["evidence_count"])
        reject_count = int(rule["reject_count"])
        confidence = float(rule["confidence"])
        status = str(rule["status"])
        context_threshold = float(rule.get("context_threshold", 0.62))
        old_threshold = context_threshold
        threshold_tuned = False
        last_replay_status = rule["last_replay_status"]
        last_replay_conflicts = rule["last_replay_conflicts"]
        replay_blocked = False

        if decision == "accept":
            evidence_count += 1
            confidence = min(0.98, round(confidence + 0.12, 4))
            if rule.get("requires_context"):
                new_thr = max(0.55, round(context_threshold - 0.02, 4))
                if new_thr != context_threshold:
                    context_threshold = new_thr
                    threshold_tuned = True
            wants_promote = force_verify or (evidence_count >= threshold and reject_count == 0)
            if wants_promote and status != "verified":
                if override_replay:
                    status = "verified"
                    confidence = max(confidence, 0.95)
                else:
                    replay_res = run_self_replay(self, rule)
                    if replay_res["passed"]:
                        status = "verified"
                        confidence = max(confidence, 0.95)
                        last_replay_status = "passed"
                        last_replay_conflicts = []
                    else:
                        replay_blocked = True
                        last_replay_status = "failed"
                        last_replay_conflicts = replay_res["conflicts"]
                        self.log_event(
                            profile=rule["profile"],
                            source_text=rule["source_text"],
                            target_text=rule["target_text"],
                            action="replay_blocked",
                            source_app=source_app,
                        )
        elif decision == "reject":
            reject_count += 1
            confidence = max(0.0, round(confidence - 0.25, 4))
            if rule.get("requires_context"):
                new_thr = min(0.95, round(context_threshold + 0.05, 4))
                if new_thr != context_threshold:
                    context_threshold = new_thr
                    threshold_tuned = True
            if reject_count >= 2 or confidence < 0.60:
                status = "blocked"
        else:
            raise ValueError(f"Unsupported decision: {decision!r}")

        now = _utc_now()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE rules
                SET evidence_count = ?, reject_count = ?, confidence = ?, status = ?,
                    context_threshold = ?, last_replay_status = ?, last_replay_conflicts = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    evidence_count,
                    reject_count,
                    confidence,
                    status,
                    context_threshold,
                    last_replay_status,
                    json.dumps(last_replay_conflicts),
                    now,
                    rule_id,
                ),
            )
            if threshold_tuned:
                conn.execute(
                    """
                    INSERT INTO rsi_telemetry (event_type, source_app, document_id, payload_json, created_at)
                    VALUES ('threshold_tune', ?, NULL, ?, ?)
                    """,
                    (
                        source_app,
                        json.dumps(
                            {
                                "rule_id": rule_id,
                                "source_text": rule["source_text"],
                                "decision": decision,
                                "old_threshold": old_threshold,
                                "new_threshold": context_threshold,
                            }
                        ),
                        now,
                    ),
                )
            fb_hash = hashlib.sha256(
                f"fb|{rule_id}|{decision}|{now}|{evidence_count}|{reject_count}".encode("utf-8")
            ).hexdigest()
            conn.execute(
                """
                INSERT INTO learning_logs (dedup_hash, document_id, source_app, profile, source_text, target_text, action, created_at)
                VALUES (?, NULL, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fb_hash,
                    source_app,
                    rule["profile"],
                    rule["source_text"],
                    rule["target_text"],
                    decision,
                    now,
                ),
            )
            updated = conn.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()

        result = self._row_to_dict(updated)
        result["replay_blocked"] = replay_blocked
        result["conflicts"] = last_replay_conflicts if replay_blocked else []
        return result

    @staticmethod
    def compute_dedup_hash(
        profile: str,
        source_text: str,
        target_text: str,
        document_id: str | None = None,
    ) -> str:
        payload = f"{profile}|{source_text.lower()}|{target_text.lower()}|{document_id or ''}"
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def record_learning_observation(
        self,
        source_text: str,
        target_text: str,
        profile: str = "global_malay_dialects",
        source_app: str = "api",
        document_id: str | None = None,
        promotion_threshold: int | None = None,
        decay_step: float = 0.25,
        decay_floor: float = 0.60,
    ) -> dict[str, Any]:
        from replay import run_self_replay

        threshold = promotion_threshold if promotion_threshold is not None else get_promotion_threshold()
        dedup_hash = self.compute_dedup_hash(profile, source_text, target_text, document_id)
        now = _utc_now()

        with self.connect() as conn:
            existing_log = conn.execute(
                "SELECT id FROM learning_logs WHERE dedup_hash = ?",
                (dedup_hash,),
            ).fetchone()
            if existing_log is not None:
                return {
                    "action": "duplicate",
                    "source_text": source_text,
                    "target_text": target_text,
                    "rule": None,
                    "replay_blocked": False,
                    "conflicts": [],
                }

            # 1. Check reverse match against verified rule -> decay
            reverse_rule = conn.execute(
                """
                SELECT * FROM rules
                WHERE LOWER(source_text) = LOWER(?)
                  AND LOWER(target_text) = LOWER(?)
                  AND profile = ?
                  AND status = 'verified'
                  AND is_regex = 0
                LIMIT 1
                """,
                (target_text, source_text, profile),
            ).fetchone()

            if reverse_rule is not None:
                new_rejects = int(reverse_rule["reject_count"]) + 1
                new_conf = max(0.0, round(float(reverse_rule["confidence"]) - decay_step, 4))
                new_status = "blocked" if (new_conf < decay_floor or new_rejects >= 2) else "verified"
                conn.execute(
                    """
                    UPDATE rules
                    SET reject_count = ?, confidence = ?, status = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (new_rejects, new_conf, new_status, now, reverse_rule["id"]),
                )
                conn.execute(
                    """
                    INSERT INTO learning_logs (dedup_hash, document_id, source_app, profile, source_text, target_text, action, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, 'revert', ?)
                    """,
                    (dedup_hash, document_id, source_app, profile, source_text, target_text, now),
                )
                updated = conn.execute("SELECT * FROM rules WHERE id = ?", (reverse_rule["id"],)).fetchone()
                return {
                    "action": "revert",
                    "source_text": source_text,
                    "target_text": target_text,
                    "rule": self._row_to_dict(updated),
                    "replay_blocked": False,
                    "conflicts": [],
                }

            # 2. Upsert forward rule
            existing_rule = conn.execute(
                """
                SELECT * FROM rules
                WHERE LOWER(source_text) = LOWER(?)
                  AND profile = ?
                  AND is_regex = 0
                  AND case_sensitive = 0
                LIMIT 1
                """,
                (source_text, profile),
            ).fetchone()

            if existing_rule is None:
                cur = conn.execute(
                    """
                    INSERT INTO rules (
                        source_text, target_text, profile, category, is_regex, case_sensitive,
                        status, confidence, evidence_count, hit_count, reject_count,
                        source_type, requires_context, context_threshold,
                        last_replay_status, last_replay_conflicts, created_at, updated_at
                    ) VALUES (?, ?, ?, 'learned', 0, 0, 'candidate', 0.65, 1, 0, 0, 'learned', 0, 0.62, 'untested', '[]', ?, ?)
                    """,
                    (source_text, target_text, profile, now, now),
                )
                rule_id = cur.lastrowid
                new_evidence = 1
                new_conf = 0.65
                current_status = "candidate"
                reject_count = 0
            else:
                rule_id = existing_rule["id"]
                new_evidence = int(existing_rule["evidence_count"]) + 1
                new_conf = min(0.98, round(float(existing_rule["confidence"]) + 0.1, 4))
                current_status = str(existing_rule["status"])
                reject_count = int(existing_rule["reject_count"])
                next_target = target_text if current_status != "verified" else existing_rule["target_text"]
                conn.execute(
                    """
                    UPDATE rules
                    SET target_text = ?, evidence_count = ?, confidence = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (next_target, new_evidence, new_conf, now, rule_id),
                )

            rule_row = conn.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()
            rule_dict = self._row_to_dict(rule_row)

        # Outside the write lock, run Self-Replay if candidate reached promotion threshold
        action = "support"
        replay_blocked = False
        conflicts: list[dict[str, Any]] = []

        if current_status == "candidate" and new_evidence >= threshold and reject_count == 0:
            replay_res = run_self_replay(self, rule_dict)
            if replay_res["passed"]:
                action = "promote"
                rule_dict = self.update_rule(
                    rule_id,
                    status="verified",
                    confidence=max(new_conf, 0.95),
                    last_replay_status="passed",
                    last_replay_conflicts=[],
                )
            else:
                action = "replay_blocked"
                replay_blocked = True
                conflicts = replay_res["conflicts"]
                rule_dict = self.update_rule(
                    rule_id,
                    last_replay_status="failed",
                    last_replay_conflicts=conflicts,
                )

        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO learning_logs (dedup_hash, document_id, source_app, profile, source_text, target_text, action, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (dedup_hash, document_id, source_app, profile, source_text, target_text, action, now),
            )

        return {
            "action": action,
            "source_text": source_text,
            "target_text": target_text,
            "rule": rule_dict,
            "replay_blocked": replay_blocked,
            "conflicts": conflicts,
        }

    # ------------------------------------------------------------------
    # Phase 4: Auto-Growing Golden Set, Whisper Glossary, and Telemetry
    # ------------------------------------------------------------------

    @staticmethod
    def _normalize_sentence_hash(text: str) -> str:
        norm = " ".join((text or "").strip().lower().split())
        return hashlib.sha256(norm.encode("utf-8")).hexdigest()

    def add_auto_golden_sentences(
        self,
        segments: list[str],
        profile: str = "global_malay_dialects",
        source_app: str = "auto_learned",
        max_per_session: int = 5,
        max_per_day: int = 20,
    ) -> int:
        """
        Safely grow golden_set from clean, PII-free, conflict-free sentences
        extracted from user-verified VTT/text segments.
        """
        import re as _re
        from engine import is_safe_for_golden_set, normalize_text_with_context

        if not segments or max_per_session <= 0 or max_per_day <= 0:
            return 0

        today_prefix = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self.connect() as conn:
            today_count = conn.execute(
                "SELECT COUNT(*) FROM golden_set WHERE source_type = 'auto_learned' AND created_at LIKE ?",
                (f"{today_prefix}%",),
            ).fetchone()[0]
            remaining_daily = max(0, max_per_day - int(today_count))
            if remaining_daily == 0:
                return 0
            existing_rows = conn.execute("SELECT text, normalized_hash FROM golden_set").fetchall()

        existing_texts = {r["text"].strip() for r in existing_rows}
        existing_hashes = {
            r["normalized_hash"] or self._normalize_sentence_hash(r["text"])
            for r in existing_rows
        }

        verified_rules = self.get_rules_by_status("verified", profiles=[profile])
        session_cap = min(max_per_session, remaining_daily)
        candidates: list[tuple[str, str]] = []

        for seg in segments:
            if len(candidates) >= session_cap:
                break
            for raw_sent in _re.split(r"(?<=[.!?])\s+|\n+", str(seg or "")):
                if len(candidates) >= session_cap:
                    break
                sent = " ".join(raw_sent.strip().split())
                if not is_safe_for_golden_set(sent):
                    continue
                norm_hash = self._normalize_sentence_hash(sent)
                if sent in existing_texts or norm_hash in existing_hashes:
                    continue
                # Must be conflict-free against all verified rules
                mutated, _, _ = normalize_text_with_context(
                    sent,
                    verified_rules=verified_rules,
                    candidate_rules=[],
                    db=self,
                )
                if mutated != sent:
                    continue
                existing_texts.add(sent)
                existing_hashes.add(norm_hash)
                candidates.append((sent, norm_hash))

        if not candidates:
            return 0

        now = _utc_now()
        added = 0
        with self.connect() as conn:
            for sent, norm_hash in candidates:
                cur = conn.execute(
                    """
                    INSERT OR IGNORE INTO golden_set (text, profile, source_app, notes, source_type, normalized_hash, created_at)
                    VALUES (?, ?, ?, 'Auto-learned clean regression sentence', 'auto_learned', ?, ?)
                    """,
                    (sent, profile, source_app, norm_hash, now),
                )
                if cur.rowcount > 0:
                    added += 1
        return added

    def get_whisper_glossary(
        self,
        profile: str = "global_malay_dialects",
        max_terms: int = 28,
        max_chars: int = 400,
    ) -> dict[str, Any]:
        """Return prioritized, sanitized verified target terms for Whisper initial_prompt."""
        from engine import sanitize_whisper_term

        safe_max_terms = max(1, min(50, int(max_terms)))
        safe_max_chars = max(50, min(450, int(max_chars)))

        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT target_text FROM rules
                WHERE status = 'verified' AND is_regex = 0 AND profile = ?
                ORDER BY
                    CASE WHEN source_type IN ('learned', 'manual') THEN 0 ELSE 1 END,
                    hit_count DESC,
                    confidence DESC,
                    evidence_count DESC,
                    id ASC
                LIMIT ?
                """,
                (profile, safe_max_terms * 2),
            ).fetchall()

        terms: list[str] = []
        seen_lower: set[str] = set()
        used_chars = 0

        for row in rows:
            if len(terms) >= safe_max_terms:
                break
            clean = sanitize_whisper_term(row["target_text"])
            if not clean or len(clean) < 2:
                continue
            low = clean.lower()
            if low in seen_lower:
                continue
            sep_len = 2 if terms else 0
            if used_chars + sep_len + len(clean) > safe_max_chars:
                continue
            seen_lower.add(low)
            terms.append(clean)
            used_chars += sep_len + len(clean)

        fragment = ", ".join(terms)
        return {
            "profile": profile,
            "terms": terms,
            "prompt_fragment": fragment,
            "char_count": len(fragment),
        }

    def record_telemetry(
        self,
        event_type: str,
        metrics: dict[str, Any],
        source_app: str = "ai-service",
        document_id: str | None = None,
    ) -> dict[str, Any]:
        now = _utc_now()
        with self.connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO rsi_telemetry (event_type, source_app, document_id, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (event_type, source_app, document_id, json.dumps(metrics), now),
            )
            return {
                "id": cur.lastrowid,
                "event_type": event_type,
                "source_app": source_app,
                "document_id": document_id,
                "created_at": now,
            }

    def get_stats(self) -> dict[str, Any]:
        from context_embedder import is_ollama_embeddings_available

        with self.connect() as conn:
            status_rows = conn.execute(
                "SELECT status, COUNT(*) as cnt FROM rules GROUP BY status"
            ).fetchall()
            totals = conn.execute(
                "SELECT COALESCE(SUM(hit_count), 0) as hits, COALESCE(SUM(reject_count), 0) as rejects FROM rules"
            ).fetchone()
            log_count = conn.execute("SELECT COUNT(*) FROM learning_logs").fetchone()[0]
            golden_count = conn.execute("SELECT COUNT(*) FROM golden_set").fetchone()[0]
            auto_golden_count = conn.execute(
                "SELECT COUNT(*) FROM golden_set WHERE source_type = 'auto_learned'"
            ).fetchone()[0]
            replay_blocked_count = conn.execute(
                "SELECT COUNT(*) FROM rules WHERE last_replay_status = 'failed'"
            ).fetchone()[0]
            threshold_tuning_count = conn.execute(
                "SELECT COUNT(*) FROM rsi_telemetry WHERE event_type = 'threshold_tune'"
            ).fetchone()[0]
            grounding_rows = conn.execute(
                "SELECT payload_json FROM rsi_telemetry WHERE event_type = 'grounding_stats'"
            ).fetchall()
            edit_rate_rows = conn.execute(
                "SELECT payload_json FROM rsi_telemetry WHERE event_type = 'canvas_edit_rate' ORDER BY id ASC"
            ).fetchall()

        grounding_breakdown = {
            "rejected_numbers": 0,
            "rejected_past_work": 0,
            "rejected_ungrounded_quotes": 0,
            "rejected_deadlines": 0,
        }
        for r in grounding_rows:
            try:
                p = json.loads(r["payload_json"])
                for k in grounding_breakdown:
                    grounding_breakdown[k] += int(p.get(k, 0))
            except (ValueError, TypeError):
                continue
        grounding_blocked_total = sum(grounding_breakdown.values())

        edit_rates: list[float] = []
        for r in edit_rate_rows:
            try:
                p = json.loads(r["payload_json"])
                if "edit_rate_pct" in p and p["edit_rate_pct"] is not None:
                    edit_rates.append(float(p["edit_rate_pct"]))
            except (ValueError, TypeError):
                continue

        edit_rate_trend_pct: float | None = None
        if len(edit_rates) >= 2:
            window = min(5, len(edit_rates) // 2)
            early_avg = sum(edit_rates[:window]) / window
            recent_avg = sum(edit_rates[-window:]) / window
            if early_avg > 0:
                edit_rate_trend_pct = round(((recent_avg - early_avg) / early_avg) * 100.0, 1)
            else:
                edit_rate_trend_pct = 0.0

        by_status = {r["status"]: r["cnt"] for r in status_rows}
        return {
            "total_rules": sum(by_status.values()),
            "verified": by_status.get("verified", 0),
            "candidates": by_status.get("candidate", 0),
            "blocked": by_status.get("blocked", 0),
            "by_status": by_status,
            "total_hits": int(totals["hits"]),
            "total_rejects": int(totals["rejects"]),
            "learning_events": int(log_count),
            "golden_set_count": int(golden_count),
            "auto_golden_count": int(auto_golden_count),
            "replay_blocked_count": int(replay_blocked_count),
            "threshold_tuning_count": int(threshold_tuning_count),
            "grounding_blocked_total": int(grounding_blocked_total),
            "grounding_breakdown": grounding_breakdown,
            "edit_rate_trend_pct": edit_rate_trend_pct,
            "ollama_embeddings_available": is_ollama_embeddings_available(),
        }
