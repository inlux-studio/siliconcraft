---
name: siliconcraft-video-compiler
description: Deterministic MacWhisper/WhisperX/mlx-whisper Word-JSON to DaVinci Resolve Word-Level Karaoke & 6-track .otio bridge (+ 1-click $0 local transcription command generator), Zero-CUDA ComfyUI linter/transpiler for Apple Silicon (28 rules + 1-click install_mac_mps.sh), zero-ffprobe pure-Python ISO-BMFF MP4/MOV container box QC probe (hvc1/10-bit/BT.709/VFR), filler-word scrubber, 16:9->9:16 Shorts safe-zone reframer, and 6-platform Broadcast/YouTube 10-bit QC certifier.
license: MIT
metadata:
  publisher: INLUX Studio
  homepage: https://studio.sitepulsefoundry.com
  mcp_url: https://studio.sitepulsefoundry.com/mcp
  llms_txt: https://studio.sitepulsefoundry.com/llms.txt
  dependencies: pure-python-stdlib (optional ffmpeg/ffprobe for loudness & blackdetect; MP4/MOV container QC works 100% without ffprobe)
---

# SiliconCraft Video Pipeline Compiler & QC Skill (v5.0)

Zero external dependencies. Audited pure Python stdlib. Never uploads user video files — all ISO-BMFF MP4/MOV container probing, Word-Level Karaoke generation, and FFmpeg rendering execute 100% locally.

## When to Invoke This Skill

1. **ComfyUI crashes or hangs at 0% GPU on Apple Silicon (Mac Studio / MacBook Pro)**:
   - Errors involving `torch.compile`/`inductor`, `FlexAttention`/`FlashAttn-3/4`, `bitsandbytes`/`torchao` (`aten::_int_mm`), `TeaCache` NaNs, `comfy_kitchen` FP8, `nvfp4`, `int8_convrot`, `MPSNDArray > INT_MAX`, `uni_pc` color mush, `LTX-2.5` black frames, or heavy SSD swap.
2. **Zero-Jitter Word Karaoke, Resolve `.drfx` Title Pack, Transparent Alpha Overlays & Single-Master J/L-Cut Timelines**:
   - Building 100% native double-click Resolve `.drfx` 6-template Title Packs (`siliconcraft drfx`, zero OpenFX), converting ComfyUI API JSON to drag-and-drop UI Canvas JSON (`siliconcraft api-to-ui`), generating Zero-Jitter `WrapStyle: 0` / `MarginV=450` `.ass` + constant-`fontSize` `<adjust-transform>` Resolve `.fcpxml 1.10` + True Transparent 12-Bit ProRes 4444 Alpha `.mov` / VP9 Alpha `.webm` overlays (`--render-alpha prores|webm`), scrubbing fillers, and emitting single-master-clip relinked checkerboard J/L-Cut 6-track `.otio`/`.fcpxml`.
3. **Certifying 4K 10-Bit Delivery & Zero-ffprobe MP4/MOV Container QC (Telestream Switch alternative)**:
   - Streaming pure-Python O(1)-seek ISO-BMFF inspection (`hvc1` vs `hev1`, `hvcC` 10-bit vs 8-bit, `colr` BT.709, `stts` VFR drift, 48 kHz audio, `+faststart` moov-before-mdat) even on systems without `ffprobe`, plus 6-platform loudness (YouTube `-14`, Spotify `-14`, Apple `-16`, EBU R128 `-23`, ATSC A/85 `-24`, Netflix `-27 LKFS`).

## Quick Commands (Local CLI — Pure Stdlib)

```bash
# 0a. Build 100% native DaVinci Resolve .drfx 6-template Title Pack (100% offline)
siliconcraft drfx --out ./INLUX_SiliconCraft_Titles_v4.1.drfx

# 0c. Convert any ComfyUI API workflow into a Drag-and-Drop ComfyUI UI Canvas .json (100% offline)
siliconcraft api-to-ui ./workflow_api.json --out ./workflow_ui.json

# 0b. Generate 1-click $0 local Word-JSON transcription command (Apple Silicon mlx-whisper / WhisperX / faster-whisper)
siliconcraft whisper-cmd ./interview.mp4 --model large-v3-turbo --language auto

# 1. 100% Offline MacWhisper / WhisperX Word-JSON (or .srt) -> Zero-Jitter Karaoke + Optional ProRes 4444/VP9 Alpha Overlay
siliconcraft karaoke ./transcripts/interview.json --project Clip01 --karaoke-theme hormozi_pop --aspect 9:16 --remove-fillers --render-alpha prores --out-dir ./karaoke_out

# 2. Zero-ffprobe Pure-Python ISO-BMFF MP4/MOV Container QC (hvc1 / 10-bit / BT.709 / VFR / 48kHz; exits 2 on FAIL)
siliconcraft qc ./final_4k.mp4 --profile youtube_4k --container-only

# 3. Inspect local hardware, macOS Swap, iogpu.wired_limit_mb, ComfyUI traps & FFmpeg
siliconcraft doctor --comfy-dir ~/ComfyUI --json

# 4. Lint any ComfyUI workflow JSON for 28 Apple Silicon MPS traps (Free, works offline)
siliconcraft lint ./workflow_api.json --ram 96

# 5. Auto-transpile CUDA JSON -> verified MPS JSON + 1-click install_mac_mps.sh
siliconcraft transpile ./broken_cuda_api.json --ram 96 --out ./fixed_mps_api.json

# 6. Convert SRT/VTT/Word-JSON -> Single-Master J/L-Cut DaVinci .otio + Zero-Jitter Karaoke + Resolve Text+ + Scrub Fillers + 9:16 Shorts Master
siliconcraft srt2timeline ./interview.srt --project Ep01 --source-media ./interview_4k.mp4 --subtitle-mode resolve_text_plus \
  --remove-fillers --highlight --dual-aspect-shorts --karaoke-theme hormozi_pop --out-dir ./resolve_build

# 7. Certify delivery QC & emit SHA-256 signed HTML certificate + 6-platform loudness matrix
siliconcraft certify ./final_4k.mp4 --profile netflix_delivery --out ./qc_certificate.html
```
