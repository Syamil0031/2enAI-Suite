# PLAUD NOTE Clone — `rust-anything` Edition (Hybrid Python + Rust PyO3)

> [!IMPORTANT]
> This is the **[`rust-anything`](https://github.com/erkamyaman/rust-anything)** hybrid edition of the `AI Minute Meeting pdf` project (the original Python-only project remains untouched).
> Core deterministic modules (**6 modules, 51 functions**) under `ai-service/` have been ported to Rust (`#![forbid(unsafe_code)]`) via PyO3 bindings, verified with **100% matching cases (0% fallback)** using `rust-anything diff` & `rust-anything gate` across all 6 crates, and validated with **101 / 101 core automated tests** (`RUST_ANYTHING_MODE=new` & `old`).
>
> **Quick controls (`rust-anything-env.ps1`):**
> ```powershell
> . .\rust-anything-env.ps1
> rust-anything diff   .\ai-service\rust\minutes-core-rs
> rust-anything bench  .\ai-service\rust\minutes-core-rs
> rust-anything gate   .\ai-service\rust\minutes-core-rs
> rust-anything disable .\ai-service\rust\minutes-core-rs   # revert to 100% Python
> rust-anything enable  .\ai-service\rust\minutes-core-rs   # re-enable Rust
> ```
> Migration wave plan & ADRs: [ai-service/rust/MAP.md](ai-service/rust/MAP.md) · [ai-service/rust/DECISIONS.md](ai-service/rust/DECISIONS.md) · [ai-service/rust/GLOSSARY.md](ai-service/rust/GLOSSARY.md)

---

A **100% self-hosted, offline-first** PLAUD NOTE clone for processing meeting audio/video recordings and transcripts (Bahasa Melayu & English), performing local AI content analysis (**Ollama `qwen3:4b-instruct-2507-q4_K_M`**), applying a deterministic anti-hallucination post-processing layer, and generating formal Bahasa Melayu meeting minutes compliant with Malaysian **DBP / SV / JPA / MAMPU** standards in dual formats: **Official PDF** and **Microsoft Word (`.docx`)**.

---

## 🎯 System Overview & Use Case (5W1H)

| Dimension | Description |
| :--- | :--- |
| **What** | A local AI Meeting Minutes assistant that converts audio/video recordings or `.vtt` transcripts into formal Bahasa Melayu meeting minutes following **DBP / SV** standards in **PDF** and **DOCX** formats with structured **5W1H** follow-up actions. |
| **Who** | Meeting secretariats, project managers, public sector officers, and corporate teams who need accurate draft minutes without exposing confidential data to third-party cloud services. |
| **Why** | Eliminates LLM hallucinations (fabricated figures, invented deadlines, completed past tasks) while maintaining **100% offline privacy** on cost-effective 4GB VRAM GPU hardware. |
| **Where** | Runs entirely on the local machine (`127.0.0.1` / `localhost` / `::1`) — FastAPI (`:8000`), Ollama (`:11434`), LibreChat UI, and UniServerZ PHP/MySQL. |
| **When** | Executed on demand as soon as a `.vtt` file or audio/video recording is uploaded; ASR and LLM models dynamically hand off VRAM across pipeline phases. |
| **How** | Line indexing `[L001]` -> 3 sequential Ollama calls (*KV-cache optimized*) -> deterministic `grounding.py` verification (verbatim quotes, numbers, deadlines, 5W1H) -> `normalize_sv_minutes_pipeline` -> PDF & DOCX export. |

---

## 🔄 1. End-to-End Pipeline Flow (Overview)

The system processes audio, video, or transcript inputs into official meeting minutes through **8 automated phases**:

```mermaid
flowchart TD
    A["1. Meeting File Input<br/>• Audio/Video: .mp3, .wav, .m4a, .mp4, .ogg, .webm<br/>• Transcript: .vtt (WebVTT), .json, .txt<br/>• Safe File Resolution & Path Traversal Check"] --> B{"Input Type?"}

    B -- "Audio / Video" --> C["2A. Local Transcription (faster-whisper)<br/>• Lazy-load + Ollama keep_alive:0 handoff<br/>• VAD filter & auto-detect BM/EN + Timestamps<br/>• Auto-unload CUDA cache (finally:) before LLM"]
    B -- "Transcript (.vtt / .json / .txt)" --> D["2B. Deterministic Parser & Line Indexer<br/>• Zero PyTorch/ASR GPU load for .vtt files<br/>• Index every turn: [L001], [L002], ...<br/>• Extract speakers & chronological topic segmentation"]

    C --> E["3. Transcript Quality Gate<br/>• Check minimum length (&ge;15 words)<br/>• Detect Whisper repetition/hallucination loops (&le;40%)"]
    D --> E

    E --> F["4. 3 Sequential Ollama Calls (KV-Cache Optimized)<br/>• Shared system & [L001] transcript prefix across calls<br/>• Call 1: Title, Metadata, Sections 1, 2 & Closing<br/>• Call 2: Section 3 (decisions + line_id + quote)<br/>• Call 3: Section 4 (5W1H + line_id + quote — skipped if no actions)"]

    F --> G["5. Deterministic Grounding (grounding.py)<br/>• Verify line_id & verbatim quote (&ge;0.85 fallback)<br/>• Reject hallucinated numbers, past work & answered questions<br/>• Verify 5W1H (where/how/why) & deadlines"]

    G --> H["6. DBP/SV Post-Processing (normalize_sv_minutes_pipeline)<br/>• Strip leaked prompt prefixes & generic focus text<br/>• Merge 5W1H sentences into 4-column table + Semakan 5W1H note"]

    H --> I["7. Dual-Format Document Generation (Thread-Safe)<br/>• ReportLab (pdf_generator.py) &rarr; Official PDF<br/>• python-docx (docx_generator.py) &rarr; Editable Word (.docx)"]

    I --> J["8. Output & Distribution<br/>• Markdown summary in LibreChat / UI<br/>• PDF & Word (.docx) Download Links"]
```

---

## 🧠 2. Detailed Post-Processing Pipeline (`normalize_sv_minutes_pipeline`)

To ensure local 4B LLM output remains accurate, hallucination-free, and compliant with Malaysian corporate formatting without domain hardcoding, every LLM JSON output passes through **6 deterministic verification layers**:

```mermaid
flowchart LR
    IN["Raw LLM JSON<br/>+ Original Transcript"] --> S1["1. Title & Grounding<br/>• Deduplicate repeated words<br/>  (prevent MESYUARAT MESYUARAT)<br/>• Fallback to opening purpose<br/>  if title is too short"]

    S1 --> S2["2. Metadata & Section 1<br/>• Block fabricated year/timezone/platform<br/>• Exact attendance from speakers<br/>• Third-person Chairperson remarks"]

    S2 --> S3["3. Section 2 (Matters Discussed)<br/>• Chronological topic segmentation<br/>• Neutral headings without directional bias<br/>• Quality Gate replaces empty stubs<br/>• Pronoun cleanup (no dangling 'Pihaknya')"]

    S3 --> S4["4. Section 3 (Decisions & Policy)<br/>• Preserve pending-approval status<br/>• Exclude external-party 'bersetuju'<br/>• Capture policy prohibitions & 'Setuju.'<br/>• Fix inverted numeric comparisons"]

    S4 --> S5["5. Section 4 (Follow-Up Actions)<br/>• Sentence boundary split (strip transition questions)<br/>• Protect passive 'akan di...' clauses<br/>• Task validation (&ge;4 words)<br/>• Named-assignee override & merge delegation+confirmation<br/>• Ground relative deadlines (minggu depan, lusa, etc.)"]

    S5 --> S6["6. Section 5 & Global Sweep<br/>• Transcript-grounded formal closing<br/>• Global &lt;PLACEHOLDER&gt; sweep<br/>• Final verification of every field"]

    S6 --> OUT["SVMeetingMinutes<br/>Ready for PDF & DOCX"]
```

---

## 🏗️ 3. System Architecture

```mermaid
graph TD
    User["User / Secretariat"] -->|Web / Chat UI| ClientUI["LibreChat Agent UI / PWA Frontend"]
    ClientUI -->|REST API / OpenAPI Tool| FastAPI["FastAPI AI Microservice (:8000)"]

    subgraph AI_Engine ["ai-service/ (Python 3.10+)"]
        FastAPI -->|Speech-to-Text| Whisper["faster-whisper (CUDA GPU / CPU int8)"]
        FastAPI -->|Structured Extraction| Ollama["Ollama Local LLM (qwen3:4b-instruct-2507-q4_K_M)"]
        FastAPI -->|Post-Processing| Pipeline["normalize_sv_minutes_pipeline()"]
        Pipeline -->|PDF Export| ReportLab["ReportLab (Thread-Safe NumberedCanvas)"]
        Pipeline -->|DOCX Export| DocxEngine["python-docx Engine"]
    end

    subgraph Storage_Stack ["backend/ & LibreChat Storage"]
        FastAPI -.->|Recent File Resolution| Uploads["LibreChat Uploads (Depth-4 + Attachment Boost)"]
        ClientUI -.->|Records & Archive| PHPBackend["PHP REST API (UniServerZ / MySQL)"]
    end

    ReportLab -->|Download PDF| ClientUI
    DocxEngine -->|Download .docx| ClientUI
```

### Core Components
1. **AI Microservice (`ai-service/`):** Built with **FastAPI**, **faster-whisper**, **Ollama (`qwen3:4b-instruct-2507-q4_K_M`)**, **ReportLab**, and **python-docx**. Handles non-blocking transcription, structured JSON extraction, deterministic post-processing (accelerated by 6 Rust PyO3 crates), and PDF & Word generation.
2. **LibreChat Agent Integration:** Configured as an *OpenAPI Action Tool* (`http://localhost:8000/openapi.json`) with smart recent-file detection (factoring in LibreChat message attachment timestamps and subdirectory scanning) plus a bilingual (`EN | BM`) A2UI Canvas side panel.
3. **PHP Backend & PWA (`backend/`):** PHP REST API running on UniServerZ (Apache/MySQL) for storing meeting records, follow-up action statuses, and local archives.

---

## 🌟 4. Key Features & Quality Assurance

1. **100% Private & Offline-First:** No audio, transcripts, or meeting documents are sent to third-party cloud servers. Suitable for executive, financial, legal, and public-sector meetings.
2. **100% Topic-Agnostic (Zero Overfitting):** All post-processing rules operate on Malay/English grammatical structures and formal minutes formatting — no hardcoded domain keywords, personal names, or company figures.
3. **Comprehensive Anti-Hallucination Controls:**
   * **Title & Metadata:** Prevents duplicated title prefixes (`MESYUARAT MESYUARAT`), blocks fabricated dates/years/timezones (`WIB`, etc.) and virtual platforms (`Zoom`/`Google Meet`/`WebVTT`), and generates a descriptive title from the meeting opening when the LLM title is too short.
   * **Matters Discussed (Section 2):** Chronological topic segmentation, neutral heading normalization, heading-echo removal, task/closing leakage prevention, and formal third-person Bahasa Melayu conversion without dangling pronouns (`Pihaknya`).
   * **Meeting Decisions (Section 3):** Preserves the distinction between *pending approval* vs. *approved* items, excludes external-party status statements (`akaun/pelanggan yang bersetuju`), captures internal policy prohibitions (`supaya tidak ... tanpa kelulusan`, `tidak dibenarkan ... tanpa kelulusan`, `had maksimum ... tanpa kelulusan`) and chairperson confirmations (`Setuju.`), and corrects inverted numeric comparisons (`ke bawah` vs. `melebihi`).
   * **Follow-Up Actions (Section 4):** Sentence-boundary splitting (prevents topic-transition questions from leaking into task cells), passive-voice protection (`akan dikongsikan`/`akan dihantar` are not truncated into single words), minimum 4-word task validation, named-assignee delegation override, delegation + confirmation merging prioritizing complete active phrases with the most specific target date, and relative deadline grounding (`minggu depan`, `minggu hadapan`, `bulan depan`, `esok`, `lusa`, `hujung minggu ini`, `akhir bulan`).
4. **Dual-Format Export (DBP / SV / JPA / MAMPU Standard):**
   * **Official PDF (`ReportLab`):** Thread-safe (`make_numbered_canvas`), dynamic running headers/footers, hierarchical numbering (`1.1`, `2.1.1`, `3.1`), 4-column follow-up action table, and `keepWithNext`/`KeepTogether` pagination.
   * **Editable Word (`.docx`) (`python-docx`):** Ready for direct secretariat review and editing before official distribution.

### 4GB VRAM GPU Optimization (RTX 3050 + `qwen3:4b`)
* **Zero Idle GPU Preloading:** Both `ai-service/main.py` and `services/asr-tools/python/persistent_worker.py` use strict lazy-loading for Whisper (`turbo` / `small`). Uploading `.vtt` files consumes **0 MiB** of PyTorch/ASR VRAM.
* **Strict VRAM Handoff (ASR ↔ Ollama):**
  1. Before loading Whisper on CUDA for an audio file, the service unloads Ollama (`POST /api/generate` with `"keep_alive": 0`).
  2. Immediately after transcription completes (inside a `finally:` block), Whisper is unloaded (`del model`, `gc.collect()`, `torch.cuda.empty_cache()`) so the full ~4GB VRAM is free before `generate_meeting_minutes_via_ollama()`.
* **Recommended Environment Settings (4GB VRAM):**
  ```powershell
  # Required for RTX 3050 4GB so qwen3:4b-instruct-2507-q4_K_M runs 100% on GPU (not CPU)
  $env:OLLAMA_NUM_PARALLEL = "1"
  $env:OLLAMA_CONTEXT_LENGTH = "4096"
  $env:OLLAMA_FLASH_ATTENTION = "1"
  $env:OLLAMA_KV_CACHE_TYPE = "q4_0"
  ```
* **Observed Throughput (100% GPU on RTX 3050):** ~**20s – 90s** per meeting (**8.6× – 11.0×** faster than CPU execution).

### Anti-Hallucination, Strict 5W1H Actions & Loopback Security
* **Indexed Quote Grounding (`ai-service/grounding.py`):** Every decision (Section 3) and follow-up action (Section 4) must include a `line_id` (`[L001]`, ...) and verbatim `quote`. Items are deterministically rejected if `line_id` does not exist, the quote does not match (`>= 0.85` token-overlap fallback), it contains hallucinated figures, refers to already-completed past work (`sudah menukar`, `telah disiapkan`), or repeats an already-answered question.
* **5W1H Follow-Up Actions:** `SEC4_JSON_SCHEMA` extracts core fields (`who`, `what`, `when`) and optional context fields (`where`, `how`, `why`) grounded against the cited line and ±1 adjacent line from the same speaker — ungrounded optional fields are cleared (`""`) without dropping valid actions, and merged into a single formal Bahasa Melayu sentence in the standard 4-column table.
* **Automatic `Semakan 5W1H` Reminder:** Whenever any action item contains `"Tidak dinyatakan"` for its assignee (`who`) or target date (`when`), the engine automatically appends a `Semakan 5W1H` reminder under `PERKARA UNTUK PENGESAHAN SEBELUM EDARAN RASMI` listing the relevant `Bil.` numbers.
* **Quick-Fill 5W1H Side Panel (Agent 2 Minutes Only):** Inside the A2UI Canvas **PDF Preview** drawer (`ai-service/static/a2ui-canvas.js`), Agent 2 minutes jobs (`mode: "minutes"`) automatically surface a collapsible bilingual (`EN | BM`) **Quick-Fill 5W1H** panel above the PDF preview iframe (resolved via `GET /api/v1/canvas/{job_id}/surface` or fallback `GET /api/v1/canvas/by-pdf/{pdf_filename}`). Users can fill missing `What/When/Where/Who` metadata and Section 4 assignees/deadlines with real-time XSS-safe `.textContent` preview, then click **Apply & Regenerate PDF/DOCX** (`POST /api/v1/canvas/{job_id}/action` with `apply_quick_fill_5w1h`) to deterministically sanitize inputs, update/clear `Semakan 5W1H`, regenerate both PDF and `.docx` files without re-running the LLM, and cache-bust reload the PDF preview. Agent 1 (`Audio to VTT`) remains strictly in VTT + Speaker Mapping + RSI mode.
* **Loopback-Only Host Enforcement:** `validate_ollama_host()` restricts `OLLAMA_HOST` / `OLLAMA_BASE_URL` to loopback addresses (`127.0.0.1`, `localhost`, `::1`) to prevent accidental leakage of meeting data, unless explicitly overridden via `OLLAMA_ALLOW_NON_LOOPBACK=true`.

### Hybrid Architecture: RSL (Recursive Self-Learning) ↔ RSI (Recursive Self-Improvement)
To continuously improve transcription and minutes quality **without fine-tuning model weights or exceeding the 4GB VRAM ceiling**, the suite coordinates two complementary, fail-open feedback loops across `:8000`, `:8001`, and `:8002`:
* **RSI Loop (`rsi-service`, `:8002`) — Autonomous Rule, Regression & Threshold Governance:**
  * **Auto-Growing Golden Set:** Clean, conflict-free sentences from user-saved VTTs are automatically promoted into `golden_set` (`source_type='auto_learned'`, capped at **5/session** and **20/day**) after passing `ProtectedSpanMasker` + Malaysian phone/account/URL/`RM` PII and prompt-injection (`{}<>[]`) filters, plus exact & normalized deduplication.
  * **Self-Tuning Context Threshold:** For context-gated rules (`requires_context=1`), `POST /api/v1/rsi/feedback` automatically raises `context_threshold` (`+0.05`, ceiling `0.95`) on `reject` and lowers it slightly (`-0.02`, floor `0.55`) on `accept`, logging every adjustment in `rsi_telemetry`.
  * **Active Whisper Glossary & Telemetry APIs:** `GET /api/v1/rsi/whisper-glossary` serves prioritized, sanitized `verified` terms (`≤ 400` chars); `POST /api/v1/rsi/telemetry` and `GET /api/v1/rsi/stats` track `auto_golden_count`, `threshold_tuning_count`, `grounding_blocked_total` (`grounding_breakdown`), and `edit_rate_trend_pct`.
* **RSL Loop (`ai-service` `:8000`, `nextcloud-rag-service` `:8001`, `persistent_worker.py`) — Context & Parameter Adaptation:**
  * **Auto-Normalize VTT via RSI (`ENABLE_RSI_AUTO_NORMALIZE`):** Every `POST /api/v1/tools/transcribe-to-vtt` run (both `external_api` and `local_whisper`, plus `transcribe_vtt` retries) automatically passes raw WebVTT through `:8002/api/v1/rsi/normalize` (*fail-open*, timeout `≤ 2.5s`) before saving `.vtt`, uploading to Nextcloud, and syncing cues to the A2UI Canvas — preserving timestamps and `Speaker_1:` / `<v Speaker>` labels while logging `[RSI Auto-Normalize] applied X rules`.
  * **Dynamic Whisper Initial Prompt:** Both local `faster-whisper` and `services/asr-tools/python/persistent_worker.py` pull active `verified` terms from `:8002/api/v1/rsi/whisper-glossary` (*fail-open*, timeout `≤ 1.5s`) and merge them into `WHISPER_INITIAL_PROMPT`, strictly capped at **450 characters** (~224 Whisper tokens).
  * **Dynamic Few-Shot Style Memory (`minutes_style_fewshot`):** Stored in an isolated ChromaDB collection in `nextcloud-rag-service` (`:8001`, separate from `nextcloud_minit_mesyuarat`) via `POST /api/v1/style-memory/learn` & `/retrieve` with PII/injection filtering. Injected into Ollama's **shared 3-call prefix** (`hint_block`) to preserve KV-cache reuse, and automatically skipped whenever estimated prompt + transcript tokens exceed **2,800 tokens** (`OLLAMA_NUM_CTX=4096`).
  * **Closed-Loop DOCX Feedback:** `POST /api/v1/minutes/finalize-feedback` accepts human-edited final `.docx` files (strict `.docx` extension + **10MB** max size validation) to feed terminology diffs to `:8002/api/v1/rsi/learn` and clean style excerpts to `:8001/api/v1/style-memory/learn` (*fail-open*).
  * **Grounding & Edit-Rate Telemetry:** `grounding.py` records hallucination rejections (`rejected_numbers`, `rejected_past_work`, `rejected_ungrounded_quotes`, `rejected_deadlines`) and A2UI Canvas reports cue-level edit rates (`edited_cues / total_cues`, guarded against `total_cues === 0`), surfaced in 4 live proof KPI cards inside the RSI drawer.

---

## 📁 5. Directory Structure

```text
AI Minute Meeting pdf/
├── ai-service/                        # AI Microservice (FastAPI, Whisper, Ollama, PDF & DOCX)
│   ├── main.py                        # Core API, 5W1H JSON schemas, 3-call Ollama & normalize_sv_minutes_pipeline()
│   ├── grounding.py                   # [L001] line indexer, quote/number/deadline/5W1H grounding & loopback guard
│   ├── minutes_core.py                # Core deterministic utilities (backed by Rust PyO3 bridge)
│   ├── canvas_a2ui.py                 # A2UI Canvas job store & surface builder (VTT <-> JSON cues)
│   ├── governance_config.py           # Multi-department RBAC (GLOBAL/BA_SA/QA/PM/DEV), use-case matrix, redaction rules & audit trail
│   ├── template_manager.py            # Custom .docx template vault, department scoping, SQLite registry & cached PDF/PNG previews
│   ├── template_renderer.py           # Bilingual (BM/EN) Jinja2 .docx renderer, unmapped-var guardrail & OOXML pagination polish
│   ├── generic_template_engine.py     # Generic Dynamic Template Engine (Jinja2 AST introspection, preset/custom prompts, flexible ingestion)
│   ├── pdf_redactor.py                # CPU-only PyMuPDF True PDF Redaction engine (Malaysian PII + custom rules)
│   ├── static/a2ui-canvas.js          # Bilingual (EN/BM) A2UI Canvas & AI Queue UI for LibreChat
│   ├── static/governance-hub.js       # Native LibreChat Admin & HOD Hub (rail icon, RBAC, Use-Case Matrix, Redaction & Template Vault)
│   ├── static/template-picker.js      # Agent 3-only floating Template Picker Bar above LibreChat chatbox
│   ├── pdf_generator.py               # Official SV-standard PDF generator (ReportLab, thread-safe)
│   ├── docx_generator.py              # Editable Word (.docx) generator (python-docx)
│   ├── requirements.txt               # Python dependencies
│   ├── .env.example                   # Environment configuration template
│   ├── start.bat / start_rust.bat     # Quick launcher for AI Microservice
│   ├── generated_pdfs/                # Generated PDF output directory
│   └── generated_docs/                # Generated Word (.docx) output directory
├── backend/                           # PHP API server (UniServerZ / Apache / MySQL)
│   ├── api/                           # PHP REST API endpoints (upload, meetings, meeting_detail, update_action_item, health)
│   ├── config/                        # PDO MySQL & CORS configuration
│   ├── services/                      # AIServiceClient, VttParser & JsonTranscriptParser
│   └── database/                      # MySQL schema scripts
├── test_production_verification.py    # 76 production unit & integration tests (5W1H grounding, anti-hallucination, security, API)
├── test_stress_audit_fixes.py         # 22 targeted regression tests for 1-hour meeting stress audit (time-dot splitting, negation preservation, past-work/chronology rejection, comma-less/honorific/kamu delegation, undecided PICs, LaTeX & DBP sweep)
├── test_adversarial_domains.py        # 4 unseen-domain adversarial tests (Academic, Legal, Daily Standup, DevOps Manglish)
├── test_remediation_verification.py   # 9 remediation & security verification tests (safe DOM, URL sanitization, RAG resilience)
├── test_speaker_mapping.py            # 8 Speaker Mapping & Bulk Rename tests (VTT sanitization, role tags, RSI isolation, chair_label)
├── test_quick_fill_5w1h.py            # 4 Quick-Fill 5W1H tests (Agent 1 isolation, by-pdf lookup, XSS sanitization, PDF/DOCX regen, EN/BM parity)
├── test_agent3_template_picker.py     # Agent 3 Template Picker tests (public/selection RBAC, precedence, scope isolation, deleted fallback)
├── test_rbac_phase1.py                # Multi-department RBAC, shared template visibility, bulk enrolment & use-case matrix tests
├── test_generic_template_engine.py    # Generic Dynamic Template Engine tests (AST introspection, nested loops, DBP/RSI fail-open)
├── test_pdf_redactor.py               # True PDF Redaction tests (MyKad/bank/phone/email/address scrubbing, RBAC & path-traversal guards)
├── nextcloud-rag-service/tests/       # Department-scoped RAG+ semantic archive & ChromaDB isolation tests (`test_rag_department_scoping.py`)
├── tests/
│   ├── run_meeting_audit.py           # Automated E2E Meeting Audit Suite (hallucination, format, RAG isolation, latency, webhook mock)
│   └── audit_report.md                # Generated Markdown audit report & evidence summary
├── Jalankan_PLAUD.bat / _RUST.bat     # Master Fast Launcher (AI Microservice + LibreChat)
└── README.md                          # Main project documentation
```

---

## ⚡ 6. Quick Start

### System Requirements
* **OS:** Windows 10 / 11 (64-bit)
* **Python:** 3.10+ (virtual environment available at `ai-service/venv`)
* **Ollama:** Ensure the `qwen3:4b-instruct-2507-q4_K_M` model is pulled:
  ```bash
  ollama pull qwen3:4b-instruct-2507-q4_K_M
  ```
* **GPU (Recommended):** NVIDIA GPU with 4GB+ VRAM (CUDA) for full speed, or CPU (`int8`).

### Running the AI Microservice
1. Double-click `ai-service/start.bat` (or run `Jalankan_PLAUD.bat` / `Jalankan_PLAUD_RUST.bat` for the full stack with LibreChat).
2. Access the service at:
   * **API Base:** `http://localhost:8000`
   * **Swagger UI:** `http://localhost:8000/docs`
   * **OpenAPI Schema:** `http://localhost:8000/openapi.json`
   * **Health Check:** `http://localhost:8000/health`

---

## 🔌 7. Core REST API Endpoint Reference

| Method | Endpoint Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/tools/process-meeting` | **Primary LibreChat Tool:** Processes audio/video/transcript files, generates structured minutes, and exports PDF & Word files. |
| `GET` | `/api/v1/tools/list-meetings` | Lists recently uploaded meeting files ordered by latest timestamp/attachment. |
| `POST` | `/api/v1/tools/generate-pdf` | Generates a PDF directly from a structured JSON minutes payload. |
| `POST` | `/api/v1/tools/generate-docx` | Generates a Word (`.docx`) file directly from a structured JSON minutes payload. |
| `GET` | `/api/v1/pdf/{filename}` | Downloads or previews a generated PDF file. |
| `GET` | `/api/v1/docx/{filename}` | Downloads a generated Word (`.docx`) file. |
| `GET` | `/api/v1/vtt/{filename}` | Downloads a generated or edited WebVTT (`.vtt`) file. |
| `GET` | `/api/v1/canvas/{job_id}/surface` | Loads the A2UI Canvas surface (VTT cues for Agent 1; `mode: "minutes"` + `minutes_data` for Agent 2). |
| `GET` | `/api/v1/canvas/by-pdf/{pdf_filename}` | Resolves an Agent 2 minutes Canvas surface (`job_id` + `minutes_data`) from its generated PDF filename for the PDF Preview drawer. |
| `POST` | `/api/v1/canvas/{job_id}/action` | Executes Canvas actions: `save_vtt_nextcloud`, `generate_minutes`, `switch_mode`, and `apply_quick_fill_5w1h` (deterministic 5W1H update + PDF/DOCX regeneration). |
| `POST` | `/api/v1/process-audio` | Direct `multipart/form-data` audio upload for transcription & summarization. |
| `POST` | `/api/v1/summarize-text` | Generates structured minutes directly from raw transcript text. |
| `POST` | `/api/v1/minutes/finalize-feedback` | **Closed-Loop DOCX:** Validates final `.docx` (≤ 10MB), sends term diffs to `rsi-service` (`:8002`) and clean style excerpts to `nextcloud-rag-service` (`:8001`). |
| `GET` | `(:8002) /api/v1/rsi/whisper-glossary` | Returns prioritized, sanitized `verified` RSI terms (`≤ 400` chars) for dynamic Whisper `initial_prompt` injection. |
| `POST` | `(:8002) /api/v1/rsi/telemetry` | Records `grounding_stats`, `canvas_edit_rate`, and `threshold_tune` telemetry events (aggregated in `GET /api/v1/rsi/stats`). |
| `POST` | `(:8001) /api/v1/rag/search-references` | Lightweight semantic search for past meeting minutes references in `nextcloud_minit_mesyuarat` (excluding the current document). |
| `POST` | `(:8001) /api/v1/style-memory/learn` | Stores PII-filtered minutes style examples in the isolated `minutes_style_fewshot` ChromaDB collection. |
| `POST` | `(:8001) /api/v1/style-memory/retrieve` | Retrieves 1–2 closest style examples from `minutes_style_fewshot` for KV-cache-safe Ollama Dynamic Few-Shot. |
| `GET` | `/api/v1/governance/me` | Resolves LibreChat user identity (`X-2enAI-Email` / `X-2enAI-LibreChat-Role`) into effective role (`admin` / `hod` / `staff`) and `can_access_hub` flag. |
| `GET` / `PUT` | `/api/v1/governance/config` | Reads or atomically updates `ai_config`, RBAC `permissions`, and `email_enrolments` (Admin-only on `PUT`, append-only audit log). |
| `POST` / `DELETE` | `/api/v1/governance/enrolments` | Admin-only management of enrolled `admin` / `hod` / `staff` LibreChat emails & department assignments (plus `POST /api/v1/governance/enrolments/bulk`). |
| `GET` | `/api/v1/governance/audit` | Returns the latest 30 governance & template vault audit trail entries (`governance_audit.jsonl`). |
| `GET` / `PUT` | `/api/v1/redaction/rules` | Reads or updates built-in Malaysian PII redaction toggles (`mykad_ic`, `bank_account`, `phone_my`, `email`, `address_my`) and custom rules (Admin & HOD QA only on `PUT`). |
| `POST` | `/api/v1/tools/redact-pdf` | **True PDF Redaction Tool (0 VRAM):** Permanently scrubs matched PII/custom patterns from uploaded PDF text streams via PyMuPDF (`garbage=4, deflate=True`). |
| `POST` | `/api/v1/canvas/rag-ingest` | Bridges A2UI Canvas / LibreChat uploads into the department-scoped `nextcloud-rag-service` semantic archive. |
| `POST` | `(:8001) /api/v1/rag/ingest` | Ingests documents into the caller's department-scoped ChromaDB archive (enforces JWT/identity RBAC & `rag_plus` use-case flag; paired with `DELETE /api/v1/rag/documents/{filename}`). |
| `GET` | `/api/v1/templates/public` | Read-only department-scoped template list (`staff`, `hod`, `admin`) plus the caller's resolved `active_template_id` for Agent 3 (`Template Builder`). |
| `POST` | `/api/v1/templates/active-selection` | Saves the caller's active `.docx` template selection (`X-2enAI-Email`, `agent_scope="agent_3"`) for deterministic backend binding. |
| `POST` | `/api/v1/tools/generate-with-template` | **Agent 3 (`Template Builder`) Tool:** Generates PDF & Word (`.docx`) documents via Route A (SV/DBP Minutes) or Route B (Generic Dynamic Template Engine for arbitrary departmental `.docx` templates). |
| `PATCH` | `/api/v1/templates/{id}/metadata` | Updates template department sharing, use-case preset, and custom `system_prompt` override (enforces department RBAC). |
| `POST` | `/api/v1/templates/upload` | Uploads a `.docx` Jinja2 template (≤ 15MB, ZIP validation), extracts `{{ variables }}`, and caches PDF + page-1 PNG thumbnail. |
| `POST` | `/api/v1/templates/{id}/set-default` | Sets a custom (or built-in) template as the active default and syncs `ai_config.default_template_id`. |
| `GET` | `/api/v1/templates/{id}/preview.pdf` | Serves cached inline PDF preview (`Content-Disposition: inline`, Word COM lock + ReportLab fallback). |
| `GET` | `/api/v1/templates/{id}/preview.png` | Serves cached page-1 PNG thumbnail for Brick View (never triggers Word COM on grid render). |
| `GET` | `/api/v1/templates/{id}/preview-meta` | Returns template metadata, detected `fields_schema`, preview URLs, and `.docx` download URL. |
| `GET` | `/health` | Health check for Whisper, Ollama, and document generators. |

---

## 📑 8. Official Minutes Document Structure (DBP / SV / JPA / MAMPU Standard)

* **Letterhead & Running Header:** `<TAJUK MESYUARAT> | DRAF MINIT`
* **Metadata Table:** Tarikh / Masa, Tempat / Platform, Pengerusi / Kehadiran, Fokus Mesyuarat
* **Basis of Preparation (`Asas Penyediaan`):** Accuracy verification note based on the recorded transcript
* **1. Ucapan Pengerusi dan Tujuan Mesyuarat:** Hierarchical numbering `1.1`, `1.2` (formal third-person prose)
* **2. Perkara-Perkara Dibincangkan:** Chronological topics `2.1`, `2.2` with factual sub-points `2.1.1`, `2.1.2`
* **3. Status Keputusan dan Perakuan Mesyuarat:** Policy resolutions, targets, and approvals `3.1`, `3.2`
* **4. Tindakan Susulan:** Official 4-column table (`Bil.`, `Tindakan / Perkara`, `Pihak berkaitan*`, `Sasaran / Status`)
* **5. Penutup & Catatan Pengesahan Sebelum Edaran:** Formal closing and pre-distribution verification notes (including `Semakan 5W1H` when applicable)
* **Running Footer:** `Draf berdasarkan transkrip • Muka surat X`

---

## ✅ 9. Automated Testing & Quality Verification

This repository includes an automated verification suite covering **137 unit, integration, stress-audit, adversarial, remediation, speaker-mapping, Quick-Fill 5W1H, Agent 3 Template Picker, corporate-readiness, and RSL ↔ RSI tests (137/137 passing, 100%)** plus **9/9 live End-to-End verification tests passing** across `:8000`, `:8001`, `:8002`, and `:3080`:
* **126 Core Regression, Stress-Audit & Corporate-Readiness Tests (`RUST_ANYTHING_MODE=old` & `new`):** `test_production_verification.py` (76) + `test_stress_audit_fixes.py` (22) + `test_adversarial_domains.py` (4) + `test_remediation_verification.py` (9) + `test_speaker_mapping.py` (8) + `test_quick_fill_5w1h.py` (4) + `test_agent3_template_picker.py` (3) — **126/126 passing** (100% Python ↔ Rust PyO3 parity verified via `rust-anything diff` & `rust-anything gate`: `minutes-core-rs` **4475/4475**, `topic-actions-rs` **2661/2661**, `dialogue-pronouns-rs` **1290/1290**).
* **11 RSL ↔ RSI Phase 4 Tests:** `rsi-service/tests/test_rsl_rsi_phase4.py` (5) + `ai-service/tests/test_rsl_integration.py` (5) + `nextcloud-rag-service/tests/test_style_memory.py` (1) — **11/11 passing**.
* **9 Live End-to-End Verification Checks:** Verified live across `ai-service` (`:8000`), `nextcloud-rag-service` (`:8001`), `rsi-service` (`:8002`), and LibreChat A2UI Canvas (`:3080`) with 0 console errors, 0 failed network requests, and 0 data pollution.

```powershell
# Python syntax verification
.\ai-service\venv\Scripts\python.exe -m py_compile ai-service/main.py ai-service/grounding.py ai-service/minutes_core.py ai-service/dialogue_pronouns.py ai-service/topic_actions.py ai-service/pdf_generator.py ai-service/docx_generator.py rsi-service/main.py rsi-service/database.py rsi-service/engine.py nextcloud-rag-service/app.py nextcloud-rag-service/rag_engine.py services/asr-tools/python/persistent_worker.py

# Run all 126 core regression & stress-audit tests (both Python & Rust PyO3 modes)
.\ai-service\venv\Scripts\python.exe -m unittest test_stress_audit_fixes.py test_agent3_template_picker.py test_quick_fill_5w1h.py test_speaker_mapping.py test_production_verification.py test_adversarial_domains.py test_remediation_verification.py -v

# Run Phase 4 RSL <-> RSI tests
.\rsi-service\.venv\Scripts\python.exe -m pytest rsi-service\tests\test_rsl_rsi_phase4.py -v

# Run Automated E2E Meeting-Minutes Audit Suite (hallucination, format, RAG isolation, latency & webhook mock)
.\ai-service\venv\Scripts\python.exe tests\run_meeting_audit.py

# Run targeted E2E regression on specific transcript files
.\ai-service\venv\Scripts\python.exe tests\run_meeting_audit.py --files meeting_38_client_kickoff.vtt edge_02_contradiction_correction_budget_pic.vtt edge_07_boundary_very_long_chunking.vtt
```

### Verified Test Scope (112/112 Automated + 9/9 Live E2E Passing)
* **Quote & 5W1H Grounding (Tacet-Inspired):** Hallucination-injection tests confirm 100% rejection of fabricated decisions, false actions citing real `line_id`s, hallucinated figures (e.g., `2GB`), invented deadlines, completed past work (`sudah menukar`), answered questions, stripping of ungrounded optional 5W1H fields (`where`/`how`/`why`), and automatic `Semakan 5W1H` note generation.
* **Host Security & 4GB VRAM Guardrails:** Tests loopback-only `OLLAMA_HOST` enforcement, 4GB-safe `num_ctx` limits, and Whisper lazy-loading with zero GPU overhead for `.vtt` files.
* **Zero Benchmark Overfitting:** Source-code scan verifies no hardcoded domain keywords/names, paired with adversarial tests across 4 unseen domains (Academic, Legal, Daily Standup, DevOps Manglish).
* **Grounding & Anti-Hallucination:** Blocks fabricated dates/timezones/platforms/attendees, runs global `<PLACEHOLDER>` sweeps, fixes inverted numeric comparisons (`ke bawah` vs. `melebihi`), and preserves *pending approval* statuses.
* **Title & Sections 2, 3, 4 Accuracy:** Prevents duplicated titles (`MESYUARAT MESYUARAT`) + opening-purpose fallback, chronological topic segmentation, external-party `"bersetuju"` exclusion, policy prohibition + `"Setuju."` capture, dangling `"Pihaknya"` cleanup, multi-sentence splitting + relative deadlines (`minggu depan`, `lusa`, `akhir bulan`), and passive-voice protection (`akan dikongsikan`) + active delegation merge priority.
* **Security & Concurrency:** Path traversal blocking (HTTP 403), thread-safe ReportLab `NumberedCanvas` isolation, truncated JSON repair, non-blocking Whisper transcription, and full FastAPI endpoint contract verification.

---

## 📝 10. Recent Changelog (v2.6.1)

### v2.6.1 — Agent 2 1-Hour Meeting Stress-Audit Hardening (Rounds 1–4)
* **Sentence Splitting & Closing Guards (`minutes_core.py` + `minutes-core-rs`, `main.py`, `grounding.py`):**
  * Added numeric/time-dot protection (`jam 8.00`, `10.00`, `RM 0.50`, `99.9`) in Python and Rust `split_sentences()` and numeric-dot-safe clause scanners.
  * Broadened `_ADJOURNMENT_PAT` to block adjournment lines (`Mesyuarat pasca-mortem ditangguhkan...`, `Taklimat penutupan audit ditangguhkan...`, `mesyuarat pasukan tamat...`) from Sections 2 and 3, and isolated post-comma closing clauses so rehearsal dates never bleed into Section 5 or document titles.
* **Section 3 Negation & Pending-Approval Grounding (`main.py`, `grounding.py`):**
  * Switched Section 3 decision extraction to full-sentence capture so negations (`tidak boleh diluluskan hari ini...`) are never sliced or inverted into false approvals.
  * Replaced loose transcript-wide `(tertakluk kepada kelulusan bajet)` suffixes with local turn-window pending-approval checks preserving actual approving bodies (`CFO`, `Lembaga Pengarah`, `Jawatankuasa Eksekutif`, `Sumber Manusia`) and suppressing redundant suffixes when `kelulusan` or `ditentukan oleh` is already present.
* **Section 4 (5W1H) Anti-Hallucination & Delegation Accuracy (`grounding.py`, `topic_actions.py` + `topic-actions-rs`, `main.py`):**
  * Added final-gate rejection of past chronology (`Pada jam X.XX`), standalone clock-time deadlines, bare floor-handoffs (`Bentangkan slaid...`), completed past-work (`sudah/telah <active verb>` & dates `< meeting_date`), and `< 4`-word tasks after `clean_doc_action_task`.
  * Added comma-less, honorific, and second-person (`kamu`) delegation overrides with chair/assignee confirmation merging, undecided-PIC preservation (`Tidak dinyatakan` → `Semakan 5W1H`), full-transcript explicit calendar-date commitment recovery (including intervening adverbs like `saya sendiri akan` and passive `akan dikongsikan`), and speaker-accurate `saya` normalization.
* **Global LaTeX, DBP & PDF/DOCX Polish (`minutes_core.py` + `minutes-core-rs`, `dialogue_pronouns.py` + `dialogue-pronouns-rs`, `main.py`, `pdf_generator.py`, `docx_generator.py`):**
  * Added defense-in-depth `$...$` LaTeX stripping (`$UTC+8$` → `UTC+8`) across `minutes_core`, `main.py`, `pdf_generator.py`, and `docx_generator.py` with enforced trailing periods on Section 2 bullets.
  * Expanded DBP/typo mappings (`pukul`→`jam` in Section 5, `menyederhanakan`→`mempermudah`, `diperkirakan`→`dijangkakan`, `KESETUJUAN`→`Persetujuan`, `Mengperbetulkan`→`Memperbetulkan`, `Sedikan`→`Sediakan`, `dimahami`→`difahami`, `dipuktamadkan`→`dimuktamadkan`), trimmed dangling auxiliary/1-word Section 2 headings, and added `splitInRow=0`, empty-row filtering, and Section 5 `KeepTogether` in ReportLab PDFs.
* **10-Meeting (~1-Hour `.vtt`) Live Stress Audit Result:** Improved from baseline D/C average to **10/10 B+ to A** (8/10 A- to A), zero negation inversions, zero false zero-action fabrications, and 100% Python ↔ Rust PyO3 parity.

### v2.6 — Agent 3 (`Template Builder`) Template Picker Bar, Active Selection Binding & Jinja2 OOXML Renderer
* **Agent 3-Only Floating Template Picker Bar (`ai-service/static/template-picker.js`):**
  * Automatically mounts above the LibreChat chatbox exclusively when Agent 3 (`Template Builder`) is active (hidden on Agent 1 and Agent 2).
  * Displays the available Template Vault `.docx` templates via `GET /api/v1/templates/public` and persists user selection via `POST /api/v1/templates/active-selection`.
* **Deterministic Backend Active Selection Binding (`template_manager.py`, `main.py`):**
  * Persists per-user template bindings in SQLite (`user_template_selections`) with a 5-step fallback chain (explicit `template_id` → user's `agent_3` active selection → `ai_config.default_template_id` → latest active custom template → built-in SV/DBP default) and automatic fallback when a previously selected template is deleted.
* **Bilingual (BM/EN) Jinja2 Renderer & Word OOXML Pagination Polish (`template_renderer.py`):**
  * Maps structured minutes to bilingual BM/EN Jinja2 template variables with an unmapped-variable guardrail and strict chairperson extraction.
  * Applies Word OOXML pagination polish (`w:cantSplit` on table rows, `w:tblHeader` on repeating headers, and `keep_with_next` on section headings) for clean PDF/DOCX page breaks.
* **Synced PDF Preview Drawer Dropdown (`ai-service/static/a2ui-canvas.js`):**
  * Synchronizes the active template selection dropdown inside the A2UI Canvas PDF Preview drawer with the Agent 3 Template Picker Bar.

### v2.5 — Corporate-Readiness Grounding, Malaysian BM (DBP) & PDF Rendering Polish
* **Context-Aware Pronoun & Casual/Manglish Cleanup (`dialogue_pronouns.py` + `dialogue-pronouns-rs`):**
  * Removed blind global `"kita"` → `"syarikat"` substitution (eliminating `"syarikat mulakan"`, `"syarikat nak"`, `"syarikat jumpa"`).
  * Formalizes leaked casual/Manglish fillers (`aduh`, `thanks sebab join`, `good job everyone`, `idea mantap`, `jugak`, `petang ni`, `kau`, `dah boleh`) across bullets and finalized Section 4 action cells while preserving technical terms (`Swagger`, `Figma`, `seeder script`).
* **Strict Grounding & Anti-Hallucination Hardening (`grounding.py`, `main.py`):**
  * **Opening-Turn Metadata Date & Location Guard:** Restricts `Tarikh / Masa` extraction to opening turns (`[L001]`–`[L003]`) or explicit meeting-opening phrasing; rejects meeting/series IDs (`Meeting 40`, `Siri 39`) from `Tempat / Platform`.
  * **Fabricated / Wrong Weekday & Calendar Date Sanitizers (`sanitize_ungrounded_weekdays`, `sanitize_ungrounded_dates`):** Strips ungrounded or calendar-contradicting weekday prefixes and strips/replaces ungrounded `DD Month [YYYY]` dates in `keputusan_mesyuarat` and `tindakan_susulan` (matching both `DD Month` and US-format `Month DD` in BM/EN).
  * **Deterministic Superseded-PIC Filter (`filter_superseded_pic_actions`):** Detects explicit BM/EN PIC reassignments (`serahkan tugas PIC kepada`, `tukar PIC kepada`, `dilantik sebagai PIC baharu`, `ambil alih daripada`, `reassign to`, `hand over to`) and drops/reassigns superseded PIC rows so only the final agreed PIC remains.
  * **Automated E2E Meeting Audit Suite (`tests/run_meeting_audit.py`):** End-to-end audit runner validating transcript parsing, LLM summarization, PDF/DOCX integrity (0 Markdown/`<think>` leaks), money/date/PIC/zero-action grounding, isolated ChromaDB RAG cross-meeting isolation, stage latency, and dry-run Slack/webhook error handling across 52 dummy & stress-test transcripts.
  * **Institutional Entity Neutralization & Opening Agenda Gate:** Neutralizes ungrounded `"Kerajaan"` / `"Kementerian"` / `"pihak berkuasa"` / `"Parlimen"` → `"pihak berkenaan"` and blocks opening agenda statements (`Agenda utama kita hari ini...`) from leaking into Section 3 decisions.
  * **Section 4 Delegation, Floor-Cue Filter, Date Backfill & PIC Deduplication:** Supports vocative/cross-sentence delegation (`[Nama B], sila ...` and `... [Nama B]. Sila ...`), drops pure need/request statements and live in-meeting floor handoffs (`sila bentangkan ...`), backfills explicit calendar dates from cited `line_id`s, and merges duplicate `"Tidak dinyatakan"` rows into matching named-PIC rows.
* **Malaysian BM (DBP), LaTeX Sanitization, Title Numbers & PDF Table `NOSPLIT` (`minutes_core.py` + `minutes-core-rs`, `pdf_generator.py`, `docx_generator.py`):**
  * Enforces DBP terms (`resmi`→`rasmi`, `kebijakan`→`dasar`, `tata letak`→`susun atur`, `disederhanakan`→`dipermudah`, `pukul`→`jam`), fixes `MINAT MESYUARAT` → `MINIT MESYUARAT`, filters noisy/Indonesian examples from `ENABLE_RSL_STYLE_MEMORY`, preserves trailing series numbers (`SIRI 36`), strips inline LaTeX `$...$` wrappers (`$UTC+8$` → `UTC+8`) without affecting `RM`/USD currency, and configures `Table(..., splitByRow=1)` with row-level `NOSPLIT` to eliminate orphan PDF rows.
* **RAG Reference Search, RSI Glossary Priority & Launcher Hardening (`nextcloud-rag-service`, `rsi-service`, `.bat`):**
  * Added `POST (:8001) /api/v1/rag/search-references` for lightweight semantic lookup of past meeting minutes references in `nextcloud_minit_mesyuarat` while excluding the active document.
  * Updated `GET (:8002) /api/v1/rsi/whisper-glossary` to prioritize `learned` and `manual` verified rules ahead of seed rules.
  * Hardened `Jalankan_PLAUD_RUST.bat` and `ai-service/start_rust.bat` with automatic zombie-socket/stale-process cleanup on ports `8000` & `8001` and strict `curl -fsS` health checks.

### v2.4 — Hybrid RSL ↔ RSI Architecture, A2UI Speaker Mapping & RSI 2-Step Safe Delete
* **A2UI Canvas — Speaker Mapping & Bulk Rename (`ai-service/static/a2ui-canvas.js`):**
  * Pinned waveform audio player with **`▶ Play Sample`** per speaker (graceful *audio-less mode* when no audio file is attached).
  * **Bulk Rename**, role tagging (`Pengerusi`, `Setiausaha`, etc.), **Merge** 2 speakers into one, **Undo Rename** history (`speakerUndoStack`), and per-cue speaker reassignment (`+ New speaker...`).
  * Strict VTT delimiter sanitization (strips `:`, `<`, `>`, and newlines) and full isolation from the RSI text engine (`Normalize (RSI)` never mutates `cue.speaker`), with complete bilingual `EN | BM` labels.
* **A2UI Canvas — RSI 2-Step Safe Delete + Inline Undo Bar:**
  * Inline 2-step delete confirmation (`Delete` → `Confirm?` / `Cancel`) across both `Rules` and `Golden Set` tabs with 5-second auto-reset, `Escape` key cancellation, single-active-confirm enforcement, and in-flight guard (zero modal pop-ups, zero scroll jumps).
  * 8-second inline notice + 1-click **`Undo`** bar that restores deleted records via `POST /api/v1/rsi/...` without losing their original status.
* **Hybrid RSL ↔ RSI Engine & Proof Dashboard:**
  * Added Auto-Growing Golden Set, Self-Tuning Context Threshold, `GET /api/v1/rsi/whisper-glossary`, `POST /api/v1/rsi/telemetry`, isolated `minutes_style_fewshot` ChromaDB style memory, KV-cache-safe Ollama Dynamic Few-Shot, Closed-Loop `.docx` feedback (`POST /api/v1/minutes/finalize-feedback`), and 4 live bilingual proof KPI cards (*Edit Trend*, *Auto-Golden*, *Threshold Tunes*, *Guardrail Blocked*) in the RSI drawer.

### v2.3 — A2UI Interactive Canvas (Bilingual `EN | BM` UI, VTT Review & Timestamp Editor)
* **Bilingual UI Toggle (`EN | BM`):** Zero-dependency i18n dictionary and compact `EN | BM` switcher in the A2UI Canvas header, PDF preview header, and AI Queue topbar (defaults to `EN`, persisted in `localStorage` under `plaud_ui_lang`). Toggling updates all visible UI strings instantly in-place without reloading, losing unsaved VTT edits, or resetting audio playback position — while keeping the core Bahasa Melayu minutes engine strictly untouched.
* **Pinned Audio Waveform Player (`Original Recording` / `Audio Rakaman Asal`):** Compact monochrome waveform player pinned directly below the fixed header (`flex-shrink: 0`) so it stays visible while scrolling through VTT segments.
* **Separate Start & End Playback Controls:**
  * **Start Button (`▶ HH:MM:SS.ss`):** Continuous playback from `cue.start`.
  * **End Button (`HH:MM:SS.ss ⏹`):** Plays the last 1.5 seconds (`Math.max(start, end - 1.5)`) and auto-stops precisely at `cue.end` via a single `previewStopAt` state variable (no overlapping listeners).
* **Micro-Adjustments (`±0.5s`) & Auto-Preview:** `-` / `+` stepper buttons for both start and end timestamps with in-place DOM updates (no scroll jump), 2-decimal rounding, and strict bounds (`0 <= start <= end - 0.1`, `end <= audio.duration`).
* **Inline Timestamp Editor (`⋮`):** 2-step inline bar (zero pop-ups/modals) beneath the timestamp row (`Start Time` / `Masa Mula`, `End Time` / `Masa Tamat`) accepting `HH:MM:SS.ss`, `MM:SS.ss`, or raw seconds with `Enter` / `Escape` keyboard support.
* **VTT-Only Mode & Direct Client Download:** The bottom action bar for Audio-to-VTT provides **`Save to Nextcloud` / `Simpan ke Nextcloud`** (with `"Saving..."` / `"Menyimpan..."` state, staying in VTT view) and **`Download VTT` / `Muat Turun VTT`** generating a `WEBVTT` file client-side matching Nextcloud's format 100% (while preserving Minutes/PDF mode for the `Meeting to PDF` agent).

### v2.2 — Minutes Accuracy Improvements & Production Tests
* **Document Title & Header:** Consecutive word deduplication (`MESYUARAT MESYUARAT`), duplicate prefix blocking, prompt-echo filtering, and descriptive title fallback from the meeting opening (Turn 1) for overly short titles.
* **Section 4 (Follow-Up Actions):**
  * Sentence-boundary splitting (`_split_sentences`) to stop topic-transition questions (`Seterusnya,`, `Bagaimana pula...`) from leaking into tasks.
  * Passive-voice protection for `"akan di..."` across `main.py`, `pdf_generator.py`, and `docx_generator.py` so passive confirmations are not truncated into a single verb (e.g., `"Dikongsikan"`).
  * Deterministic task validator (`>= 4` words, no empty verbs) + active delegation merge priority with the most specific target date.
  * Malay & English relative deadline extraction (`minggu depan`, `minggu hadapan`, `bulan depan`, `esok`, `lusa`, `hujung minggu ini`, `akhir bulan`).
* **Section 3 (Decisions) & Section 2 (Discussions):**
  * Suppressed false-positive `"bersetuju"` matches involving external entities (`akaun/pelanggan/vendor yang bersetuju`).
  * Captured internal prohibition/approval rules (`supaya tidak ... tanpa kelulusan`, `tidak dibenarkan ... tanpa kelulusan`, `had maksimum ... tanpa kelulusan`) and chairperson confirmations (`Setuju.`).
  * Improved `clean_third_person_pronouns()` to eliminate dangling `"Pihaknya"` at the start of sentences.
* **Testing & Verification:** Expanded test suite from 35 to **39 passing tests (100%)** with end-to-end verification on `qwen3:4b-instruct-2507-q4_K_M`.

---

## 🚀 11. Deployment & Integration Guide (DevOps — `2enAI-Suite` ↔ LibreChat ↔ Nextcloud)

This section provides the production/staging deployment reference for DevOps engineers connecting this repository (**`2enAI-Suite` AI Backend & Tools**) with the customized **LibreChat** frontend (submenu + 2-Agent OpenAPI workflow + A2UI Canvas) and **Nextcloud** (WebDAV storage + PDF RAG sync).

### 11.1 Architecture & Component Overview

```mermaid
flowchart LR
    subgraph Frontend ["Customized LibreChat (Docker :3080)"]
        LC_UI["LibreChat Web UI & Submenu<br/>• Agent 1: Audio to VTT<br/>• Agent 2: VTT to Meeting Minutes PDF<br/>• A2UI Canvas Side Panel"]
        LC_MONGO[("chat-mongodb<br/>(LibreChat DB)")]
        LC_UP[("Shared Uploads Dir<br/>LIBRECHAT_UPLOADS_DIR")]
    end

    subgraph Backend ["2enAI-Suite AI Backend (Host / Container)"]
        AI["ai-service (FastAPI + 6 Rust PyO3 Crates)<br/>:8000"]
        OLLAMA["Ollama Local LLM<br/>qwen3:4b-instruct-2507-q4_K_M<br/>:11434 (loopback-only)"]
        RAG["nextcloud-rag-service<br/>(PDF Watcher + ChromaDB)<br/>:8001"]
    end

    subgraph ASR_Stack ["Optional External ASR Stack (ASR_BACKEND=external_api)"]
        ASR_API["asr-api (Spring Boot)<br/>:8081"]
        ASR_W["asr-tools Worker<br/>:8082"]
        TEMP["Temporal Server<br/>:7233 (UI :8233)"]
        PG[("asr-postgres :5432")]
        MINIO[("asr-minio :9000/:9001")]
    end

    subgraph Storage ["Nextcloud (Local Docker :8088 or Company Cloud HTTPS)"]
        NC_DAV["Nextcloud WebDAV<br/>/remote.php/dav/files/&lt;user&gt;/"]
    end

    LC_UI -->|"OpenAPI Tools & Canvas<br/>http://host.docker.internal:8000"| AI
    AI -.->|"Attachment lookup"| LC_UP
    AI -.->|"Optional attachment sync"| LC_MONGO
    AI -->|"3-call KV-cache LLM"| OLLAMA
    AI -->|"Optional external ASR"| ASR_API
    ASR_API --- TEMP --- ASR_W
    ASR_API --- PG
    ASR_API --- MINIO
    AI -->|"WebDAV MKCOL + PUT (.vtt)"| NC_DAV
    AI -->|"Writes generated_pdfs/"| RAG
    RAG -->|"WebDAV Sync (.pdf) + RAG Index"| NC_DAV
    RAG -->|"nomic-embed-text"| OLLAMA
```

#### Service & Port Map

| Component | Path / Container | Default Port | Purpose |
| :--- | :--- | :--- | :--- |
| **AI Microservice** | `ai-service/` (`uvicorn main:app`) | `8000` | Core FastAPI server, Whisper ASR, Ollama 3-call pipeline, Rust PyO3 crates, PDF/DOCX/VTT generation, A2UI Canvas API |
| **Ollama LLM** | Host `ollama serve` | `11434` | Local LLM inference (`qwen3:4b-instruct-2507-q4_K_M`) & embeddings (`nomic-embed-text`) |
| **LibreChat Frontend** | Customized LibreChat repo (Docker) | `3080` | Chat UI, custom submenu, 2-Agent OpenAPI actions, A2UI Canvas panel |
| **Nextcloud** | `nextcloud-local/docker-compose.yml` or Cloud | `8088` (local) / `443` | WebDAV storage for `.vtt` transcripts (`Transkrip_VTT`), synced `.pdf` minutes (`/Minit_Mesyuarat`), and optional ASR audio (`asr-poc`) |
| **Nextcloud RAG Service** | `nextcloud-rag-service/` (`app.py`) | `8001` | Watches `ai-service/generated_pdfs/`, uploads PDFs to Nextcloud WebDAV, indexes into `nextcloud_minit_mesyuarat`, and serves isolated `minutes_style_fewshot` RSL Style Memory |
| **RSI Normalization Service** | `rsi-service/` (Docker `rsi-service`) | `8002` | Deterministic Malay/dialect normalization, Golden Set Self-Replay, Auto-Golden Set, Self-Tuning Threshold, Whisper Glossary, and RSI Telemetry |
| **ASR API (Optional)** | `services/asr-api/` (`start_asr_api.ps1`) | `8081` | External ASR job orchestrator (Spring Boot + PostgreSQL `:5432` + Temporal `:7233`/:8233) |
| **ASR Tools Worker (Optional)** | `services/asr-tools/` (`start_worker.ps1`) | `8082` | Dedicated GPU/CPU Whisper worker (`persistent_worker.py`) |
| **MinIO (Optional)** | `services/docker-compose.yml` (`asr-minio`) | `9000` / `9001` | S3-compatible object store when `ASR_BACKEND=external_api` and `STORAGE_BACKEND=minio` |

---

### 11.2 Prerequisites & Environment Variables

#### System Prerequisites
* **Python 3.10+** (`ai-service/venv` and `nextcloud-rag-service/venv`)
* **Ollama** with models pulled:
  ```bash
  ollama pull qwen3:4b-instruct-2507-q4_K_M
  ollama pull nomic-embed-text   # Required if running nextcloud-rag-service
  ```
* **Docker & Docker Compose** (for LibreChat, `nextcloud-local`, and optional `services/docker-compose.yml`)
* **GPU (Recommended):** NVIDIA GPU with 4GB+ VRAM (CUDA). On 4GB VRAM, always set `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_NUM_CTX=4096`, `OLLAMA_FLASH_ATTENTION=1`, and `OLLAMA_KV_CACHE_TYPE=q4_0`.

#### `ai-service/.env` Reference (Copy from [`ai-service/.env.example`](ai-service/.env.example))

> [!CAUTION]
> **NEVER commit real passwords, App Passwords, or API tokens** into `.env.example`, `README.md`, or Git history. Always inject secrets via your deployment environment or untracked `.env` files.

| Variable | Example / Safe Placeholder | Description |
| :--- | :--- | :--- |
| `RUST_ANYTHING_MODE` | `new` | `new` enables all 6 compiled Rust PyO3 crates; `old` falls back to pure Python. |
| `OLLAMA_BASE_URL` / `OLLAMA_HOST` | `http://127.0.0.1:11434` | Ollama API endpoint. Enforced loopback-only (`127.0.0.1`, `localhost`, `::1`) by `validate_ollama_host()`. |
| `OLLAMA_ALLOW_NON_LOOPBACK` | `false` | Set `true` **only** if Ollama runs on a trusted private LAN/Docker host. |
| `OLLAMA_MODEL` | `qwen3:4b-instruct-2507-q4_K_M` | Local LLM model tag. |
| `OLLAMA_NUM_PARALLEL` | `1` | **Must be `1` on 4GB VRAM GPUs** to avoid CPU spillover/OOM. |
| `OLLAMA_NUM_CTX` | `4096` | Context window size (capped safely for 4GB VRAM). |
| `OLLAMA_FLASH_ATTENTION` | `1` | Enables Flash Attention in Ollama. |
| `OLLAMA_KV_CACHE_TYPE` | `q4_0` | Quantizes KV cache to fit 4GB VRAM. |
| `OLLAMA_TIMEOUT_SECONDS` | `900` | Per-request timeout for long transcripts. |
| `WHISPER_MODEL_SIZE` | `base` | `faster-whisper` model (`tiny`, `base`, `small`, `medium`, `large-v3`, `turbo`). |
| `WHISPER_DEVICE` | `cpu` | `cpu` or `cuda` (lazy-loaded on demand; 0 VRAM used for `.vtt` files). |
| `WHISPER_COMPUTE_TYPE` | `int8` | `int8` (CPU) or `float16` / `int8_float16` (CUDA). |
| `WHISPER_INITIAL_PROMPT` | `Mesyuarat rasmi dalam Bahasa Melayu dan Bahasa Inggeris.` | Optional decoding prompt to bias domain/Malay vocabulary. |
| `ASR_BACKEND` | `local_whisper` | `local_whisper` (default) or `external_api` (`asr-api` `:8081` + `asr-tools` `:8082`). |
| `ASR_API_BASE_URL` | `http://127.0.0.1:8081` | External ASR API base URL when `ASR_BACKEND=external_api`. |
| `STORAGE_BACKEND` | `minio` | `minio` or `nextcloud` for external ASR audio staging. |
| `MINIO_URL` / `MINIO_BUCKET` | `http://127.0.0.1:9000` / `asr-poc` | MinIO endpoint and bucket name. |
| `MINIO_ACCESS_KEY` / `MINIO_SECRET_KEY` | `REPLACE_WITH_MINIO_ACCESS_KEY` / `REPLACE_WITH_MINIO_SECRET_KEY` | MinIO credentials (placeholder only). |
| `NEXTCLOUD_URL` | `http://127.0.0.1:8088` | Nextcloud base URL (or `https://cloud.example.com`). |
| `NEXTCLOUD_USERNAME` | `REPLACE_WITH_NEXTCLOUD_USERNAME` | Nextcloud service account username. |
| `NEXTCLOUD_APP_PASSWORD` | `REPLACE_WITH_NEXTCLOUD_APP_PASSWORD` | Nextcloud App Password (generated in Nextcloud Security settings). |
| `NEXTCLOUD_VTT_FOLDER` | `Transkrip_VTT` | Target WebDAV folder for `.vtt` transcripts uploaded by `ai-service`. |
| `NEXTCLOUD_BASE_PATH` | `asr-poc` | Target WebDAV folder for audio staging when `STORAGE_BACKEND=nextcloud`. |
| `LIBRECHAT_UPLOADS_DIR` | `/path/to/LibreChat/uploads` | Host path to LibreChat's uploaded attachments directory. |
| `LIBRECHAT_MONGO_SYNC` | `1` | Enables attachment metadata lookup from LibreChat MongoDB (`0` to disable). |
| `LIBRECHAT_MONGO_CONTAINER` / `LIBRECHAT_MONGO_DB` | `chat-mongodb` / `LibreChat` | Docker container name and DB name for LibreChat MongoDB. |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | Public base URL used to build `pdf_download_url`, `docx_download_url`, `vtt_download_url`, and `canvas_url`. |
| `RSI_SERVICE_URL` / `NEXTCLOUD_RAG_URL` | `http://127.0.0.1:8002` / `http://127.0.0.1:8001` | Cross-service URLs for RSL ↔ RSI calls (all fail-open with `≤ 1.5s` read / `≤ 2.5s` write timeouts). |
| `ENABLE_RSI_AUTO_NORMALIZE` | `true` | Enables fail-open auto-normalization of raw VTT via `:8002/api/v1/rsi/normalize` (`≤ 2.5s`) across all `transcribe-to-vtt` & retry paths before saving, Nextcloud upload, and A2UI Canvas sync. |
| `ENABLE_RSL_WHISPER_PROMPT` | `true` | Enables fail-open RSI glossary injection (`≤ 450` chars) into Whisper `initial_prompt` (`ai-service` & `persistent_worker.py`). |
| `ENABLE_RSL_STYLE_MEMORY` | `true` | Enables isolated `minutes_style_fewshot` Dynamic Few-Shot retrieval/learning (`ai-service` & `nextcloud-rag-service`). |
| `ENABLE_RSI_AUTO_GOLDEN` | `true` | Enables PII-filtered Auto-Growing Golden Set (5/session, 20/day) in `rsi-service`. |
| `ENABLE_RSI_TELEMETRY` | `true` | Enables fail-open grounding & edit-rate telemetry (`rsi-service` & `ai-service`). |

#### `nextcloud-rag-service/.env` Reference (Copy from [`nextcloud-rag-service/.env.example`](nextcloud-rag-service/.env.example))
* `NEXTCLOUD_BASE_URL`, `NEXTCLOUD_USERNAME`, `NEXTCLOUD_PASSWORD` (`REPLACE_WITH_NEXTCLOUD_APP_PASSWORD`), `NEXTCLOUD_TARGET_FOLDER=/Minit_Mesyuarat`, `NEXTCLOUD_VERIFY_TLS=true`
* `WATCH_PDF_DIR=<path-to>/ai-service/generated_pdfs`, `POLL_INTERVAL_SECONDS=10`
* `OLLAMA_BASE_URL=http://localhost:11434`, `OLLAMA_EMBED_MODEL=nomic-embed-text`
* `SERVICE_HOST=0.0.0.0`, `SERVICE_PORT=8001`

---

### 11.3 Connecting to LibreChat (Submenu, OpenAPI Agents & A2UI Canvas)

1. **Docker-to-Host Networking:**
   Because LibreChat runs in Docker (`:3080`) while `ai-service` runs on the host (`:8000`), configure the OpenAPI server URL in LibreChat as:
   ```yaml
   servers:
     - url: http://host.docker.internal:8000
   ```
   Ensure `ai-service` binds to `0.0.0.0:8000` (default in `start_rust.bat`) and that `PUBLIC_BASE_URL` is reachable by the user's browser (e.g., `http://localhost:8000` or your reverse-proxy HTTPS URL).

2. **Shared Uploads & Attachment Resolution:**
   Mount/point `LIBRECHAT_UPLOADS_DIR` to LibreChat's `uploads/` directory. When a user attaches a file in LibreChat and triggers an agent with `{"file_name": "recent"}`, `ai-service` resolves the latest attachment via directory scan (depth 4) boosted by LibreChat's MongoDB attachment timestamps (`LIBRECHAT_MONGO_SYNC=1`).

3. **Register the 2 Submenu Agents in LibreChat:**
   Full system instructions and OpenAPI 3.1 YAML schemas are maintained in [`ai-service/LIBRECHAT_2_AGENT_SPECS.md`](ai-service/LIBRECHAT_2_AGENT_SPECS.md):
   * **Agent 1 (`Audio to VTT`):**
     * Endpoint: `POST /api/v1/tools/transcribe-to-vtt`
     * Request Payload:
       ```json
       { "file_name": "recent", "language": "ms" }
       ```
     * Key Response Fields: `vtt_download_url`, `filename`, `duration_seconds`, `language`, `segment_count`, `preview`, `nextcloud_uploaded`, `nextcloud_path`, `job_id`, `canvas_url`.
   * **Agent 2 (`VTT to Meeting Minutes PDF`):**
     * Endpoint: `POST /api/v1/tools/process-meeting` (single-tool schema so `qwen3:4b` always routes directly to minutes generation)
     * Request Payload:
       ```json
       {
         "file_name": "meeting_17.vtt",
         "conversation_id": "<optional-librechat-conversation-id>",
         "meeting_title": "<optional-custom-title>"
       }
       ```
     * Key Response Fields: `title`, `executive_summary`, `key_decisions`, `action_items`, `pdf_download_url`, `docx_download_url`, `markdown_minutes`, `job_id`, `canvas_url`.

4. **A2UI Interactive Canvas Side Panel:**
   LibreChat's customized UI loads the A2UI Canvas script from `ai-service/static/a2ui-canvas.js` and communicates with:
   * `GET /api/v1/canvas/{job_id}/surface` — fetches audio URL, VTT cues, and job metadata (with accurate audio duration via `wave`/`ffprobe` for both local Whisper and external `asr-api`).
   * `POST /api/v1/canvas/{job_id}/action` — executes user edits and `save_vtt_nextcloud` actions.
   * **Interactive VTT Editor Features:** Waveform audio playback with real-time chat summary duration sync, inline timestamp editing and ±0.5s nudging, live cue overlap & invalid-range warning badges (`Start time must be before end time` / overlap detection), undo support, and bilingual (`EN | BM`) UI toggle.

---

### 11.4 Connecting to Nextcloud (WebDAV Storage & PDF Sync)

This repository integrates with Nextcloud via standard **WebDAV** (no custom Nextcloud PHP app required):

1. **VTT Transcripts (`ai-service/main.py` → `_upload_vtt_to_nextcloud`):**
   * Whenever `NEXTCLOUD_URL`, `NEXTCLOUD_USERNAME`, and `NEXTCLOUD_APP_PASSWORD` are set, `POST /api/v1/tools/transcribe-to-vtt` and the A2UI Canvas `save_vtt_nextcloud` action automatically create `NEXTCLOUD_VTT_FOLDER` (`MKCOL`) and upload the `.vtt` file (`PUT`) to:
     ```text
     {NEXTCLOUD_URL}/remote.php/dav/files/{NEXTCLOUD_USERNAME}/{NEXTCLOUD_VTT_FOLDER}/{filename}.vtt
     ```
2. **External ASR Audio Staging (`ai-service/asr_client.py`):**
   * When `ASR_BACKEND=external_api` and `STORAGE_BACKEND=nextcloud`, source audio files are uploaded to Nextcloud WebDAV under `{NEXTCLOUD_BASE_PATH}` (default `asr-poc`) before dispatching the ASR job.
3. **Generated PDF Minutes Sync & RAG (`nextcloud-rag-service/`):**
   * `nextcloud-rag-service` polls `WATCH_PDF_DIR` (`ai-service/generated_pdfs/`) every `POLL_INTERVAL_SECONDS` (default `10s`), uploads new PDF minutes via WebDAV to `NEXTCLOUD_TARGET_FOLDER` (`/Minit_Mesyuarat`), tracks state in `sync_state.sqlite3`, and indexes the PDF text into ChromaDB using `nomic-embed-text`.
   * For local development, spin up the bundled Nextcloud container:
     ```powershell
     docker compose -f nextcloud-local/docker-compose.yml up -d
     ```
     For production/company Nextcloud, point `NEXTCLOUD_URL` / `NEXTCLOUD_BASE_URL` to your HTTPS Nextcloud instance and use a dedicated **App Password**.

---

### 11.5 Running the Services & Post-Deploy Verification

#### Option A: One-Click Local Stack Launcher (Windows)
```powershell
.\Jalankan_PLAUD_RUST.bat
```
Starts Ollama (`:11434`), `ai-service` in Rust PyO3 mode (`:8000`), LibreChat (`:3080`), Nextcloud Local (`:8088`), Nextcloud RAG (`:8001`), and the optional ASR stack (`:8081` / `:8082`).

#### Option B: Step-by-Step Service Startup (DevOps / CI / Server)
```powershell
# 1. Start Ollama with 4GB-safe GPU settings
$env:OLLAMA_NUM_PARALLEL="1"
$env:OLLAMA_CONTEXT_LENGTH="4096"
$env:OLLAMA_FLASH_ATTENTION="1"
$env:OLLAMA_KV_CACHE_TYPE="q4_0"
ollama serve

# 2. Start AI Microservice (FastAPI + 6 Rust PyO3 crates on :8000)
cd ai-service
$env:RUST_ANYTHING_MODE="new"
.\venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000

# 3. (Optional) Start Nextcloud RAG & PDF Sync Service (:8001)
cd ..\nextcloud-rag-service
.\venv\Scripts\python.exe -m uvicorn app:app --host 0.0.0.0 --port 8001

# 4. (Optional) Start External ASR Stack (only if ASR_BACKEND=external_api)
docker compose -f ..\services\docker-compose.yml up -d
# Start Temporal, asr-api (:8081), and asr-tools worker (:8082):
powershell -ExecutionPolicy Bypass -File ..\services\start_asr_api.ps1
cd ..\services\asr-tools && .\install\start_worker.ps1
```

#### Post-Deploy Smoke Test & Automated Verification Tests
Run these checks immediately after deployment:
```powershell
# 1. Verify live service health endpoints
curl.exe -fsS http://localhost:8000/health          # AI Microservice (FastAPI + 6 Rust PyO3 crates)
curl.exe -fsS http://localhost:8001/health          # Nextcloud RAG & Style Memory Service
curl.exe -fsS http://localhost:8002/health          # RSI Normalization Service
curl.exe -fsS http://localhost:8003/health          # KRISA MCP Microservice (11 tools, D01-D18)
curl.exe -fsS http://localhost:8004/health          # Draw.io & Thesis MCP Server (optional)
curl.exe -fsS http://127.0.0.1:8081/actuator/health # External asr-api (if enabled)

# 2. Run core regression, Quick-Fill 5W1H, Agent 3 picker, RBAC, Generic Template Engine, PDF Redactor & speaker-mapping suites
#    (PDF/DOCX test outputs are isolated to tempfile.TemporaryDirectory() -> zero live folder pollution)
.\ai-service\venv\Scripts\python.exe -m unittest test_agent3_template_picker.py test_quick_fill_5w1h.py test_speaker_mapping.py test_production_verification.py test_adversarial_domains.py test_remediation_verification.py test_rbac_phase1.py test_generic_template_engine.py test_pdf_redactor.py -v

# 3. Run RAG+ Multi-Department Semantic Archive & ChromaDB scoping suite
.\nextcloud-rag-service\venv\Scripts\python.exe -m unittest nextcloud-rag-service\tests\test_rag_department_scoping.py -v
```
Expected result across all automated suites (core `ai-service`, Generic Template Engine, Auto-Redact PDF, Multi-Department RBAC, RAG+ Department Scoping, RSL/RSI Phase 4, Style Memory, and KRISA MCP Phase 2): **100% passing (0 failed)** *(LibreOffice headless PDF test skipped on Windows where MS Word COM is used)*.

> [!NOTE]
> The legacy standalone `admin-panel` Docker container in LibreChat Compose is disabled (`# Superseded by native governance-hub.js in LibreChat`) to prevent restart loops; all Admin & HOD governance runs natively inside LibreChat via `ai-service/static/governance-hub.js`.

---

## 🧠 RSI Text Normalization Microservice (`rsi-service`, port `8002`)

A standalone, CPU-first **Recursive Self-Improvement (RSI)** text normalization microservice built with FastAPI + SQLite (WAL mode). It is completely decoupled from `ai-service/` and core ASR/transcription scripts so any client (**VTT transcripts**, **OCR document scans**, **forms**, or **plain text**) can call it over HTTP without GPU contention.

### Core Capabilities
- **3-Tier Confidence Model:** `verified` (auto-applied in a single pass), `candidate` (returned as Tier 2 `suggestions[]`), and `blocked` (auto-demoted on repeated rejections).
- **Protected Spans Guardrail:** Preserves honorific & place-name proper nouns (`Encik Ayor`, `Kampung Ayor`, `Dr.`, `Tan Sri`, `Jalan`, `Taman`, `Sungai`), currency (`RM 1,500.00`), dates, timestamps, MyKad numbers, URLs, emails, inline code, and VTT speaker tags.
- **Format Adapters (`plain`, `vtt`, `ocr_blocks`):** Shared by both `/normalize` and `/learn` so WebVTT timestamps/headers and OCR bounding-box metadata are never corrupted.
- **Context-Aware Disambiguation (`nomic-embed-text`):** Optional Ollama embedding gate for ambiguous terms (`requires_context = 1`, e.g., `cek → saya` vs. `cek bank RM500`) with batched `/api/embed` calls, LRU cache, and a **60-second fail-fast circuit breaker**.
- **Golden Set Self-Replay Regression Gate:** Automatically replays candidate rules against curated `golden_set` reference sentences before promotion, holding promotion on any conflict unless explicitly overridden (`override_replay: true`).
- **A2UI Canvas & LibreChat Frontend UX (`ai-service/static/a2ui-canvas.js`, `governance-hub.js`, `template-picker.js`):**
  - **Speaker Mapping & Bulk Rename:** Pinned `Original Recording` audio waveform player, bilingual (`EN | BM`) `Speaker Mapping` panel with scroll-preserved (`0px` delta) language switching, single-line BM role select (`Peranan (pilihan)`), non-truncated speaker segment pills (`Speaker_1 · 31 segmen`), `▶ Play Sample` / `■ Stop` audio preview, bulk rename with optional role tags (`Pengerusi`, `Setiausaha`, `Ahli`, `Pembentang`), speaker merge + `Undo Rename`, per-cue inline `<select>` with `+ New speaker...`, VTT-breaking character sanitization, strict RSI speaker isolation, and `±0.5s` micro-steppers with `0px` scroll jump + auto-focused inline `⋮` timestamp editor (`Escape` cancels immediately).
  - **RSI Toolbar & Safe-Delete `RSI Kamus` Drawer:** **Normalize (RSI)** + **Undo RSI** toolbar with Tier 2 **Suggestion Chips**, silent auto-learning on **Save VTT**, and the **RSI Kamus** slide-over drawer (`Rules` & `Golden Set` tabs) featuring **Inline 2-Step Delete Confirmation** (`Delete` → `Confirm?` / `Cancel`, `Escape` cancels before closing the drawer) and an **8-second Inline Undo Bar**. Fails open gracefully if port `8002` is offline.
  - **Drawer Auto-Close, Scoping & Ergonomics:** Opening **Admin & HOD Hub**, **RAG Search (`RAG+`)**, or **AI Queue**—or switching LibreChat conversations/agents—automatically closes the right-side A2UI drawer (`PDF Preview` / `Transcript Editor`) and pauses audio via `window.__plaudCloseCanvasDrawer` / `plaud:close-a2ui-drawer`. Consistent `Escape` dismissal works across all custom drawers and modals; Agent 2's PDF Preview drawer caps width at `min(540px, 46vw)`, wraps narrow-column file cards with `0px` button clipping, and filters its `Template:` dropdown to Jinja2 templates only. RAG Search (`RAG+`) displays the active `Scope` badge immediately on open and trims snippets cleanly at word boundaries (`…`).

### Running with Docker Compose
```powershell
docker compose up -d --build rsi-service
```

### Quick API Reference
| Endpoint | Purpose |
| :--- | :--- |
| `GET /health` | Service health & active rule counts |
| `POST /api/v1/rsi/normalize` | Normalize `plain`, `vtt`, or `ocr_blocks` text (returns `applied_rules` + `suggestions`) |
| `POST /api/v1/rsi/learn` | Learn deduplicated diffs from `(original_text, corrected_text)` with Self-Replay gate |
| `POST /api/v1/rsi/feedback` | Human-in-the-loop `accept` / `reject` feedback (`force_verify`, `override_replay`) |
| `GET/POST/PATCH/DELETE /api/v1/rsi/rules` | Manage normalization rules (`status`, `profile`, `search` filters) |
| `GET/POST/DELETE /api/v1/rsi/golden-set` | Manage Golden Set regression reference sentences |
| `GET /api/v1/rsi/stats` | Rule counts, learning events, Golden Set count, and Ollama availability |

#### Example: VTT Transcript Normalization
```bash
curl -s -X POST http://localhost:8002/api/v1/rsi/normalize \
  -H "Content-Type: application/json" \
  -d '{"format":"vtt","profiles":["global_malay_dialects"],"text":"WEBVTT\n\n00:00:01.000 --> 00:00:03.000\nEncik Ayor minum ayor dgn cepat."}'
```

#### Example: OCR Document Scan (`ocr_blocks`)
```bash
curl -s -X POST http://localhost:8002/api/v1/rsi/normalize \
  -H "Content-Type: application/json" \
  -d '{"format":"ocr_blocks","profiles":["ocr_visual_fixes"],"text":[{"id":"b1","text":"Dokurnen rnesyuarat kerajaaan","bbox":[10,20,300,50]}]}'
```

---

## 🏛️ KRISA MCP Microservice (`krisa-mcp-service`, port `8003`) & Dual-Engine Agent 3

A standalone, CPU-only **FastMCP (`streamable-http` at `/mcp/`)** microservice that powers **Agent 3 (`Template Builder`)** as a **Dual-Engine** document builder alongside corporate Jinja2 templates (`:8000`):

### Key Capabilities
- **18 Official Malaysian Government JDN KRISA Templates (`D01`–`D18`):** Auto-discovered from `krisa-mcp-service/templates/official/` (`D01` PPS, `D02` BRS, `D03` SRS, `D04` SDS, …, `D18` Laporan Serahan Sistem) with legacy code aliases (`BRS` → `D02`, `SRS` → `D03`, `SDS` → `D04`, `UAT_FAT` → `D13`).
- **Compact 11-Tool MCP Surface (Optimized for `qwen3:4b`):** `generate_krisa_from_attachment` (1-shot Express Mode), `read_recent_attachment`, `list_krisa_templates`, `init_krisa_doc`, `fill_krisa_sections`, `add_heading`, `add_paragraph`, `clone_and_fill_table`, `clone_and_insert_figure`, `validate_krisa_doc`, and `export_krisa_doc` — with thread-safe parallel batch handling (`_session_lock` + wait-for-init) and automatic `latest_doc_id` fallback for hallucinated/omitted `doc_id`.
- **1-Shot Grounded Express Mode & Tail-Safe Context Selection (`server.py`):**
  - `generate_krisa_from_attachment` reads up to `12,000` chars from the latest `.vtt`/`.txt`/`.json`/`.docx`/`.pdf` attachment (while standalone `read_recent_attachment` keeps a `4,000`-char default for multi-turn safety), strips WebVTT noise, and uses `select_relevant_source_for_template()` (`max_prompt_chars=5200`, `num_ctx=6144`, `num_predict=1800`) to preserve the opening meeting context plus all lines matching the active template code/keywords so tail sections (`D17`, `D18`) are never truncated.
  - `prioritize_sections_for_extraction()` excludes administrative/signature headings (`Semakan dan Pengesahan Dokumen`, `Kawalan Dokumen`, `Pindaan Dokumen`, `Kandungan`, `Senarai Gambarajah`, `Senarai Jadual`, `LAMPIRAN`, `PENERIMAAN SISTEM`) and orders core body sections first (deprioritizing `Definisi dan Akronim`, `Akronim`, `Definisi`, `Sumber Rujukan`, `Glosari`) so `qwen3:4b` populates core technical sections first.
  - Hard deterministic source-grounding filter (`filter_ungrounded_text` + `strip_meta_source_lines`) drops ungrounded currency (`RM`), headcount, percentage, or month-duration hallucinations before writing to `.docx`.
- **True In-Place JDN Cover, Control Tables & Front-Matter Stop-Guard (`xml_cloner.py`, `template_store.py`):**
  - `init_krisa_doc` replaces both standard `NAMA SISTEM` and `D14`'s single-paragraph `NAMA SISTEM (Sertakan nama modul...)` cover placeholder in-place (preserving run formatting), fills the cover metadata table (`NAMA AGENSI`, `NAMA AGENSI INDUK`, `TARIKH DOKUMEN`, `VERSI DOKUMEN`), maps both 4-column `Kawalan Dokumen` and 5-column `Pindaan Dokumen` (`D14`/`D16`) rows **by header column name**, normalizes dates to Malaysian `DD/MM/YYYY` (defaulting to today's server date), injects `<w:pageBreakBefore/>` to isolate Page 1 cover, and exports deduplicated filenames (e.g. `D01_Dokumen_Pelan_Pembangunan_Sistem_PPS_<hash>.docx`, never `D01_D01_...`).
  - Recognizes standard `Heading 1–3` / `Style1–9` headings as well as `D14`'s 9 ALL-CAPS `List Paragraph` headings and `D12`'s `Penetapan Tahap Severity` sub-heading while excluding `D10`'s `<Nyatakan ...>` example bullets.
  - Hard front-matter & protected-table stop-guard (`_is_section_boundary_paragraph` + `_is_protected_frontmatter_table`) prevents boilerplate stripping or insertion pointers from crossing into `DOKUMEN DISEDIAKAN/DISEMAK/DISAHKAN OLEH`, `Pindaan Dokumen`, `Kandungan`, `Senarai Gambarajah`, `Senarai Jadual`, or `PENERIMAAN SISTEM`/`TANDATANGAN` signature tables, while automatically removing leftover empty placeholder tables and template example blocks (`Tempahan bilik mesyuarat`, `<Nyatakan ...>`, `diedarkan pada disket`) under populated sections.
