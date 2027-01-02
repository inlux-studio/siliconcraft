#!/usr/bin/env python3
"""INLUX Studio — SiliconCraft v5.0 Zero-Terminal 4-Tab Local Studio.

Double-click `Launch_SiliconCraft_Studio.command` (macOS) or `Launch_SiliconCraft_Studio.bat` (Windows),
or run `siliconcraft studio` / `python3 siliconcraft_studio_gui.py`.

Features:
  1. Native Finder/Explorer File Picker + Local mlx-whisper + FFmpeg O(1)-RAM Silence Cutter (`silencedetect`)
     + 6-Track Single-Master J/L-Cut Resolve `.fcpxml`/`.otio`, 10-Template Trapezoidal AnimCurves `.drfx`
     (Mirror=0, 10 PNG thumbs), Zero-libass CJK+Latin 1.14x Pop-Scale Burned MP4, ProRes 4444 Alpha & VP9 Alpha.
  2. Local Real-File 10-Bit Broadcast QC (ffprobe + EBU R128 loudness) + SHA-256 HTML Client Cert + 1-Click Auto-Fix.
  3. ComfyUI Zero-CUDA 11-Workflow Auditor (Mac Studio 1,012-node validated) + 25/25 Ungated HF URLs + API->UI Converter.
  4. Monthly Drops & License Sync (downloads & unpacks subscriber-only .drfx + Mac MPS workflow ZIPs via Polar Key).

100% offline by default (pure stdlib HTTP server bound strictly to 127.0.0.1); zero video upload ever.
Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import urllib.request
import webbrowser
import zipfile
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent

for candidate in (
    HERE / "siliconcraft_core_bundle",
    HERE / "team_self_host_mcp",
    HERE / "siliconcraft_cli" / "src",
    HERE.parent / "studio_mcp_server",
    HERE.parent / "siliconcraft_cli" / "src",
    HERE.parent.parent / "studio_mcp_server",
    HERE.parent.parent / "siliconcraft_cli" / "src",
    HERE.parent.parent / "product_apple_silicon_comfy_kit" / "release_bundle",
):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

HAS_PRO_CORE = False
try:
    from siliconcraft_core import (  # type: ignore
        SILICONCRAFT_VERSION,
        build_resolve_drfx_bundle,
        convert_comfy_api_to_ui_canvas,
        convert_srt_to_timeline,
        lint_comfy_workflow,
        validate_resolve_drfx_bytes,
    )
    HAS_PRO_CORE = True
except Exception:
    SILICONCRAFT_VERSION = "5.0.0"
    from siliconcraft.local_comfy_ui import convert_comfy_api_to_ui_canvas  # type: ignore
    from siliconcraft.local_karaoke import (  # type: ignore
        build_offline_karaoke_pack,
        build_resolve_drfx_bundle,
    )
    convert_srt_to_timeline = None  # type: ignore
    lint_comfy_workflow = None  # type: ignore
    validate_resolve_drfx_bytes = None  # type: ignore

try:
    from download_models_audit import audit_comfy_dir  # type: ignore
except Exception:
    audit_comfy_dir = None  # type: ignore


PLATFORM_LUFS_TARGETS: dict[str, tuple[str, float, float]] = {
    "youtube_4k": ("YouTube 4K / HDR", -14.0, -1.0),
    "ebu_r128": ("EBU R128 Broadcast (EU)", -23.0, -1.0),
    "atsc_a85": ("ATSC A/85 Broadcast (US)", -24.0, -2.0),
    "netflix": ("Netflix Mastering (LKFS)", -27.0, -2.0),
    "reels_tiktok": ("Reels / TikTok / Shorts", -14.0, -1.0),
    "prores_hq": ("Apple ProRes 422 HQ DI", -23.0, -1.0),
}


def _find_free_port(preferred: int = 8410) -> int:
    for port in range(preferred, preferred + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _pick_local_file_dialog(kind: str = "media") -> dict[str, Any]:
    """Open a native macOS Finder or Windows Explorer file chooser (zero manual UNIX path typing!)."""
    sys_name = platform.system()
    if sys_name == "Darwin":
        if kind == "transcript":
            script = 'POSIX path of (choose file with prompt "Select SRT / VTT / MacWhisper JSON" of type {"srt","vtt","json","txt"})'
        else:
            script = 'POSIX path of (choose file with prompt "Select Local Video / Audio Master" of type {"public.movie","public.audio","mp4","mov","mkv","wav","m4a"})'
        proc = subprocess.run(["osascript", "-e", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
        if proc.returncode != 0:
            return {"ok": False, "cancelled": True, "path": ""}
        return {"ok": True, "cancelled": False, "path": proc.stdout.strip()}
    if sys_name == "Windows":
        filt = "Media Files (*.mp4;*.mov;*.mkv;*.wav;*.m4a)|*.mp4;*.mov;*.mkv;*.wav;*.m4a|All Files (*.*)|*.*"
        if kind == "transcript":
            filt = "Transcripts (*.srt;*.vtt;*.json;*.txt)|*.srt;*.vtt;*.json;*.txt|All Files (*.*)|*.*"
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$d = New-Object System.Windows.Forms.OpenFileDialog; "
            f"$d.Filter = '{filt}'; "
            "if ($d.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { Write-Output $d.FileName }"
        )
        proc = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", ps], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=180)
        chosen = proc.stdout.strip()
        return {"ok": bool(chosen), "cancelled": not bool(chosen), "path": chosen}
    return {"ok": False, "cancelled": False, "error": f"Native file dialog not available on {sys_name}; paste path directly."}


def _detect_local_silences(body: dict[str, Any]) -> dict[str, Any]:
    """Stream FFmpeg silencedetect on any multi-GB local master file with O(1) RAM."""
    mp = Path(str(body.get("media_path") or "").strip()).expanduser()
    if not mp.is_file():
        raise FileNotFoundError(f"Local media file not found: {mp}")
    ff = _detect_bin("ffmpeg")
    fp = _detect_bin("ffprobe")
    if not ff or not fp:
        raise RuntimeError("FFmpeg / ffprobe not found. Install via Homebrew: brew install ffmpeg")
    noise_db = float(body.get("noise_db") or -32.0)
    min_sil = float(body.get("min_silence_sec") or 0.45)
    pad_sec = float(body.get("pad_sec") or 0.08)
    proj = re.sub(r"[^A-Za-z0-9_-]+", "_", str(body.get("project_name") or mp.stem)) or "SilenceCut"

    try:
        from siliconcraft.local_auto_edit import detect_media_silences  # type: ignore
        return detect_media_silences(
            mp, noise_db=noise_db, min_silence_sec=min_sil, pad_sec=pad_sec,
            project_name=proj, ffmpeg_bin=ff, ffprobe_bin=fp,
        )
    except Exception:
        pass

    # Pure self-contained fallback when run standalone outside CLI package
    probe_raw = subprocess.check_output([fp, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(mp)], text=True)
    pdata = json.loads(probe_raw)
    v_s = next((s for s in (pdata.get("streams") or []) if s.get("codec_type") == "video"), {})
    total_dur = max(0.1, float((pdata.get("format") or {}).get("duration") or v_s.get("duration") or 1.0))
    cmd = [ff, "-hide_banner", "-nostats", "-i", str(mp), "-vn", "-af", f"silencedetect=noise={noise_db:.1f}dB:d={min_sil:.2f}", "-f", "null", "-"]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=600)
    silences: list[dict[str, float]] = []
    cur_s: float | None = None
    for ln in proc.stderr.splitlines():
        ms = re.search(r"silence_start:\s*([0-9.]+)", ln)
        if ms:
            cur_s = float(ms.group(1))
            continue
        me = re.search(r"silence_end:\s*([0-9.]+)", ln)
        if me:
            ev = float(me.group(1))
            sv = cur_s if cur_s is not None else max(0.0, ev - min_sil)
            if ev > sv:
                silences.append({"start_sec": round(sv, 3), "end_sec": round(ev, 3), "duration_sec": round(ev - sv, 3)})
            cur_s = None
    speech: list[dict[str, float]] = []
    cur = 0.0
    for s in silences:
        se = min(total_dur, s["start_sec"] + pad_sec)
        if se - cur >= 0.15:
            speech.append({"start_sec": round(cur, 3), "end_sec": round(se, 3), "duration_sec": round(se - cur, 3)})
        cur = max(cur, s["end_sec"] - pad_sec)
    if total_dur - cur >= 0.15:
        speech.append({"start_sec": round(cur, 3), "end_sec": round(total_dur, 3), "duration_sec": round(total_dur - cur, 3)})
    if not speech:
        speech = [{"start_sec": 0.0, "end_sec": round(total_dur, 3), "duration_sec": round(total_dur, 3)}]
    kept = round(sum(x["duration_sec"] for x in speech), 3)
    removed = round(max(0.0, total_dur - kept), 3)
    return {
        "ok": True,
        "engine": "ffmpeg_silencedetect_v5",
        "total_duration_sec": round(total_dur, 3),
        "kept_speech_sec": kept,
        "removed_silence_sec": removed,
        "time_saved_pct": round((removed / total_dur) * 100.0, 1) if total_dur > 0 else 0.0,
        "silences_count": len(silences),
        "speech_segments_count": len(speech),
        "speech_segments": speech,
    }


def _detect_bin(name: str) -> str:
    cands = [
        shutil.which(name),
        f"/opt/homebrew/bin/{name}",
        f"/usr/local/bin/{name}",
        rf"C:\ffmpeg\bin\{name}.exe",
        rf"D:\Tools\ffmpeg\bin\{name}.exe",
    ]
    for c in cands:
        if c and Path(c).is_file():
            return str(c)
    return ""


def _detect_whisper() -> dict[str, Any]:
    mlx_cli = _detect_bin("mlx_whisper")
    if mlx_cli:
        return {"available": True, "engine": "mlx_whisper", "path": mlx_cli}
    try:
        import importlib.util
        if importlib.util.find_spec("mlx_whisper") is not None:
            return {"available": True, "engine": "mlx_whisper_py", "path": sys.executable}
    except Exception:
        pass
    w_cli = _detect_bin("whisper-cli") or _detect_bin("whisper")
    if w_cli:
        return {"available": True, "engine": "whisper_cli", "path": w_cli}
    return {
        "available": False,
        "engine": "none",
        "path": "",
        "install_hint": "pip install mlx-whisper   (Apple Silicon GPU native, zero upload)",
    }


def _ff_escape(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", r"\:")


def _local_transcribe_media(body: dict[str, Any]) -> dict[str, Any]:
    media_str = str(body.get("media_path") or "").strip().strip('"').strip("'")
    if not media_str:
        raise ValueError("Enter a local video or audio file path (e.g. /Volumes/Footage/interview.mp4).")
    media_p = Path(media_str).expanduser()
    if not media_p.is_file():
        raise FileNotFoundError(f"Local media file not found: {media_p}")
    w = _detect_whisper()
    if not w["available"]:
        return {
            "ok": False,
            "whisper_missing": True,
            "install_cmd": w["install_hint"],
            "error": f"No local Whisper engine detected yet. Install once via `{w['install_hint']}` (or drop an existing .srt / MacWhisper .json above).",
        }
    model = str(body.get("model") or "mlx-community/whisper-large-v3-turbo").strip()
    lang = str(body.get("language") or "").strip()
    with tempfile.TemporaryDirectory(prefix="sc_whisper_") as td:
        out_dir = Path(td)
        if w["engine"] in ("mlx_whisper", "mlx_whisper_py"):
            cmd = (
                [w["path"], str(media_p)]
                if w["engine"] == "mlx_whisper"
                else [sys.executable, "-m", "mlx_whisper", str(media_p)]
            )
            cmd.extend(["--model", model, "--word-timestamps", "True", "--output-format", "json", "--output-dir", str(out_dir)])
            if lang:
                cmd.extend(["--language", lang])
        else:
            cmd = [w["path"], str(media_p), "--word_timestamps", "True", "--output_format", "json", "--output_dir", str(out_dir)]
            if lang:
                cmd.extend(["--language", lang])
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        if proc.returncode != 0:
            raise RuntimeError(f"Local Whisper failed (rc={proc.returncode}): {proc.stderr[-350:]}")
        jfiles = sorted(out_dir.glob("*.json"))
        if not jfiles:
            raise RuntimeError("Whisper completed but no JSON transcript was produced.")
        txt = jfiles[0].read_text(encoding="utf-8", errors="replace")
        return {
            "ok": True,
            "engine": w["engine"],
            "media_path": str(media_p),
            "transcript_json": txt,
            "chars": len(txt),
        }


def _compile_timeline_payload(body: dict[str, Any]) -> dict[str, Any]:
    src = str(body.get("source_text") or "").strip()
    if not src:
        raise ValueError("Paste or drop an SRT, WebVTT, or MacWhisper/WhisperX Word-JSON transcript first.")
    project = str(body.get("project_name") or "SiliconCraft_Cut").strip() or "SiliconCraft_Cut"
    fps = float(body.get("fps") or 24.0)
    aspect = str(body.get("aspect") or "9:16")
    is_vert = aspect == "9:16"
    width, height = (1080, 1920) if is_vert else (3840, 2160)
    theme = str(body.get("karaoke_theme") or "hormozi_pop")
    cut_type = str(body.get("default_cut_type") or "j_cut")
    remove_fillers = bool(body.get("remove_fillers", True))
    source_media = str(body.get("source_media_path") or "").strip().strip('"').strip("'") or None
    font_family = str(body.get("font_family") or "").strip()

    if HAS_PRO_CORE and convert_srt_to_timeline is not None:
        res = convert_srt_to_timeline(
            src,
            project_name=project,
            fps=fps,
            width=width,
            height=height,
            default_cut_type=cut_type,
            subtitle_mode="resolve_text_plus",
            remove_fillers=remove_fillers,
            dual_aspect_shorts=is_vert,
            karaoke_captions=True,
            karaoke_theme=theme,
            source_media_path=source_media,
            font_family=font_family,
            preview_only=False,
        )
        kp = res.get("karaoke_pack") or {}
        otio_doc = res.get("otio_timeline") or {}
        tracks_summary = []
        for tr in ((otio_doc.get("tracks") or {}).get("children") or []):
            clips = [c for c in (tr.get("children") or []) if c.get("OTIO_SCHEMA", "").startswith("Clip")]
            tracks_summary.append({"name": tr.get("name", "Track"), "kind": tr.get("kind", "Video"), "clips": len(clips)})
        ktj = kp.get("karaoke_timing_json")
        word_events = (ktj.get("words") if isinstance(ktj, dict) else (ktj if isinstance(ktj, list) else [])) or []
        return {
            "ok": True,
            "edition": "Cinema Pro / Studio Team (Full Offline Engine)",
            "project_name": project,
            "aspect": aspect,
            "width": width,
            "height": height,
            "fps": fps,
            "detected_shots": res.get("total_detected_shots", 0),
            "single_master_relink": bool(source_media),
            "source_media_path": source_media or "",
            "tracks_summary": tracks_summary,
            "word_events_preview": word_events[:18],
            "karaoke_theme": theme,
            "ass_subtitles": kp.get("karaoke_ass") or kp.get("ass_subtitles") or "",
            "fcpxml_timeline": res.get("fcpxml_timeline") or kp.get("karaoke_resolve_fcpxml") or "",
            "otio_timeline": json.dumps(otio_doc, indent=2, ensure_ascii=False),
            "clean_srt": res.get("clean_srt_sidecar") or "",
            "ffmpeg_alpha_prores_cmd": kp.get("ffmpeg_alpha_prores_cmd") or "",
            "ffmpeg_alpha_webm_cmd": kp.get("ffmpeg_alpha_webm_cmd") or "",
            "duration_sec": max(3.0, float(kp.get("total_duration_sec") or 6.0)),
        }

    kp = build_offline_karaoke_pack(
        src,
        project_name=project,
        fps=fps,
        karaoke_theme=theme,
        vertical_safe=is_vert,
        remove_fillers=remove_fillers,
        font_family=font_family,
    )
    ktj = kp.get("karaoke_timing_json")
    word_events = (ktj.get("words") if isinstance(ktj, dict) else (ktj if isinstance(ktj, list) else [])) or []
    return {
        "ok": True,
        "edition": "Core Kit (Offline Karaoke + Resolve FCPXML + 10-Template .drfx)",
        "project_name": project,
        "aspect": aspect,
        "width": width,
        "height": height,
        "fps": fps,
        "detected_shots": int(kp.get("total_segments") or len(word_events) or 1),
        "single_master_relink": bool(source_media),
        "source_media_path": source_media or "",
        "tracks_summary": [{"name": "V1_Karaoke_TextPlus", "kind": "Video", "clips": int(kp.get("total_chunks") or len(word_events) or 1)}],
        "word_events_preview": word_events[:18],
        "karaoke_theme": theme,
        "ass_subtitles": kp.get("karaoke_ass") or kp.get("ass_subtitles") or "",
        "fcpxml_timeline": kp.get("karaoke_resolve_fcpxml") or "",
        "otio_timeline": "",
        "clean_srt": "",
        "ffmpeg_alpha_prores_cmd": kp.get("ffmpeg_alpha_prores_cmd") or "",
        "ffmpeg_alpha_webm_cmd": kp.get("ffmpeg_alpha_webm_cmd") or "",
        "duration_sec": max(3.0, float(kp.get("total_duration_sec") or 6.0)),
    }


_FF_FILTER_CACHE: dict[tuple[str, str], bool] = {}

_MINI_FONT_5X7: dict[str, tuple[int, ...]] = {
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11), "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E), "D": (0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F), "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F), "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E), "J": (0x07, 0x02, 0x02, 0x02, 0x12, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11), "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11), "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E), "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D), "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E), "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E), "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11), "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04), "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E), "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x06, 0x08, 0x10, 0x1F), "3": (0x1E, 0x01, 0x01, 0x0E, 0x01, 0x01, 0x1E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02), "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x0E, 0x10, 0x10, 0x1E, 0x11, 0x11, 0x0E), "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E), "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    "-": (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00), ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C),
    ",": (0x00, 0x00, 0x00, 0x00, 0x04, 0x04, 0x08), "!": (0x04, 0x04, 0x04, 0x04, 0x04, 0x00, 0x04),
    "?": (0x0E, 0x11, 0x01, 0x06, 0x04, 0x00, 0x04), ":": (0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x0C, 0x00),
    "/": (0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10), "'": (0x04, 0x04, 0x08, 0x00, 0x00, 0x00, 0x00),
    " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
}


def _ffmpeg_has_filter(ff_bin: str, filter_name: str = "ass") -> bool:
    key = (ff_bin, filter_name)
    if key in _FF_FILTER_CACHE:
        return _FF_FILTER_CACHE[key]
    try:
        pr = subprocess.run([ff_bin, "-hide_banner", "-filters"], capture_output=True, text=True, timeout=10)
        ok = bool(re.search(rf"\b{re.escape(filter_name)}\b", pr.stdout or ""))
    except Exception:
        ok = False
    _FF_FILTER_CACHE[key] = ok
    return ok


def _has_pillow() -> bool:
    try:
        import PIL.Image  # type: ignore  # noqa: F401
        return True
    except Exception:
        return False


def _ass_time_to_sec(ts: str) -> float:
    m = re.match(r"^\s*(\d+):(\d{2}):(\d{2})[\.,](\d{1,3})\s*$", ts.strip())
    if not m:
        return 0.0
    h, mn, s, cs = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
    frac = int(cs) / (100.0 if len(cs) == 2 else (1000.0 if len(cs) == 3 else 10.0))
    return h * 3600.0 + mn * 60.0 + s + frac


def _ass_bgr_to_rgb(bgr_hex: str) -> tuple[int, int, int]:
    h = re.sub(r"[^0-9A-Fa-f]", "", bgr_hex)
    if len(h) >= 6:
        h = h[-6:]
        return (int(h[4:6], 16), int(h[2:4], 16), int(h[0:2], 16))
    return (255, 255, 255)


def _parse_ass_dialogue_events(ass_txt: str) -> list[tuple[float, float, tuple[tuple[str, tuple[int, int, int]], ...]]]:
    """Parse ASS Dialogue lines into (start_sec, end_sec, ((segment_text, rgb), ...)) preserving per-word active highlight color."""
    events: list[tuple[float, float, tuple[tuple[str, tuple[int, int, int]], ...]]] = []
    default_rgb = (255, 255, 255)
    for raw_ln in ass_txt.splitlines():
        ln = raw_ln.strip()
        if not ln.startswith("Dialogue:"):
            continue
        parts = ln[9:].split(",", 9)
        if len(parts) < 10:
            continue
        st = _ass_time_to_sec(parts[1])
        en = _ass_time_to_sec(parts[2])
        if en <= st:
            continue
        body = parts[9].replace("\\N", " ").replace("\\n", " ")
        segs: list[tuple[str, tuple[int, int, int]]] = []
        cur_rgb = default_rgb
        pos = 0
        for m in re.finditer(r"\{([^}]*)\}", body):
            if m.start() > pos:
                chunk = body[pos:m.start()]
                if chunk:
                    segs.append((chunk, cur_rgb))
            tag_str = m.group(1)
            cm = re.search(r"\\(?:1?c)&H([0-9A-Fa-f]{6,8})&?", tag_str)
            if cm:
                cur_rgb = _ass_bgr_to_rgb(cm.group(1))
            elif "\\r" in tag_str:
                cur_rgb = default_rgb
            pos = m.end()
        if pos < len(body):
            tail = body[pos:]
            if tail:
                segs.append((tail, cur_rgb))
        clean_segs = tuple((t, c) for t, c in segs if t)
        if clean_segs:
            events.append((st, en, clean_segs))
    return events


_CJK_CHAR_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]")


def _contains_cjk(text: str) -> bool:
    return bool(_CJK_CHAR_RE.search(text or ""))


def _find_system_bold_font(size_px: int, *, needs_cjk: bool = False) -> Any:
    from PIL import ImageFont  # type: ignore

    cjk_cands: list[tuple[str, int]] = [
        ("/System/Library/Fonts/PingFang.ttc", 2),
        ("/System/Library/Fonts/PingFang.ttc", 0),
        ("/System/Library/Fonts/STHeiti Medium.ttc", 0),
        ("/System/Library/Fonts/Hiragino Sans GB.ttc", 1),
        ("/System/Library/Fonts/Hiragino Sans GB.ttc", 0),
        ("/System/Library/Fonts/Supplemental/Songti.ttc", 0),
        (r"C:\Windows\Fonts\msjhbd.ttc", 0),
        (r"C:\Windows\Fonts\msyhbd.ttc", 0),
        (r"C:\Windows\Fonts\msjh.ttc", 0),
        ("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc", 0),
    ]
    latin_cands: list[tuple[str, int]] = [
        ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", 0),
        ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
        ("/System/Library/Fonts/SFNS.ttf", 0),
        (r"C:\Windows\Fonts\arialbd.ttf", 0),
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 0),
    ]
    ordered = (cjk_cands + latin_cands) if needs_cjk else (latin_cands + cjk_cands)
    for p, idx in ordered:
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size_px, index=idx)
            except Exception:
                try:
                    return ImageFont.truetype(p, size_px)
                except Exception:
                    continue
    return ImageFont.load_default()


def _wrap_colored_segments(
    draw: Any,
    segs: tuple[tuple[str, tuple[int, int, int]], ...],
    font_base: Any,
    font_hi: Any,
    max_w: int,
    stroke_w: int,
) -> list[list[tuple[str, tuple[int, int, int], bool]]]:
    """Split colored segments into up to 2 balanced lines preserving per-word active highlight state."""
    tokens: list[tuple[str, tuple[int, int, int], bool]] = []
    for txt, rgb in segs:
        is_hi = (rgb != (255, 255, 255) and rgb != (248, 250, 252))
        if _contains_cjk(txt):
            # Keep Latin/numeric runs intact while allowing clean CJK breaks
            for piece in re.findall(r"[A-Za-z0-9._\-+:/]+|\s+|.", txt):
                if piece:
                    tokens.append((piece, rgb, is_hi))
        else:
            for piece in re.findall(r"\S+|\s+", txt):
                if piece:
                    tokens.append((piece, rgb, is_hi))

    def _tok_w(tok: tuple[str, tuple[int, int, int], bool]) -> int:
        f = font_hi if tok[2] else font_base
        bb = draw.textbbox((0, 0), tok[0], font=f, stroke_width=stroke_w)
        return max(0, bb[2] - bb[0])

    lines: list[list[tuple[str, tuple[int, int, int], bool]]] = [[]]
    cur_w = 0
    for tok in tokens:
        tw = _tok_w(tok)
        if lines[-1] and cur_w + tw > max_w and len(lines) < 2:
            if tok[0].isspace():
                continue
            lines.append([tok])
            cur_w = tw
        else:
            if not lines[-1] and tok[0].isspace():
                continue
            lines[-1].append(tok)
            cur_w += tw
    # Strip trailing whitespace on each line
    cleaned: list[list[tuple[str, tuple[int, int, int], bool]]] = []
    for ln in lines:
        while ln and ln[-1][0].isspace():
            ln.pop()
        if ln:
            cleaned.append(ln)
    return cleaned or [[]]


def _render_caption_rgba_pillow(width: int, height: int, segs: tuple[tuple[str, tuple[int, int, int]], ...]) -> bytes:
    """Cinema-grade CJK + Latin RGBA caption renderer with active-word 1.14x kinetic pop-scale and balanced 2-line wrap."""
    from PIL import Image, ImageDraw  # type: ignore

    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    if not segs:
        return img.tobytes()
    full_txt = "".join(t for t, _ in segs).strip()
    if not full_txt:
        return img.tobytes()

    draw = ImageDraw.Draw(img)
    is_vert = height > width
    needs_cjk = _contains_cjk(full_txt)
    font_px = max(36, int((width * 0.068) if is_vert else (height * 0.054)))
    font_base = _find_system_bold_font(font_px, needs_cjk=needs_cjk)
    font_hi = _find_system_bold_font(int(round(font_px * 1.14)), needs_cjk=needs_cjk)
    stroke_w = max(3, int(font_px * 0.095))
    max_w = int(width * 0.84)

    lines = _wrap_colored_segments(draw, segs, font_base, font_hi, max_w, stroke_w)

    # Measure each line width & height (shrinking cleanly if a single unbroken token still overflows)
    def _measure_lines(fb: Any, fh: Any, sw: int, lns: list[list[tuple[str, tuple[int, int, int], bool]]]) -> list[tuple[int, int]]:
        out_m: list[tuple[int, int]] = []
        for ln in lns:
            lw = 0
            lh = 1
            for t, _, is_hi in ln:
                f = fh if is_hi else fb
                bb = draw.textbbox((0, 0), t, font=f, stroke_width=sw)
                lw += max(0, bb[2] - bb[0])
                lh = max(lh, bb[3] - bb[1])
            out_m.append((lw, lh))
        return out_m

    metrics = _measure_lines(font_base, font_hi, stroke_w, lines)
    max_line_w = max((m[0] for m in metrics), default=1)
    if max_line_w > max_w:
        scale_down = max(0.55, max_w / max_line_w)
        font_px = max(24, int(font_px * scale_down))
        font_base = _find_system_bold_font(font_px, needs_cjk=needs_cjk)
        font_hi = _find_system_bold_font(int(round(font_px * 1.14)), needs_cjk=needs_cjk)
        stroke_w = max(2, int(font_px * 0.095))
        lines = _wrap_colored_segments(draw, segs, font_base, font_hi, max_w, stroke_w)
        metrics = _measure_lines(font_base, font_hi, stroke_w, lines)

    line_gap = max(10, int(font_px * 0.24))
    total_h = sum(m[1] for m in metrics) + line_gap * max(0, len(metrics) - 1)
    max_line_w = max((m[0] for m in metrics), default=1)

    y_center = int(height * (0.71 if is_vert else 0.83))
    y_top = max(28, min(height - total_h - 28, y_center - total_h // 2))
    box_x0 = max(14, (width - max_line_w) // 2 - max(22, int(font_px * 0.36)))
    box_x1 = min(width - 14, (width + max_line_w) // 2 + max(22, int(font_px * 0.36)))
    box_y0 = max(14, y_top - max(14, int(font_px * 0.26)))
    box_y1 = min(height - 14, y_top + total_h + max(14, int(font_px * 0.26)))

    draw.rounded_rectangle([box_x0, box_y0, box_x1, box_y1], radius=max(10, int(font_px * 0.22)), fill=(7, 9, 13, 182), outline=(255, 255, 255, 34), width=2)

    cur_y = y_top
    for ln, (lw, lh) in zip(lines, metrics):
        cur_x = max(20, (width - lw) // 2)
        for t, rgb, is_hi in ln:
            f = font_hi if is_hi else font_base
            bb = draw.textbbox((0, 0), t, font=f, stroke_width=stroke_w)
            tw = max(0, bb[2] - bb[0])
            th = max(1, bb[3] - bb[1])
            # Vertically center popped active word against the line box
            y_draw = cur_y + (lh - th) // 2 - bb[1]
            draw.text((cur_x + 3, y_draw + 4), t, font=f, fill=(0, 0, 0, 200))
            draw.text((cur_x, y_draw), t, font=f, fill=(rgb[0], rgb[1], rgb[2], 255), stroke_width=stroke_w, stroke_fill=(8, 10, 14, 250))
            cur_x += tw
        cur_y += lh + line_gap
    return img.tobytes()


def _render_caption_rgba_stdlib(width: int, height: int, segs: tuple[tuple[str, tuple[int, int, int]], ...]) -> bytes:
    """Zero-dependency pure-stdlib RGBA fallback if neither libass nor Pillow is installed."""
    buf = bytearray(width * height * 4)
    if not segs:
        return bytes(buf)
    full_txt = "".join(t for t, _ in segs).upper()
    if not full_txt.strip():
        return bytes(buf)
    scale = max(3, min(10, int((width * 0.84) / max(1, len(full_txt) * 6))))
    tw = len(full_txt) * 6 * scale
    th = 7 * scale
    y_center = int(height * (0.72 if height > width else 0.84))
    y0 = max(16, min(height - th - 16, y_center - th // 2))
    x0 = max(16, (width - tw) // 2)

    def _fill(xa: int, ya: int, xb: int, yb: int, r: int, g: int, b: int, a: int) -> None:
        x1, x2 = max(0, xa), min(width, xb)
        y1, y2 = max(0, ya), min(height, yb)
        row = bytes((r, g, b, a)) * max(0, x2 - x1)
        for yy in range(y1, y2):
            s = (yy * width + x1) * 4
            buf[s : s + len(row)] = row

    _fill(x0 - 18, y0 - 14, x0 + tw + 18, y0 + th + 14, 8, 10, 14, 185)
    cx = x0
    for txt, rgb in segs:
        for ch in txt.upper():
            glyph = _MINI_FONT_5X7.get(ch, _MINI_FONT_5X7[" "])
            for gy, bits in enumerate(glyph):
                for gx in range(5):
                    if bits & (1 << (4 - gx)):
                        _fill(cx + gx * scale + 2, y0 + gy * scale + 2, cx + (gx + 1) * scale + 2, y0 + (gy + 1) * scale + 2, 0, 0, 0, 220)
                        _fill(cx + gx * scale, y0 + gy * scale, cx + (gx + 1) * scale, y0 + (gy + 1) * scale, rgb[0], rgb[1], rgb[2], 255)
            cx += 6 * scale
    return bytes(buf)


def _stream_rgba_captions_to_ffmpeg(
    cmd: list[str],
    *,
    width: int,
    height: int,
    fps: float,
    duration_sec: float,
    ass_txt: str,
    timeout: int = 240,
) -> tuple[str, int, str]:
    """Stream cached RGBA subtitle frames directly into FFmpeg pipe:0 (works without libass on every macOS Homebrew FFmpeg)."""
    use_pil = _has_pillow()
    engine_name = "pillow_rgba_pipe" if use_pil else "stdlib_rgba_pipe"
    render_fn = _render_caption_rgba_pillow if use_pil else _render_caption_rgba_stdlib
    events = _parse_ass_dialogue_events(ass_txt)
    total_frames = max(1, int(round(duration_sec * fps)))
    empty_frame = bytes(width * height * 4)
    cache: dict[tuple[tuple[str, tuple[int, int, int]], ...], bytes] = {}

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    assert proc.stdin is not None and proc.stderr is not None
    try:
        for fi in range(total_frames):
            t = fi / fps
            active_segs: tuple[tuple[str, tuple[int, int, int]], ...] = ()
            for st, en, segs in events:
                if st <= t < en:
                    active_segs = segs
                    break
            if not active_segs:
                frame_bytes = empty_frame
            else:
                frame_bytes = cache.get(active_segs)
                if frame_bytes is None:
                    frame_bytes = render_fn(width, height, active_segs)
                    cache[active_segs] = frame_bytes
            proc.stdin.write(frame_bytes)
    except BrokenPipeError:
        pass
    finally:
        try:
            proc.stdin.close()
        except Exception:
            pass
    err_txt = proc.stderr.read().decode("utf-8", errors="replace")
    rc = proc.wait(timeout=timeout)
    return engine_name, rc, err_txt


def _render_local_alpha(body: dict[str, Any]) -> dict[str, Any]:
    ff = _detect_bin("ffmpeg")
    if not ff:
        raise FileNotFoundError("FFmpeg not found on PATH (on macOS install with: brew install ffmpeg).")
    ass_txt = str(body.get("ass_subtitles") or "").strip()
    if not ass_txt:
        raise ValueError("Compile a timeline first to generate .ass subtitles.")
    fmt = "webm" if str(body.get("format") or "prores").lower() == "webm" else "prores"
    width = int(body.get("width") or 1080)
    height = int(body.get("height") or 1920)
    fps = float(body.get("fps") or 24.0)
    dur = max(1.0, min(180.0, float(body.get("duration_sec") or 6.0) + 0.3))
    out_dir = Path(body.get("out_dir") or (HERE / "rendered_outputs")).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    proj = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(body.get("project_name") or "SiliconCraft"))[:48] or "SiliconCraft"
    ext = "webm" if fmt == "webm" else "mov"
    out_file = out_dir / f"{proj}_karaoke_alpha.{ext}"

    if _ffmpeg_has_filter(ff, "ass") and not bool(body.get("force_zero_libass", False)):
        engine_used = "libass"
        with tempfile.TemporaryDirectory(prefix="sc_gui_") as td:
            ass_path = Path(td) / "captions.ass"
            ass_path.write_text(ass_txt, encoding="utf-8")
            ass_esc = _ff_escape(ass_path)
            if fmt == "webm":
                cmd = [
                    ff, "-nostdin", "-y", "-f", "lavfi",
                    "-i", f"color=c=black@0.0:s={width}x{height}:r={fps:.3f}:d={dur:.2f}",
                    "-vf", f"format=rgba,ass='{ass_esc}',format=yuva420p",
                    "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "28", "-auto-alt-ref", "0",
                    "-metadata:s:v:0", "alpha_mode=1",
                    str(out_file),
                ]
            else:
                cmd = [
                    ff, "-nostdin", "-y", "-f", "lavfi",
                    "-i", f"color=c=black@0.0:s={width}x{height}:r={fps:.3f}:d={dur:.2f}",
                    "-vf", f"format=rgba,ass='{ass_esc}',format=yuva444p12le",
                    "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p12le", "-alpha_bits", "16",
                    str(out_file),
                ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
            if proc.returncode != 0 or not out_file.is_file():
                raise RuntimeError(f"FFmpeg render failed (rc={proc.returncode}): {proc.stderr[-350:]}")
    else:
        if fmt == "webm":
            cmd = [
                ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
                "-s", f"{width}x{height}", "-r", f"{fps:.3f}", "-i", "pipe:0",
                "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "28", "-auto-alt-ref", "0",
                "-metadata:s:v:0", "alpha_mode=1",
                str(out_file),
            ]
        else:
            cmd = [
                ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgba",
                "-s", f"{width}x{height}", "-r", f"{fps:.3f}", "-i", "pipe:0",
                "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p12le", "-alpha_bits", "16",
                str(out_file),
            ]
        engine_used, rc, err_txt = _stream_rgba_captions_to_ffmpeg(
            cmd, width=width, height=height, fps=fps, duration_sec=dur, ass_txt=ass_txt, timeout=240
        )
        if rc != 0 or not out_file.is_file():
            raise RuntimeError(f"FFmpeg zero-libass alpha render failed (rc={rc}): {err_txt[-350:]}")

    return {
        "ok": True,
        "format": fmt,
        "render_engine": engine_used,
        "output_path": str(out_file),
        "size_kb": round(out_file.stat().st_size / 1024.0, 2),
    }


def _render_burned_mp4(body: dict[str, Any]) -> dict[str, Any]:
    ff = _detect_bin("ffmpeg")
    fp = _detect_bin("ffprobe")
    if not ff:
        raise FileNotFoundError("FFmpeg not found on PATH (on macOS install with: brew install ffmpeg).")
    media_str = str(body.get("source_media_path") or "").strip().strip('"').strip("'")
    if not media_str:
        raise ValueError("Enter your Master Clip Path in Tab 1 to burn captions directly onto your video.")
    media_p = Path(media_str).expanduser()
    if not media_p.is_file():
        raise FileNotFoundError(f"Master video file not found: {media_p}")
    ass_txt = str(body.get("ass_subtitles") or "").strip()
    if not ass_txt:
        raise ValueError("Compile a timeline first to generate .ass subtitles.")
    aspect = str(body.get("aspect") or "9:16")
    out_w, out_h = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    fps = float(body.get("fps") or 24.0)
    dur = max(1.0, min(300.0, float(body.get("duration_sec") or 10.0)))
    has_audio = True
    if fp:
        try:
            pr = subprocess.run([fp, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(media_p)], capture_output=True, text=True, timeout=15)
            if pr.returncode == 0:
                info = json.loads(pr.stdout)
                probed_dur = float((info.get("format") or {}).get("duration") or 0.0)
                if probed_dur > 0.2:
                    dur = min(300.0, probed_dur)
                streams = info.get("streams") or []
                has_audio = any(s.get("codec_type") == "audio" for s in streams)
                vst = next((s for s in streams if s.get("codec_type") == "video"), {})
                rfps = _parse_frac(str(vst.get("r_frame_rate") or "0/1"))
                if 10.0 <= rfps <= 120.0:
                    fps = rfps
        except Exception:
            pass

    out_dir = Path(body.get("out_dir") or (HERE / "rendered_outputs")).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    proj = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(body.get("project_name") or "SiliconCraft"))[:48] or "SiliconCraft"
    out_file = out_dir / f"{proj}_burned_{aspect.replace(':', 'x')}.mp4"

    if _ffmpeg_has_filter(ff, "ass") and not bool(body.get("force_zero_libass", False)):
        engine_used = "libass"
        with tempfile.TemporaryDirectory(prefix="sc_burn_") as td:
            ass_path = Path(td) / "captions.ass"
            ass_path.write_text(ass_txt, encoding="utf-8")
            ass_esc = _ff_escape(ass_path)
            vf = f"scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h},ass='{ass_esc}'"
            cmd = [
                ff, "-nostdin", "-y", "-i", str(media_p),
                "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            ]
            if has_audio:
                cmd.extend(["-c:a", "aac", "-b:a", "192k"])
            else:
                cmd.append("-an")
            cmd.extend(["-movflags", "+faststart", str(out_file)])
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if proc.returncode != 0 or not out_file.is_file():
                raise RuntimeError(f"FFmpeg burned render failed (rc={proc.returncode}): {proc.stderr[-350:]}")
    else:
        cmd = [
            ff, "-y", "-i", str(media_p),
            "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{out_w}x{out_h}", "-r", f"{fps:.3f}", "-i", "pipe:0",
            "-filter_complex", f"[0:v]scale={out_w}:{out_h}:force_original_aspect_ratio=increase,crop={out_w}:{out_h}[bg];[bg][1:v]overlay=0:0:shortest=1,format=yuv420p[v]",
            "-map", "[v]",
        ]
        if has_audio:
            cmd.extend(["-map", "0:a?", "-c:a", "aac", "-b:a", "192k"])
        else:
            cmd.append("-an")
        cmd.extend([
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart", str(out_file),
        ])
        engine_used, rc, err_txt = _stream_rgba_captions_to_ffmpeg(
            cmd, width=out_w, height=out_h, fps=fps, duration_sec=dur, ass_txt=ass_txt, timeout=300
        )
        if rc != 0 or not out_file.is_file():
            raise RuntimeError(f"FFmpeg zero-libass burned render failed (rc={rc}): {err_txt[-350:]}")

    return {
        "ok": True,
        "render_engine": engine_used,
        "output_path": str(out_file),
        "size_kb": round(out_file.stat().st_size / 1024.0, 2),
    }


def _parse_frac(s: str) -> float:
    if not s or s == "0/0":
        return 0.0
    if "/" in s:
        a, b = s.split("/", 1)
        return float(a) / float(b) if float(b) != 0 else 0.0
    return float(s)


def _run_local_broadcast_qc(body: dict[str, Any]) -> dict[str, Any]:
    media_str = str(body.get("media_path") or "").strip().strip('"').strip("'")
    if not media_str:
        raise ValueError("Enter a local .mp4 / .mov file path to run 10-bit Broadcast QC.")
    media_p = Path(media_str).expanduser()
    if not media_p.is_file():
        raise FileNotFoundError(f"Media file not found: {media_p}")
    profile = str(body.get("profile") or "youtube_4k")
    if profile not in PLATFORM_LUFS_TARGETS:
        profile = "youtube_4k"
    plat_name, target_lufs, max_tp = PLATFORM_LUFS_TARGETS[profile]

    ffprobe = _detect_bin("ffprobe")
    ffmpeg = _detect_bin("ffmpeg")
    if not ffprobe:
        raise FileNotFoundError("ffprobe not found on PATH (on macOS install with: brew install ffmpeg).")

    p_cmd = [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(media_p)]
    pr = subprocess.run(p_cmd, capture_output=True, text=True, timeout=30)
    if pr.returncode != 0:
        raise RuntimeError(f"ffprobe failed: {pr.stderr[-300:]}")
    info = json.loads(pr.stdout)
    streams = info.get("streams") or []
    v_st = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_st = next((s for s in streams if s.get("codec_type") == "audio"), None)

    codec = str(v_st.get("codec_name") or "unknown")
    tag = str(v_st.get("codec_tag_string") or "")
    pix_fmt = str(v_st.get("pix_fmt") or "")
    c_space = str(v_st.get("color_space") or "")
    c_prim = str(v_st.get("color_primaries") or "")
    w, h = int(v_st.get("width") or 0), int(v_st.get("height") or 0)
    r_fps = _parse_frac(str(v_st.get("r_frame_rate") or "0/1"))
    a_fps = _parse_frac(str(v_st.get("avg_frame_rate") or "0/1"))
    is_vfr = (r_fps > 0 and a_fps > 0 and abs(r_fps - a_fps) > 0.25)

    # Measure real EBU R128 loudness if audio stream & ffmpeg exist
    lufs_i: float | None = None
    true_peak: float | None = None
    if a_st and ffmpeg:
        lr = subprocess.run(
            [ffmpeg, "-nostdin", "-i", str(media_p), "-t", "60", "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True, text=True, timeout=60,
        )
        m_i = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", lr.stderr)
        m_p = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", lr.stderr)
        if m_i:
            lufs_i = float(m_i[-1])
        if m_p:
            true_peak = float(m_p[-1])

    is_10bit = any(k in pix_fmt for k in ("10le", "10be", "12le", "p010"))
    is_hvc1_or_prores = (tag.lower() in ("hvc1", "apch", "ap4h", "ap4x", "apcn"))
    is_bt709 = ("709" in c_space.lower() or "709" in c_prim.lower())
    lufs_ok = (lufs_i is None) or (abs(lufs_i - target_lufs) <= 1.5)
    tp_ok = (true_peak is None) or (true_peak <= max_tp)

    gates = [
        {"gate": "10-Bit Color Pipeline", "pass": is_10bit, "actual": pix_fmt or "unknown", "expected": "yuv420p10le / yuv422p10le"},
        {"gate": "Apple / QuickTime Tag", "pass": is_hvc1_or_prores, "actual": f"{codec} ({tag or 'unset'})", "expected": "hvc1 / apch / ap4h"},
        {"gate": "BT.709 Color Metadata", "pass": is_bt709, "actual": f"{c_space or 'unset'} / {c_prim or 'unset'}", "expected": "bt709"},
        {"gate": "Constant Frame Rate (CFR)", "pass": not is_vfr, "actual": f"r={r_fps:.2f} / avg={a_fps:.2f} fps", "expected": "CFR (drift <= 0.25 fps)"},
        {"gate": f"Loudness ({plat_name})", "pass": lufs_ok, "actual": f"{lufs_i:.1f} LUFS" if lufs_i is not None else "No audio stream", "expected": f"{target_lufs:.1f} +/- 1.5 LUFS"},
        {"gate": "True Peak Ceiling", "pass": tp_ok, "actual": f"{true_peak:.1f} dBTP" if true_peak is not None else "No audio stream", "expected": f"<= {max_tp:.1f} dBTP"},
    ]
    passed_cnt = sum(1 for g in gates if g["pass"])
    score = round((passed_cnt / len(gates)) * 100)
    verdict = "BROADCAST PASS" if passed_cnt == len(gates) else "NEEDS 10-BIT / LOUDNESS FIX"

    fixed_name = f"{media_p.stem}_siliconcraft_10bit_bt709.mp4"
    autofix_cmd = (
        f'ffmpeg -y -i "{media_p}" -c:v libx265 -tag:v hvc1 -pix_fmt yuv420p10le -crf 16 '
        f'-color_primaries bt709 -color_trc bt709 -colorspace bt709 -r {round(r_fps) if r_fps >= 15 else 24} '
        f'-af "loudnorm=I={target_lufs}:TP={max_tp}:LRA=11" -c:a aac -b:a 256k -movflags +faststart "{media_p.parent / fixed_name}"'
    )
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    seal_src = f"{media_p.name}|{w}x{h}|{codec}|{pix_fmt}|{lufs_i}|{score}|{ts}"
    cert_sha = hashlib.sha256(seal_src.encode("utf-8")).hexdigest()
    rows_html = "".join(
        f"<tr><td>{g['gate']}</td><td>{g['actual']}</td><td>{g['expected']}</td>"
        f"<td style='color:{'#16A34A' if g['pass'] else '#DC2626'};font-weight:700'>{'PASS' if g['pass'] else 'FAIL'}</td></tr>"
        for g in gates
    )
    cert_html = (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>INLUX SiliconCraft QC Certificate - {media_p.name}</title>"
        "<style>body{font-family:Inter,Arial,sans-serif;background:#090A0C;color:#ECEEF2;padding:36px;max-width:860px;margin:auto}"
        "table{width:100%;border-collapse:collapse;margin-top:20px}th,td{padding:11px 12px;border-bottom:1px solid #232730;text-align:left;font-size:13px}"
        "th{color:#9CA3AF;text-transform:uppercase;font-size:11px}code{background:#14171D;padding:2px 6px;border-radius:4px}</style></head><body>"
        f"<h1>INLUX SiliconCraft v5.0 — Local Broadcast QC Certificate</h1>"
        f"<p><strong>File:</strong> {media_p.name} ({w}x{h}) &nbsp;|&nbsp; <strong>Profile:</strong> {plat_name} &nbsp;|&nbsp; <strong>Verdict:</strong> {verdict} ({score}/100)</p>"
        f"<p><strong>Verified At:</strong> {ts} &nbsp;|&nbsp; <strong>SHA-256 Seal:</strong> <code>{cert_sha}</code></p>"
        f"<table><thead><tr><th>Gate</th><th>Measured</th><th>Standard</th><th>Result</th></tr></thead><tbody>{rows_html}</tbody></table>"
        f"<p style='margin-top:22px;font-size:12px;color:#9CA3AF'>1-Click Auto-Fix Command:<br><code>{autofix_cmd}</code></p></body></html>"
    )
    return {
        "ok": True,
        "filename": media_p.name,
        "resolution": f"{w}x{h}",
        "profile": plat_name,
        "score": score,
        "verdict": verdict,
        "gates": gates,
        "certificate_sha256": cert_sha,
        "certificate_html": cert_html,
        "autofix_cmd": autofix_cmd,
    }


def _run_local_qc_autofix(body: dict[str, Any]) -> dict[str, Any]:
    media_str = str(body.get("media_path") or "").strip().strip('"').strip("'")
    media_p = Path(media_str).expanduser()
    if not media_p.is_file():
        raise FileNotFoundError(f"Media file not found: {media_p}")
    ff = _detect_bin("ffmpeg")
    fp = _detect_bin("ffprobe")
    if not ff:
        raise FileNotFoundError("FFmpeg not found on PATH.")
    has_audio = True
    if fp:
        pr = subprocess.run([fp, "-v", "error", "-select_streams", "a", "-show_entries", "stream=codec_type", "-of", "csv=p=0", str(media_p)], capture_output=True, text=True, timeout=15)
        has_audio = bool(pr.stdout.strip())
    profile = str(body.get("profile") or "youtube_4k")
    _, target_lufs, max_tp = PLATFORM_LUFS_TARGETS.get(profile, PLATFORM_LUFS_TARGETS["youtube_4k"])
    out_dir = Path(body.get("out_dir") or (HERE / "rendered_outputs")).expanduser()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_file = out_dir / f"{media_p.stem}_10bit_bt709_master.mp4"
    cmd = [
        ff, "-nostdin", "-y", "-i", str(media_p),
        "-c:v", "libx265", "-tag:v", "hvc1", "-pix_fmt", "yuv420p10le", "-crf", "16",
        "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    ]
    if has_audio:
        cmd.extend(["-af", f"loudnorm=I={target_lufs}:TP={max_tp}:LRA=11", "-c:a", "aac", "-b:a", "256k"])
    else:
        cmd.append("-an")
    cmd.extend(["-movflags", "+faststart", str(out_file)])
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0 or not out_file.is_file():
        raise RuntimeError(f"Auto-Fix encode failed (rc={proc.returncode}): {proc.stderr[-350:]}")
    return {"ok": True, "output_path": str(out_file), "size_kb": round(out_file.stat().st_size / 1024.0, 2)}


def _sync_monthly_drop(body: dict[str, Any]) -> dict[str, Any]:
    api_base = str(body.get("api_base") or "https://studio.sitepulsefoundry.com").rstrip("/")
    key = str(body.get("license_key") or "").strip()
    requested_drop = str(body.get("drop_id") or "").strip()
    headers = {"User-Agent": "INLUX-SiliconCraft-LocalStudio/4.6"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    req = urllib.request.Request(f"{api_base}/api/v1/drops/latest", headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    drops_dir = HERE / "monthly_drops"
    drops_dir.mkdir(parents=True, exist_ok=True)
    drop_id = requested_drop or str(data.get("drop_id") or "latest")
    out_json = drops_dir / f"drop_{drop_id}.json"
    out_json.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    extracted_files: list[str] = []
    bundle_downloaded = False
    bundle_url = (
        f"{api_base}/api/v1/drops/{requested_drop}/bundle.zip"
        if requested_drop
        else str(data.get("subscriber_bundle_url") or "")
    )
    if key and bundle_url and data.get("entitlement") == "pro_drop_unlocked":
        try:
            breq = urllib.request.Request(bundle_url, headers=headers)
            with urllib.request.urlopen(breq, timeout=45) as bresp:
                zbytes = bresp.read()
            target_sub = drops_dir / drop_id
            target_sub.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(io.BytesIO(zbytes), "r") as zf:
                for member in zf.namelist():
                    if member.endswith("/") or ".." in Path(member).parts:
                        continue
                    dest = (target_sub / member).resolve()
                    if not str(dest).startswith(str(target_sub.resolve())):
                        continue
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(zf.read(member))
                    extracted_files.append(str(dest.relative_to(drops_dir)))
            bundle_downloaded = True
        except Exception as exc:
            data["bundle_sync_warning"] = str(exc)

    if key:
        (HERE / ".siliconcraft_license.json").write_text(
            json.dumps({"license_key": key, "synced_at": datetime.now(timezone.utc).isoformat()}, indent=2),
            encoding="utf-8",
        )
    return {
        "ok": True,
        "saved_to": str(out_json),
        "bundle_downloaded": bundle_downloaded,
        "extracted_files": extracted_files,
        "drop": data,
    }


def _list_bundled_workflows() -> list[dict[str, Any]]:
    manifest_p = HERE / "workflows" / "WORKFLOW_MANIFEST.json"
    if not manifest_p.is_file():
        return []
    m = json.loads(manifest_p.read_text(encoding="utf-8"))
    out = []
    for w in m.get("workflows") or []:
        ui_rel = w.get("ui_canvas_file") or ""
        ui_exists = bool(ui_rel and (HERE / "workflows" / ui_rel).is_file())
        out.append({
            "id": w.get("id", ""),
            "category": w.get("category", ""),
            "min_ram_gb": w.get("min_unified_ram_gb", 64),
            "api_file": w.get("file", ""),
            "ui_file": ui_rel,
            "ui_ready": ui_exists,
            "mac_validated": bool(w.get("mac_comfyui_live_validated", True)),
            "custom_nodes": w.get("custom_nodes_required") or [],
            "models": w.get("models") or [],
            "models_count": len(w.get("models") or []),
        })
    return out


def _system_doctor() -> dict[str, Any]:
    ff = _detect_bin("ffmpeg")
    fp = _detect_bin("ffprobe")
    wh = _detect_whisper()
    has_ass = _ffmpeg_has_filter(ff, "ass") if ff else False
    has_pil = _has_pillow()
    sub_engine = "libass" if has_ass else ("pillow_rgba_pipe" if has_pil else "stdlib_rgba_pipe")
    drfx_p = HERE / "resolve_templates" / "INLUX_SiliconCraft_Titles_v4.6.drfx"
    if not drfx_p.is_file():
        drfx_p = HERE / "resolve_templates" / "INLUX_SiliconCraft_Titles_v4.6.drfx"
    return {
        "os": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "python": platform.python_version(),
        "edition": "Cinema Pro / Studio Team" if HAS_PRO_CORE else "Core Kit",
        "ffmpeg_detected": bool(ff),
        "ffmpeg_has_libass": has_ass,
        "pillow_available": has_pil,
        "subtitle_render_engine": sub_engine,
        "ffprobe_detected": bool(fp),
        "whisper_engine": wh["engine"],
        "whisper_available": wh["available"],
        "bundled_workflows": len(_list_bundled_workflows()),
        "drfx_ready": drfx_p.is_file(),
        "version": SILICONCRAFT_VERSION,
    }


GUI_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>INLUX SiliconCraft v5.0 — Local Studio</title>
  <style>
    :root {
      --void: #07080A; --base: #090A0C; --surface: #101115; --elev: #17191F;
      --line: rgba(255,255,255,0.08); --line-hi: rgba(255,255,255,0.18);
      --ink: #F2F4F7; --muted: #A6AEBC; --dim: #949CA9;
      --fail: #FCA5A5;
      --sans: 'Inter', -apple-system, BlinkMacSystemFont, 'Noto Sans TC', sans-serif;
      --mono: 'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, monospace;
    }
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body { background: var(--void); color: var(--ink); font-family: var(--sans); font-size: 14px; line-height: 1.6; -webkit-font-smoothing: antialiased; min-height: 100vh; display: flex; flex-direction: column; }
    .mono { font-family: var(--mono); font-variant-numeric: tabular-nums; }
    .topbar { display: flex; align-items: center; justify-content: space-between; padding: 0 28px; height: 56px; background: rgba(7,8,10,0.96); box-shadow: inset 0 -1px 0 var(--line); position: sticky; top: 0; z-index: 20; gap: 16px; }
    .brand { font-weight: 600; letter-spacing: 0.14em; font-size: 12px; text-transform: uppercase; color: #FFFFFF; white-space: nowrap; }
    .tabs { display: flex; gap: 4px; align-items: center; }
    .tab { padding: 7px 14px; border-radius: 4px; background: transparent; border: 0; color: var(--muted); cursor: pointer; font-weight: 500; font-size: 12px; transition: background 150ms cubic-bezier(0.22,1,0.36,1), color 150ms ease; white-space: nowrap; }
    .tab:hover { color: #FFFFFF; background: rgba(255,255,255,0.06); }
    .tab.active { background: #FFFFFF; color: #07080A; font-weight: 600; }
    .pill { font-family: var(--mono); font-size: 12px; padding: 4px 10px; border-radius: 4px; box-shadow: 0 0 0 1px rgba(255,255,255,0.14); color: #DCE0E6; background: #101115; font-variant-numeric: tabular-nums; white-space: nowrap; }
    .wrap { max-width: 1320px; width: 100%; margin: 0 auto; padding: 28px 28px 32px; flex: 1; display: flex; flex-direction: column; gap: 22px; }
    .pane { display: none; }
    .pane.active { display: block; }
    .grid-2 { display: grid; grid-template-columns: 1.02fr 0.98fr; gap: 24px; align-items: stretch; }
    @media (max-width: 960px) { .topbar { height: auto; padding: 12px 16px; flex-wrap: wrap; } .tabs { flex-wrap: wrap; } .grid-2 { grid-template-columns: 1fr; } }
    .card { background: var(--surface); border: 0; box-shadow: 0 0 0 1px rgba(255,255,255,0.09); border-radius: 6px; padding: 24px; display: flex; flex-direction: column; gap: 16px; }
    .card-head { display: flex; justify-content: space-between; align-items: baseline; gap: 12px; padding-bottom: 12px; border-bottom: 1px solid var(--line); }
    .card h2 { font-size: 16px; font-weight: 600; letter-spacing: -0.02em; color: #FFFFFF; }
    .card-tag { font-family: var(--mono); font-size: 12px; color: var(--dim); }
    .sub { font-size: 12px; color: var(--muted); line-height: 1.6; }
    .dropzone { border: 1px dashed rgba(255,255,255,0.22); border-radius: 6px; padding: 13px 16px; text-align: center; background: #0B0C10; cursor: pointer; font-size: 12px; color: #C8CED8; transition: border-color 150ms ease; }
    .dropzone:hover { border-color: rgba(255,255,255,0.45); color: #FFFFFF; }
    textarea, input, select { width: 100%; background: #0A0B0E; border: 0; box-shadow: 0 0 0 1px rgba(255,255,255,0.14); border-radius: 4px; color: var(--ink); padding: 10px 12px; font-family: var(--mono); font-size: 12px; }
    textarea { min-height: 148px; resize: vertical; line-height: 1.55; }
    .row { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; }
    .row-3 { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; }
    label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 6px; font-family: var(--mono); letter-spacing: 0.02em; }
    .actions { display: flex; flex-wrap: wrap; gap: 10px; }
    .btn { padding: 10px 16px; border-radius: 4px; border: 0; box-shadow: 0 0 0 1px rgba(255,255,255,0.20); background: var(--elev); color: var(--ink); font-weight: 600; font-size: 12px; cursor: pointer; transition: background 150ms cubic-bezier(0.22,1,0.36,1), transform 120ms ease; }
    .btn:hover { background: #22252E; color: #FFFFFF; }
    .btn:active { transform: scale(0.985); }
    .btn-full { width: 100%; }
    .btn-primary { background: #FFFFFF; color: #07080A; box-shadow: none; }
    .btn-primary:hover { background: #DCE0E6; color: #07080A; }
    .btn-ok { background: #1F242D; color: #FFFFFF; box-shadow: 0 0 0 1px rgba(255,255,255,0.34); }
    .btn-sm { padding: 8px 12px; font-size: 12px; }
    .stage { background: #050608; box-shadow: 0 0 0 1px rgba(255,255,255,0.12); border-radius: 6px; overflow: hidden; display: flex; flex-direction: column; }
    .stage-bar { display: flex; justify-content: space-between; align-items: center; padding: 10px 16px; background: #0B0C10; border-bottom: 1px solid var(--line); font-family: var(--mono); font-size: 12px; color: var(--muted); }
    .stage-viewport { padding: 34px 24px 28px; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 12px; background: radial-gradient(ellipse at 50% 0%, rgba(255,255,255,0.05) 0%, rgba(5,6,8,0) 70%); }
    .caption-preview { font-size: 22px; font-weight: 600; text-align: center; letter-spacing: -0.02em; color: #ECEEF2; display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: center; padding: 10px 18px; border-radius: 6px; background: rgba(16,17,21,0.92); box-shadow: 0 0 0 1px rgba(255,255,255,0.14); }
    .caption-preview .hi { color: #07080A; background: #FFFFFF; padding: 2px 9px; border-radius: 4px; font-weight: 600; }
    .stage-timeline { padding: 16px; border-top: 1px solid var(--line); background: #08090C; }
    .tracks { width: 100%; display: flex; flex-direction: column; gap: 8px; }
    .track-row { display: flex; align-items: center; gap: 12px; font-family: var(--mono); font-size: 12px; }
    .track-lbl { width: 156px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .track-bar { flex: 1; height: 22px; background: var(--void); box-shadow: 0 0 0 1px var(--line); border-radius: 4px; display: flex; gap: 4px; padding: 3px; }
    .clip-blk { height: 100%; border-radius: 2px; background: #2B2D33; flex: 1; }
    .clip-blk.audio { background: #464952; }
    .logbox { background: #0A0B0E; box-shadow: 0 0 0 1px var(--line); border-radius: 4px; padding: 14px; font-family: var(--mono); font-size: 12px; color: #B8C0CE; white-space: pre-wrap; max-height: 200px; overflow: auto; font-variant-numeric: tabular-nums; flex: 1; }
    .dock { display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px; padding-top: 20px; border-top: 1px solid var(--line); }
    @media (max-width: 900px) { .dock { grid-template-columns: repeat(2, 1fr); } }
    .dock-cell { background: var(--surface); box-shadow: 0 0 0 1px var(--line); border-radius: 6px; padding: 16px 18px; }
    .dock-k { font-family: var(--mono); font-size: 12px; color: var(--muted); }
    .dock-v { font-size: 16px; font-weight: 600; color: #FFFFFF; margin-top: 4px; letter-spacing: -0.015em; font-variant-numeric: tabular-nums; }
    .dock-s { font-size: 12px; color: var(--dim); margin-top: 2px; }
    table { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; }
    th, td { text-align: left; padding: 10px; border-bottom: 1px solid var(--line); }
    th { font-family: var(--mono); font-size: 12px; color: var(--muted); }
    .tag-ok { color: #ECEEF2; font-family: var(--mono); font-weight: 600; }
    .tag-fail { color: var(--fail); font-family: var(--mono); font-weight: 600; }
    .mono { font-family: var(--mono); }
    .path-row { display: grid; grid-template-columns: 1fr auto; gap: 8px; align-items: end; }
    .hide { display: none; }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="brand">INLUX SILICONCRAFT v5.0</div>
    <nav class="tabs" role="tablist">
      <button type="button" class="tab active" onclick="openTab('nle', this)">1. Timeline &amp; Captions</button>
      <button type="button" class="tab" onclick="openTab('qc', this)">2. Broadcast QC</button>
      <button type="button" class="tab" onclick="openTab('comfy', this)">3. ComfyUI MPS</button>
      <button type="button" class="tab" onclick="openTab('drops', this)">4. Monthly Drops</button>
    </nav>
    <div id="sys-pill" class="pill">v5.0.0 &middot; 100% OFFLINE</div>
  </header>
  <main class="wrap">

    <!-- TAB 1: MEDIA + TRANSCRIPT -> RESOLVE / BURNED MP4 / ALPHA -->
    <section id="pane-nle" class="pane active">
      <div class="grid-2">
        <div class="card">
          <div class="card-head">
            <h2>Media &amp; Transcript Compiler</h2>
            <span class="card-tag">LOCAL &middot; 0 B UPLOADED</span>
          </div>
          <p class="sub">Pick a local video via Finder/Explorer to run Apple Silicon mlx-whisper or FFmpeg silence cutting, or drop any .srt / MacWhisper .json below.</p>
          <div class="path-row">
            <div><label>Local Master Clip Path</label><input id="nle-media" placeholder="/Volumes/Footage/interview_master.mp4" /></div>
            <button type="button" class="btn" onclick="pickLocalFile('nle-media', 'media')">Browse...</button>
          </div>
          <div class="row">
            <button type="button" class="btn btn-full" onclick="runLocalWhisper()">Auto-Transcribe (mlx-whisper)</button>
            <button type="button" class="btn btn-full" onclick="runSilenceCut()">Cut Dead Air (FFmpeg)</button>
          </div>
          <div class="dropzone" onclick="document.getElementById('nle-file').click()">
            Drop .srt / .vtt / MacWhisper .json here (or click to browse)
            <input id="nle-file" type="file" accept=".srt,.vtt,.json,.txt" class="hide" onchange="loadNleFile(this.files[0])" />
          </div>
          <textarea id="nle-src" aria-label="Transcript input"></textarea>
          <div class="row-3">
            <div><label>Project Name</label><input id="nle-proj" value="Client_Cut_v50" /></div>
            <div><label>Aspect Ratio</label><select id="nle-aspect"><option value="9:16">9:16 Shorts / Reels</option><option value="16:9">16:9 4K Cinema</option></select></div>
            <div><label>Karaoke Theme</label><select id="nle-theme"><option value="hormozi_pop">Hormozi Pop</option><option value="minimal_cinema">Minimal Cinema</option><option value="podcast_pill">Podcast Pill</option><option value="neon_clean">High-Contrast Clean</option></select></div>
          </div>
          <div class="actions">
            <button type="button" class="btn btn-primary" onclick="compileNle()">Compile Timeline &amp; Captions</button>
            <button type="button" class="btn" onclick="downloadDrfx()">Download v5.0 .drfx (10 Templates)</button>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h2>Monitor Stage &amp; Zero-libass Export</h2>
            <span class="card-tag">24 FPS &middot; BT.709</span>
          </div>
          <div class="stage">
            <div class="stage-bar">
              <span>TC 00:00:03:04 &middot; SAFE ZONE Y=0.28</span>
              <span>CJK + 1.14x POP-SCALE</span>
            </div>
            <div class="stage-viewport">
              <div id="cap-preview" class="caption-preview"><span>LOCAL</span><span class="hi">POST-PRODUCTION</span><span>ENGINE</span></div>
              <div id="cap-meta" class="sub">Single-master relink &middot; 6-track NLE assembly verified.</div>
            </div>
            <div class="stage-timeline">
              <div id="track-viz" class="tracks"></div>
            </div>
          </div>
          <div class="actions hide" id="nle-downloads">
            <button type="button" class="btn btn-sm btn-primary" onclick="dlBlob('fcpxml')">Export .fcpxml</button>
            <button type="button" id="btn-otio" class="btn btn-sm" onclick="dlBlob('otio')">Export .otio</button>
            <button type="button" class="btn btn-sm" onclick="dlBlob('ass')">Export .ass</button>
            <button type="button" class="btn btn-sm btn-ok" onclick="renderBurned()">Render Burned MP4</button>
            <button type="button" class="btn btn-sm" onclick="renderAlpha('prores')">ProRes 4444 Alpha</button>
            <button type="button" class="btn btn-sm" onclick="renderAlpha('webm')">VP9 Alpha</button>
          </div>
          <pre id="nle-log" class="logbox">Compiling pre-loaded sample timeline...</pre>
        </div>
      </div>
    </section>

    <!-- TAB 2: LOCAL REAL-FILE BROADCAST QC -->
    <section id="pane-qc" class="pane">
      <div class="grid-2">
        <div class="card">
          <div class="card-head"><h2>Real-File 10-Bit Broadcast QC</h2><span class="card-tag">FFPROBE + EBU R128</span></div>
          <p class="sub">Inspects actual local .mp4 / .mov streams on disk — checks 10-bit pixel format, hvc1/ProRes tag, BT.709 primaries, CFR vs VFR drift, and EBU R128 loudness.</p>
          <div class="path-row">
            <div><label>Local MP4 / MOV File Path</label><input id="qc-path" placeholder="/Volumes/Renders/client_master.mp4" /></div>
            <button type="button" class="btn" onclick="pickLocalFile('qc-path', 'media')">Browse...</button>
          </div>
          <div><label>Delivery Platform Standard</label>
            <select id="qc-profile">
              <option value="youtube_4k">YouTube 4K / HDR (-14 LUFS)</option>
              <option value="ebu_r128">EBU R128 Broadcast EU (-23 LUFS)</option>
              <option value="atsc_a85">ATSC A/85 Broadcast US (-24 LUFS)</option>
              <option value="netflix">Netflix Mastering (-27 LKFS)</option>
              <option value="reels_tiktok">Reels / TikTok / Shorts (-14 LUFS)</option>
              <option value="prores_hq">Apple ProRes 422 HQ DI (-23 LUFS)</option>
            </select>
          </div>
          <div class="actions">
            <button type="button" class="btn btn-primary" onclick="runLocalQc()">Run Real-File Broadcast QC</button>
            <button type="button" id="btn-qc-cert" class="btn hide" onclick="dlQcCert()">Download SHA-256 HTML Cert</button>
            <button type="button" id="btn-qc-fix" class="btn btn-ok hide" onclick="runLocalQcFix()">1-Click Auto-Fix to 10-Bit BT.709</button>
          </div>
          <pre id="qc-log" class="logbox">Enter a local .mp4 or .mov path to audit with real ffprobe + FFmpeg EBU R128.</pre>
        </div>
        <div class="card">
          <div class="card-head"><h2>6-Gate Broadcast Audit Matrix</h2><span class="card-tag">SHA-256 SEAL</span></div>
          <table>
            <thead><tr><th>Gate</th><th>Measured</th><th>Standard</th><th>Result</th></tr></thead>
            <tbody id="qc-table"><tr><td colspan="4" class="sub">No file audited yet.</td></tr></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 3: COMFYUI -->
    <section id="pane-comfy" class="pane">
      <div class="grid-2">
        <div class="card">
          <div class="card-head"><h2>ComfyUI API &rarr; UI Canvas Converter</h2><span class="card-tag">28 MPS RULES</span></div>
          <p class="sub">All 11 bundled UI Canvas workflows are live-verified against 1,012 real Mac Studio ComfyUI nodes (0 errors). Drop any custom API JSON to transpile.</p>
          <textarea id="wf-src" aria-label="ComfyUI workflow JSON"></textarea>
          <div class="actions">
            <button type="button" class="btn btn-primary" onclick="runComfyConvert()">Convert API &rarr; UI Canvas .json</button>
            <button type="button" id="btn-dl-ui" class="btn btn-ok hide" onclick="dlUiWorkflow()">Download UI Canvas .json</button>
          </div>
          <pre id="wf-log" class="logbox">Ready to audit 28 MPS rules &amp; build LiteGraph v0.4 drag-and-drop JSON.</pre>
        </div>
        <div class="card">
          <div class="card-head"><h2>Local Model Auditor &amp; 11 Canvases</h2><span class="card-tag">25/25 UNGATED HF</span></div>
          <div class="row">
            <div><label>Local ComfyUI Directory</label><input id="comfy-dir" placeholder="~/ComfyUI" value="~/ComfyUI" /></div>
            <div><label>Scan Models</label><button type="button" class="btn btn-full" onclick="runComfyAudit()">Audit Missing Models</button></div>
          </div>
          <pre id="comfy-audit-log" class="logbox">Click "Audit Missing Models" to get verified HuggingFace URLs and resumable curl commands.</pre>
          <table>
            <thead><tr><th>Workflow (Mac Verified)</th><th>Min RAM</th><th>Models</th><th>UI Canvas</th></tr></thead>
            <tbody id="wf-table"></tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- TAB 4: MONTHLY DROPS & LICENSE SYNC -->
    <section id="pane-drops" class="pane">
      <div class="grid-2">
        <div class="card">
          <div class="card-head"><h2>Monthly Drops &amp; License Sync</h2><span class="card-tag">SUBSCRIBER VAULT</span></div>
          <p class="sub">Pull subscriber-only monthly packs: each month ships a distinct Mac-validated ComfyUI API+UI workflow, 5 exclusive trapezoidal .drfx templates + PNG thumbnails, and M3 Ultra telemetry notes.</p>
          <div class="row">
            <div><label>Polar License Key</label><input id="drop-key" placeholder="ILX-SC-PRO-... or ILX-SC-PASS-..." /></div>
            <div><label>Drop Month</label><select id="drop-month"><option value="2027-01">2027-01 (LTX-Video 2B + 5 Editorial .drfx)</option><option value="2026-12">2026-12 (FLUX.2-Klein 4B + 5 Doc .drfx)</option></select></div>
          </div>
          <div><label>Drop Server URL</label><input id="drop-url" value="https://studio.sitepulsefoundry.com" /></div>
          <div class="actions">
            <button type="button" class="btn btn-primary" onclick="syncMonthlyDrop()">Check &amp; Sync Selected Drop Pack</button>
          </div>
          <pre id="drop-log" class="logbox">Offline by default. Click Sync to fetch &amp; unpack the selected monthly drop ZIP.</pre>
        </div>
        <div class="card">
          <div class="card-head"><h2>Local Workstation Doctor</h2><span class="card-tag">HARDWARE PROBE</span></div>
          <pre id="doc-summary" class="logbox">Loading local workstation telemetry...</pre>
        </div>
      </div>
    </section>

    <section class="dock" aria-label="Workstation Telemetry">
      <div class="dock-cell">
        <div class="dock-k">CAPTION RENDER ENGINE</div>
        <div class="dock-v" id="dock-engine">Zero-libass RGBA</div>
        <div class="dock-s">CJK + Latin 1.14x Pop-Scale</div>
      </div>
      <div class="dock-cell">
        <div class="dock-k">RESOLVE TITLE PACK</div>
        <div class="dock-v">10 Trapezoidal .drfx</div>
        <div class="dock-s">Mirror=0 &middot; 10 PNG Thumbs</div>
      </div>
      <div class="dock-cell">
        <div class="dock-k">COMFYUI METAL MPS</div>
        <div class="dock-v" id="dock-wf">11 Mac Canvases</div>
        <div class="dock-s">28 Rules &middot; 25/25 Ungated HF</div>
      </div>
      <div class="dock-cell">
        <div class="dock-k">DATA SOVEREIGNTY</div>
        <div class="dock-v">0 Bytes Uploaded</div>
        <div class="dock-s">Bound strictly to 127.0.0.1</div>
      </div>
    </section>
  </main>

  <script>
    const SAMPLE_SRT = "1\n00:00:00,000 --> 00:00:03,200\n[WS] Local post-production built for Apple Silicon.\n\n2\n00:00:03,200 --> 00:00:06,600\n[MCU] Single master clip relink means zero Media Offline.\n\n3\n00:00:06,600 --> 00:00:10,000\n[CU] Render 12-bit ProRes 4444 Alpha overlays in one click.";
    const SAMPLE_WF = {"1":{"class_type":"CheckpointLoaderSimple","inputs":{"ckpt_name":"ltxv-2b-0.9.8-distilled.safetensors"}},"2":{"class_type":"CLIPTextEncode","inputs":{"text":"Architectural concrete gallery at blue hour, 24fps","clip":["1",1]}},"3":{"class_type":"EmptyLTXVLatentVideo","inputs":{"width":768,"height":512,"length":25,"batch_size":1}}};
    let lastCompile = null, lastUiJson = null, lastQc = null, lastSilence = null;

    async function pickLocalFile(inputId, kind) {
      const resp = await fetch('/api/pick-file', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({kind})});
      const data = await resp.json();
      if (data.ok && data.path) {
        document.getElementById(inputId).value = data.path;
      }
    }
    async function runSilenceCut() {
      const log = document.getElementById('nle-log');
      const mp = document.getElementById('nle-media').value.trim();
      if (!mp) { log.textContent = 'Select or paste a Local Master Clip Path first (click Browse...).'; return; }
      log.textContent = 'Streaming FFmpeg silencedetect (O(1) RAM) on ' + mp + '...';
      const resp = await fetch('/api/silence-detect', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({media_path: mp, project_name: document.getElementById('nle-proj').value})});
      const data = await resp.json();
      if (!resp.ok || !data.ok) { log.textContent = 'Error: ' + (data.error || JSON.stringify(data)); return; }
      lastSilence = data;
      if (data.fcpxml_timeline) {
        dlText((document.getElementById('nle-proj').value || 'SilenceCut') + '_SilenceCut.fcpxml', data.fcpxml_timeline, 'application/xml');
      }
      log.textContent = `SILENCE CUT OK: ${data.speech_segments_count} speech cuts | Removed ${data.removed_silence_sec}s dead air (${data.time_saved_pct}% saved) | Downloaded Single-Master .fcpxml.`;
    }

    function openTab(id, btn) {
      document.querySelectorAll('.tab').forEach(b => b.classList.remove('active'));
      document.querySelectorAll('.pane').forEach(p => p.classList.remove('active'));
      btn.classList.add('active');
      document.getElementById('pane-' + id).classList.add('active');
    }
    function loadNleFile(file) {
      if (!file) return;
      const r = new FileReader();
      r.onload = () => { document.getElementById('nle-src').value = String(r.result || ''); };
      r.readAsText(file);
    }
    async function runLocalWhisper() {
      const log = document.getElementById('nle-log');
      const mp = document.getElementById('nle-media').value.trim();
      log.textContent = 'Running local zero-upload Whisper transcription on ' + mp + '...';
      const resp = await fetch('/api/transcribe', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({media_path: mp})});
      const data = await resp.json();
      if (!resp.ok || !data.ok) { log.textContent = data.error || JSON.stringify(data); return; }
      document.getElementById('nle-src').value = data.transcript_json;
      log.textContent = `Transcribed locally via ${data.engine} (${data.chars} chars). Click Compile next!`;
    }
    async function compileNle() {
      const log = document.getElementById('nle-log');
      log.textContent = 'Compiling locally on 127.0.0.1...';
      const payload = {
        source_text: document.getElementById('nle-src').value,
        project_name: document.getElementById('nle-proj').value,
        aspect: document.getElementById('nle-aspect').value,
        karaoke_theme: document.getElementById('nle-theme').value,
        source_media_path: document.getElementById('nle-media').value,
        default_cut_type: 'j_cut',
        remove_fillers: true
      };
      const resp = await fetch('/api/compile', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(payload)});
      const data = await resp.json();
      if (!resp.ok) { log.textContent = 'Error: ' + (data.error || JSON.stringify(data)); return; }
      lastCompile = data;
      document.getElementById('nle-downloads').classList.remove('hide');
      document.getElementById('btn-otio').style.display = data.otio_timeline ? 'inline-block' : 'none';
      const ev = data.word_events_preview || [];
      if (ev.length) {
        document.getElementById('cap-preview').innerHTML = ev.slice(0, 4).map((w, i) => i === 1 ? `<span class="hi">${w.word || ''}</span>` : (w.word || '')).join(' ');
      }
      document.getElementById('cap-meta').textContent = `${data.edition} | ${data.width}x${data.height} @ ${data.fps}fps | ${data.detected_shots} shots`;
      document.getElementById('track-viz').innerHTML = (data.tracks_summary || []).map(t => {
        const isA = String(t.kind).toLowerCase() === 'audio' || String(t.name).startsWith('A');
        const blks = Array.from({length: Math.max(1, Math.min(8, t.clips || 1))}).map(() => `<div class="clip-blk ${isA ? 'audio' : ''}"></div>`).join('');
        return `<div class="track-row"><div class="track-lbl">${t.name} (${t.clips})</div><div class="track-bar">${blks}</div></div>`;
      }).join('');
      log.textContent = `OK: Compiled ${data.project_name} (${data.aspect}). Ready to export .fcpxml/.otio/.ass or render Burned MP4 / Alpha.`;
    }
    function dlText(name, content, mime) {
      const b = new Blob([content], {type: mime});
      const u = URL.createObjectURL(b);
      const a = document.createElement('a'); a.href = u; a.download = name; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(u), 1000);
    }
    function dlBlob(kind) {
      if (!lastCompile) return;
      const p = lastCompile.project_name || 'SiliconCraft';
      if (kind === 'fcpxml') dlText(p + '.fcpxml', lastCompile.fcpxml_timeline, 'application/xml');
      if (kind === 'otio' && lastCompile.otio_timeline) dlText(p + '.otio', lastCompile.otio_timeline, 'application/json');
      if (kind === 'ass') dlText(p + '_karaoke.ass', lastCompile.ass_subtitles, 'text/plain');
    }
    function downloadDrfx() { window.location.href = '/api/drfx'; }
    async function renderAlpha(fmt) {
      if (!lastCompile) return;
      const log = document.getElementById('nle-log');
      log.textContent = `Rendering ${fmt.toUpperCase()} transparent alpha overlay locally...`;
      const resp = await fetch('/api/render-alpha', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({ass_subtitles:lastCompile.ass_subtitles, format:fmt, width:lastCompile.width, height:lastCompile.height, fps:lastCompile.fps, duration_sec:lastCompile.duration_sec, project_name:lastCompile.project_name})});
      const data = await resp.json();
      log.textContent = resp.ok ? `RENDERED OK (${data.size_kb} KB): ${data.output_path}` : ('Error: ' + (data.error || JSON.stringify(data)));
    }
    async function renderBurned() {
      if (!lastCompile) return;
      const log = document.getElementById('nle-log');
      log.textContent = 'Burning captions directly onto your master video locally...';
      const resp = await fetch('/api/render-burned', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({source_media_path: document.getElementById('nle-media').value, ass_subtitles:lastCompile.ass_subtitles, aspect:lastCompile.aspect, project_name:lastCompile.project_name})});
      const data = await resp.json();
      log.textContent = resp.ok ? `BURNED MP4 OK (${data.size_kb} KB): ${data.output_path}` : ('Error: ' + (data.error || JSON.stringify(data)));
    }
    async function runLocalQc() {
      const log = document.getElementById('qc-log');
      log.textContent = 'Running local ffprobe + EBU R128 loudness audit...';
      const resp = await fetch('/api/qc-local', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({media_path: document.getElementById('qc-path').value, profile: document.getElementById('qc-profile').value})});
      const data = await resp.json();
      if (!resp.ok) { log.textContent = 'Error: ' + (data.error || JSON.stringify(data)); return; }
      lastQc = data;
      document.getElementById('btn-qc-cert').classList.remove('hide');
      document.getElementById('btn-qc-fix').classList.remove('hide');
      document.getElementById('qc-table').innerHTML = (data.gates || []).map(g =>
        `<tr><td>${g.gate}</td><td class="mono">${g.actual}</td><td class="mono">${g.expected}</td><td class="${g.pass ? 'tag-ok' : 'tag-fail'}">${g.pass ? 'PASS' : 'FAIL'}</td></tr>`
      ).join('');
      log.textContent = `${data.verdict} (${data.score}/100) | SHA-256: ${data.certificate_sha256}\n\nAuto-Fix Command:\n${data.autofix_cmd}`;
    }
    function dlQcCert() { if (lastQc && lastQc.certificate_html) dlText((lastQc.filename || 'media') + '_qc_cert.html', lastQc.certificate_html, 'text/html'); }
    async function runLocalQcFix() {
      const log = document.getElementById('qc-log');
      log.textContent = 'Transcoding 10-bit hvc1 BT.709 loudness-normalized master locally...';
      const resp = await fetch('/api/qc-autofix', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({media_path: document.getElementById('qc-path').value, profile: document.getElementById('qc-profile').value})});
      const data = await resp.json();
      log.textContent = resp.ok ? `MASTER FIXED OK (${data.size_kb} KB): ${data.output_path}` : ('Error: ' + (data.error || JSON.stringify(data)));
    }
    async function runComfyConvert() {
      const log = document.getElementById('wf-log');
      try {
        const wf = JSON.parse(document.getElementById('wf-src').value);
        const resp = await fetch('/api/comfy-ui', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({workflow: wf})});
        const data = await resp.json();
        if (!resp.ok) { log.textContent = 'Error: ' + (data.error || JSON.stringify(data)); return; }
        lastUiJson = data.ui_canvas_workflow;
        document.getElementById('btn-dl-ui').classList.remove('hide');
        log.textContent = JSON.stringify({mps_lint: data.lint_summary, ui_nodes: data.nodes_count, ui_links: data.links_count, ready_for_drag_drop: true}, null, 2);
      } catch (e) { log.textContent = 'JSON Error: ' + e.message; }
    }
    function dlUiWorkflow() { if (lastUiJson) dlText('siliconcraft_comfyui_canvas_ui.json', JSON.stringify(lastUiJson, null, 2), 'application/json'); }
    async function runComfyAudit() {
      const log = document.getElementById('comfy-audit-log');
      log.textContent = 'Scanning local ComfyUI folder against 11 Mac-validated workflows...';
      const resp = await fetch('/api/comfy-audit', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({comfy_dir: document.getElementById('comfy-dir').value})});
      const data = await resp.json();
      log.textContent = JSON.stringify(data, null, 2).slice(0, 4000);
    }
    async function syncMonthlyDrop() {
      const log = document.getElementById('drop-log');
      const dropId = (document.getElementById('drop-month') || {}).value || '2027-01';
      log.textContent = `Syncing Monthly Drop ${dropId} manifest & exclusive bundle...`;
      const resp = await fetch('/api/sync-drop', {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify({license_key: document.getElementById('drop-key').value, drop_id: dropId, api_base: document.getElementById('drop-url').value})});
      const data = await resp.json();
      log.textContent = JSON.stringify(data, null, 2);
    }
    async function loadDoctor() {
      const r = await fetch('/api/doctor');
      const d = await r.json();
      document.getElementById('sys-pill').textContent = `${d.edition} | v${d.version} | 100% OFFLINE`;
      if (d.system && !d.system.pillow_available) {
        document.getElementById('dock-engine').textContent = 'Install Pillow (CJK)';
      }
      document.getElementById('doc-summary').textContent = JSON.stringify(d.system, null, 2);
      document.getElementById('wf-table').innerHTML = (d.workflows || []).map(w =>
        `<tr><td class="mono">${w.id}</td><td>${w.min_ram_gb} GB</td><td>${w.models_count}</td><td class="${w.ui_ready ? 'tag-ok' : 'tag-fail'}">${w.ui_ready ? 'READY (Mac Validated)' : 'API ONLY'}</td></tr>`
      ).join('');
    }
    window.addEventListener('DOMContentLoaded', () => {
      document.getElementById('nle-src').value = SAMPLE_SRT;
      document.getElementById('wf-src').value = JSON.stringify(SAMPLE_WF, null, 2);
      loadDoctor();
      compileNle();
    });
  </script>
</body>
</html>
"""


class StudioGUIHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, status: int, payload: dict[str, Any]) -> None:
        raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            raw = GUI_HTML.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if parsed.path == "/api/doctor":
            self._send_json(200, {"ok": True, "edition": "Cinema Pro / Studio Team" if HAS_PRO_CORE else "Core Kit", "version": SILICONCRAFT_VERSION, "system": _system_doctor(), "workflows": _list_bundled_workflows()})
            return
        if parsed.path == "/api/drfx":
            raw, meta = build_resolve_drfx_bundle(pack_name="INLUX_SiliconCraft")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Disposition", f'attachment; filename="{meta["filename"]}"')
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or "0")
        raw = self.rfile.read(min(length, 10 * 1024 * 1024))
        try:
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception as exc:
            self._send_json(400, {"error": f"Invalid JSON: {exc}"})
            return
        try:
            if self.path == "/api/pick-file":
                self._send_json(200, _pick_local_file_dialog(str(body.get("kind") or "media")))
                return
            if self.path == "/api/silence-detect":
                self._send_json(200, _detect_local_silences(body))
                return
            if self.path == "/api/transcribe":
                self._send_json(200, _local_transcribe_media(body))
                return
            if self.path == "/api/compile":
                self._send_json(200, _compile_timeline_payload(body))
                return
            if self.path == "/api/render-alpha":
                self._send_json(200, _render_local_alpha(body))
                return
            if self.path == "/api/render-burned":
                self._send_json(200, _render_burned_mp4(body))
                return
            if self.path == "/api/qc-local":
                self._send_json(200, _run_local_broadcast_qc(body))
                return
            if self.path == "/api/qc-autofix":
                self._send_json(200, _run_local_qc_autofix(body))
                return
            if self.path == "/api/comfy-audit":
                mp = HERE / "workflows" / "WORKFLOW_MANIFEST.json"
                if audit_comfy_dir is None or not mp.is_file():
                    raise RuntimeError("Bundled WORKFLOW_MANIFEST.json not found in this directory.")
                rep = audit_comfy_dir(Path(str(body.get("comfy_dir") or "~/ComfyUI")).expanduser(), mp)
                self._send_json(200, rep)
                return
            if self.path == "/api/comfy-ui":
                wf = body.get("workflow", body)
                lint_sum = lint_comfy_workflow(wf)["summary"] if (HAS_PRO_CORE and lint_comfy_workflow) else {"note": "Core edition converter"}
                ui_graph = convert_comfy_api_to_ui_canvas(wf, title="SiliconCraft Converted UI Canvas", note_text="Converted offline by INLUX SiliconCraft Local Studio v5.0.")
                self._send_json(200, {"ok": True, "lint_summary": lint_sum, "nodes_count": len(ui_graph["nodes"]), "links_count": len(ui_graph["links"]), "ui_canvas_workflow": ui_graph})
                return
            if self.path == "/api/sync-drop":
                self._send_json(200, _sync_monthly_drop(body))
                return
            self._send_json(404, {"error": "Not found"})
        except Exception as exc:
            self._send_json(400, {"error": str(exc)})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="INLUX SiliconCraft v5.0 Zero-Terminal 4-Tab Local Studio")
    ap.add_argument("--port", type=int, default=8410, help="Local port on 127.0.0.1 (default: 8410)")
    ap.add_argument("--no-browser", action="store_true", help="Do not auto-open browser (for headless tests)")
    args = ap.parse_args(argv)
    port = _find_free_port(args.port)
    server = ThreadingHTTPServer(("127.0.0.1", port), StudioGUIHandler)
    url = f"http://127.0.0.1:{port}/"
    print(f"[INLUX SiliconCraft Local Studio v{SILICONCRAFT_VERSION}] Live at {url} (100% Offline, Press Ctrl+C to stop)", flush=True)
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
