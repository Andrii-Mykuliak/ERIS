"""Shared v2 evidence loader (held-out + development), reused by the gate and the arms.

Held-out C1-C4 come verbatim from the frozen dataset rows. Development C1-C4 are rendered
from the Monza session with the frozen view builder and verified against the frozen
condition checksums (fail-closed). The frozen atomic_facts / category / gold_claims travel
with each record so the v2 gold builder and oracle need nothing else.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from eventtext.benchmark.evidence_builder import SUPPORTED_TYPES, benchmark_reject_reason, build_evidence
from eventtext.benchmark.views import build_view
from eventtext.events import EventDetector
from eventtext.opendata import OpenF1Adapter

ROOT = Path(__file__).resolve().parents[3]
CONDS = ("C1", "C2", "C3", "C4")
DEV_SESSION = "data/2024_Monza_Race_9590"
# set by the orchestration (pipeline/paths.py)
EVENTS = DEVELOPMENT_EVENTS = None


def _jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def _record(rec, conditions):
    return {"event_id": rec["event_id"], "category": rec["category"],
            "is_relational": rec.get("is_relational"), "atomic_facts": rec["atomic_facts"],
            "gold_claims": rec.get("gold_claims", []), **conditions}


def load_conditions(split: str = "corpus") -> list:
    """The corpus: every canonical event with its four renderings, verbatim."""
    if split == "corpus":
        return [_record(r, {c: r[c] for c in CONDS}) for r in _jl(EVENTS)]
    if split == "development":
        recs = _jl(DEVELOPMENT_EVENTS)
        by_id = {r["event_id"]: r for r in recs}
        idx = {}
        for ev in EventDetector(OpenF1Adapter(str(ROOT / DEV_SESSION))).detect_all():
            if ev.is_valid and ev.event_type in SUPPORTED_TYPES and not benchmark_reject_reason(ev):
                idx[ev.event_id] = ev
        out = []
        for eid, rec in by_id.items():
            if eid not in idx:
                raise RuntimeError(f"dev event not reconstructable: {eid}")
            bundle = build_evidence(idx[eid])
            conds = {}
            for c in CONDS:
                v = build_view(bundle, c, None)
                ck = hashlib.sha1(v.text.encode("utf-8")).hexdigest()[:16]
                if ck != rec["condition_checksums"][c]:
                    raise RuntimeError(f"dev view checksum mismatch {eid}/{c}")
                conds[c] = v.text
            out.append(_record(rec, conds))
        return out
    raise ValueError(split)
