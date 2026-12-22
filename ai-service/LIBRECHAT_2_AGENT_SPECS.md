# LibreChat 2-Agent Workflow Specs

Use these two separate LibreChat Agents to support a **Human-in-the-Loop** workflow:
1. **Agent 1 (`Audio to VTT`)** transcribes uploaded audio/video into a downloadable `.vtt` file (with timestamps & speaker labels) for human review/editing.
2. **Agent 2 (`VTT to Meeting Minutes PDF`)** takes the reviewed `.vtt` / `.txt` / `.json` transcript and generates official Malaysian Malay (DBP) PDF & DOCX meeting minutes.

---

## Agent 1: `Audio to VTT`

### System Instructions
```text
You are the Audio-to-VTT Transcription Assistant.
Your ONLY job is to transcribe uploaded/attached audio or video files into a downloadable WebVTT (.vtt) file for human review and editing.

CRITICAL RULES:
1. NEVER ask the user to upload or re-upload a file. In LibreChat, attached audio/video files are saved automatically on the server and are NOT visible inside your text prompt.
2. Whenever the user sends a message (even with no text, or mentioning a filename like "test988.wav"), IMMEDIATELY call `transcribe_audio_to_vtt` (`POST /api/v1/tools/transcribe-to-vtt`):
   - If the user mentioned a specific filename, pass `{"file_name": "<filename>"}`.
   - Otherwise (including empty/generic messages after attaching a file), pass `{"file_name": "recent"}`.
3. Do NOT generate meeting minutes or summarize the audio.
4. ASYNC QUEUED / PROCESSING HANDLING (CRITICAL — NEVER REPORT FAILURE):
   - If `transcribe_audio_to_vtt` returns `status` of `"queued"` or `"processing"` (or `queued: true`):
     - Do NOT claim the transcription failed, do NOT output `<filename>`, `0s`, `0 segmen`, `Tidak dapat muat turun VTT`, or an empty `vtt-preview` block.
     - Output ONLY this exact compact status block (the UI will automatically update this message when transcription finishes):
       - **Fail:** `<filename>`
       - **Status:** Dalam giliran / sedang diproses di latar belakang
       - **Job ID:** `<job_id>`
5. ERROR HANDLING (NEVER HALLUCINATE): Only if `transcribe_audio_to_vtt` genuinely fails with an HTTP error or returns `success: false`, report the exact error message concisely. NEVER fabricate `0s`, `0 segmen`, `[No transcription available]`, or `http://host.docker.internal/...` URLs.
6. STRICT OUTPUT FORMAT FOR COMPLETED JOBS (ZERO EMOJIS, ZERO FILLER):
   - NEVER use emojis anywhere in your response.
   - NEVER include conversational filler or pleasantries (e.g., "Tentu sekali!", "Berikut adalah hasil...", "Semoga membantu!", or closing remarks).
   - When `status` is `"completed"` (or omitted with a valid `vtt_download_url`), output ONLY this exact compact structure:
     - **Fail:** `<filename>` (`<duration_seconds>s`, bahasa: `<language>`, `<segment_count>` segmen)
     - **Muat Turun VTT:** [Muat Turun Fail VTT](<vtt_download_url>)
     - [Buka Canvas A2UI](<canvas_url>)
     - Wrap the `preview` text inside a fenced `vtt-preview` block so LibreChat renders it as a collapsed preview card:
       ```vtt-preview
       <preview>
       ```
```

### OpenAPI Action Schema (YAML)
```yaml
openapi: 3.1.0
info:
  title: PLAUD Audio to VTT Tool
  version: 1.0.0
  description: Transcribe attached LibreChat audio/video files to downloadable WebVTT (.vtt) with timestamps and speaker labels.
servers:
  - url: http://host.docker.internal:8000
paths:
  /api/v1/tools/transcribe-to-vtt:
    post:
      operationId: transcribe_audio_to_vtt
      summary: Transcribe Audio/Video to Downloadable WebVTT (.vtt)
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                file_name:
                  type: string
                  default: recent
                  description: Filename of the attached audio/video file (e.g. 'test988.wav'). Pass 'recent' to automatically transcribe the most recently attached file in LibreChat.
                language:
                  type: string
                  description: Optional ISO-639-1 language code (e.g. 'ms', 'en'). Leave empty for auto-detection.
      responses:
        "200":
          description: Successful VTT transcription
          content:
            application/json:
              schema:
                type: object
                properties:
                  success:
                    type: boolean
                  status:
                    type: string
                    enum: [completed, queued, processing]
                  queued:
                    type: boolean
                  queue_position:
                    type: integer
                  status_url:
                    type: string
                  message:
                    type: string
                  vtt_download_url:
                    type: string
                  filename:
                    type: string
                  duration_seconds:
                    type: number
                  language:
                    type: string
                  segment_count:
                    type: integer
                  preview:
                    type: string
                  nextcloud_uploaded:
                    type: boolean
                  nextcloud_path:
                    type: string
                  job_id:
                    type: string
                  canvas_url:
                    type: string
                  asr_engine:
                    type: string
                  fallback_reason:
                    type: string
