"""SiliconCraft Offline Word-Level Karaoke Caption Engine (Zero Network, Zero Upload).

Pure Python 3.10+ stdlib. Parses .srt, .vtt, timestamped chapters, or plain scripts locally and emits:
  1. 9:16 Safe-Zone (`PlayResY: 1920`, `MarginV=380`) or 16:9 Active-Word Pop `.ass` subtitle script
  2. Editable per-word highlight DaVinci Resolve / Final Cut Pro `.fcpxml 1.10`
  3. Native DaVinci Resolve Fusion `TextPlus` `.setting` macro template
  4. Structured `inlux.siliconcraft.karaoke_word_timing.v1` JSON + 10-bit `hvc1` FFmpeg burn-in command

Directly replaces Submagic ($19-$39/mo) & OpusClip kinetic captions with 100% local execution.
Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import shlex
import shutil
import subprocess
import zipfile
from fractions import Fraction
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as _xml_esc

ALLOWED_KARAOKE_THEMES = ("hormozi_pop", "neon_cyber", "minimal_cinema", "high_contrast_gold")

_KARAOKE_THEME_SPECS: dict[str, dict[str, Any]] = {
    "hormozi_pop": {
        "label": "Hormozi Pop (Gold Active + Bold White)",
        "ass_primary": "&H00FFFFFF",
        "ass_active": "&H0015CCFA",   # #FACC15 in ASS BGR
        "ass_outline": "&H00000000",
        "ass_back": "&H80000000",
        "fcpxml_active_rgb": "0.98 0.80 0.08 1",
        "hex_active": "#FACC15",
        "uppercase": True,
        "pop_scale": 112,
    },
    "neon_cyber": {
        "label": "Neon Cyber (Emerald Pop + Dark Glow)",
        "ass_primary": "&H00FFFFFF",
        "ass_active": "&H0099D334",   # #34D399 in ASS BGR
        "ass_outline": "&H001A1007",
        "ass_back": "&H9005070C",
        "fcpxml_active_rgb": "0.20 0.83 0.60 1",
        "hex_active": "#34D399",
        "uppercase": True,
        "pop_scale": 114,
    },
    "minimal_cinema": {
        "label": "Minimal Cinema (Sky Accent + Clean Case)",
        "ass_primary": "&H00F8FAFC",
        "ass_active": "&H00F8BD38",   # #38BDF8 in ASS BGR
        "ass_outline": "&H000A0A0A",
        "ass_back": "&H70000000",
        "fcpxml_active_rgb": "0.22 0.74 0.97 1",
        "hex_active": "#38BDF8",
        "uppercase": False,
        "pop_scale": 106,
    },
    "high_contrast_gold": {
        "label": "High-Contrast Gold (Amber Punch + Heavy Stroke)",
        "ass_primary": "&H00FFFFFF",
        "ass_active": "&H000B9EF5",   # #F59E0B in ASS BGR
        "ass_outline": "&H00000000",
        "ass_back": "&HA0000000",
        "fcpxml_active_rgb": "0.96 0.62 0.04 1",
        "hex_active": "#F59E0B",
        "uppercase": True,
        "pop_scale": 115,
    },
}

_SRT_TIME_RE = re.compile(
    r"(?P<sh>\d{1,2}):(?P<sm>\d{2}):(?P<ss>\d{2})[,\.](?P<sms>\d{1,3})\s*-->\s*"
    r"(?P<eh>\d{1,2}):(?P<em>\d{2}):(?P<es>\d{2})[,\.](?P<ems>\d{1,3})"
)
_VTT_SHORT_RE = re.compile(
    r"(?P<sm>\d{1,2}):(?P<ss>\d{2})[,\.](?P<sms>\d{1,3})\s*-->\s*"
    r"(?P<em>\d{1,2}):(?P<es>\d{2})[,\.](?P<ems>\d{1,3})"
)
_CHAPTER_RE = re.compile(r"^\s*(?:(?P<h>\d{1,2}):)?(?P<m>\d{1,2}):(?P<s>\d{2})\s*[-–—:]?\s*(?P<txt>.+?)\s*$")
_TAG_RE = re.compile(r"<[^>]+>")
_META_TAG_RE = re.compile(r"\[(?:ECU|CU|MCU|MS|MLS|WS|EWS|B-?ROLL|REACTION|HOOK|QUOTE|KEY|CLIP|(?:MODEL|ENGINE|SRC_FPS|FPS|SEED|CFG|STEPS|LORA|PROMPT):[^\]]+)\]\s*", re.IGNORECASE)

_HIGHLIGHT_TRIGGER_RE = re.compile(
    r"\b(never|secret|mistake|actually|truth|problem|instead|stop|rule|lesson|saved|crash|zero|free|best|worst|why|how|always|exact|first|finally|billion|million|percent|hours|seconds|dollars)\b",
    re.IGNORECASE,
)
_METRIC_NUMBER_RE = re.compile(r"(\$\d+|\d+%|\d+x|\b\d{2,}\b)", re.IGNORECASE)

_FILLER_STD_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<!\w)(?:u+m+|u+h+m?|e+r+m+|a+h+|h+m+m+)(?:[,\.\!\?]+|\b)", re.IGNORECASE),
    re.compile(r"(?<!\w)(?:you\s+know|i\s+mean|sort\s+of|kind\s+of)(?:[,\.\!\?]+|\b)", re.IGNORECASE),
    re.compile(r"(?:^|(?<=,\s)|(?<=—\s)|(?<=-\s))like(?=,|\s+um\b|\s+uh\b|\s+you\s+know\b)", re.IGNORECASE),
    re.compile(r"(?:嗯+|呃+|那個(?:[，,\s]|$)|就是說(?:[，,\s]|$))"),
)
_FILLER_AGG_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?<!\w)(?:basically|literally|actually|honestly)(?:,|\b)", re.IGNORECASE),
    re.compile(r"(?:,\s*|\s+)like(?:,\s*)", re.IGNORECASE),
)
_STUTTER_RE = re.compile(r"\b(the|to|and|so|but|we|i|it|that|this|in|on|a|is|are|for)\s+\1\b", re.IGNORECASE)
_WHISPER_CTRL_TOKEN_RE = re.compile(r"^\[[^\]]+\]$|^<\|[^|]+\|>$")
_PUNCT_ONLY_RE = re.compile(r"^[\.,!\?;:\u3002\uff01\uff1f\uff0c\u3001\uff1b\uff1a\)\]\}\"\u201d\u2019]+$")
_CONTRACTION_SUFFIX_RE = re.compile(r"^(?:'s|'t|n't|'re|'ve|'ll|'d|'m)$", re.IGNORECASE)
_SINGLE_WORD_FILLER_STD = frozenset({"um", "umm", "ummm", "uh", "uhh", "uhm", "erm", "errm", "ah", "ahh", "hmm", "hmmm", "嗯", "呃", "那個", "就是說"})
_SINGLE_WORD_FILLER_AGG = _SINGLE_WORD_FILLER_STD | frozenset({"basically", "literally", "actually", "honestly"})
_BIGRAM_FILLER_PAIRS = frozenset({("you", "know"), ("i", "mean"), ("sort", "of"), ("kind", "of")})


def build_local_whisper_commands(
    input_file: str = "interview_raw.mp4",
    *,
    model: str = "large-v3-turbo",
    language: str = "auto",
    output_dir: str = "./transcripts",
) -> dict[str, Any]:
    """Generate 1-click 100% local ($0) word-timestamp JSON transcription commands (Apple Silicon MLX, Faster-Whisper, WhisperX, whisper.cpp)."""
    safe_file = str(input_file or "interview_raw.mp4").strip() or "interview_raw.mp4"
    safe_dir = str(output_dir or "./transcripts").strip() or "./transcripts"
    safe_model = re.sub(r"[^A-Za-z0-9_.\-/]", "", str(model or "large-v3-turbo")) or "large-v3-turbo"
    lang = re.sub(r"[^A-Za-z\-]", "", str(language or "auto")).lower() or "auto"
    mlx_repo = safe_model if "/" in safe_model else f"mlx-community/whisper-{safe_model}"
    lang_flag = "" if lang == "auto" else f" --language {lang}"
    py_lang = "None" if lang == "auto" else repr(lang)

    return {
        "schema": "inlux.siliconcraft.local_whisper_commands.v1",
        "input_file": safe_file,
        "model": safe_model,
        "language": lang,
        "output_dir": safe_dir,
        "cost_usd": 0.0,
        "mlx_whisper_mac": (
            f"pip install -U mlx-whisper && "
            f"mlx_whisper {shlex.quote(safe_file)} "
            f"--model {shlex.quote(mlx_repo)} "
            f"--word-timestamps True{lang_flag} "
            f"--output-format json --output-dir {shlex.quote(safe_dir)}"
        ),
        "whisperx_align": (
            f"whisperx {shlex.quote(safe_file)} "
            f"--model {shlex.quote(safe_model.split('/')[-1])}{lang_flag} "
            f"--output_format json --output_dir {shlex.quote(safe_dir)}"
        ),
        "faster_whisper_py": (
            "python3 -c \"import json,pathlib; from faster_whisper import WhisperModel; "
            f"m=WhisperModel({safe_model.split('/')[-1]!r},compute_type='int8'); "
            f"segs,info=m.transcribe({safe_file!r},language={py_lang},word_timestamps=True); "
            "out={'language':info.language,'segments':[{'start':s.start,'end':s.end,'text':s.text.strip(),"
            "'words':[{'word':w.word,'start':w.start,'end':w.end,'probability':round(w.probability,3)} for w in (s.words or [])]} for s in segs]}; "
            f"p=pathlib.Path({safe_dir!r}); p.mkdir(parents=True,exist_ok=True); "
            "(p/'transcript_words.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8'); "
            "print('Wrote',p/'transcript_words.json')\""
        ),
        "whisper_cpp_cli": (
            f"ffmpeg -y -i {shlex.quote(safe_file)} -ar 16000 -ac 1 -c:a pcm_s16le /tmp/sc_16k.wav && "
            f"whisper-cli -m ./models/ggml-{safe_model.split('/')[-1]}.bin -f /tmp/sc_16k.wav "
            f"-ojf -of {shlex.quote(safe_dir.rstrip('/') + '/transcript_whispercpp')}"
        ),
    }


def _safe_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


def _parse_wcpp_tc(tc_str: Any) -> float | None:
    if not isinstance(tc_str, str):
        return None
    m = re.match(r"^\s*(\d{1,2}):(\d{2}):(\d{2})[,\.](\d{1,3})\s*$", tc_str)
    if not m:
        return None
    return _hms_to_sec(int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4))


def _sanitize_word_tokens_offline(
    raw_words: list[dict[str, Any]],
    *,
    seg_start: float | None,
    seg_end: float | None,
    default_speaker: str = "",
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    stats = {"interpolated": 0, "clamped_overlaps": 0, "merged_punct": 0}
    cleaned: list[dict[str, Any]] = []
    for rw in raw_words:
        if not isinstance(rw, dict):
            continue
        raw_txt = rw.get("word")
        if raw_txt is None:
            raw_txt = rw.get("text")
        if raw_txt is None:
            raw_txt = rw.get("token")
        tok = str(raw_txt or "").replace("\r", " ").replace("\n", " ").strip()
        if not tok or _WHISPER_CTRL_TOKEN_RE.match(tok):
            continue

        st = _safe_float(rw.get("start"))
        en = _safe_float(rw.get("end"))
        if st is None and en is None and isinstance(rw.get("timestamp"), (list, tuple)) and len(rw["timestamp"]) >= 2:
            st = _safe_float(rw["timestamp"][0])
            en = _safe_float(rw["timestamp"][1])
        if st is None and en is None and isinstance(rw.get("offsets"), dict):
            o_from = _safe_float(rw["offsets"].get("from"))
            o_to = _safe_float(rw["offsets"].get("to"))
            if o_from is not None:
                st = o_from / 1000.0
            if o_to is not None:
                en = o_to / 1000.0

        conf = _safe_float(rw.get("score"))
        if conf is None:
            conf = _safe_float(rw.get("probability"))
        if conf is None:
            conf = _safe_float(rw.get("confidence"))
        if conf is None:
            conf = _safe_float(rw.get("p"))
        spk = str(rw.get("speaker") or default_speaker or "").strip()

        if cleaned and (_PUNCT_ONLY_RE.match(tok) or _CONTRACTION_SUFFIX_RE.match(tok)):
            prev = cleaned[-1]
            prev["word"] = prev["word"] + tok
            if en is not None and (prev["end"] is None or en > prev["end"]):
                prev["end"] = en
            stats["merged_punct"] += 1
            continue

        cleaned.append({"word": tok, "start": st, "end": en, "confidence": round(conf, 4) if conf is not None else None, "speaker": spk})

    if not cleaned:
        return [], stats

    valid_starts = [w["start"] for w in cleaned if w["start"] is not None]
    valid_ends = [w["end"] for w in cleaned if w["end"] is not None]
    s_lo = max(0.0, seg_start if seg_start is not None else (min(valid_starts) if valid_starts else 0.0))
    s_hi = seg_end if seg_end is not None else (max(valid_ends) if valid_ends else (s_lo + max(0.5, len(cleaned) * 0.35)))
    if s_hi <= s_lo:
        s_hi = s_lo + max(0.35, len(cleaned) * 0.25)

    n = len(cleaned)
    for i, w in enumerate(cleaned):
        if w["start"] is not None and w["end"] is not None:
            continue
        stats["interpolated"] += 1
        left_t = s_lo
        for j in range(i - 1, -1, -1):
            cand = cleaned[j]["end"] if cleaned[j]["end"] is not None else cleaned[j]["start"]
            if cand is not None:
                left_t = max(s_lo, cand)
                break
        right_t = s_hi
        right_idx = n
        for j in range(i + 1, n):
            cand = cleaned[j]["start"] if cleaned[j]["start"] is not None else cleaned[j]["end"]
            if cand is not None:
                right_t = max(left_t + 0.06, cand)
                right_idx = j
                break
        span_cnt = max(1, right_idx - i)
        if w["start"] is None and w["end"] is None:
            step = max(0.06, (right_t - left_t) / span_cnt)
            w["start"] = left_t
            w["end"] = min(right_t, left_t + step)
        elif w["start"] is None:
            w["start"] = max(s_lo, min(left_t, float(w["end"]) - 0.06))
        elif w["end"] is None:
            step = max(0.08, (right_t - float(w["start"])) / span_cnt)
            w["end"] = max(float(w["start"]) + 0.06, min(right_t, float(w["start"]) + step))

    out: list[dict[str, Any]] = []
    for w in cleaned:
        st = max(0.0, float(w["start"]))
        en = float(w["end"])
        if en < st:
            st, en = max(0.0, en), st
            stats["clamped_overlaps"] += 1
        if out:
            prev = out[-1]
            if st < prev["start"] + 0.04:
                st = prev["start"] + 0.04
                stats["clamped_overlaps"] += 1
            if st < prev["end"]:
                prev["end"] = round(max(prev["start"] + 0.04, st), 4)
                st = prev["end"]
                stats["clamped_overlaps"] += 1
        if en <= st + 0.03:
            en = st + 0.08
            stats["clamped_overlaps"] += 1
        out.append({"word": w["word"], "start": round(st, 4), "end": round(en, 4), "confidence": w["confidence"], "speaker": w["speaker"]})
    return out, stats


def _filter_native_words_offline(words: list[dict[str, Any]], filler_mode: str = "standard") -> list[dict[str, Any]]:
    single_set = _SINGLE_WORD_FILLER_AGG if filler_mode == "aggressive" else _SINGLE_WORD_FILLER_STD
    stutter_words = {"the", "to", "and", "so", "but", "we", "i", "it", "that", "this", "in", "on", "a", "is", "are", "for"}
    kept: list[dict[str, Any]] = []
    i = 0
    n = len(words)
    while i < n:
        w = words[i]
        norm = re.sub(r"^[\W_]+|[\W_]+$", "", w["word"]).lower()
        if i + 1 < n:
            nxt_norm = re.sub(r"^[\W_]+|[\W_]+$", "", words[i + 1]["word"]).lower()
            if (norm, nxt_norm) in _BIGRAM_FILLER_PAIRS:
                i += 2
                continue
            if norm in stutter_words and norm == nxt_norm:
                i += 1
                continue
        if norm in single_set:
            i += 1
            continue
        if norm == "like" and (filler_mode == "aggressive" or w["word"].rstrip().endswith(",") or (kept and kept[-1]["word"].rstrip().endswith(","))):
            i += 1
            continue
        kept.append(w)
        i += 1
    return kept


def parse_whisper_word_json_offline(raw_text: str) -> dict[str, Any] | None:
    """Detect and normalize MacWhisper / WhisperX / Faster-Whisper / mlx-whisper / whisper.cpp / HF chunks JSON offline."""
    raw = str(raw_text or "").lstrip("\ufeff").strip()
    if not raw or raw[0] not in ("{", "["):
        return None
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError:
        return None

    schema_name = ""
    language = ""
    raw_segments: list[dict[str, Any]] = []

    if isinstance(obj, dict):
        language = str(obj.get("language") or obj.get("lang") or "").strip()
        if isinstance(obj.get("segments"), list) and obj["segments"]:
            schema_name = "whisperx_macwhisper_segments"
            raw_segments = [s for s in obj["segments"] if isinstance(s, dict)]
        elif isinstance(obj.get("transcription"), list) and obj["transcription"]:
            schema_name = "whisper_cpp_json"
            for tr in obj["transcription"]:
                if not isinstance(tr, dict):
                    continue
                offs = tr.get("offsets") if isinstance(tr.get("offsets"), dict) else {}
                ts = tr.get("timestamps") if isinstance(tr.get("timestamps"), dict) else {}
                st = (_safe_float(offs.get("from")) / 1000.0) if _safe_float(offs.get("from")) is not None else _parse_wcpp_tc(ts.get("from"))
                en = (_safe_float(offs.get("to")) / 1000.0) if _safe_float(offs.get("to")) is not None else _parse_wcpp_tc(ts.get("to"))
                raw_segments.append({
                    "start": st, "end": en, "text": str(tr.get("text") or ""),
                    "words": tr.get("tokens") if isinstance(tr.get("tokens"), list) else [],
                    "speaker": tr.get("speaker") or "",
                })
        elif isinstance(obj.get("chunks"), list) and obj["chunks"]:
            schema_name = "hf_transformers_chunks"
            for ch in obj["chunks"]:
                if not isinstance(ch, dict):
                    continue
                ts = ch.get("timestamp") if isinstance(ch.get("timestamp"), (list, tuple)) else [None, None]
                raw_segments.append({
                    "start": _safe_float(ts[0]) if len(ts) >= 1 else _safe_float(ch.get("start")),
                    "end": _safe_float(ts[1]) if len(ts) >= 2 else _safe_float(ch.get("end")),
                    "text": str(ch.get("text") or ""),
                    "words": ch.get("words") if isinstance(ch.get("words"), list) else [],
                    "speaker": ch.get("speaker") or "",
                })
        elif isinstance(obj.get("words"), list) and obj["words"]:
            schema_name = "flat_words_json"
            raw_segments = [{"start": None, "end": None, "text": "", "words": obj["words"], "speaker": ""}]
        else:
            return None
    elif isinstance(obj, list) and obj and isinstance(obj[0], dict):
        first = obj[0]
        if "word" in first or ("text" in first and ("start" in first or "timestamp" in first) and "words" not in first and len(str(first.get("text", "")).split()) <= 2):
            schema_name = "flat_words_list"
            raw_segments = [{"start": None, "end": None, "text": "", "words": obj, "speaker": ""}]
        elif any(k in first for k in ("text", "words", "start", "end")):
            schema_name = "segments_list"
            raw_segments = [s for s in obj if isinstance(s, dict)]
        else:
            return None
    else:
        return None

    if schema_name in ("flat_words_json", "flat_words_list") and len(raw_segments) == 1:
        flat_san, flat_stats = _sanitize_word_tokens_offline(raw_segments[0]["words"], seg_start=None, seg_end=None)
        if not flat_san:
            return None
        grouped: list[list[dict[str, Any]]] = []
        cur_g: list[dict[str, Any]] = []
        for w in flat_san:
            if cur_g:
                gap = w["start"] - cur_g[-1]["end"]
                prev_end = bool(re.search(r"[\.\!\?\u3002\uff01\uff1f]$", cur_g[-1]["word"]))
                spk_ch = bool(w["speaker"] and cur_g[-1]["speaker"] and w["speaker"] != cur_g[-1]["speaker"])
                if gap >= 0.75 or spk_ch or (prev_end and len(cur_g) >= 4) or len(cur_g) >= 12:
                    grouped.append(cur_g)
                    cur_g = []
            cur_g.append(w)
        if cur_g:
            grouped.append(cur_g)
        norm_segs = [
            {"start": g[0]["start"], "end": g[-1]["end"], "text": " ".join(x["word"] for x in g), "speaker": next((x["speaker"] for x in g if x["speaker"]), ""), "words": g}
            for g in grouped
        ]
        speakers = sorted({s["speaker"] for s in norm_segs if s["speaker"]})
        return {
            "detected_schema": schema_name, "language": language or "auto", "segments": norm_segs,
            "word_bridge_report": {
                "enabled": True, "detected_schema": schema_name, "language": language or "auto",
                "segments_count": len(norm_segs), "native_word_timestamps_count": sum(len(s["words"]) for s in norm_segs),
                "interpolated_missing_timestamps": flat_stats["interpolated"], "clamped_overlaps": flat_stats["clamped_overlaps"],
                "merged_punctuation_tokens": flat_stats["merged_punct"], "speakers_detected": speakers,
            },
        }

    norm_segs = []
    tot_i, tot_c, tot_m = 0, 0, 0
    speakers_l: list[str] = []
    prev_en = 0.0
    for seg in raw_segments:
        raw_txt = str(seg.get("text") or "").strip()
        raw_wlist = seg.get("words") if isinstance(seg.get("words"), list) else (seg.get("tokens") if isinstance(seg.get("tokens"), list) else [])
        spk = str(seg.get("speaker") or "").strip()
        st = _safe_float(seg.get("start"))
        en = _safe_float(seg.get("end"))
        if st is None and isinstance(seg.get("timestamp"), (list, tuple)) and len(seg["timestamp"]) >= 2:
            st, en = _safe_float(seg["timestamp"][0]), _safe_float(seg["timestamp"][1])
        san_w, wst = _sanitize_word_tokens_offline(raw_wlist, seg_start=st, seg_end=en, default_speaker=spk)
        tot_i += wst["interpolated"]; tot_c += wst["clamped_overlaps"]; tot_m += wst["merged_punct"]
        if not raw_txt and san_w:
            raw_txt = " ".join(w["word"] for w in san_w)
        if not raw_txt:
            continue
        if st is None:
            st = san_w[0]["start"] if san_w else prev_en
        st = max(0.0, st)
        if en is None or en <= st:
            en = san_w[-1]["end"] if (san_w and san_w[-1]["end"] > st) else (st + max(0.8, len(raw_txt.split()) * 0.38))
        if not spk:
            spk = next((w["speaker"] for w in san_w if w["speaker"]), "")
        if spk and spk not in speakers_l:
            speakers_l.append(spk)
        norm_segs.append({"start": round(st, 4), "end": round(en, 4), "text": raw_txt, "speaker": spk, "words": san_w})
        prev_en = max(prev_en, en)
    if not norm_segs:
        return None
    return {
        "detected_schema": schema_name, "language": language or "auto", "segments": norm_segs,
        "word_bridge_report": {
            "enabled": True, "detected_schema": schema_name, "language": language or "auto",
            "segments_count": len(norm_segs), "native_word_timestamps_count": sum(len(s["words"]) for s in norm_segs),
            "interpolated_missing_timestamps": tot_i, "clamped_overlaps": tot_c, "merged_punctuation_tokens": tot_m,
            "speakers_detected": speakers_l,
        },
    }


def _hms_to_sec(h: int, m: int, s: int, ms_str: str = "0") -> float:
    ms = int(ms_str.ljust(3, "0")[:3])
    return round(h * 3600.0 + m * 60.0 + s + ms / 1000.0, 4)


def _sec_to_ass_tc(sec: float) -> str:
    cs_total = max(0, int(round(float(sec) * 100.0)))
    hh, rem = divmod(cs_total, 360_000)
    mm, rem = divmod(rem, 6_000)
    ss, cs = divmod(rem, 100)
    return f"{hh}:{mm:02d}:{ss:02d}.{cs:02d}"


def _ass_esc(text: str) -> str:
    return str(text or "").replace("\\", "\\\\").replace("{", "(").replace("}", ")")


def _fcpxml_rational(frames: int, fps: float) -> tuple[str, str]:
    if abs(fps - 23.976) < 0.01:
        num, den = 1001, 24000
    elif abs(fps - 29.97) < 0.01:
        num, den = 1001, 30000
    elif abs(fps - 59.94) < 0.01:
        num, den = 1001, 60000
    else:
        frac = Fraction(1, max(1, int(round(fps))))
        num, den = frac.numerator, frac.denominator
    frame_dur = f"{num}/{den}s"
    if frames <= 0:
        return "0s", frame_dur
    val = Fraction(frames * num, den)
    if val.denominator == 1:
        return f"{val.numerator}s", frame_dur
    return f"{val.numerator}/{val.denominator}s", frame_dur


def _scrub_fillers_offline(text: str, filler_mode: str = "standard") -> tuple[str, int, bool]:
    pats = list(_FILLER_STD_PATTERNS)
    if filler_mode == "aggressive":
        pats.extend(_FILLER_AGG_PATTERNS)
    cleaned = str(text or "")
    hits = 0
    for pat in pats:
        def _repl(_m: re.Match[str]) -> str:
            nonlocal hits
            hits += 1
            return " "
        cleaned = pat.sub(_repl, cleaned)

    def _st_repl(m: re.Match[str]) -> str:
        nonlocal hits
        hits += 1
        return m.group(1)
    cleaned = _STUTTER_RE.sub(_st_repl, cleaned)
    cleaned = re.sub(r"\s+([,\.\!\?;:])", r"\1", cleaned)
    cleaned = re.sub(r"([,\.\!\?;:])\s*,+", r"\1", cleaned)
    cleaned = re.sub(r"^[\s,;:–—-]+", "", cleaned)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    if cleaned and cleaned[0].islower() and (text or "").lstrip()[:1].isupper():
        cleaned = cleaned[0].upper() + cleaned[1:]
    has_substance = bool(re.search(r"[A-Za-z0-9\u4e00-\u9fff]", cleaned))
    return (cleaned if has_substance else ""), hits, ((not has_substance) and hits > 0)


def parse_source_segments_offline(
    source_text: str,
    *,
    remove_fillers: bool = False,
    filler_mode: str = "standard",
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Parse SRT / WebVTT / Chapters / Script into timed segments for offline karaoke rendering."""
    raw = (source_text or "").lstrip("\ufeff").strip()
    if not raw:
        raise ValueError("Input subtitle/script text is empty.")

    entries: list[tuple[float | None, float | None, str, list[dict[str, Any]], str]] = []
    word_bridge_report: dict[str, Any] | None = None
    whisper_parsed = parse_whisper_word_json_offline(raw)
    if whisper_parsed is not None:
        word_bridge_report = whisper_parsed["word_bridge_report"]
        entries = [(s["start"], s["end"], s["text"], s.get("words") or [], s.get("speaker") or "") for s in whisper_parsed["segments"]]
    else:
        blocks = re.split(r"\r?\n\s*\r?\n", raw)
        srt_hits: list[tuple[float, float, str]] = []
        for blk in blocks:
            lines = [ln.strip() for ln in blk.splitlines() if ln.strip()]
            if not lines or lines[0].upper().startswith("WEBVTT"):
                continue
            t_idx = -1
            st_s, en_s = 0.0, 0.0
            for i, ln in enumerate(lines[:3]):
                m = _SRT_TIME_RE.search(ln)
                if m:
                    st_s = _hms_to_sec(int(m["sh"]), int(m["sm"]), int(m["ss"]), m["sms"])
                    en_s = _hms_to_sec(int(m["eh"]), int(m["em"]), int(m["es"]), m["ems"])
                    t_idx = i
                    break
                m2 = _VTT_SHORT_RE.search(ln)
                if m2:
                    st_s = _hms_to_sec(0, int(m2["sm"]), int(m2["ss"]), m2["sms"])
                    en_s = _hms_to_sec(0, int(m2["em"]), int(m2["es"]), m2["ems"])
                    t_idx = i
                    break
            if t_idx >= 0 and en_s > st_s:
                body = _TAG_RE.sub("", " ".join(lines[t_idx + 1 :])).strip()
                if body:
                    srt_hits.append((st_s, en_s, body))

        if srt_hits:
            entries = [(s, e, t, [], "") for s, e, t in srt_hits]
        else:
            chap_hits: list[tuple[float, str]] = []
            for ln in raw.splitlines():
                m = _CHAPTER_RE.match(ln)
                if m:
                    chap_hits.append((_hms_to_sec(int(m["h"] or 0), int(m["m"]), int(m["s"])), m["txt"].strip()))
            if len(chap_hits) >= 2:
                for i, (st, txt) in enumerate(chap_hits):
                    en = chap_hits[i + 1][0] if i + 1 < len(chap_hits) and chap_hits[i + 1][0] > st else st + 4.0
                    entries.append((st, en, txt, [], ""))
            else:
                for ln in raw.splitlines():
                    clean = ln.strip()
                    if clean and not clean.startswith("#"):
                        entries.append((None, None, clean, [], ""))

    segments: list[dict[str, Any]] = []
    cursor = 0.0
    total_filler_hits = 0
    dropped_pure = 0

    for idx, (st, en, txt, native_w, spk) in enumerate(entries):
        cleaned_txt = _META_TAG_RE.sub("", txt).strip()
        if not cleaned_txt and not native_w:
            continue
        if remove_fillers:
            cleaned_txt, hits, is_pure = _scrub_fillers_offline(cleaned_txt, filler_mode=filler_mode)
            total_filler_hits += hits
            if is_pure:
                dropped_pure += 1
                continue
            if not cleaned_txt:
                continue
            if native_w:
                native_w = _filter_native_words_offline(native_w, filler_mode=filler_mode)

        if st is not None and en is not None and en > st:
            seg_start = cursor if remove_fillers and dropped_pure > 0 else st
            dur = round(max(0.35, en - st), 4)
        else:
            seg_start = cursor
            w_cnt = max(1, len(cleaned_txt.split()))
            dur = round(max(1.8, min(7.5, w_cnt / 2.6 + 0.8)), 4)

        seg_item: dict[str, Any] = {
            "shot_id": f"S{len(segments) + 1:02d}",
            "video_start_sec": round(seg_start, 4),
            "source_start_sec": round(st, 4) if st is not None else round(seg_start, 4),
            "duration_sec": dur,
            "dialogue": cleaned_txt,
            "speaker": spk,
        }
        if native_w:
            seg_item["native_words"] = native_w
        segments.append(seg_item)
        cursor = seg_start + dur

    if not segments:
        raise ValueError("No non-empty dialogue segments found for karaoke generation.")

    return segments, {
        "remove_fillers": bool(remove_fillers),
        "filler_mode": filler_mode,
        "total_filler_hits": total_filler_hits,
        "removed_pure_filler_cues": dropped_pure,
        "word_bridge_report": word_bridge_report,
    }


