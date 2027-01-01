<!-- mcp-name: com.sitepulsefoundry.studio/siliconcraft -->

# INLUX Studio — `inlux-siliconcraft` (v2.2.0)

**AI-Agent-Native Zero-CUDA ComfyUI Auto-Setup & Linter (28 Rules + 1-Click `install_mac_mps.sh`), Filler-Word Scrubber (`um/uh/like/you know`), 16:9 ➔ 9:16 Shorts/Reels Safe-Zone Reframer, Resolve `Text+` SRT-to-DaVinci `.otio`/`.fcpxml` Compiler & 6-Platform Broadcast QC CLI + MCP Server.**

- **Website & RunComfy ROI Calculator:** https://studio.sitepulsefoundry.com
- **Free Browser Silence Cutter, Filler Scrubber, 9:16 Shorts Safe-Zone & SRT ➔ `.otio`/`.fcpxml`:** https://studio.sitepulsefoundry.com/tools/srt-to-timeline/
- **Free 6-Platform Loudness Penalty & Broadcast QC Checker:** https://studio.sitepulsefoundry.com/tools/broadcast-qc/
- **Free 28-Rule CUDA ➔ Mac MPS Auto-Transpiler & `install_mac_mps.sh`:** https://studio.sitepulsefoundry.com/tools/cuda-to-mps/
- **8 Real Sample Deliverables Vault:** https://studio.sitepulsefoundry.com/samples/
- **55 Technical & Crash-Fix Playbooks:** https://studio.sitepulsefoundry.com/guides/
- **Remote Streamable HTTP MCP (9 Tools):** `https://studio.sitepulsefoundry.com/mcp`
- **Official MCP Registry:** `com.sitepulsefoundry.studio/siliconcraft` (Streamable HTTP + PyPI `stdio`)
- **Zero Video Upload:** All media probing and FFmpeg rendering execute 100% locally. Only lightweight 5–50 KB JSON/SRT payloads touch the cloud compiler.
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

## Core Commands (`v2.2.0`)

| Command | Cost | What It Does |
| :--- | :--- | :--- |
| `siliconcraft srt2timeline subs.srt --subtitle-mode resolve_text_plus --remove-fillers --dual-aspect-shorts --preview` | Free (3 clips) / 5 cr | Converts `.srt`/`.vtt`/chapters/scripts -> **6-track DaVinci Resolve `.otio` + Final Cut Pro `.fcpxml 1.10` + Fusion `TextPlus .setting`**, scrubs `um/uh/like/you know` fillers, and emits **16:9 ➔ 9:16 Shorts/Reels/TikTok Safe-Zone JSON + 10-bit FFmpeg script** |
| `siliconcraft transpile wf.json --ram 96 --out fixed_mps.json` | 5 credits | Auto-rewrites broken NVIDIA CUDA ComfyUI JSON (28 rules) into verified Zero-CUDA MPS JSON **+ 1-click `install_mac_mps.sh`** (auto-clones missing custom nodes & downloads verified Hugging Face GGUF/FP16 models locally) |
| `siliconcraft lint wf.json --ram 96` | Free | Static **28-rule** detector (works offline too!) catching `torch.compile`/`inductor` hangs, `FlexAttention`/`FlashAttn-3/4`, `bitsandbytes`/`torchao`/`aten::_int_mm`, aggressive `TeaCache` NaNs, `comfy_kitchen` FP8, `int8_convrot`, `MPSNDArray > INT_MAX`, Wan 2.2/2.7/3.0 `uni_pc` color mush & `4n+1`, LTX-2.3/2.5 black frames & PyAV Error 22 |
| `siliconcraft doctor --comfy-dir ~/ComfyUI --json` | Free | Audits Apple Silicon Unified RAM, Swap `<= 6 GB`, `iogpu.wired_limit_mb`, FFmpeg & local `custom_nodes`/`models/` |
| `siliconcraft qc video.mp4 --profile netflix_delivery` | Free | Local `ffprobe` + `ebur128` + `blackdetect` QC gate for YouTube 4K, EBU R128 (`-23`), ATSC A/85 (`-24`), Netflix (`-27 LKFS`), ProRes HQ & Vertical Social (exits `2` on failure) |
| `siliconcraft compile sb.json --subtitle-mode resolve_text_plus --dual-aspect-shorts` | 10 credits | Compiles storyboard into 6-track `.otio`, `.fcpxml 1.10`, Resolve `Text+ .setting`, 10-bit J/L-Cut master script & 9:16 Shorts dual-aspect master |
| `siliconcraft certify video.mp4 --profile youtube_4k` | 5 credits | Emits exact auto-fix FFmpeg command + SHA-256 signed HTML Delivery QC Certificate with 6-Platform Simultaneous Loudness Penalty Matrix |
| `siliconcraft mcp` | Free | Runs local stdio MCP server |

## License

- Open-Core CLI & Stdio Bridge: MIT License
- Cloud Compiler & Offline Cinema Pro / Team Kits: Commercial License via [INLUX Studio](https://studio.sitepulsefoundry.com/#pricing) (Polar.sh Merchant of Record)
