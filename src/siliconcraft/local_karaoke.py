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

import json
import math
import re
import shlex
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


def build_resolve_text_plus_setting(
    *,
    style_name: str = "SiliconCraft_Karaoke_TextPlus",
    width: int = 1080,
    height: int = 1920,
) -> str:
    safe_name = re.sub(r"[^A-Za-z0-9_]", "_", style_name) or "SiliconCraft_Karaoke_TextPlus"
    is_vert = height > width
    y_pos = 0.28 if is_vert else 0.14
    font_size = 0.058 if is_vert else 0.052
    return (
        "{\n"
        "  Tools = ordered() {\n"
        f"    {safe_name} = MacroOperator {{\n"
        "      Inputs = ordered() {\n"
        '        MainInput1 = InstanceInput { SourceOp = "CaptionTextPlus", Source = "StyledText", Name = "Caption Text" },\n'
        '        InputFont = InstanceInput { SourceOp = "CaptionTextPlus", Source = "Font", ControlGroup = 1 },\n'
        '        InputSize = InstanceInput { SourceOp = "CaptionTextPlus", Source = "Size", Default = ' + f"{font_size:.3f}" + " },\n"
        "      },\n"
        "      Outputs = {\n"
        '        MainOutput1 = InstanceOutput { SourceOp = "CaptionShadow", Source = "Output" },\n'
        "      },\n"
        "      ViewInfo = GroupInfo { Pos = { 0, 0 } },\n"
        "      Tools = ordered() {\n"
        "        CaptionTextPlus = TextPlus {\n"
        "          CtrlWZoom = false,\n"
        "          Inputs = {\n"
        f"            Width = Input {{ Value = {int(width)}, }},\n"
        f"            Height = Input {{ Value = {int(height)}, }},\n"
        '            UseFrameFormatSettings = Input { Value = 1, },\n'
        f"            Center = Input {{ Value = {{ 0.5, {y_pos:.2f} }}, }},\n"
        '            StyledText = Input { Value = "INLUX SiliconCraft Editable Text+ Caption", },\n'
        '            Font = Input { Value = "Helvetica Neue", },\n'
        '            Style = Input { Value = "Bold", },\n'
        f"            Size = Input {{ Value = {font_size:.3f}, }},\n"
        "            Red1 = Input { Value = 1, }, Green1 = Input { Value = 1, }, Blue1 = Input { Value = 1, },\n"
        "            Enabled2 = Input { Value = 1, },\n"
        "            ElementShape2 = Input { Value = 2, },\n"
        "            Thickness2 = Input { Value = 0.08, },\n"
        "            Red2 = Input { Value = 0.04, }, Green2 = Input { Value = 0.05, }, Blue2 = Input { Value = 0.07, }, Alpha2 = Input { Value = 0.92, },\n"
        "            HorizontalJustificationNew = Input { Value = 3, },\n"
        "            VerticalJustificationNew = Input { Value = 3, },\n"
        "          },\n"
        "        },\n"
        "        CaptionShadow = DropShadow {\n"
        "          Inputs = {\n"
        '            Input = Input { SourceOp = "CaptionTextPlus", Source = "Output" },\n'
        "            ShadowStrength = Input { Value = 0.72, },\n"
        "            DropDistance = Input { Value = 0.008, },\n"
        "            Blur = Input { Value = 0.35, },\n"
        "          },\n"
        "        },\n"
        "      },\n"
        "    },\n"
        "  },\n"
        "}\n"
    )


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
) -> dict[str, Any]:
    """Build complete word-level karaoke pack 100% offline (zero network, zero API key)."""
    segments, filler_meta = parse_source_segments_offline(
        source_text,
        remove_fillers=remove_fillers,
        filler_mode=filler_mode,
    )
    theme_id = karaoke_theme if karaoke_theme in ALLOWED_KARAOKE_THEMES else "hormozi_pop"
    spec = _KARAOKE_THEME_SPECS[theme_id]
    chunk_size = max(2, min(5, int(words_per_chunk)))
    play_w, play_h = (1080, 1920) if vertical_safe else (1920, 1080)
    margin_v = 380 if vertical_safe else 96
    font_size = 76 if vertical_safe else 64
    outline_px = 6 if vertical_safe else 4
    shadow_px = 3 if vertical_safe else 2
    pop_scale = int(spec["pop_scale"])

    word_events: list[dict[str, Any]] = []
    ass_lines: list[str] = []
    fcpxml_beats: list[dict[str, Any]] = []
    chunk_counter = 0
    native_word_count = 0
    estimated_word_count = 0
    last_emitted_end = 0.0

    for seg in segments:
        txt = str(seg.get("dialogue") or "").strip()
        native_words = seg.get("native_words") if isinstance(seg.get("native_words"), list) else []
        seg_start = float(seg["video_start_sec"])
        seg_dur = max(0.25, float(seg["duration_sec"]))
        seg_end = seg_start + seg_dur
        sid = str(seg.get("shot_id") or "S01")

        if native_words:
            orig_seg_start = float(seg.get("source_start_sec", native_words[0].get("start", 0.0)))
            time_shift = seg_start - orig_seg_start
            nw_chunks: list[list[dict[str, Any]]] = []
            cur_nw: list[dict[str, Any]] = []
            for nw in native_words:
                w_txt = str(nw.get("word") or "").strip()
                if not w_txt:
                    continue
                cur_nw.append(nw)
                ends_clause = bool(re.search(r"[\.\!\?,;:\u3002\uff01\uff1f\uff0c]$", w_txt))
                if len(cur_nw) >= chunk_size or (ends_clause and len(cur_nw) >= 2):
                    nw_chunks.append(cur_nw)
                    cur_nw = []
            if cur_nw:
                if len(cur_nw) == 1 and nw_chunks and len(nw_chunks[-1]) < chunk_size + 1:
                    nw_chunks[-1].extend(cur_nw)
                else:
                    nw_chunks.append(cur_nw)

            for ch_nw in nw_chunks:
                chunk_counter += 1
                ch_words: list[dict[str, Any]] = []
                for idx_in_ch, nw in enumerate(ch_nw):
                    raw_w = str(nw["word"]).strip()
                    w_st = max(seg_start, last_emitted_end, float(nw["start"]) + time_shift)
                    w_en = max(w_st + 0.06, float(nw["end"]) + time_shift)
                    if w_en > seg_end + 0.35:
                        w_en = max(w_st + 0.06, seg_end)
                    last_emitted_end = w_en
                    disp_w = raw_w.upper() if spec["uppercase"] else raw_w
                    ev: dict[str, Any] = {
                        "word": disp_w, "raw_word": raw_w,
                        "start_sec": round(w_st, 3), "end_sec": round(w_en, 3),
                        "duration_cs": max(4, int(round((w_en - w_st) * 100.0))),
                        "chunk_index": chunk_counter, "word_index_in_chunk": idx_in_ch,
                        "shot_id": sid, "timing_origin": "native_word_json",
                        "is_emphasis": bool(_METRIC_NUMBER_RE.search(raw_w) or _HIGHLIGHT_TRIGGER_RE.search(raw_w)),
                        "highlight_hex": spec["hex_active"],
                    }
                    if nw.get("speaker"):
                        ev["speaker"] = nw["speaker"]
                    ch_words.append(ev)
                    native_word_count += 1
                word_events.extend(ch_words)
                for active_i, wt_obj in enumerate(ch_words):
                    parts = [
                        f"{{\\c{spec['ass_active']}&\\fscx{pop_scale}\\fscy{pop_scale}\\b1}}{_ass_esc(other['word'])}{{\\r}}"
                        if j == active_i else _ass_esc(other["word"])
                        for j, other in enumerate(ch_words)
                    ]
                    ass_lines.append(
                        f"Dialogue: 0,{_sec_to_ass_tc(wt_obj['start_sec'])},{_sec_to_ass_tc(wt_obj['end_sec'])},"
                        f"KaraokeMain,,0,0,0,,{' '.join(parts)}"
                    )
                    fcpxml_beats.append({
                        "chunk_index": chunk_counter, "shot_id": sid, "active_index": active_i,
                        "words": [x["word"] for x in ch_words], "start_sec": wt_obj["start_sec"], "end_sec": wt_obj["end_sec"],
                    })
            continue

        raw_words = re.findall(r"\S+", txt)
        if not raw_words:
            continue

        chunks: list[list[str]] = []
        cur: list[str] = []
        for w in raw_words:
            cur.append(w)
            ends_clause = bool(re.search(r"[\.\!\?,;:\u3002\uff01\uff1f\uff0c]$", w))
            if len(cur) >= chunk_size or (ends_clause and len(cur) >= 2):
                chunks.append(cur)
                cur = []
        if cur:
            if len(cur) == 1 and chunks and len(chunks[-1]) < chunk_size + 1:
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
                        parts.append(f"{{\\c{spec['ass_active']}&\\fscx{pop_scale}\\fscy{pop_scale}\\b1}}{esc_w}{{\\r}}")
                    else:
                        parts.append(esc_w)
                ass_lines.append(
                    f"Dialogue: 0,{_sec_to_ass_tc(wt_obj['start_sec'])},{_sec_to_ass_tc(wt_obj['end_sec'])},"
                    f"KaraokeMain,,0,0,0,,{' '.join(parts)}"
                )
                fcpxml_beats.append({
                    "chunk_index": chunk_counter, "shot_id": sid, "active_index": active_i,
                    "words": [x["word"] for x in ch_words], "start_sec": wt_obj["start_sec"], "end_sec": wt_obj["end_sec"],
                })

    timing_source = (
        "native_word_timestamps"
        if (native_word_count > 0 and estimated_word_count == 0)
        else ("hybrid_word_and_estimated" if native_word_count > 0 else "proportional_syllable_estimate")
    )

    ass_header = (
        "[Script Info]\n"
        f"; Generated by INLUX Studio — SiliconCraft CLI v2.4.0 Offline Word-Level Karaoke Engine ({spec['label']} | {timing_source})\n"
        "ScriptType: v4.00+\n"
        f"PlayResX: {play_w}\n"
        f"PlayResY: {play_h}\n"
        "WrapStyle: 2\n"
        "ScaledBorderAndShadow: yes\n\n"
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
        f"Style: KaraokeMain,Helvetica Neue,{font_size},{spec['ass_primary']},{spec['ass_active']},"
        f"{spec['ass_outline']},{spec['ass_back']},-1,0,0,0,100,100,0,0,1,{outline_px},{shadow_px},2,72,72,{margin_v},1\n\n"
        "[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )
    karaoke_ass = ass_header + "\n".join(ass_lines) + ("\n" if ass_lines else "")

    _, frame_dur = _fcpxml_rational(1, fps)
    total_sec = max(0.5, max((w["end_sec"] for w in word_events), default=0.5))
    total_dur_s, _ = _fcpxml_rational(max(1, int(round(total_sec * fps))), fps)
    title_font_sz = "72" if vertical_safe else "58"
    title_active_sz = "78" if vertical_safe else "62"

    title_nodes: list[str] = []
    for idx_b, beat in enumerate(fcpxml_beats, start=1):
        st_f = max(0, int(round(beat["start_sec"] * fps)))
        en_f = max(st_f + 1, int(round(beat["end_sec"] * fps)))
        off_s, _ = _fcpxml_rational(st_f, fps)
        dur_s, _ = _fcpxml_rational(max(1, en_f - st_f), fps)
        base_id, act_id = f"kb_{idx_b}", f"ka_{idx_b}"
        spans = [
            f'                <text-style ref="{act_id if wi == beat["active_index"] else base_id}">{_xml_esc(wtxt + (" " if wi < len(beat["words"]) - 1 else ""))}</text-style>'
            for wi, wtxt in enumerate(beat["words"])
        ]
        title_nodes.append(
            f'            <title ref="r_title" lane="1" offset="{off_s}" name="Karaoke_{beat["shot_id"]}_{idx_b:03d}" duration="{dur_s}" start="0s">\n'
            "              <text>\n"
            + "\n".join(spans)
            + "\n              </text>\n"
            f'              <text-style-def id="{base_id}">\n'
            f'                <text-style font="Helvetica Neue" fontSize="{title_font_sz}" fontFace="Bold" fontColor="1 1 1 1" strokeColor="0 0 0 1" strokeWidth="3" shadowColor="0 0 0 0.9" shadowOffset="2 -2" alignment="center"/>\n'
            "              </text-style-def>\n"
            f'              <text-style-def id="{act_id}">\n'
            f'                <text-style font="Helvetica Neue" fontSize="{title_active_sz}" fontFace="Bold" fontColor="{spec["fcpxml_active_rgb"]}" strokeColor="0 0 0 1" strokeWidth="4" shadowColor="0 0 0 0.95" shadowOffset="3 -3" alignment="center"/>\n'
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
    ffmpeg_burn_cmd = (
        f"ffmpeg -nostdin -y -i ./masters/{safe_proj}_shorts_9x16.mp4 "
        f'-vf "ass={ass_fname}" '
        "-c:v libx265 -preset slow -crf 17 -pix_fmt yuv420p10le -tag:v hvc1 "
        "-color_primaries bt709 -color_trc bt709 -colorspace bt709 "
        f"-c:a copy -movflags +faststart ./masters/{safe_proj}_shorts_9x16_karaoke.mp4"
    )

    timing_json = {
        "schema": "inlux.siliconcraft.karaoke_word_timing.v1",
        "project_name": project_name,
        "mode": "offline_local_stdlib",
        "theme": theme_id,
        "theme_label": spec["label"],
        "highlight_hex": spec["hex_active"],
        "timing_source": timing_source,
        "native_word_count": native_word_count,
        "estimated_word_count": estimated_word_count,
        "canvas": {"width": play_w, "height": play_h, "vertical_safe": vertical_safe, "margin_v_px": margin_v},
        "words_per_chunk": chunk_size,
        "total_chunks": chunk_counter,
        "total_words": len(word_events),
        "words": word_events,
    }

    return {
        "enabled": True,
        "mode": "offline_local_stdlib",
        "theme": theme_id,
        "theme_label": spec["label"],
        "highlight_hex": spec["hex_active"],
        "timing_source": timing_source,
        "native_word_count": native_word_count,
        "estimated_word_count": estimated_word_count,
        "word_bridge_report": filler_meta.get("word_bridge_report"),
        "words_per_chunk": chunk_size,
        "canvas_resolution": f"{play_w}x{play_h}",
        "margin_v_px": margin_v,
        "total_segments": len(segments),
        "total_chunks": chunk_counter,
        "total_words": len(word_events),
        "filler_scrub": {k: v for k, v in filler_meta.items() if k != "word_bridge_report"},
        "karaoke_ass": karaoke_ass,
        "karaoke_resolve_fcpxml": karaoke_fcpxml,
        "karaoke_resolve_text_plus_setting": build_resolve_text_plus_setting(
            style_name=f"{project_name}_Karaoke_{theme_id}",
            width=play_w,
            height=play_h,
        ),
        "karaoke_timing_json": timing_json,
        "ffmpeg_burn_karaoke_cmd": ffmpeg_burn_cmd,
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
