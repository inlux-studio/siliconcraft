"""SiliconCraft Open-Core CLI (`siliconcraft`).

Commands:
  doctor    — Inspect Apple Silicon RAM/Swap/Wired limit, FFmpeg & ComfyUI traps
  lint      — Static 15-rule Zero-CUDA ComfyUI workflow linter (free)
  qc        — Local ffprobe + ebur128 + blackdetect media QC (exits 2 on FAIL)
  pacing    — Audit storyboard JSON for robotic hard cuts & breathing room (free)
  register  — Obtain instant free 100-credit/mo developer API key
  transpile — Auto-rewrite broken NVIDIA CUDA workflow JSON -> verified MPS JSON
  compile   — Compile storyboard -> 6-track DaVinci .otio + J/L-Cut 10-bit FFmpeg script
  certify   — Probe local video & emit SHA-256 signed HTML QC certificate + auto-fix cmd
  mcp       — Start local stdio MCP server for Claude Code / Cursor / Codex / Antigravity

Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .local_doctor import run_doctor
from .local_qc import probe_media_file
from .remote_client import SiliconCraftClient
from .stdio_mcp import serve_stdio


def _local_lint_fallback(wf: dict[str, Any], ram_gb: int) -> dict[str, Any]:
    """Offline fallback linter if network is unavailable."""
    bad_toks = ("int8_convrot", "nvfp4", "fp8", "float8", "e4m3fn", "e5m2", "sageattention", "nunchaku", "flash_attn", "triton")
    findings = []
    wf_low = json.dumps(wf).lower()
    has_wan = "wan" in wf_low
    for nid, node in wf.items():
        if not isinstance(node, dict):
            continue
        blob = json.dumps(node).lower()
        for tok in bad_toks:
            if tok in blob:
                findings.append({"rule_id": f"OFFLINE_TRAP_{tok.upper()}", "severity": "CRITICAL", "node_id": nid, "message": f"Detected `{tok}` in node `{nid}`."})
        inputs = node.get("inputs") if isinstance(node.get("inputs"), dict) else {}
        if has_wan and str(inputs.get("sampler_name") or "").lower() in ("uni_pc", "uni_pc_bh2"):
            findings.append({"rule_id": "WAN_MPS_UNIPC_COLOR_MUSH", "severity": "ERROR", "node_id": nid, "message": f"Node `{nid}` uses uni_pc on Wan MPS (causes color mush / aten::_linalg_solve_ex error); use euler."})
    return {"status": "PASS" if not findings else "FAIL", "mps_ready": not findings, "target_ram_gb": ram_gb, "findings": findings, "mode": "offline_fallback"}


def _local_qc_grade(tel: dict[str, Any], profile: str) -> dict[str, Any]:
    """Lightweight local grade matching SiliconCraft specs."""
    specs = {
        "youtube_4k": (3840, 2160, 10, -14.0, 1.5),
        "broadcast_ebu_r128": (1920, 1080, 10, -23.0, 0.5),
        "atsc_a85": (1920, 1080, 10, -24.0, 1.0),
        "prores_hq": (1920, 1080, 10, -14.0, 2.0),
        "social_vertical": (1080, 1920, 8, -14.0, 1.5),
    }
    min_w, min_h, min_bit, tgt_lufs, tol = specs.get(profile, specs["youtube_4k"])
    fails = []
    if tel["width"] < min_w or tel["height"] < min_h:
        fails.append(f"Resolution {tel['width']}x{tel['height']} < {min_w}x{min_h}")
    if tel["bit_depth"] < min_bit:
        fails.append(f"Bit depth {tel['bit_depth']}-bit < {min_bit}-bit (banding risk)")
    if tel["black_flicker_count"] > 0:
        fails.append(f"Detected {tel['black_flicker_count']} black flicker span(s)")
    if tel["has_audio"] and tel["integrated_lufs"] is not None:
        if abs(tel["integrated_lufs"] - tgt_lufs) > tol:
            fails.append(f"Loudness {tel['integrated_lufs']} LUFS outside {tgt_lufs} +/- {tol}")
    return {"profile": profile, "passed": len(fails) == 0, "failures": fails, "telemetry": tel}


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="siliconcraft", description=f"INLUX Studio — SiliconCraft AI Video Pipeline Compiler & QC CLI v{__version__}")
    ap.add_argument("--version", action="version", version=f"inlux-siliconcraft {__version__}")
    ap.add_argument("--api-base", default="", help="Override API base URL (default: https://studio.sitepulsefoundry.com)")
    ap.add_argument("--api-key", default="", help="Override SILICONCRAFT_API_KEY / Polar License Key")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_doc = sub.add_parser("doctor", help="Inspect Apple Silicon RAM/Swap/Wired limit, FFmpeg & ComfyUI traps")
    p_doc.add_argument("--comfy-dir", default="", help="Path to local ComfyUI directory")
    p_doc.add_argument("--json", action="store_true", help="Emit JSON output")

    p_lint = sub.add_parser("lint", help="Lint a ComfyUI JSON workflow for Zero-CUDA traps (Free)")
    p_lint.add_argument("workflow", help="Path to ComfyUI API JSON")
    p_lint.add_argument("--ram", type=int, default=96)
    p_lint.add_argument("--offline", action="store_true")

    p_qc = sub.add_parser("qc", help="Run local ffprobe + ebur128 + blackdetect QC (Exits 2 on FAIL)")
    p_qc.add_argument("media", help="Path to local video file")
    p_qc.add_argument("--profile", default="youtube_4k", choices=["youtube_4k", "broadcast_ebu_r128", "atsc_a85", "prores_hq", "social_vertical"])
    p_qc.add_argument("--ffmpeg", default="")
    p_qc.add_argument("--ffprobe", default="")

    p_pac = sub.add_parser("pacing", help="Audit storyboard JSON for robotic cuts & breathing room")
    p_pac.add_argument("storyboard", help="Path to storyboard JSON")

    p_reg = sub.add_parser("register", help="Register a free 100-credit/month developer key")
    p_reg.add_argument("--email", required=True)

    p_tr = sub.add_parser("transpile", help="Auto-transpile broken CUDA ComfyUI JSON -> verified MPS JSON (Pro)")
    p_tr.add_argument("workflow", help="Input broken ComfyUI API JSON")
    p_tr.add_argument("--ram", type=int, default=96)
    p_tr.add_argument("--out", default="", help="Destination path for transpiled JSON")

    p_cmp = sub.add_parser("compile", help="Compile storyboard -> 6-track DaVinci .otio + FCPXML 1.10 + J/L-Cut 10-bit script (Pro)")
    p_cmp.add_argument("manifest", help="Input storyboard manifest JSON")
    p_cmp.add_argument("--out-dir", default="./siliconcraft_build")
    p_cmp.add_argument("--codec", default="h265_10bit", choices=["h265_10bit", "prores_hq", "h264_high"])
    p_cmp.add_argument("--lufs", type=float, default=-14.0)

    p_srt = sub.add_parser("srt2timeline", help="Convert .srt / .vtt / chapters / script -> DaVinci .otio + Final Cut Pro .fcpxml 1.10")
    p_srt.add_argument("source", help="Path to .srt, .vtt, or plain shot script file")
    p_srt.add_argument("--project", default="SiliconCraft_Timeline")
    p_srt.add_argument("--fps", type=float, default=24.0)
    p_srt.add_argument("--out-dir", default="./siliconcraft_timeline")
    p_srt.add_argument("--preview", action="store_true", help="Free 3-clip preview export (no API key needed)")

    p_crt = sub.add_parser("certify", help="Probe local video & emit SHA-256 signed HTML QC certificate (Pro)")
    p_crt.add_argument("media", help="Local video path")
    p_crt.add_argument("--profile", default="youtube_4k", choices=["youtube_4k", "broadcast_ebu_r128", "atsc_a85", "prores_hq", "social_vertical"])
    p_crt.add_argument("--out", default="./qc_certificate.html")
    p_crt.add_argument("--ffmpeg", default="")
    p_crt.add_argument("--ffprobe", default="")

    sub.add_parser("mcp", help="Run local stdio MCP server for Claude Code / Cursor / Codex / Antigravity")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "mcp":
        return serve_stdio()

    client = SiliconCraftClient(api_base=args.api_base or None, api_key=args.api_key or None)

    if args.cmd == "doctor":
        rep = run_doctor(Path(args.comfy_dir) if args.comfy_dir else None)
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        return 0 if rep["ok"] else 2

    if args.cmd == "lint":
        wf = json.loads(Path(args.workflow).read_text(encoding="utf-8-sig"))
        if args.offline:
            res = _local_lint_fallback(wf, args.ram)
        else:
            try:
                st, res = client.lint(wf, target_ram_gb=args.ram)
                if st != 200:
                    res = _local_lint_fallback(wf, args.ram)
            except Exception:
                res = _local_lint_fallback(wf, args.ram)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res.get("mps_ready") else 2

    if args.cmd == "qc":
        tel = probe_media_file(Path(args.media), ffmpeg_bin=args.ffmpeg, ffprobe_bin=args.ffprobe)
        graded = _local_qc_grade(tel, args.profile)
        print(json.dumps(graded, indent=2, ensure_ascii=False))
        return 0 if graded["passed"] else 2

    if args.cmd == "pacing":
        sb = json.loads(Path(args.storyboard).read_text(encoding="utf-8-sig"))
        shots = sb.get("shots", sb) if isinstance(sb, dict) else sb
        st, res = client.pacing(shots)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if st == 200 else 1

    if args.cmd == "register":
        st, res = client.register_free_key(args.email)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if st == 200 else 1

    if args.cmd == "transpile":
        wf = json.loads(Path(args.workflow).read_text(encoding="utf-8-sig"))
        st, res = client.transpile(wf, target_ram_gb=args.ram)
        if st == 200 and args.out and "transpiled_workflow" in res:
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(json.dumps(res["transpiled_workflow"], indent=2), encoding="utf-8")
            res["saved_to"] = str(out_p)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if st == 200 else 1

    if args.cmd == "compile":
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8-sig"))
        st, res = client.compile_cinema_cut(manifest, codec=args.codec, target_lufs=args.lufs)
        if st == 200 and "otio_timeline" in res:
            out_dir = Path(args.out_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            proj = str(manifest.get("project_name", "timeline"))
            otio_p = out_dir / f"{proj}.otio"
            sh_p = out_dir / "run_cinema_master.sh"
            otio_p.write_text(json.dumps(res["otio_timeline"], indent=2), encoding="utf-8")
            sh_p.write_text(res["executable_bash_script"], encoding="utf-8")
            written = {"otio": str(otio_p), "script": str(sh_p)}
            if res.get("fcpxml_timeline"):
                fcp_p = out_dir / f"{proj}.fcpxml"
                fcp_p.write_text(res["fcpxml_timeline"], encoding="utf-8")
                written["fcpxml"] = str(fcp_p)
            res["written_files"] = written
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if st == 200 else 1

    if args.cmd == "srt2timeline":
        src_txt = Path(args.source).read_text(encoding="utf-8-sig")
        st, res = client.srt_to_timeline(src_txt, project_name=args.project, fps=args.fps, preview_only=bool(args.preview))
        if st == 200 and "otio_timeline" in res:
            out_dir = Path(args.out_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            otio_p = out_dir / f"{args.project}.otio"
            fcp_p = out_dir / f"{args.project}.fcpxml"
            otio_p.write_text(json.dumps(res["otio_timeline"], indent=2), encoding="utf-8")
            written = {"otio": str(otio_p)}
            if res.get("fcpxml_timeline"):
                fcp_p.write_text(res["fcpxml_timeline"], encoding="utf-8")
                written["fcpxml"] = str(fcp_p)
            if res.get("executable_bash_script"):
                sh_p = out_dir / "run_cinema_master.sh"
                sh_p.write_text(res["executable_bash_script"], encoding="utf-8")
                written["script"] = str(sh_p)
            res["written_files"] = written
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if st == 200 else 1

    if args.cmd == "certify":
        tel = probe_media_file(Path(args.media), ffmpeg_bin=args.ffmpeg, ffprobe_bin=args.ffprobe)
        st, res = client.certify_qc(tel, profile=args.profile, input_path=args.media, output_path="master_certified.mp4")
        if st == 200 and res.get("certificate_html"):
            out_p = Path(args.out)
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(res["certificate_html"], encoding="utf-8")
            res["certificate_html"] = f"<written to {out_p}>"
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if st == 200 and res.get("audit", {}).get("passed") else 2

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
