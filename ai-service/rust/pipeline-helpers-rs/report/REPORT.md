## `pipeline-helpers-rs` in Rust

![pipeline-helpers-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `pipeline_helpers.py` (Python) |
| Recorded cases matched | 2196 / 2196 |
| Speedup, call included | 1.6x (geometric mean) |
| Fallback to the original | 0.0% (0 of 2196 cases) |
| Switched on | on |

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `is_placeholder_or_template` | 364 | 3.0 µs | 930 ns | 3.2x |
| `classify_transcript_turn` | 384 | 6.0 µs | 4.1 µs | 1.5x |
| `is_heading_echo` | 322 | 13.1 µs | 9.8 µs | 1.3x |
| `is_pending_contradiction` | 270 | 994 ns | 656 ns | 1.5x |
| `polish_sec3_tone_and_tense` | 252 | 7.7 µs | 3.6 µs | 2.2x |
| `find_true_speaker_for_task` | 313 | 11.2 µs | 7.9 µs | 1.4x |
| `grounded_deadline_for_task` | 291 | 22.0 µs | 24.9 µs | 0.9x |

Measured with `rust-anything report` on x86_64, 8 cores, Windows: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
