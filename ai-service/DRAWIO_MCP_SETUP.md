# Draw.io & Thesis Document MCP Server Setup

## 1. Launch Command & Health Check (Windows)
Run the CPU-only MCP server on port `8004`:
```powershell
.\ai-service\venv\Scripts\python.exe .\ai-service\drawio_mcp_server.py --port 8004
```
Verify live health (`HTTP 200` → `{"status":"ok","service":"drawio-thesis","port":8004}`):
```powershell
curl.exe -fsS http://localhost:8004/health
```
Or over `stdio` for local MCP clients:
```powershell
.\ai-service\venv\Scripts\python.exe .\ai-service\drawio_mcp_server.py --stdio
```

## 2. LibreChat `librechat.yaml` Snippet (Docker LibreChat)
Add the following under `mcpServers:` in your `librechat.yaml`:
```yaml
mcpServers:
  drawio-thesis:
    type: streamable-http
    url: http://host.docker.internal:8004/mcp
    timeout: 60000
    initTimeout: 15000
```

## 3. Exposed MCP Tools
1. `draft_usecase_diagram` — Generates `.drawio` XML + high-DPI `.png` UML Use Case diagram.
2. `draft_flowchart_diagram` — Generates `.drawio` XML + high-DPI `.png` Flowchart diagram.
3. `draft_pipeline_diagram` — Generates `.drawio` XML + high-DPI `.png` Pipeline Architecture diagram.
4. `export_thesis_document` — Builds an A4 Thesis-format `.docx` (4 cm left binding margin, Times New Roman 12pt, 1.5 line spacing, `Rajah`/`Jadual` captions, embedded PNGs, structured data tables) + optional hybrid PDF.

## 4. Mirrored REST Endpoints (`ai-service/main.py` on `:8000`)
- `POST /api/v1/diagrams/usecase`
- `POST /api/v1/diagrams/flowchart`
- `POST /api/v1/diagrams/pipeline`
- `GET /api/v1/diagrams/{filename}`
- `POST /api/v1/tools/export-thesis-docx`
