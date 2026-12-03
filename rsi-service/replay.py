"""Golden Set Self-Replay Regression Gate for RSI rule promotions."""

from __future__ import annotations

from typing import Any

from database import RSIDatabase
from engine import normalize_text_with_context

STARTER_GOLDEN_SET: list[dict[str, str]] = [
    {
        "text": "Encik Ayor dari Kampung Ayor hadir ke mesyuarat.",
        "profile": "global_malay_dialects",
        "notes": "Honorific & place-name proper noun protection",
    },
    {
        "text": "Bendahari telah mengeluarkan cek bank bernilai RM 1,500.00.",
        "profile": "global_malay_dialects",
        "notes": "Ambiguous 'cek' in finance context must not become 'saya'",
    },
    {
        "text": "Majoriti ahli bersetuju dengan cadangan tersebut.",
        "profile": "global_malay_dialects",
        "notes": "Standard formal Malay minutes sentence",
    },
    {
        "text": "Oleh itu, pihak kerajaan akan menyemak semula laporan kewangan.",
        "profile": "global_malay_dialects",
        "notes": "Sentence-initial 'Oleh' and formal nouns must remain intact",
    },
    {
        "text": "Sila semak draf minit mesyuarat sebelum diedarkan.",
        "profile": "global_malay_dialects",
        "notes": "Standard minutes workflow sentence",
    },
    {
        "text": "Tolong cek semula laporan kewangan bulan lepas.",
        "profile": "global_malay_dialects",
        "notes": "Ambiguous 'cek' meaning verify/check must not become 'saya'",
    },
    {
        "text": "Puan Siti dari Taman Melawati membentangkan bajet tahunan.",
        "profile": "global_malay_dialects",
        "notes": "Proper noun & formal Malay protection",
    },
    {
        "text": "Laporan pembangunan kerajaan ini telah disemak oleh menteri.",
        "profile": "ocr_visual_fixes",
        "notes": "Clean OCR reference sentence",
    },
    {
        "text": "Dokumen pembayaran dan maklumat mesyuarat telah disimpan.",
        "profile": "ocr_visual_fixes",
        "notes": "Clean OCR finance/admin reference sentence",
    },
]


def run_self_replay(db: RSIDatabase, rule: dict[str, Any]) -> dict[str, Any]:
    """
    Simulate applying `rule` (as if verified) against every golden_set sentence
    matching `rule['profile']`. Any mutation is recorded as a regression conflict.
    """
    profile = rule.get("profile", "global_malay_dialects")
    golden_rows = db.list_golden_set(profile=profile)

    simulated_rule = dict(rule)
    simulated_rule["status"] = "verified"

    conflicts: list[dict[str, Any]] = []
    for row in golden_rows:
        orig_text = row["text"]
        mutated_text, applied, _suggestions = normalize_text_with_context(
            orig_text,
            verified_rules=[simulated_rule],
            candidate_rules=[],
            db=db,
        )
        if mutated_text != orig_text:
            conflicts.append(
                {
                    "golden_id": row["id"],
                    "original_text": orig_text,
                    "mutated_text": mutated_text,
                    "matched_term": rule["source_text"],
                }
            )

    return {
        "passed": len(conflicts) == 0,
        "checked_count": len(golden_rows),
        "conflicts": conflicts,
    }
