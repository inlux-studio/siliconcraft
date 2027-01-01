<!-- mcp-name: com.sitepulsefoundry.studio/siliconcraft -->

# INLUX Studio — `inlux-siliconcraft` (v2.4.0)

**AI-Agent-Native MacWhisper / WhisperX / Faster-Whisper / `mlx-whisper` Word-Timestamp JSON Bridge (+ 1-Click `$0` Local Transcription Command Generator), 100% Offline Word-Level Karaoke Engine (`.ass` + Editable Resolve `.fcpxml 1.10`, replaces Submagic `$19–$39/mo` & Caption Pro), Zero-CUDA ComfyUI Auto-Setup & Linter (28 Rules + `install_mac_mps.sh`), Pure-Python ISO-BMFF MP4/MOV Container Box QC Probe (zero `ffprobe` needed, replaces Telestream Switch `$139/yr–$1,325+`), Filler-Word Scrubber (`um/uh/like/you know`), 16:9 ➔ 9:16 Shorts/Reels Safe-Zone Reframer & DaVinci Resolve `.otio` Compiler CLI + MCP Server.**

- **Website & RunComfy ROI Calculator:** https://studio.sitepulsefoundry.com
- **Free Browser MacWhisper Word-JSON Bridge, 1-Click `mlx-whisper` Generator, Word Karaoke, Silence/Filler Cutter & DaVinci `.otio`/`.fcpxml`:** https://studio.sitepulsefoundry.com/tools/srt-to-timeline/
- **Free Pure-JS MP4/MOV Box QC + 6-Platform Loudness Penalty Checker:** https://studio.sitepulsefoundry.com/tools/broadcast-qc/
- **Free 28-Rule CUDA ➔ Mac MPS Auto-Transpiler & `install_mac_mps.sh`:** https://studio.sitepulsefoundry.com/tools/cuda-to-mps/
- **11 Real Sample Deliverables Vault (incl. MacWhisper Word-JSON Demo):** https://studio.sitepulsefoundry.com/samples/
- **59 Technical & Crash-Fix Playbooks:** https://studio.sitepulsefoundry.com/guides/
- **Remote Streamable HTTP MCP (9 Tools):** `https://studio.sitepulsefoundry.com/mcp`
- **Official MCP Registry:** `com.sitepulsefoundry.studio/siliconcraft` (Streamable HTTP + PyPI `stdio`)
- **Zero Video Upload:** All media probing, ISO-BMFF box inspection, Word Karaoke generation, and FFmpeg rendering execute 100% locally. Only lightweight 5–50 KB JSON/SRT payloads touch the cloud compiler.
- **Zero External Dependencies:** Pure Python 3.10+ standard library (with full Windows UTF-8 BOM `utf-8-sig` tolerance).

## Quick Install

```bash
pip install --upgrade inlux-siliconcraft
# Or run ephemerally with uv:
uvx --from inlux-siliconcraft siliconcraft doctor --json
```

## Connect Claude Code / Cursor / Codex / Antigravity (`mcp.json`)

```json
{
  "mcpServers": {
    "inlux-siliconcraft": {
      "url": "https://studio.sitepulsefoundry.com/mcp",
      "headers": {
        "Authorization": "Bearer YOUR_SILICONCRAFT_KEY"
      }
    }
  }
}
```

Get a free 100-credit/month developer key in 1 command:

```bash
siliconcraft register --email developer@example.com
```

## Core Commands (`v2.4.0`)

