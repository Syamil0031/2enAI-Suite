## `doc-text-utils-rs` in Rust

![doc-text-utils-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `doc_text_utils.py` (Python) |
| Recorded cases matched | 919 / 919 |
| Speedup, call included | 2.1x (geometric mean) |
| Fallback to the original | 0.0% (0 of 919 cases) |
| Switched on | on |

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `dedup_doc_heading` | 223 | 1.9 µs | 956 ns | 1.9x |
| `clean_doc_action_task` | 229 | 5.1 µs | 2.5 µs | 2.0x |
| `clean_doc_action_deadline` | 229 | 2.4 µs | 677 ns | 3.5x |
| `clean_doc_decision_text` | 238 | 3.7 µs | 2.7 µs | 1.4x |

Measured with `rust-anything report` on x86_64, 8 cores, Windows: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