def _detect_cjk_segments_offline(segments: list[dict[str, Any]]) -> bool:
    for seg in segments:
        if re.search(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", str(seg.get("dialogue") or "")):
            return True
        for nw in (seg.get("native_words") or []):
            if re.search(r"[\u4e00-\u9fff\u3040-\u30ff\uac00-\ud7af]", str(nw.get("word") or "")):
                return True
    return False


# Compact 5x7 uppercase bitmap font for pure-stdlib DaVinci Resolve .drfx PNG thumbnails (zero external deps)
_THUMB_FONT_5X7: dict[str, tuple[int, ...]] = {
    "A": (0x0E, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "B": (0x1E, 0x11, 0x11, 0x1E, 0x11, 0x11, 0x1E),
    "C": (0x0E, 0x11, 0x10, 0x10, 0x10, 0x11, 0x0E),
    "D": (0x1C, 0x12, 0x11, 0x11, 0x11, 0x12, 0x1C),
    "E": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x1F),
    "F": (0x1F, 0x10, 0x10, 0x1E, 0x10, 0x10, 0x10),
    "G": (0x0E, 0x11, 0x10, 0x17, 0x11, 0x11, 0x0F),
    "H": (0x11, 0x11, 0x11, 0x1F, 0x11, 0x11, 0x11),
    "I": (0x0E, 0x04, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "J": (0x07, 0x02, 0x02, 0x02, 0x12, 0x12, 0x0C),
    "K": (0x11, 0x12, 0x14, 0x18, 0x14, 0x12, 0x11),
    "L": (0x10, 0x10, 0x10, 0x10, 0x10, 0x10, 0x1F),
    "M": (0x11, 0x1B, 0x15, 0x15, 0x11, 0x11, 0x11),
    "N": (0x11, 0x19, 0x15, 0x13, 0x11, 0x11, 0x11),
    "O": (0x0E, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "P": (0x1E, 0x11, 0x11, 0x1E, 0x10, 0x10, 0x10),
    "Q": (0x0E, 0x11, 0x11, 0x11, 0x15, 0x12, 0x0D),
    "R": (0x1E, 0x11, 0x11, 0x1E, 0x14, 0x12, 0x11),
    "S": (0x0F, 0x10, 0x10, 0x0E, 0x01, 0x01, 0x1E),
    "T": (0x1F, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "U": (0x11, 0x11, 0x11, 0x11, 0x11, 0x11, 0x0E),
    "V": (0x11, 0x11, 0x11, 0x11, 0x11, 0x0A, 0x04),
    "W": (0x11, 0x11, 0x11, 0x15, 0x15, 0x1B, 0x11),
    "X": (0x11, 0x11, 0x0A, 0x04, 0x0A, 0x11, 0x11),
    "Y": (0x11, 0x11, 0x0A, 0x04, 0x04, 0x04, 0x04),
    "Z": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x10, 0x1F),
    "0": (0x0E, 0x11, 0x13, 0x15, 0x19, 0x11, 0x0E),
    "1": (0x04, 0x0C, 0x04, 0x04, 0x04, 0x04, 0x0E),
    "2": (0x0E, 0x11, 0x01, 0x06, 0x08, 0x10, 0x1F),
    "3": (0x1E, 0x01, 0x01, 0x0E, 0x01, 0x01, 0x1E),
    "4": (0x02, 0x06, 0x0A, 0x12, 0x1F, 0x02, 0x02),
    "5": (0x1F, 0x10, 0x1E, 0x01, 0x01, 0x11, 0x0E),
    "6": (0x0E, 0x10, 0x10, 0x1E, 0x11, 0x11, 0x0E),
    "7": (0x1F, 0x01, 0x02, 0x04, 0x08, 0x08, 0x08),
    "8": (0x0E, 0x11, 0x11, 0x0E, 0x11, 0x11, 0x0E),
    "9": (0x0E, 0x11, 0x11, 0x0F, 0x01, 0x02, 0x0C),
    "-": (0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00),
    ".": (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C),
    "/": (0x01, 0x02, 0x02, 0x04, 0x08, 0x08, 0x10),
    ":": (0x00, 0x0C, 0x0C, 0x00, 0x0C, 0x0C, 0x00),
    "|": (0x04, 0x04, 0x04, 0x04, 0x04, 0x04, 0x04),
    "+": (0x00, 0x04, 0x04, 0x1F, 0x04, 0x04, 0x00),
    " ": (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),
}


def _encode_png_rgb(width: int, height: int, buf: bytearray) -> bytes:
    """Pure-stdlib deterministic lossless RGB PNG encoder."""
    import struct as _struct
    import zlib as _zlib

    def _chunk(ctype: bytes, data: bytes) -> bytes:
        c = ctype + data
        return _struct.pack(">I", len(data)) + c + _struct.pack(">I", _zlib.crc32(c) & 0xFFFFFFFF)

    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw.extend(buf[y * stride : (y + 1) * stride])
    ihdr = _struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = _zlib.compress(bytes(raw), level=9)
    return b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", idat) + _chunk(b"IEND", b"")


def _render_drfx_thumbnail_png(
    *,
    index_tag: str,
    title_text: str,
    preset_label: str,
    primary_rgb: tuple[float, float, float],
    pill_rgb: tuple[float, float, float],
    enable_pill_bg: bool,
    horizontal_align: int,
    y_pos: float,
) -> bytes:
    """Render a crisp 320x180 anodized darkroom preview PNG thumbnail embedded alongside each Resolve .setting."""
    w, h = 320, 180
    buf = bytearray(w * h * 3)

    def _rect(x0: int, y0: int, x1: int, y1: int, col: tuple[int, int, int]) -> None:
        r, g, b = col
        xa, xb = max(0, x0), min(w, x1)
        ya, yb = max(0, y0), min(h, y1)
        row = bytes((r, g, b)) * max(0, xb - xa)
        for yy in range(ya, yb):
            s = (yy * w + xa) * 3
            buf[s : s + len(row)] = row

    def _stroke_rect(x0: int, y0: int, x1: int, y1: int, col: tuple[int, int, int]) -> None:
        _rect(x0, y0, x1, y0 + 1, col)
        _rect(x0, y1 - 1, x1, y1, col)
        _rect(x0, y0, x0 + 1, y1, col)
        _rect(x1 - 1, y0, x1, y1, col)

    def _draw_text(txt: str, x: int, y: int, scale: int, col: tuple[int, int, int]) -> None:
        cx = x
        for ch in txt.upper():
            glyph = _THUMB_FONT_5X7.get(ch, _THUMB_FONT_5X7[" "])
            for gy, bits in enumerate(glyph):
                for gx in range(5):
                    if bits & (1 << (4 - gx)):
                        _rect(cx + gx * scale, y + gy * scale, cx + (gx + 1) * scale, y + (gy + 1) * scale, col)
            cx += 6 * scale

    for yy in range(h):
        base_v = 11 + int((yy / h) * 8)
        row = bytes((base_v, base_v + 1, base_v + 4)) * w
        buf[yy * w * 3 : (yy + 1) * w * 3] = row

    _stroke_rect(0, 0, w, h, (38, 42, 54))
    _rect(10, 28, w - 10, h - 24, (15, 17, 22))
    _stroke_rect(10, 28, w - 10, h - 24, (30, 34, 44))

    _draw_text(f"INLUX {index_tag}", 12, 10, 1, (195, 202, 214))
    pl = preset_label[:22]
    _draw_text(pl, w - 12 - len(pl) * 6, 10, 1, (120, 130, 148))

    fg = (max(40, min(255, int(primary_rgb[0] * 255))), max(40, min(255, int(primary_rgb[1] * 255))), max(40, min(255, int(primary_rgb[2] * 255))))
    bg = (max(14, min(255, int(pill_rgb[0] * 255))), max(16, min(255, int(pill_rgb[1] * 255))), max(20, min(255, int(pill_rgb[2] * 255))))
    disp = re.sub(r"[^A-Za-z0-9 \-./:|+]", "", title_text).strip()[:20] or "SILICONCRAFT"
    scale = 2 if len(disp) <= 17 else 1
    tw = len(disp) * 6 * scale
    th = 7 * scale
    cy = int(142 - max(0.08, min(0.88, y_pos)) * 100)
    ty = max(44, min(128, cy - th // 2))
    tx = 24 if horizontal_align == 1 else max(18, (w - tw) // 2)

    if enable_pill_bg:
        px0 = max(16, tx - 10)
        px1 = min(w - 16, tx + tw + 10)
        py0 = max(34, ty - 8)
        py1 = min(h - 30, ty + th + 8)
        _rect(px0, py0, px1, py1, bg)
        _stroke_rect(px0, py0, px1, py1, (70, 78, 96))

    _draw_text(disp, tx + 1, ty + 1, scale, (4, 5, 7))
    _draw_text(disp, tx, ty, scale, fg)

    _rect(12, h - 14, w - 12, h - 10, (24, 28, 36))
    _rect(12, h - 14, 54, h - 10, (74, 222, 128))
    _rect(56, h - 14, w - 56, h - 10, (82, 92, 110))
    _rect(w - 54, h - 14, w - 12, h - 10, (74, 222, 128))
    return _encode_png_rgb(w, h, buf)


def _anim_curve_lua(
    curve_name: str,
    *,
    offset: float = 0.0,
    scale: float = 1.0,
    ease_in: str = "Cubic",
    ease_out: str = "Cubic",
    time_scale: float = 1.0,
    mirror: int = 0,
    in_end: float = 0.14,
    out_start: float = 0.86,
    overshoot: float = 0.0,
    color_rgb: tuple[int, int, int] = (225, 0, 225),
) -> str:
    """Emit a canonical DaVinci Resolve Fusion `LUTLookup` (`AnimCurves`) duration-adaptive trapezoidal In-Hold-Out modifier.

    Uses `Curve = "Custom"` + 4/5-point `LUTBezier` (`[0.00]=0 -> [in_end]=1 -> [out_start]=1 -> [1.00]=0`)
    with `TimeScale = 1.0` and `Mirror = 0`, guaranteeing smooth intro, rock-solid 1.0 mid-clip hold across
    t in [0.14..0.86], and smooth symmetrical outro on ANY Resolve timeline clip duration (1.5s to 30s+).
    """
    r, g, b = color_rgb
    lookup_name = f"{curve_name}Lookup"
    if overshoot > 0.0:
        peak_t = round(in_end * 0.65, 4)
        peak_v = round(1.0 + overshoot, 4)
        spline_rows = (
            f"          [0.00] = {{ 0.0000, RH = {{ {peak_t * 0.45:.4f}, 0.0000 }}, Flags = {{ Linear = false }} }},\n"
            f"          [{peak_t:.2f}] = {{ {peak_v:.4f}, LH = {{ {peak_t * 0.72:.4f}, {peak_v:.4f} }}, RH = {{ {(peak_t + in_end) * 0.5:.4f}, {peak_v:.4f} }} }},\n"
            f"          [{in_end:.2f}] = {{ 1.0000, LH = {{ {(peak_t + in_end) * 0.5:.4f}, 1.0000 }}, RH = {{ {(in_end + out_start) * 0.4:.4f}, 1.0000 }} }},\n"
            f"          [{out_start:.2f}] = {{ 1.0000, LH = {{ {(in_end + out_start) * 0.6:.4f}, 1.0000 }}, RH = {{ {out_start + (1.0 - out_start) * 0.40:.4f}, 1.0000 }} }},\n"
            f"          [1.00] = {{ 0.0000, LH = {{ {1.0 - (1.0 - out_start) * 0.40:.4f}, 0.0000 }} }},\n"
        )
    else:
        spline_rows = (
            f"          [0.00] = {{ 0.0000, RH = {{ {in_end * 0.40:.4f}, 0.0000 }}, Flags = {{ Linear = false }} }},\n"
            f"          [{in_end:.2f}] = {{ 1.0000, LH = {{ {in_end * 0.60:.4f}, 1.0000 }}, RH = {{ {(in_end + out_start) * 0.4:.4f}, 1.0000 }} }},\n"
            f"          [{out_start:.2f}] = {{ 1.0000, LH = {{ {(in_end + out_start) * 0.6:.4f}, 1.0000 }}, RH = {{ {out_start + (1.0 - out_start) * 0.40:.4f}, 1.0000 }} }},\n"
            f"          [1.00] = {{ 0.0000, LH = {{ {1.0 - (1.0 - out_start) * 0.40:.4f}, 0.0000 }} }},\n"
        )
    return (
        f"    {curve_name} = LUTLookup {{\n"
        "      CtrlWZoom = false,\n"
        "      NameSet = true,\n"
        "      Inputs = {\n"
        '        Source = Input { Value = FuID { "Duration" }, },\n'
        '        Curve = Input { Value = FuID { "Custom" }, },\n'
        f'        Lookup = Input {{ SourceOp = "{lookup_name}", Source = "Value", }},\n'
        f"        Scale = Input {{ Value = {scale:.4f}, }},\n"
        f"        Offset = Input {{ Value = {offset:.4f}, }},\n"
        f"        TimeScale = Input {{ Value = {time_scale:.4f}, }},\n"
        f"        Mirror = Input {{ Value = {int(mirror)}, }},\n"
        "      },\n"
        "    },\n"
        f"    {lookup_name} = LUTBezier {{\n"
        "      KeyColorSplines = {\n"
        "        [0] = {\n"
        + spline_rows
        + "        },\n"
        "      },\n"
        f"      SplineColor = {{ Red = {r}, Green = {g}, Blue = {b} }},\n"
        "    },\n"
    )

def build_resolve_text_plus_setting(
    *,
    style_name: str = "SiliconCraft_Bold_Caption",
    width: int = 3840,
    height: int = 2160,
    font_family: str = "Arial",
    y_pos: float | None = None,
    primary_rgb: tuple[float, float, float] = (1.0, 1.0, 1.0),
    enable_pill_bg: bool = False,
    pill_rgb: tuple[float, float, float] = (0.05, 0.06, 0.08),
    horizontal_align: int = 3,
    default_text: str = "INLUX SiliconCraft Editable Text+ Caption",
    anim_preset: str = "pop_elastic",
) -> str:
    """Emit a 100% native DaVinci Resolve Fusion duration-adaptive bidirectional `.setting` title macro (v4.3)."""
    safe_name = re.sub(r"[^A-Za-z0-9_]", "_", style_name) or "SiliconCraft_Bold_Caption"
    safe_text = str(default_text).replace("\\", "\\\\").replace('"', '\\"')
    safe_font = str(font_family).replace("\\", "\\\\").replace('"', '\\"') or "Arial"
    is_vertical = height > width
    eff_y = y_pos if y_pos is not None else (0.28 if is_vertical else 0.14)
    eff_x = 0.10 if horizontal_align == 1 else 0.50
    font_size = 0.056 if is_vertical else 0.050
    r1, g1, b1 = primary_rgb
    pr, pg, pb = pill_rgb

    scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.78, 0.22, "Back", "Cubic", 5.0
    dx_offset, dy_offset = 0.0, 0.0
    motion_blur_default = 1
    extra_tp_inputs = ""
    extra_curves = ""

    if anim_preset == "cinema_drift":
        scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.95, 0.05, "Cubic", "Cubic", 3.0
        extra_tp_inputs = '            CharacterSpacing = Input { SourceOp = "AnimTrackCurve", Source = "Value", },\n'
        extra_curves = _anim_curve_lua("AnimTrackCurve", offset=-0.02, scale=0.06, ease_in="Quad", ease_out="Quad", time_scale=1.0, mirror=0, in_end=0.18, out_start=0.82, color_rgb=(80, 190, 255))
        motion_blur_default = 0
    elif anim_preset == "slide_up_pill":
        scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.94, 0.06, "Cubic", "Cubic", 4.5
        dy_offset = -0.055
    elif anim_preset == "lowerthird_sweep":
        scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.98, 0.02, "Expo", "Cubic", 4.5
        dx_offset = -0.085
    elif anim_preset == "chapter_reveal":
        scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.90, 0.10, "Expo", "Cubic", 3.8
        extra_tp_inputs = '            CharacterSpacing = Input { SourceOp = "AnimTrackCurve", Source = "Value", },\n'
        extra_curves = _anim_curve_lua("AnimTrackCurve", offset=0.14, scale=-0.12, ease_in="Cubic", ease_out="Cubic", time_scale=1.0, mirror=0, in_end=0.15, out_start=0.85, color_rgb=(80, 190, 255))
    elif anim_preset == "cjk_gentle_fade":
        scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.97, 0.03, "Quad", "Quad", 4.8
        dy_offset = -0.020
        motion_blur_default = 0
    elif anim_preset == "ticker_slide":
        scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.97, 0.03, "Cubic", "Cubic", 5.2
        dx_offset = -0.140
    elif anim_preset == "quote_punch":
        scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.80, 0.20, "Back", "Cubic", 4.6
    elif anim_preset == "write_on":
        scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.98, 0.02, "Quad", "Quad", 4.0
        extra_tp_inputs = '            End = Input { SourceOp = "AnimWriteOnCurve", Source = "Value", },\n'
        extra_curves = _anim_curve_lua("AnimWriteOnCurve", offset=0.0, scale=1.0, ease_in="Quad", ease_out="Quad", time_scale=1.0, mirror=0, in_end=0.18, out_start=0.86, color_rgb=(16, 185, 129))
        motion_blur_default = 0
    elif anim_preset == "hud_snap":
        scale_offset, scale_delta, scale_ease_in, scale_ease_out, time_scale = 0.94, 0.06, "Back", "Quad", 5.5
        dx_offset = 0.045

    has_xy_motion = (dx_offset != 0.0) or (dy_offset != 0.0)

    pill_block = (
        "            Enabled4 = Input { Value = 1, },\n"
        '            Name4 = Input { Value = "Background Pill", },\n'
        "            ElementShape4 = Input { Value = 3, },\n"
        "            Level4 = Input { Value = 1, },\n"
        "            ExtendHorizontal4 = Input { Value = 0.35, },\n"
        "            ExtendVertical4 = Input { Value = 0.22, },\n"
        "            Round4 = Input { Value = 0.45, },\n"
        f"            Red4 = Input {{ Value = {pr:.2f}, }},\n"
        f"            Green4 = Input {{ Value = {pg:.2f}, }},\n"
        f"            Blue4 = Input {{ Value = {pb:.2f}, }},\n"
        "            Alpha4 = Input { Value = 0.90, },\n"
        if enable_pill_bg
        else ""
    )

    xy_curves_block = ""
    transform_center_line = ""
    if has_xy_motion:
        x_inp = (
            '        X = Input { SourceOp = "AnimXCurve", Source = "Value", },\n'
            if dx_offset != 0.0
            else "        X = Input { Value = 0.5000, },\n"
        )
        y_inp = (
            '        Y = Input { SourceOp = "AnimYCurve", Source = "Value", },\n'
            if dy_offset != 0.0
            else "        Y = Input { Value = 0.5000, },\n"
        )
        if dx_offset != 0.0:
            xy_curves_block += _anim_curve_lua(
                "AnimXCurve", offset=0.5 + dx_offset, scale=-dx_offset,
                ease_in=scale_ease_in, ease_out=scale_ease_out, time_scale=1.0, mirror=0, in_end=0.14, out_start=0.86, color_rgb=(240, 80, 80),
            )
        if dy_offset != 0.0:
            xy_curves_block += _anim_curve_lua(
                "AnimYCurve", offset=0.5 + dy_offset, scale=-dy_offset,
                ease_in=scale_ease_in, ease_out=scale_ease_out, time_scale=1.0, mirror=0, in_end=0.14, out_start=0.86, color_rgb=(80, 220, 120),
            )
        xy_curves_block += (
            "    AnimMovePath = XYPath {\n"
            "      ShowHandles = false,\n"
            "      CtrlWZoom = false,\n"
            "      Inputs = {\n"
            + x_inp
            + y_inp
            + "      },\n"
            "    },\n"
        )
        transform_center_line = '            Center = Input { SourceOp = "AnimMovePath", Source = "Value", },\n'

    curves_block = (
        _anim_curve_lua(
            "AnimScaleCurve", offset=scale_offset, scale=scale_delta,
            ease_in=scale_ease_in, ease_out=scale_ease_out, time_scale=1.0, mirror=0,
            in_end=0.14, out_start=0.86, overshoot=(0.18 if scale_ease_in == "Back" else 0.0), color_rgb=(225, 0, 225),
        )
        + _anim_curve_lua(
            "AnimFadeCurve", offset=0.0, scale=1.0,
            ease_in="Cubic", ease_out="Cubic", time_scale=1.0, mirror=0, in_end=0.12, out_start=0.88, color_rgb=(250, 190, 40),
        )
        + xy_curves_block
        + extra_curves
    )

    return (
        "{\n"
        "  Tools = ordered() {\n"
        f"    {safe_name} = MacroOperator {{\n"
        "      Inputs = ordered() {\n"
        '        Input1 = InstanceInput { SourceOp = "CaptionTextPlus", Source = "StyledText", Name = "Caption Text", },\n'
        '        Input2 = InstanceInput { SourceOp = "CaptionTextPlus", Source = "Font", ControlGroup = 1, },\n'
        '        Input3 = InstanceInput { SourceOp = "CaptionTextPlus", Source = "Style", ControlGroup = 1, },\n'
        f'        Input4 = InstanceInput {{ SourceOp = "CaptionTextPlus", Source = "Size", Default = {font_size:.3f}, }},\n'
        '        Input5 = InstanceInput { SourceOp = "CaptionTextPlus", Source = "Center", Name = "Safe-Zone Position", },\n'
        f'        Input6 = InstanceInput {{ SourceOp = "CaptionTextPlus", Source = "Red1", Name = "Text Color", ControlGroup = 2, Default = {r1:.2f}, }},\n'
        f'        Input7 = InstanceInput {{ SourceOp = "CaptionTextPlus", Source = "Green1", ControlGroup = 2, Default = {g1:.2f}, }},\n'
        f'        Input8 = InstanceInput {{ SourceOp = "CaptionTextPlus", Source = "Blue1", ControlGroup = 2, Default = {b1:.2f}, }},\n'
        '        Input9 = InstanceInput { SourceOp = "CaptionTextPlus", Source = "Thickness2", Name = "Stroke Width", Default = 0.07, },\n'
        '        Input10 = InstanceInput { SourceOp = "CaptionTextPlus", Source = "Opacity3", Name = "Drop Shadow Opacity", Default = 0.72, },\n'
        f'        Input11 = InstanceInput {{ SourceOp = "AnimTransform", Source = "MotionBlur", Name = "Motion Blur", Default = {motion_blur_default}, }},\n'
        f'        Input12 = InstanceInput {{ SourceOp = "AnimFadeCurve", Source = "TimeScale", Name = "Anim Timing Scale", Default = 1.00, }},\n'
        "      },\n"
        "      Outputs = {\n"
        '        MainOutput1 = InstanceOutput { SourceOp = "AnimFadeMerge", Source = "Output", },\n'
        "      },\n"
        "      ViewInfo = GroupInfo { Pos = { 0, 0 } },\n"
        "      Tools = ordered() {\n"
        "        TransparentBG = Background {\n"
        "          CtrlWZoom = false,\n"
        "          NameSet = true,\n"
        "          Inputs = {\n"
        f"            Width = Input {{ Value = {int(width)}, }},\n"
        f"            Height = Input {{ Value = {int(height)}, }},\n"
        "            UseFrameFormatSettings = Input { Value = 1, },\n"
        "            TopLeftRed = Input { Value = 0.0, },\n"
        "            TopLeftGreen = Input { Value = 0.0, },\n"
        "            TopLeftBlue = Input { Value = 0.0, },\n"
        "            TopLeftAlpha = Input { Value = 0.0, },\n"
        "          },\n"
        "          ViewInfo = OperatorInfo { Pos = { 110, 115 } },\n"
        "        },\n"
        "        CaptionTextPlus = TextPlus {\n"
        "          CtrlWZoom = false,\n"
        "          NameSet = true,\n"
        "          Inputs = {\n"
        f"            Width = Input {{ Value = {int(width)}, }},\n"
        f"            Height = Input {{ Value = {int(height)}, }},\n"
        "            UseFrameFormatSettings = Input { Value = 1, },\n"
        f"            Center = Input {{ Value = {{ {eff_x:.2f}, {eff_y:.2f} }}, }},\n"
        f'            StyledText = Input {{ Value = "{safe_text}", }},\n'
        f'            Font = Input {{ Value = "{safe_font}", }},\n'
        '            Style = Input { Value = "Bold", },\n'
        f"            Size = Input {{ Value = {font_size:.3f}, }},\n"
        "            Enabled1 = Input { Value = 1, },\n"
        f"            Red1 = Input {{ Value = {r1:.2f}, }},\n"
        f"            Green1 = Input {{ Value = {g1:.2f}, }},\n"
        f"            Blue1 = Input {{ Value = {b1:.2f}, }},\n"
        "            Opacity1 = Input { Value = 1.00, },\n"
        "            Alpha1 = Input { Value = 1.00, },\n"
        "            Enabled2 = Input { Value = 1, },\n"
        '            Name2 = Input { Value = "Black Outline", },\n'
        "            ElementShape2 = Input { Value = 2, },\n"
        "            Thickness2 = Input { Value = 0.07, },\n"
        "            Red2 = Input { Value = 0.04, },\n"
        "            Green2 = Input { Value = 0.05, },\n"
        "            Blue2 = Input { Value = 0.07, },\n"
        "            Alpha2 = Input { Value = 0.94, },\n"
        "            Enabled3 = Input { Value = 1, },\n"
        '            Name3 = Input { Value = "Native Drop Shadow", },\n'
        "            Opacity3 = Input { Value = 0.72, },\n"
        "            Red3 = Input { Value = 0.00, },\n"
        "            Green3 = Input { Value = 0.00, },\n"
        "            Blue3 = Input { Value = 0.00, },\n"
        "            SoftnessX3 = Input { Value = 2.50, },\n"
        "            SoftnessY3 = Input { Value = 2.50, },\n"
        "            Offset3 = Input { Value = { 0.004, -0.006 }, },\n"
        + pill_block
        + extra_tp_inputs
        + f"            HorizontalJustificationNew = Input {{ Value = {int(horizontal_align)}, }},\n"
        "            VerticalJustificationNew = Input { Value = 3, },\n"
        "          },\n"
        "          ViewInfo = OperatorInfo { Pos = { 110, 49.5 } },\n"
        "        },\n"
        "        AnimTransform = Transform {\n"
        "          CtrlWZoom = false,\n"
        "          NameSet = true,\n"
        "          Inputs = {\n"
        '            Input = Input { SourceOp = "CaptionTextPlus", Source = "Output", },\n'
        + transform_center_line
        + '            Size = Input { SourceOp = "AnimScaleCurve", Source = "Value", },\n'
        f"            MotionBlur = Input {{ Value = {motion_blur_default}, }},\n"
        "            Quality = Input { Value = 4, },\n"
        "            ShutterAngle = Input { Value = 180, },\n"
        "          },\n"
        "          ViewInfo = OperatorInfo { Pos = { 260, 49.5 } },\n"
        "        },\n"
        "        AnimFadeMerge = Merge {\n"
        "          CtrlWZoom = false,\n"
        "          NameSet = true,\n"
        "          Inputs = {\n"
        '            Background = Input { SourceOp = "TransparentBG", Source = "Output", },\n'
        '            Foreground = Input { SourceOp = "AnimTransform", Source = "Output", },\n'
        '            Blend = Input { SourceOp = "AnimFadeCurve", Source = "Value", },\n'
        "            PerformDepthMerge = Input { Value = 0, },\n"
        "          },\n"
        "          ViewInfo = OperatorInfo { Pos = { 410, 49.5 } },\n"
        "        },\n"
        "      },\n"
        "    },\n"
        + curves_block
        + "  },\n"
        f'  ActiveTool = "{safe_name}",\n'
        "}\n"
    )


def _eval_trapezoid_lut_points(txt: str) -> dict[str, Any]:
    """Parse KeyColorSplines control knots from LUTBezier blocks and mathematically verify In-Hold-Out plateau."""
    blocks = re.findall(r"KeyColorSplines\s*=\s*\{\s*\[0\]\s*=\s*\{(.*?)\}\s*,\s*\}", txt, flags=re.S)
    if not blocks:
        return {"ok": False, "reason": "no_lutbezier_blocks"}
    for blk in blocks:
        pts = [(float(m.group(1)), float(m.group(2))) for m in re.finditer(r"\[([0-9.]+)\]\s*=\s*\{\s*(-?[0-9.]+)", blk)]
        if len(pts) < 4:
            return {"ok": False, "reason": f"expected_ge4_trapezoid_knots_got_{len(pts)}"}
        pts.sort(key=lambda x: x[0])
        # Verify start=0.0 -> hold plateau ~1.0 across middle -> end=0.0
        if abs(pts[0][0] - 0.0) > 0.01 or abs(pts[0][1] - 0.0) > 0.01:
            return {"ok": False, "reason": f"bad_start_knot_{pts[0]}"}
        if abs(pts[-1][0] - 1.0) > 0.01 or abs(pts[-1][1] - 0.0) > 0.01:
            return {"ok": False, "reason": f"bad_end_knot_{pts[-1]}"}
        # Last two interior knots must form rock-solid 1.0 hold plateau across >= 55% of clip
        hold_a, hold_b = pts[-3], pts[-2]
        if abs(hold_a[1] - 1.0) > 0.01 or abs(hold_b[1] - 1.0) > 0.01 or (hold_b[0] - hold_a[0]) < 0.55:
            return {"ok": False, "reason": f"missing_mid_hold_plateau_{pts}"}
    return {"ok": True, "blocks_verified": len(blocks)}


def validate_resolve_drfx_bytes(raw_bytes: bytes) -> dict[str, Any]:
    """Deterministic Fusion Lua `.setting` AST, trapezoidal In-Hold-Out AnimCurves, zero-ghosting & PNG thumbnail validator."""
    errors: list[str] = []
    templates_checked: list[str] = []
    animated_count = 0
    thumbnails_matched = 0
    trapezoid_verified = 0
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            all_names = set(zf.namelist())
            names = [n for n in zf.namelist() if n.endswith(".setting")]
            if not names:
                errors.append("No .setting templates found inside .drfx archive.")
            for name in names:
                templates_checked.append(name)
                txt = zf.read(name).decode("utf-8")
                if not name.startswith("Edit/Titles/"):
                    errors.append(f"{name}: path must start with Edit/Titles/ for Resolve auto-install.")
                thumb_name = name[:-8] + ".png"
                if thumb_name not in all_names:
                    errors.append(f"{name}: missing paired Effects Library PNG thumbnail '{thumb_name}'")
                else:
                    png_raw = zf.read(thumb_name)
                    if not png_raw.startswith(b"\x89PNG\r\n\x1a\n") or len(png_raw) < 200:
                        errors.append(f"{name}: invalid PNG thumbnail '{thumb_name}'")
                    else:
                        thumbnails_matched += 1
                depth = 0
                in_str = False
                esc = False
                for ch in txt:
                    if esc:
                        esc = False
                        continue
                    if ch == "\\":
                        esc = True
                        continue
                    if ch == '"':
                        in_str = not in_str
                        continue
                    if not in_str:
                        if ch == "{":
                            depth += 1
                        elif ch == "}":
                            depth -= 1
                            if depth < 0:
                                errors.append(f"{name}: unbalanced closing brace '}}'")
                                break
                if in_str or depth != 0:
                    errors.append(f"{name}: unbalanced Fusion table syntax (brace_depth={depth}, open_str={in_str})")
                for req_op in ("MacroOperator", "TextPlus", "Transform", "Merge", "Background"):
                    if req_op not in txt:
                        errors.append(f"{name}: missing {req_op} node")
                if (
                    "LUTLookup" in txt
                    and 'Value = FuID { "Duration" }' in txt
                    and 'Value = FuID { "Custom" }' in txt
                    and "Mirror = Input { Value = 0," in txt
                    and "Mirror = Input { Value = 1" not in txt
                ):
                    animated_count += 1
                else:
                    errors.append(f"{name}: must use trapezoidal Custom LUTLookup AnimCurves with Mirror=0 (no mid-clip flip)")
                trap = _eval_trapezoid_lut_points(txt)
                if trap["ok"]:
                    trapezoid_verified += 1
                else:
                    errors.append(f"{name}: trapezoidal hold curve failed ({trap.get('reason')})")
                if 'Opacity1 = Input { SourceOp =' in txt:
                    errors.append(f"{name}: forbidden Opacity1-only fade causes outline/shadow ghosting (must use Merge.Blend)")
                if "DropShadow {" in txt or "ofx." in txt:
                    errors.append(f"{name}: forbidden non-native DropShadow/OpenFX node found")
                if 'MainOutput1 = InstanceOutput { SourceOp = "AnimFadeMerge", Source = "Output"' not in txt:
                    errors.append(f"{name}: missing MainOutput1 wired to AnimFadeMerge.Output")
                if "ActiveTool =" not in txt:
                    errors.append(f"{name}: missing ActiveTool declaration")
                defined_ops = set(
                    re.findall(
                        r"\b([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:TextPlus|Transform|Merge|Background|XYPath|LUTLookup|LUTBezier|BezierSpline|MacroOperator|GroupOperator)\s*\{",
                        txt,
                    )
                )
                for ref in set(re.findall(r'SourceOp\s*=\s*"([^"]+)"', txt)):
                    if ref not in defined_ops:
                        errors.append(f"{name}: SourceOp '{ref}' not defined inside Tools")
    except zipfile.BadZipFile:
        errors.append("Invalid ZIP structure in .drfx binary.")
    return {
        "valid": len(errors) == 0,
        "templates_count": len(templates_checked),
        "animated_templates_count": animated_count,
        "trapezoid_hold_verified": trapezoid_verified,
        "thumbnails_matched": thumbnails_matched,
        "all_animcurves_bidirectional": (len(templates_checked) > 0 and animated_count == len(templates_checked) and trapezoid_verified == len(templates_checked)),
        "all_keyframed_bezier": (len(templates_checked) > 0 and animated_count == len(templates_checked)),
        "zero_outline_ghosting": len(errors) == 0,
        "templates": templates_checked,
        "native_textplus_only": len(errors) == 0,
        "errors": errors,
    }

def _drfx_template_specs(pack_variant: str, font_family: str) -> list[dict[str, Any]]:
    cjk_font = font_family if font_family and font_family != "Arial" else "Noto Sans TC"
    if pack_variant == "drop_2027_01":
        return [
            {"fname": "11_Kinetic_Split_4K.setting", "style": "INLUX_Kinetic_Split_4K", "w": 3840, "h": 2160, "font": font_family, "y": 0.50, "rgb": (0.98, 0.99, 1.00), "pill": True, "pill_rgb": (0.07, 0.08, 0.11), "align": 3, "text": "PART 01 // COLOR PIPELINE", "preset": "chapter_reveal", "tag": "DROP 27-01"},
            {"fname": "12_Editorial_Credits_Card.setting", "style": "INLUX_Editorial_Credits_Card", "w": 3840, "h": 2160, "font": font_family, "y": 0.46, "rgb": (0.95, 0.96, 0.98), "pill": False, "pill_rgb": (0.05, 0.06, 0.08), "align": 3, "text": "DIRECTED & GRADED LOCALLY", "preset": "cinema_drift", "tag": "DROP 27-01"},
            {"fname": "13_Social_CTA_Badge_9x16.setting", "style": "INLUX_Social_CTA_Badge_9x16", "w": 1080, "h": 1920, "font": font_family, "y": 0.22, "rgb": (0.98, 0.80, 0.08), "pill": True, "pill_rgb": (0.06, 0.07, 0.09), "align": 3, "text": "SAVE THIS WORKFLOW", "preset": "slide_up_pill", "tag": "DROP 27-01"},
            {"fname": "14_Data_Metric_Callout_4K.setting", "style": "INLUX_Data_Metric_Callout_4K", "w": 3840, "h": 2160, "font": font_family, "y": 0.82, "rgb": (0.20, 0.83, 0.60), "pill": True, "pill_rgb": (0.05, 0.07, 0.08), "align": 1, "text": "13.34S WARM | 96GB UNIFIED", "preset": "hud_snap", "tag": "DROP 27-01"},
            {"fname": "15_Letterbox_Slate_4K.setting", "style": "INLUX_Letterbox_Slate_4K", "w": 3840, "h": 2160, "font": font_family, "y": 0.14, "rgb": (0.96, 0.97, 0.99), "pill": True, "pill_rgb": (0.04, 0.05, 0.06), "align": 1, "text": "REEL 01 - 24FPS BT.709", "preset": "write_on", "tag": "DROP 27-01"},
        ]
    if pack_variant == "drop_2026_12":
        return [
            {"fname": "11_Doc_Location_Tag_4K.setting", "style": "INLUX_Doc_Location_Tag_4K", "w": 3840, "h": 2160, "font": font_family, "y": 0.15, "rgb": (0.96, 0.97, 0.99), "pill": True, "pill_rgb": (0.06, 0.07, 0.10), "align": 1, "text": "TAIPEI, TW // 25.03N", "preset": "lowerthird_sweep", "tag": "DROP 26-12"},
            {"fname": "12_Archive_Date_Stamp.setting", "style": "INLUX_Archive_Date_Stamp", "w": 3840, "h": 2160, "font": font_family, "y": 0.86, "rgb": (0.92, 0.94, 0.97), "pill": True, "pill_rgb": (0.05, 0.06, 0.08), "align": 1, "text": "ARCHIVE // DEC 2026", "preset": "write_on", "tag": "DROP 26-12"},
            {"fname": "13_Dual_Speaker_ID.setting", "style": "INLUX_Dual_Speaker_ID", "w": 3840, "h": 2160, "font": font_family, "y": 0.16, "rgb": (1.00, 1.00, 1.00), "pill": True, "pill_rgb": (0.08, 0.10, 0.14), "align": 1, "text": "DR. LIN - CHIEF ENGINEER", "preset": "slide_up_pill", "tag": "DROP 26-12"},
            {"fname": "14_PullQuote_Minimal.setting", "style": "INLUX_PullQuote_Minimal", "w": 3840, "h": 2160, "font": font_family, "y": 0.50, "rgb": (0.98, 0.98, 0.99), "pill": False, "pill_rgb": (0.05, 0.06, 0.08), "align": 3, "text": "LOCAL FIRST. ZERO LEAKS.", "preset": "cinema_drift", "tag": "DROP 26-12"},
            {"fname": "15_Chapter_Slate_Dark.setting", "style": "INLUX_Chapter_Slate_Dark", "w": 3840, "h": 2160, "font": font_family, "y": 0.50, "rgb": (0.99, 0.99, 1.00), "pill": True, "pill_rgb": (0.07, 0.08, 0.10), "align": 3, "text": "ACT II - MASTER DELIVERY", "preset": "chapter_reveal", "tag": "DROP 26-12"},
        ]
    return [
        {"fname": "01_Hormozi_Pop_9x16.setting", "style": "INLUX_Hormozi_Pop_9x16", "w": 1080, "h": 1920, "font": font_family, "y": 0.28, "rgb": (0.98, 0.80, 0.08), "pill": False, "pill_rgb": (0.05, 0.06, 0.08), "align": 3, "text": "ZERO CLOUD FEES", "preset": "pop_elastic", "tag": "ANIM IN/OUT"},
        {"fname": "02_Minimal_Cinema_16x9.setting", "style": "INLUX_Minimal_Cinema_16x9", "w": 3840, "h": 2160, "font": font_family, "y": 0.14, "rgb": (0.97, 0.98, 0.99), "pill": False, "pill_rgb": (0.05, 0.06, 0.08), "align": 3, "text": "CINEMA LOCAL POST", "preset": "cinema_drift", "tag": "DRIFT TRACK"},
        {"fname": "03_Podcast_Speaker_Pill.setting", "style": "INLUX_Podcast_Speaker_Pill", "w": 1080, "h": 1920, "font": font_family, "y": 0.25, "rgb": (1.00, 1.00, 1.00), "pill": True, "pill_rgb": (0.07, 0.08, 0.11), "align": 3, "text": "HOST - KEY INSIGHT", "preset": "slide_up_pill", "tag": "SLIDE UP"},
        {"fname": "04_Broadcast_LowerThird_4K.setting", "style": "INLUX_Broadcast_LowerThird_4K", "w": 3840, "h": 2160, "font": font_family, "y": 0.13, "rgb": (0.96, 0.97, 0.98), "pill": True, "pill_rgb": (0.07, 0.08, 0.11), "align": 1, "text": "ALEX CHEN - COLORIST", "preset": "lowerthird_sweep", "tag": "SWEEP L3"},
        {"fname": "05_YouTube_Chapter_Header_4K.setting", "style": "INLUX_YouTube_Chapter_Header_4K", "w": 3840, "h": 2160, "font": font_family, "y": 0.50, "rgb": (0.98, 0.99, 1.00), "pill": True, "pill_rgb": (0.07, 0.08, 0.11), "align": 3, "text": "CHAPTER 01 - SETUP", "preset": "chapter_reveal", "tag": "REVEAL 4K"},
        {"fname": "06_Bilingual_CJK_Sub_16x9.setting", "style": "INLUX_Bilingual_CJK_Sub_16x9", "w": 3840, "h": 2160, "font": cjk_font, "y": 0.12, "rgb": (0.98, 0.98, 0.98), "pill": True, "pill_rgb": (0.06, 0.07, 0.09), "align": 3, "text": "10-BIT LOCAL FINISH", "preset": "cjk_gentle_fade", "tag": "CJK SAFE"},
        {"fname": "07_Breaking_Ticker_Bar_4K.setting", "style": "INLUX_Breaking_Ticker_Bar_4K", "w": 3840, "h": 2160, "font": font_family, "y": 0.10, "rgb": (1.00, 1.00, 1.00), "pill": True, "pill_rgb": (0.55, 0.08, 0.10), "align": 1, "text": "LIVE - 10-BIT PASS", "preset": "ticker_slide", "tag": "TICKER BAR"},
        {"fname": "08_Quote_Callout_Kinetic.setting", "style": "INLUX_Quote_Callout_Kinetic", "w": 1080, "h": 1920, "font": font_family, "y": 0.48, "rgb": (0.99, 0.99, 0.99), "pill": True, "pill_rgb": (0.08, 0.09, 0.12), "align": 3, "text": "OWN YOUR PIPELINE", "preset": "quote_punch", "tag": "KINETIC"},
        {"fname": "09_Typewriter_WriteOn_4K.setting", "style": "INLUX_Typewriter_WriteOn_4K", "w": 3840, "h": 2160, "font": font_family, "y": 0.22, "rgb": (0.92, 0.96, 0.98), "pill": True, "pill_rgb": (0.06, 0.07, 0.10), "align": 1, "text": "SCENE 04 // M3 ULTRA", "preset": "write_on", "tag": "WRITE-ON"},
        {"fname": "10_Spec_HUD_Callout_4K.setting", "style": "INLUX_Spec_HUD_Callout_4K", "w": 3840, "h": 2160, "font": font_family, "y": 0.84, "rgb": (0.95, 0.97, 0.99), "pill": True, "pill_rgb": (0.06, 0.08, 0.11), "align": 1, "text": "HVC1 10-BIT -14 LUFS", "preset": "hud_snap", "tag": "SPEC HUD"},
    ]


def build_resolve_drfx_bundle(
    *,
    pack_name: str = "INLUX_SiliconCraft",
    font_family: str = "Arial",
    pack_variant: str = "core_10",
) -> tuple[bytes, dict[str, Any]]:
    """Build a 100% native double-click DaVinci Resolve `.drfx` Animated Title Pack (`Edit/Titles/<pack_name>/`)."""
    safe_pack = re.sub(r"[^A-Za-z0-9_]", "_", pack_name) or "INLUX_SiliconCraft"
    specs = _drfx_template_specs(pack_variant, font_family)
    buf = io.BytesIO()
    manifest_entries: list[str] = []
    thumb_entries: list[str] = []
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for i, sp in enumerate(specs, 1):
            setting_lua = build_resolve_text_plus_setting(
                style_name=sp["style"],
                width=sp["w"],
                height=sp["h"],
                font_family=sp["font"],
                y_pos=sp["y"],
                primary_rgb=sp["rgb"],
                enable_pill_bg=sp["pill"],
                pill_rgb=sp["pill_rgb"],
                horizontal_align=sp["align"],
                default_text=sp["text"],
                anim_preset=sp["preset"],
            )
            arcname = f"Edit/Titles/{safe_pack}/{sp['fname']}"
            zi = zipfile.ZipInfo(arcname, date_time=(2027, 1, 2, 0, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, setting_lua.encode("utf-8"))
            manifest_entries.append(arcname)

            png_bytes = _render_drfx_thumbnail_png(
                index_tag=f"{i:02d}",
                title_text=sp["text"],
                preset_label=sp["tag"],
                primary_rgb=sp["rgb"],
                pill_rgb=sp["pill_rgb"],
                enable_pill_bg=sp["pill"],
                horizontal_align=sp["align"],
                y_pos=sp["y"],
            )
            png_arc = arcname[:-8] + ".png"
            zp = zipfile.ZipInfo(png_arc, date_time=(2027, 1, 2, 0, 0, 0))
            zp.compress_type = zipfile.ZIP_DEFLATED
            zp.external_attr = 0o644 << 16
            zf.writestr(zp, png_bytes)
            thumb_entries.append(png_arc)
    raw = buf.getvalue()
    validation = validate_resolve_drfx_bytes(raw)
    if not validation["valid"]:
        raise RuntimeError(f"Generated .drfx failed Fusion AST validation: {validation['errors']}")
    suffix = "v4.4" if pack_variant == "core_10" else pack_variant
    meta = {
        "filename": f"{safe_pack}_Titles_{suffix}.drfx",
        "pack_name": safe_pack,
        "pack_variant": pack_variant,
        "font_family": font_family,
        "templates_count": len(manifest_entries),
        "animated_templates_count": validation["animated_templates_count"],
        "thumbnails_count": len(thumb_entries),
        "all_animcurves_bidirectional": validation["all_animcurves_bidirectional"],
        "all_keyframed_bezier": validation["all_animcurves_bidirectional"],
        "zero_outline_ghosting": validation["zero_outline_ghosting"],
        "entries": manifest_entries,
        "thumbnail_entries": thumb_entries,
        "size_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "fusion_ast_verified": True,
        "native_textplus_only": True,
        "install_instruction": "Double-click the .drfx file (or drag into DaVinci Resolve Effects > Titles > Show Folder), then restart Resolve.",
    }
    return raw, meta




def build_offline_karaoke_pack(
    source_text: str,
    *,
    project_name: str = "SiliconCraft_Karaoke",
    fps: float = 24.0,
    karaoke_theme: str = "hormozi_pop",
    words_per_chunk: int = 3,
    vertical_safe: bool = True,
    remove_fillers: bool = False,
    filler_mode: str = "standard",
    font_family: str = "",
) -> dict[str, Any]:
    """Build complete zero-jitter word-level karaoke pack 100% offline (zero network, zero API key)."""
    segments, filler_meta = parse_source_segments_offline(
        source_text,
        remove_fillers=remove_fillers,
        filler_mode=filler_mode,
    )
    theme_id = karaoke_theme if karaoke_theme in ALLOWED_KARAOKE_THEMES else "hormozi_pop"
    spec = _KARAOKE_THEME_SPECS[theme_id]
    chunk_size = max(2, min(5, int(words_per_chunk)))
    play_w, play_h = (1080, 1920) if vertical_safe else (1920, 1080)
    has_cjk = _detect_cjk_segments_offline(segments)
    eff_font = (font_family or "").strip() or ("Noto Sans TC" if has_cjk else "Arial")
    margin_l = 88 if vertical_safe else 120
    margin_r = 128 if vertical_safe else 120
    margin_v = 450 if vertical_safe else 100
    safe_pos_y = -36 if vertical_safe else -34
    font_size = 66 if vertical_safe else 56
    max_burst_chars = (18 if spec["uppercase"] else 22) if vertical_safe else 34
    outline_px = 5 if vertical_safe else 4
    shadow_px = 3 if vertical_safe else 2
    pop_scale = min(107, max(104, int(spec["pop_scale"]) - 6))

    word_events: list[dict[str, Any]] = []
    ass_lines: list[str] = []
    fcpxml_beats: list[dict[str, Any]] = []
    speakers_seen: list[str] = []
    chunk_counter = 0
    native_word_count = 0
    estimated_word_count = 0
    last_emitted_end = 0.0

    def _spk_style(spk: str) -> str:
        s = (spk or "").strip()
        if not s:
            return "KaraokeMain"
        if s not in speakers_seen:
            speakers_seen.append(s)
        return "KaraokeMain" if speakers_seen.index(s) % 2 == 0 else "KaraokeSpk2"

    for seg in segments:
        txt = str(seg.get("dialogue") or "").strip()
        native_words = seg.get("native_words") if isinstance(seg.get("native_words"), list) else []
        seg_start = float(seg["video_start_sec"])
        seg_dur = max(0.25, float(seg["duration_sec"]))
        seg_end = seg_start + seg_dur
        sid = str(seg.get("shot_id") or "S01")
        seg_spk = str(seg.get("speaker") or "")

        if native_words:
            orig_seg_start = float(seg.get("source_start_sec", native_words[0].get("start", 0.0)))
            time_shift = seg_start - orig_seg_start
            nw_chunks: list[list[dict[str, Any]]] = []
            cur_nw: list[dict[str, Any]] = []
            cur_chars = 0
            for nw in native_words:
                w_txt = str(nw.get("word") or "").strip()
                if not w_txt:
                    continue
                if cur_nw and (cur_chars + 1 + len(w_txt) > max_burst_chars):
                    nw_chunks.append(cur_nw)
                    cur_nw = []
                    cur_chars = 0
                cur_nw.append(nw)
                cur_chars += (1 if cur_chars else 0) + len(w_txt)
                ends_clause = bool(re.search(r"[\.\!\?,;:\u3002\uff01\uff1f\uff0c]$", w_txt))
                if len(cur_nw) >= chunk_size or (ends_clause and len(cur_nw) >= 2):
                    nw_chunks.append(cur_nw)
                    cur_nw = []
                    cur_chars = 0
            if cur_nw:
                prev_len = sum(len(str(x.get("word") or "")) + 1 for x in nw_chunks[-1]) if nw_chunks else 999
                if len(cur_nw) == 1 and nw_chunks and len(nw_chunks[-1]) < chunk_size and (prev_len + len(str(cur_nw[0].get("word") or "")) <= max_burst_chars):
                    nw_chunks[-1].extend(cur_nw)
                else:
                    nw_chunks.append(cur_nw)

            for ch_nw in nw_chunks:
                chunk_counter += 1
                ch_words: list[dict[str, Any]] = []
                ch_spk = seg_spk
                for idx_in_ch, nw in enumerate(ch_nw):
                    raw_w = str(nw["word"]).strip()
                    w_st = max(seg_start, last_emitted_end, float(nw["start"]) + time_shift)
                    w_en = max(w_st + 0.06, float(nw["end"]) + time_shift)
                    if w_en > seg_end + 0.35:
                        w_en = max(w_st + 0.06, seg_end)
                    last_emitted_end = w_en
                    disp_w = raw_w.upper() if spec["uppercase"] else raw_w
                    w_spk = str(nw.get("speaker") or seg_spk or "")
                    if w_spk and not ch_spk:
                        ch_spk = w_spk
                    ev: dict[str, Any] = {
                        "word": disp_w, "raw_word": raw_w,
                        "start_sec": round(w_st, 3), "end_sec": round(w_en, 3),
                        "duration_cs": max(4, int(round((w_en - w_st) * 100.0))),
                        "chunk_index": chunk_counter, "word_index_in_chunk": idx_in_ch,
                        "shot_id": sid, "timing_origin": "native_word_json",
                        "is_emphasis": bool(_METRIC_NUMBER_RE.search(raw_w) or _HIGHLIGHT_TRIGGER_RE.search(raw_w)),
                        "highlight_hex": spec["hex_active"],
                    }
                    if w_spk:
                        ev["speaker"] = w_spk
                    ch_words.append(ev)
                    native_word_count += 1
                word_events.extend(ch_words)
                st_name = _spk_style(ch_spk)
                for active_i, wt_obj in enumerate(ch_words):
                    parts = [
                        f"{{\\c{spec['ass_active']}&\\b1\\t(0,70,\\fscx{pop_scale}\\fscy{pop_scale})\\t(70,160,\\fscx100\\fscy100)}}{_ass_esc(other['word'])}{{\\r}}"
                        if j == active_i else _ass_esc(other["word"])
                        for j, other in enumerate(ch_words)
                    ]
                    ass_lines.append(
                        f"Dialogue: 0,{_sec_to_ass_tc(wt_obj['start_sec'])},{_sec_to_ass_tc(wt_obj['end_sec'])},"
                        f"{st_name},,0,0,0,,{' '.join(parts)}"
                    )
                    fcpxml_beats.append({
                        "chunk_index": chunk_counter, "shot_id": sid, "speaker": ch_spk, "active_index": active_i,
                        "words": [x["word"] for x in ch_words], "start_sec": wt_obj["start_sec"], "end_sec": wt_obj["end_sec"],
                    })
            continue

        raw_words = re.findall(r"\S+", txt)
        if not raw_words:
            continue

        chunks: list[list[str]] = []
        cur: list[str] = []
        cur_c = 0
        for w in raw_words:
            if cur and (cur_c + 1 + len(w) > max_burst_chars):
                chunks.append(cur)
                cur = []
                cur_c = 0
            cur.append(w)
            cur_c += (1 if cur_c else 0) + len(w)
            ends_clause = bool(re.search(r"[\.\!\?,;:\u3002\uff01\uff1f\uff0c]$", w))
            if len(cur) >= chunk_size or (ends_clause and len(cur) >= 2):
                chunks.append(cur)
                cur = []
                cur_c = 0
        if cur:
            prev_len = sum(len(x) + 1 for x in chunks[-1]) if chunks else 999
            if len(cur) == 1 and chunks and len(chunks[-1]) < chunk_size and (prev_len + len(cur[0]) <= max_burst_chars):
                chunks[-1].extend(cur)
            else:
                chunks.append(cur)

        flat_weights: list[float] = []
        for ch in chunks:
            for w in ch:
                alnum = len(re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]", "", w))
                punct_pause = 2.0 if re.search(r"[\.\!\?\u3002\uff01\uff1f]$", w) else (1.0 if re.search(r"[,;:\uFF0C]$", w) else 0.0)
                flat_weights.append(max(1.5, alnum * 0.72 + 1.0 + punct_pause))
        total_w = sum(flat_weights) or 1.0

        cursor = max(seg_start, last_emitted_end)
        w_ptr = 0
        st_name = _spk_style(seg_spk)
        for ch in chunks:
            chunk_counter += 1
            ch_words = []
            for idx_in_ch, raw_w in enumerate(ch):
                wt = flat_weights[w_ptr]
                w_ptr += 1
                w_dur = seg_dur * (wt / total_w)
                w_st = cursor
                w_en = seg_end if (w_ptr == len(flat_weights)) else min(seg_end, cursor + w_dur)
                if w_en <= w_st:
                    w_en = w_st + 0.08
                disp_w = raw_w.upper() if spec["uppercase"] else raw_w
                ch_words.append({
                    "word": disp_w, "raw_word": raw_w,
                    "start_sec": round(w_st, 3), "end_sec": round(w_en, 3),
                    "duration_cs": max(4, int(round((w_en - w_st) * 100.0))),
                    "chunk_index": chunk_counter, "word_index_in_chunk": idx_in_ch,
                    "shot_id": sid, "timing_origin": "estimated",
                    "is_emphasis": bool(_METRIC_NUMBER_RE.search(raw_w) or _HIGHLIGHT_TRIGGER_RE.search(raw_w)),
                    "highlight_hex": spec["hex_active"],
                })
                cursor = w_en
                last_emitted_end = w_en
                estimated_word_count += 1

            word_events.extend(ch_words)
            for active_i, wt_obj in enumerate(ch_words):
                parts = []
                for j, other in enumerate(ch_words):
                    esc_w = _ass_esc(other["word"])
                    if j == active_i:
                        parts.append(f"{{\\c{spec['ass_active']}&\\b1\\t(0,70,\\fscx{pop_scale}\\fscy{pop_scale})\\t(70,160,\\fscx100\\fscy100)}}{esc_w}{{\\r}}")
                    else:
                        parts.append(esc_w)
                ass_lines.append(
                    f"Dialogue: 0,{_sec_to_ass_tc(wt_obj['start_sec'])},{_sec_to_ass_tc(wt_obj['end_sec'])},"
                    f"{st_name},,0,0,0,,{' '.join(parts)}"
                )
                fcpxml_beats.append({
                    "chunk_index": chunk_counter, "shot_id": sid, "speaker": seg_spk, "active_index": active_i,
                    "words": [x["word"] for x in ch_words], "start_sec": wt_obj["start_sec"], "end_sec": wt_obj["end_sec"],
                })

    timing_source = (
        "native_word_timestamps"
        if (native_word_count > 0 and estimated_word_count == 0)
        else ("hybrid_word_and_estimated" if native_word_count > 0 else "proportional_syllable_estimate")
    )

    ass_header = (
        "[Script Info]\n"
        f"; Generated by INLUX Studio — SiliconCraft CLI v2.5.0 Zero-Jitter Karaoke Engine ({spec['label']} | {timing_source})\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_w}\n"
        f"PlayResY: {play_h}\n"
        "WrapStyle: 0\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: KaraokeMain,{eff_font},{font_size},{spec['ass_primary']},{spec['ass_active']},"
        f"{spec['ass_outline']},{spec['ass_back']},-1,0,0,0,100,100,0,0,1,{outline_px},{shadow_px},2,{margin_l},{margin_r},{margin_v},1\n"
        f"Style: KaraokeSpk2,{eff_font},{font_size},&H00FEF2E0,{spec['ass_active']},"
        f"{spec['ass_outline']},{spec['ass_back']},-1,0,0,0,100,100,0,0,1,{outline_px},{shadow_px},2,{margin_l},{margin_r},{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    karaoke_ass = ass_header + "\n".join(ass_lines) + ("\n" if ass_lines else "")

    _, frame_dur = _fcpxml_rational(1, fps)
    total_sec = max(0.5, max((w["end_sec"] for w in word_events), default=0.5))
    total_dur_s, _ = _fcpxml_rational(max(1, int(round(total_sec * fps))), fps)
    title_font_sz = "72" if vertical_safe else "56"
    title_active_sz = title_font_sz

    title_nodes: list[str] = []
    for idx_b, beat in enumerate(fcpxml_beats, start=1):
        st_f = max(0, int(round(beat["start_sec"] * fps)))
        en_f = max(st_f + 1, int(round(beat["end_sec"] * fps)))
        off_s, _ = _fcpxml_rational(st_f, fps)
        dur_s, _ = _fcpxml_rational(max(1, en_f - st_f), fps)
        base_id, act_id = f"kb_{idx_b}", f"ka_{idx_b}"
        base_col = "0.88 0.95 1 1" if (beat.get("speaker") and beat["speaker"] in speakers_seen and speakers_seen.index(beat["speaker"]) % 2 == 1) else "1 1 1 1"
        spans = [
            f'                <text-style ref="{act_id if wi == beat["active_index"] else base_id}">{_xml_esc(wtxt + (" " if wi < len(beat["words"]) - 1 else ""))}</text-style>'
            for wi, wtxt in enumerate(beat["words"])
        ]
        title_nodes.append(
            f'            <title ref="r_title" lane="1" offset="{off_s}" name="Karaoke_{beat["shot_id"]}_{idx_b:03d}" duration="{dur_s}" start="0s">\n'
            f'              <adjust-transform position="0 {safe_pos_y}" scale="1 1"/>\n'
            "              <text>\n"
            + "\n".join(spans)
            + "\n              </text>\n"
            f'              <text-style-def id="{base_id}">\n'
            f'                <text-style font="{_xml_esc(eff_font)}" fontSize="{title_font_sz}" fontFace="Bold" fontColor="{base_col}" strokeColor="0 0 0 1" strokeWidth="3" shadowColor="0 0 0 0.9" shadowOffset="2 -2" alignment="center"/>\n'
            "              </text-style-def>\n"
            f'              <text-style-def id="{act_id}">\n'
            f'                <text-style font="{_xml_esc(eff_font)}" fontSize="{title_active_sz}" fontFace="Bold" fontColor="{spec["fcpxml_active_rgb"]}" strokeColor="0 0 0 1" strokeWidth="3" shadowColor="0 0 0 0.95" shadowOffset="2 -2" alignment="center"/>\n'
            "              </text-style-def>\n"
            "            </title>"
        )

    karaoke_fcpxml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!DOCTYPE fcpxml>\n"
        '<fcpxml version="1.10">\n'
        "  <resources>\n"
        f'    <format id="r1" name="FFVideoFormat{play_h}p{int(round(fps))}" frameDuration="{frame_dur}" width="{play_w}" height="{play_h}" colorSpace="1-1-1 (Rec. 709)"/>\n'
        '    <effect id="r_title" name="Basic Title" uid=".../Titles.localized/Bumper:Opener.localized/Basic Title.localized/Basic Title.moti"/>\n'
        "  </resources>\n"
        f'  <library location="file://localhost/{_xml_esc(project_name)}_Karaoke.fcpbundle/">\n'
        f'    <event name="{_xml_esc(project_name)}_Karaoke">\n'
        f'      <project name="{_xml_esc(project_name)}_Karaoke">\n'
        f'        <sequence format="r1" duration="{total_dur_s}" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k">\n'
        "          <spine>\n"
        f'            <gap name="Karaoke_Caption_Spine" offset="0s" duration="{total_dur_s}">\n'
        + "\n".join(title_nodes)
        + "\n            </gap>\n"
        "          </spine>\n"
        "        </sequence>\n"
        "      </project>\n"
        "    </event>\n"
        "  </library>\n"
        "</fcpxml>\n"
    )

    safe_proj = re.sub(r"[^A-Za-z0-9_-]", "_", project_name) or "SiliconCraft"
    ass_fname = f"{safe_proj}_karaoke.ass"
    dur_ff = f"{total_sec + 0.25:.2f}"
    ffmpeg_burn_cmd = (
        f"ffmpeg -nostdin -y -i ./masters/{safe_proj}_shorts_9x16.mp4 "
        f'-vf "ass={ass_fname}" '
        "-c:v libx265 -preset slow -crf 17 -pix_fmt yuv420p10le -tag:v hvc1 "
        "-color_primaries bt709 -color_trc bt709 -colorspace bt709 "
        f"-c:a copy -movflags +faststart ./masters/{safe_proj}_shorts_9x16_karaoke.mp4"
    )
    ffmpeg_alpha_prores_cmd = (
        f'ffmpeg -nostdin -y -f lavfi -i "color=c=black@0.0:s={play_w}x{play_h}:r={fps:g}:d={dur_ff},format=rgba" '
        f'-vf "ass={ass_fname}:alpha=1,format=yuva444p10le" '
        "-c:v prores_ks -profile:v 4444 -vendor apl0 -bits_per_mb 8000 -pix_fmt yuva444p10le -alpha_bits 16 "
        f"./masters/{safe_proj}_karaoke_alpha_prores4444.mov"
    )
    ffmpeg_alpha_webm_cmd = (
        f'ffmpeg -nostdin -y -f lavfi -i "color=c=black@0.0:s={play_w}x{play_h}:r={fps:g}:d={dur_ff},format=rgba" '
        f'-vf "ass={ass_fname}:alpha=1,format=yuva420p" '
        "-c:v libvpx-vp9 -pix_fmt yuva420p -b:v 2M -auto-alt-ref 0 -metadata:s:v:0 alpha_mode=1 "
        f"./masters/{safe_proj}_karaoke_alpha.webm"
    )

    timing_json = {
        "schema": "inlux.siliconcraft.karaoke_word_timing.v2",
        "project_name": project_name,
        "mode": "offline_local_stdlib",
        "theme": theme_id,
        "theme_label": spec["label"],
        "highlight_hex": spec["hex_active"],
        "font_family": eff_font,
        "zero_jitter_constant_font_size": True,
        "fcpxml_safe_position_y": safe_pos_y,
        "timing_source": timing_source,
        "native_word_count": native_word_count,
        "estimated_word_count": estimated_word_count,
        "speakers_detected": speakers_seen,
        "canvas": {"width": play_w, "height": play_h, "vertical_safe": vertical_safe, "margin_v_px": margin_v},
        "words_per_chunk": chunk_size,
        "total_chunks": chunk_counter,
        "total_words": len(word_events),
        "total_duration_sec": round(total_sec, 3),
        "words": word_events,
    }

    return {
        "enabled": True,
        "mode": "offline_local_stdlib",
        "theme": theme_id,
        "theme_label": spec["label"],
        "highlight_hex": spec["hex_active"],
        "font_family": eff_font,
        "zero_jitter_constant_font_size": True,
        "fcpxml_safe_position_y": safe_pos_y,
        "timing_source": timing_source,
        "native_word_count": native_word_count,
        "estimated_word_count": estimated_word_count,
        "speakers_detected": speakers_seen,
        "word_bridge_report": filler_meta.get("word_bridge_report"),
        "words_per_chunk": chunk_size,
        "canvas_resolution": f"{play_w}x{play_h}",
        "margin_v_px": margin_v,
        "total_segments": len(segments),
        "total_chunks": chunk_counter,
        "total_words": len(word_events),
        "total_duration_sec": round(total_sec, 3),
        "fps": fps,
        "filler_scrub": {k: v for k, v in filler_meta.items() if k != "word_bridge_report"},
        "karaoke_ass": karaoke_ass,
        "karaoke_resolve_fcpxml": karaoke_fcpxml,
        "karaoke_resolve_text_plus_setting": build_resolve_text_plus_setting(
            style_name=f"{project_name}_Karaoke_{theme_id}",
            width=play_w,
            height=play_h,
            font_family=eff_font,
        ),
        "karaoke_timing_json": timing_json,
        "ffmpeg_burn_karaoke_cmd": ffmpeg_burn_cmd,
        "ffmpeg_alpha_prores_cmd": ffmpeg_alpha_prores_cmd,
        "ffmpeg_alpha_webm_cmd": ffmpeg_alpha_webm_cmd,
    }


def render_karaoke_alpha_video(
    ass_path: Path,
    out_path: Path,
    *,
    width: int = 1080,
    height: int = 1920,
    fps: float = 24.0,
    duration_sec: float = 10.0,
    fmt: str = "prores",
    ffmpeg_bin: str = "",
) -> dict[str, Any]:
    """Render a genuine transparent Alpha caption overlay (ProRes 4444 .mov or VP9 Alpha .webm) via local FFmpeg."""
    ff = ffmpeg_bin or shutil.which("ffmpeg") or ""
    if not ff:
        raise FileNotFoundError("ffmpeg executable not found on PATH; pass --ffmpeg /path/to/ffmpeg.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    ass_esc = str(ass_path.resolve()).replace("\\", "/").replace(":", r"\:")
    dur_s = f"{max(0.5, float(duration_sec) + 0.25):.2f}"
    if fmt == "webm":
        cmd = [
            ff, "-nostdin", "-y",
            "-f", "lavfi", "-i", f"color=c=black@0.0:s={width}x{height}:r={fps:g}:d={dur_s},format=rgba",
            "-vf", f"ass='{ass_esc}':alpha=1,format=yuva420p",
            "-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "2M", "-auto-alt-ref", "0",
            "-metadata:s:v:0", "alpha_mode=1",
            str(out_path),
        ]
    else:
        cmd = [
            ff, "-nostdin", "-y",
            "-f", "lavfi", "-i", f"color=c=black@0.0:s={width}x{height}:r={fps:g}:d={dur_s},format=rgba",
            "-vf", f"ass='{ass_esc}':alpha=1,format=yuva444p10le",
            "-c:v", "prores_ks", "-profile:v", "4444", "-vendor", "apl0",
            "-bits_per_mb", "8000", "-pix_fmt", "yuva444p10le", "-alpha_bits", "16",
            str(out_path),
        ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if proc.returncode != 0 or not out_path.is_file():
        raise RuntimeError(f"FFmpeg alpha render failed (rc={proc.returncode}): {proc.stderr[-400:]}")
    return {
        "rendered": True,
        "format": fmt,
        "output_path": str(out_path),
        "size_bytes": out_path.stat().st_size,
        "resolution": f"{width}x{height}",
        "fps": fps,
        "duration_sec": float(dur_s),
    }


def write_karaoke_pack_files(pack: dict[str, Any], out_dir: Path, project_name: str) -> dict[str, str]:
    """Write karaoke .ass, editable Resolve .fcpxml, Fusion Text+ .setting & word timing JSON to `out_dir`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_proj = re.sub(r"[^A-Za-z0-9_-]", "_", project_name) or "SiliconCraft"
    written: dict[str, str] = {}
    if pack.get("karaoke_ass"):
        p = out_dir / f"{safe_proj}_karaoke.ass"
        p.write_text(str(pack["karaoke_ass"]), encoding="utf-8")
        written["karaoke_ass"] = str(p)
    if pack.get("karaoke_resolve_fcpxml"):
        p = out_dir / f"{safe_proj}_karaoke_resolve.fcpxml"
        p.write_text(str(pack["karaoke_resolve_fcpxml"]), encoding="utf-8")
        written["karaoke_resolve_fcpxml"] = str(p)
    if pack.get("karaoke_resolve_text_plus_setting"):
        p = out_dir / f"{safe_proj}_karaoke_TextPlus.setting"
        p.write_text(str(pack["karaoke_resolve_text_plus_setting"]), encoding="utf-8")
        written["karaoke_resolve_text_plus_setting"] = str(p)
    if pack.get("karaoke_timing_json"):
        p = out_dir / f"{safe_proj}_karaoke_timing.json"
        p.write_text(json.dumps(pack["karaoke_timing_json"], indent=2, ensure_ascii=False), encoding="utf-8")
        written["karaoke_timing_json"] = str(p)
    return written
