"""FastAPI microservice for RSI (Recursive Self-Improvement) Text Normalization (Phase 3)."""

from __future__ import annotations

import os
import sqlite3
import time
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field

from adapters import extract_segments, reconstruct
from context_embedder import get_embedding
from database import RSIDatabase, get_db_path, get_promotion_threshold
from engine import extract_corrections, normalize_text_with_context
from replay import run_self_replay

FormatType = Literal["plain", "vtt", "ocr_blocks"]
RuleStatusType = Literal["verified", "candidate", "blocked"]
FeedbackDecisionType = Literal["accept", "reject"]
ContextPolarityType = Literal["positive", "negative"]


# ---------------------------------------------------------------------------
# Strict Pydantic Schemas
# ---------------------------------------------------------------------------


class NormalizeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str | list[dict[str, Any]]
    format: FormatType = "plain"
    profiles: list[str] = Field(default_factory=lambda: ["global_malay_dialects"])
    return_applied: bool = True


class AppliedRuleInfo(BaseModel):
    rule_id: int
    source_text: str
    target_text: str
    count: int
    context_score: float | None = None


class SuggestionInfo(BaseModel):
    rule_id: int
    source_text: str
    target_text: str
    matched_text: str
    confidence: float
    context_score: float | None = None


class NormalizeResponse(BaseModel):
    normalized: str | list[dict[str, Any]]
    format: FormatType
    profiles: list[str]
    applied_rules: list[AppliedRuleInfo]
    suggestions: list[SuggestionInfo]
    latency_ms: float


class LearnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    original_text: str | list[dict[str, Any]]
    corrected_text: str | list[dict[str, Any]]
    format: FormatType = "plain"
    profile: str = Field(default="global_malay_dialects", min_length=1, max_length=64)
    source_app: str = Field(default="api", min_length=1, max_length=64)
    document_id: str | None = Field(default=None, max_length=128)


class LearnResponse(BaseModel):
    extracted_pairs: list[tuple[str, str]]
    promoted_rules: list[dict[str, Any]]
    decayed_rules: list[dict[str, Any]]
    replay_blocked: bool = False
    conflicts: list[dict[str, Any]] = Field(default_factory=list)
    skipped_duplicates: int
    auto_golden_added: int = 0
    latency_ms: float


class TelemetryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_type: Literal["grounding_stats", "canvas_edit_rate", "threshold_tune"]
    source_app: str = Field(default="ai-service", min_length=1, max_length=64)
    document_id: str | None = Field(default=None, max_length=128)
    metrics: dict[str, Any] = Field(default_factory=dict)


class WhisperGlossaryResponse(BaseModel):
    profile: str
    terms: list[str]
    prompt_fragment: str
    char_count: int


class FeedbackRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_id: int
    decision: FeedbackDecisionType
    force_verify: bool = False
    override_replay: bool = False
    source_app: str = Field(default="ui", min_length=1, max_length=64)


class RuleCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_text: str = Field(..., min_length=1, max_length=128)
    target_text: str = Field(..., min_length=1, max_length=128)
    profile: str = Field(default="global_malay_dialects", min_length=1, max_length=64)
    category: str = Field(default="dialect", min_length=1, max_length=64)
    is_regex: bool = False
    case_sensitive: bool = False
    status: RuleStatusType = "verified"
    confidence: float = Field(default=0.95, ge=0.0, le=1.0)
    requires_context: bool = False
    context_threshold: float = Field(default=0.62, ge=0.0, le=1.0)


class RuleUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_text: str | None = Field(default=None, min_length=1, max_length=128)
    profile: str | None = Field(default=None, min_length=1, max_length=64)
    category: str | None = Field(default=None, min_length=1, max_length=64)
    status: RuleStatusType | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    is_regex: bool | None = None
    case_sensitive: bool | None = None
    requires_context: bool | None = None
    context_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    override_replay: bool = False


class RuleResponse(BaseModel):
    id: int
    source_text: str
    target_text: str
    profile: str
    category: str
    is_regex: bool
    case_sensitive: bool
    status: RuleStatusType
    confidence: float
    evidence_count: int
    hit_count: int
    reject_count: int
    source_type: str
    requires_context: bool
    context_threshold: float
    last_replay_status: str
    last_replay_conflicts: list[dict[str, Any]]
    created_at: str
    updated_at: str
    replay_blocked: bool = False
    conflicts: list[dict[str, Any]] = Field(default_factory=list)


class GoldenSetCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(..., min_length=3, max_length=500)
    profile: str = Field(default="global_malay_dialects", min_length=1, max_length=64)
    notes: str = Field(default="", max_length=256)
    source_app: str = Field(default="ui", min_length=1, max_length=64)


class GoldenSetResponse(BaseModel):
    id: int
    text: str
    profile: str
    source_app: str
    notes: str
    created_at: str


class ContextCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    polarity: ContextPolarityType
    example_text: str = Field(..., min_length=3, max_length=500)


class ReplayResponse(BaseModel):
    passed: bool
    checked_count: int
    conflicts: list[dict[str, Any]]


# ---------------------------------------------------------------------------
# App Factory
# ---------------------------------------------------------------------------


def _parse_allowed_origins() -> list[str]:
    raw = os.environ.get("RSI_ALLOWED_ORIGINS", "*").strip()
    if raw == "*" or not raw:
        return ["*"]
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def create_app(db_path: str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db = RSIDatabase(db_path=db_path or get_db_path())
        yield

    app = FastAPI(
        title="RSI Text Normalization Microservice",
        description="Deterministic CPU-first RSI text normalization with Phase 3 context embeddings & Golden Set Self-Replay.",
        version="1.2.0",
        lifespan=lifespan,
    )

    origins = _parse_allowed_origins()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=(origins != ["*"]),
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def _get_db(request: Request) -> RSIDatabase:
        return request.app.state.db

    @app.get("/health")
    def health(request: Request) -> dict[str, Any]:
        db = _get_db(request)
        stats = db.get_stats()
        return {
            "status": "ok",
            "service": "rsi-service",
            "version": "1.2.0",
            "db_path": db.db_path,
            "verified_rules": stats["verified"],
            "candidate_rules": stats["candidates"],
            "golden_set_count": stats["golden_set_count"],
        }

    router = APIRouter(prefix="/api/v1/rsi", tags=["rsi"])

    @router.get("/stats")
    def stats(request: Request) -> dict[str, Any]:
        return _get_db(request).get_stats()

    @router.post("/normalize", response_model=NormalizeResponse)
    def normalize(payload: NormalizeRequest, request: Request) -> NormalizeResponse:
        t0 = time.perf_counter()
        db = _get_db(request)

        try:
            segments = extract_segments(payload.text, payload.format)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        verified_rules = db.get_rules_by_status("verified", profiles=payload.profiles)
        candidate_rules = db.get_rules_by_status("candidate", profiles=payload.profiles)

        normalized_segments: list[str] = []
        agg_applied: dict[int, dict[str, Any]] = {}
        agg_suggestions: dict[int, dict[str, Any]] = {}

        for seg in segments:
            norm_seg, applied, suggestions = normalize_text_with_context(
                seg,
                verified_rules=verified_rules,
                candidate_rules=candidate_rules,
                db=db,
            )
            normalized_segments.append(norm_seg)
            for item in applied:
                rid = item["rule_id"]
                if rid in agg_applied:
                    agg_applied[rid]["count"] += item["count"]
                else:
                    agg_applied[rid] = dict(item)
            for sug in suggestions:
                rid = sug["rule_id"]
                if rid not in agg_suggestions:
                    agg_suggestions[rid] = sug

        if agg_applied:
            db.record_rule_hits({rid: info["count"] for rid, info in agg_applied.items()})

        reconstructed = reconstruct(payload.text, normalized_segments, payload.format)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        applied_list = (
            [AppliedRuleInfo(**info) for info in agg_applied.values()]
            if payload.return_applied
            else []
        )

        return NormalizeResponse(
            normalized=reconstructed,
            format=payload.format,
            profiles=payload.profiles,
            applied_rules=applied_list,
            suggestions=[SuggestionInfo(**s) for s in agg_suggestions.values()],
            latency_ms=latency_ms,
        )

    @router.post("/learn", response_model=LearnResponse)
    def learn(payload: LearnRequest, request: Request) -> LearnResponse:
        t0 = time.perf_counter()
        db = _get_db(request)

        try:
            orig_segments = extract_segments(payload.original_text, payload.format)
            corr_segments = extract_segments(payload.corrected_text, payload.format)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        if len(orig_segments) != len(corr_segments):
            raise HTTPException(
                status_code=422,
                detail=(
                    f"Segment count mismatch for format={payload.format!r}: "
                    f"original has {len(orig_segments)}, corrected has {len(corr_segments)}."
                ),
            )

        extracted_pairs: list[tuple[str, str]] = []
        for orig_seg, corr_seg in zip(orig_segments, corr_segments):
            extracted_pairs.extend(extract_corrections(orig_seg, corr_seg))

        threshold = get_promotion_threshold()
        promoted_rules: list[dict[str, Any]] = []
        decayed_rules: list[dict[str, Any]] = []
        all_conflicts: list[dict[str, Any]] = []
        any_replay_blocked = False
        skipped_duplicates = 0

        for src, tgt in extracted_pairs:
            outcome = db.record_learning_observation(
                source_text=src,
                target_text=tgt,
                profile=payload.profile,
                source_app=payload.source_app,
                document_id=payload.document_id,
                promotion_threshold=threshold,
            )
            action = outcome["action"]
            if action == "duplicate":
                skipped_duplicates += 1
            elif action == "promote" and outcome["rule"]:
                promoted_rules.append(outcome["rule"])
            elif action == "revert" and outcome["rule"]:
                decayed_rules.append(outcome["rule"])
            elif action == "replay_blocked":
                any_replay_blocked = True
                all_conflicts.extend(outcome.get("conflicts", []))

        auto_golden_added = 0
        if os.environ.get("ENABLE_RSI_AUTO_GOLDEN", "true").strip().lower() not in ("0", "false", "no"):
            auto_golden_added = db.add_auto_golden_sentences(
                segments=corr_segments,
                profile=payload.profile,
                source_app="auto_learned",
            )

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
        return LearnResponse(
            extracted_pairs=extracted_pairs,
            promoted_rules=promoted_rules,
            decayed_rules=decayed_rules,
            replay_blocked=any_replay_blocked,
            conflicts=all_conflicts,
            skipped_duplicates=skipped_duplicates,
            auto_golden_added=auto_golden_added,
            latency_ms=latency_ms,
        )

    @router.post("/feedback", response_model=RuleResponse)
    def feedback(payload: FeedbackRequest, request: Request) -> dict[str, Any]:
        db = _get_db(request)
        updated = db.apply_feedback(
            rule_id=payload.rule_id,
            decision=payload.decision,
            force_verify=payload.force_verify,
            override_replay=payload.override_replay,
            source_app=payload.source_app,
            promotion_threshold=get_promotion_threshold(),
        )
        if updated is None:
            raise HTTPException(status_code=404, detail=f"Rule {payload.rule_id} not found.")
        return updated

    @router.get("/rules", response_model=list[RuleResponse])
    def list_rules(
        request: Request,
        status: RuleStatusType | None = Query(default=None),
        profile: str | None = Query(default=None),
        search: str | None = Query(default=None),
        limit: int = Query(default=200, ge=1, le=500),
        offset: int = Query(default=0, ge=0),
    ) -> list[dict[str, Any]]:
        return _get_db(request).list_rules(status=status, profile=profile, search=search, limit=limit, offset=offset)

    @router.post("/rules", response_model=RuleResponse, status_code=201)
    def create_rule(payload: RuleCreateRequest, request: Request) -> dict[str, Any]:
        db = _get_db(request)
        try:
            return db.create_rule(
                source_text=payload.source_text,
                target_text=payload.target_text,
                profile=payload.profile,
                category=payload.category,
                is_regex=payload.is_regex,
                case_sensitive=payload.case_sensitive,
                status=payload.status,
                confidence=payload.confidence,
                source_type="manual",
                requires_context=payload.requires_context,
                context_threshold=payload.context_threshold,
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(
                status_code=409,
                detail="A rule with the same source_text, profile, is_regex, and case_sensitive already exists.",
            ) from exc

    @router.patch("/rules/{rule_id}", response_model=RuleResponse)
    def update_rule(rule_id: int, payload: RuleUpdateRequest, request: Request) -> dict[str, Any]:
        db = _get_db(request)
        existing = db.get_rule(rule_id)
        if existing is None:
            raise HTTPException(status_code=404, detail=f"Rule {rule_id} not found.")

        fields = payload.model_dump(exclude_unset=True)
        override_replay = bool(fields.pop("override_replay", False))

        if fields.get("status") == "verified" and existing["status"] != "verified" and not override_replay:
            replay_res = run_self_replay(db, existing)
            if not replay_res["passed"]:
                updated = db.update_rule(
                    rule_id,
                    last_replay_status="failed",
                    last_replay_conflicts=replay_res["conflicts"],
                )
                updated["replay_blocked"] = True
                updated["conflicts"] = replay_res["conflicts"]
                return updated
            fields["last_replay_status"] = "passed"
            fields["last_replay_conflicts"] = []

        updated = db.update_rule(rule_id, **fields)
        return updated

    @router.delete("/rules/{rule_id}", status_code=204)
    def delete_rule(rule_id: int, request: Request) -> None:
        if not _get_db(request).delete_rule(rule_id):
            raise HTTPException(status_code=404, detail=f"Rule {rule_id} not found.")

    @router.post("/rules/{rule_id}/replay", response_model=ReplayResponse)
    def replay_rule(rule_id: int, request: Request) -> dict[str, Any]:
        db = _get_db(request)
        rule = db.get_rule(rule_id)
        if rule is None:
            raise HTTPException(status_code=404, detail=f"Rule {rule_id} not found.")
        res = run_self_replay(db, rule)
        db.update_rule(
            rule_id,
            last_replay_status="passed" if res["passed"] else "failed",
            last_replay_conflicts=res["conflicts"],
        )
        return res

    @router.post("/rules/{rule_id}/contexts", status_code=201)
    def add_rule_context(rule_id: int, payload: ContextCreateRequest, request: Request) -> dict[str, Any]:
        db = _get_db(request)
        if db.get_rule(rule_id) is None:
            raise HTTPException(status_code=404, detail=f"Rule {rule_id} not found.")
        vec = get_embedding(payload.example_text)
        ctx = db.add_rule_context(
            rule_id=rule_id,
            polarity=payload.polarity,
            example_text=payload.example_text,
            embedding=vec,
        )
        return {
            "id": ctx["id"],
            "rule_id": ctx["rule_id"],
            "polarity": ctx["polarity"],
            "example_text": ctx["example_text"],
            "embedded": vec is not None,
            "created_at": ctx["created_at"],
        }

    # ------------------------------------------------------------------
    # Golden Set Endpoints
    # ------------------------------------------------------------------

    @router.get("/golden-set", response_model=list[GoldenSetResponse])
    def list_golden_set(
        request: Request,
        profile: str | None = Query(default=None),
    ) -> list[dict[str, Any]]:
        return _get_db(request).list_golden_set(profile=profile)

    @router.post("/golden-set", response_model=GoldenSetResponse, status_code=201)
    def add_golden_set(payload: GoldenSetCreateRequest, request: Request) -> dict[str, Any]:
        db = _get_db(request)
        try:
            return db.add_golden_sentence(
                text=payload.text,
                profile=payload.profile,
                source_app=payload.source_app,
                notes=payload.notes,
            )
        except sqlite3.IntegrityError as exc:
            raise HTTPException(status_code=409, detail="Golden sentence already exists.") from exc

    @router.delete("/golden-set/{golden_id}", status_code=204)
    def delete_golden_set(golden_id: int, request: Request) -> None:
        if not _get_db(request).delete_golden_sentence(golden_id):
            raise HTTPException(status_code=404, detail=f"Golden sentence {golden_id} not found.")

    # ------------------------------------------------------------------
    # Phase 4: Whisper Glossary & RSI Telemetry Endpoints
    # ------------------------------------------------------------------

    @router.get("/whisper-glossary", response_model=WhisperGlossaryResponse)
    def whisper_glossary(
        request: Request,
        profile: str = Query(default="global_malay_dialects"),
        max_terms: int = Query(default=28, ge=1, le=50),
        max_chars: int = Query(default=400, ge=50, le=450),
    ) -> dict[str, Any]:
        return _get_db(request).get_whisper_glossary(
            profile=profile,
            max_terms=max_terms,
            max_chars=max_chars,
        )

    @router.post("/telemetry", status_code=201)
    def record_telemetry(payload: TelemetryRequest, request: Request) -> dict[str, Any]:
        if os.environ.get("ENABLE_RSI_TELEMETRY", "true").strip().lower() in ("0", "false", "no"):
            return {"stored": False, "reason": "telemetry_disabled"}
        rec = _get_db(request).record_telemetry(
            event_type=payload.event_type,
            metrics=payload.metrics,
            source_app=payload.source_app,
            document_id=payload.document_id,
        )
        return {"stored": True, **rec}

    app.include_router(router)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("RSI_PORT", "8002"))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