- **Anti-Corruption OOXML Guardrails, Official Acronym Glossary & DBP Self-Healing (`linter.py`, `xml_cloner.py`):**
  - Dynamically calculates full printable width (`usable_width_dxa`), enforces `<w:tblLayout w:type="fixed"/>`, proportional column widths (`>= 24%` floor for 2-column tables, longest-word floor for 3+ columns), high-contrast `#1F4E79` navy header fill with bold white `KRISA_TableHeader`, and valid OOXML child ordering (`tblPr`, `tcPr`, `pPr`).
  - Includes an official Malaysian government acronym glossary (`DDSA`, `HRMIS`, `iGFMAS`, `MyGDX`, `UAT`, `PAT`, `FAT`) in both the extraction prompt and deterministic `normalize_official_acronyms()`, alongside case-preserving DBP normalization (`auto_normalize_dbp`, including `faktor hambatan` → `faktor penghalang`, `hambatan` → `halangan`, and date-preposition normalization `di 22 Disember` → `pada 22 Disember`) and pre-export self-healing (`auto_heal_document` + `verify_docx_xml_integrity`) verified across **all 18 official templates (`D01`–`D18`)**.
- **Template Vault Polish & Unified Agent 3 UX:**
  - Built-in `krisa_d01`–`krisa_d18` cards in `Admin & HOD Hub -> Template Vault` display real cached page-1 PNG thumbnails, inline PDF previews, official `.docx` downloads, a **`KRISA MCP`** badge, unified BM action labels (`Pratonton`, `Muat Turun`, `Jadikan Lalai`, `Padam`), read-only guards (`DELETE` → HTTP 403, `set-default` → HTTP 400), read-only inline preview modal parity (`KRISA MCP (Read-Only)` pill with `Jadikan Lalai` & Jinja2 variables hidden), and bilingual filter pills (`Semua / All` | `Templat Jinja2` | `Dokumen KRISA (18)`).
  - Agent 3 (`krisa_mcp`) defaults to clean **`.docx`-only** export (`export_pdf=False`), mounts a compact (`~34–36px`) floating Template Picker Bar exclusively on Agent 3 (strictly hidden on Agents 1 & 2, zero dead-space gap above the pill, `Escape`-dismissible preview modal), and renders in LibreChat (`a2ui-canvas.js`) with a deduplicated **`Prepared KRISA document`** header, collapsible **`Processing steps`** timeline, and bordered **`DOCX`** file card.

