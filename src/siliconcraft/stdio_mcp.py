"""SiliconCraft Local Stdio MCP Server (Bridges Local Hardware/FFprobe + Remote Cloud Compiler).

Zero external dependencies (pure Python 3 stdlib). Ready for Claude Code, Cursor, Codex, Antigravity.
Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .local_doctor import run_doctor
from .local_qc import probe_media_file
from .remote_client import SiliconCraftClient

STDIO_TOOLS: list[dict[str, Any]] = [
    {
        "name": "local_apple_silicon_doctor",
        "description": "Inspect this local machine's Unified Memory, macOS Swap, iogpu.wired_limit_mb, FFmpeg, and ComfyUI custom_nodes/models for Zero-CUDA traps.",
        "inputSchema": {
            "type": "object",
            "properties": {"comfy_dir": {"type": "string", "description": "Optional path to local ComfyUI folder."}},
            "additionalProperties": False,
        },
    },
    {
        "name": "local_media_qc_probe",
        "description": "Probe a local video file using local ffprobe + ebur128 + blackdetect (zero upload) and return structured broadcast/YouTube QC telemetry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "run_loudness": {"type": "boolean", "default": True},
                "run_blackdetect": {"type": "boolean", "default": True},
            },
            "required": ["file_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "lint_comfy_workflow_file",
        "description": "Read a local ComfyUI JSON file and scan it for 15 fatal Apple Silicon / Zero-CUDA traps.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "target_ram_gb": {"type": "integer", "default": 96},
            },
            "required": ["file_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "transpile_comfy_workflow_file",
        "description": "Transpile a broken local NVIDIA CUDA ComfyUI API JSON into a verified Zero-CUDA Apple Silicon MPS JSON (requires SILICONCRAFT_API_KEY).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "target_ram_gb": {"type": "integer", "default": 96},
            },
            "required": ["input_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compile_cinema_cut_manifest",
        "description": "Compile a local storyboard manifest JSON into a 6-track DaVinci Resolve .otio + Final Cut Pro .fcpxml 1.10 + J/L-Cut 10-bit FFmpeg build script (zero video upload; requires SILICONCRAFT_API_KEY).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_path": {"type": "string"},
                "out_dir": {"type": "string", "default": "./siliconcraft_build"},
                "codec": {"type": "string", "enum": ["h265_10bit", "prores_hq", "h264_high"], "default": "h265_10bit"},
            },
            "required": ["manifest_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "convert_srt_file_to_timeline",
        "description": "Convert a local .srt, .vtt, or script file into a 6-track DaVinci Resolve .otio + Final Cut Pro .fcpxml 1.10 J/L-Cut timeline (pass preview_only=true for free 3-clip proof).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_path": {"type": "string"},
                "out_dir": {"type": "string", "default": "./siliconcraft_timeline"},
                "project_name": {"type": "string", "default": "SiliconCraft_Timeline"},
                "fps": {"type": "number", "default": 24.0},
                "preview_only": {"type": "boolean", "default": False},
            },
            "required": ["source_path"],
            "additionalProperties": False,
        },
    },
]


def _reply(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _call_tool(name: str, args: dict[str, Any], client: SiliconCraftClient) -> tuple[bool, dict[str, Any]]:
    try:
        if name == "local_apple_silicon_doctor":
            cdir = Path(args["comfy_dir"]) if args.get("comfy_dir") else None
            return False, run_doctor(cdir)
        if name == "local_media_qc_probe":
            return False, probe_media_file(
                Path(args["file_path"]),
                run_loudness=bool(args.get("run_loudness", True)),
                run_blackdetect=bool(args.get("run_blackdetect", True)),
            )
        if name == "lint_comfy_workflow_file":
            wf = json.loads(Path(args["file_path"]).read_text(encoding="utf-8-sig"))
            st, data = client.lint(wf, target_ram_gb=int(args.get("target_ram_gb", 96)))
            return st != 200, data
        if name == "transpile_comfy_workflow_file":
            wf = json.loads(Path(args["input_path"]).read_text(encoding="utf-8-sig"))
            st, data = client.transpile(wf, target_ram_gb=int(args.get("target_ram_gb", 96)))
            if st == 200 and args.get("output_path") and "transpiled_workflow" in data:
                out = Path(args["output_path"])
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_text(json.dumps(data["transpiled_workflow"], indent=2), encoding="utf-8")
                data["saved_to"] = str(out)
            return st != 200, data
        if name == "compile_cinema_cut_manifest":
            manifest = json.loads(Path(args["manifest_path"]).read_text(encoding="utf-8-sig"))
            st, data = client.compile_cinema_cut(manifest, codec=str(args.get("codec", "h265_10bit")))
            if st == 200 and "otio_timeline" in data:
                out_dir = Path(args.get("out_dir") or "./siliconcraft_build")
                out_dir.mkdir(parents=True, exist_ok=True)
                proj = str(manifest.get("project_name", "timeline"))
                otio_p = out_dir / f"{proj}.otio"
                sh_p = out_dir / "run_cinema_master.sh"
                otio_p.write_text(json.dumps(data["otio_timeline"], indent=2), encoding="utf-8")
                sh_p.write_text(data["executable_bash_script"], encoding="utf-8")
                written = {"otio": str(otio_p), "script": str(sh_p)}
                if data.get("fcpxml_timeline"):
                    fcp_p = out_dir / f"{proj}.fcpxml"
                    fcp_p.write_text(data["fcpxml_timeline"], encoding="utf-8")
                    written["fcpxml"] = str(fcp_p)
                data["written_files"] = written
            return st != 200, data
        if name == "convert_srt_file_to_timeline":
            src_txt = Path(args["source_path"]).read_text(encoding="utf-8-sig")
            proj = str(args.get("project_name") or "SiliconCraft_Timeline")
            st, data = client.srt_to_timeline(
                src_txt,
                project_name=proj,
                fps=float(args.get("fps", 24.0)),
                preview_only=bool(args.get("preview_only", False)),
            )
            if st == 200 and "otio_timeline" in data:
                out_dir = Path(args.get("out_dir") or "./siliconcraft_timeline")
                out_dir.mkdir(parents=True, exist_ok=True)
                otio_p = out_dir / f"{proj}.otio"
                otio_p.write_text(json.dumps(data["otio_timeline"], indent=2), encoding="utf-8")
                written = {"otio": str(otio_p)}
                if data.get("fcpxml_timeline"):
                    fcp_p = out_dir / f"{proj}.fcpxml"
                    fcp_p.write_text(data["fcpxml_timeline"], encoding="utf-8")
                    written["fcpxml"] = str(fcp_p)
                if data.get("executable_bash_script"):
                    sh_p = out_dir / "run_cinema_master.sh"
                    sh_p.write_text(data["executable_bash_script"], encoding="utf-8")
                    written["script"] = str(sh_p)
                data["written_files"] = written
            return st != 200, data
        return True, {"error": f"Unknown tool: {name}"}
    except Exception as exc:
        return True, {"error": str(exc)}


def serve_stdio() -> int:
    """Line-delimited JSON-RPC 2.0 MCP loop on stdin/stdout."""
    client = SiliconCraftClient()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            rpc = json.loads(line)
        except json.JSONDecodeError:
            continue
        req_id = rpc.get("id")
        method = str(rpc.get("method") or "")
        params = rpc.get("params") or {}

        if method == "notifications/initialized":
            continue
        if method == "initialize":
            out = _reply(req_id, {
                "protocolVersion": "2025-03-26",
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "inlux-siliconcraft-stdio", "version": __version__},
            })
        elif method == "tools/list":
            out = _reply(req_id, {"tools": STDIO_TOOLS})
        elif method == "tools/call":
            is_err, payload = _call_tool(str(params.get("name") or ""), params.get("arguments") or {}, client)
            out = _reply(req_id, {
                "isError": is_err,
                "content": [{"type": "text", "text": json.dumps(payload, indent=2, ensure_ascii=False)}],
            })
        else:
            out = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown method {method}"}}

        sys.stdout.write(json.dumps(out) + "\n")
        sys.stdout.flush()
    return 0
