"""Check that the packaged files are the ones this repository was published with.

`ASSETS.json` records the sha256 of every file under `engine/` and `data/`, and of each
documentation section folded into `README.md`. Nothing here needs a network or an external
checkout: it answers one question — has anything in this repository changed since it was packaged?

A file marked `modified` had a path constant lifted so this layout could set it; the hash before
that edit and the exact diff are recorded alongside, so the edit itself is auditable.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from . import paths

RECORD = paths.ROOT / "ASSETS.json"
BEGIN = "<!-- study-documentation:begin -->"
END = "<!-- study-documentation:end -->"


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def record() -> dict[str, Any]:
    return json.loads(RECORD.read_text(encoding="utf-8"))


def verify() -> dict[str, Any]:
    """Every packaged file against its recorded hash."""
    if not RECORD.exists():
        return {"checked": 0, "problems": ["ASSETS.json is missing"], "ok": False}
    doc = record()
    problems, checked, folded = [], 0, 0
    for a in doc["assets"]:
        if a["path"].startswith("README.md :: "):
            folded += 1
            continue
        f = paths.ROOT / a["path"]
        checked += 1
        if not f.is_file():
            problems.append(f"missing: {a['path']}")
        elif _sha256(f.read_bytes()) != a["sha256"]:
            problems.append(f"changed: {a['path']}")
    readme = (paths.ROOT / "README.md").read_text(encoding="utf-8")
    if BEGIN not in readme or END not in readme:
        problems.append("README.md no longer carries the documentation sections")
    return {"checked": checked, "folded_sections": folded,
            "modified_by_packaging": sum(1 for a in doc["assets"] if a.get("modified")),
            "problems": problems[:10], "problem_count": len(problems),
            "ok": not problems}


def edits() -> list[dict[str, Any]]:
    """The files whose path constants were lifted, with the diff recorded for each."""
    return [{"path": a["path"], "sha256_before_edit": a.get("sha256_before_edit", "")[:16],
             "diff_lines": len((a.get("diff") or "").splitlines())}
            for a in record()["assets"] if a.get("modified")]
