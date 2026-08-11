"""Environment capture and Ollama endpoint probing."""
from __future__ import annotations

import hashlib
import json
import platform
import socket
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from . import paths

TRACKED = ["numpy", "scipy", "matplotlib", "pandas", "PyYAML", "pytest", "pillow", "nbformat"]


def _sha256(p: Path) -> str | None:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None


def _pkg(name: str) -> str | None:
    try:
        return version(name)
    except PackageNotFoundError:
        return None


def capture(run_dir: Path, cfg_summary: dict[str, Any]) -> dict[str, Any]:
    env = {
        "captured_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "host": socket.gethostname(),
        "platform": platform.platform(),
        "python": {"version": sys.version, "executable": Path(sys.executable).name,
                   "in_venv": sys.prefix != sys.base_prefix},
        "packages": {n: _pkg(n) for n in TRACKED},
        "project": paths.PROJECT,
        "frozen_inputs": {
            "prompt_file_sha256": _sha256(paths.PROMPT),
            "schema_file_sha256": _sha256(paths.SCHEMA),
            "events_sha256": _sha256(paths.EVENTS),
            "gold_sha256": _sha256(paths.GOLD),
        },
        "config": cfg_summary,
    }
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "environment.json").write_text(json.dumps(env, indent=2), encoding="utf-8")
    return env


def _get(url: str, timeout: float) -> dict[str, Any]:
    with urllib.request.urlopen(urllib.request.Request(url), timeout=timeout) as r:
        return json.loads(r.read())


def probe(endpoint: str, model: str, timeout: float = 15.0) -> dict[str, Any]:
    """Reachability, server version, whether `model` is pulled, and its digest."""
    out: dict[str, Any] = {"endpoint": endpoint, "model": model, "reachable": False,
                           "ollama_version": None, "model_present": False, "digest": None,
                           "available_models": [], "error": None}
    try:
        out["ollama_version"] = _get(f"{endpoint}/api/version", timeout).get("version")
        tags = _get(f"{endpoint}/api/tags", timeout)
        out["reachable"] = True
    except (urllib.error.URLError, OSError, ValueError) as e:
        out["error"] = f"{type(e).__name__}: {e}"
        return out
    for m in tags.get("models", []):
        out["available_models"].append(m.get("name") or m.get("model"))
        if model in (m.get("name"), m.get("model")):
            out["model_present"] = True
            out["digest"] = m.get("digest")
    return out


def probe_arms(cfg, timeout: float = 15.0) -> dict[str, dict[str, Any]]:
    return {a.name: probe(a.endpoint, a.model, timeout) for a in cfg.enabled_arms}


def resolve_digest(arm, probe_result: dict[str, Any]) -> str | None:
    """The digest arm_v2 will be required to match, per the arm's policy."""
    policy = arm.expected_model_digest
    if policy == "auto":
        return probe_result.get("digest")
    if policy == "strict":
        return arm.published_digest
    return policy
