"""Deterministic RSI normalization engine + Phase 3 context-aware embedding gate."""

from __future__ import annotations

import difflib
import re
from typing import Any

from context_embedder import cosine_similarity, get_embedding, get_embeddings_batch

# Honorific & place-name proper noun guardrail:
# Protects 1-3 Title-Cased words immediately following Malay/English honorifics or place prefixes.
_HONORIFIC_OR_PLACE_PREFIX = (
    r"(?:Tan\s+Sri|Dato'|Datuk|Ustazah|Ustaz|Encik|Puan|Tuan|Cik|"
    r"Kampung|Jalan|Taman|Sungai|Bandar|"
    r"Prof\.|Dr\.|En\.|Pn\.|Tn\.|Kg\.|Jln\.|Tmn\.|Sg\.)"
)
_HONORIFIC_PROPER_NOUN_RE = (
    rf"(?<!\w){_HONORIFIC_OR_PLACE_PREFIX}(?:\s+[A-Z][A-Za-z'’-]+){{1,3}}"
)

# Protected spans that must NEVER be altered by normalization rules or learned as diffs
_PROTECTED_PATTERNS = [
    r"`[^`\n]+`",
    r"https?://[^\s<>\"']+",
    r"\bwww\.[^\s<>\"']+",
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",
    r"\b\d{6}-\d{2}-\d{4}\b",
    r"\b\d{4}-\d{2}-\d{2}\b",
    r"\b\d{1,2}/\d{1,2}/\d{2,4}\b",
    r"\b\d{1,2}:\d{2}(?::\d{2})?(?:\.\d{1,3})?\b",
    r"\b(?:RM|MYR|USD|SGD|EUR|GBP)\s?\d[\d,]*(?:\.\d{1,2})?\b",
    r"</?[a-zA-Z][^>]*>",
    _HONORIFIC_PROPER_NOUN_RE,
]

_PROTECTED_RE = re.compile("|".join(f"(?:{p})" for p in _PROTECTED_PATTERNS))
_SENTINEL_PREFIX = "\x00RSISPAN"
_SENTINEL_SUFFIX = "\x00"
_SENTINEL_RE = re.compile(r"\x00RSISPAN(\d+)\x00")
_TOKEN_RE = re.compile(r"\x00RSISPAN\d+\x00|[A-Za-z0-9_'-]+|[^\sA-Za-z0-9_'-]+")


class ProtectedSpanMasker:
    """Masks structured/sensitive spans and honorific/place proper nouns before normalization."""

    def mask(self, text: str) -> tuple[str, list[str]]:
        spans: list[str] = []

        def _replace(match: re.Match[str]) -> str:
            idx = len(spans)
            spans.append(match.group(0))
            return f"{_SENTINEL_PREFIX}{idx}{_SENTINEL_SUFFIX}"

        masked = _PROTECTED_RE.sub(_replace, text)
        return masked, spans

    def unmask(self, text: str, spans: list[str]) -> str:
        if not spans:
            return text

        def _restore(match: re.Match[str]) -> str:
            idx = int(match.group(1))
            return spans[idx] if 0 <= idx < len(spans) else match.group(0)

        return _SENTINEL_RE.sub(_restore, text)


def _match_casing(matched: str, replacement: str) -> str:
    if not matched or not replacement:
        return replacement
    if matched.isupper() and len(matched) > 1:
        return replacement.upper()
    if matched[0].isupper() and matched[1:].islower():
        return replacement[0].upper() + replacement[1:]
    return replacement


def _compile_rule_regex(rules: list[dict[str, Any]]) -> tuple[re.Pattern[str] | None, dict[str, dict[str, Any]]]:
    ordered_rules = sorted(
        rules,
        key=lambda r: (len(r["source_text"]), float(r.get("confidence", 0.0))),
        reverse=True,
    )

    group_patterns: list[str] = []
    rule_by_group: dict[str, dict[str, Any]] = {}

    for idx, rule in enumerate(ordered_rules):
        src = rule["source_text"]
        if not src:
            continue
        group_name = f"r{idx}"
        if rule.get("is_regex"):
            try:
                re.compile(src)
                pattern = src
            except re.error:
                continue
        else:
            escaped = re.escape(src)
            pattern = rf"(?<!\w){escaped}(?!\w)"

        if not rule.get("case_sensitive"):
            pattern = f"(?i:{pattern})"

        group_patterns.append(f"(?P<{group_name}>{pattern})")
        rule_by_group[group_name] = rule

    if not group_patterns:
        return None, {}

    return re.compile("|".join(group_patterns)), rule_by_group


def _extract_sentence_window(text: str, start: int, end: int) -> str:
    """Extract the surrounding sentence around [start:end] for context embedding."""
    left = max(text.rfind(".", 0, start), text.rfind("!", 0, start), text.rfind("?", 0, start), text.rfind("\n", 0, start))
    right_candidates = [pos for pos in (text.find(".", end), text.find("!", end), text.find("?", end), text.find("\n", end)) if pos != -1]
    right = min(right_candidates) + 1 if right_candidates else len(text)
    return text[left + 1 : right].strip()


