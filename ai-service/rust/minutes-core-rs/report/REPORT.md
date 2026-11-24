## `minutes-core-rs` in Rust

![minutes-core-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `minutes_core.py` (Python) |
| Recorded cases matched | 6664 / 6664 |
| Speedup, call included | 2.2x (geometric mean) |
| Fallback to the original | 0.0% (0 of 6664 cases) |
| Switched on | on |

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `extract_explicit_speakers` | 253 | 3.9 µs | 1.6 µs | 2.4x |
| `parse_transcript_turns` | 254 | 6.1 µs | 8.0 µs | 0.8x |
| `mask_non_deadline_temporal_tokens` | 264 | 2.9 µs | 1.2 µs | 2.4x |
| `clean_common_bm_typos` | 553 | 22.6 µs | 5.0 µs | 4.6x |
| `format_deadline_text` | 251 | 10.6 µs | 3.2 µs | 3.3x |
| `normalize_duration_words` | 287 | 2.7 µs | 701 ns | 3.9x |
| `collapse_consecutive_duplicate_words` | 274 | 4.5 µs | 1.8 µs | 2.5x |
| `trim_dangling_heading_tail` | 302 | 2.2 µs | 1.1 µs | 2.0x |
| `title_case_malay_heading` | 246 | 5.4 µs | 1.6 µs | 3.4x |
| `normalize_meeting_title_string` | 260 | 37.5 µs | 12.8 µs | 2.9x |
| `count_meaningful_title_words` | 248 | 1.8 µs | 861 ns | 2.0x |
| `sanitize_meeting_title` | 242 | 31.1 µs | 3.6 µs | 8.7x |
| `contains_leaked_placeholder` | 595 | 1.6 µs | 553 ns | 2.8x |
| `fix_numeric_comparator_inversion` | 305 | 4.9 µs | 4.8 µs | 1.0x |
| `is_action_placeholder_leak` | 255 | 4.2 µs | 1.2 µs | 3.4x |
| `split_sentences` | 463 | 10.8 µs | 14.8 µs | 0.7x |
| `is_question_or_transition_sentence` | 452 | 965 ns | 584 ns | 1.7x |
| `strip_trailing_transition_sentences` | 277 | 8.8 µs | 9.3 µs | 1.0x |
| `is_invalid_or_bare_action_task` | 276 | 1.9 µs | 806 ns | 2.4x |
| `normalize_passive_or_actor_action_task` | 278 | 6.2 µs | 4.3 µs | 1.4x |
| `is_near_duplicate_text` | 329 | 15.6 µs | 9.4 µs | 1.7x |

Measured with `rust-anything report` on x86_64, 8 cores, Windows: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