### Running `krisa-mcp-service` (`:8003`) & Automated Verification
- **Cold-Boot Startup Order (`Jalankan_PLAUD_RUST.bat`):** `krisa-mcp-service` starts automatically at **Step 5 (immediately before LibreChat at Step 6)** on `0.0.0.0:8003`, skips duplicate spawning if `http://127.0.0.1:8003/health` is already `200 OK`, and waits up to 20s for `/health` readiness before launching Docker/LibreChat so all 11 `krisa_mcp` tools are discovered on first boot without manual Reconnect.
```powershell
# Manual start KRISA MCP Microservice (:8003)
cd krisa-mcp-service
.\.venv\Scripts\python.exe -m uvicorn server:app --host 0.0.0.0 --port 8003

# Verify health & run full KRISA MCP verification suite (36 passed, 1 skipped; all D01-D18 verified)
curl.exe -fsS http://127.0.0.1:8003/health
.\.venv\Scripts\pytest.exe tests\test_krisa_mcp_phase2.py -v
```
See [krisa-mcp-service/LIBRECHAT_AGENT3_KRISA_SETUP.md](krisa-mcp-service/LIBRECHAT_AGENT3_KRISA_SETUP.md) and [ai-service/LIBRECHAT_2_AGENT_SPECS.md](ai-service/LIBRECHAT_2_AGENT_SPECS.md) for LibreChat `librechat.yaml` (`url: http://host.docker.internal:8003/mcp/`) and Agent 3 System Instructions.