def _evaluate_context_gate(
    sentence: str,
    rule: dict[str, Any],
    db: Any,
) -> tuple[str, float | None]:
    """
    Evaluate Phase 3 context gate for a rule with `requires_context == True`.
    Returns (decision, context_score) where decision is one of:
      - 'apply'   : verified rule passed context gate
      - 'suggest' : candidate rule passed gate OR fail-open fallback (Ollama down / no contexts)
      - 'skip'    : matched negative context or below threshold
    """
    if db is None:
        return "suggest", None

    contexts = db.get_rule_contexts(int(rule["id"]))
    if not contexts:
        return "suggest", None

    # Batch-embed the target sentence + any unembedded seed contexts in ONE HTTP call
    unembedded = [ctx for ctx in contexts if not ctx.get("embedding")]
    if unembedded:
        batch_inputs = [sentence] + [ctx["example_text"] for ctx in unembedded]
        batch_vecs = get_embeddings_batch(batch_inputs)
        sent_vec = batch_vecs[0]
        for ctx, emb in zip(unembedded, batch_vecs[1:]):
            if emb:
                ctx["embedding"] = emb
                db.update_rule_context_embedding(int(ctx["id"]), emb)
    else:
        sent_vec = get_embedding(sentence)

    if sent_vec is None:
        # Fail-open: Ollama unreachable -> never silently auto-fix an ambiguous word
        return "suggest", None

    pos_scores: list[float] = []
    neg_scores: list[float] = []

    for ctx in contexts:
        emb = ctx.get("embedding")
        if not emb:
            continue
        sim = cosine_similarity(sent_vec, emb)
        if ctx["polarity"] == "positive":
            pos_scores.append(sim)
        else:
            neg_scores.append(sim)

    if not pos_scores and not neg_scores:
        return "suggest", None

    pos_score = max(pos_scores, default=0.0)
    neg_score = max(neg_scores, default=0.0)

    if neg_score >= pos_score:
        return "skip", round(pos_score, 3)

    threshold = float(rule.get("context_threshold", 0.62))
    if pos_score >= threshold and (pos_score - neg_score) >= 0.08:
        if rule.get("status") == "verified":
            return "apply", round(pos_score, 3)
        return "suggest", round(pos_score, 3)

    return "skip", round(pos_score, 3)


