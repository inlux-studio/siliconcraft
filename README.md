<!-- mcp-name: com.sitepulsefoundry.studio/siliconcraft -->

# INLUX Studio — `inlux-siliconcraft` (v2.1.0)

**AI-Agent-Native SRT-to-DaVinci `.otio` & Final Cut Pro `.fcpxml` J/L-Cut Compiler, 20-Rule Zero-CUDA ComfyUI Auto-Transpiler & 10-Bit Broadcast QC CLI + MCP Server.**

- **Website & Free Online Workbench:** https://studio.sitepulsefoundry.com
- **Free Online SRT ➔ DaVinci `.otio` / FCPXML Builder:** https://studio.sitepulsefoundry.com/tools/srt-to-timeline/
- **Free Online Broadcast QC Checker:** https://studio.sitepulsefoundry.com/tools/broadcast-qc/
- **Sample Deliverables Vault:** https://studio.sitepulsefoundry.com/samples/
- **45 Technical & Crash-Fix Playbooks:** https://studio.sitepulsefoundry.com/guides/
- **Remote Streamable HTTP MCP (9 Tools):** `https://studio.sitepulsefoundry.com/mcp`
- **Official MCP Registry:** `com.sitepulsefoundry.studio/siliconcraft` (Streamable HTTP + PyPI `stdio`)
- **Zero Video Upload:** All media probing and FFmpeg rendering execute 100% locally. Only lightweight 5–50 KB JSON/SRT payloads touch the cloud compiler.
- **Zero External Dependencies:** Pure Python 3.10+ standard library (with full Windows UTF-8 BOM `utf-8-sig` tolerance).

## Quick Install

```bash
pip install inlux-siliconcraft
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

## Core Commands

| Command | Cost | What It Does |
| :--- | :--- | :--- |
| `siliconcraft srt2timeline subs.srt --preview` | Free (3 clips) / 5 cr | Converts `.srt` / `.vtt` / YouTube chapters / scripts -> **6-track DaVinci Resolve `.otio` + Final Cut Pro `.fcpxml 1.10`** + J/L-cut FFmpeg script |
| `siliconcraft doctor` | Free | Checks Apple Silicon Unified RAM, Swap `<= 6 GB`, `iogpu.wired_limit_mb`, FFmpeg, and scans `ComfyUI/custom_nodes` + `models/` for CUDA/FP8 traps |
| `siliconcraft lint wf.json` | Free | Static **20-rule** detector for `int8_convrot`, `FP8/Float8/NVFP4`, `SageAttention`, BF16+LoRA `ModelPatcher` clone, **Wan 2.2 M4/M5 `uni_pc` color mush**, **LTX-2.3 black frame & PyAV Error 22**, and Wan `4n+1` frames |
| `siliconcraft qc video.mp4` | Free | Local `ffprobe` + `ebur128` + `blackdetect` QC gate (exits `2` on failure) |
| `siliconcraft transpile wf.json` | 5 credits | Auto-rewrites broken NVIDIA CUDA ComfyUI JSON into verified Zero-CUDA MPS JSON + Hugging Face manifest |
| `siliconcraft compile sb.json` | 10 credits | Compiles storyboard into **6-track DaVinci Resolve `.otio` + Final Cut Pro `.fcpxml 1.10`** + J/L-Cut 10-Bit `-14/-23/-24 LUFS` FFmpeg build script |
| `siliconcraft certify video.mp4` | 5 credits | Emits exact auto-fix FFmpeg command + SHA-256 signed HTML Delivery QC Certificate |
| `siliconcraft mcp` | Free | Runs local stdio MCP server |

## License

- Open-Core CLI & Stdio Bridge: MIT License
- Cloud Compiler & Offline Cinema Pro / Team Kits: Commercial License via [INLUX Studio](https://studio.sitepulsefoundry.com/#pricing) (Polar.sh Merchant of Record)
