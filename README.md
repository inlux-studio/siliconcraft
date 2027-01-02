<!-- mcp-name: com.sitepulsefoundry.studio/siliconcraft -->

# INLUX Studio — `inlux-siliconcraft` (`v5.0` · CLI `3.2.0`)

**Stop paying \$1,000+/yr in cloud caption & silence-cutter subscriptions. Own a 100% offline Apple Silicon & Cross-Platform post-production engine.**

One command turns a raw multi-GB interview or podcast into a dead-air-trimmed DaVinci Resolve / Final Cut Pro timeline, 10-template trapezoidal AnimCurves `.drfx` Title Pack, **Zero-libass CJK + Latin 1.14x word-bounce MP4 / 12-bit ProRes 4444 Alpha / VP9 Alpha**, and a 6-platform EBU R128 Broadcast QC report — with **0 bytes uploaded**.

```bash
pip install --upgrade inlux-siliconcraft

# 1-Command Offline Auto-Edit: Broadcast QC + FFmpeg Silence Cut + Local Whisper/SRT
#   + Resolve .fcpxml/.otio/.drfx + Zero-libass CJK+Latin 1.14x Burned MP4
siliconcraft auto-edit ./interview_4k.mov --aspect 9:16 --render-alpha prores

# Or launch the Zero-Terminal 4-Tab Local Studio GUI (native Finder/Explorer picker)
siliconcraft studio
```

---

## Why Editors Switch from Monthly SaaS to INLUX SiliconCraft `v5.0`

| Capability | Cloud Subscriptions (Submagic + AutoCut + MotionVFX + Telestream) | INLUX SiliconCraft `v5.0` (100% Offline) |
| :--- | :--- | :--- |
| **Word-Level Karaoke + CJK+Latin 1.14x Pop** | \$19–\$39/mo (uploads footage to cloud) | **Zero-libass local FFmpeg + Pillow RGBA** (works on stock Homebrew macOS FFmpeg) |
| **Multi-GB Silence & Dead-Air Cutting** | \$9–\$29/mo (browser RAM crashes on ProRes) | **O(1)-RAM FFmpeg `silencedetect`** -> Single-Master `.fcpxml 1.10` & `.otio` |
| **DaVinci Resolve Animated Titles (`.drfx`)** | \$69–\$199 per pack | **10 Trapezoidal AnimCurves (`Mirror=0`) + 10 PNG thumbs** (12 Inspector controls) |
| **10-Bit Broadcast & 6-Platform LUFS QC** | \$49–\$139/yr | **Pure-Python ISO-BMFF Box Probe + `ffprobe`/EBU R128 + SHA-256 HTML Cert** |
| **ComfyUI Apple Silicon Zero-CUDA Suite** | \$29.99/mo + \$7.49/hr cloud GPU | **28-Rule Linter + 11 Mac-Validated UI Canvases + 25/25 Ungated HF Models** |
| **Total Annual Cost** | **\$1,015+/yr recurring** | **\$0 Open-Core CLI** · **\$29 Core / \$79 Cinema Pro / \$199 Studio Team (1-time buyout)** |

- **Live Free Browser Tools & ROI Calculator:** https://studio.sitepulsefoundry.com
- **Inspect 22 Real Unwatermarked Deliverables (`.drfx`, 9:16 CJK+Latin MP4, ProRes 4444 Alpha, VP9 Alpha, `.otio`, `.fcpxml`):** https://studio.sitepulsefoundry.com/samples/
- **Free Browser Timeline & Karaoke Studio:** https://studio.sitepulsefoundry.com/tools/srt-to-timeline/
- **Free Browser 10-Bit MP4/MOV Box QC:** https://studio.sitepulsefoundry.com/tools/broadcast-qc/
- **Free 28-Rule CUDA -> Mac MPS Transpiler:** https://studio.sitepulsefoundry.com/tools/cuda-to-mps/
- **Official MCP Registry:** `com.sitepulsefoundry.studio/siliconcraft` (`5.0.0` · 10 Remote HTTP + 13 Local Stdio tools)

---

## Quick Start (`uvx` or `pip`)

```bash
pip install --upgrade inlux-siliconcraft
# Optional for broadcast TrueType CJK+Latin captions & Apple Silicon GPU transcription:
pip install Pillow mlx-whisper

# Inspect Apple Silicon RAM/Swap/Wired limit, FFmpeg, Pillow & ComfyUI traps
uvx --from inlux-siliconcraft siliconcraft doctor --json
```

## Core Commands (`v5.0` / CLI `3.2.0`)

