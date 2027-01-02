<!-- mcp-name: com.sitepulsefoundry.studio/siliconcraft -->

# INLUX Studio — `inlux-siliconcraft` (v2.6.0)

**AI-Agent-Native Single-Master-Clip J/L-Cut `.fcpxml 1.10` & 6-Track DaVinci Resolve `.otio` Compiler, 6-Template Pure-Native DaVinci Resolve `.drfx` Title Pack Builder (zero OpenFX), Drag-and-Drop ComfyUI UI Canvas Converter (`api-to-ui`), True 12-Bit ProRes 4444 Alpha `.mov` & VP9 Alpha `.webm` Local Karaoke Renderer, Zero-Jitter Constant-Size Karaoke Engine (MacWhisper / WhisperX / Faster-Whisper / `mlx-whisper` Word-JSON Bridge), Zero-CUDA ComfyUI Auto-Setup & Linter (28 Rules + `install_mac_mps.sh`), Pure-Python ISO-BMFF MP4/MOV Container Box QC Probe (zero `ffprobe` needed), Filler-Word Scrubber & 16:9 → 9:16 Shorts Safe-Zone Reframer CLI + Stdio MCP Server.**

- **Website & RunComfy ROI Calculator:** https://studio.sitepulsefoundry.com
- **Free Browser MacWhisper Word-JSON Bridge, 1-Click `mlx-whisper` Generator, Word Karaoke, Silence/Filler Cutter & DaVinci `.otio`/`.fcpxml`:** https://studio.sitepulsefoundry.com/tools/srt-to-timeline/
- **Free Pure-JS MP4/MOV Box QC + 6-Platform Loudness Penalty Checker:** https://studio.sitepulsefoundry.com/tools/broadcast-qc/
- **Free 28-Rule CUDA ➔ Mac MPS Auto-Transpiler & `install_mac_mps.sh`:** https://studio.sitepulsefoundry.com/tools/cuda-to-mps/
- **20 Real Verified Sample Deliverables Vault (incl. 9:16 H.264 Proof MP4, 12-Bit ProRes 4444 Alpha `.mov`, VP9 Alpha `.webm`, 6-Template Native Resolve `.drfx`, Drag-and-Drop ComfyUI UI Canvas `.json` & Single-Master J/L-Cut `.fcpxml`):** https://studio.sitepulsefoundry.com/samples/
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

## Core Commands (`v2.5.0`)

| Command | Cost | What It Does |
| :--- | :--- | :--- |
| `siliconcraft drfx --out ./INLUX_SiliconCraft_Titles_v4.0.drfx` | **Free (100% Offline)** | Builds a genuine double-click DaVinci Resolve `.drfx` Fusion `Text+` Title Pack (4 templates: Word-Pop, Clean Cinema, Hook Banner, Speaker-2; Free & Studio) |
| `siliconcraft whisper-cmd ./interview.mp4 --model large-v3-turbo` | **Free (100% Offline)** | Generates exact 1-click `$0` local Word-JSON transcription commands (`mlx-whisper` Apple Silicon Metal, `WhisperX`, `faster-whisper`, `whisper.cpp`) |
| `siliconcraft karaoke ./macwhisper.json --karaoke-theme hormozi_pop --aspect 9:16 --remove-fillers --render-alpha prores` | **Free (100% Offline)** | Natively reads **MacWhisper / WhisperX / Faster-Whisper / `mlx-whisper` / `whisper.cpp` Word-JSON** OR `.srt`/`.vtt`: writes Zero-Jitter `WrapStyle: 0` / `MarginV=450` `.ass`, constant-`fontSize` `<adjust-transform>` Resolve `.fcpxml 1.10`, Fusion `.setting`, AND optionally renders **True Transparent ProRes 4444 Alpha `.mov` (`yuva444p10le`) or VP9 Alpha `.webm`** via local FFmpeg (`--render-alpha prores|webm`) |
| `siliconcraft qc video.mp4 --profile youtube_4k --container-only` | **Free (Zero ffprobe)** | Streaming pure-Python O(1)-seek ISO-BMFF MP4/MOV container box inspector (`moov`/`hvc1` vs `hev1`/`hvcC` 10-bit vs 8-bit/`avcC`/`colr` BT.709/`stts` VFR vs CFR/48kHz audio/`+faststart`). Automatically used as fallback whenever `ffprobe` is absent, or combined with `ffprobe` + `ebur128` + `blackdetect` for Netflix `-27 LKFS` / EBU R128 / ATSC A/85 (exits `2` on FAIL) |
| `siliconcraft srt2timeline subs.srt --source-media ./interview_4k.mp4 --subtitle-mode resolve_text_plus --remove-fillers --dual-aspect-shorts --karaoke-theme hormozi_pop --preview` | Free (3 clips) / 5 cr | Converts `.srt`/`.vtt`/Word-JSON -> **Single-Master-Clip Relinked + Real Checkerboard Split-Edit J/L-Cut 6-Track DaVinci Resolve `.otio` + `.fcpxml 1.10` + Zero-Jitter Karaoke + Fusion `.setting`**, scrubs fillers, and emits **16:9 → 9:16 Shorts Safe-Zone JSON + 10-bit FFmpeg script** (pass `--offline` for zero-network offline karaoke) |
| `siliconcraft transpile wf.json --ram 96 --out fixed_mps.json` | 5 credits | Auto-rewrites broken NVIDIA CUDA ComfyUI JSON (28 rules) into verified Zero-CUDA MPS JSON **+ 1-click `install_mac_mps.sh`** (auto-clones missing custom nodes & downloads verified Hugging Face GGUF/FP16 models locally) |
| `siliconcraft lint wf.json --ram 96` | Free | Static **28-rule** detector (works offline too!) catching `torch.compile`/`inductor` hangs, `FlexAttention`/`FlashAttn-3/4`, `bitsandbytes`/`torchao`/`aten::_int_mm`, aggressive `TeaCache` NaNs, `comfy_kitchen` FP8, `int8_convrot`, `MPSNDArray > INT_MAX`, Wan 2.2/2.7/3.0 `uni_pc` color mush & `4n+1`, LTX-2.3/2.5 black frames & PyAV Error 22 |
| `siliconcraft doctor --comfy-dir ~/ComfyUI --json` | Free | Audits Apple Silicon Unified RAM, Swap `<= 6 GB`, `iogpu.wired_limit_mb`, FFmpeg & local `custom_nodes`/`models/` |
| `siliconcraft compile sb.json --subtitle-mode resolve_text_plus --dual-aspect-shorts --karaoke-theme neon_cyber` | 10 credits | Compiles storyboard into 6-track `.otio`, `.fcpxml 1.10`, Word Karaoke pack, Resolve `Text+ .setting`, 10-bit J/L-Cut master script & 9:16 Shorts dual-aspect master |
| `siliconcraft certify video.mp4 --profile youtube_4k` | 5 credits | Emits exact auto-fix FFmpeg command + SHA-256 signed HTML Delivery QC Certificate with 6-Platform Simultaneous Loudness Penalty Matrix (also accepts `--container-only` when `ffprobe` is absent) |
| `siliconcraft mcp` | Free | Runs local **9-tool** stdio MCP server (incl. Resolve `.drfx` builder, offline MacWhisper Word-JSON Karaoke + Alpha renderer, `mlx-whisper` command generator & zero-ffprobe MP4/MOV container box probe) |

## License

- Open-Core CLI & Stdio Bridge: MIT License
- Cloud Compiler & Offline Cinema Pro / Team Kits: Commercial License via [INLUX Studio](https://studio.sitepulsefoundry.com/#pricing) (Polar.sh Merchant of Record)
