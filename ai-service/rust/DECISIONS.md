# Architecture Decision Records — PLAUD NOTE Clone (`rust-anything` Edition)

## ADR-001: Duplicate Workspace Isolation
Status: accepted (2026-11-24)
Context: `rust-anything` executes original code against generated edge cases and mutates files on `enable`. The production workspace (`AI Minute Meeting pdf`) must remain completely untouched.
Decision: Create a full sibling duplicate at `C:\UniServerZ\www\AI Minute Meeting pdf - rust-anything` (including `venv` and all services) and perform all Rust migration work strictly inside the duplicate.
Consequences: Original project stays byte-for-byte intact as reference; rollback is trivial.

## ADR-002: Hybrid PyO3 Architecture for `ai-service` First
Status: accepted (2026-11-24)
Context: `ai-service` combines GPU-accelerated speech-to-text (`faster-whisper`), local LLM HTTP orchestration (`Ollama`), FastAPI REST endpoints, PDF/DOCX layout engines (`ReportLab`, `python-docx`), and a heavy ~4,800-line deterministic Malaysian-corporate text post-processing pipeline (`normalize_sv_minutes_pipeline`).
Decision: Keep FastAPI, `faster-whisper`, `ReportLab`, and `python-docx` in Python for now. Extract and incrementally port the deterministic CPU text/transcript/NLP pipeline into PyO3 Rust crates via `rust-anything`, starting with Wave 0 (`minutes_core.py` -> `rust/minutes-core-rs`).
Consequences: Zero API/schema breakage for LibreChat and PHP backend; all 48 existing production & adversarial tests remain the continuous verification harness alongside `rust-anything diff` and `gate`.

## ADR-003: Windows Toolchain Strategy (`x86_64-pc-windows-gnu` + WinLibs MinGW-w64)
Status: accepted (2026-11-24)
Context: Visual Studio 2022 C++ Build Tools installation requires interactive UAC elevation (failed with exit code 1602 in non-elevated shell).
Decision: Use Rust `stable-x86_64-pc-windows-gnu` with portable user-space `BrechtSanders.WinLibs.POSIX.MSVCRT` (`gcc`, `as`, `dlltool`, `ld`) to build PyO3 `abi3-py39` `.pyd` extensions compatible with CPython 3.14 on Windows.
Consequences: Self-contained builds without admin privileges; developers with MSVC Build Tools installed can still switch to `stable-x86_64-pc-windows-msvc`.

## ADR-004: Zero-Unsafe & Strict Equivalence Bar
Status: accepted (2026-11-24)
Context: Meeting minutes post-processing requires strict anti-hallucination guarantees across Malay/English text, regex edge cases, and Unicode characters.
Decision: Enforce `#![forbid(unsafe_code)]`, zero `.unwrap()`/`.expect()`/`panic!` in runtime paths, and 100% pass on `rust-anything diff` (all generated + test-captured cases) and `rust-anything gate` (`fmt`, `clippy -D warnings`, `cargo test`) before enabling any unit.
Consequences: Every enabled Rust unit is mathematically verified against Python behavior and carries an instant `RUST_ANYTHING_UNIT_<NAME>=original` kill switch.

## ADR-005: Shared Pure-Rust Facade (`plaud-shared`) & `thread_local!` Regex Caching
Status: accepted (2026-11-24)
Context: Linking one `rust-anything` PyO3 crate (`cdylib`+`rlib`) directly into another produces duplicate `PyInit__native` linker symbols. Additionally, compiling dynamic speaker-name regexes inside hot loops in Rust without caching is slower than Python's internal `re._cache`.
Decision: Provide `rust/plaud-shared` (pure-Rust `rlib`, zero PyO3 dependency) re-exporting lower-wave `port.rs` modules via `#[path = ...]`, and cache per-speaker compiled regexes in `thread_local!` `RefCell<HashMap<...>>`.
Consequences: Higher-wave crates (`dialogue-pronouns-rs`, `topic-actions-rs`, `pipeline-helpers-rs`, `doc-text-utils-rs`) invoke lower-wave Rust functions directly at native speed with zero PyO3 crossing overhead; `resolve_named_assignee_in_text` improved from 4.4 ms to 1.9 µs (15x faster than Python).