---

## 🛡️ Enterprise Governance, Generic Template Engine, Auto-Redact PDF & Department RAG+ (Sprints 1–4)

The latest release extends `2enAI-Suite` from single-team meeting minutes into a multi-department enterprise AI workspace while staying **100% offline and 4GB VRAM-safe**:

1. **Multi-Department RBAC & Use-Case Matrix (`governance_config.py`, `governance-hub.js`):**
   - Department-scoped roles (`admin`, `hod`, `staff`) across `GLOBAL`, `BA_SA`, `QA`, `PM`, and `DEV` with bulk email enrolment (`POST /api/v1/governance/enrolments/bulk`), cross-department template sharing (`shared_departments`), and per-department `department_use_cases` feature flags (`rag_plus`, `auto_redact_pdf`, `krisa_mcp`, `doc_compliance_diff`, `exec_summary_translate`, `rfp_compliance`, `scope_creep_cr`, `uat_bug_triage`, `brd_srs_sds_draft`, `sop_iso_audit`).
2. **Generic Dynamic Template Engine (`ai-service/generic_template_engine.py`):**
   - Introspects arbitrary uploaded `.docx` Jinja2 templates via Jinja2 AST (scalar fields + nested `{% for %}` table/list loops), pairs curated use-case presets with optional per-template `system_prompt` overrides, extracts structured JSON via Ollama (`qwen3:4b-instruct-2507-q4_K_M`, `num_ctx=4096`) from `.vtt`, `.txt`, `.json`, `.docx`, `.pdf`, or raw text, applies anti-hallucination & fail-open DBP/RSI normalization (`<= 2.5s`), and outputs OOXML-polished `.docx` + hybrid `.pdf`.
3. **True PDF Redaction Engine (`ai-service/pdf_redactor.py`):**
   - CPU-only (`0 VRAM`) PyMuPDF (`fitz`) redaction (`add_redact_annot` → `apply_redactions` → `save(..., garbage=4, deflate=True)`) that permanently scrubs Malaysian PII (`mykad_ic`, `bank_account`, `phone_my`, `email`, `address_my`) and custom keyword/regex rules from the underlying PDF text stream (25 MB cap, `%PDF-` magic header check, RBAC-protected rule management for Admin & HOD QA).
4. **RAG+ Multi-Department Semantic Archive (`nextcloud-rag-service/app.py`, `rag_engine.py`):**
   - Isolates departmental documents in ChromaDB with automatic legacy metadata backfill (`GLOBAL`), JWT/identity enforcement, per-department `rag_plus` governance checks, and direct ingest/delete APIs (`POST /api/v1/rag/ingest`, `DELETE /api/v1/rag/documents/{filename}`).


