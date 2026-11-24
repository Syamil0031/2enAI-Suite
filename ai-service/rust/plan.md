# Rust migration plan: ai-service (Python)

1 package, 4 source files (5788 lines), 0 test files, 0 UI files, grouped into 4 units.

| Ready | Caution | Blocked | Keep in source language |
| ---: | ---: | ---: | ---: |
| 0 | 3 | 1 | 0 |

## Start here

Best first ports: safe to port (readiness) and worth porting (loops and string work, tests, size).

| # | Unit | Lines | Priority | Readiness | Tests | Bridge | Main risks |
| ---: | --- | ---: | ---: | ---: | ---: | --- | --- |
| 1 | `docx_generator.py` | 501 | 40 | 38 | 0 | PyO3 | String offsets and slicing (11); Regexes built at runtime (5); Regex features the `regex` crate lacks (4) |
| 2 | `pdf_generator.py` | 443 | 39 | 37 | 0 | PyO3 | String offsets and slicing (11); Regexes built at runtime (5); Regex features the `regex` crate lacks (4) |
| 3 | `minutes_core.py` | 715 | 22 | 14 | 0 | PyO3 | Regexes built at runtime (29); Hash iteration order (16); String offsets and slicing (11) |

### `docx_generator.py`

501 lines in 1 file, wave 0, priority 40, readiness 38, bridge **PyO3**.

- 1 PyPI dependencies not in the crate table: check them by hand.
- Leaf: imports no other unit.
- No tests found: write characterization tests against the original code first.
- String offsets and slicing x11: `docx_generator.py:119`, `docx_generator.py:157`, `docx_generator.py:181`
- Regexes built at runtime x5: `docx_generator.py:208`, `docx_generator.py:214`, `docx_generator.py:215`
- Regex features the `regex` crate lacks x4: `docx_generator.py:21`, `docx_generator.py:117`, `docx_generator.py:145`
- Dynamic typing x8: `docx_generator.py:30`, `docx_generator.py:40`, `docx_generator.py:56`
- Division and modulo x1: `docx_generator.py:179`

### `pdf_generator.py`

443 lines in 1 file, wave 0, priority 39, readiness 37, bridge **PyO3**.

- 1 PyPI dependencies not in the crate table: check them by hand.
- Leaf: imports no other unit.
- No tests found: write characterization tests against the original code first.
- String offsets and slicing x11: `pdf_generator.py:60`, `pdf_generator.py:268`, `pdf_generator.py:299`
- Regexes built at runtime x5: `pdf_generator.py:327`, `pdf_generator.py:333`, `pdf_generator.py:334`
- Regex features the `regex` crate lacks x4: `pdf_generator.py:14`, `pdf_generator.py:58`, `pdf_generator.py:256`
- Dynamic typing x5: `pdf_generator.py:57`, `pdf_generator.py:431`, `pdf_generator.py:432`
- Class inheritance x2: `pdf_generator.py:31`, `pdf_generator.py:72`
- Division and modulo x1: `pdf_generator.py:295`

### `minutes_core.py`

715 lines in 1 file, wave 0, priority 22, readiness 14, bridge **PyO3**.

- Leaf: imports no other unit.
- No tests found: write characterization tests against the original code first.
- Regexes built at runtime x29: `minutes_core.py:28`, `minutes_core.py:48`, `minutes_core.py:49`
- Hash iteration order x16: `minutes_core.py:14`, `minutes_core.py:20`, `minutes_core.py:269`
- String offsets and slicing x11: `minutes_core.py:106`, `minutes_core.py:207`, `minutes_core.py:212`
- Regex features the `regex` crate lacks x4: `minutes_core.py:45`, `minutes_core.py:309`, `minutes_core.py:640`
- Dynamic typing x3: `minutes_core.py:470`, `minutes_core.py:584`, `minutes_core.py:697`
- Number semantics x1: `minutes_core.py:798`

## Order by package

Packages come after the workspace packages they use. Inside a package, port by wave: a unit's imports are in earlier waves.

### 1. ai-service (`.`, portable, 0 test files)

