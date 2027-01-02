"""SiliconCraft Local Doctor — Hardware, macOS Swap/Wired Limit, ComfyUI CUDA-Trap & FFmpeg Scanner.

Pure Python stdlib. Cross-platform (macOS Apple Silicon deep checks + Windows/Linux support).
Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

FORBIDDEN_CUSTOM_NODE_NAMES = (
    "sageattention",
    "nunchaku",
    "flash-attn",
    "flash_attn",
    "triton",
    "tensorrt",
    "xformers",
)

FORBIDDEN_MODEL_TOKENS = ("int8_convrot", "nvfp4", "fp8_e4m3fn", "fp8_e5m2", "_fp8")


def _run_quiet(cmd: list[str], timeout: int = 5) -> str:
    try:
        res = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, check=False, timeout=timeout)
        return (res.stdout or "").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def parse_macos_swap_gb(raw: str) -> float:
    m = re.search(r"used\s*=\s*([0-9]+(?:\.[0-9]+)?)\s*([KMGTP])", raw or "", flags=re.IGNORECASE)
    if not m:
        return 0.0
    v = float(m.group(1))
    u = m.group(2).upper()
    if u == "K":
        return round(v / (1024 * 1024), 4)
    if u == "M":
        return round(v / 1024.0, 4)
    if u == "G":
        return round(v, 4)
    if u == "T":
        return round(v * 1024.0, 4)
    return 0.0


def recommended_wired_limit_mb(ram_gb: int) -> int:
    if ram_gb <= 32:
        reserve = 8
    elif ram_gb <= 64:
        reserve = 10
    elif ram_gb <= 96:
        reserve = 12
    else:
        reserve = 16
    return max(8, ram_gb - reserve) * 1024


def run_doctor(comfy_dir: Path | None = None) -> dict[str, Any]:
    """Inspect local machine, Apple Silicon wired GPU cap, swap, FFmpeg, and ComfyUI traps."""
    sys_name = platform.system()
    arch = platform.machine()
    is_apple_silicon = (sys_name == "Darwin" and arch == "arm64")

    ram_gb = 0
    swap_used_gb = 0.0
    swap_raw = ""
    wired_limit_mb: int | None = None
    chip_brand = platform.processor() or arch

    if sys_name == "Darwin":
        mem_raw = _run_quiet(["sysctl", "-n", "hw.memsize"])
        if mem_raw.isdigit():
            ram_gb = int(round(int(mem_raw) / (1024**3)))
        swap_raw = _run_quiet(["sysctl", "-n", "vm.swapusage"])
        swap_used_gb = parse_macos_swap_gb(swap_raw)
        wired_raw = _run_quiet(["sysctl", "-n", "iogpu.wired_limit_mb"])
        if wired_raw.isdigit():
            wired_limit_mb = int(wired_raw)
        brand_raw = _run_quiet(["sysctl", "-n", "machdep.cpu.brand_string"])
        if brand_raw:
            chip_brand = brand_raw

    ffmpeg_bin = shutil.which("ffmpeg") or ("/opt/homebrew/bin/ffmpeg" if Path("/opt/homebrew/bin/ffmpeg").is_file() else "")
    ffprobe_bin = shutil.which("ffprobe") or ("/opt/homebrew/bin/ffprobe" if Path("/opt/homebrew/bin/ffprobe").is_file() else "")

    checks: list[dict[str, Any]] = []
    if is_apple_silicon and ram_gb > 0:
        rec_mb = recommended_wired_limit_mb(ram_gb)
        if wired_limit_mb is None or wired_limit_mb == 0:
            checks.append({
                "id": "MACOS_WIRED_LIMIT_DEFAULT",
                "status": "WARN",
                "message": f"iogpu.wired_limit_mb is default (0). Recommend `sudo sysctl iogpu.wired_limit_mb={rec_mb}` for {ram_gb} GB Unified Memory.",
                "fix_cmd": f"sudo sysctl iogpu.wired_limit_mb={rec_mb}",
                "rollback_cmd": "sudo sysctl iogpu.wired_limit_mb=0",
            })
        elif wired_limit_mb < int(rec_mb * 0.85):
            checks.append({
                "id": "MACOS_WIRED_LIMIT_LOW",
                "status": "WARN",
                "message": f"iogpu.wired_limit_mb={wired_limit_mb} MB is below recommended {rec_mb} MB for {ram_gb} GB Mac.",
                "fix_cmd": f"sudo sysctl iogpu.wired_limit_mb={rec_mb}",
            })
        else:
            checks.append({
                "id": "MACOS_WIRED_LIMIT_OK",
                "status": "PASS",
                "message": f"iogpu.wired_limit_mb={wired_limit_mb} MB ({wired_limit_mb // 1024} GiB) properly unlocked.",
            })

        if swap_used_gb > 6.0:
            checks.append({
                "id": "MACOS_SWAP_HIGH",
                "status": "FAIL",
                "message": f"macOS Swap used ({swap_used_gb:.2f} GB) exceeds Golden 6.0 GB ceiling. Close memory-heavy apps or restart ComfyUI with --cache-none.",
            })
        else:
            checks.append({
                "id": "MACOS_SWAP_OK",
                "status": "PASS",
                "message": f"macOS Swap used ({swap_used_gb:.2f} GB) is inside Green Zone (<= 6.0 GB).",
            })

    if ffmpeg_bin and ffprobe_bin:
        checks.append({"id": "FFMPEG_READY", "status": "PASS", "message": f"FFmpeg & FFprobe found ({ffmpeg_bin})."})
    else:
        checks.append({
            "id": "FFMPEG_MISSING",
            "status": "WARN",
            "message": "ffmpeg/ffprobe not found on PATH. Install via `brew install ffmpeg` (macOS) for local QC and 10-bit mastering.",
        })

    # Scan ComfyUI directory if provided or present at ~/ComfyUI (defensive against minimal CI/Docker envs with no HOME/USERPROFILE)
    if comfy_dir:
        cdir = comfy_dir
    else:
        try:
            cdir = Path.home() / "ComfyUI"
        except RuntimeError:
            cdir = Path.cwd() / "ComfyUI"
    comfy_scan: dict[str, Any] = {"checked_path": str(cdir), "found": False, "cuda_traps": [], "bad_models": []}
    if cdir.is_dir() and (cdir / "main.py").is_file():
        comfy_scan["found"] = True
        cn_dir = cdir / "custom_nodes"
        if cn_dir.is_dir():
            has_gguf = False
            for entry in sorted(cn_dir.iterdir()):
                low = entry.name.lower()
                if "gguf" in low:
                    has_gguf = True
                for bad in FORBIDDEN_CUSTOM_NODE_NAMES:
                    if bad in low:
                        comfy_scan["cuda_traps"].append(entry.name)
            comfy_scan["has_comfyui_gguf"] = has_gguf
            if not has_gguf:
                checks.append({
                    "id": "MISSING_COMFYUI_GGUF",
                    "status": "WARN",
                    "message": "ComfyUI-GGUF custom node not detected. Required for Zero-CUDA MiniMax H3 / Wan 2.2 GGUF workflows.",
                })
            if comfy_scan["cuda_traps"]:
                checks.append({
                    "id": "CUDA_CUSTOM_NODES_DETECTED",
                    "status": "FAIL",
                    "message": f"Detected CUDA-only custom nodes on disk: {', '.join(comfy_scan['cuda_traps'])}.",
                })
        models_dir = cdir / "models"
        if models_dir.is_dir():
            for p in models_dir.rglob("*"):
                if p.is_file() and p.suffix.lower() in (".safetensors", ".ckpt", ".pt", ".bin"):
                    low = p.name.lower()
                    if any(tok in low for tok in FORBIDDEN_MODEL_TOKENS):
                        comfy_scan["bad_models"].append(str(p.relative_to(models_dir).as_posix()))
            if comfy_scan["bad_models"]:
                checks.append({
                    "id": "MPS_INCOMPATIBLE_MODELS_ON_DISK",
                    "status": "WARN",
                    "message": f"Found {len(comfy_scan['bad_models'])} FP8/NVFP4/int8_convrot weights in models/ that will crash Apple Silicon MPS if loaded.",
                })

    has_fail = any(c["status"] == "FAIL" for c in checks)
    return {
        "ok": not has_fail,
        "platform": {"os": sys_name, "arch": arch, "apple_silicon": is_apple_silicon, "chip": chip_brand, "ram_gb": ram_gb},
        "memory": {"swap_used_gb": swap_used_gb, "swap_raw": swap_raw, "wired_limit_mb": wired_limit_mb, "recommended_wired_limit_mb": recommended_wired_limit_mb(ram_gb) if ram_gb else None},
        "media_tools": {"ffmpeg": ffmpeg_bin, "ffprobe": ffprobe_bin},
        "comfyui": comfy_scan,
        "checks": checks,
    }
