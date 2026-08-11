"""Re-derive what can be re-derived from the corpus, instead of trusting the shipped files.

Two stages of the study sit upstream of the model and would otherwise be taken on faith:

* the four renderings of each event — each record carries the sha1 its renderer produced, so the
  shipped text can be checked against it;
* the typed target — the gold `EventInterpretation` is a deterministic function of the event's
  atomic facts, so it can be rebuilt here and compared with the gold that ships.

Neither needs an LLM, and both run in either mode. What is *not* re-derived is the step before
these: raw timing feeds to canonical events. That needs the full session caches, which are not
part of this repository.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from . import paths

CONDS = ("C1", "C2", "C3", "C4")


def _jl(p: Path) -> list[dict]:
    return [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines()
            if line.strip()]


def corpus() -> list[dict]:
    """Every canonical event in the corpus."""
    return _jl(paths.EVENTS)


def verify_renderings(events: list[dict] | None = None) -> dict[str, Any]:
    """Each rendering against the checksum its renderer recorded."""
    events = events if events is not None else corpus()
    mismatched = []
    for rec in events:
        for cond in CONDS:
            digest = hashlib.sha1(rec[cond].encode("utf-8")).hexdigest()[:16]
            if digest != rec["condition_checksums"][cond]:
                mismatched.append({"event_id": rec["event_id"], "condition": cond})
    return {"events": len(events), "renderings": len(events) * len(CONDS),
            "mismatched": len(mismatched), "examples": mismatched[:5],
            "ok": not mismatched}


def rebuild_gold(events: list[dict] | None = None) -> dict[str, Any]:
    """Rebuild the typed target from atomic facts and compare it with the gold that ships."""
    paths.ensure_src_on_path()
    from eventtext.structured_v2 import converter as C
    from eventtext.structured_v2 import gold_builder as G
    from eventtext.structured_v2 import schema as S

    events = events if events is not None else corpus()
    shipped = {g["event_id"]: g["interpretation"] for g in _jl(paths.GOLD)}
    invalid, no_roundtrip, differs = [], [], []
    for rec in events:
        obj = G.build_v2_from_record(rec)
        if not S.is_schema_valid(obj):
            invalid.append(rec["event_id"])
        if C.atomic_fact_set(obj) != C.frozen_fact_set(rec["atomic_facts"]):
            no_roundtrip.append(rec["event_id"])
        ref = shipped.get(rec["event_id"])
        if ref is None or json.dumps(obj, sort_keys=True) != json.dumps(ref, sort_keys=True):
            differs.append(rec["event_id"])
    return {"events": len(events), "schema_invalid": len(invalid),
            "fact_roundtrip_failures": len(no_roundtrip),
            "differs_from_shipped_gold": len(differs),
            "examples": (invalid + no_roundtrip + differs)[:5],
            "ok": not (invalid or no_roundtrip or differs)}


def run(run_dir: Path) -> dict[str, Any]:
    """Both derivations, written to the run directory."""
    events = corpus()
    report = {"renderings": verify_renderings(events), "typed_target": rebuild_gold(events)}
    report["ok"] = report["renderings"]["ok"] and report["typed_target"]["ok"]
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "derivation-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report
