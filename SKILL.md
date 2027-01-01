---
name: siliconcraft-video-compiler
description: Deterministic Zero-CUDA ComfyUI linter/transpiler for Apple Silicon (M2/M3/M4/M5, 28 rules incl. Wan 2.7/3.0, FLUX.3, LTX-2.5, torch.compile, FlexAttention, bitsandbytes/torchao, TeaCache + 1-click install_mac_mps.sh), zero-upload filler-word scrubber (um/uh/like/you know), 16:9->9:16 Shorts/Reels safe-zone reframer, Resolve Text+ SRT-to-DaVinci .otio/.fcpxml compiler, and 6-platform Broadcast/YouTube 10-bit QC certifier.
license: MIT
metadata:
  publisher: INLUX Studio
  homepage: https://studio.sitepulsefoundry.com
  mcp_url: https://studio.sitepulsefoundry.com/mcp
  llms_txt: https://studio.sitepulsefoundry.com/llms.txt
  dependencies: pure-python-stdlib (optional ffmpeg/ffprobe for local QC)
---

# SiliconCraft Video Pipeline Compiler & QC Skill (v2.2)

Zero external dependencies. Audited pure Python stdlib. Never uploads user video files — all media probing and FFmpeg rendering execute 100% locally.

## When to Invoke This Skill

1. **ComfyUI crashes or hangs at 0% GPU on Apple Silicon (Mac Studio / MacBook Pro)**:
   - Errors involving `torch.compile`/`inductor`, `FlexAttention`/`FlashAttn-3/4`, `bitsandbytes`/`torchao` (`aten::_int_mm`), `TeaCache` NaNs, `comfy_kitchen` FP8, `nvfp4`, `int8_convrot`, `MPSNDArray > INT_MAX`, `uni_pc` color mush, `LTX-2.5` black frames, or heavy SSD swap.
2. **Cleaning podcasts/interviews & repurposing 16:9 into 9:16 Shorts/Reels for FREE DaVinci Resolve**:
   - Scrubbing `um/uh/erm/you know/like` filler words & stutters, exporting 6-track `.otio` + editable FCPXML 1.10 Lane +2 titles + Fusion `Text+ .setting` macros, tagging golden quotes, and generating dual-aspect `1080x1920` Shorts/Reels/TikTok safe-zone FFmpeg masters.
3. **Certifying 4K 10-Bit Delivery & 6-Platform Broadcast Loudness**:
   - Checking YouTube (`-14`), Spotify (`-14`), Apple (`-16`), EBU R128 (`-23`), ATSC A/85 (`-24`), and Netflix (`-27 LKFS`), plus 10-bit `hvc1`, BT.709, CFR, and zero `blackdetect` flash frames.

## Quick Commands (Local CLI — Pure Stdlib)

```bash
# 1. Inspect local hardware, macOS Swap, iogpu.wired_limit_mb, ComfyUI traps & FFmpeg
siliconcraft doctor --comfy-dir ~/ComfyUI --json

# 2. Lint any ComfyUI workflow JSON for 28 Apple Silicon MPS traps (Free, works offline)
siliconcraft lint ./workflow_api.json --ram 96

# 3. Auto-transpile CUDA JSON -> verified MPS JSON + 1-click install_mac_mps.sh
siliconcraft transpile ./broken_cuda_api.json --ram 96 --out ./fixed_mps_api.json

# 4. Convert SRT/VTT/Script -> DaVinci .otio + Resolve Text+ + Scrub Fillers + 9:16 Shorts Master
siliconcraft srt2timeline ./interview.srt --project Ep01 --subtitle-mode resolve_text_plus \
  --remove-fillers --highlight --dual-aspect-shorts --shorts-focus center --out-dir ./resolve_build

# 5. Audit local video via ffprobe + ebur128 + blackdetect (Exits 2 on QC FAIL)
siliconcraft qc ./final_4k.mp4 --profile netflix_delivery

# 6. Certify delivery QC & emit SHA-256 signed HTML certificate + 6-platform loudness matrix
siliconcraft certify ./final_4k.mp4 --profile youtube_4k --out ./qc_certificate.html
```
