"""SiliconCraft Open-Core CLI (`siliconcraft`).

Commands:
  doctor       — Inspect Apple Silicon RAM/Swap/Wired limit, FFmpeg & ComfyUI traps
  lint         — Static 28-rule Zero-CUDA ComfyUI workflow linter (free, incl. Wan 2.7/3.0, FLUX.3, LTX-2.5)
  qc           — Local ffprobe OR zero-dependency pure-Python ISO-BMFF MP4/MOV box QC (hvc1/10-bit/BT.709/VFR)
  karaoke      — 100% offline Word-Level Karaoke .ass + Resolve .fcpxml 1.10 from MacWhisper/WhisperX .json or .srt
  whisper-cmd  — Generate 1-click $0 local mlx-whisper / WhisperX / faster-whisper / whisper.cpp commands
  pacing       — Audit storyboard JSON for robotic hard cuts & breathing room (free)
  register     — Obtain instant free 100-credit/mo developer API key
  transpile    — Auto-rewrite CUDA ComfyUI JSON -> verified MPS JSON + 1-click install_mac_mps.sh
  srt2timeline — Convert SRT/VTT/Script -> DaVinci .otio, FCPXML 1.10, Resolve Text+, Karaoke, Fillers & 9:16 Shorts
  compile      — Compile storyboard -> 6-track DaVinci .otio + Karaoke + Resolve Text+ + 10-bit & 9:16 Shorts script
  certify      — Probe local video & emit SHA-256 signed HTML QC certificate + 6-platform loudness matrix
  mcp          — Start local stdio MCP server for Claude Code / Cursor / Codex / Antigravity

Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from . import __version__
from .local_auto_edit import (
    detect_media_silences,
    run_auto_edit_pipeline,
    run_local_whisper,
)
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
from .stdio_mcp import serve_stdio


def _local_lint_fallback(wf: dict[str, Any], ram_gb: int) -> dict[str, Any]:
    """28-rule offline fallback linter if network is unavailable."""
    bad_toks = (
        "int8_convrot", "nvfp4", "comfy_kitchen", "fp8_scaled", "scaled_fp8",
        "fp8", "float8", "e4m3fn", "e5m2",
        "sageattention", "sageattn", "nunchaku", "flash_attn", "flashattention", "triton", "xformers",
    )
    flex_toks = ("flex_attention", "flexattention", "flash_attn_3", "flash_attn_4", "spargeattn", "radial_attention")
    int_mm_toks = ("torchao", "bitsandbytes", "bnb_4bit", "bnb_8bit", "svdquant", "int4_wo", "nf4")
    compile_toks = ("torchcompile", "compilemodel", "inductorcompile", "wanvideotorchcompile")
    findings = []
    wf_low = json.dumps(wf).lower()
    has_wan = "wan" in wf_low
    has_ltx = any(t in wf_low for t in ("ltx", "ltxv", "ltx-2", "ltx2"))
    has_heavy_video = any(t in wf_low for t in ("wan", "minimax", "ltx", "hunyuan", "framepack"))
    for nid, node in wf.items():
        if not isinstance(node, dict):
            continue
        cls = str(node.get("class_type", ""))
        cls_low = cls.lower()
        blob = json.dumps(node).lower()
        inputs = node.get("inputs") if isinstance(node.get("inputs"), dict) else {}
        for tok in bad_toks:
            if tok in blob:
                findings.append({"rule_id": f"OFFLINE_TRAP_{tok.upper()}", "severity": "CRITICAL", "node_id": nid, "message": f"Detected `{tok}` in node `{nid}` ({cls})."})
        if any(t in cls_low for t in compile_toks) or any(inputs.get(k) is True for k in ("torch_compile", "compile_model", "use_torch_compile")) or str(inputs.get("backend") or "").lower() in ("inductor", "cudagraphs"):
            findings.append({"rule_id": "MPS_TORCH_COMPILE_HANG_CRASH", "severity": "ERROR", "node_id": nid, "message": f"Node `{nid}` ({cls}) enables torch.compile/Inductor which hangs at 0% GPU on macOS MPS."})
        if any(t in blob for t in flex_toks):
            findings.append({"rule_id": "MPS_FLEX_ATTENTION_UNSUPPORTED", "severity": "CRITICAL", "node_id": nid, "message": f"Node `{nid}` ({cls}) requests CUDA-only FlexAttention/FlashAttn-3/4/RadialAttention; switch to `sdpa`."})
        if any(t in blob for t in int_mm_toks):
            findings.append({"rule_id": "MPS_INT_MM_QUANT_CRASH", "severity": "CRITICAL", "node_id": nid, "message": f"Node `{nid}` ({cls}) uses bitsandbytes/torchao/INT4 causing `aten::_int_mm` crash on MPS; switch to GGUF."})
        if any(t in cls_low for t in ("teacache", "magcache", "firstblockcache")):
            if str(inputs.get("cache_device") or inputs.get("device") or "").lower() == "cuda":
                findings.append({"rule_id": "WAN3_LTX25_TEACACHE_MPS_NAN_RISK", "severity": "ERROR", "node_id": nid, "message": f"Node `{nid}` ({cls}) sets cache_device=cuda; change to `cpu`."})
            for tk in ("rel_l1_thresh", "thresh", "cache_threshold", "residual_diff_threshold"):
                tv = inputs.get(tk)
                if isinstance(tv, (int, float)) and float(tv) > 0.25:
                    findings.append({"rule_id": "WAN3_LTX25_TEACACHE_MPS_NAN_RISK", "severity": "WARN", "node_id": nid, "message": f"Node `{nid}` ({cls}.{tk}={tv}) > 0.25 risks MPS black frames/NaNs; clamp to <=0.15."})
        if has_wan and str(inputs.get("sampler_name") or "").lower() in ("uni_pc", "uni_pc_bh2"):
            findings.append({"rule_id": "WAN_MPS_UNIPC_COLOR_MUSH", "severity": "ERROR", "node_id": nid, "message": f"Node `{nid}` uses uni_pc on Wan MPS (causes color mush / aten::_linalg_solve_ex error); use euler."})
        if cls == "SaveVideo" and has_ltx and inputs.get("audio") is not None:
            findings.append({"rule_id": "LTX_PYAV_AUDIO_MUX_ERROR22", "severity": "ERROR", "node_id": nid, "message": f"Node `{nid}` SaveVideo.audio triggers PyAV Error 22 on macOS LTX workflows."})
        if cls == "VAEDecode" and has_heavy_video:
            findings.append({"rule_id": "MPS_NDARRAY_INT_MAX_CRASH", "severity": "ERROR", "node_id": nid, "message": f"Node `{nid}` untiled VAEDecode risks Metal MPSNDArray > INT_MAX abort; use VAEDecodeTiled."})
        if str(inputs.get("upscale_method") or "").lower() in ("bicubic", "bislerp") or any(str(inputs.get(dk) or "").lower() in ("float64", "fp64", "double") for dk in ("dtype", "precision", "torch_dtype")):
            findings.append({"rule_id": "MPS_FLOAT64_BICUBIC_UNSUPPORTED", "severity": "ERROR", "node_id": nid, "message": f"Node `{nid}` uses MPS-unsupported float64 or bicubic upscale."})
    blocking = [f for f in findings if f["severity"] in ("CRITICAL", "ERROR")]
    return {"status": "PASS" if not blocking else "FAIL", "mps_ready": not blocking, "target_ram_gb": ram_gb, "rules_checked": 28, "findings": findings, "mode": "offline_fallback_28_rules"}


def _local_qc_grade(tel: dict[str, Any], profile: str) -> dict[str, Any]:
    """Deterministic local QC grade covering resolution, 10-bit depth, Apple hvc1 tag, BT.709, VFR, blackdetect & LUFS."""
    specs = {
        "youtube_4k": (3840, 2160, 10, -14.0, 1.5, -1.0, True, True, True),
        "broadcast_ebu_r128": (1920, 1080, 10, -23.0, 0.5, -1.0, True, True, True),
        "atsc_a85": (1920, 1080, 10, -24.0, 1.0, -2.0, True, True, True),
        "netflix_delivery": (3840, 2160, 10, -27.0, 2.0, -2.0, True, True, True),
        "prores_hq": (1920, 1080, 10, -14.0, 2.0, -1.0, False, True, True),
        "social_vertical": (1080, 1920, 8, -14.0, 1.5, -1.0, True, False, True),
    }
    min_w, min_h, min_bit, tgt_lufs, tol, max_tp, req_hvc1, req_bt709, req_cfr = specs.get(profile, specs["youtube_4k"])
    fails: list[str] = []
    warnings: list[str] = []

    if int(tel.get("width") or 0) < min_w or int(tel.get("height") or 0) < min_h:
        fails.append(f"RESOLUTION_BELOW_SPEC: {tel.get('width', 0)}x{tel.get('height', 0)} < {min_w}x{min_h}")
    if int(tel.get("bit_depth") or 8) < min_bit:
        fails.append(f"EIGHT_BIT_BANDING_RISK: {tel.get('bit_depth', 8)}-bit ({tel.get('pix_fmt', 'yuv420p')}) < {min_bit}-bit")

    codec_name = str(tel.get("codec_name") or "").lower()
    codec_tag = str(tel.get("codec_tag_string") or "").lower()
    if req_hvc1 and codec_name in ("hevc", "h265") and codec_tag != "hvc1":
        fails.append(f"MISSING_HVC1_APPLE_TAG: codec_tag={codec_tag or 'unset'} (QuickTime/FCP/Safari require hvc1)")

    r_fps = float(tel.get("r_frame_rate_float") or tel.get("fps") or 0.0)
    avg_fps = float(tel.get("avg_frame_rate_float") or r_fps)
    if req_cfr and (bool(tel.get("is_vfr")) or (r_fps > 0 and avg_fps > 0 and abs(r_fps - avg_fps) > 0.15)):
        fails.append(f"VFR_AUDIO_DRIFT_RISK: r_fps={r_fps:.3f}, avg_fps={avg_fps:.3f} (Constant Frame Rate required)")

    c_space = str(tel.get("color_space") or "").lower()
    c_prim = str(tel.get("color_primaries") or "").lower()
    if req_bt709 and (c_space != "bt709" or c_prim != "bt709"):
        warnings.append(f"MISSING_BT709_COLOR_TAGS: space={c_space or 'unset'}, primaries={c_prim or 'unset'}")

    if tel.get("has_audio") and int(tel.get("audio_sample_rate") or 0) not in (0, 48000):
        warnings.append(f"AUDIO_SAMPLE_RATE_NOT_48KHZ: {tel.get('audio_sample_rate')} Hz (48000 Hz recommended for video)")

    if int(tel.get("black_flicker_count") or 0) > 0:
        fails.append(f"BLACK_FLICKER_FRAMES_DETECTED: {tel['black_flicker_count']} black flicker span(s)")

    if tel.get("has_audio") and tel.get("integrated_lufs") is not None:
        if abs(float(tel["integrated_lufs"]) - tgt_lufs) > tol:
            fails.append(f"LOUDNESS_OUT_OF_SPEC: {tel['integrated_lufs']} LUFS outside {tgt_lufs} +/- {tol}")
    if tel.get("has_audio") and tel.get("true_peak_dbtp") is not None:
        if float(tel["true_peak_dbtp"]) > max_tp + 0.05:
            fails.append(f"TRUE_PEAK_CLIPPING: {tel['true_peak_dbtp']} dBTP > {max_tp} dBTP")

    overall = "FAIL" if fails else ("PASS_WITH_WARNINGS" if warnings else "PASS")
    return {
        "profile": profile,
        "overall_status": overall,
        "passed": len(fails) == 0,
        "probe_engine": tel.get("probe_engine", "ffprobe"),
        "failures": fails,
        "warnings": warnings,
        "telemetry": tel,
    }


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="siliconcraft", description=f"INLUX Studio — SiliconCraft AI Video Pipeline Compiler & QC CLI v{__version__}")
    ap.add_argument("--version", action="version", version=f"inlux-siliconcraft {__version__}")
    ap.add_argument("--api-base", default="", help="Override API base URL (default: https://studio.sitepulsefoundry.com)")
    ap.add_argument("--api-key", default="", help="Override SILICONCRAFT_API_KEY / Polar License Key")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_doc = sub.add_parser("doctor", help="Inspect Apple Silicon RAM/Swap/Wired limit, FFmpeg & ComfyUI traps")
    p_doc.add_argument("--comfy-dir", default="", help="Path to local ComfyUI directory")
    p_doc.add_argument("--json", action="store_true", help="Emit JSON output")

    p_lint = sub.add_parser("lint", help="Lint a ComfyUI JSON workflow for 28 Zero-CUDA Apple Silicon traps (Free)")
    p_lint.add_argument("workflow", help="Path to ComfyUI API JSON")
    p_lint.add_argument("--ram", type=int, default=96)
    p_lint.add_argument("--offline", action="store_true")

    p_qc = sub.add_parser("qc", help="Run local ffprobe OR zero-ffprobe pure-Python ISO-BMFF MP4/MOV box QC (Exits 2 on FAIL)")
    p_qc.add_argument("media", help="Path to local video file (.mp4/.mov/.mkv)")
    p_qc.add_argument("--profile", default="youtube_4k", choices=["youtube_4k", "broadcast_ebu_r128", "atsc_a85", "netflix_delivery", "prores_hq", "social_vertical"])
    p_qc.add_argument("--container-only", action="store_true", help="Use pure-Python O(1)-seek ISO-BMFF box probe (zero ffprobe/ffmpeg required)")
    p_qc.add_argument("--ffmpeg", default="")
    p_qc.add_argument("--ffprobe", default="")

    p_kar = sub.add_parser("karaoke", help="100% offline Word-Level Karaoke .ass + Resolve .fcpxml 1.10 from MacWhisper/WhisperX .json or .srt (Free)")
    p_kar.add_argument("source", help="Path to MacWhisper/WhisperX/mlx-whisper Word-JSON (.json), .srt, .vtt, chapters, or plain shot script")
    p_kar.add_argument("--project", default="SiliconCraft_Karaoke")
    p_kar.add_argument("--fps", type=float, default=24.0)
    p_kar.add_argument("--karaoke-theme", "--theme", dest="karaoke_theme", default="hormozi_pop", choices=list(ALLOWED_KARAOKE_THEMES))
    p_kar.add_argument("--karaoke-words", "--words", dest="karaoke_words", type=int, default=3, help="Words per karaoke burst (2-5)")
    p_kar.add_argument("--aspect", default="9:16", choices=["9:16", "16:9"], help="Canvas aspect ratio (9:16 Shorts safe-zone or 16:9 landscape)")
    p_kar.add_argument("--remove-fillers", action="store_true", help="Scrub verbal fillers (um/uh/like/you know/stutters) while preserving true word timestamps")
    p_kar.add_argument("--filler-mode", default="standard", choices=["standard", "aggressive"])
    p_kar.add_argument("--font", default="", help="Cross-platform caption font (defaults to Arial / Noto Sans TC for CJK)")
    p_kar.add_argument("--render-alpha", default="", choices=["", "prores", "webm"], help="Directly render Zero-libass CJK+Latin 12-bit ProRes 4444 (.mov) or VP9 Alpha (.webm) overlay via local FFmpeg")
    p_kar.add_argument("--render-burn", default="", help="Directly burn Zero-libass CJK+Latin 1.14x pop-scale captions onto a local .mp4/.mov video")
    p_kar.add_argument("--force-zero-libass", action="store_true", help="Force Pillow/stdlib RGBA pipe even if FFmpeg has libass")
    p_kar.add_argument("--ffmpeg", default="", help="Optional path to local ffmpeg executable")
    p_kar.add_argument("--out-dir", default="./siliconcraft_karaoke")

    p_drfx = sub.add_parser("drfx", help="Generate double-click DaVinci Resolve .drfx Title Pack (10 trapezoidal AnimCurves Mirror=0 templates + 10 PNG thumbs, 100% offline)")
    p_drfx.add_argument("--pack-name", default="INLUX_SiliconCraft", help="Category folder name inside Resolve Effects > Titles")
    p_drfx.add_argument("--font", default="Arial", help="Cross-platform default font")
    p_drfx.add_argument("--out", default="./INLUX_SiliconCraft_Titles_v5.0.drfx", help="Destination .drfx path")

    p_trb = sub.add_parser("transcribe", help="Run local Apple Silicon mlx-whisper / whisper-cli -> word-level JSON (zero upload)")
    p_trb.add_argument("media", help="Path to local video/audio file (.mp4/.mov/.wav)")
    p_trb.add_argument("--model", default="mlx-community/whisper-large-v3-turbo", help="Whisper model ID")
    p_trb.add_argument("--language", default="", help="Optional ISO language code (e.g. en, zh)")
    p_trb.add_argument("--out", default="", help="Destination JSON path (default: <media_stem>_words.json)")

    p_sil = sub.add_parser("silence-cut", help="Stream FFmpeg silencedetect on multi-GB ProRes/MP4 -> DaVinci .fcpxml + .otio (O(1) RAM, 100% offline)")
    p_sil.add_argument("media", help="Path to local video/audio file (.mp4/.mov/.mkv)")
    p_sil.add_argument("--noise-db", type=float, default=-32.0, help="Silence threshold in dB (default: -32.0)")
    p_sil.add_argument("--min-silence", type=float, default=0.45, help="Minimum silence span in seconds (default: 0.45)")
    p_sil.add_argument("--pad", type=float, default=0.08, help="Breath padding around speech in seconds (default: 0.08)")
    p_sil.add_argument("--project", default="", help="Project name (defaults to media filename stem)")
    p_sil.add_argument("--ffmpeg", default="")
    p_sil.add_argument("--ffprobe", default="")
    p_sil.add_argument("--out-dir", default="./siliconcraft_silence_cut")

    p_ae = sub.add_parser("auto-edit", help="1-command 100% offline pipeline: QC + FFmpeg Silence Cut + Local Whisper/SRT + Resolve .fcpxml/.otio/.drfx + Burned/Alpha")
    p_ae.add_argument("media", help="Path to local video file (.mp4/.mov)")
    p_ae.add_argument("--srt", default="", help="Optional .srt/.vtt/Word-JSON transcript (otherwise auto-runs local Whisper or speech-cut fallback)")
    p_ae.add_argument("--project", default="", help="Project name")
    p_ae.add_argument("--aspect", default="9:16", choices=["9:16", "16:9"])
    p_ae.add_argument("--fps", type=int, default=24)
    p_ae.add_argument("--karaoke-theme", "--theme", dest="karaoke_theme", default="hormozi_pop", choices=list(ALLOWED_KARAOKE_THEMES))
    p_ae.add_argument("--karaoke-words", "--words", dest="karaoke_words", type=int, default=3)
    p_ae.add_argument("--noise-db", type=float, default=-32.0)
    p_ae.add_argument("--min-silence", type=float, default=0.45)
    p_ae.add_argument("--no-fillers", action="store_true", help="Disable filler word scrubbing")
    p_ae.add_argument("--no-burn", action="store_true", help="Skip rendering burned-in caption MP4")
    p_ae.add_argument("--render-alpha", default="", choices=["", "prores", "webm"], help="Also render 12-bit ProRes 4444 (.mov) or VP9 Alpha (.webm)")
    p_ae.add_argument("--qc-profile", default="youtube_4k", choices=["youtube_4k", "ebu_r128", "atsc_a85", "netflix", "reels_tiktok", "prores_hq"])
    p_ae.add_argument("--auto-fix-qc", action="store_true", help="Also encode 10-bit hvc1 BT.709 EBU R128 compliant master")
    p_ae.add_argument("--force-zero-libass", action="store_true")
    p_ae.add_argument("--ffmpeg", default="")
    p_ae.add_argument("--ffprobe", default="")
    p_ae.add_argument("--out-dir", default="./siliconcraft_auto_edit")

    p_wcmd = sub.add_parser("whisper-cmd", help="Generate 1-click $0 local mlx-whisper / WhisperX / faster-whisper / whisper.cpp commands")
    p_wcmd.add_argument("media", nargs="?", default="interview_raw.mp4", help="Local media path to transcribe")
    p_wcmd.add_argument("--model", default="large-v3-turbo", help="Whisper model (default: large-v3-turbo)")
    p_wcmd.add_argument("--language", default="auto", help="Language code or auto")
    p_wcmd.add_argument("--out-dir", default="./transcripts", help="Output folder for Word-JSON")

    p_pac = sub.add_parser("pacing", help="Audit storyboard JSON for robotic cuts & breathing room")
    p_pac.add_argument("storyboard", help="Path to storyboard JSON")

    p_reg = sub.add_parser("register", help="Register a free 100-credit/month developer key")
    p_reg.add_argument("--email", required=True)

    p_tr = sub.add_parser("transpile", help="Auto-transpile CUDA ComfyUI JSON -> verified MPS JSON + 1-click install_mac_mps.sh (Pro)")
    p_tr.add_argument("workflow", help="Input broken ComfyUI API JSON")
    p_tr.add_argument("--ram", type=int, default=96)
    p_tr.add_argument("--out", default="", help="Destination path for transpiled JSON")
    p_tr.add_argument("--install-script", default="", help="Optional path to save 1-click install_mac_mps.sh (defaults next to --out)")

    p_cmp = sub.add_parser("compile", help="Compile storyboard -> 6-track DaVinci .otio + FCPXML 1.10 + Karaoke + Resolve Text+ + 9:16 Shorts script (Pro)")
    p_cmp.add_argument("manifest", help="Input storyboard manifest JSON")
    p_cmp.add_argument("--out-dir", default="./siliconcraft_build")
    p_cmp.add_argument("--codec", default="h265_10bit", choices=["h265_10bit", "prores_hq", "h264_high"])
    p_cmp.add_argument("--lufs", type=float, default=-14.0)
    p_cmp.add_argument("--subtitle-mode", default="sidecar_srt", choices=["sidecar_srt", "fcpxml_titles", "resolve_text_plus"])
    p_cmp.add_argument("--highlight", action="store_true", help="Enable deterministic Long-Interview Golden Quote & Chapter tagger")
    p_cmp.add_argument("--dual-aspect-shorts", action="store_true", help="Also emit 16:9 -> 9:16 Shorts/Reels/TikTok safe-zone JSON + FFmpeg master script")
    p_cmp.add_argument("--shorts-focus", default="center", choices=["center", "left_third", "right_third", "speaker_safe"])
    p_cmp.add_argument("--karaoke", action="store_true", help="Emit Word-Level Karaoke .ass + Resolve per-word highlight .fcpxml 1.10")
    p_cmp.add_argument("--karaoke-theme", default=None, choices=list(ALLOWED_KARAOKE_THEMES), help="Word-level karaoke theme (auto-enables karaoke)")
    p_cmp.add_argument("--karaoke-words", type=int, default=None, help="Words per karaoke burst 2-5 (auto-enables karaoke)")

    p_srt = sub.add_parser("srt2timeline", help="Convert .srt/.vtt/chapters/script -> DaVinci .otio, FCPXML 1.10, Karaoke, Resolve Text+, Filler Scrubber & 9:16 Shorts")
    p_srt.add_argument("source", help="Path to .srt, .vtt, or plain shot script file")
    p_srt.add_argument("--project", default="SiliconCraft_Timeline")
    p_srt.add_argument("--fps", type=float, default=24.0)
    p_srt.add_argument("--out-dir", default="./siliconcraft_timeline")
    p_srt.add_argument("--subtitle-mode", default="resolve_text_plus", choices=["sidecar_srt", "fcpxml_titles", "resolve_text_plus"])
    p_srt.add_argument("--highlight", action="store_true", help="Auto-detect Long-Interview Golden Quotes & Chapters")
    p_srt.add_argument("--remove-fillers", action="store_true", help="Strip verbal fillers (um/uh/erm/you know/like/stutters) & drop pure-filler cues")
    p_srt.add_argument("--filler-mode", default="standard", choices=["standard", "aggressive"])
    p_srt.add_argument("--dual-aspect-shorts", action="store_true", help="Also emit 16:9 -> 9:16 Shorts/Reels/TikTok safe-zone JSON + FFmpeg master script")
    p_srt.add_argument("--shorts-focus", default="center", choices=["center", "left_third", "right_third", "speaker_safe"])
    p_srt.add_argument("--karaoke", action="store_true", help="Emit Word-Level Karaoke .ass + Resolve per-word highlight .fcpxml 1.10 (beats Submagic)")
    p_srt.add_argument("--karaoke-theme", default=None, choices=list(ALLOWED_KARAOKE_THEMES), help="Word-level karaoke theme (auto-enables karaoke)")
    p_srt.add_argument("--karaoke-words", type=int, default=None, help="Words per karaoke burst 2-5 (auto-enables karaoke)")
    p_srt.add_argument("--source-media", default="", help="Real local master video path (e.g. ./footage/interview_raw.mov) for Single-Master-Clip relinking (zero Media Offline)")
    p_srt.add_argument("--font", default="", help="Cross-platform caption font")
    p_srt.add_argument("--offline", action="store_true", help="Run offline local Word-Level Karaoke engine without network or API key")
    p_srt.add_argument("--preview", action="store_true", help="Free 3-clip preview export (no API key needed)")

    p_crt = sub.add_parser("certify", help="Probe local video & emit SHA-256 signed HTML QC certificate + 6-platform loudness matrix (Pro)")
    p_crt.add_argument("media", help="Local video path")
    p_crt.add_argument("--profile", default="youtube_4k", choices=["youtube_4k", "broadcast_ebu_r128", "atsc_a85", "netflix_delivery", "prores_hq", "social_vertical"])
    p_crt.add_argument("--container-only", action="store_true", help="Use pure-Python ISO-BMFF container probe (no ffprobe needed)")
    p_crt.add_argument("--out", default="./qc_certificate.html")
    p_crt.add_argument("--ffmpeg", default="")
    p_crt.add_argument("--ffprobe", default="")

    p_ui = sub.add_parser("api-to-ui", help="Convert ComfyUI API JSON into a drag-and-drop ComfyUI UI Canvas workflow .json (100% offline)")
    p_ui.add_argument("workflow", help="Path to ComfyUI *_api.json workflow")
    p_ui.add_argument("--out", default="", help="Output UI canvas .json path (default: <stem>_ui.json)")
    p_ui.add_argument("--title", default="INLUX SiliconCraft Zero-CUDA Workflow", help="Canvas Note title")

    p_gui = sub.add_parser("studio", help="Launch the 4-Tab Zero-Terminal Local GUI Studio on 127.0.0.1 (100% offline)")
    p_gui.add_argument("--port", type=int, default=8410, help="Local port (default: 8410)")
    p_gui.add_argument("--no-browser", action="store_true", help="Start server without opening browser")

    p_drop = sub.add_parser("sync-drop", help="Fetch Monthly Drop & unpack subscriber-only .drfx + Mac MPS workflow ZIP (uses --api-key or SILICONCRAFT_API_KEY)")
    p_drop.add_argument("--drop-id", default="", help="Optional specific drop month (e.g. 2027-01 or 2026-12; defaults to latest)")
    p_drop.add_argument("--out", default="", help="Optional output JSON path")
    p_drop.add_argument("--out-dir", default="./monthly_drops", help="Directory to unpack subscriber Drop ZIP (default: ./monthly_drops)")

    sub.add_parser("mcp", help="Run local stdio MCP server for Claude Code / Cursor / Codex / Antigravity")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.cmd == "mcp":
        return serve_stdio()
    if args.cmd == "studio":
        from .local_gui import main as gui_main
        gui_argv = ["--port", str(args.port)]
        if args.no_browser:
            gui_argv.append("--no-browser")
        return gui_main(gui_argv)
    if args.cmd == "sync-drop":
        import io
        import os
        import urllib.request
        import zipfile
        base = (args.api_base or os.environ.get("SILICONCRAFT_API_BASE") or "https://studio.sitepulsefoundry.com").rstrip("/")
        eff_key = (args.api_key or os.environ.get("SILICONCRAFT_API_KEY") or "").strip()
        hdrs = {"User-Agent": f"INLUX-SiliconCraft-CLI/{__version__}"}
        if eff_key:
            hdrs["Authorization"] = f"Bearer {eff_key}"
        req = urllib.request.Request(f"{base}/api/v1/drops/latest", headers=hdrs)
        with urllib.request.urlopen(req, timeout=20) as resp:
            drop_data = json.loads(resp.read().decode("utf-8"))
        req_drop = str(args.drop_id or "").strip()
        chosen_drop_id = req_drop or str(drop_data.get("drop_id") or "latest")
        b_url = f"{base}/api/v1/drops/{req_drop}/bundle.zip" if req_drop else str(drop_data.get("subscriber_bundle_url") or "")
        if eff_key and b_url and drop_data.get("entitlement") == "pro_drop_unlocked":
            breq = urllib.request.Request(b_url, headers=hdrs)
            with urllib.request.urlopen(breq, timeout=45) as bresp:
                zbytes = bresp.read()
            target_dir = Path(args.out_dir).expanduser() / chosen_drop_id
            target_dir.mkdir(parents=True, exist_ok=True)
            extracted = []
            with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
                for member in zf.namelist():
                    if member.endswith("/") or ".." in Path(member).parts:
                        continue
                    dest = (target_dir / member).resolve()
                    if not str(dest).startswith(str(target_dir.resolve())):
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(member))
                    extracted.append(str(dest))
            drop_data["bundle_drop_id"] = chosen_drop_id
            drop_data["bundle_extracted_to"] = str(target_dir)
            drop_data["bundle_extracted_files"] = extracted
        if args.out:
            Path(args.out).write_text(json.dumps(drop_data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps(drop_data, indent=2, ensure_ascii=False))
        return 0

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
        tel = probe_media_file(
            Path(args.media),
            ffmpeg_bin=args.ffmpeg,
            ffprobe_bin=args.ffprobe,
            container_only=bool(args.container_only),
        )
        graded = _local_qc_grade(tel, args.profile)
        print(json.dumps(graded, indent=2, ensure_ascii=False))
        return 0 if graded["passed"] else 2

    if args.cmd == "whisper-cmd":
        cmds = build_local_whisper_commands(
            args.media,
            model=args.model,
            language=args.language,
            output_dir=args.out_dir,
        )
        print(json.dumps(cmds, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "drfx":
        raw_bytes, meta = build_resolve_drfx_bundle(pack_name=args.pack_name, font_family=args.font)
        out_p = Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_bytes(raw_bytes)
        meta["written_to"] = str(out_p)
        print(json.dumps(meta, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "api-to-ui":
        src_p = Path(args.workflow)
        wf = json.loads(src_p.read_text(encoding="utf-8-sig"))
        ui_graph = convert_comfy_api_to_ui_canvas(
            wf,
            title=args.title,
            note_text=f"Converted from {src_p.name} by INLUX SiliconCraft CLI v{__version__} (100% offline).",
        )
        out_p = Path(args.out) if args.out else src_p.with_name(src_p.stem.replace("_api", "") + "_ui.json")
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(ui_graph, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(json.dumps({"ok": True, "written_to": str(out_p), "nodes": len(ui_graph["nodes"]), "links": len(ui_graph["links"])}, indent=2))
        return 0

    if args.cmd == "karaoke":
        src_txt = Path(args.source).read_text(encoding="utf-8-sig")
        pack = build_offline_karaoke_pack(
            src_txt,
            project_name=args.project,
            fps=args.fps,
            karaoke_theme=args.karaoke_theme,
            words_per_chunk=args.karaoke_words,
            vertical_safe=(args.aspect == "9:16"),
            remove_fillers=bool(args.remove_fillers),
            filler_mode=args.filler_mode,
            font_family=args.font,
        )
        out_dir = Path(args.out_dir)
        written = write_karaoke_pack_files(pack, out_dir, args.project)
        summary = {k: v for k, v in pack.items() if k not in ("karaoke_ass", "karaoke_resolve_fcpxml", "karaoke_resolve_text_plus_setting", "karaoke_timing_json")}
        if args.render_alpha:
            w_px, h_px = (1080, 1920) if args.aspect == "9:16" else (1920, 1080)
            ext = "webm" if args.render_alpha == "webm" else "mov"
            alpha_p = out_dir / f"{args.project}_karaoke_alpha.{ext}"
            summary["alpha_render"] = render_karaoke_alpha_video(
                Path(written["karaoke_ass"]),
                alpha_p,
                width=w_px,
                height=h_px,
                fps=args.fps,
                duration_sec=float(pack.get("total_duration_sec") or 10.0),
                fmt=args.render_alpha,
                ffmpeg_bin=args.ffmpeg,
                force_zero_libass=bool(args.force_zero_libass),
            )
            written["alpha_overlay"] = str(alpha_p)
        if args.render_burn:
            w_px, h_px = (1080, 1920) if args.aspect == "9:16" else (1920, 1080)
            burn_p = out_dir / f"{args.project}_burned_{args.aspect.replace(':', 'x')}.mp4"
            summary["burn_render"] = render_karaoke_burn_video(
                Path(args.render_burn),
                Path(written["karaoke_ass"]),
                burn_p,
                width=w_px,
                height=h_px,
                fps=args.fps,
                duration_sec=float(pack.get("total_duration_sec") or 10.0),
                ffmpeg_bin=args.ffmpeg,
                force_zero_libass=bool(args.force_zero_libass),
            )
            written["burned_mp4"] = str(burn_p)
        summary["written_files"] = written
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "transcribe":
        res = run_local_whisper(Path(args.media), model=args.model, language=args.language)
        if res.get("ok"):
            out_p = Path(args.out) if args.out else Path(args.media).with_name(f"{Path(args.media).stem}_words.json")
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_text(res["transcript_json"], encoding="utf-8")
            print(json.dumps({"ok": True, "engine": res["engine"], "model": res["model"], "chars": res["chars"], "saved_to": str(out_p)}, indent=2, ensure_ascii=False))
            return 0
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 1

    if args.cmd == "silence-cut":
        res = detect_media_silences(
            Path(args.media),
            noise_db=args.noise_db,
            min_silence_sec=args.min_silence,
            pad_sec=args.pad,
            project_name=args.project,
            ffmpeg_bin=args.ffmpeg,
            ffprobe_bin=args.ffprobe,
        )
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        proj = args.project or Path(args.media).stem
        fcp_p = out_dir / f"{proj}_SilenceCut.fcpxml"
        otio_p = out_dir / f"{proj}_SilenceCut.otio"
        fcp_p.write_text(res["fcpxml_timeline"], encoding="utf-8")
        otio_p.write_text(json.dumps(res["otio_timeline"], indent=2), encoding="utf-8")
        summary = {
            "ok": True,
            "engine": res["engine"],
            "total_duration_sec": res["total_duration_sec"],
            "kept_speech_sec": res["kept_speech_sec"],
            "removed_silence_sec": res["removed_silence_sec"],
            "time_saved_pct": res["time_saved_pct"],
            "silences_count": res["silences_count"],
            "speech_segments_count": res["speech_segments_count"],
            "written_files": {"fcpxml": str(fcp_p), "otio": str(otio_p)},
        }
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "auto-edit":
        res = run_auto_edit_pipeline(
            Path(args.media),
            Path(args.out_dir),
            srt_path=(Path(args.srt) if args.srt else None),
            project_name=args.project,
            aspect=args.aspect,
            fps=args.fps,
            karaoke_theme=args.karaoke_theme,
            words_per_chunk=args.karaoke_words,
            noise_db=args.noise_db,
            min_silence_sec=args.min_silence,
            remove_fillers=(not args.no_fillers),
            render_burn=(not args.no_burn),
            render_alpha=args.render_alpha,
            qc_profile=args.qc_profile,
            auto_fix_qc=bool(args.auto_fix_qc),
            ffmpeg_bin=args.ffmpeg,
            ffprobe_bin=args.ffprobe,
            force_zero_libass=bool(args.force_zero_libass),
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0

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
        if st == 200 and "transpiled_workflow" in res:
            if args.out:
                out_p = Path(args.out)
                out_p.parent.mkdir(parents=True, exist_ok=True)
                out_p.write_text(json.dumps(res["transpiled_workflow"], indent=2), encoding="utf-8")
                res["saved_to"] = str(out_p)
            sh_target = args.install_script or (str(Path(args.out).with_name("install_mac_mps.sh")) if args.out else "")
            if sh_target and res.get("install_mac_mps_sh"):
                sh_p = Path(sh_target)
                sh_p.parent.mkdir(parents=True, exist_ok=True)
                sh_p.write_text(res["install_mac_mps_sh"], encoding="utf-8")
                res["install_script_saved_to"] = str(sh_p)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if st == 200 else 1

    if args.cmd == "compile":
        manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8-sig"))
        karaoke_on = bool(args.karaoke or args.karaoke_theme is not None or args.karaoke_words is not None)
        k_theme = args.karaoke_theme or "hormozi_pop"
        k_words = args.karaoke_words if args.karaoke_words is not None else 3
        st, res = client.compile_cinema_cut(
            manifest,
            codec=args.codec,
            target_lufs=args.lufs,
            subtitle_mode=args.subtitle_mode,
            highlight_mode=bool(args.highlight),
            dual_aspect_shorts=bool(args.dual_aspect_shorts),
            shorts_focus=args.shorts_focus,
            karaoke_captions=karaoke_on,
            karaoke_theme=k_theme,
            karaoke_words_per_chunk=k_words,
        )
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
            if res.get("resolve_text_plus_setting"):
                tp_p = out_dir / f"{proj}_TextPlus.setting"
                tp_p.write_text(res["resolve_text_plus_setting"], encoding="utf-8")
                written["resolve_text_plus_setting"] = str(tp_p)
            vsp = res.get("vertical_shorts_plan") or {}
            if vsp.get("vertical_shorts_bash_script"):
                vsh_p = out_dir / "run_shorts_9x16_master.sh"
                vsh_p.write_text(vsp["vertical_shorts_bash_script"], encoding="utf-8")
                written["shorts_9x16_script"] = str(vsh_p)
            if vsp.get("safe_zone_json"):
                vsz_p = out_dir / f"{proj}_shorts_9x16_safezone.json"
                vsz_p.write_text(json.dumps(vsp["safe_zone_json"], indent=2), encoding="utf-8")
                written["shorts_9x16_safezone_json"] = str(vsz_p)
            if isinstance(res.get("karaoke_pack"), dict):
                written.update(write_karaoke_pack_files(res["karaoke_pack"], out_dir, proj))
            res["written_files"] = written
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if st == 200 else 1

    if args.cmd == "srt2timeline":
        src_txt = Path(args.source).read_text(encoding="utf-8-sig")
        karaoke_on = bool(args.karaoke or args.karaoke_theme is not None or args.karaoke_words is not None)
        k_theme = args.karaoke_theme or "hormozi_pop"
        k_words = args.karaoke_words if args.karaoke_words is not None else 3
        if args.offline:
            pack = build_offline_karaoke_pack(
                src_txt,
                project_name=args.project,
                fps=args.fps,
                karaoke_theme=k_theme,
                words_per_chunk=k_words,
                vertical_safe=bool(args.dual_aspect_shorts or karaoke_on),
                remove_fillers=bool(args.remove_fillers),
                filler_mode=args.filler_mode,
            )
            written = write_karaoke_pack_files(pack, Path(args.out_dir), args.project)
            out = {
                "mode": "offline_local_karaoke",
                "project_name": args.project,
                "karaoke_theme": pack["theme"],
                "words_per_chunk": pack["words_per_chunk"],
                "total_chunks": pack["total_chunks"],
                "total_words": pack["total_words"],
                "canvas_resolution": pack["canvas_resolution"],
                "margin_v_px": pack["margin_v_px"],
                "filler_scrub": pack["filler_scrub"],
                "ffmpeg_burn_karaoke_cmd": pack["ffmpeg_burn_karaoke_cmd"],
                "written_files": written,
            }
            print(json.dumps(out, indent=2, ensure_ascii=False))
            return 0

        st, res = client.srt_to_timeline(
            src_txt,
            project_name=args.project,
            fps=args.fps,
            subtitle_mode=args.subtitle_mode,
            highlight_mode=bool(args.highlight),
            remove_fillers=bool(args.remove_fillers),
            filler_mode=args.filler_mode,
            dual_aspect_shorts=bool(args.dual_aspect_shorts),
            shorts_focus=args.shorts_focus,
            karaoke_captions=karaoke_on,
            karaoke_theme=k_theme,
            karaoke_words_per_chunk=k_words,
            source_media_path=(args.source_media or None),
            font_family=args.font,
            preview_only=bool(args.preview),
        )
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
            if res.get("clean_srt_sidecar"):
                srt_p = out_dir / f"{args.project}_clean.srt"
                srt_p.write_text(res["clean_srt_sidecar"], encoding="utf-8")
                written["clean_srt"] = str(srt_p)
            if res.get("resolve_text_plus_setting"):
                tp_p = out_dir / f"{args.project}_TextPlus.setting"
                tp_p.write_text(res["resolve_text_plus_setting"], encoding="utf-8")
                written["resolve_text_plus_setting"] = str(tp_p)
            if res.get("executable_bash_script"):
                sh_p = out_dir / "run_cinema_master.sh"
                sh_p.write_text(res["executable_bash_script"], encoding="utf-8")
                written["script"] = str(sh_p)
            vsp = res.get("vertical_shorts_plan") or {}
            if vsp.get("vertical_shorts_bash_script"):
                vsh_p = out_dir / "run_shorts_9x16_master.sh"
                vsh_p.write_text(vsp["vertical_shorts_bash_script"], encoding="utf-8")
                written["shorts_9x16_script"] = str(vsh_p)
            if vsp.get("safe_zone_json"):
                vsz_p = out_dir / f"{args.project}_shorts_9x16_safezone.json"
                vsz_p.write_text(json.dumps(vsp["safe_zone_json"], indent=2), encoding="utf-8")
                written["shorts_9x16_safezone_json"] = str(vsz_p)
            if isinstance(res.get("karaoke_pack"), dict):
                written.update(write_karaoke_pack_files(res["karaoke_pack"], out_dir, args.project))
            res["written_files"] = written
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if st == 200 else 1

    if args.cmd == "certify":
        tel = probe_media_file(
            Path(args.media),
            ffmpeg_bin=args.ffmpeg,
            ffprobe_bin=args.ffprobe,
            container_only=bool(args.container_only),
        )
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
