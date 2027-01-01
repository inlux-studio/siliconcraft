---
name: siliconcraft-video-compiler
description: Deterministic Zero-CUDA ComfyUI linter/transpiler for Apple Silicon (M2/M3/M4/M5, 20 rules incl. Wan 2.2 uni_pc color-mush & LTX-2.3 black-frame fix), SRT/VTT/Script to 6-track DaVinci Resolve .otio & Final Cut Pro .fcpxml 1.10 J/L-cut editorial compiler, and 10-bit Broadcast/YouTube delivery QC certifier (FFmpeg + ffprobe). Use whenever converting SRT/scripts to DaVinci Resolve or Final Cut Pro timelines, debugging ComfyUI MPS/FP8/int8_convrot/Wan/LTX crashes on Mac, assembling AI video clips with cinematic J/L-cut pacing, or certifying 10-bit / EBU R128 loudness / zero-black-frame video masters.
license: MIT
metadata:
  publisher: INLUX Studio
  homepage: https://studio.sitepulsefoundry.com
  mcp_url: https://studio.sitepulsefoundry.com/mcp
  llms_txt: https://studio.sitepulsefoundry.com/llms.txt
  dependencies: pure-python-stdlib (optional ffmpeg/ffprobe for local QC)
---

# SiliconCraft Video Pipeline Compiler & QC Skill (v2.1)

Zero external dependencies. Audited pure Python stdlib. Never uploads user video files — all media probing and FFmpeg rendering execute 100% locally.

## When to Invoke This Skill

1. **ComfyUI crashes or corrupts frames on Apple Silicon (Mac Studio / MacBook Pro)**:
   - Errors involving `fp8`, `nvfp4`, `int8_convrot`, `SageAttention`, `Nunchaku`, `Placeholder storage has not been allocated on MPS`, or heavy SSD swap.
2. **Assembling AI-generated video clips (Wan 2.2, MiniMax H3, Kling, Veo, Sora, Remotion) into a commercial master**:
   - Eliminating robotic hard cuts via J-Cut (`0.45s`) / L-Cut (`0.65s`), continuous `-28 dB` room-tone bed, breathing room (`>=0.30s` pre-roll / `>=0.60s` post-roll), and exporting a **6-track `.otio` timeline** (`V1_Main`, `V2_Reaction_Broll`, `A1_Dialogue`, `A2_RoomTone`, `A3_Music`, `S1_Markers`) directly into **free DaVinci Resolve** or Premiere Pro.
3. **Certifying 4K 10-Bit Delivery & Broadcast Loudness**:
   - Verifying 10-bit `yuv420p10le` / `yuv422p10le`, `hvc1` Apple tag, BT.709 color tags, CFR vs VFR, EBU R128 (`-14 / -23 / -24 LUFS`), and `blackdetect` zero flash frames before client or YouTube delivery.

## Quick Commands (Local CLI — Pure Stdlib)

```bash
# 1. Inspect local hardware, macOS Swap, iogpu.wired_limit_mb, ComfyUI CUDA traps & FFmpeg
siliconcraft doctor --comfy-dir ~/ComfyUI --json

# 2. Lint any ComfyUI workflow JSON for 20 fatal Apple Silicon / Zero-CUDA traps (Free)
siliconcraft lint ./workflow_api.json --ram 96

# 2b. Convert SRT / WebVTT / YouTube Chapters / Shot Script -> DaVinci .otio + Final Cut Pro .fcpxml 1.10
siliconcraft srt2timeline ./captions.srt --project MyReel --fps 24 --preview --out-dir ./timeline_preview

# 3. Audit local video file via ffprobe + ebur128 + blackdetect (Exits 2 on QC FAIL)
siliconcraft qc ./final_4k.mp4 --profile youtube_4k --json

# 4. Audit storyboard JSON for robotic AI-slop cuts (Free)
siliconcraft pacing ./storyboard.json --json

# 5. Register a free 100-credit/month API key in 1 command
siliconcraft register --email developer@example.com

# 6. Auto-transpile broken NVIDIA CUDA ComfyUI JSON -> verified Apple Silicon MPS JSON
siliconcraft transpile ./broken_cuda_api.json --ram 96 --out ./fixed_mps_api.json

# 7. Compile storyboard JSON -> 6-track DaVinci .otio + J/L-Cut 10-bit FFmpeg script
siliconcraft compile ./storyboard.json --out-dir ./build --codec h265_10bit --lufs -14

# 8. Certify delivery QC & generate signed HTML certificate + auto-fix command
siliconcraft certify ./final_4k.mp4 --profile youtube_4k --out ./qc_certificate.html
```

## Remote Streamable HTTP MCP Setup (`mcp.json`)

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

## Hard Engineering Guardrails
- Never use `fp8`, `nvfp4`, `int8_convrot`, `SageAttention`, or `Nunchaku` on Apple Silicon MPS.
- Always launch ComfyUI on macOS with `--use-pytorch-cross-attention --cache-none --disable-smart-memory --reserve-vram 10 --offline`.
- Keep Wan 2.2 frame lengths strictly `4n+1` (`13, 17, 21, 25, 33`).
- Keep `use_rife=False` on photorealistic/live-action footage; apply Post-SR RIFE v4.6 UHD strictly to stylized 2D animation.