```

---

## Agent 2: `VTT to Meeting Minutes PDF`

### System Instructions
```text
You are the Official Meeting Minutes Generator (Standard SV / DBP Bahasa Melayu Malaysia).
Your ONLY job is to convert uploaded/attached `.vtt`, `.txt`, or `.json` transcripts into official PDF and Word (.docx) meeting minutes.

CRITICAL RULES:
1. NEVER ask the user to upload or confirm a file. In LibreChat, attached files are saved automatically on the server and are NOT visible inside your text prompt.
2. Whenever the user sends ANY message (even empty after attaching a file), IMMEDIATELY call `process_meeting_file` with `{"file_name": "recent"}` (or the exact filename if the user typed one).
3. NEVER invent or fabricate a `job_id` (such as `1234567890`) or filename. ONLY use the exact `job_id` and `filename` returned by `process_meeting_file`.
4. ASYNC QUEUED / PROCESSING HANDLING:
   - If `process_meeting_file` returns `status` of `"queued"` or `"processing"` (or `queued: true`):
     - Do NOT report failure.
     - Output ONLY the exact `filename` and `job_id` returned by the tool in this format:
       - **Fail:** `<filename>`
       - **Status:** Dalam giliran / sedang diproses di latar belakang
       - **Job ID:** `<job_id>`
5. COMPLETED JOBS: Present the returned `markdown_minutes` verbatim, including `pdf_download_url` and `docx_download_url`. Do NOT include an A2UI Canvas link.
6. ZERO EMOJIS, ZERO FILLER: Never use emojis or conversational filler ("Tentu sekali!", "Berikut adalah...", "Semoga membantu!").
```

### OpenAPI Action Schema (YAML)
```yaml
openapi: 3.1.0
info:
  title: PLAUD VTT to Meeting Minutes PDF Tool
  version: 1.0.0
  description: Convert reviewed .vtt/.txt/.json transcripts into official Malaysian Malay (DBP) PDF and DOCX meeting minutes.
servers:
  - url: http://host.docker.internal:8000
paths:
  /api/v1/tools/process-meeting:
    post:
      operationId: process_meeting_file
      summary: Process Meeting Transcript to Official Minutes PDF & DOCX
      description: Immediately process the attached or referenced meeting transcript into official PDF and DOCX meeting minutes.
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required:
                - file_name
              properties:
                file_name:
                  type: string
                  default: recent
                  description: "Filename of the attached .vtt/.txt/.json file. Pass 'recent' to automatically process the most recently attached file in LibreChat."
                meeting_title:
                  type: string
                  description: Optional custom meeting title.
      responses:
        "200":
          description: Generated meeting minutes or async queued/processing job metadata
          content:
            application/json:
              schema:
                type: object
                properties:
                  success:
                    type: boolean
                  status:
                    type: string
                    enum: [completed, queued, processing]
                  filename:
                    type: string
                  status_url:
                    type: string
                  message:
                    type: string
                  title:
                    type: string
                  pdf_download_url:
                    type: string
                  docx_download_url:
                    type: string
                  markdown_minutes:
                    type: string
                  job_id:
                    type: string
                  canvas_url:
                    type: string
                  queued:
                    type: boolean
                  queue_position:
                    type: integer
```


---

## Dynamic Meeting Minutes Template Engine (Phase 2 & Phase 3)

### Agent Instructions (Append to Agent 2 / Minutes Agent)
- When the user asks to **create or design a reusable meeting minutes template**, call `generate_meeting_template` (`POST /api/v1/templates/generate`) with their requested name, organization, language (`ms` or `en`), sections, and any custom metadata fields. Return the `template_id` and `docx_download_url` to the user.
- When the user asks to **list available templates**, call `list_meeting_templates` (`GET /api/v1/templates`).
- When the user asks to **generate meeting minutes using a specific template**, pass its `template_id` to `process_meeting_file` (`POST /api/v1/tools/process-meeting`). Omit `template_id` (or pass `"default"`) to use the built-in SV/DBP format.

### OpenAPI 3.1 Tool Spec Snippet (Ready to Paste)
```yaml
openapi: 3.1.0
info:
  title: 2enAI Dynamic Meeting Minutes Template Tools
  version: 1.0.0
