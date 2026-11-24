# Domain Glossary — `ai-service` Python ↔ Rust

| Original Python Term | Meaning | Rust Name (`minutes-core-rs`) |
| --- | --- | --- |
| `SVMeetingMinutes` | Official Malaysian JPA/MAMPU/SV structured meeting minutes payload | (Wave 2: serde struct in Rust) |
| `explicit_speakers` | Deduplicated participant names parsed from `<v Name>` or `Name: ...` lines | `extract_explicit_speakers(transcript) -> Result<Vec<String>, String>` |
| `turns` (`List[Tuple[str, str]]`) | Ordered `(speaker_name, utterance)` pairs from WebVTT or colon transcript | `parse_transcript_turns(transcript) -> Result<Vec<Value>, String>` (`{"$tuple": [spk, utt]}`) |
| `non_deadline_temporal_tokens` | Shifts, past/status temporal expressions masked so they never become action deadlines | `mask_non_deadline_temporal_tokens(text)` |
| `common_bm_typos` | Frequent 3B-LLM Bahasa Melayu misspellings & parenthetical acronym expansions | `clean_common_bm_typos(text)` |
| `deadline_text` | Formal Malaysian SV corporate deadline phrase (`Hari Jumaat`, `Akhir bulan ini`, etc.) | `format_deadline_text(dl)` |
| `duration_words` | Malay word-form durations normalized to digits grounded in transcript | `normalize_duration_words(text, transcript_lower)` |
| `dangling_heading_tail` | Trailing preposition/quantifier cutoffs trimmed from meeting titles/subheadings | `trim_dangling_heading_tail(core)` |
| `leaked_placeholder` | Prompt template echoes (`<PLACEHOLDER>`, `[ISI DI SINI]`, `huraian tugas`) | `contains_leaked_placeholder`, `is_action_placeholder_leak` |
| `comparator_inversion` | Numeric polarity flips (`melebihi 4 jam` vs `ke bawah 4 jam`) corrected from turns | `fix_numeric_comparator_inversion(statement, turns)` |
| `passive_or_actor_action_task` | Section 4 commitment clause normalized without truncating passive `akan di...` | `normalize_passive_or_actor_action_task(task)` |
| `near_duplicate_text` | Token-overlap deduplication preserving distinct numeric figures | `is_near_duplicate_text(candidate, existing_items, threshold)` |
