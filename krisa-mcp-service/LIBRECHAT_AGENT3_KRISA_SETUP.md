# LibreChat Agent 3 (`Template Builder`) — KRISA MCP Integration Guide

This guide connects the CPU-only **KRISA MCP Microservice (`:8003`)** to LibreChat so **Agent 3 (`Template Builder`)** operates as a **Dual-Engine** document builder:
- **Jinja2 Engine (`:8000`)**: Corporate templates (`generate-with-template`).
- **KRISA MCP Engine (`:8003`)**: All **18 official Malaysian Government JDN KRISA templates (`D01`–`D18`)** plus legacy aliases (`BRS`, `SRS`, `SDS`, `UAT_FAT`, `KERTAS_KERJA`), powered by a 11-tool FastMCP surface (`generate_krisa_from_attachment` 1-shot Express Mode, strict XML cloning, front-matter stop-guards, header-mapped 4-col/5-col revision tables, official government acronym glossary, and post-generation DBP compliance linting).

---

## 1. `librechat.yaml` (`mcpServers` Block)

Add the following block under `mcpServers:` in your `librechat.yaml`:

```yaml
mcpServers:
  krisa_mcp:
    type: streamable-http
    url: http://host.docker.internal:8003/mcp/
    timeout: 120000
    initTimeout: 15000
```

> **Note:** Restart LibreChat after updating `librechat.yaml`, then enable the `krisa_mcp` MCP server tools in **Agent 3 (`Template Builder`)** settings.

---

## 2. Compact Routing Instruction for Agent 3 (`qwen3:4b` / `OLLAMA_NUM_CTX=4096`)

Append these **3 lines** to Agent 3's System Instructions:

```text
DUAL-ENGINE ROUTING & STRICT OUTPUT:
- For KRISA documents (D01–D18, BRS, SRS, SDS, UAT/PAT, or engine_type=krisa_mcp): for `[EXPRESS MODE]` or attached files, call `generate_krisa_from_attachment(template_code="<CODE>")` ONCE and output its `markdown_response` verbatim; for manual custom edits, call `init_krisa_doc` (leave `doc_date` empty), `fill_krisa_sections`, and `export_krisa_doc`. For Jinja2 templates, use `generate-with-template`.
- Write official Bahasa Melayu DBP only (never Indonesian terms), never leave empty headings, and NEVER fabricate URLs.
- ZERO EMOJIS, ZERO FILLER, ZERO DISCLAIMERS OR INVENTED HEADINGS: Output ONLY the tool's `markdown_response` (`.docx`-only for KRISA) or `markdown_minutes` verbatim — bold uppercase title, 1-paragraph summary, and exact tool-returned download link(s).
```

---

## 3. Cold-Boot Startup, Frontend UX & Live Verification Notes
- **Cold-Boot Startup Order (`Jalankan_PLAUD_RUST.bat`):** `krisa-mcp-service` launches at **Step 5 (before LibreChat at Step 6)** via `krisa-mcp-service\.venv\Scripts\python.exe -m uvicorn server:app --host 0.0.0.0 --port 8003`, skips spawning duplicates if `http://127.0.0.1:8003/health` is already `200 OK`, and waits for `/health` readiness before Docker/LibreChat starts so all 11 `krisa_mcp` tools connect cleanly on first boot.
- **Compact Floating Template Picker Bar (`ai-service/static/template-picker.js`):** Renders exclusively on Agent 3 (`~34–36px` tall, snug `6px` above the composer with zero dead-space clipping), listing Jinja2 templates alongside all 18 `[KRISA MCP]` (`D01`–`D18`) templates with an `Escape`-dismissible preview modal.
- **Template Vault Read-Only Parity (`ai-service/static/governance-hub.js`):** Built-in `krisa_d01`–`krisa_d18` templates display a `KRISA MCP (Read-Only)` badge in both the Brick View grid and inline preview modal (hiding `Jadikan Lalai` and Jinja2 variable chips), enforced on the backend (`DELETE` → HTTP 403, `set-default` → HTTP 400).
- **Quick Health & Regression Check:**
  ```powershell
  curl.exe -fsS http://127.0.0.1:8003/health
  .\krisa-mcp-service\.venv\Scripts\pytest.exe krisa-mcp-service\tests\test_krisa_mcp_phase2.py -v
  ```
  *(Verified: `36 passed, 1 skipped`, `"tools_count": 11` — all 18 official JDN templates `D01`–`D18` pass OOXML integrity, tail-safe context selection, front-matter stop-guard, 5-column `Pindaan Dokumen` alignment, DBP/acronym normalization, and `.docx`-only export checks.)*
