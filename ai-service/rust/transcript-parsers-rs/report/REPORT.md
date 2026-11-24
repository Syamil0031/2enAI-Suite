## `transcript-parsers-rs` in Rust

![transcript-parsers-rs report card](card.svg)

| | |
| --- | --- |
| Unit | `transcript_parsers.py` (Python) |
| Recorded cases matched | 923 / 923 |
| Speedup, call included | 1.4x (geometric mean) |
| Fallback to the original | 0.0% (0 of 923 cases) |
| Switched on | on |

| Function | Cases | Original per call | Rust per call | Speedup |
| --- | ---: | ---: | ---: | ---: |
| `parse_vtt` | 224 | 2.7 µs | 2.5 µs | 1.1x |
| `parse_json_transcript` | 223 | 3.9 µs | 966 ns | 4.0x |
| `check_transcript_quality` | 212 | 825 ns | 1.1 µs | 0.7x |
| `escape_xml` | 264 | 513 ns | 428 ns | 1.2x |

Measured with `rust-anything report` on x86_64, 8 cores, Windows: `diff` replays every recorded case, `bench` times them on both sides as callers call them. Reproduce: `rust-anything diff` and `rust-anything bench` in the crate folder.
