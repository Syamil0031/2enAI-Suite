"""
Draw.io Diagram Builder & High-DPI PNG Renderer (Phase 4 / Task 4).

100% CPU-only, deterministic mxGraph XML generator + Draw.io CLI / Pillow PNG renderer
supporting 3 formal diagram types:
  1. Use Case Diagram (UML actors, system boundary, elliptical use cases, connectors)
  2. Flowchart Diagram (start/end, process, decision, I/O shapes, orthogonal edges)
  3. Pipeline Architecture Diagram (stage cards, component badges, directional flow)
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import shutil
import subprocess
import textwrap
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from PIL import Image, ImageDraw, ImageFont
from pydantic import BaseModel, Field

logger = logging.getLogger("2enai.drawio_engine")

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_DIAGRAMS_DIR = BASE_DIR / "generated_diagrams"
DEFAULT_DIAGRAMS_DIR.mkdir(parents=True, exist_ok=True)


# ---------------------------------------------------------------------------
# Pydantic Specifications
# ---------------------------------------------------------------------------

class UseCaseItem(BaseModel):
    id: str
    name: str
    actors: List[str] = Field(default_factory=list)
    includes: List[str] = Field(default_factory=list)
    extends: List[str] = Field(default_factory=list)


class UseCaseDiagramSpec(BaseModel):
    title: str = Field(..., min_length=1)
    system_name: str = Field(default="Sistem")
    actors: List[str] = Field(default_factory=list)
    use_cases: List[UseCaseItem] = Field(default_factory=list)


class FlowchartNode(BaseModel):
    id: str
    label: str
    type: Literal["start", "end", "process", "decision", "io"] = "process"


class FlowchartEdge(BaseModel):
    source: str
    target: str
    label: Optional[str] = None


class FlowchartDiagramSpec(BaseModel):
    title: str = Field(..., min_length=1)
    nodes: List[FlowchartNode] = Field(default_factory=list)
    edges: List[FlowchartEdge] = Field(default_factory=list)


class PipelineStage(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    inputs: List[str] = Field(default_factory=list)
    outputs: List[str] = Field(default_factory=list)
    component: Optional[str] = None


class PipelineConnection(BaseModel):
    source: str
    target: str
    label: Optional[str] = None


class PipelineDiagramSpec(BaseModel):
    title: str = Field(..., min_length=1)
    stages: List[PipelineStage] = Field(default_factory=list)
    connections: Optional[List[PipelineConnection]] = None


# ---------------------------------------------------------------------------
# Helpers: Draw.io CLI & Pillow Fonts/Drawing
# ---------------------------------------------------------------------------

def _safe_slug(text: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", (text or "diagram").strip()).strip("_")
    return (slug[:48] or "diagram").lower()


def find_drawio_cli() -> Optional[str]:
    """Locate Draw.io Desktop CLI on PATH or standard Windows install path."""
    for name in ("draw.io", "drawio"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        r"C:\Program Files\draw.io\draw.io.exe",
        r"C:\Program Files (x86)\draw.io\draw.io.exe",
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def _try_render_via_drawio_cli(drawio_path: str, png_path: str, timeout_sec: float = 45.0) -> bool:
    cli = find_drawio_cli()
    if not cli:
        return False
    try:
        res = subprocess.run(
            [cli, "--export", "--format", "png", "--scale", "2", "--output", png_path, drawio_path],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
            check=False,
        )
        return res.returncode == 0 and os.path.isfile(png_path) and os.path.getsize(png_path) > 100
    except Exception as exc:
        logger.warning("Draw.io CLI export failed: %s", exc)
        return False


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf", "DejaVuSans-Bold.ttf"]
        if bold
        else [r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf", "DejaVuSans.ttf"]
    )
    for path in candidates:
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                pass
    return ImageFont.load_default()


def _draw_centered_multiline(
    draw: ImageDraw.ImageDraw,
    box: Tuple[float, float, float, float],
    text: str,
    font: ImageFont.ImageFont,
    fill: str = "#0F172A",
    max_chars: int = 24,
) -> None:
    lines = textwrap.wrap(str(text or ""), width=max_chars) or [""]
    x0, y0, x1, y1 = box
    cx = (x0 + x1) / 2.0
    cy = (y0 + y1) / 2.0
    line_heights = []
    line_widths = []
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        line_widths.append(bb[2] - bb[0])
        line_heights.append(max(12, bb[3] - bb[1]))
    total_h = sum(line_heights) + max(0, len(lines) - 1) * 4
    cur_y = cy - total_h / 2.0
    for ln, lw, lh in zip(lines, line_widths, line_heights):
        draw.text((cx - lw / 2.0, cur_y), ln, fill=fill, font=font)
        cur_y += lh + 4


def _draw_arrow(
    draw: ImageDraw.ImageDraw,
    p1: Tuple[float, float],
    p2: Tuple[float, float],
    color: str = "#334155",
    width: int = 2,
    dashed: bool = False,
    label: Optional[str] = None,
    font: Optional[ImageFont.ImageFont] = None,
) -> None:
    x1, y1 = p1
    x2, y2 = p2
    if dashed:
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / 12))
        for i in range(0, steps, 2):
            t0 = i / steps
            t1 = min(1.0, (i + 1) / steps)
            draw.line(
                [(x1 + (x2 - x1) * t0, y1 + (y2 - y1) * t0), (x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1)],
                fill=color,
                width=width,
            )
    else:
        draw.line([(x1, y1), (x2, y2)], fill=color, width=width)

    angle = math.atan2(y2 - y1, x2 - x1)
    head_len = 10
    head_ang = math.pi / 6.5
    p_left = (x2 - head_len * math.cos(angle - head_ang), y2 - head_len * math.sin(angle - head_ang))
    p_right = (x2 - head_len * math.cos(angle + head_ang), y2 - head_len * math.sin(angle + head_ang))
    draw.polygon([(x2, y2), p_left, p_right], fill=color)

    if label and font:
        mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        bb = draw.textbbox((0, 0), label, font=font)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        draw.rectangle([mx - tw / 2 - 4, my - th / 2 - 2, mx + tw / 2 + 4, my + th / 2 + 2], fill="#FFFFFF")
        draw.text((mx - tw / 2, my - th / 2), label, fill="#1E293B", font=font)


def _draw_stick_actor(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    label: str,
    font: ImageFont.ImageFont,
) -> None:
    # Head
    draw.ellipse([cx - 12, cy - 36, cx + 12, cy - 12], outline="#1F3864", width=2, fill="#EFF6FF")
    # Body
    draw.line([(cx, cy - 12), (cx, cy + 16)], fill="#1F3864", width=2)
    # Arms
    draw.line([(cx - 18, cy - 2), (cx + 18, cy - 2)], fill="#1F3864", width=2)
    # Legs
    draw.line([(cx, cy + 16), (cx - 14, cy + 36)], fill="#1F3864", width=2)
    draw.line([(cx, cy + 16), (cx + 14, cy + 36)], fill="#1F3864", width=2)
    _draw_centered_multiline(draw, (cx - 65, cy + 40, cx + 65, cy + 72), label, font, fill="#0F172A", max_chars=18)


def _create_mxfile_root(diagram_name: str) -> Tuple[ET.Element, ET.Element]:
    mxfile = ET.Element("mxfile", host="2enAI-Suite", modified="2026-12-16T00:00:00.000Z", version="24.0.0")
    diagram = ET.SubElement(mxfile, "diagram", id=uuid.uuid4().hex[:10], name=diagram_name)
    model = ET.SubElement(
        diagram,
        "mxGraphModel",
        dx="1200",
        dy="800",
        grid="1",
        gridSize="10",
        guides="1",
        tooltips="1",
        connect="1",
        arrows="1",
        fold="1",
        page="1",
        pageScale="1",
        pageWidth="1169",
        pageHeight="827",
    )
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")
    return mxfile, root


def _add_vertex(root: ET.Element, cell_id: str, value: str, style: str, x: int, y: int, w: int, h: int, parent: str = "1") -> None:
    cell = ET.SubElement(root, "mxCell", id=cell_id, value=value, style=style, vertex="1", parent=parent)
    ET.SubElement(cell, "mxGeometry", x=str(x), y=str(y), width=str(w), height=str(h), **{"as": "geometry"})


def _add_edge(root: ET.Element, cell_id: str, source: str, target: str, style: str, value: str = "", parent: str = "1") -> None:
    cell = ET.SubElement(root, "mxCell", id=cell_id, value=value, style=style, edge="1", parent=parent, source=source, target=target)
    ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})


def _serialize_mxfile(mxfile: ET.Element) -> str:
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(mxfile, encoding="unicode")


def _save_diagram_sidecar(
    out_dir: Path,
    diagram_id: str,
    diagram_type: str,
    title: str,
    drawio_filename: str,
    png_filename: str,
    drawio_path: str,
    png_path: str,
    spec_dict: Dict[str, Any],
) -> str:
    meta = {
        "diagram_id": diagram_id,
        "diagram_type": diagram_type,
        "title": title,
        "drawio_filename": drawio_filename,
        "png_filename": png_filename,
        "drawio_path": drawio_path,
        "png_path": png_path,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "spec": spec_dict,
    }
    meta_path = out_dir / f"{diagram_id}.meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return str(meta_path)


def load_recent_diagrams(
    diagram_ids: Optional[List[str]] = None,
    output_dir: Optional[str] = None,
    max_age_minutes: int = 30,
) -> List[Dict[str, Any]]:
    """
    Load saved diagram sidecar metadata (.meta.json).
    - If diagram_ids is provided, loads those specific diagrams in order.
    - Otherwise, retrieves the most recent .meta.json for each diagram type
      (usecase, flowchart, pipeline) created within the last max_age_minutes.
    """
    out_dir = Path(output_dir) if output_dir else DEFAULT_DIAGRAMS_DIR
    if not out_dir.is_dir():
        return []

    if diagram_ids:
        found: List[Dict[str, Any]] = []
        for did in diagram_ids:
            clean_id = os.path.basename(str(did or "").strip())
            if not clean_id:
                continue
            meta_file = out_dir / f"{clean_id}.meta.json"
            if meta_file.is_file():
                try:
                    found.append(json.loads(meta_file.read_text(encoding="utf-8")))
                except Exception:
                    pass
        return found

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=max(1, int(max_age_minutes)))
    latest_by_type: Dict[str, Tuple[float, Dict[str, Any]]] = {}
    for meta_file in out_dir.glob("*.meta.json"):
        try:
            data = json.loads(meta_file.read_text(encoding="utf-8"))
            dtype = str(data.get("diagram_type") or "").strip().lower()
            if dtype not in ("usecase", "flowchart", "pipeline"):
                continue
            created_raw = data.get("created_at")
            if created_raw:
                dt = datetime.fromisoformat(str(created_raw).replace("Z", "+00:00"))
                if dt < cutoff:
                    continue
                ts = dt.timestamp()
            else:
                ts = meta_file.stat().st_mtime
            if dtype not in latest_by_type or ts > latest_by_type[dtype][0]:
                latest_by_type[dtype] = (ts, data)
        except Exception:
            continue

    ordered: List[Dict[str, Any]] = []
    for dtype in ("usecase", "flowchart", "pipeline"):
        if dtype in latest_by_type:
            ordered.append(latest_by_type[dtype][1])
    return ordered


def build_data_table_from_spec(
    meta: Dict[str, Any],
    language: str = "ms",
) -> Tuple[List[str], List[List[str]]]:
    """Deterministically convert a saved diagram sidecar spec into an academic (headers, rows) table."""
    lang = "en" if str(language or "ms").strip().lower().startswith("en") else "ms"
    dtype = str(meta.get("diagram_type") or "").strip().lower()
    spec = meta.get("spec") if isinstance(meta.get("spec"), dict) else {}

    if dtype == "usecase":
        headers = (
            ["ID", "Use Case", "Actors", "Relationships / Notes"]
            if lang == "en"
            else ["ID", "Use Case", "Aktor", "Hubungan / Catatan"]
        )
        rows: List[List[str]] = []
        for idx, uc in enumerate(spec.get("use_cases") or [], start=1):
            if not isinstance(uc, dict):
                continue
            uid = str(uc.get("id") or f"UC-{idx:02d}")
            name = str(uc.get("name") or "")
            actors = ", ".join(str(a) for a in (uc.get("actors") or [])) or "-"
            notes = []
            if uc.get("includes"):
                notes.append("<<include>> " + ", ".join(str(x) for x in uc["includes"]))
            if uc.get("extends"):
                notes.append("<<extend>> " + ", ".join(str(x) for x in uc["extends"]))
            rows.append([uid, name, actors, "; ".join(notes) if notes else "-"])
        return headers, rows

    if dtype == "flowchart":
        headers = (
            ["ID", "Step / Process", "Type", "Next Flow"]
            if lang == "en"
            else ["ID", "Langkah / Proses", "Jenis", "Aliran Seterusnya"]
        )
        edges_by_src: Dict[str, List[str]] = {}
        for e in spec.get("edges") or []:
            if isinstance(e, dict) and e.get("source"):
                lbl = f" ({e['label']})" if e.get("label") else ""
                edges_by_src.setdefault(str(e["source"]), []).append(f"{e.get('target', '')}{lbl}")
        rows = []
        for idx, n in enumerate(spec.get("nodes") or [], start=1):
            if not isinstance(n, dict):
                continue
            nid = str(n.get("id") or f"N{idx}")
            label = str(n.get("label") or "")
            ntype = str(n.get("type") or "process")
            nxt = ", ".join(edges_by_src.get(nid, [])) or "-"
            rows.append([nid, label, ntype, nxt])
        return headers, rows

    if dtype == "pipeline":
        headers = (
            ["Stage", "Component", "Inputs", "Outputs / Description"]
            if lang == "en"
            else ["Peringkat", "Komponen", "Input", "Output / Penerangan"]
        )
        rows = []
        for st in spec.get("stages") or []:
            if not isinstance(st, dict):
                continue
            name = str(st.get("name") or st.get("id") or "")
            comp = str(st.get("component") or "-")
            inputs = ", ".join(str(x) for x in (st.get("inputs") or [])) or "-"
            out_parts = []
            if st.get("outputs"):
                out_parts.append(", ".join(str(x) for x in st["outputs"]))
            if st.get("description"):
                out_parts.append(str(st["description"]))
            rows.append([name, comp, inputs, " — ".join(out_parts) if out_parts else "-"])
        return headers, rows

    return [], []


# ---------------------------------------------------------------------------
# 1. Use Case Diagram Builder
# ---------------------------------------------------------------------------

def build_usecase_drawio(
    spec: UseCaseDiagramSpec | Dict[str, Any],
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    s = spec if isinstance(spec, UseCaseDiagramSpec) else UseCaseDiagramSpec(**spec)
    out_dir = Path(output_dir) if output_dir else DEFAULT_DIAGRAMS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    diagram_id = f"uc_{_safe_slug(s.title)}_{uuid.uuid4().hex[:8]}"
    drawio_filename = f"{diagram_id}.drawio"
    png_filename = f"{diagram_id}.png"
    drawio_path = str(out_dir / drawio_filename)
    png_path = str(out_dir / png_filename)

    mxfile, root = _create_mxfile_root(s.title)

    # Collect actors
    actors = list(dict.fromkeys(list(s.actors) + [a for uc in s.use_cases for a in uc.actors]))
    if not actors:
        actors = ["Pengguna"]

    uc_count = max(1, len(s.use_cases))
    box_x, box_y, box_w = 280, 70, 560
    box_h = max(360, uc_count * 95 + 80)

    # System boundary
    _add_vertex(
        root,
        "sys_boundary",
        s.system_name,
        "rounded=0;whiteSpace=wrap;html=1;verticalAlign=top;fontStyle=1;fontSize=14;fillColor=#F8FAFC;strokeColor=#1F3864;strokeWidth=2;",
        box_x,
        box_y,
        box_w,
        box_h,
    )

    actor_ids: Dict[str, str] = {}
    actor_coords: Dict[str, Tuple[int, int]] = {}
    for idx, actor_name in enumerate(actors):
        aid = f"actor_{idx + 1}"
        actor_ids[actor_name] = aid
        # Place actors alternating left/right if > 3, else all left
        if idx < 4 or len(actors) <= 4:
            ax = 80
            ay = 130 + idx * 125
        else:
            ax = box_x + box_w + 110
            ay = 130 + (idx - 4) * 125
        actor_coords[actor_name] = (ax, ay)
        _add_vertex(
            root,
            aid,
            actor_name,
            "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;html=1;outlineConnect=0;strokeColor=#1F3864;fillColor=#EFF6FF;",
            ax - 15,
            ay - 30,
            30,
            60,
        )

    uc_ids: Dict[str, str] = {}
    uc_coords: Dict[str, Tuple[int, int, int, int]] = {}
    for idx, uc in enumerate(s.use_cases):
        uid = f"uc_{uc.id}"
        uc_ids[uc.id] = uid
        ux = box_x + 150
        uy = box_y + 55 + idx * 90
        uw, uh = 260, 58
        uc_coords[uc.id] = (ux, uy, uw, uh)
        _add_vertex(
            root,
            uid,
            uc.name,
            "ellipse;whiteSpace=wrap;html=1;fillColor=#DBEAFE;strokeColor=#1D4ED8;fontSize=12;fontStyle=0;",
            ux,
            uy,
            uw,
            uh,
        )

    edge_idx = 1
    for uc in s.use_cases:
        uid = uc_ids[uc.id]
        for actor_name in uc.actors:
            aid = actor_ids.get(actor_name)
            if aid:
                _add_edge(root, f"e_{edge_idx}", aid, uid, "endArrow=none;html=1;strokeColor=#334155;")
                edge_idx += 1
        for inc_id in uc.includes:
            if inc_id in uc_ids:
                _add_edge(root, f"e_{edge_idx}", uid, uc_ids[inc_id], "endArrow=open;dashed=1;html=1;strokeColor=#475569;", "<<include>>")
                edge_idx += 1
        for ext_id in uc.extends:
            if ext_id in uc_ids:
                _add_edge(root, f"e_{edge_idx}", uid, uc_ids[ext_id], "endArrow=open;dashed=1;html=1;strokeColor=#475569;", "<<extend>>")
                edge_idx += 1

    xml_str = _serialize_mxfile(mxfile)
    Path(drawio_path).write_text(xml_str, encoding="utf-8")

    # Render PNG
    if _try_render_via_drawio_cli(drawio_path, png_path):
        renderer_backend = "drawio_cli"
    else:
        renderer_backend = "pillow"
        img_w = max(1060, box_x + box_w + (260 if len(actors) > 4 else 120))
        img_h = max(560, box_y + box_h + 70)
        img = Image.new("RGB", (img_w, img_h), "#FFFFFF")
        draw = ImageDraw.Draw(img)
        f_title = _load_font(22, bold=True)
        f_sys = _load_font(16, bold=True)
        f_body = _load_font(14, bold=False)
        f_small = _load_font(12, bold=False)

        _draw_centered_multiline(draw, (20, 14, img_w - 20, 52), s.title, f_title, fill="#0F172A", max_chars=70)
        draw.rectangle([box_x, box_y, box_x + box_w, box_y + box_h], fill="#F8FAFC", outline="#1F3864", width=3)
        _draw_centered_multiline(draw, (box_x + 10, box_y + 10, box_x + box_w - 10, box_y + 42), s.system_name, f_sys, fill="#1F3864", max_chars=48)

        for actor_name, (ax, ay) in actor_coords.items():
            _draw_stick_actor(draw, ax, ay, actor_name, f_body)

        for uc in s.use_cases:
            ux, uy, uw, uh = uc_coords[uc.id]
            for actor_name in uc.actors:
                ax, ay = actor_coords[actor_name]
                start_pt = (ax + 24, ay) if ax < box_x else (ax - 24, ay)
                end_pt = (ux, uy + uh / 2) if ax < box_x else (ux + uw, uy + uh / 2)
                draw.line([start_pt, end_pt], fill="#475569", width=2)

        for uc in s.use_cases:
            ux, uy, uw, uh = uc_coords[uc.id]
            draw.ellipse([ux, uy, ux + uw, uy + uh], fill="#DBEAFE", outline="#1D4ED8", width=2)
            _draw_centered_multiline(draw, (ux + 12, uy + 6, ux + uw - 12, uy + uh - 6), uc.name, f_body, fill="#0F172A", max_chars=26)

        for uc in s.use_cases:
            ux, uy, uw, uh = uc_coords[uc.id]
            for inc_id in uc.includes:
                if inc_id in uc_coords:
                    tx, ty, tw, th = uc_coords[inc_id]
                    _draw_arrow(draw, (ux + uw, uy + uh / 2), (tx + tw, ty + th / 2), color="#64748B", dashed=True, label="<<include>>", font=f_small)
            for ext_id in uc.extends:
                if ext_id in uc_coords:
                    tx, ty, tw, th = uc_coords[ext_id]
                    _draw_arrow(draw, (ux, uy + uh / 2), (tx, ty + th / 2), color="#64748B", dashed=True, label="<<extend>>", font=f_small)

        img.save(png_path, format="PNG")

    _save_diagram_sidecar(
        out_dir, diagram_id, "usecase", s.title, drawio_filename, png_filename, drawio_path, png_path, s.model_dump()
    )

    return {
        "diagram_id": diagram_id,
        "diagram_type": "usecase",
        "title": s.title,
        "drawio_filename": drawio_filename,
        "png_filename": png_filename,
        "drawio_path": drawio_path,
        "png_path": png_path,
        "renderer_backend": renderer_backend,
        "drawio_xml_preview": xml_str[:400],
    }


# ---------------------------------------------------------------------------
# 2. Flowchart Diagram Builder
# ---------------------------------------------------------------------------

def build_flowchart_drawio(
    spec: FlowchartDiagramSpec | Dict[str, Any],
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    s = spec if isinstance(spec, FlowchartDiagramSpec) else FlowchartDiagramSpec(**spec)
    out_dir = Path(output_dir) if output_dir else DEFAULT_DIAGRAMS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    diagram_id = f"fc_{_safe_slug(s.title)}_{uuid.uuid4().hex[:8]}"
    drawio_filename = f"{diagram_id}.drawio"
    png_filename = f"{diagram_id}.png"
    drawio_path = str(out_dir / drawio_filename)
    png_path = str(out_dir / png_filename)

    mxfile, root = _create_mxfile_root(s.title)

    style_map = {
        "start": "rounded=1;whiteSpace=wrap;html=1;arcSize=50;fillColor=#DCFCE7;strokeColor=#15803D;fontStyle=1;",
        "end": "rounded=1;whiteSpace=wrap;html=1;arcSize=50;fillColor=#FEE2E2;strokeColor=#B91C1C;fontStyle=1;",
        "process": "rounded=0;whiteSpace=wrap;html=1;fillColor=#DBEAFE;strokeColor=#1D4ED8;",
        "decision": "rhombus;whiteSpace=wrap;html=1;fillColor=#FEF3C7;strokeColor=#B45309;",
        "io": "shape=parallelogram;perimeter=parallelogramPerimeter;whiteSpace=wrap;html=1;fillColor=#E0E7FF;strokeColor=#4338CA;",
    }

    node_coords: Dict[str, Tuple[int, int, int, int, str, str]] = {}
    cx = 420
    cur_y = 80
    for n in s.nodes:
        w = 240 if n.type != "decision" else 210
        h = 62 if n.type != "decision" else 92
        x = cx - w // 2
        node_coords[n.id] = (x, cur_y, w, h, n.type, n.label)
        _add_vertex(root, f"n_{n.id}", n.label, style_map.get(n.type, style_map["process"]), x, cur_y, w, h)
        cur_y += h + 52

    for idx, e in enumerate(s.edges, start=1):
        if e.source in node_coords and e.target in node_coords:
            _add_edge(
                root,
                f"fe_{idx}",
                f"n_{e.source}",
                f"n_{e.target}",
                "edgeStyle=orthogonalEdgeStyle;rounded=0;orthogonalLoop=1;jettySize=auto;html=1;strokeColor=#334155;",
                e.label or "",
            )

    xml_str = _serialize_mxfile(mxfile)
    Path(drawio_path).write_text(xml_str, encoding="utf-8")

    if _try_render_via_drawio_cli(drawio_path, png_path):
        renderer_backend = "drawio_cli"
    else:
        renderer_backend = "pillow"
        img_w = 880
        img_h = max(480, cur_y + 40)
        img = Image.new("RGB", (img_w, img_h), "#FFFFFF")
        draw = ImageDraw.Draw(img)
        f_title = _load_font(22, bold=True)
        f_body = _load_font(14, bold=False)
        f_small = _load_font(12, bold=True)

        _draw_centered_multiline(draw, (20, 14, img_w - 20, 56), s.title, f_title, fill="#0F172A", max_chars=60)

        for nid, (x, y, w, h, ntype, label) in node_coords.items():
            if ntype in ("start", "end"):
                fill = "#DCFCE7" if ntype == "start" else "#FEE2E2"
                stroke = "#15803D" if ntype == "start" else "#B91C1C"
                draw.rounded_rectangle([x, y, x + w, y + h], radius=28, fill=fill, outline=stroke, width=2)
            elif ntype == "decision":
                pts = [(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]
                draw.polygon(pts, fill="#FEF3C7", outline="#B45309")
                draw.line(pts + [pts[0]], fill="#B45309", width=2)
            elif ntype == "io":
                pts = [(x + 22, y), (x + w, y), (x + w - 22, y + h), (x, y + h)]
                draw.polygon(pts, fill="#E0E7FF", outline="#4338CA")
                draw.line(pts + [pts[0]], fill="#4338CA", width=2)
            else:
                draw.rectangle([x, y, x + w, y + h], fill="#DBEAFE", outline="#1D4ED8", width=2)
            _draw_centered_multiline(draw, (x + 14, y + 6, x + w - 14, y + h - 6), label, f_body, fill="#0F172A", max_chars=24)

        for e in s.edges:
            if e.source in node_coords and e.target in node_coords:
                sx, sy, sw, sh, _, _ = node_coords[e.source]
                tx, ty, tw, th, _, _ = node_coords[e.target]
                if ty >= sy:
                    _draw_arrow(draw, (sx + sw / 2, sy + sh), (tx + tw / 2, ty), label=e.label, font=f_small)
                else:
                    # Loop-back edge on right side
                    rx = max(sx + sw, tx + tw) + 55
                    draw.line([(sx + sw, sy + sh / 2), (rx, sy + sh / 2), (rx, ty + th / 2)], fill="#334155", width=2)
                    _draw_arrow(draw, (rx, ty + th / 2), (tx + tw, ty + th / 2), label=e.label, font=f_small)

        img.save(png_path, format="PNG")

    _save_diagram_sidecar(
        out_dir, diagram_id, "flowchart", s.title, drawio_filename, png_filename, drawio_path, png_path, s.model_dump()
    )

    return {
        "diagram_id": diagram_id,
        "diagram_type": "flowchart",
        "title": s.title,
        "drawio_filename": drawio_filename,
        "png_filename": png_filename,
        "drawio_path": drawio_path,
        "png_path": png_path,
        "renderer_backend": renderer_backend,
        "drawio_xml_preview": xml_str[:400],
    }


# ---------------------------------------------------------------------------
# 3. Pipeline Architecture Diagram Builder
# ---------------------------------------------------------------------------

def build_pipeline_drawio(
    spec: PipelineDiagramSpec | Dict[str, Any],
    output_dir: Optional[str] = None,
) -> Dict[str, Any]:
    s = spec if isinstance(spec, PipelineDiagramSpec) else PipelineDiagramSpec(**spec)
    out_dir = Path(output_dir) if output_dir else DEFAULT_DIAGRAMS_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    diagram_id = f"pl_{_safe_slug(s.title)}_{uuid.uuid4().hex[:8]}"
    drawio_filename = f"{diagram_id}.drawio"
    png_filename = f"{diagram_id}.png"
    drawio_path = str(out_dir / drawio_filename)
    png_path = str(out_dir / png_filename)

    mxfile, root = _create_mxfile_root(s.title)

    # Default sequential connections if omitted
    connections = list(s.connections) if s.connections is not None else [
        PipelineConnection(source=s.stages[i].id, target=s.stages[i + 1].id)
        for i in range(len(s.stages) - 1)
    ]

    cols = min(4, max(1, len(s.stages)))
    card_w, card_h = 230, 128
    gap_x, gap_y = 60, 75
    start_x, start_y = 50, 90

    stage_coords: Dict[str, Tuple[int, int, int, int, PipelineStage]] = {}
    for idx, st in enumerate(s.stages):
        row = idx // cols
        col = idx % cols
        x = start_x + col * (card_w + gap_x)
        y = start_y + row * (card_h + gap_y)
        stage_coords[st.id] = (x, y, card_w, card_h, st)
        label = f"<b>{st.name}</b>"
        if st.component:
            label += f"<br/><i>[{st.component}]</i>"
        if st.description:
            label += f"<br/>{st.description}"
        _add_vertex(
            root,
            f"st_{st.id}",
            label,
            "rounded=1;whiteSpace=wrap;html=1;fillColor=#F8FAFC;strokeColor=#1F3864;strokeWidth=2;align=center;",
            x,
            y,
            card_w,
            card_h,
        )

    for idx, c in enumerate(connections, start=1):
        if c.source in stage_coords and c.target in stage_coords:
            _add_edge(
                root,
                f"pe_{idx}",
                f"st_{c.source}",
                f"st_{c.target}",
                "edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;strokeColor=#1D4ED8;strokeWidth=2;",
                c.label or "",
            )

    xml_str = _serialize_mxfile(mxfile)
    Path(drawio_path).write_text(xml_str, encoding="utf-8")

    if _try_render_via_drawio_cli(drawio_path, png_path):
        renderer_backend = "drawio_cli"
    else:
        renderer_backend = "pillow"
        rows = max(1, math.ceil(len(s.stages) / cols))
        img_w = start_x * 2 + cols * card_w + max(0, cols - 1) * gap_x
        img_h = start_y + rows * card_h + max(0, rows - 1) * gap_y + 60
        img = Image.new("RGB", (img_w, img_h), "#FFFFFF")
        draw = ImageDraw.Draw(img)
        f_title = _load_font(22, bold=True)
        f_head = _load_font(15, bold=True)
        f_badge = _load_font(12, bold=True)
        f_desc = _load_font(12, bold=False)

        _draw_centered_multiline(draw, (20, 16, img_w - 20, 62), s.title, f_title, fill="#0F172A", max_chars=75)

        for sid, (x, y, w, h, st) in stage_coords.items():
            draw.rounded_rectangle([x, y, x + w, y + h], radius=12, fill="#F8FAFC", outline="#1F3864", width=2)
            # Top navy header bar
            draw.rounded_rectangle([x, y, x + w, y + 34], radius=10, fill="#1F3864", outline="#1F3864", width=1)
            _draw_centered_multiline(draw, (x + 8, y + 4, x + w - 8, y + 30), st.name, f_head, fill="#FFFFFF", max_chars=24)
            if st.component:
                draw.rounded_rectangle([x + 14, y + 42, x + w - 14, y + 64], radius=6, fill="#DBEAFE", outline="#93C5FD", width=1)
                _draw_centered_multiline(draw, (x + 16, y + 44, x + w - 16, y + 62), st.component, f_badge, fill="#1E3A8A", max_chars=26)
            if st.description:
                _draw_centered_multiline(draw, (x + 10, y + 70, x + w - 10, y + h - 8), st.description, f_desc, fill="#334155", max_chars=28)

        for c in connections:
            if c.source in stage_coords and c.target in stage_coords:
                sx, sy, sw, sh, _ = stage_coords[c.source]
                tx, ty, tw, th, _ = stage_coords[c.target]
                if sy == ty and tx > sx:
                    _draw_arrow(draw, (sx + sw, sy + sh / 2), (tx, ty + th / 2), color="#1D4ED8", width=2, label=c.label, font=f_badge)
                elif ty > sy:
                    # Orthogonal stepped connector (down -> horizontal -> down) for wrapped rows
                    mid_y = (sy + sh + ty) / 2.0
                    p_start = (sx + sw / 2, sy + sh)
                    p_mid1 = (sx + sw / 2, mid_y)
                    p_mid2 = (tx + tw / 2, mid_y)
                    p_end = (tx + tw / 2, ty)
                    draw.line([p_start, p_mid1, p_mid2], fill="#1D4ED8", width=2)
                    _draw_arrow(draw, p_mid2, p_end, color="#1D4ED8", width=2, label=c.label, font=f_badge)
                else:
                    _draw_arrow(draw, (sx + sw / 2, sy + sh), (tx + tw / 2, ty), color="#1D4ED8", width=2, label=c.label, font=f_badge)

        img.save(png_path, format="PNG")

    _save_diagram_sidecar(
        out_dir, diagram_id, "pipeline", s.title, drawio_filename, png_filename, drawio_path, png_path, s.model_dump()
    )

    return {
        "diagram_id": diagram_id,
        "diagram_type": "pipeline",
        "title": s.title,
        "drawio_filename": drawio_filename,
        "png_filename": png_filename,
        "drawio_path": drawio_path,
        "png_path": png_path,
        "renderer_backend": renderer_backend,
        "drawio_xml_preview": xml_str[:400],
    }
