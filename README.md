<!-- mcp-name: com.sitepulsefoundry.studio/siliconcraft -->

# INLUX Studio — `inlux-siliconcraft` (v2.0.1)

**AI-Agent-Native Zero-CUDA ComfyUI Compiler, 6-Track DaVinci Resolve `.otio` J/L-Cut Engine & 10-Bit Broadcast QC CLI + MCP Server.**

- **Website:** https://studio.sitepulsefoundry.com
- **Troubleshooting Guides (30 Zero-CUDA & 10-Bit Playbooks):** https://studio.sitepulsefoundry.com/guides/
- **Remote Streamable HTTP MCP:** `https://studio.sitepulsefoundry.com/mcp`
- **Official MCP Registry:** `com.sitepulsefoundry.studio/siliconcraft` (Streamable HTTP + PyPI `stdio`)
- **Agent Discovery (`llms.txt`):** https://studio.sitepulsefoundry.com/llms.txt
- **Zero Video Upload:** All media probing and FFmpeg rendering execute 100% locally. Only lightweight 5–50 KB JSON payloads touch the cloud compiler.
- **Zero External Dependencies:** Pure Python 3.10+ standard library (with full Windows UTF-8 BOM `utf-8-sig` JSON tolerance).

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
| `siliconcraft doctor` | Free | Checks Apple Silicon Unified RAM, Swap `<= 6 GB`, `iogpu.wired_limit_mb`, FFmpeg, and scans `ComfyUI/custom_nodes` + `models/` for CUDA/FP8 traps |
| `siliconcraft lint wf.json` | Free | Static 15-rule detector for `int8_convrot`, `FP8/NVFP4`, `SageAttention`, BF16+LoRA `ModelPatcher` 2x RAM clone & Wan 2.2 non-`4n+1` frames |
| `siliconcraft qc video.mp4` | Free | Local `ffprobe` + `ebur128` + `blackdetect` QC gate (exits `2` on failure) |
| `siliconcraft transpile wf.json` | 5 credits | Auto-rewrites broken NVIDIA CUDA ComfyUI JSON into verified Zero-CUDA MPS JSON + Hugging Face manifest |
| `siliconcraft compile sb.json` | 10 credits | Compiles storyboard into **6-track DaVinci Resolve `.otio`** (`V1/V2/A1/A2 RoomTone/A3 Music/S1 Markers`) + J/L-Cut 10-Bit `-14/-23/-24 LUFS` FFmpeg build script |
| `siliconcraft certify video.mp4` | 5 credits | Emits exact auto-fix FFmpeg command + SHA-256 signed HTML Delivery QC Certificate |
| `siliconcraft mcp` | Free | Runs local stdio MCP server |

## License

- Open-Core CLI & Stdio Bridge: MIT License
- Cloud Compiler & Offline Cinema Pro / Team Kits: Commercial License via [INLUX Studio](https://studio.sitepulsefoundry.com/#pricing) (Polar.sh Merchant of Record)
