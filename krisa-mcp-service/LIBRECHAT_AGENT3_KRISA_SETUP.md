# LibreChat Agent 3 (`Template Builder`) — KRISA MCP Integration Guide

This guide connects the CPU-only **KRISA MCP Microservice (`:8003`)** to LibreChat so **Agent 3 (`Template Builder`)** operates as a **Dual-Engine** document builder:
- **Jinja2 Engine (`:8000`)**: Corporate templates (`generate-with-template`).
- **KRISA MCP Engine (`:8003`)**: Official Malaysian Government KRISA documents (`BRS`, `SRS`, `SDS`, `UAT_FAT`, `KERTAS_KERJA`) using strict XML cloning and post-generation compliance linting.

---

## 1. `librechat.yaml` (`mcpServers` Block)

Add the following block under `mcpServers:` in your `librechat.yaml`:

```yaml
mcpServers:
  krisa_mcp:
    type: streamable-http
    url: http://host.docker.internal:8003/mcp/
    timeout: 60000
    initTimeout: 15000
```

> **Note:** Restart LibreChat after updating `librechat.yaml`, then enable the `krisa_mcp` MCP server tools in **Agent 3 (`Template Builder`)** settings.

---

## 2. Compact Routing Instruction for Agent 3 (`qwen3:4b` / `OLLAMA_NUM_CTX=4096`)

Append these **3 lines** to Agent 3's System Instructions:

```text
DUAL-ENGINE ROUTING & STRICT OUTPUT:
- For KRISA documents (D01–D18, BRS, SRS, SDS, UAT/PAT, or engine_type=krisa_mcp), call `init_krisa_doc` (leave `doc_date` empty), fill sections in-place via `target_section` matching `available_sections`, and finish with `export_krisa_doc`; for Jinja2 templates, use `generate-with-template`.
- Write official Bahasa Melayu DBP only (never Indonesian terms), never leave empty headings, and NEVER fabricate URLs.
- ZERO EMOJIS, ZERO FILLER, ZERO DISCLAIMERS OR INVENTED HEADINGS: Output ONLY the tool's `markdown_response` (`.docx`-only for KRISA) or `markdown_minutes` verbatim — bold uppercase title, 1-paragraph summary, and exact tool-returned download link(s).
```

---

## 3. Frontend UX & Live Verification Notes
- **Compact Floating Template Picker Bar (`ai-service/static/template-picker.js`):** Renders exclusively on Agent 3 (`~34–36px` tall, snug `6px` above the composer with zero dead-space clipping), listing Jinja2 templates alongside all 18 `[KRISA MCP]` (`D01`–`D18`) templates with an `Escape`-dismissible preview modal.
- **Template Vault Read-Only Parity (`ai-service/static/governance-hub.js`):** Built-in `krisa_d01`–`krisa_d18` templates display a `KRISA MCP (Read-Only)` badge in both the Brick View grid and inline preview modal (hiding `Jadikan Lalai` and Jinja2 variable chips), enforced on the backend (`DELETE` → HTTP 403, `set-default` → HTTP 400).
- **Quick Health & Regression Check:**
  ```powershell
  curl.exe -fsS http://localhost:8003/health
  .\krisa-mcp-service\.venv\Scripts\pytest.exe krisa-mcp-service\tests\test_krisa_mcp_phase2.py -v
  ```
  *(Verified: `20 passed, 1 skipped` — all 18 official JDN templates `D01`–`D18` pass OOXML integrity and `.docx`-only export checks.)*