| Command | Offline / Cost | What It Does |
| :--- | :--- | :--- |
| `siliconcraft auto-edit video.mov --aspect 9:16` | **100% Offline (Free)** | End-to-end 1-command production: QC probe + FFmpeg `silencedetect` + local Whisper/SRT + Single-Master `.fcpxml`/`.otio` + 10-template `.drfx` + Zero-libass CJK+Latin Burned MP4 (`--render-alpha prores\|webm`, `--auto-fix-qc`) |
| `siliconcraft silence-cut podcast.mov --noise-db -32` | **100% Offline (Free)** | Streams FFmpeg `silencedetect` with O(1) RAM over multi-GB ProRes/MOV -> DaVinci Resolve `.fcpxml 1.10` + `.otio` + exact dead-air seconds saved |
| `siliconcraft transcribe interview.mov` | **100% Offline (Free)** | Directly executes local `mlx-whisper` (Apple Silicon GPU) or `whisper-cli` -> word-level timestamp JSON (zero upload) |
| `siliconcraft studio` | **100% Offline (Free)** | Launches the 4-Tab Local Studio GUI on `127.0.0.1` with native Finder/Explorer file picker, FFmpeg Silence Cut, Zero-libass render & Broadcast QC |
| `siliconcraft karaoke words.json --render-burn raw.mp4` | **100% Offline (Free)** | Reads MacWhisper / WhisperX / `mlx-whisper` JSON or `.srt`, writes `.ass` + Resolve `.fcpxml 1.10`, and renders Zero-libass CJK+Latin Burned MP4 or ProRes 4444 / VP9 `alpha_mode=1` Alpha |
| `siliconcraft drfx --out ./INLUX_SiliconCraft_Titles_v5.0.drfx` | **100% Offline (Free)** | Generates double-click DaVinci Resolve `.drfx` pack (10 trapezoidal AnimCurves `Mirror=0` templates + 10 PNG thumbs + 12 Inspector controls) |
| `siliconcraft qc master.mp4 --profile youtube_4k` | **100% Offline (Free)** | `ffprobe` + EBU R128 + `blackdetect` OR zero-ffprobe pure-Python ISO-BMFF box inspector (`hvc1`/10-bit/BT.709/VFR; exits `2` on FAIL) |
| `siliconcraft lint workflow.json --ram 96` | **100% Offline (Free)** | Static 28-rule Zero-CUDA ComfyUI linter catching `torch.compile`, `FlexAttention`, `bitsandbytes`, `FP8`, Wan `uni_pc` mush & LTX PyAV Error 22 |
| `siliconcraft api-to-ui wf_api.json` | **100% Offline (Free)** | Converts ComfyUI API JSON -> drag-and-drop LiteGraph v0.4 UI Canvas `.json` |
| `siliconcraft sync-drop --drop-id 2027-01` | Subscriber (`$9/mo`) | Pulls & unpacks monthly distinct Mac-validated ComfyUI workflow + 5 exclusive `.drfx` templates (`SILICONCRAFT_API_KEY`) |
| `siliconcraft mcp` | **100% Offline (Free)** | Runs local **13-tool** Stdio MCP server for Claude Code, Cursor, Codex & Antigravity |

## Connect AI Coding Agents (`mcp.json`)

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

Obtain a free 100-credit/month developer key in 1 command:

```bash
siliconcraft register --email you@studio.com
```

## Full Offline Suites (One-Time Buyout — Zero Recurring Rent)

- **Core Kit (\$29 one-time):** 11 Mac-validated ComfyUI API+UI workflows + 25/25 ungated HF model auditor + 10-template `.drfx` + Auto-Venv Local Studio GUI + 500 cloud credits.
- **Cinema Pro (\$79 one-time):** Everything in Core + full offline `siliconcraft_core` engine + 6-Track Single-Master J/L-Cut `.otio`/`.fcpxml` + 10-Bit BT.709 mastering + 2,000 credits.
- **Studio Team (\$199 one-time):** Everything in Cinema Pro + 10-seat agency license + verified zero-crash Docker Compose self-hosted MCP server + 6,000 credits.
- **Monthly Drops (\$9/mo optional):** Distinct monthly Mac-validated ComfyUI workflow + 5 exclusive `.drfx` templates + 1,000 credits/mo.

Compare & download live samples at https://studio.sitepulsefoundry.com/#pricing

## License

- Open-Core CLI & Stdio MCP Bridge: MIT License
- Offline Cinema Pro / Studio Team Kits & Commercial Self-Host Bundle: Commercial License via [INLUX Studio](https://studio.sitepulsefoundry.com/#pricing) (Polar.sh Merchant of Record)