| Command | Cost | What It Does |
| :--- | :--- | :--- |
| `siliconcraft whisper-cmd ./interview.mp4 --model large-v3-turbo` | **Free (100% Offline)** | Generates exact 1-click `$0` local Word-JSON transcription commands (`mlx-whisper` Apple Silicon Metal, `WhisperX`, `faster-whisper`, `whisper.cpp`) |
| `siliconcraft karaoke ./macwhisper.json --karaoke-theme hormozi_pop --karaoke-words 3 --aspect 9:16 --remove-fillers` | **Free (100% Offline)** | Natively reads **MacWhisper / WhisperX / Faster-Whisper / `mlx-whisper` / `whisper.cpp` Word-JSON** (`segments[].words[]`) OR `.srt`/`.vtt`: auto-repairs null/overlapping timestamps, strips fillers while preserving real word timings, and writes `MarginV=380` `.ass`, editable Resolve `.fcpxml 1.10`, Fusion `Text+ .setting` & Word Timing JSON |
| `siliconcraft qc video.mp4 --profile youtube_4k --container-only` | **Free (Zero ffprobe)** | Streaming pure-Python O(1)-seek ISO-BMFF MP4/MOV container box inspector (`moov`/`hvc1` vs `hev1`/`hvcC` 10-bit vs 8-bit/`avcC`/`colr` BT.709/`stts` VFR vs CFR/48kHz audio/`+faststart`). Automatically used as fallback whenever `ffprobe` is absent, or combined with `ffprobe` + `ebur128` + `blackdetect` for Netflix `-27 LKFS` / EBU R128 / ATSC A/85 (exits `2` on FAIL) |
| `siliconcraft srt2timeline subs.srt --subtitle-mode resolve_text_plus --remove-fillers --dual-aspect-shorts --karaoke-theme hormozi_pop --karaoke-words 3 --preview` | Free (3 clips) / 5 cr | Converts `.srt`/`.vtt`/chapters/scripts -> **6-track DaVinci Resolve `.otio` + Final Cut Pro `.fcpxml 1.10` + Word Karaoke pack + Fusion `TextPlus .setting`**, scrubs fillers, and emits **16:9 ➔ 9:16 Shorts Safe-Zone JSON + 10-bit FFmpeg script** (pass `--offline` for zero-network offline karaoke) |
| `siliconcraft transpile wf.json --ram 96 --out fixed_mps.json` | 5 credits | Auto-rewrites broken NVIDIA CUDA ComfyUI JSON (28 rules) into verified Zero-CUDA MPS JSON **+ 1-click `install_mac_mps.sh`** (auto-clones missing custom nodes & downloads verified Hugging Face GGUF/FP16 models locally) |
| `siliconcraft lint wf.json --ram 96` | Free | Static **28-rule** detector (works offline too!) catching `torch.compile`/`inductor` hangs, `FlexAttention`/`FlashAttn-3/4`, `bitsandbytes`/`torchao`/`aten::_int_mm`, aggressive `TeaCache` NaNs, `comfy_kitchen` FP8, `int8_convrot`, `MPSNDArray > INT_MAX`, Wan 2.2/2.7/3.0 `uni_pc` color mush & `4n+1`, LTX-2.3/2.5 black frames & PyAV Error 22 |
| `siliconcraft doctor --comfy-dir ~/ComfyUI --json` | Free | Audits Apple Silicon Unified RAM, Swap `<= 6 GB`, `iogpu.wired_limit_mb`, FFmpeg & local `custom_nodes`/`models/` |
| `siliconcraft compile sb.json --subtitle-mode resolve_text_plus --dual-aspect-shorts --karaoke-theme neon_cyber` | 10 credits | Compiles storyboard into 6-track `.otio`, `.fcpxml 1.10`, Word Karaoke pack, Resolve `Text+ .setting`, 10-bit J/L-Cut master script & 9:16 Shorts dual-aspect master |
| `siliconcraft certify video.mp4 --profile youtube_4k` | 5 credits | Emits exact auto-fix FFmpeg command + SHA-256 signed HTML Delivery QC Certificate with 6-Platform Simultaneous Loudness Penalty Matrix (also accepts `--container-only` when `ffprobe` is absent) |
| `siliconcraft mcp` | Free | Runs local 8-tool stdio MCP server (incl. offline MacWhisper Word-JSON Karaoke, `mlx-whisper` command generator & zero-ffprobe MP4/MOV container box probe) |

## License

- Open-Core CLI & Stdio Bridge: MIT License
- Cloud Compiler & Offline Cinema Pro / Team Kits: Commercial License via [INLUX Studio](https://studio.sitepulsefoundry.com/#pricing) (Polar.sh Merchant of Record)
