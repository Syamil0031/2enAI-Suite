"""
Standalone CPU-Only Draw.io & Thesis Document MCP Server (Phase 4 / Task 4 & 5).

Supports:
  - streamable-http transport on port 8004 by default (for Docker LibreChat)
  - --stdio flag for local stdio MCP clients

Usage:
  python drawio_mcp_server.py                # streamable-http on 0.0.0.0:8004
  python drawio_mcp_server.py --port 8004    # custom port
  python drawio_mcp_server.py --stdio        # stdio transport
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Dict, List, Optional

# Ensure sibling modules in ai-service/ are importable
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse

from drawio_engine import (
    FlowchartDiagramSpec,
    PipelineDiagramSpec,
    UseCaseDiagramSpec,
    build_flowchart_drawio,
    build_pipeline_drawio,
    build_usecase_drawio,
)
from thesis_docx_exporter import ThesisDocumentRequest, export_thesis_docx

PUBLIC_BASE_URL = os.getenv("PUBLIC_BASE_URL", "http://localhost:8000").rstrip("/")
_ACTIVE_PORT = int(os.getenv("DRAWIO_MCP_PORT", "8004"))

mcp = MCPServer("2enai-drawio-thesis")


@mcp.custom_route("/health", methods=["GET"])
async def health_check(request: Request) -> JSONResponse:
    return JSONResponse({"status": "ok", "service": "drawio-thesis", "port": _ACTIVE_PORT})


@mcp.tool()
def draft_usecase_diagram(
    title: str,
    system_name: str,
    actors: List[str],
    use_cases: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Draft a UML Use Case diagram as a valid .drawio XML file and high-DPI .png image.
    Each item in use_cases: {id, name, actors: [str], includes?: [str], extends?: [str]}.
    """
    spec = UseCaseDiagramSpec(title=title, system_name=system_name, actors=actors, use_cases=use_cases)
    res = build_usecase_drawio(spec)
    res["drawio_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['drawio_filename']}"
    res["png_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['png_filename']}"
    return res


@mcp.tool()
def draft_flowchart_diagram(
    title: str,
    nodes: List[Dict[str, Any]],
    edges: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Draft a Flowchart diagram as a valid .drawio XML file and high-DPI .png image.
    Each node: {id, label, type: 'start'|'end'|'process'|'decision'|'io'}.
    Each edge: {source, target, label?: str}.
    """
    spec = FlowchartDiagramSpec(title=title, nodes=nodes, edges=edges)
    res = build_flowchart_drawio(spec)
    res["drawio_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['drawio_filename']}"
    res["png_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['png_filename']}"
    return res


@mcp.tool()
def draft_pipeline_diagram(
    title: str,
    stages: List[Dict[str, Any]],
    connections: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """
    Draft a Pipeline Architecture diagram as a valid .drawio XML file and high-DPI .png image.
    Each stage: {id, name, description?: str, inputs?: [str], outputs?: [str], component?: str}.
    connections defaults to sequential flow if omitted.
    """
    spec = PipelineDiagramSpec(title=title, stages=stages, connections=connections)
    res = build_pipeline_drawio(spec)
    res["drawio_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['drawio_filename']}"
    res["png_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{res['png_filename']}"
    return res


@mcp.tool()
def export_thesis_document(
    document_title: str = "Reka Bentuk dan Seni Bina Sistem",
    chapter_number: str = "3",
    language: str = "ms",
    introduction: str = "",
    diagram_ids: Optional[List[str]] = None,
    sections: Optional[List[Dict[str, Any]]] = None,
    convert_to_pdf: bool = True,
) -> Dict[str, Any]:
    """
    Export a formal academic thesis-format Word (.docx) document (A4, 4cm left binding margin,
    Times New Roman 12pt, 1.5 line spacing, embedded Rajah/Figure PNGs + Jadual/Table data tables)
    with optional hybrid PDF conversion.

    All parameters are optional. If sections or diagram_ids are omitted or simplified,
    this tool automatically embeds the most recently drafted Use Case, Flowchart, and Pipeline
    diagrams and generates their formal academic data tables.

    IMPORTANT FOR RESPONSE FORMATTING: Always present download links using Markdown
    separated by ` / ` (e.g., `[Drawio](url) / [PNG](url)`). NEVER use `<br>` or raw HTML tags.
    """
    req = ThesisDocumentRequest(
        document_title=document_title or "Reka Bentuk dan Seni Bina Sistem",
        chapter_number=chapter_number,
        language=language or "ms",
        introduction=introduction or None,
        diagram_ids=diagram_ids,
        sections=sections or [],
        convert_to_pdf=convert_to_pdf,
    )
    res = export_thesis_docx(req)
    res["docx_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/docx/{res['docx_filename']}"
    if res.get("pdf_filename"):
        res["pdf_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/pdf/{res['pdf_filename']}"

    doc_links = [f"[Muat Turun Word (.docx)]({res['docx_download_url']})"]
    if res.get("pdf_download_url"):
        doc_links.append(f"[Muat Turun PDF (.pdf)]({res['pdf_download_url']})")

    md_lines = [
        f"Dokumen tesis **{req.document_title}** (Bab {req.chapter_number}) berjaya dijana.",
        f"- **Dokumen Rasmi:** {' / '.join(doc_links)}",
    ]
    for d in res.get("diagrams_included") or []:
        if d.get("drawio_filename"):
            d["drawio_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{d['drawio_filename']}"
        if d.get("png_filename"):
            d["png_download_url"] = f"{PUBLIC_BASE_URL}/api/v1/diagrams/{d['png_filename']}"
        d_links = []
        if d.get("drawio_download_url"):
            d_links.append(f"[Drawio]({d['drawio_download_url']})")
        if d.get("png_download_url"):
            d_links.append(f"[PNG]({d['png_download_url']})")
        if d_links:
            md_lines.append(f"- **{d.get('title') or d.get('diagram_type')}:** {' / '.join(d_links)}")

    res["markdown_summary"] = "\n".join(md_lines)
    return res


def main() -> None:
    parser = argparse.ArgumentParser(description="2enAI Draw.io & Thesis Exporter MCP Server")
    parser.add_argument("--stdio", action="store_true", help="Run over stdio instead of streamable-http")
    parser.add_argument("--host", type=str, default=os.getenv("DRAWIO_MCP_HOST", "0.0.0.0"), help="HTTP bind host")
    parser.add_argument("--port", type=int, default=int(os.getenv("DRAWIO_MCP_PORT", "8004")), help="HTTP port")
    args = parser.parse_args()

    global _ACTIVE_PORT
    _ACTIVE_PORT = args.port

    if args.stdio:
        mcp.run(transport="stdio")
    else:
        mcp.run(transport="streamable-http", host=args.host, port=args.port)


if __name__ == "__main__":
    main()