def normalize_text_with_context(
    text: str,
    verified_rules: list[dict[str, Any]],
    candidate_rules: list[dict[str, Any]] | None = None,
    db: Any = None,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Single-pass deterministic text normalizer with Phase 3 context-aware gate.
    Returns (normalized_text, applied_rules, suggestions).
    """
    if not text:
        return text, [], []

    masker = ProtectedSpanMasker()
    masked_text, spans = masker.mask(text)

    applied_counts: dict[int, int] = {}
    applied_meta: dict[int, dict[str, Any]] = {}
    applied_scores: dict[int, float | None] = {}
    suggestions_by_id: dict[int, dict[str, Any]] = {}

    normalized_masked = masked_text

    if verified_rules:
        combined_re, rule_by_group = _compile_rule_regex(verified_rules)
        if combined_re is not None:

            def _sub(match: re.Match[str]) -> str:
                group_name = match.lastgroup
                if not group_name:
                    return match.group(0)
                rule = rule_by_group[group_name]
                rid = int(rule["id"])
                matched_str = match.group(0)

                context_score: float | None = None
                if rule.get("requires_context"):
                    sentence = masker.unmask(
                        _extract_sentence_window(masked_text, match.start(), match.end()),
                        spans,
                    )
                    decision, context_score = _evaluate_context_gate(sentence, rule, db)
                    if decision == "skip":
                        return matched_str
                    if decision == "suggest":
                        if rid not in suggestions_by_id:
                            suggestions_by_id[rid] = {
                                "rule_id": rid,
                                "source_text": rule["source_text"],
                                "target_text": rule["target_text"],
                                "matched_text": matched_str,
                                "confidence": float(rule.get("confidence", 0.5)),
                                "context_score": context_score,
                            }
                        return matched_str

                applied_counts[rid] = applied_counts.get(rid, 0) + 1
                applied_meta[rid] = rule
                if context_score is not None:
                    applied_scores[rid] = context_score

                target = rule["target_text"]
                if rule.get("case_sensitive") or rule.get("is_regex"):
                    return target
                return _match_casing(matched_str, target)

            normalized_masked = combined_re.sub(_sub, masked_text)

    # Tier 2 candidate suggestions
    if candidate_rules:
        cand_re, cand_by_group = _compile_rule_regex(candidate_rules)
        if cand_re is not None:
            for match in cand_re.finditer(normalized_masked):
                group_name = match.lastgroup
                if not group_name:
                    continue
                rule = cand_by_group[group_name]
                rid = int(rule["id"])
                if rid in suggestions_by_id:
                    continue
                context_score = None
                if rule.get("requires_context"):
                    sentence = masker.unmask(
                        _extract_sentence_window(normalized_masked, match.start(), match.end()),
                        spans,
                    )
                    decision, context_score = _evaluate_context_gate(sentence, rule, db)
                    if decision == "skip":
                        continue
                suggestions_by_id[rid] = {
                    "rule_id": rid,
                    "source_text": rule["source_text"],
                    "target_text": rule["target_text"],
                    "matched_text": match.group(0),
                    "confidence": float(rule.get("confidence", 0.5)),
                    "context_score": context_score,
                }

    normalized = masker.unmask(normalized_masked, spans)

    applied_list = [
        {
            "rule_id": rid,
            "source_text": applied_meta[rid]["source_text"],
            "target_text": applied_meta[rid]["target_text"],
            "count": count,
            "context_score": applied_scores.get(rid),
        }
        for rid, count in applied_counts.items()
    ]
    return normalized, applied_list, list(suggestions_by_id.values())


def normalize_text(
    text: str,
    rules: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Backward-compatible helper for pure deterministic normalization."""
    normalized, applied, _ = normalize_text_with_context(text, verified_rules=rules, candidate_rules=[], db=None)
    return normalized, applied


def extract_corrections(
    original: str,
    corrected: str,
    max_phrase_tokens: int = 4,
    max_phrase_chars: int = 64,
) -> list[tuple[str, str]]:
    """Extract clean (source_phrase, target_phrase) correction pairs from (original, corrected)."""
    if not original or not corrected or original == corrected:
        return []

    masker = ProtectedSpanMasker()
    orig_masked, _ = masker.mask(original)
    corr_masked, _ = masker.mask(corrected)

    orig_tokens = _TOKEN_RE.findall(orig_masked)
    corr_tokens = _TOKEN_RE.findall(corr_masked)

    matcher = difflib.SequenceMatcher(None, orig_tokens, corr_tokens, autojunk=False)
    pairs: list[tuple[str, str]] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "replace":
            continue

        src_slice = orig_tokens[i1:i2]
        tgt_slice = corr_tokens[j1:j2]

        if len(src_slice) > max_phrase_tokens or len(tgt_slice) > max_phrase_tokens:
            continue

        if any(_SENTINEL_PREFIX in t for t in src_slice) or any(_SENTINEL_PREFIX in t for t in tgt_slice):
            continue

        src_phrase = " ".join(src_slice).strip()
        tgt_phrase = " ".join(tgt_slice).strip()

        if not src_phrase or not tgt_phrase:
            continue
        if src_phrase.lower() == tgt_phrase.lower():
            continue
        if len(src_phrase) > max_phrase_chars or len(tgt_phrase) > max_phrase_chars:
            continue
        if not any(ch.isalnum() for ch in src_phrase) or not any(ch.isalnum() for ch in tgt_phrase):
            continue

        pairs.append((src_phrase, tgt_phrase))

    return pairs


# ---------------------------------------------------------------------------
# Phase 4: Anti-Poisoning PII / Injection Filter & Whisper Glossary Sanitizer
# ---------------------------------------------------------------------------

_MALAYSIAN_PHONE_RE = re.compile(r"\b(?:\+?60|0)1\d[-\s]?\d{3,4}[-\s]?\d{4}\b|\b0[3-9][-\s]?\d{7,8}\b")
_LONG_ACCOUNT_DIGITS_RE = re.compile(r"\b\d{9,}\b")
_PROMPT_INJECTION_CHARS_RE = re.compile(r"[{}<>\[\]\x00-\x1f]")
_WHISPER_TERM_STRIP_RE = re.compile(r"[\r\n\t\"'`{}<>\[\]\x00-\x1f]+")


def is_safe_for_golden_set(sentence: str) -> bool:
    """
    Validate that a candidate sentence for Auto-Growing Golden Set is clean,
    free of PII (MyKad, phone, account numbers, RM currency, emails, URLs),
    and free of prompt-injection control characters.
    """
    s = (sentence or "").strip()
    if len(s) < 25 or len(s) > 220:
        return False
    if len(s.split()) < 5:
        return False
    if _PROMPT_INJECTION_CHARS_RE.search(s):
        return False
    if _MALAYSIAN_PHONE_RE.search(s):
        return False
    if _LONG_ACCOUNT_DIGITS_RE.search(s):
        return False
    masker = ProtectedSpanMasker()
    _, spans = masker.mask(s)
    if spans:
        return False
    return True


def sanitize_whisper_term(term: str) -> str:
    """Strip newlines, quotes, and control/bracket characters from a Whisper glossary term."""
    cleaned = _WHISPER_TERM_STRIP_RE.sub(" ", str(term or ""))
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" ,;:")
    return cleaned
