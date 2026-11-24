## `topic-actions-rs` in Rust

![topic-actions-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `topic_actions.py` (Python) |
| Recorded cases matched | 2661 / 2661 |
| Speedup, call included | 2.4x (geometric mean) |
| Fallback to the original | 0.0% (0 of 2661 cases) |
| Switched on | on |

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `strip_ungrounded_status_tags` | 306 | 429 ns | 4.3 µs | 0.1x |
| `strip_leading_pic_name` | 292 | 4.4 µs | 1.8 µs | 2.4x |
| `action_task_richness_key` | 255 | 5.4 µs | 1.8 µs | 3.1x |
| `validate_raw_action_items` | 15 | 966 ns | 2.2 µs | 0.4x |
| `resolve_named_assignee_in_text` | 564 | 28.8 µs | 1.9 µs | 15x |
| `detect_delegated_target` | 436 | 23.8 µs | 1.8 µs | 13x |
| `derive_neutral_topic_heading` | 257 | 12.3 µs | 5.4 µs | 2.3x |
| `sanitize_topic_heading_framing` | 306 | 17.7 µs | 1.6 µs | 11x |
| `segment_transcript_into_topics` | 230 | 14.1 µs | 7.6 µs | 1.8x |

Measured with `rust-anything report` on x86_64, 8 cores, Windows: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
