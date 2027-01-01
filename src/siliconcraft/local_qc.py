"""SiliconCraft Local Media QC — Runs local ffprobe + ebur128 + blackdetect (Zero Video Upload).

Pure Python stdlib. Returns deterministic JSON telemetry ready for local audit or remote certification.
Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any


def _parse_ratio(raw: str) -> float:
    if not raw or raw in ("0/0", "N/A"):
        return 0.0
    if "/" in raw:
        num, den = raw.split("/", 1)
        try:
            d = float(den)
            return round(float(num) / d, 4) if d else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(raw), 4)
    except ValueError:
        return 0.0


def _resolve_bin(name: str, override: str = "") -> str:
    if override and Path(override).is_file():
        return override
    found = shutil.which(name)
    if found:
        return found
    hb = Path("/opt/homebrew/bin") / name
    if hb.is_file():
        return str(hb)
    return name


def probe_media_file(
    media_path: Path,
    *,
    ffmpeg_bin: str = "",
    ffprobe_bin: str = "",
    run_loudness: bool = True,
    run_blackdetect: bool = True,
) -> dict[str, Any]:
    """Probe local video/audio stream specs, EBU R128 loudness, and black-frame flickers."""
    if not media_path.is_file():
        raise FileNotFoundError(f"Media file not found: {media_path}")

    ffp = _resolve_bin("ffprobe", ffprobe_bin)
    ffm = _resolve_bin("ffmpeg", ffmpeg_bin)

    p = subprocess.run(
        [ffp, "-v", "error", "-show_format", "-show_streams", "-of", "json", str(media_path)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=True,
    )
    info = json.loads(p.stdout)
    streams = info.get("streams") or []
    v_stream = next((s for s in streams if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = info.get("format") or {}

    pix_fmt = str(v_stream.get("pix_fmt") or "")
    bit_depth = 10 if any(t in pix_fmt.lower() for t in ("10le", "10be", "p010")) else (12 if "12" in pix_fmt.lower() else 8)
    r_fps = _parse_ratio(str(v_stream.get("r_frame_rate") or "0/1"))
    avg_fps = _parse_ratio(str(v_stream.get("avg_frame_rate") or "0/1"))

    integrated_lufs: float | None = None
    true_peak_dbtp: float | None = None
    if a_stream is not None and run_loudness:
        ln = subprocess.run(
            [ffm, "-nostdin", "-hide_banner", "-i", str(media_path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )
        m_i = re.findall(r"^\s*I:\s*([\-0-9.]+)\s*LUFS", ln.stderr, flags=re.MULTILINE)
        m_tp = re.findall(r"^\s*Peak:\s*([\-0-9.]+)\s*dBFS", ln.stderr, flags=re.MULTILINE)
        if m_i:
            integrated_lufs = float(m_i[-1])
        if m_tp:
            true_peak_dbtp = float(m_tp[-1])

    black_spans: list[list[float]] = []
    if run_blackdetect:
        bd = subprocess.run(
            [ffm, "-nostdin", "-hide_banner", "-i", str(media_path), "-vf", "blackdetect=d=0.04:pix_th=0.05", "-f", "null", "-"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=False,
        )
        for line in bd.stderr.splitlines():
            m = re.search(r"black_start:([0-9.]+)\s+black_end:([0-9.]+)", line)
            if m:
                black_spans.append([float(m.group(1)), float(m.group(2))])

    return {
        "filename": media_path.name,
        "bytes": media_path.stat().st_size,
        "duration_sec": round(float(fmt.get("duration") or 0.0), 4),
        "bit_rate": int(fmt.get("bit_rate") or 0),
        "width": int(v_stream.get("width") or 0),
        "height": int(v_stream.get("height") or 0),
        "codec_name": str(v_stream.get("codec_name") or ""),
        "codec_tag_string": str(v_stream.get("codec_tag_string") or ""),
        "pix_fmt": pix_fmt,
        "bit_depth": bit_depth,
        "color_space": str(v_stream.get("color_space") or ""),
        "color_primaries": str(v_stream.get("color_primaries") or ""),
        "color_transfer": str(v_stream.get("color_transfer") or ""),
        "r_frame_rate_float": r_fps,
        "avg_frame_rate_float": avg_fps,
        "fps": avg_fps or r_fps,
        "has_audio": a_stream is not None,
        "audio_codec": str(a_stream.get("codec_name") or "") if a_stream else "",
        "audio_sample_rate": int(a_stream.get("sample_rate") or 0) if a_stream else 0,
        "integrated_lufs": integrated_lufs,
        "true_peak_dbtp": true_peak_dbtp,
        "black_flicker_count": len(black_spans),
        "black_flicker_spans": black_spans,
    }
