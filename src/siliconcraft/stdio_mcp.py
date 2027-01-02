"""SiliconCraft Local Stdio MCP Server (Bridges Local Hardware/MP4-Box QC/Offline Karaoke + Remote Cloud Compiler).

Zero external dependencies (pure Python 3 stdlib). Ready for Claude Code, Cursor, Codex, Antigravity.
Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .local_auto_edit import detect_media_silences, run_auto_edit_pipeline
from .local_comfy_ui import convert_comfy_api_to_ui_canvas
from .local_doctor import run_doctor
from .local_karaoke import (
    ALLOWED_KARAOKE_THEMES,
    build_local_whisper_commands,
    build_offline_karaoke_pack,
    build_resolve_drfx_bundle,
    render_karaoke_alpha_video,
    render_karaoke_burn_video,
    write_karaoke_pack_files,
)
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
        "description": "Probe a local video file (zero upload) via ffprobe + ebur128 + blackdetect OR zero-dependency pure-Python ISO-BMFF MP4/MOV container box inspector (hvc1/hev1, 10-bit hvcC, BT.709 colr, stts VFR vs CFR, 48kHz audio — works even without ffprobe installed).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "run_loudness": {"type": "boolean", "default": True},
                "run_blackdetect": {"type": "boolean", "default": True},
                "container_only": {"type": "boolean", "default": False, "description": "Force pure-Python O(1)-seek ISO-BMFF box probe (no ffprobe needed)."},
            },
            "required": ["file_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_offline_karaoke_captions",
        "description": "100% offline Word-Level Karaoke Caption Engine (zero network, zero API key; replaces Submagic $19-$39/mo & Caption Pro). Reads local MacWhisper / WhisperX / Faster-Whisper / mlx-whisper / whisper.cpp Word-JSON (.json) OR .srt/.vtt/script, preserves true millisecond word timestamps (auto-fixing null/overlapping tokens), and writes active-word pop .ass, editable Resolve per-word highlight .fcpxml 1.10, Fusion Text+ .setting & Word Timing JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_path": {"type": "string"},
                "out_dir": {"type": "string", "default": "./siliconcraft_karaoke"},
                "project_name": {"type": "string", "default": "SiliconCraft_Karaoke"},
                "fps": {"type": "number", "default": 24.0},
                "karaoke_theme": {"type": "string", "enum": list(ALLOWED_KARAOKE_THEMES), "default": "hormozi_pop"},
                "karaoke_words": {"type": "integer", "minimum": 2, "maximum": 5, "default": 3},
                "vertical_safe": {"type": "boolean", "default": True},
                "remove_fillers": {"type": "boolean", "default": False},
                "filler_mode": {"type": "string", "enum": ["standard", "aggressive"], "default": "standard"},
            },
            "required": ["source_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "build_resolve_drfx_title_pack",
        "description": "100% offline DaVinci Resolve `.drfx` Title Pack generator. Writes a double-click installable `.drfx` archive containing 10 trapezoidal AnimCurves (`Mirror=0`) Fusion Text+ templates + 10 PNG Effects Library thumbnails (zero ghosting, zero OpenFX) for FREE DaVinci Resolve & Studio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "out_path": {"type": "string", "default": "./INLUX_SiliconCraft_Titles_v5.0.drfx"},
                "pack_name": {"type": "string", "default": "INLUX_SiliconCraft"},
                "font_family": {"type": "string", "default": "Arial"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "convert_comfy_api_to_ui_canvas",
        "description": "100% offline ComfyUI API JSON -> drag-and-drop LiteGraph v0.4 UI Canvas workflow converter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string", "description": "Path to ComfyUI API JSON file."},
                "output_path": {"type": "string", "description": "Optional destination UI canvas .json path."},
                "title": {"type": "string", "default": "INLUX SiliconCraft Zero-CUDA Workflow"},
            },
            "required": ["input_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "render_offline_karaoke_video",
        "description": "100% offline Zero-libass CJK+Latin 1.14x pop-scale caption renderer (works on standard Homebrew macOS FFmpeg without libass). Renders Burned MP4 (`burn_media_path`), 12-bit ProRes 4444 Alpha (`.mov`), or VP9 Alpha (`.webm`, `alpha_mode=1`).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "ass_path": {"type": "string", "description": "Path to .ass subtitle file generated by generate_offline_karaoke_captions."},
                "out_path": {"type": "string", "description": "Destination .mp4, .mov, or .webm path."},
                "mode": {"type": "string", "enum": ["prores", "webm", "burn"], "default": "prores"},
                "burn_media_path": {"type": "string", "description": "Required when mode='burn': local source .mp4/.mov video path."},
                "width": {"type": "integer", "default": 1080},
                "height": {"type": "integer", "default": 1920},
                "fps": {"type": "number", "default": 24.0},
                "duration_sec": {"type": "number", "default": 10.0},
            },
            "required": ["ass_path", "out_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "detect_media_silence_cuts",
        "description": "100% offline O(1)-RAM FFmpeg silencedetect over multi-GB local ProRes/MP4/MOV files. Emits speech segments, dead-air seconds saved, DaVinci Resolve Single-Master .fcpxml 1.10, and .otio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "out_dir": {"type": "string", "default": "./siliconcraft_silence_cut"},
                "noise_db": {"type": "number", "default": -32.0},
                "min_silence_sec": {"type": "number", "default": 0.45},
            },
            "required": ["file_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "auto_edit_media_offline",
        "description": "1-call 100% offline agency production pipeline: Local Broadcast QC + FFmpeg Silence Cut + Local Whisper/SRT + DaVinci Resolve .fcpxml/.otio/.drfx + Zero-libass CJK+Latin 1.14x Burned MP4 / ProRes 4444 Alpha.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "out_dir": {"type": "string", "default": "./siliconcraft_auto_edit"},
                "srt_path": {"type": "string", "default": ""},
                "aspect": {"type": "string", "enum": ["9:16", "16:9"], "default": "9:16"},
                "render_burn": {"type": "boolean", "default": True},
                "render_alpha": {"type": "string", "enum": ["", "prores", "webm"], "default": ""},
            },
            "required": ["file_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "generate_local_whisper_command",
        "description": "Generate 1-click $0 local word-timestamp JSON transcription commands for Apple Silicon (mlx-whisper), WhisperX, faster-whisper, and whisper.cpp so creators escape Submagic/Descript cloud fees.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_file": {"type": "string", "default": "interview_raw.mp4"},
                "model": {"type": "string", "default": "large-v3-turbo"},
                "language": {"type": "string", "default": "auto"},
                "output_dir": {"type": "string", "default": "./transcripts"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "lint_comfy_workflow_file",
        "description": "Read a local ComfyUI JSON file and scan it for 28 fatal Apple Silicon / Zero-CUDA traps (torch.compile, FlexAttention, bitsandbytes/torchao, TeaCache, FP8, int8_convrot, Wan 2.2/2.7/3.0, LTX-2.5, FLUX.3).",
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
        "description": "Transpile a broken local NVIDIA CUDA ComfyUI API JSON into a verified Zero-CUDA Apple Silicon MPS JSON + 1-click install_mac_mps.sh auto-setup script (requires SILICONCRAFT_API_KEY).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "input_path": {"type": "string"},
                "output_path": {"type": "string"},
                "install_script_path": {"type": "string"},
                "target_ram_gb": {"type": "integer", "default": 96},
            },
            "required": ["input_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compile_cinema_cut_manifest",
        "description": "Compile a local storyboard manifest JSON into a 6-track DaVinci Resolve .otio + Final Cut Pro .fcpxml 1.10 + Word-Level Karaoke (.ass + Resolve FCPXML) + Resolve Text+ .setting + J/L-Cut 10-bit & 9:16 Shorts FFmpeg script (zero video upload; requires SILICONCRAFT_API_KEY).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest_path": {"type": "string"},
                "out_dir": {"type": "string", "default": "./siliconcraft_build"},
                "codec": {"type": "string", "enum": ["h265_10bit", "prores_hq", "h264_high"], "default": "h265_10bit"},
                "subtitle_mode": {"type": "string", "enum": ["sidecar_srt", "fcpxml_titles", "resolve_text_plus"], "default": "resolve_text_plus"},
                "highlight_mode": {"type": "boolean", "default": False},
                "dual_aspect_shorts": {"type": "boolean", "default": False},
                "shorts_focus": {"type": "string", "enum": ["center", "left_third", "right_third", "speaker_safe"], "default": "center"},
                "karaoke_captions": {"type": "boolean", "default": False},
                "karaoke_theme": {"type": "string", "enum": list(ALLOWED_KARAOKE_THEMES), "default": "hormozi_pop"},
                "karaoke_words_per_chunk": {"type": "integer", "minimum": 2, "maximum": 5, "default": 3},
            },
            "required": ["manifest_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "convert_srt_file_to_timeline",
        "description": "Convert a local .srt, .vtt, or script file into a 6-track DaVinci Resolve .otio + Final Cut Pro .fcpxml 1.10 + Word-Level Karaoke (.ass + Resolve FCPXML) + Resolve Text+ .setting with optional Filler-Word Scrubbing & 16:9->9:16 Shorts Safe-Zone Dual-Aspect FFmpeg Master (pass preview_only=true for free 3-clip proof).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "source_path": {"type": "string"},
                "out_dir": {"type": "string", "default": "./siliconcraft_timeline"},
                "project_name": {"type": "string", "default": "SiliconCraft_Timeline"},
                "fps": {"type": "number", "default": 24.0},
                "subtitle_mode": {"type": "string", "enum": ["sidecar_srt", "fcpxml_titles", "resolve_text_plus"], "default": "resolve_text_plus"},
                "highlight_mode": {"type": "boolean", "default": False},
                "remove_fillers": {"type": "boolean", "default": False},
                "filler_mode": {"type": "string", "enum": ["standard", "aggressive"], "default": "standard"},
                "dual_aspect_shorts": {"type": "boolean", "default": False},
                "shorts_focus": {"type": "string", "enum": ["center", "left_third", "right_third", "speaker_safe"], "default": "center"},
                "karaoke_captions": {"type": "boolean", "default": False},
                "karaoke_theme": {"type": "string", "enum": list(ALLOWED_KARAOKE_THEMES), "default": "hormozi_pop"},
                "karaoke_words_per_chunk": {"type": "integer", "minimum": 2, "maximum": 5, "default": 3},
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
                container_only=bool(args.get("container_only", False)),
            )
        if name == "build_resolve_drfx_title_pack":
            raw_b, meta = build_resolve_drfx_bundle(
                pack_name=str(args.get("pack_name") or "INLUX_SiliconCraft"),
                font_family=str(args.get("font_family") or "Arial"),
            )
            out_p = Path(str(args.get("out_path") or f"./{meta['filename']}"))
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_bytes(raw_b)
            meta["written_to"] = str(out_p)
            return False, meta
        if name == "convert_comfy_api_to_ui_canvas":
            src_p = Path(args["input_path"])
            wf = json.loads(src_p.read_text(encoding="utf-8-sig"))
            ui_graph = convert_comfy_api_to_ui_canvas(wf, title=str(args.get("title") or "INLUX SiliconCraft Zero-CUDA Workflow"))
            out_p = Path(args["output_path"]) if args.get("output_path") else src_p.with_name(src_p.stem.replace("_api", "") + "_ui.json")
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(ui_graph, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return False, {"ok": True, "written_to": str(out_p), "nodes": len(ui_graph["nodes"]), "links": len(ui_graph["links"])}
        if name == "detect_media_silence_cuts":
            res = detect_media_silences(
                Path(args["file_path"]),
                noise_db=float(args.get("noise_db", -32.0)),
                min_silence_sec=float(args.get("min_silence_sec", 0.45)),
            )
            out_dir = Path(str(args.get("out_dir") or "./siliconcraft_silence_cut"))
            out_dir.mkdir(parents=True, exist_ok=True)
            stem = Path(args["file_path"]).stem
            fcp_p = out_dir / f"{stem}_SilenceCut.fcpxml"
            otio_p = out_dir / f"{stem}_SilenceCut.otio"
            fcp_p.write_text(res["fcpxml_timeline"], encoding="utf-8")
            otio_p.write_text(json.dumps(res["otio_timeline"], indent=2), encoding="utf-8")
            return False, {
                "ok": True,
                "total_duration_sec": res["total_duration_sec"],
                "kept_speech_sec": res["kept_speech_sec"],
                "removed_silence_sec": res["removed_silence_sec"],
                "time_saved_pct": res["time_saved_pct"],
                "speech_segments_count": res["speech_segments_count"],
                "written_files": {"fcpxml": str(fcp_p), "otio": str(otio_p)},
            }
        if name == "auto_edit_media_offline":
            return False, run_auto_edit_pipeline(
                Path(args["file_path"]),
                Path(str(args.get("out_dir") or "./siliconcraft_auto_edit")),
                srt_path=(Path(args["srt_path"]) if args.get("srt_path") else None),
                aspect=str(args.get("aspect") or "9:16"),
                render_burn=bool(args.get("render_burn", True)),
                render_alpha=str(args.get("render_alpha") or ""),
            )
        if name == "render_offline_karaoke_video":
            mode = str(args.get("mode") or "prores").lower()
            if mode == "burn":
                return False, render_karaoke_burn_video(
                    Path(args["burn_media_path"]),
                    Path(args["ass_path"]),
                    Path(args["out_path"]),
                    width=int(args.get("width", 1080)),
                    height=int(args.get("height", 1920)),
                    fps=float(args.get("fps", 24.0)),
                    duration_sec=float(args.get("duration_sec", 10.0)),
                )
            return False, render_karaoke_alpha_video(
                Path(args["ass_path"]),
                Path(args["out_path"]),
                width=int(args.get("width", 1080)),
                height=int(args.get("height", 1920)),
                fps=float(args.get("fps", 24.0)),
                duration_sec=float(args.get("duration_sec", 10.0)),
                fmt=("webm" if mode == "webm" else "prores"),
            )
        if name == "generate_local_whisper_command":
            return False, build_local_whisper_commands(
                str(args.get("input_file") or "interview_raw.mp4"),
                model=str(args.get("model") or "large-v3-turbo"),
                language=str(args.get("language") or "auto"),
                output_dir=str(args.get("output_dir") or "./transcripts"),
            )
        if name == "generate_offline_karaoke_captions":
            src_txt = Path(args["source_path"]).read_text(encoding="utf-8-sig")
            proj = str(args.get("project_name") or "SiliconCraft_Karaoke")
            pack = build_offline_karaoke_pack(
                src_txt,
                project_name=proj,
                fps=float(args.get("fps", 24.0)),
                karaoke_theme=str(args.get("karaoke_theme", "hormozi_pop")),
                words_per_chunk=int(args.get("karaoke_words", 3)),
                vertical_safe=bool(args.get("vertical_safe", True)),
                remove_fillers=bool(args.get("remove_fillers", False)),
                filler_mode=str(args.get("filler_mode", "standard")),
            )
            written = write_karaoke_pack_files(pack, Path(args.get("out_dir") or "./siliconcraft_karaoke"), proj)
            summary = {k: v for k, v in pack.items() if k not in ("karaoke_ass", "karaoke_resolve_fcpxml", "karaoke_resolve_text_plus_setting", "karaoke_timing_json")}
            summary["written_files"] = written
            return False, summary
        if name == "lint_comfy_workflow_file":
            wf = json.loads(Path(args["file_path"]).read_text(encoding="utf-8-sig"))
            st, data = client.lint(wf, target_ram_gb=int(args.get("target_ram_gb", 96)))
            return st != 200, data
        if name == "transpile_comfy_workflow_file":
            wf = json.loads(Path(args["input_path"]).read_text(encoding="utf-8-sig"))
            st, data = client.transpile(wf, target_ram_gb=int(args.get("target_ram_gb", 96)))
            if st == 200 and "transpiled_workflow" in data:
                if args.get("output_path"):
                    out = Path(args["output_path"])
                    out.parent.mkdir(parents=True, exist_ok=True)
                    out.write_text(json.dumps(data["transpiled_workflow"], indent=2), encoding="utf-8")
                    data["saved_to"] = str(out)
                sh_target = args.get("install_script_path") or (str(Path(args["output_path"]).with_name("install_mac_mps.sh")) if args.get("output_path") else "")
                if sh_target and data.get("install_mac_mps_sh"):
                    sh_p = Path(sh_target)
                    sh_p.parent.mkdir(parents=True, exist_ok=True)
                    sh_p.write_text(data["install_mac_mps_sh"], encoding="utf-8")
                    data["install_script_saved_to"] = str(sh_p)
            return st != 200, data
        if name == "compile_cinema_cut_manifest":
            manifest = json.loads(Path(args["manifest_path"]).read_text(encoding="utf-8-sig"))
            st, data = client.compile_cinema_cut(
                manifest,
                codec=str(args.get("codec", "h265_10bit")),
                subtitle_mode=str(args.get("subtitle_mode", "resolve_text_plus")),
                highlight_mode=bool(args.get("highlight_mode", False)),
                dual_aspect_shorts=bool(args.get("dual_aspect_shorts", False)),
                shorts_focus=str(args.get("shorts_focus", "center")),
                karaoke_captions=bool(args.get("karaoke_captions", False)),
                karaoke_theme=str(args.get("karaoke_theme", "hormozi_pop")),
                karaoke_words_per_chunk=int(args.get("karaoke_words_per_chunk", 3)),
            )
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
                if data.get("resolve_text_plus_setting"):
                    tp_p = out_dir / f"{proj}_TextPlus.setting"
                    tp_p.write_text(data["resolve_text_plus_setting"], encoding="utf-8")
                    written["resolve_text_plus_setting"] = str(tp_p)
                vsp = data.get("vertical_shorts_plan") or {}
                if vsp.get("vertical_shorts_bash_script"):
                    vsh_p = out_dir / "run_shorts_9x16_master.sh"
                    vsh_p.write_text(vsp["vertical_shorts_bash_script"], encoding="utf-8")
                    written["shorts_9x16_script"] = str(vsh_p)
                if vsp.get("safe_zone_json"):
                    vsz_p = out_dir / f"{proj}_shorts_9x16_safezone.json"
                    vsz_p.write_text(json.dumps(vsp["safe_zone_json"], indent=2), encoding="utf-8")
                    written["shorts_9x16_safezone_json"] = str(vsz_p)
                if isinstance(data.get("karaoke_pack"), dict):
                    written.update(write_karaoke_pack_files(data["karaoke_pack"], out_dir, proj))
                data["written_files"] = written
            return st != 200, data
        if name == "convert_srt_file_to_timeline":
            src_txt = Path(args["source_path"]).read_text(encoding="utf-8-sig")
            proj = str(args.get("project_name") or "SiliconCraft_Timeline")
            st, data = client.srt_to_timeline(
                src_txt,
                project_name=proj,
                fps=float(args.get("fps", 24.0)),
                subtitle_mode=str(args.get("subtitle_mode", "resolve_text_plus")),
                highlight_mode=bool(args.get("highlight_mode", False)),
                remove_fillers=bool(args.get("remove_fillers", False)),
                filler_mode=str(args.get("filler_mode", "standard")),
                dual_aspect_shorts=bool(args.get("dual_aspect_shorts", False)),
                shorts_focus=str(args.get("shorts_focus", "center")),
                karaoke_captions=bool(args.get("karaoke_captions", False)),
                karaoke_theme=str(args.get("karaoke_theme", "hormozi_pop")),
                karaoke_words_per_chunk=int(args.get("karaoke_words_per_chunk", 3)),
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
                if data.get("clean_srt_sidecar"):
                    srt_p = out_dir / f"{proj}_clean.srt"
                    srt_p.write_text(data["clean_srt_sidecar"], encoding="utf-8")
                    written["clean_srt"] = str(srt_p)
                if data.get("resolve_text_plus_setting"):
                    tp_p = out_dir / f"{proj}_TextPlus.setting"
                    tp_p.write_text(data["resolve_text_plus_setting"], encoding="utf-8")
                    written["resolve_text_plus_setting"] = str(tp_p)
                if data.get("executable_bash_script"):
                    sh_p = out_dir / "run_cinema_master.sh"
                    sh_p.write_text(data["executable_bash_script"], encoding="utf-8")
                    written["script"] = str(sh_p)
                vsp = data.get("vertical_shorts_plan") or {}
                if vsp.get("vertical_shorts_bash_script"):
                    vsh_p = out_dir / "run_shorts_9x16_master.sh"
                    vsh_p.write_text(vsp["vertical_shorts_bash_script"], encoding="utf-8")
                    written["shorts_9x16_script"] = str(vsh_p)
                if vsp.get("safe_zone_json"):
                    vsz_p = out_dir / f"{proj}_shorts_9x16_safezone.json"
                    vsz_p.write_text(json.dumps(vsp["safe_zone_json"], indent=2), encoding="utf-8")
                    written["shorts_9x16_safezone_json"] = str(vsz_p)
                if isinstance(data.get("karaoke_pack"), dict):
                    written.update(write_karaoke_pack_files(data["karaoke_pack"], out_dir, proj))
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
