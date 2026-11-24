## `dialogue-pronouns-rs` in Rust

![dialogue-pronouns-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `dialogue_pronouns.py` (Python) |
| Recorded cases matched | 1896 / 1896 |
| Speedup, call included | 2.1x (geometric mean) |
| Fallback to the original | 0.0% (0 of 1896 cases) |
| Switched on | on |

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `clean_speaker_prefix` | 406 | 1.2 µs | 4.9 µs | 0.2x |
| `derive_title_from_transcript` | 243 | 9.7 µs | 10.7 µs | 0.9x |
| `clean_spoken_dialogue_for_minutes` | 378 | 5.6 µs | 1.3 µs | 4.4x |
| `clean_third_person_pronouns` | 366 | 53.6 µs | 15.8 µs | 3.4x |
| `convert_to_third_person_minutes` | 277 | 27.1 µs | 13.0 µs | 2.1x |
| `repair_truncated_json` | 226 | 15.3 µs | 1.2 µs | 13x |

Measured with `rust-anything report` on x86_64, 8 cores, Windows: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
