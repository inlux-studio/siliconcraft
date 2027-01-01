"""SiliconCraft Thin HTTP Client for Remote Cloud Compiler API (JSON-only, Zero Video Upload).

Copyright (c) 2027 INLUX Studio. All rights reserved.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any

from . import __version__

DEFAULT_API_BASE = "https://studio.sitepulsefoundry.com"


class SiliconCraftClient:
    def __init__(self, api_base: str | None = None, api_key: str | None = None, timeout: float = 25.0) -> None:
        self.api_base = (api_base or os.environ.get("SILICONCRAFT_API_BASE") or DEFAULT_API_BASE).rstrip("/")
        self.api_key = (api_key or os.environ.get("SILICONCRAFT_API_KEY") or "").strip()
        self.timeout = timeout

    def _call(self, method: str, path: str, payload: dict[str, Any] | None = None) -> tuple[int, dict[str, Any]]:
        url = f"{self.api_base}{path}"
        headers = {"User-Agent": f"inlux-siliconcraft-cli/{__version__}", "Accept": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        data = None
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            try:
                return exc.code, json.loads(raw)
            except Exception:
                return exc.code, {"error": raw or f"HTTP {exc.code}"}

    def register_free_key(self, email: str) -> tuple[int, dict[str, Any]]:
        return self._call("POST", "/api/v1/keys/register", {"email": email})

    def lint(self, workflow: dict[str, Any], target_ram_gb: int = 96) -> tuple[int, dict[str, Any]]:
        return self._call("POST", "/api/v1/lint", {"workflow": workflow, "target_ram_gb": target_ram_gb})

    def pacing(self, shots: list[dict[str, Any]], quality_tier: str = "balanced_default", fps: float = 24.0) -> tuple[int, dict[str, Any]]:
        return self._call("POST", "/api/v1/pacing", {"shots": shots, "quality_tier": quality_tier, "fps": fps})

    def transpile(self, workflow: dict[str, Any], target_ram_gb: int = 96, prefer_turbo_gguf: bool = True) -> tuple[int, dict[str, Any]]:
        return self._call("POST", "/api/v1/transpile", {"workflow": workflow, "target_ram_gb": target_ram_gb, "prefer_turbo_gguf": prefer_turbo_gguf})

    def compile_cinema_cut(self, manifest: dict[str, Any], **kwargs: Any) -> tuple[int, dict[str, Any]]:
        return self._call("POST", "/api/v1/compile-cinema-cut", {"manifest": manifest, **kwargs})

    def srt_to_timeline(self, source_text: str, **kwargs: Any) -> tuple[int, dict[str, Any]]:
        return self._call("POST", "/api/v1/srt-to-timeline", {"source_text": source_text, **kwargs})

    def certify_qc(self, telemetry: dict[str, Any], profile: str = "youtube_4k", input_path: str = "input.mp4", output_path: str = "master.mp4", include_html: bool = True) -> tuple[int, dict[str, Any]]:
        return self._call("POST", "/api/v1/certify-qc", {
            "telemetry": telemetry,
            "profile": profile,
            "input_path": input_path,
            "output_path": output_path,
            "include_html": include_html,
        })
