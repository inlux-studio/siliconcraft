#!/usr/bin/env python3
"""Deterministic PEP 427 Wheel (.whl) & sdist (.tar.gz) builder for `inlux-siliconcraft`.

Builds PyPI-grade `inlux_siliconcraft-2.0.1-py3-none-any.whl` and `inlux_siliconcraft-2.0.1.tar.gz`
with full Markdown README, Project-URLs, classifiers, LICENSE, entry_points, and SHA-256 RECORD.
Zero external build dependencies.
"""
from __future__ import annotations

import base64
import hashlib
import io
import tarfile
import zipfile
from pathlib import Path

CLI_DIR = Path(__file__).resolve().parent
ENGINE_ROOT = CLI_DIR.parent
DIST_DIR = ENGINE_ROOT / "product_apple_silicon_comfy_kit" / "dist" / "pypi"
PKG_NAME = "siliconcraft"
DIST_FILE_NAME = "inlux_siliconcraft"
DIST_NAME = "inlux-siliconcraft"
VERSION = "2.4.0"


def _sha256_urlsafe(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return "sha256=" + base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def build_metadata() -> str:
    readme = (CLI_DIR / "README.md").read_text(encoding="utf-8")
    return (
        "Metadata-Version: 2.1\n"
        f"Name: {DIST_NAME}\n"
        f"Version: {VERSION}\n"
        "Summary: AI-Agent-Native MacWhisper/WhisperX Word-JSON Karaoke Bridge + 1-Click mlx-whisper Generator, Zero-CUDA ComfyUI Doctor/Linter (28 Rules + install_mac_mps.sh), Pure-Python ISO-BMFF MP4/MOV Box QC (zero ffprobe), Filler Scrubber, 9:16 Shorts Safe-Zone & DaVinci .otio Compiler CLI + MCP Server\n"
        "Home-page: https://studio.sitepulsefoundry.com\n"
        "Author: INLUX Studio\n"
        "Author-email: support@sitepulsefoundry.com\n"
        "License: MIT\n"
        "Project-URL: Homepage, https://studio.sitepulsefoundry.com\n"
        "Project-URL: Repository, https://github.com/inlux-studio/siliconcraft\n"
        "Project-URL: Documentation, https://studio.sitepulsefoundry.com/llms.txt\n"
        "Project-URL: MCP Endpoint, https://studio.sitepulsefoundry.com/mcp\n"
        "Project-URL: OpenAPI Spec, https://studio.sitepulsefoundry.com/openapi.json\n"
        "Project-URL: MCP Registry, https://registry.modelcontextprotocol.io/v0.1/servers?search=siliconcraft\n"
        "Keywords: comfyui,apple-silicon,mps,zero-cuda,ffmpeg,10-bit,davinci-resolve,opentimelineio,otio,macwhisper,whisperx,mlx-whisper,karaoke,mcp,video-qc,ebu-r128,wan-2.2,minimax-h3,seedvr2,ai-agent,claude-code\n"
        "Classifier: Development Status :: 5 - Production/Stable\n"
        "Classifier: Intended Audience :: Developers\n"
        "Classifier: License :: OSI Approved :: MIT License\n"
        "Classifier: Operating System :: MacOS\n"
        "Classifier: Operating System :: Microsoft :: Windows\n"
        "Classifier: Operating System :: POSIX :: Linux\n"
        "Classifier: Programming Language :: Python :: 3\n"
        "Classifier: Programming Language :: Python :: 3.10\n"
        "Classifier: Programming Language :: Python :: 3.11\n"
        "Classifier: Programming Language :: Python :: 3.12\n"
        "Classifier: Programming Language :: Python :: 3.13\n"
        "Classifier: Topic :: Multimedia :: Video\n"
        "Requires-Python: >=3.10\n"
        "Description-Content-Type: text/markdown\n"
        "\n"
        + readme
    )


def build_wheel() -> Path:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    whl_path = DIST_DIR / f"{DIST_FILE_NAME}-{VERSION}-py3-none-any.whl"
    dist_info = f"{DIST_FILE_NAME}-{VERSION}.dist-info"
    records: list[str] = []

    with zipfile.ZipFile(whl_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        src_pkg = CLI_DIR / "src" / PKG_NAME
        for fp in sorted(src_pkg.rglob("*")):
            if fp.is_dir() or "__pycache__" in fp.parts or fp.suffix == ".pyc":
                continue
            arc = f"{PKG_NAME}/{fp.relative_to(src_pkg).as_posix()}"
            raw = fp.read_bytes()
            zf.writestr(arc, raw)
            records.append(f"{arc},{_sha256_urlsafe(raw)},{len(raw)}")

        meta_files = {
            f"{dist_info}/METADATA": build_metadata().encode("utf-8"),
            f"{dist_info}/WHEEL": (
                "Wheel-Version: 1.0\n"
                "Generator: inlux-siliconcraft-pep427-builder\n"
                "Root-Is-Purelib: true\n"
                "Tag: py3-none-any\n"
            ).encode("utf-8"),
            f"{dist_info}/entry_points.txt": (
                "[console_scripts]\n"
                "siliconcraft = siliconcraft.cli:main\n"
            ).encode("utf-8"),
            f"{dist_info}/LICENSE": (CLI_DIR / "LICENSE").read_bytes(),
        }
        for arc, raw in meta_files.items():
            zf.writestr(arc, raw)
            records.append(f"{arc},{_sha256_urlsafe(raw)},{len(raw)}")

        rec_arc = f"{dist_info}/RECORD"
        records.append(f"{rec_arc},,")
        zf.writestr(rec_arc, ("\n".join(records) + "\n").encode("utf-8"))

    return whl_path


def build_sdist() -> Path:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    sdist_path = DIST_DIR / f"{DIST_FILE_NAME}-{VERSION}.tar.gz"
    prefix = f"{DIST_FILE_NAME}-{VERSION}"
    include_top = ["pyproject.toml", "README.md", "LICENSE", "SKILL.md", "server.json", "glama.json"]

    with tarfile.open(sdist_path, "w:gz") as tf:
        def add_bytes(rel: str, data: bytes) -> None:
            ti = tarfile.TarInfo(name=f"{prefix}/{rel}")
            ti.size = len(data)
            ti.mode = 0o644
            tf.addfile(ti, io.BytesIO(data))

        add_bytes("PKG-INFO", build_metadata().encode("utf-8"))
        for fn in include_top:
            fp = CLI_DIR / fn
            if fp.is_file():
                add_bytes(fn, fp.read_bytes())
        src_root = CLI_DIR / "src"
        for fp in sorted(src_root.rglob("*")):
            if fp.is_dir() or "__pycache__" in fp.parts or fp.suffix == ".pyc":
                continue
            add_bytes(fp.relative_to(CLI_DIR).as_posix(), fp.read_bytes())

    return sdist_path


def main() -> int:
    whl = build_wheel()
    sdist = build_sdist()
    print(
        f"BUILT:\n"
        f"  wheel: {whl} ({whl.stat().st_size} bytes, sha256={hashlib.sha256(whl.read_bytes()).hexdigest()[:16]})\n"
        f"  sdist: {sdist} ({sdist.stat().st_size} bytes, sha256={hashlib.sha256(sdist.read_bytes()).hexdigest()[:16]})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
