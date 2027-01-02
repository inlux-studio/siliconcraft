"""INLUX Studio — SiliconCraft v4.5 Zero-libass Cinema-Grade CJK + Latin RGBA Caption Renderer.

Works out-of-the-box on EVERY macOS Homebrew FFmpeg (even without libass), Windows, and Linux.
Shared identically across:
  - `siliconcraft` CLI (`siliconcraft karaoke --render-alpha / --render-burn`)
  - Cinema Pro / Studio Team `scripts/offline_nle_v4_suite.py`
  - 4-Tab Zero-Terminal Local Studio GUI (`siliconcraft_studio_gui.py` / `local_gui.py`)

Features:
  - Automatic `ffmpeg -filters` detection (`libass` fallback -> Pillow RGBA Pipe -> Pure-Stdlib RGBA Pipe)
  - CJK + Latin auto-font selection (PingFang TC, STHeiti, Microsoft JhengHei, Noto Sans CJK) — 0 tofu boxes
  - Balanced 2-line wrap + active-word 1.14x kinetic pop-scale + darkroom translucent pill
  - Native 12-bit Apple ProRes 4444 Alpha (`yuva444p12le`), VP9 Alpha (`-metadata:s:v:0 alpha_mode=1`),
    and 9:16 / 16:9 Burned MP4 (`h264` + `aac` `+faststart`)

Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

_FF_FILTER_CACHE: dict[tuple[str, str], bool] = {}
_CJK_CHAR_RE = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af\uf900-\ufaff]")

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


def detect_media_bin(name: str, override: str = "") -> str:
    if override and Path(override).is_file():
        return str(override)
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


def contains_cjk(text: str) -> bool:
    return bool(_CJK_CHAR_RE.search(text or ""))


def ffmpeg_has_filter(ff_bin: str, filter_name: str = "ass") -> bool:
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


def has_pillow() -> bool:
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


def parse_ass_dialogue_events(ass_txt: str) -> list[tuple[float, float, tuple[tuple[str, tuple[int, int, int]], ...]]]:
    """Parse ASS Dialogue lines into (start_sec, end_sec, ((segment_text, rgb), ...)) preserving per-word highlight color."""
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
    tokens: list[tuple[str, tuple[int, int, int], bool]] = []
    for txt, rgb in segs:
        is_hi = (rgb != (255, 255, 255) and rgb != (248, 250, 252))
        if contains_cjk(txt):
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
    cleaned: list[list[tuple[str, tuple[int, int, int], bool]]] = []
    for ln in lines:
        while ln and ln[-1][0].isspace():
            ln.pop()
        if ln:
            cleaned.append(ln)
    return cleaned or [[]]


def render_caption_rgba_pillow(width: int, height: int, segs: tuple[tuple[str, tuple[int, int, int]], ...]) -> bytes:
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
    needs_cjk = contains_cjk(full_txt)
    font_px = max(36, int((width * 0.068) if is_vert else (height * 0.054)))
    font_base = _find_system_bold_font(font_px, needs_cjk=needs_cjk)
    font_hi = _find_system_bold_font(int(round(font_px * 1.14)), needs_cjk=needs_cjk)
    stroke_w = max(3, int(font_px * 0.095))
    max_w = int(width * 0.84)

    lines = _wrap_colored_segments(draw, segs, font_base, font_hi, max_w, stroke_w)

    def _measure_lines(fb: Any, fh: Any, sw: int, lns: list[list[tuple[str, tuple[int, int, int], bool]]]) -> list[tuple[int, int]]:
        out_m: list[tuple[int, int]] = []
        for ln in lns:
            lw, lh = 0, 1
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
            y_draw = cur_y + (lh - th) // 2 - bb[1]
            draw.text((cur_x + 3, y_draw + 4), t, font=f, fill=(0, 0, 0, 200))
            draw.text((cur_x, y_draw), t, font=f, fill=(rgb[0], rgb[1], rgb[2], 255), stroke_width=stroke_w, stroke_fill=(8, 10, 14, 250))
            cur_x += tw
        cur_y += lh + line_gap
    return img.tobytes()


def render_caption_rgba_stdlib(width: int, height: int, segs: tuple[tuple[str, tuple[int, int, int]], ...]) -> bytes:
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


def stream_rgba_captions_to_ffmpeg(
    cmd: list[str],
    *,
    width: int,
    height: int,
    fps: float,
    duration_sec: float,
    ass_txt: str,
    timeout: int = 240,
) -> tuple[str, int, str]:
    """Stream cached RGBA subtitle frames directly into FFmpeg pipe:0 (zero libass required)."""
    use_pil = has_pillow()
    engine_name = "pillow_rgba_pipe" if use_pil else "stdlib_rgba_pipe"
    render_fn = render_caption_rgba_pillow if use_pil else render_caption_rgba_stdlib
    events = parse_ass_dialogue_events(ass_txt)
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


def _ff_escape(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", r"\:")


def _parse_frac(s: str) -> float:
    if not s or s == "0/0":
        return 0.0
    if "/" in s:
        a, b = s.split("/", 1)
        return float(a) / float(b) if float(b) != 0 else 0.0
    return float(s)


def render_alpha_caption_video(
    ass_source: str | Path,
    out_path: str | Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: float = 24.0,
    duration_sec: float = 10.0,
    fmt: str = "prores",
    ffmpeg_bin: str = "",
    force_zero_libass: bool = False,
) -> dict[str, Any]:
    """Render genuine transparent ProRes 4444 Alpha (.mov) or VP9 Alpha (.webm) — auto-uses Zero-libass RGBA Pipe when libass is missing or CJK is present."""
    ff = detect_media_bin("ffmpeg", ffmpeg_bin)
    if not ff:
        raise FileNotFoundError("ffmpeg executable not found on PATH; pass --ffmpeg /path/to/ffmpeg (macOS: brew install ffmpeg).")
    ass_txt = Path(ass_source).read_text(encoding="utf-8-sig") if isinstance(ass_source, Path) else (
        Path(ass_source).read_text(encoding="utf-8-sig") if (len(ass_source) < 400 and "\n" not in ass_source and Path(ass_source).is_file()) else str(ass_source)
    )
    out_file = Path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    dur_f = max(0.5, float(duration_sec) + 0.25)
    fmt_clean = "webm" if str(fmt).lower() == "webm" else "prores"
    prefer_rgba = force_zero_libass or (not ffmpeg_has_filter(ff, "ass")) or (has_pillow() and contains_cjk(ass_txt))

    if not prefer_rgba:
        engine_used = "libass"
        with tempfile.TemporaryDirectory(prefix="sc_alpha_") as td:
            ap = Path(td) / "captions.ass"
            ap.write_text(ass_txt, encoding="utf-8")
            ass_esc = _ff_escape(ap)
            if fmt_clean == "webm":
                cmd = [
                    ff, "-nostdin", "-y", "-f", "lavfi",
                    "-i", f"color=c=black@0.0:s={width}x{height}:r={fps:.3f}:d={dur_f:.2f}",
                    "-vf", f"format=rgba,ass='{ass_esc}':alpha=1,format=yuva420p",
                    "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "28", "-auto-alt-ref", "0",
                    "-metadata:s:v:0", "alpha_mode=1",
                    str(out_file),
                ]
            else:
                cmd = [
                    ff, "-nostdin", "-y", "-f", "lavfi",
                    "-i", f"color=c=black@0.0:s={width}x{height}:r={fps:.3f}:d={dur_f:.2f}",
                    "-vf", f"format=rgba,ass='{ass_esc}':alpha=1,format=yuva444p12le",
                    "-c:v", "prores_ks", "-profile:v", "4444", "-vendor", "apl0",
                    "-pix_fmt", "yuva444p12le", "-alpha_bits", "16",
                    str(out_file),
                ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=240)
            if proc.returncode != 0 or not out_file.is_file():
                raise RuntimeError(f"FFmpeg alpha render failed (rc={proc.returncode}): {proc.stderr[-350:]}")
    else:
        if fmt_clean == "webm":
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
                "-c:v", "prores_ks", "-profile:v", "4444", "-vendor", "apl0",
                "-pix_fmt", "yuva444p12le", "-alpha_bits", "16",
                str(out_file),
            ]
        engine_used, rc, err_txt = stream_rgba_captions_to_ffmpeg(
            cmd, width=width, height=height, fps=fps, duration_sec=dur_f, ass_txt=ass_txt, timeout=240
        )
        if rc != 0 or not out_file.is_file():
            raise RuntimeError(f"FFmpeg zero-libass alpha render failed (rc={rc}): {err_txt[-350:]}")

    return {
        "ok": True,
        "rendered": True,
        "format": fmt_clean,
        "render_engine": engine_used,
        "output_path": str(out_file),
        "path": str(out_file),
        "size_bytes": out_file.stat().st_size,
        "size_kb": round(out_file.stat().st_size / 1024.0, 2),
        "resolution": f"{width}x{height}",
        "fps": fps,
        "duration_sec": round(dur_f, 2),
    }


def render_burned_caption_video(
    media_path: str | Path,
    ass_source: str | Path,
    out_path: str | Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: float = 24.0,
    duration_sec: float | None = None,
    ffmpeg_bin: str = "",
    ffprobe_bin: str = "",
    force_zero_libass: bool = False,
) -> dict[str, Any]:
    """Burn CJK+Latin 1.14x pop-scale karaoke captions directly onto a local MP4/MOV without requiring libass."""
    ff = detect_media_bin("ffmpeg", ffmpeg_bin)
    fp = detect_media_bin("ffprobe", ffprobe_bin)
    if not ff:
        raise FileNotFoundError("ffmpeg executable not found on PATH; pass --ffmpeg /path/to/ffmpeg (macOS: brew install ffmpeg).")
    media_p = Path(media_path).expanduser()
    if not media_p.is_file():
        raise FileNotFoundError(f"Master video file not found: {media_p}")
    ass_txt = Path(ass_source).read_text(encoding="utf-8-sig") if isinstance(ass_source, Path) else (
        Path(ass_source).read_text(encoding="utf-8-sig") if (len(ass_source) < 400 and "\n" not in ass_source and Path(ass_source).is_file()) else str(ass_source)
    )
    out_file = Path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    dur = float(duration_sec) if duration_sec else 10.0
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

    prefer_rgba = force_zero_libass or (not ffmpeg_has_filter(ff, "ass")) or (has_pillow() and contains_cjk(ass_txt))
    if not prefer_rgba:
        engine_used = "libass"
        with tempfile.TemporaryDirectory(prefix="sc_burn_") as td:
            ap = Path(td) / "captions.ass"
            ap.write_text(ass_txt, encoding="utf-8")
            ass_esc = _ff_escape(ap)
            vf = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height},ass='{ass_esc}'"
            cmd = [
                ff, "-nostdin", "-y", "-i", str(media_p),
                "-vf", vf, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            ]
            cmd.extend(["-c:a", "aac", "-b:a", "192k"] if has_audio else ["-an"])
            cmd.extend(["-movflags", "+faststart", str(out_file)])
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if proc.returncode != 0 or not out_file.is_file():
                raise RuntimeError(f"FFmpeg burned render failed (rc={proc.returncode}): {proc.stderr[-350:]}")
    else:
        cmd = [
            ff, "-y", "-i", str(media_p),
            "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{width}x{height}", "-r", f"{fps:.3f}", "-i", "pipe:0",
            "-filter_complex", f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}[bg];[bg][1:v]overlay=0:0:shortest=1,format=yuv420p[v]",
            "-map", "[v]",
        ]
        cmd.extend(["-map", "0:a?", "-c:a", "aac", "-b:a", "192k"] if has_audio else ["-an"])
        cmd.extend([
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-movflags", "+faststart", str(out_file),
        ])
        engine_used, rc, err_txt = stream_rgba_captions_to_ffmpeg(
            cmd, width=width, height=height, fps=fps, duration_sec=dur, ass_txt=ass_txt, timeout=300
        )
        if rc != 0 or not out_file.is_file():
            raise RuntimeError(f"FFmpeg zero-libass burned render failed (rc={rc}): {err_txt[-350:]}")

    return {
        "ok": True,
        "rendered": True,
        "render_engine": engine_used,
        "output_path": str(out_file),
        "path": str(out_file),
        "size_bytes": out_file.stat().st_size,
        "size_kb": round(out_file.stat().st_size / 1024.0, 2),
        "resolution": f"{width}x{height}",
        "fps": fps,
    }
