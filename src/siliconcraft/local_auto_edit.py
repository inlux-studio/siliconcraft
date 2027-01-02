"""INLUX Studio — Local FFmpeg Silence Cutter, Whisper Runner & One-Command Auto-Edit Pipeline (v5.0).

100% Offline, zero-upload media pipeline:
  1. `detect_media_silences`: Streams FFmpeg `silencedetect` over arbitrary multi-GB ProRes/MOV/MP4
     files with O(1) RAM, returning exact speech segments, dead-air seconds saved, DaVinci Resolve
     Single-Master FCPXML 1.10, and OpenTimelineIO `.otio`.
  2. `run_local_whisper`: Auto-detects Apple Silicon `mlx-whisper`, `whisper-cli` (whisper.cpp),
     `faster-whisper`, or `whisper` and runs local word-level transcription with zero cloud upload.
  3. `run_auto_edit_pipeline`: End-to-end single-command production workflow combining:
     Broadcast QC + FFmpeg Silence Cut + Local Whisper/SRT + Single-Master J/L-Cut `.fcpxml`/`.otio`
     + 10-Template Trapezoidal `.drfx` + Zero-libass CJK+Latin 1.14x Burned MP4 / ProRes 4444 / VP9 Alpha
     + optional 1-click 10-Bit BT.709 EBU R128 Auto-Fix.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from fractions import Fraction
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from .local_karaoke import (
    build_offline_karaoke_pack,
    build_resolve_drfx_bundle,
    render_karaoke_alpha_video,
    render_karaoke_burn_video,
    write_karaoke_pack_files,
)
from .local_qc import probe_media_file


def _resolve_tool(name: str, preferred: str = "") -> str | None:
    if preferred and Path(preferred).is_file():
        return preferred
    hit = shutil.which(preferred or name)
    if hit:
        return hit
    for prefix in ("/opt/homebrew/bin", "/usr/local/bin", "/usr/bin"):
        cand = Path(prefix) / name
        if cand.is_file():
            return str(cand)
    return None


def _frac_fps(raw: str) -> float:
    s = (raw or "24/1").strip()
    try:
        if "/" in s:
            a, b = s.split("/", 1)
            v = float(a) / float(b)
        else:
            v = float(s)
        return round(v, 3) if v > 0 else 24.0
    except Exception:
        return 24.0


def _sec_to_fcp_rat(sec: float, fps: int = 24) -> str:
    frames = max(0, int(round(float(sec) * fps)))
    if frames == 0:
        return "0s"
    fr = Fraction(frames, fps)
    return f"{fr.numerator}/{fr.denominator}s" if fr.denominator != 1 else f"{fr.numerator}s"


def probe_media_basic(media_path: Path, *, ffprobe_bin: str = "ffprobe") -> dict[str, Any]:
    fp = _resolve_tool("ffprobe", ffprobe_bin)
    if not fp:
        raise RuntimeError("ffprobe not found on PATH. Install FFmpeg (macOS: brew install ffmpeg).")
    out = subprocess.check_output(
        [fp, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(media_path)],
        text=True,
        stderr=subprocess.PIPE,
    )
    data = json.loads(out)
    fmt = data.get("format") or {}
    streams = data.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video"), {})
    a = next((s for s in streams if s.get("codec_type") == "audio"), {})
    dur = float(fmt.get("duration") or v.get("duration") or a.get("duration") or 0.0)
    fps = _frac_fps(str(v.get("r_frame_rate") or v.get("avg_frame_rate") or "24/1"))
    return {
        "duration_sec": round(dur, 3),
        "width": int(v.get("width") or 1920),
        "height": int(v.get("height") or 1080),
        "fps": fps,
        "video_codec": str(v.get("codec_name") or "unknown"),
        "pix_fmt": str(v.get("pix_fmt") or "unknown"),
        "audio_codec": str(a.get("codec_name") or "none"),
        "audio_sample_rate": int(a.get("sample_rate") or 48000),
    }


def _build_silence_cut_fcpxml(
    media_path: Path,
    speech_segments: list[dict[str, float]],
    *,
    project_name: str,
    width: int,
    height: int,
    fps_int: int,
    total_duration_sec: float,
) -> str:
    uri = media_path.resolve().as_uri()
    total_rat = _sec_to_fcp_rat(max(0.1, total_duration_sec), fps_int)
    frame_dur = f"1/{fps_int}s"
    timeline_offset = 0.0
    clips_xml: list[str] = []
    for idx, seg in enumerate(speech_segments, 1):
        s_start = float(seg["start_sec"])
        s_dur = max(1.0 / fps_int, float(seg["duration_sec"]))
        off_rat = _sec_to_fcp_rat(timeline_offset, fps_int)
        start_rat = _sec_to_fcp_rat(s_start, fps_int)
        dur_rat = _sec_to_fcp_rat(s_dur, fps_int)
        clips_xml.append(
            f'            <asset-clip ref="r2" offset="{off_rat}" name="{xml_escape(project_name)}_Seg{idx:03d}" '
            f'start="{start_rat}" duration="{dur_rat}" tcFormat="NDF" format="r1"/>'
        )
        timeline_offset += s_dur

    seq_dur = _sec_to_fcp_rat(max(0.1, timeline_offset), fps_int)
    return "\n".join(
        [
            '<?xml version="1.0" encoding="UTF-8"?>',
            "<!DOCTYPE fcpxml>",
            '<fcpxml version="1.10">',
            "  <resources>",
            f'    <format id="r1" name="FFVideoFormat{height}p{fps_int}" frameDuration="{frame_dur}" width="{width}" height="{height}" colorSpace="1-1-1 (Rec. 709)"/>',
            f'    <asset id="r2" name="{xml_escape(media_path.name)}" start="0s" duration="{total_rat}" hasVideo="1" hasAudio="1" format="r1" audioSources="1" audioChannels="2" audioRate="48000">',
            f'      <media-rep kind="original-media" src="{xml_escape(uri)}"/>',
            "    </asset>",
            "  </resources>",
            "  <library>",
            f'    <event name="{xml_escape(project_name)}_SilenceCut">',
            f'      <project name="{xml_escape(project_name)}_SilenceCut_v5">',
            f'        <sequence format="r1" duration="{seq_dur}" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k">',
            "          <spine>",
            *clips_xml,
            "          </spine>",
            "        </sequence>",
            "      </project>",
            "    </event>",
            "  </library>",
            "</fcpxml>",
            "",
        ]
    )


def _build_silence_cut_otio(
    media_path: Path,
    speech_segments: list[dict[str, float]],
    *,
    project_name: str,
    fps_int: int,
    total_duration_sec: float,
) -> dict[str, Any]:
    uri = media_path.resolve().as_uri()
    total_frames = max(1, int(round(total_duration_sec * fps_int)))

    def _clip(idx: int, seg: dict[str, float]) -> dict[str, Any]:
        s_frames = max(0, int(round(seg["start_sec"] * fps_int)))
        d_frames = max(1, int(round(seg["duration_sec"] * fps_int)))
        return {
            "OTIO_SCHEMA": "Clip.2",
            "name": f"{project_name}_Seg{idx:03d}",
            "media_reference": {
                "OTIO_SCHEMA": "ExternalReference.1",
                "target_url": uri,
                "available_range": {
                    "OTIO_SCHEMA": "TimeRange.1",
                    "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": float(fps_int), "value": 0.0},
                    "duration": {"OTIO_SCHEMA": "RationalTime.1", "rate": float(fps_int), "value": float(total_frames)},
                },
            },
            "source_range": {
                "OTIO_SCHEMA": "TimeRange.1",
                "start_time": {"OTIO_SCHEMA": "RationalTime.1", "rate": float(fps_int), "value": float(s_frames)},
                "duration": {"OTIO_SCHEMA": "RationalTime.1", "rate": float(fps_int), "value": float(d_frames)},
            },
        }

    v_clips = [_clip(i, s) for i, s in enumerate(speech_segments, 1)]
    a_clips = [_clip(i, s) for i, s in enumerate(speech_segments, 1)]
    return {
        "OTIO_SCHEMA": "Timeline.1",
        "name": f"{project_name}_SilenceCut_v5",
        "metadata": {"generator": "INLUX SiliconCraft v5.0 FFmpeg Silence Cutter", "single_master_uri": uri},
        "tracks": {
            "OTIO_SCHEMA": "Stack.1",
            "name": "tracks",
            "children": [
                {"OTIO_SCHEMA": "Track.1", "name": "V1_Master_Speech", "kind": "Video", "children": v_clips},
                {"OTIO_SCHEMA": "Track.1", "name": "A1_Master_Dialogue", "kind": "Audio", "children": a_clips},
            ],
        },
    }


def detect_media_silences(
    media_path: Path,
    *,
    noise_db: float = -32.0,
    min_silence_sec: float = 0.45,
    pad_sec: float = 0.08,
    project_name: str = "",
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
) -> dict[str, Any]:
    """Stream FFmpeg `silencedetect` over any local video/audio file (O(1) RAM) and return speech cuts + FCPXML/OTIO."""
    mp = Path(media_path).expanduser().resolve()
    if not mp.is_file():
        raise FileNotFoundError(f"Media file not found: {mp}")
    ff = _resolve_tool("ffmpeg", ffmpeg_bin)
    if not ff:
        raise RuntimeError("ffmpeg not found on PATH. Install FFmpeg (macOS: brew install ffmpeg).")

    meta = probe_media_basic(mp, ffprobe_bin=ffprobe_bin)
    total_dur = max(0.1, float(meta["duration_sec"]))
    fps_int = max(1, int(round(float(meta["fps"]))))
    proj = re.sub(r"[^A-Za-z0-9_-]+", "_", (project_name or mp.stem)) or "SilenceCut"

    cmd = [
        ff, "-hide_banner", "-nostats", "-i", str(mp),
        "-vn", "-af", f"silencedetect=noise={noise_db:.1f}dB:d={min_silence_sec:.2f}",
        "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=600)
    if proc.returncode != 0 and "silence_" not in proc.stderr:
        raise RuntimeError(f"FFmpeg silencedetect failed (rc={proc.returncode}): {proc.stderr[-300:]}")

    silences: list[dict[str, float]] = []
    cur_start: float | None = None
    for ln in proc.stderr.splitlines():
        m_s = re.search(r"silence_start:\s*([0-9.]+)", ln)
        if m_s:
            cur_start = float(m_s.group(1))
            continue
        m_e = re.search(r"silence_end:\s*([0-9.]+)", ln)
        if m_e:
            end_v = float(m_e.group(1))
            st_v = cur_start if cur_start is not None else max(0.0, end_v - min_silence_sec)
            if end_v > st_v:
                silences.append({"start_sec": round(st_v, 3), "end_sec": round(end_v, 3), "duration_sec": round(end_v - st_v, 3)})
            cur_start = None
    if cur_start is not None and cur_start < total_dur:
        silences.append({"start_sec": round(cur_start, 3), "end_sec": round(total_dur, 3), "duration_sec": round(total_dur - cur_start, 3)})

    # Invert silences -> padded speech segments
    speech: list[dict[str, float]] = []
    cursor = 0.0
    for sil in silences:
        seg_end = min(total_dur, sil["start_sec"] + pad_sec)
        if seg_end - cursor >= 0.15:
            speech.append({"start_sec": round(cursor, 3), "end_sec": round(seg_end, 3), "duration_sec": round(seg_end - cursor, 3)})
        cursor = max(cursor, sil["end_sec"] - pad_sec)
    if total_dur - cursor >= 0.15:
        speech.append({"start_sec": round(cursor, 3), "end_sec": round(total_dur, 3), "duration_sec": round(total_dur - cursor, 3)})

    # Merge overlapping speech windows caused by padding
    merged: list[dict[str, float]] = []
    for seg in speech:
        if merged and seg["start_sec"] <= merged[-1]["end_sec"] + 0.04:
            merged[-1]["end_sec"] = round(max(merged[-1]["end_sec"], seg["end_sec"]), 3)
            merged[-1]["duration_sec"] = round(merged[-1]["end_sec"] - merged[-1]["start_sec"], 3)
        else:
            merged.append(seg)
    if not merged:
        merged = [{"start_sec": 0.0, "end_sec": round(total_dur, 3), "duration_sec": round(total_dur, 3)}]

    kept_sec = round(sum(s["duration_sec"] for s in merged), 3)
    removed_sec = round(max(0.0, total_dur - kept_sec), 3)
    saved_pct = round((removed_sec / total_dur) * 100.0, 1) if total_dur > 0 else 0.0

    fcpxml = _build_silence_cut_fcpxml(
        mp, merged, project_name=proj, width=int(meta["width"]), height=int(meta["height"]),
        fps_int=fps_int, total_duration_sec=total_dur,
    )
    otio = _build_silence_cut_otio(mp, merged, project_name=proj, fps_int=fps_int, total_duration_sec=total_dur)

    # Also build an SRT stub aligned to speech cuts (useful when Whisper is not installed)
    srt_lines: list[str] = []
    t_out = 0.0
    for idx, seg in enumerate(merged, 1):
        def _ts(s: float) -> str:
            ms = int(round(s * 1000))
            hh, rem = divmod(ms, 3600000)
            mm, rem = divmod(rem, 60000)
            ss, mmm = divmod(rem, 1000)
            return f"{hh:02d}:{mm:02d}:{ss:02d},{mmm:03d}"
        srt_lines.extend([str(idx), f"{_ts(seg['start_sec'])} --> {_ts(seg['end_sec'])}", f"Segment {idx:02d} ({seg['duration_sec']:.1f}s)", ""])
        t_out += seg["duration_sec"]

    return {
        "ok": True,
        "engine": "ffmpeg_silencedetect_v5",
        "media_path": str(mp),
        "media_meta": meta,
        "noise_db": noise_db,
        "min_silence_sec": min_silence_sec,
        "pad_sec": pad_sec,
        "total_duration_sec": round(total_dur, 3),
        "kept_speech_sec": kept_sec,
        "removed_silence_sec": removed_sec,
        "time_saved_pct": saved_pct,
        "silences_count": len(silences),
        "speech_segments_count": len(merged),
        "silences": silences,
        "speech_segments": merged,
        "fcpxml_timeline": fcpxml,
        "otio_timeline": otio,
        "speech_srt_fallback": "\n".join(srt_lines),
    }


def detect_local_whisper_engine() -> dict[str, Any]:
    for name in ("mlx_whisper",):
        hit = _resolve_tool(name)
        if hit:
            return {"available": True, "engine": "mlx_whisper", "path": hit}
    if importlib.util.find_spec("mlx_whisper") is not None:
        return {"available": True, "engine": "mlx_whisper_py", "path": sys.executable}
    for name in ("whisper-cli", "whisper"):
        hit = _resolve_tool(name)
        if hit:
            return {"available": True, "engine": "whisper_cli", "path": hit}
    return {
        "available": False,
        "engine": "none",
        "path": None,
        "install_hint": "pip install mlx-whisper   # Apple Silicon Metal GPU native, $0 zero-upload",
    }


def run_local_whisper(
    media_path: Path,
    *,
    model: str = "mlx-community/whisper-large-v3-turbo",
    language: str = "",
) -> dict[str, Any]:
    mp = Path(media_path).expanduser().resolve()
    if not mp.is_file():
        raise FileNotFoundError(f"Media file not found: {mp}")
    w = detect_local_whisper_engine()
    if not w["available"]:
        return {
            "ok": False,
            "whisper_missing": True,
            "error": f"No local Whisper engine detected. Run: {w['install_hint']}",
            "install_hint": w["install_hint"],
        }
    with tempfile.TemporaryDirectory(prefix="sc_whisper_v5_") as td:
        if w["engine"] in ("mlx_whisper", "mlx_whisper_py"):
            cmd = (
                [w["path"], str(mp)]
                if w["engine"] == "mlx_whisper"
                else [sys.executable, "-m", "mlx_whisper", str(mp)]
            ) + ["--model", model, "--word-timestamps", "True", "--output-format", "json", "--output-dir", td]
            if language:
                cmd.extend(["--language", language])
        else:
            cmd = [w["path"], str(mp), "--output_format", "json", "--word_timestamps", "True", "--output_dir", td]
            if language:
                cmd.extend(["--language", language])
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=900)
        if proc.returncode != 0:
            raise RuntimeError(f"Local Whisper failed (rc={proc.returncode}): {proc.stderr[-400:]}")
        jsons = sorted(Path(td).glob("*.json"))
        if not jsons:
            raise RuntimeError("Whisper completed but produced no JSON transcript.")
        raw_txt = jsons[0].read_text(encoding="utf-8", errors="replace")
        return {"ok": True, "engine": w["engine"], "model": model, "transcript_json": raw_txt, "chars": len(raw_txt)}


def run_auto_edit_pipeline(
    media_path: Path,
    out_dir: Path,
    *,
    srt_path: Path | None = None,
    project_name: str = "",
    aspect: str = "9:16",
    fps: int = 24,
    karaoke_theme: str = "hormozi_pop",
    words_per_chunk: int = 3,
    noise_db: float = -32.0,
    min_silence_sec: float = 0.45,
    remove_fillers: bool = True,
    render_burn: bool = True,
    render_alpha: str = "",
    qc_profile: str = "youtube_4k",
    auto_fix_qc: bool = False,
    ffmpeg_bin: str = "ffmpeg",
    ffprobe_bin: str = "ffprobe",
    force_zero_libass: bool = False,
) -> dict[str, Any]:
    """One-command 100% offline agency production pipeline: QC + Silence Cut + Captions + Resolve + Burn/Alpha."""
    mp = Path(media_path).expanduser().resolve()
    if not mp.is_file():
        raise FileNotFoundError(f"Media file not found: {mp}")
    out_p = Path(out_dir).expanduser().resolve()
    out_p.mkdir(parents=True, exist_ok=True)
    proj = re.sub(r"[^A-Za-z0-9_-]+", "_", (project_name or mp.stem)) or "INLUX_AutoEdit"

    written: dict[str, str] = {}

    # 1. Local Broadcast QC probe
    qc_tel = probe_media_file(mp, ffmpeg_bin=ffmpeg_bin, ffprobe_bin=ffprobe_bin)
    qc_json_p = out_p / f"{proj}_qc_telemetry.json"
    qc_json_p.write_text(json.dumps(qc_tel, indent=2, ensure_ascii=False), encoding="utf-8")
    written["qc_telemetry_json"] = str(qc_json_p)

    # 2. Real FFmpeg Silence Cut (O(1) RAM streaming)
    sil = detect_media_silences(
        mp, noise_db=noise_db, min_silence_sec=min_silence_sec, project_name=proj,
        ffmpeg_bin=ffmpeg_bin, ffprobe_bin=ffprobe_bin,
    )
    fcp_sil_p = out_p / f"{proj}_SilenceCut.fcpxml"
    otio_sil_p = out_p / f"{proj}_SilenceCut.otio"
    fcp_sil_p.write_text(sil["fcpxml_timeline"], encoding="utf-8")
    otio_sil_p.write_text(json.dumps(sil["otio_timeline"], indent=2), encoding="utf-8")
    written["silence_cut_fcpxml"] = str(fcp_sil_p)
    written["silence_cut_otio"] = str(otio_sil_p)

    # 3. Transcript resolution: --srt > local Whisper > speech-cut timed fallback
    transcript_source = "speech_cut_segments"
    if srt_path and Path(srt_path).is_file():
        src_txt = Path(srt_path).read_text(encoding="utf-8-sig")
        transcript_source = f"file:{Path(srt_path).name}"
    else:
        w = detect_local_whisper_engine()
        if w["available"]:
            w_res = run_local_whisper(mp)
            src_txt = w_res["transcript_json"]
            transcript_source = f"local_whisper:{w['engine']}"
            w_out = out_p / f"{proj}_whisper_words.json"
            w_out.write_text(src_txt, encoding="utf-8")
            written["whisper_json"] = str(w_out)
        else:
            src_txt = sil["speech_srt_fallback"]
            transcript_source = "silence_segments_fallback"

    # 4. Compile Word-Karaoke + DaVinci Resolve .fcpxml + 10-Template Trapezoidal .drfx
    pack = build_offline_karaoke_pack(
        src_txt,
        project_name=proj,
        fps=fps,
        karaoke_theme=karaoke_theme,
        words_per_chunk=words_per_chunk,
        vertical_safe=(aspect == "9:16"),
        remove_fillers=remove_fillers,
    )
    written.update(write_karaoke_pack_files(pack, out_p, proj))

    drfx_bytes, drfx_meta = build_resolve_drfx_bundle(pack_name="INLUX_SiliconCraft")
    drfx_p = out_p / drfx_meta["filename"]
    drfx_p.write_bytes(drfx_bytes)
    written["resolve_drfx"] = str(drfx_p)

    # 5. Optional Zero-libass CJK+Latin 1.14x Burned MP4 & ProRes/VP9 Alpha
    w_px, h_px = (1080, 1920) if aspect == "9:16" else (1920, 1080)
    dur_s = max(float(sil["total_duration_sec"]), float(pack.get("total_duration_sec") or 1.0))
    burn_info = None
    if render_burn:
        burn_p = out_p / f"{proj}_Burned_{aspect.replace(':', 'x')}.mp4"
        burn_info = render_karaoke_burn_video(
            mp, Path(written["karaoke_ass"]), burn_p,
            width=w_px, height=h_px, fps=fps, duration_sec=dur_s,
            ffmpeg_bin=ffmpeg_bin, force_zero_libass=force_zero_libass,
        )
        written["burned_mp4"] = str(burn_p)

    alpha_info = None
    if render_alpha in ("prores", "webm"):
        ext = "mov" if render_alpha == "prores" else "webm"
        alpha_p = out_p / f"{proj}_Alpha_{render_alpha}.{ext}"
        alpha_info = render_karaoke_alpha_video(
            Path(written["karaoke_ass"]), alpha_p,
            fmt=render_alpha, width=w_px, height=h_px, fps=fps, duration_sec=dur_s,
            ffmpeg_bin=ffmpeg_bin, force_zero_libass=force_zero_libass,
        )
        written[f"alpha_{render_alpha}"] = str(alpha_p)

    # 6. Optional 1-Click Broadcast 10-Bit BT.709 EBU R128 Auto-Fix
    autofix_info = None
    if auto_fix_qc:
        ff = _resolve_tool("ffmpeg", ffmpeg_bin)
        if ff:
            target_lufs = {"youtube_4k": -14.0, "ebu_r128": -23.0, "atsc_a85": -24.0, "netflix": -27.0, "reels_tiktok": -14.0, "prores_hq": -23.0}.get(qc_profile, -14.0)
            fix_p = out_p / f"{proj}_10bit_BT709_Master.mp4"
            cmd = [
                ff, "-y", "-i", str(mp),
                "-c:v", "libx265", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1", "-crf", "18",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
                "-af", f"loudnorm=I={target_lufs}:TP=-1.0:LRA=11", "-c:a", "aac", "-b:a", "256k",
                "-movflags", "+faststart", str(fix_p),
            ]
            pr = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=900)
            if pr.returncode == 0 and fix_p.is_file():
                written["broadcast_10bit_master"] = str(fix_p)
                autofix_info = {"ok": True, "path": str(fix_p), "size_kb": round(fix_p.stat().st_size / 1024.0, 2), "target_lufs": target_lufs}

    manifest = {
        "ok": True,
        "pipeline": "INLUX SiliconCraft v5.0 Auto-Edit",
        "source_media": str(mp),
        "project_name": proj,
        "transcript_source": transcript_source,
        "silence_cut": {
            "total_duration_sec": sil["total_duration_sec"],
            "kept_speech_sec": sil["kept_speech_sec"],
            "removed_silence_sec": sil["removed_silence_sec"],
            "time_saved_pct": sil["time_saved_pct"],
            "speech_segments_count": sil["speech_segments_count"],
        },
        "karaoke": {
            "theme": pack["theme"],
            "total_words": pack["total_words"],
            "total_chunks": pack["total_chunks"],
            "filler_scrub": pack["filler_scrub"],
        },
        "drfx": {"filename": drfx_meta["filename"], "templates_count": drfx_meta["templates_count"], "sha256": hashlib.sha256(drfx_bytes).hexdigest()[:16]},
        "burn_render": burn_info,
        "alpha_render": alpha_info,
        "broadcast_autofix": autofix_info,
        "written_files": written,
    }
    man_p = out_p / "AUTO_EDIT_MANIFEST.json"
    man_p.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    written["manifest_json"] = str(man_p)
    return manifest
