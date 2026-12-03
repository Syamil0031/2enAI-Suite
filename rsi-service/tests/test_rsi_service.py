"""Comprehensive positive and adversarial test suite for rsi-service (/api/v1/rsi)."""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SERVICE_DIR = Path(__file__).resolve().parent.parent
if str(SERVICE_DIR) not in sys.path:
    sys.path.insert(0, str(SERVICE_DIR))

from main import create_app  # noqa: E402


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Create a TestClient backed by an isolated temporary SQLite DB."""
    temp_db = tmp_path / "test_rsi.db"
    monkeypatch.setenv("RSI_DB_PATH", str(temp_db))
    monkeypatch.setenv("RSI_PROMOTION_THRESHOLD", "3")
    app = create_app(db_path=str(temp_db))
    with TestClient(app) as tc:
        yield tc


# ---------------------------------------------------------------------------
# 1. Health, WAL Mode & Auto-Seeding
# ---------------------------------------------------------------------------


def test_health_and_wal_mode(client: TestClient, tmp_path: Path) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["service"] == "rsi-service"
    assert data["verified_rules"] >= 20
    assert data["golden_set_count"] >= 8
    assert str(tmp_path) in data["db_path"]

    conn = sqlite3.connect(data["db_path"])
    mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
    conn.close()
    assert mode.lower() == "wal"


# ---------------------------------------------------------------------------
# 2. Plain Text Normalization, Casing & Tier 2 Suggestions
# ---------------------------------------------------------------------------


def test_normalize_plain_malay_dialect_and_casing(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/rsi/normalize",
        json={
            "text": "Takde masalah utk buat dgn cepat. TAKDE alasan skrg.",
            "format": "plain",
            "profiles": ["global_malay_dialects"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["normalized"] == "Tiada masalah untuk buat dengan cepat. TIADA alasan sekarang."
    assert data["latency_ms"] >= 0
    assert len(data["applied_rules"]) >= 4


def test_normalize_returns_tier2_suggestions_without_auto_replacing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Simulate Ollama offline -> requires_context rule "cek" fails open as Tier 2 suggestion
    import engine

    monkeypatch.setattr(engine, "get_embedding", lambda _text: None)
    monkeypatch.setattr(engine, "get_embeddings_batch", lambda texts: [None for _ in texts])

    resp = client.post(
        "/api/v1/rsi/normalize",
        json={
            "text": "Cek simpan ayor dalam gerobok.",
            "format": "plain",
            "profiles": ["global_malay_dialects"],
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    # Verified unambiguous rules auto-applied; requires_context "cek" degraded safely to suggestion
    assert data["normalized"] == "Cek simpan air dalam almari."
    assert len(data["suggestions"]) == 1
    assert data["suggestions"][0]["source_text"] == "cek"
    assert data["suggestions"][0]["target_text"] == "saya"


def test_normalize_ocr_profile_rules(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/rsi/normalize",
        json={
            "text": "Dokurnen rnesyuarat kerajaaan 1ni disemak 0leh rnenteri.",
            "format": "plain",
            "profiles": ["ocr_visual_fixes"],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["normalized"] == "Dokumen mesyuarat kerajaan ini disemak oleh menteri."


# ---------------------------------------------------------------------------
# 3. Honorific & Place-Name Proper Noun Guardrail
# ---------------------------------------------------------------------------


def test_honorific_and_place_name_proper_noun_guardrail(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/rsi/normalize",
        json={
            "text": "Encik Ayor dari Kampung Ayor minum ayor di Jalan Gerobok dekat gerobok.",
            "format": "plain",
            "profiles": ["global_malay_dialects"],
        },
    )
    assert resp.status_code == 200
    assert (
        resp.json()["normalized"]
        == "Encik Ayor dari Kampung Ayor minum air di Jalan Gerobok dekat almari."
    )


def test_additional_honorific_and_place_prefixes(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/rsi/normalize",
        json={
            "text": "Tan Sri Ayor dan Dr. Gerobok melawat Taman Ayor serta Sg. Ayor utk minum ayor.",
            "format": "plain",
            "profiles": ["global_malay_dialects"],
        },
    )
    assert resp.status_code == 200
    assert (
        resp.json()["normalized"]
        == "Tan Sri Ayor dan Dr. Gerobok melawat Taman Ayor serta Sg. Ayor untuk minum air."
    )


# ---------------------------------------------------------------------------
# 4. Feedback Endpoint (/api/v1/rsi/feedback)
# ---------------------------------------------------------------------------


def test_feedback_accept_and_force_verify(client: TestClient) -> None:
    # Create a candidate rule
    created = client.post(
        "/api/v1/rsi/rules",
        json={
            "source_text": "hang",
            "target_text": "awak",
            "profile": "global_malay_dialects",
            "category": "dialect_northern",
            "status": "candidate",
            "confidence": 0.65,
        },
    )
    assert created.status_code == 201
    rid = created.json()["id"]

    # First accept (evidence_count -> 2, still candidate since threshold=3)
    fb1 = client.post(
        "/api/v1/rsi/feedback",
        json={"rule_id": rid, "decision": "accept", "source_app": "a2ui_canvas"},
    )
    assert fb1.status_code == 200
    assert fb1.json()["evidence_count"] == 2
    assert fb1.json()["confidence"] == pytest.approx(0.77)
    assert fb1.json()["status"] == "candidate"

    # Force verify immediately promotes to verified with confidence >= 0.95
    fb2 = client.post(
        "/api/v1/rsi/feedback",
        json={"rule_id": rid, "decision": "accept", "force_verify": True, "source_app": "rsi_kamus"},
    )
    assert fb2.status_code == 200
    assert fb2.json()["status"] == "verified"
    assert fb2.json()["confidence"] >= 0.95

    # Unknown rule_id returns 404
    missing = client.post(
        "/api/v1/rsi/feedback",
        json={"rule_id": 999999, "decision": "accept"},
    )
    assert missing.status_code == 404


def test_feedback_reject_decays_and_blocks_rule(client: TestClient) -> None:
    created = client.post(
        "/api/v1/rsi/rules",
        json={
            "source_text": "laa",
            "target_text": "lah",
            "profile": "global_malay_dialects",
            "status": "verified",
            "confidence": 0.85,
        },
    )
    assert created.status_code == 201
    rid = created.json()["id"]

    # First reject: confidence 0.85 -> 0.60, reject_count=1 (still verified)
    fb1 = client.post(
        "/api/v1/rsi/feedback",
        json={"rule_id": rid, "decision": "reject", "source_app": "a2ui_canvas"},
    )
    assert fb1.status_code == 200
    assert fb1.json()["reject_count"] == 1
    assert fb1.json()["confidence"] == pytest.approx(0.60)
    assert fb1.json()["status"] == "verified"

    # Second reject: confidence 0.60 -> 0.35, reject_count=2 -> auto-demoted to blocked
    fb2 = client.post(
        "/api/v1/rsi/feedback",
        json={"rule_id": rid, "decision": "reject", "source_app": "a2ui_canvas"},
    )
    assert fb2.status_code == 200
    assert fb2.json()["reject_count"] == 2
    assert fb2.json()["status"] == "blocked"


# ---------------------------------------------------------------------------
# 5. Format Adapters: VTT & OCR Blocks (BOTH /normalize and /learn)
# ---------------------------------------------------------------------------


def test_vtt_adapter_normalize_preserves_structure(client: TestClient) -> None:
    vtt_input = (
        "WEBVTT\n"
        "\n"
        "NOTE takde should not be touched in NOTE blocks\n"
        "\n"
        "1\n"
        "00:00:01.000 --> 00:00:04.500\n"
        "<v Ali>Saya takde masa skrg utk hadir.</v>\n"
        "\n"
        "2\n"
        "00:00:05.000 --> 00:00:08.000\n"
        "Tlg hantar dgn segera.\n"
    )
    resp = client.post(
        "/api/v1/rsi/normalize",
        json={"text": vtt_input, "format": "vtt", "profiles": ["global_malay_dialects"]},
    )
    assert resp.status_code == 200
    out = resp.json()["normalized"]
    assert "WEBVTT" in out
    assert "NOTE takde should not be touched in NOTE blocks" in out
    assert "00:00:01.000 --> 00:00:04.500" in out
    assert "<v Ali>Saya tiada masa sekarang untuk hadir.</v>" in out
    assert "Tolong hantar dengan segera." in out


def test_ocr_blocks_adapter_normalize_and_learn(client: TestClient) -> None:
    blocks = [
        {"id": "b1", "text": "Laporari pernbangunan", "bbox": [10, 20, 300, 50], "confidence": 0.88},
        {"id": "b2", "text": "Disemak 0leh pegawai", "bbox": [10, 60, 300, 90], "confidence": 0.91},
    ]
    resp = client.post(
        "/api/v1/rsi/normalize",
        json={"text": blocks, "format": "ocr_blocks", "profiles": ["ocr_visual_fixes"]},
    )
    assert resp.status_code == 200
    out = resp.json()["normalized"]
    assert out[0]["text"] == "Laporan pembangunan"
    assert out[0]["bbox"] == [10, 20, 300, 50]
    assert out[1]["text"] == "Disemak oleh pegawai"

    orig_blocks = [{"id": "b1", "text": "Sila semak akauri bank"}]
    corr_blocks = [{"id": "b1", "text": "Sila semak akaun bank"}]
    for i in range(1, 4):
        learn_resp = client.post(
            "/api/v1/rsi/learn",
            json={
                "original_text": orig_blocks,
                "corrected_text": corr_blocks,
                "format": "ocr_blocks",
                "profile": "ocr_visual_fixes",
                "source_app": "ocr_scanner",
                "document_id": f"scan-{i}",
            },
        )
        assert learn_resp.status_code == 200
        if i == 3:
            assert len(learn_resp.json()["promoted_rules"]) == 1
            assert learn_resp.json()["promoted_rules"][0]["source_text"] == "akauri"

    verify = client.post(
        "/api/v1/rsi/normalize",
        json={"text": orig_blocks, "format": "ocr_blocks", "profiles": ["ocr_visual_fixes"]},
    )
    assert verify.json()["normalized"][0]["text"] == "Sila semak akaun bank"


def test_vtt_adapter_learn(client: TestClient) -> None:
    orig_vtt = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:03.000\n"
        "Kita guna sistem kubernetis baru.\n"
    )
    corr_vtt = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:03.000\n"
        "Kita guna sistem Kubernetes baru.\n"
    )
    for i in range(3):
        resp = client.post(
            "/api/v1/rsi/learn",
            json={
                "original_text": orig_vtt,
                "corrected_text": corr_vtt,
                "format": "vtt",
                "profile": "global_malay_dialects",
                "source_app": "a2ui_canvas",
                "document_id": f"meet-{i}",
            },
        )
        assert resp.status_code == 200
        assert resp.json()["extracted_pairs"] == [["kubernetis", "Kubernetes"]]


# ---------------------------------------------------------------------------
# 6. Deduplicated Learning & Adversarial Guardrails
# ---------------------------------------------------------------------------


def test_learning_deduplication_prevents_artificial_promotion(client: TestClient) -> None:
    for idx in range(5):
        resp = client.post(
            "/api/v1/rsi/learn",
            json={
                "original_text": "Saya nak guna foobarz hari ini.",
                "corrected_text": "Saya nak guna FoobarX hari ini.",
                "format": "plain",
                "profile": "global_malay_dialects",
                "document_id": "same-doc-123",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["promoted_rules"] == []
        if idx > 0:
            assert data["skipped_duplicates"] == 1

    norm = client.post(
        "/api/v1/rsi/normalize",
        json={"text": "foobarz", "format": "plain", "profiles": ["global_malay_dialects"]},
    )
    assert norm.json()["normalized"] == "foobarz"


def test_protected_spans_never_corrupted(client: TestClient) -> None:
    text = (
        "Semak https://takde.example.com/dgn?utk=1 atau emel takde@utk.my "
        "pada 2026-12-03 jam 09:30:00.123 untuk IC 900101-14-5678 "
        "berjumlah RM 1,500.00 dan kod `takde_dgn_utk`."
    )
    resp = client.post(
        "/api/v1/rsi/normalize",
        json={"text": text, "format": "plain", "profiles": ["global_malay_dialects"]},
    )
    assert resp.status_code == 200
    assert resp.json()["normalized"] == text


def test_word_boundary_safety(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/rsi/normalize",
        json={
            "text": "Letak kotak katalis berkat kat meja.",
            "format": "plain",
            "profiles": ["global_malay_dialects"],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["normalized"] == "Letak kotak katalis berkat di meja."


def test_single_pass_prevents_cascading_loops(client: TestClient) -> None:
    client.post(
        "/api/v1/rsi/rules",
        json={"source_text": "alpha", "target_text": "beta", "profile": "global_malay_dialects"},
    )
    client.post(
        "/api/v1/rsi/rules",
        json={"source_text": "beta", "target_text": "gamma", "profile": "global_malay_dialects"},
    )

    resp = client.post("/api/v1/rsi/normalize", json={"text": "alpha beta", "format": "plain"})
    assert resp.status_code == 200
    assert resp.json()["normalized"] == "beta gamma"


def test_strict_schema_and_crud(client: TestClient) -> None:
    bad_extra = client.post(
        "/api/v1/rsi/normalize",
        json={"text": "hi", "format": "plain", "unexpected_field": 123},
    )
    assert bad_extra.status_code == 422

    c = client.post(
        "/api/v1/rsi/rules",
        json={"source_text": "jpj", "target_text": "JPJ", "profile": "org_jargon", "category": "acronym"},
    )
    assert c.status_code == 201
    rid = c.json()["id"]

    dup = client.post(
        "/api/v1/rsi/rules",
        json={"source_text": "jpj", "target_text": "JPJ", "profile": "org_jargon"},
    )
    assert dup.status_code == 409

    p = client.patch(f"/api/v1/rsi/rules/{rid}", json={"status": "blocked", "confidence": 0.4})
    assert p.status_code == 200
    assert p.json()["status"] == "blocked"

    st = client.get("/api/v1/rsi/stats")
    assert st.status_code == 200
    assert st.json()["verified"] >= 20

    d = client.delete(f"/api/v1/rsi/rules/{rid}")
    assert d.status_code == 204
    assert client.delete(f"/api/v1/rsi/rules/{rid}").status_code == 404


# ---------------------------------------------------------------------------
# 7. Phase 3: Context-Aware Embeddings & Golden Set Self-Replay Gate
# ---------------------------------------------------------------------------


def _mock_embed(text: str) -> list[float]:
    """Deterministic offline mock embedder separating northern pronoun vs finance/check contexts."""
    lower = text.lower()
    if any(k in lower for k in ("bank", "rm", "bendahari", "kewangan", "semula", "laporan")):
        return [0.05, 0.99, 0.0]
    if any(k in lower for k in ("makan", "pi", "satgi", "hang", "kedai", "hantar")):
        return [0.99, 0.05, 0.0]
    return [0.4, 0.4, 0.8]


def test_context_aware_disambiguation_positive_vs_negative(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import engine

    monkeypatch.setattr(engine, "get_embedding", _mock_embed)
    monkeypatch.setattr(engine, "get_embeddings_batch", lambda texts: [_mock_embed(t) for t in texts])

    # Positive context: "Cek nak pi makan" -> auto-fixes cek -> Saya with context_score
    pos = client.post(
        "/api/v1/rsi/normalize",
        json={"text": "Cek nak pi makan dekat kedai.", "format": "plain", "profiles": ["global_malay_dialects"]},
    )
    assert pos.status_code == 200
    pos_data = pos.json()
    assert pos_data["normalized"] == "Saya nak pi makan dekat kedai."
    assert any(r["source_text"] == "cek" and (r["context_score"] or 0) >= 0.62 for r in pos_data["applied_rules"])

    # Negative context: "Sila serahkan cek bank RM500" -> SKIPPED completely (0 changes, 0 suggestions)
    neg = client.post(
        "/api/v1/rsi/normalize",
        json={"text": "Sila serahkan cek bank RM500.", "format": "plain", "profiles": ["global_malay_dialects"]},
    )
    assert neg.status_code == 200
    neg_data = neg.json()
    assert neg_data["normalized"] == "Sila serahkan cek bank RM500."
    assert neg_data["applied_rules"] == []
    assert neg_data["suggestions"] == []


def test_context_fail_open_when_ollama_unavailable(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    import engine

    monkeypatch.setattr(engine, "get_embedding", lambda _text: None)
    monkeypatch.setattr(engine, "get_embeddings_batch", lambda texts: [None for _ in texts])

    resp = client.post(
        "/api/v1/rsi/normalize",
        json={"text": "Cek nak pi makan.", "format": "plain", "profiles": ["global_malay_dialects"]},
    )
    assert resp.status_code == 200
    data = resp.json()
    # Must NOT crash and must NOT silently auto-fix an unverified ambiguous term
    assert data["normalized"] == "Cek nak pi makan."
    assert len(data["suggestions"]) == 1
    assert data["suggestions"][0]["source_text"] == "cek"


def test_golden_set_self_replay_blocks_corrupting_rule(client: TestClient) -> None:
    # A bad candidate rule "laporan -> kertas" would corrupt golden_set sentence containing "laporan"
    for i in range(1, 4):
        resp = client.post(
            "/api/v1/rsi/learn",
            json={
                "original_text": "Sila hantar laporan ini.",
                "corrected_text": "Sila hantar kertas ini.",
                "format": "plain",
                "profile": "global_malay_dialects",
                "document_id": f"bad-doc-{i}",
            },
        )
        assert resp.status_code == 200
        if i == 3:
            data = resp.json()
            assert data["replay_blocked"] is True
            assert data["promoted_rules"] == []
            assert len(data["conflicts"]) >= 1

    # Verify rule remained candidate with last_replay_status == "failed"
    rules = client.get(
        "/api/v1/rsi/rules",
        params={"search": "laporan", "profile": "global_malay_dialects"},
    ).json()
    assert len(rules) == 1
    assert rules[0]["status"] == "candidate"
    assert rules[0]["last_replay_status"] == "failed"

    # Admin explicit override_replay=True succeeds
    override = client.post(
        "/api/v1/rsi/feedback",
        json={
            "rule_id": rules[0]["id"],
            "decision": "accept",
            "force_verify": True,
            "override_replay": True,
            "source_app": "rsi_kamus",
        },
    )
    assert override.status_code == 200
    assert override.json()["status"] == "verified"


def test_golden_set_self_replay_passes_clean_rule(client: TestClient) -> None:
    # Clean dialect rule "nyor -> kelapa" does not conflict with any golden sentence
    for i in range(1, 4):
        resp = client.post(
            "/api/v1/rsi/learn",
            json={
                "original_text": "Kami beli nyor muda.",
                "corrected_text": "Kami beli kelapa muda.",
                "format": "plain",
                "profile": "global_malay_dialects",
                "document_id": f"clean-doc-{i}",
            },
        )
        assert resp.status_code == 200
        if i == 3:
            data = resp.json()
            assert data["replay_blocked"] is False
            assert len(data["promoted_rules"]) == 1
            assert data["promoted_rules"][0]["status"] == "verified"
            assert data["promoted_rules"][0]["last_replay_status"] == "passed"


def test_oleh_sentence_initial_untouched(client: TestClient) -> None:
    resp = client.post(
        "/api/v1/rsi/normalize",
        json={
            "text": "Oleh itu, laporan ini disahkan.",
            "format": "plain",
            "profiles": ["global_malay_dialects", "ocr_visual_fixes"],
        },
    )
    assert resp.status_code == 200
    assert resp.json()["normalized"] == "Oleh itu, laporan ini disahkan."


def test_circuit_breaker_short_circuits_immediately(monkeypatch: pytest.MonkeyPatch) -> None:
    import context_embedder

    context_embedder.clear_embedding_cache()
    context_embedder.reset_circuit_breaker()

    call_count = 0

    def _failing_post(*_args, **_kwargs):
        nonlocal call_count
        call_count += 1
        raise context_embedder.httpx.ConnectError("connection refused")

    monkeypatch.setattr(context_embedder.httpx.Client, "post", _failing_post)

    # 1st call attempts HTTP and trips the 60s circuit breaker
    assert context_embedder.get_embedding("Cek nak pi makan") is None
    assert call_count == 1
    assert context_embedder.is_circuit_open() is True

    # 2nd call short-circuits immediately without hitting httpx.Client.post
    assert context_embedder.get_embedding("Cek nak pi kedai") is None
    assert call_count == 1

    # Clean up state for any subsequent tests
    context_embedder.reset_circuit_breaker()