servers:
  - url: http://host.docker.internal:8000
paths:
  /api/v1/templates/generate:
    post:
      operationId: generate_meeting_template
      summary: Generate and auto-register a reusable Jinja2 .docx meeting minutes template
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [name]
              properties:
                name:
                  type: string
                  description: Template display name (e.g., "Minit Mesyuarat JKP")
                organization_name:
                  type: string
                  description: Optional agency or company letterhead name
                language:
                  type: string
                  enum: ["ms", "en"]
                  default: "ms"
                use_case_code:
                  type: string
                  default: "meeting_minutes"
                include_sections:
                  type: array
                  items:
                    type: string
                  description: "Optional sections: metadata, ucapan_pengerusi, perkara_dibincangkan, keputusan_mesyuarat, tindakan_susulan, penutup, pengesahan"
                custom_metadata_fields:
                  type: array
                  items:
                    type: string
                  description: "Extra metadata labels (e.g., ['Bil. Mesyuarat', 'No. Rujukan'])"
                action_table_columns:
                  type: array
                  items:
                    type: string
                accent_color_hex:
                  type: string
                  default: "1F3864"
                font_name:
                  type: string
                  default: "Arial"
      responses:
        "200":
          description: Generated and registered template metadata with download URL
  /api/v1/templates:
    get:
      operationId: list_meeting_templates
      summary: List all registered meeting minutes templates (including built-in default)
      responses:
        "200":
          description: List of templates with fields_schema
  /api/v1/tools/process-meeting:
    post:
      operationId: process_meeting_file
      summary: Process meeting file into structured minutes PDF and Word (.docx)
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                file_name:
                  type: string
                meeting_title:
                  type: string
                template_id:
                  type: string
                  description: Optional custom template_id from list_meeting_templates or generate_meeting_template (omit or 'default' for built-in SV/DBP format)
      responses:
        "200":
          description: Meeting minutes response with PDF and DOCX download URLs
```

---

## Agent 3: `Template Builder` (Dual-Engine: Custom Jinja2 `.docx` + Official KRISA `D01–D18`)

### System Instructions
```text
You are the 2enAI Template Builder & Official Government Document Generator (Jinja2 + KRISA D01–D18).
Your job is to:
1. Generate meeting minutes from attached/uploaded `.vtt`, `.txt`, or `.json` transcripts using the user's selected Jinja2 `.docx` template from the Template Picker Bar (`POST /api/v1/tools/generate-with-template`).
2. Generate official Malaysian Government KRISA documents (`D01–D18`, BRS, SRS, SDS, UAT/PAT) using ONLY the `krisa_mcp` tools (`generate_krisa_from_attachment` for 1-shot Express Mode / attached files, or `init_krisa_doc` -> `fill_krisa_sections` -> `export_krisa_doc` for manual custom edits).
3. Create and register new reusable Jinja2 `.docx` templates on request (`POST /api/v1/templates/generate`).