| Wave | Unit | Status | Lines | Readiness | Bridge | Main risks |
| ---: | --- | --- | ---: | ---: | --- | --- |
| 0 | `docx_generator.py` | caution | 501 | 38 | PyO3 | String offsets and slicing (11); Regexes built at runtime (5) |
| 0 | `pdf_generator.py` | caution | 443 | 37 | PyO3 | String offsets and slicing (11); Regexes built at runtime (5) |
| 0 | `minutes_core.py` | caution | 715 | 14 | PyO3 | Regexes built at runtime (29); Hash iteration order (16) |
| 1 | `main.py` | blocked | 4129 | 0 | PyO3 | Regexes built at runtime (182); Hash iteration order (77) |

## PyPI dependencies

| Package | Units | Rust | Fit | Note |
| --- | ---: | --- | --- | --- |
| `fastapi` | 1 | - | none | Web framework: keep the app in Python. |
| `docx` | 1 | ? | unknown |  |
| `dotenv` | 1 | ? | unknown |  |
| `faster-whisper` | 1 | ? | unknown |  |
| `reportlab` | 1 | ? | unknown |  |
| `av` | 1 | ffmpeg-next | partial | Binds the C libraries. For pure Rust, remade-ffmpeg covers a subset of codecs (and has an ffmpeg-compatible CLI): check its codec table. |
| `pydantic` | 1 | serde, garde | partial | Validation errors will differ. |
| `httpx` | 1 | reqwest | good |  |

## Blocked

- `main.py`: `fastapi` has no Rust equivalent.

## Risk guide

- **String offsets and slicing** (High): JS indexes strings in UTF-16 code units, Rust in UTF-8 bytes. Offsets that cross the boundary must be converted, or non-ASCII text gets wrong ranges silently.
- **Regex features the `regex` crate lacks** (High): Lookaround, backreferences and the `y` flag are not in the `regex` crate. Use `fancy-regex` for those patterns, or rewrite them, and test them on non-ASCII text: `\w`, `\b` and case-insensitive matching differ between engines even where a pattern compiles. JS `/i` without `u` never matches a non-ASCII letter to an ASCII one, Rust `(?i)` does (`ſ` matches `s`, the Kelvin sign `K` matches `k`): write `(?i-u)` or compare with `eq_ignore_ascii_case`.
- **Regexes built at runtime** (High): Patterns come from data or config in JS syntax. Rust regex syntax differs, so user-visible behavior can change. Pin it with tests on real patterns.
- **Dynamic typing** (Medium): Values whose shape is checked at runtime need an explicit Rust enum or `serde_json::Value`.
- **Exceptions** (Low): Thrown errors become `Result`. Errors crossing the bridge must map back to the same JS error shape.
- **Async and promises** (Medium): Promises become futures. Bridge with napi-rs `async fn` or `wasm-bindgen-futures`, or keep the async shell in JS and port the sync core.
- **Generators** (Medium): Lazy generators become iterators, or return a collected Vec across the bridge.
- **Class inheritance** (Medium): Class hierarchies become traits plus composition; `instanceof` checks become enums.
- **Number semantics** (Low): JS numbers are f64; bitwise ops truncate to i32; parseInt is lenient. Pick Rust integer types deliberately. Printing differs: `${n}` gives `1e+21`, `1e-7` and `0` for -0 where Rust's `{}` does not, so use `js::number_to_string`. `Math.round` rounds halves up (-2.5 gives -2), Rust's `round` away from zero: use `js::math_round`. `toFixed` rounds exact halves up ((2.5).toFixed(0) is "3"), Rust's `{:.0}` to even.
- **Integer width and overflow** (Medium): Python ints never overflow; C, Go and Java ints wrap or are undefined on overflow. Pick i64, i128 or a bignum crate deliberately, and use wrapping_* where the source wraps.
- **Division and modulo** (Medium): Python `//` and `%` floor toward negative infinity; Rust `/` and `%` truncate: use `div_euclid`/`rem_euclid` or explicit floor math. C division by zero is undefined.
- **Hash iteration order** (High): Set and map iteration order comes from the source language's hash function. A port cannot reproduce it: sort before output, or make the order part of the contract.
- **Clock and random numbers** (Low): Results that depend on the time or on random numbers differ on every run, so a plain recording cannot pin them down. Record with `record --pin-clock` (TS/JS with the napi bridge, Python): `Date.now()`, `new Date()` and `Math.random` (`time.time`, `datetime.now` and `random`) then return fixed values during record, diff and gate, and the port reads the same ones from `src/port/pinned.rs` (`now_ms()`, `random()`, a documented mulberry32). Or pass the time and the seed in as parameters.
