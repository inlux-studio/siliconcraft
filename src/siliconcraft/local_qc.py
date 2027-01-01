"""SiliconCraft Local Media QC — Zero-Upload ffprobe + Pure-Python ISO-BMFF MP4/MOV Container Box Probe.

Pure Python 3.10+ stdlib. Works EVEN WITHOUT ffprobe/ffmpeg installed by streaming top-level ISO-BMFF
atoms via O(1) seek() over multi-gigabyte `mdat` payloads and inspecting `ftyp` + `moov`
(`hvc1`/`hev1`, `hvcC` 10-bit vs 8-bit, `avcC` High10, `av1C`, ProRes `apch/ap4h`, `colr` BT.709/BT.2020,
`stts` VFR vs CFR frame-rate drift, 48 kHz audio track, and `+faststart` moov-before-mdat).

Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import struct
import subprocess
from pathlib import Path
from typing import Any, Callable

_ISOBMFF_EXTS = {".mp4", ".mov", ".m4v", ".m4a", ".3gp", ".3g2", ".f4v"}
_PRORES_TAGS = {"apch", "apcn", "apcs", "apco", "ap4h", "ap4x"}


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


def _resolve_bin(name: str, override: str = "") -> str | None:
    if override:
        if Path(override).is_file():
            return override
        found_ovr = shutil.which(override)
        if found_ovr:
            return found_ovr
    found = shutil.which(name)
    if found:
        return found
    hb = Path("/opt/homebrew/bin") / name
    if hb.is_file():
        return str(hb)
    return None


def _map_color_primaries(code: int) -> str:
    if code == 1:
        return "bt709"
    if code == 9:
        return "bt2020"
    if code in (5, 6):
        return "bt601"
    if code == 12:
        return "smpte432"
    return f"code_{code}" if code else ""


def _map_color_transfer(code: int) -> str:
    if code == 1:
        return "bt709"
    if code == 16:
        return "smpte2084"
    if code == 18:
        return "arib-std-b67"
    if code == 13:
        return "iec61966-2-1"
    return f"trc_{code}" if code else ""


def _map_color_matrix(code: int) -> str:
    if code == 1:
        return "bt709"
    if code == 9:
        return "bt2020nc"
    if code in (5, 6):
        return "smpte170m"
    return f"mat_{code}" if code else ""


def _iter_boxes(buf: bytes, start: int, end: int, callback: Callable[[str, int, int], None]) -> None:
    pos = start
    while pos + 8 <= end:
        sz = struct.unpack_from(">I", buf, pos)[0]
        btype = buf[pos + 4 : pos + 8].decode("latin1")
        hdr = 8
        if sz == 1 and pos + 16 <= end:
            sz = struct.unpack_from(">Q", buf, pos + 8)[0]
            hdr = 16
        elif sz == 0:
            sz = end - pos
        if sz < hdr or pos + sz > end:
            break
        callback(btype, pos + hdr, pos + sz)
        pos += sz


def probe_mp4_mov_boxes(media_path: Path, *, max_moov_bytes: int = 64 * 1024 * 1024) -> dict[str, Any]:
    """Pure-Python O(1)-seek streaming ISO-BMFF MP4/MOV container box inspector (zero ffprobe required)."""
    if not media_path.is_file():
        raise FileNotFoundError(f"Media file not found: {media_path}")

    total_size = media_path.stat().st_size
    info: dict[str, Any] = {
        "filename": media_path.name,
        "bytes": total_size,
        "probe_engine": "isobmff_pure_python",
        "is_isobmff": False,
        "major_brand": "",
        "moov_before_mdat": None,
        "bytes_scanned": 0,
        "duration_sec": 0.0,
        "bit_rate": 0,
        "width": 0,
        "height": 0,
        "codec_name": "",
        "codec_tag_string": "",
        "pix_fmt": "yuv420p",
        "bit_depth": 8,
        "color_space": "",
        "color_primaries": "",
        "color_transfer": "",
        "r_frame_rate_float": 0.0,
        "avg_frame_rate_float": 0.0,
        "fps": 0.0,
        "is_vfr": False,
        "stts_entries": 0,
        "has_audio": False,
        "audio_codec": "",
        "audio_sample_rate": 0,
        "audio_channels": 0,
        "integrated_lufs": None,
        "true_peak_dbtp": None,
        "black_flicker_count": 0,
        "black_flicker_spans": [],
    }

    moov_bytes: bytes | None = None
    seen_mdat = False
    offset = 0
    guard = 0

    with media_path.open("rb") as fh:
        while offset + 8 <= total_size and guard < 128:
            guard += 1
            fh.seek(offset)
            hdr_buf = fh.read(16)
            info["bytes_scanned"] += len(hdr_buf)
            if len(hdr_buf) < 8:
                break
            sz = struct.unpack_from(">I", hdr_buf, 0)[0]
            btype = hdr_buf[4:8].decode("latin1")
            hdr = 8
            if sz == 1 and len(hdr_buf) >= 16:
                sz = struct.unpack_from(">Q", hdr_buf, 8)[0]
                hdr = 16
            elif sz == 0:
                sz = total_size - offset
            if sz < hdr:
                break

            if btype == "ftyp":
                info["is_isobmff"] = True
                fh.seek(offset + hdr)
                fb = fh.read(min(sz - hdr, 64))
                info["bytes_scanned"] += len(fb)
                if len(fb) >= 4:
                    info["major_brand"] = fb[0:4].decode("latin1").strip()
            elif btype == "mdat":
                seen_mdat = True
                info["is_isobmff"] = True
            elif btype == "moov":
                info["is_isobmff"] = True
                info["moov_before_mdat"] = not seen_mdat
                payload_len = min(total_size - (offset + hdr), sz - hdr)
                if 0 < payload_len <= max_moov_bytes:
                    fh.seek(offset + hdr)
                    moov_bytes = fh.read(payload_len)
                    info["bytes_scanned"] += len(moov_bytes)
                break
            offset += sz

    if not moov_bytes:
        return info

    def _on_moov_child(mtype: str, mstart: int, mend: int) -> None:
        if mtype == "mvhd" and mend - mstart >= 24:
            ver = moov_bytes[mstart]
            if ver == 0:
                ts, dur = struct.unpack_from(">II", moov_bytes, mstart + 12)
                if ts > 0:
                    info["duration_sec"] = round(dur / ts, 4)
            elif ver == 1 and mend - mstart >= 36:
                ts = struct.unpack_from(">I", moov_bytes, mstart + 20)[0]
                dur = struct.unpack_from(">Q", moov_bytes, mstart + 24)[0]
                if ts > 0:
                    info["duration_sec"] = round(dur / ts, 4)
        elif mtype == "trak":
            state: dict[str, Any] = {
                "tk_w": 0,
                "tk_h": 0,
                "md_ts": 0,
                "md_dur": 0,
                "hdlr": "",
                "stsd": None,
                "stts": None,
            }

            def _on_trak_child(ttype: str, tstart: int, tend: int) -> None:
                if ttype == "tkhd" and tend - tstart >= 84:
                    ver = moov_bytes[tstart]
                    off_wh = (tstart + 88) if ver == 1 else (tstart + 76)
                    if off_wh + 8 <= tend:
                        w_fp, h_fp = struct.unpack_from(">II", moov_bytes, off_wh)
                        state["tk_w"] = int(round(w_fp / 65536.0))
                        state["tk_h"] = int(round(h_fp / 65536.0))
                elif ttype == "mdia":
                    def _on_mdia_child(mdtype: str, mdstart: int, mdend: int) -> None:
                        if mdtype == "mdhd" and mdend - mdstart >= 24:
                            ver = moov_bytes[mdstart]
                            if ver == 0:
                                state["md_ts"], state["md_dur"] = struct.unpack_from(">II", moov_bytes, mdstart + 12)
                            elif ver == 1 and mdend - mdstart >= 36:
                                state["md_ts"] = struct.unpack_from(">I", moov_bytes, mdstart + 20)[0]
                                state["md_dur"] = struct.unpack_from(">Q", moov_bytes, mdstart + 24)[0]
                        elif mdtype == "hdlr" and mdend - mdstart >= 12:
                            state["hdlr"] = moov_bytes[mdstart + 8 : mdstart + 12].decode("latin1")
                        elif mdtype == "minf":
                            def _on_minf_child(mitype: str, mistart: int, miend: int) -> None:
                                if mitype == "stbl":
                                    def _on_stbl_child(sttype: str, ststart: int, stend: int) -> None:
                                        if sttype == "stsd":
                                            state["stsd"] = (ststart, stend)
                                        elif sttype == "stts":
                                            state["stts"] = (ststart, stend)
                                    _iter_boxes(moov_bytes, mistart, miend, _on_stbl_child)
                            _iter_boxes(moov_bytes, mdstart, mdend, _on_minf_child)
                    _iter_boxes(moov_bytes, tstart, tend, _on_mdia_child)

            _iter_boxes(moov_bytes, mstart, mend, _on_trak_child)

            if state["hdlr"] == "vide":
                if state["tk_w"] > 0 and state["tk_h"] > 0:
                    info["width"] = state["tk_w"]
                    info["height"] = state["tk_h"]
                stsd = state["stsd"]
                if stsd and stsd[1] - stsd[0] >= 16:
                    def _on_vide_entry(vtag: str, vstart: int, vend: int) -> None:
                        tag_low = vtag.strip().lower()
                        info["codec_tag_string"] = tag_low
                        if vend - vstart >= 78:
                            cw, ch = struct.unpack_from(">HH", moov_bytes, vstart + 24)
                            if cw > 0 and ch > 0:
                                info["width"] = cw
                                info["height"] = ch
                        if tag_low in ("hvc1", "hev1"):
                            info["codec_name"] = "hevc"
                        elif tag_low in ("avc1", "avc3"):
                            info["codec_name"] = "h264"
                        elif tag_low == "av01":
                            info["codec_name"] = "av1"
                        elif tag_low == "vp09":
                            info["codec_name"] = "vp9"
                        elif tag_low in _PRORES_TAGS:
                            info["codec_name"] = "prores"
                            info["bit_depth"] = 10
                            info["pix_fmt"] = "yuva444p10le" if tag_low in ("ap4h", "ap4x") else "yuv422p10le"
                        else:
                            info["codec_name"] = tag_low

                        if vend - vstart > 78:
                            def _on_codec_child(ctype: str, cstart: int, cend: int) -> None:
                                if ctype == "hvcC" and cend - cstart >= 18:
                                    bd_luma = 8 + (moov_bytes[cstart + 16] & 0x07)
                                    info["bit_depth"] = 10 if bd_luma >= 10 else 8
                                    info["pix_fmt"] = "yuv420p10le" if info["bit_depth"] >= 10 else "yuv420p"
                                elif ctype == "avcC" and cend - cstart >= 4:
                                    prof = moov_bytes[cstart + 1]
                                    info["bit_depth"] = 10 if prof in (110, 122, 244) else 8
                                    info["pix_fmt"] = "yuv420p10le" if info["bit_depth"] >= 10 else "yuv420p"
                                elif ctype == "av1C" and cend - cstart >= 4:
                                    high_bd = (moov_bytes[cstart + 2] & 0x40) != 0
                                    info["bit_depth"] = 10 if high_bd else 8
                                    info["pix_fmt"] = "yuv420p10le" if high_bd else "yuv420p"
                                elif ctype == "colr" and cend - cstart >= 10:
                                    cmode = moov_bytes[cstart : cstart + 4].decode("latin1")
                                    if cmode in ("nclx", "nclc"):
                                        cp, trc, mat = struct.unpack_from(">HHH", moov_bytes, cstart + 4)
                                        info["color_primaries"] = _map_color_primaries(cp)
                                        info["color_transfer"] = _map_color_transfer(trc)
                                        info["color_space"] = _map_color_matrix(mat)
                            _iter_boxes(moov_bytes, vstart + 78, vend, _on_codec_child)
                    _iter_boxes(moov_bytes, stsd[0] + 8, stsd[1], _on_vide_entry)

                stts = state["stts"]
                md_ts = int(state["md_ts"] or 0)
                if stts and stts[1] - stts[0] >= 8 and md_ts > 0:
                    cnt = struct.unpack_from(">I", moov_bytes, stts[0] + 4)[0]
                    info["stts_entries"] = cnt
                    tot_samples = 0
                    tot_ticks = 0
                    delta_counts: dict[int, int] = {}
                    for i in range(cnt):
                        pos_e = stts[0] + 8 + i * 8
                        if pos_e + 8 > stts[1]:
                            break
                        sc, sd = struct.unpack_from(">II", moov_bytes, pos_e)
                        if sc > 0 and sd > 0:
                            tot_samples += sc
                            tot_ticks += sc * sd
                            delta_counts[sd] = delta_counts.get(sd, 0) + sc
                    if tot_samples > 0 and tot_ticks > 0:
                        avg_fps = (md_ts * tot_samples) / tot_ticks
                        mode_delta, mode_cnt = max(delta_counts.items(), key=lambda kv: kv[1])
                        nom_fps = (md_ts / mode_delta) if mode_delta > 0 else avg_fps
                        info["avg_frame_rate_float"] = round(avg_fps, 3)
                        info["r_frame_rate_float"] = round(nom_fps, 3)
                        info["fps"] = round(avg_fps, 3)
                        non_mode_ratio = (tot_samples - mode_cnt) / tot_samples
                        info["is_vfr"] = (abs(nom_fps - avg_fps) > 0.15) or (len(delta_counts) > 2 and non_mode_ratio > 0.08)

            elif state["hdlr"] == "soun":
                info["has_audio"] = True
                stsd = state["stsd"]
                if stsd and stsd[1] - stsd[0] >= 16:
                    def _on_soun_entry(atag: str, astart: int, aend: int) -> None:
                        info["audio_codec"] = atag.strip().lower()
                        if aend - astart >= 28:
                            info["audio_channels"] = struct.unpack_from(">H", moov_bytes, astart + 16)[0]
                            sr_fp = struct.unpack_from(">I", moov_bytes, astart + 24)[0]
                            info["audio_sample_rate"] = int(round(sr_fp / 65536.0))
                    _iter_boxes(moov_bytes, stsd[0] + 8, stsd[1], _on_soun_entry)

    _iter_boxes(moov_bytes, 0, len(moov_bytes), _on_moov_child)
    if info["duration_sec"] > 0 and total_size > 0:
        info["bit_rate"] = int(round((total_size * 8.0) / info["duration_sec"]))
    return info


def build_synthetic_test_mp4(kind: str = "clean") -> bytes:
    """Build a genuine binary ISO-BMFF MP4 container (`clean` 4K 10-bit hvc1 BT.709 CFR or `broken` 8-bit hev1 VFR)."""
    is_clean = kind == "clean"

    def _box(btype: str, payload: bytes) -> bytes:
        return struct.pack(">I", 8 + len(payload)) + btype.encode("ascii") + payload

    ftyp = _box("ftyp", b"mp42\x00\x00\x00\x00isom")
    mvhd = bytearray(100)
    struct.pack_into(">II", mvhd, 12, 24000, 240000)

    tkhd = bytearray(84)
    w, h = (3840, 2160) if is_clean else (1920, 1080)
    struct.pack_into(">II", tkhd, 76, w * 65536, h * 65536)

    mdhd = bytearray(24)
    struct.pack_into(">II", mdhd, 12, 24000, 240000)

    hdlr_v = bytearray(24)
    hdlr_v[8:12] = b"vide"

    hvcc = bytearray(23)
    hvcc[0] = 1
    hvcc[1] = 2 if is_clean else 1
    hvcc[16] = 0xF8 | (2 if is_clean else 0)  # bitDepthLumaMinus8: 2 -> 10-bit, 0 -> 8-bit
    children = [_box("hvcC", bytes(hvcc))]
    if is_clean:
        colr = b"nclx" + struct.pack(">HHH", 1, 1, 1) + b"\x00"  # BT.709 / BT.709 / BT.709
        children.append(_box("colr", colr))

    vid_head = bytearray(78)
    struct.pack_into(">HH", vid_head, 24, w, h)
    vid_entry = _box("hvc1" if is_clean else "hev1", bytes(vid_head) + b"".join(children))
    stsd_head = struct.pack(">II", 0, 1)
    stsd_v = _box("stsd", stsd_head + vid_entry)

    if is_clean:
        stts_body = struct.pack(">IIII", 0, 1, 240, 1000)  # strict 24.000 CFR
    else:
        stts_body = struct.pack(">IIIIIIII", 0, 3, 140, 1000, 60, 1350, 40, 1180)  # VFR drift
    stts_v = _box("stts", stts_body)

    vide_trak = _box(
        "trak",
        _box("tkhd", bytes(tkhd))
        + _box("mdia", _box("mdhd", bytes(mdhd)) + _box("hdlr", bytes(hdlr_v)) + _box("minf", _box("stbl", stsd_v + stts_v))),
    )

    hdlr_a = bytearray(24)
    hdlr_a[8:12] = b"soun"
    aud_head = bytearray(28)
    struct.pack_into(">H", aud_head, 16, 2)
    struct.pack_into(">I", aud_head, 24, (48000 if is_clean else 44100) * 65536)
    stsd_a = _box("stsd", stsd_head + _box("mp4a", bytes(aud_head)))
    soun_trak = _box("trak", _box("mdia", _box("mdhd", bytes(mdhd)) + _box("hdlr", bytes(hdlr_a)) + _box("minf", _box("stbl", stsd_a))))

    moov = _box("moov", _box("mvhd", bytes(mvhd)) + vide_trak + soun_trak)
    return ftyp + moov


def probe_media_file(
    media_path: Path,
    *,
    ffmpeg_bin: str = "",
    ffprobe_bin: str = "",
    run_loudness: bool = True,
    run_blackdetect: bool = True,
    container_only: bool = False,
) -> dict[str, Any]:
    """Probe local video/audio stream specs.

    Uses pure-Python ISO-BMFF MP4/MOV container box probe immediately when `container_only=True`
    OR automatically as a zero-dependency fallback if `ffprobe` is not installed on the machine.
    """
    if not media_path.is_file():
        raise FileNotFoundError(f"Media file not found: {media_path}")

    is_iso_ext = media_path.suffix.lower() in _ISOBMFF_EXTS
    if container_only:
        return probe_mp4_mov_boxes(media_path)

    ffp = _resolve_bin("ffprobe", ffprobe_bin)
    ffm = _resolve_bin("ffmpeg", ffmpeg_bin)

    if not ffp:
        box = probe_mp4_mov_boxes(media_path)
        if box["is_isobmff"] or is_iso_ext:
            return box
        raise FileNotFoundError(
            "ffprobe not found in PATH and file is not an ISO-BMFF MP4/MOV container. "
            "Install FFmpeg (`brew install ffmpeg`) or pass an .mp4/.mov container."
        )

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
    if a_stream is not None and run_loudness and ffm:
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
    if run_blackdetect and ffm:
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

    box_extra: dict[str, Any] = {}
    if is_iso_ext:
        try:
            b = probe_mp4_mov_boxes(media_path)
            if b["is_isobmff"]:
                box_extra = {
                    "major_brand": b["major_brand"],
                    "moov_before_mdat": b["moov_before_mdat"],
                    "stts_entries": b["stts_entries"],
                }
        except Exception:
            pass

    return {
        "filename": media_path.name,
        "bytes": media_path.stat().st_size,
        "probe_engine": "ffprobe",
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
        "is_vfr": bool(r_fps > 0 and avg_fps > 0 and abs(r_fps - avg_fps) > 0.15),
        "has_audio": a_stream is not None,
        "audio_codec": str(a_stream.get("codec_name") or "") if a_stream else "",
        "audio_sample_rate": int(a_stream.get("sample_rate") or 0) if a_stream else 0,
        "integrated_lufs": integrated_lufs,
        "true_peak_dbtp": true_peak_dbtp,
        "black_flicker_count": len(black_spans),
        "black_flicker_spans": black_spans,
        **box_extra,
    }
