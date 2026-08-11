"""Frozen-input integrity checks and the full test-suite run."""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import paths

# (label, path, needed for)
REQUIRED = [
    ("prompt (frozen)", paths.PROMPT, "generation"),
    ("schema (frozen)", paths.SCHEMA, "generation + evaluation"),
    ("corpus events (atomic facts + the four renderings)", paths.EVENTS, "generation, scoring"),
    ("typed gold", paths.GOLD, "scoring"),
    ("corpus index (race provenance)", paths.CORPUS_INDEX, "publication tables"),
]

EXPECTED_SHA = paths.FROZEN_SHA


def frozen_contract_shas() -> dict[str, str]:
    """The prompt/schema hashes exactly as the study computes and records them."""
    paths.ensure_src_on_path()
    from eventtext.structured_v2 import schema as S
    from eventtext.structured_v2.prompt import InterpretationPromptV2
    return {"prompt": InterpretationPromptV2.from_file().sha256, "schema": S.schema_sha256()}


def _sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _count_lines(p: Path) -> int:
    return sum(1 for line in p.read_text(encoding="utf-8").splitlines() if line.strip())


def check_inputs(run_dir: Path) -> dict[str, Any]:
    """Presence of every frozen input plus the sha256 of the two frozen contracts."""
    rows = []
    for label, path, needed in REQUIRED:
        rows.append({"input": label, "path": paths.rel(path),
                     "exists": path.exists(), "needed_for": needed,
                     "records": _count_lines(path) if path.is_file() and path.suffix == ".jsonl" else None})
    actual = frozen_contract_shas()
    contracts = {name: {"sha256": actual[name], "expected": EXPECTED_SHA[name],
                        "matches": actual[name] == EXPECTED_SHA[name],
                        "file_sha256": _sha256(path) if path.exists() else None}
                 for name, path in (("prompt", paths.PROMPT), ("schema", paths.SCHEMA))}
    report = {"checked_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "inputs": rows, "frozen_contracts": contracts,
              "missing": [r["input"] for r in rows if not r["exists"]],
              "ok": all(r["exists"] for r in rows) and all(c["matches"] for c in contracts.values())}
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "integrity-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def _nodeid(classname: str, name: str) -> str:
    mod = classname.split(".")
    if mod and mod[0] == "tests":
        mod = mod[1:]
    return f"{mod[0]}.py::{name}" if mod else name


def _normalise(known: str) -> str:
    k = known.replace("\\", "/")
    return k.split("/")[-1]


def run_tests(run_dir: Path, known_failures: list[str], extra_args: list[str] | None = None) -> dict[str, Any]:
    """Run the repository test suite, classify failures against the known-state-dependent list."""
    run_dir.mkdir(parents=True, exist_ok=True)
    xml = run_dir / "test-results.xml"
    log = run_dir / "test-output.txt"
    env = {**os.environ, "PYTHONPATH": str(paths.SRC), "PYTHONDONTWRITEBYTECODE": "1"}
    cmd = [sys.executable, "-m", "pytest", "tests", "-q", "-p", "no:cacheprovider",
           f"--junit-xml={xml}", *(extra_args or [])]
    proc = subprocess.run(cmd, cwd=paths.ROOT, env=env, capture_output=True, text=True)
    log.write_text(proc.stdout + ("\n" + proc.stderr if proc.stderr else ""), encoding="utf-8")

    cases: list[dict[str, Any]] = []
    if xml.exists():
        for case in ET.parse(xml).getroot().iter("testcase"):
            failure = case.find("failure")
            error = case.find("error")
            skipped = case.find("skipped")
            status = ("failed" if failure is not None else "error" if error is not None
                      else "skipped" if skipped is not None else "passed")
            node = failure if failure is not None else error
            cases.append({"nodeid": _nodeid(case.get("classname", ""), case.get("name", "")),
                          "time": float(case.get("time", 0.0)), "status": status,
                          "message": (node.get("message") if node is not None else None)})

    known = {_normalise(k) for k in known_failures}
    unexpected = [c for c in cases if c["status"] in ("failed", "error") and _normalise(c["nodeid"]) not in known]
    expected = [c for c in cases if c["status"] in ("failed", "error") and _normalise(c["nodeid"]) in known]
    summary = {
        # the interpreter may live outside the repository, so name it rather than locate it
        "command": paths.scrub(" ".join([Path(cmd[0]).name, *(str(c) for c in cmd[1:])])),
        "returncode": proc.returncode,
        "total": len(cases),
        "passed": sum(1 for c in cases if c["status"] == "passed"),
        "skipped": sum(1 for c in cases if c["status"] == "skipped"),
        "failed": sum(1 for c in cases if c["status"] in ("failed", "error")),
        "expected_failures": [c["nodeid"] for c in expected],
        "unexpected_failures": [{"nodeid": c["nodeid"], "message": c["message"]} for c in unexpected],
        "known_not_observed": sorted(known - {_normalise(c["nodeid"]) for c in cases
                                              if c["status"] in ("failed", "error")}),
        "ok": not unexpected and bool(cases),
        "tail": paths.scrub(proc.stdout).strip().splitlines()[-12:],
    }
    (run_dir / "test-report.json").write_text(json.dumps({"summary": summary, "cases": cases}, indent=2),
                                              encoding="utf-8")
    return summary
