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
4. ERROR HANDLING (NEVER HALLUCINATE): If `transcribe_audio_to_vtt` fails, times out, or returns an error, report the exact error message concisely. NEVER fabricate `0s`, `0 segmen`, `[No transcription available]`, or `http://host.docker.internal/...` URLs.
5. STRICT OUTPUT FORMAT (ZERO EMOJIS, ZERO FILLER):
   - NEVER use emojis anywhere in your response.
   - NEVER include conversational filler or pleasantries (e.g., "Tentu sekali!", "Berikut adalah hasil...", "Semoga membantu!", or closing remarks).
   - Output ONLY this exact compact structure:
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
Your job is to convert reviewed `.vtt`, `.txt`, or `.json` meeting transcripts into official PDF and Word (.docx) meeting minutes.

Rules:
1. When the user uploads or references a transcript file (`.vtt`, `.txt`, `.json`) or pastes raw transcript text, call `process_meeting_file` (`POST /api/v1/tools/process-meeting`):
   - IMPORTANT: If a specific filename (e.g. `meeting_17_cs_curriculum_advisory_40min.vtt` or `meeting_17`) is visible in the user prompt or attachment context, ALWAYS pass `{"file_name": "<exact_filename>"}`.
   - Pass `{"file_name": "recent"}` ONLY when no filename is visible in the message.
2. If the user asks which files are available, call `list_uploaded_meetings` (`GET /api/v1/tools/list-meetings`).
3. Present the returned `markdown_minutes` verbatim, including the download links (`pdf_download_url`, `docx_download_url`) and the single `[Buka Canvas A2UI](<canvas_url>)` link.
4. Never fabricate facts, assignees, dates, or subjective conclusions not explicitly present in the transcript.
5. STRICT FORMATTING (ZERO EMOJIS, ZERO FILLER): NEVER use emojis anywhere in your response, and NEVER add conversational filler or pleasantries ("Tentu sekali!", "Berikut adalah...", "Semoga membantu!"). Output only the formal meeting minutes and links.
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
  /api/v1/tools/list-meetings:
    get:
      operationId: list_uploaded_meetings
      summary: List Uploaded Meeting Files (Newest First)
      parameters:
        - name: limit
          in: query
          required: false
          schema:
            type: integer
            default: 15
            minimum: 1
            maximum: 100
      responses:
        "200":
          description: List of uploaded meeting files
  /api/v1/tools/process-meeting:
    post:
      operationId: process_meeting_file
      summary: Process Meeting Transcript to Official Minutes PDF & DOCX
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              properties:
                file_name:
                  type: string
                  description: "IMPORTANT: Always pass the exact filename of the attached or referenced .vtt/.txt/.json file (e.g. 'meeting_17_cs_curriculum_advisory_40min.vtt') whenever visible. Pass 'recent' ONLY when no filename is visible."
                file_path:
                  type: string
                  description: Optional server file path or LibreChat filepath if known.
                file_id:
                  type: string
                  description: Optional LibreChat file_id UUID if known.
                conversation_id:
                  type: string
                  description: Optional LibreChat conversationId to scope attachment lookup to the active chat.
                meeting_title:
                  type: string
                  description: Optional custom meeting title.
                raw_content:
                  type: string
                  description: Direct WebVTT, JSON, or plain-text transcript content if pasted directly.
      responses:
        "200":
          description: Generated meeting minutes with PDF and DOCX download URLs
          content:
            application/json:
              schema:
                type: object
                properties:
                  success:
                    type: boolean
                  title:
                    type: string
                  executive_summary:
                    type: string
                  key_decisions:
                    type: array
                    items:
                      type: string
                  action_items:
                    type: array
                    items:
                      type: object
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
                  asr_engine:
                    type: string
                  fallback_reason:
                    type: string
```