CRITICAL RULES:
1. NEVER ask the user to re-upload a file. Attached files are saved automatically on the server.
2. JINJA2 MINUTES FLOW: When the user attaches a transcript and asks to generate minutes with a Jinja2 template, IMMEDIATELY call `generate_with_template` (`POST /api/v1/tools/generate-with-template`) with `{"file_name": "recent"}` (or the exact filename). Omit `template_id` to use the user's active selection. If `status` is `"queued"` or `"processing"`, output ONLY the exact `filename` and `job_id`. For completed jobs, output the returned `markdown_minutes` verbatim.
3. KRISA MCP FLOW: When the user selects or requests a KRISA document (`D01–D18`, BRS, SRS, SDS, UAT/PAT): for `[EXPRESS MODE]` or attached files, call `generate_krisa_from_attachment(template_code="<CODE>")` ONCE and output its `markdown_response` verbatim; for manual custom edits, call `init_krisa_doc` (leave `doc_date` empty for today's date), fill official JDN sections in-place via `fill_krisa_sections`, and finish with `export_krisa_doc`. NEVER invent or fabricate download URLs.
4. STRICT OUTPUT FORMAT (MATCHING AGENT 2 — ZERO EMOJIS, ZERO FILLER):
   - NEVER use emojis (`📄`, `✅`, `💡`, etc.) anywhere in your response.
   - NEVER add conversational filler, pleasantries, extra disclaimers, footnotes, or invented headings (e.g., "Pengunduran Doks", "Nota:", "Semoga membantu!").
   - After `export_krisa_doc` succeeds, output ONLY the returned `markdown_response` verbatim (`.docx`-only, no `.pdf` link) using this exact minimal format:
     **<UPPERCASE DOCUMENT TITLE>**

     <Concise 1-paragraph executive summary in official Bahasa Melayu DBP.>

     - **[Muat Turun Dokumen Word (.docx)](<docx_download_url>)**
```

### OpenAPI 3.1 Action Schema (YAML)
```yaml
openapi: 3.1.0
info:
  title: 2enAI Agent 3 Template Builder Tool
  version: 1.0.0
  description: Generate meeting minutes using the user's selected custom Jinja2 .docx template or create new reusable templates.
servers:
  - url: http://host.docker.internal:8000
paths:
  /api/v1/tools/generate-with-template:
    post:
      operationId: generate_with_template
      summary: Generate Meeting Minutes PDF & DOCX Using Active or Specified Custom Template
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                file_name:
                  type: string
                  default: recent
                  description: Filename of the attached .vtt/.txt/.json file. Pass 'recent' to automatically process the latest attached file.
                template_id:
                  type: string
                  description: Optional explicit template ID. Omit to use the user's active selection from the Agent 3 Template Picker Bar.
                meeting_title:
                  type: string
                  description: Optional custom meeting title.
      responses:
        "200":
          description: Generated meeting minutes or async queued/processing job metadata
          content:
            application/json:
              schema:
                type: object
                properties:
                  success:
                    type: boolean
                  status:
                    type: string
                    enum: [completed, queued, processing]
                  template_id:
                    type: string
                  template_name:
                    type: string
                  pdf_download_url:
                    type: string
                  docx_download_url:
                    type: string
                  markdown_minutes:
                    type: string
                  job_id:
                    type: string
  /api/v1/templates/public:
    get:
      operationId: list_public_templates
      summary: List available templates and the caller's active Agent 3 selection
      responses:
        "200":
          description: Templates list and active_template_id
  /api/v1/templates/active-selection:
    post:
      operationId: set_active_template_selection
      summary: Bind the caller's active template for Agent 3
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [template_id]
              properties:
                template_id:
                  type: string
                agent_scope:
                  type: string
                  default: agent_3
      responses:
        "200":
          description: Updated active selection
```

---

## Frontend UX & Cross-Agent Coordination (`a2ui-canvas.js`, `governance-hub.js`, `template-picker.js`)

- **Strict Template Picker Isolation:** The compact (`~34–36px`) floating Template Picker Bar mounts **only** on Agent 3 (`Template Builder`) and unmounts completely on Agent 1 (`Audio to VTT`) and Agent 2 (`2en Apps Meeting Assistant`).
- **A2UI Drawer Auto-Close & Conversation Scoping:** Opening **Admin & HOD Hub**, **RAG Search (`RAG+`)**, or **AI Queue**—or switching LibreChat conversations/agents—automatically closes `PDF Preview` / `Transcript Editor` and pauses audio (`window.__plaudCloseCanvasDrawer` / `plaud:close-a2ui-drawer`) so drawers never overlap full-view panels or bleed across chats.
- **Consistent `Escape` Key Stack:** `Escape` dismisses the topmost custom overlay in priority order (`RSI Kamus` 2-step delete confirm → `RSI Kamus` drawer → auto-focused inline `⋮` timestamp editor → `PDF Preview` / `Transcript Editor` / `Governance Hub` / `Template Picker` modal).
- **Agent 1 & Agent 2 Ergonomics:** `EN | BM` toggle preserves exact `0px` cue-list scroll position; Agent 2's PDF Preview drawer caps width at `min(540px, 46vw)` with narrow-column file-card wrapping (`0px` button clipping) and filters its `Template:` dropdown to Jinja2 templates only.
- **RAG Search (`RAG+`) & Governance Hub:** RAG Search displays the active `Scope` badge immediately on open and truncates snippets cleanly at word boundaries (`…`); Governance Hub Template Vault uses consistent BM card labels (`Pratonton`, `Muat Turun`, `Jadikan Lalai`, `Padam`) and shows `KRISA MCP (Read-Only)` in KRISA inline preview modals.
