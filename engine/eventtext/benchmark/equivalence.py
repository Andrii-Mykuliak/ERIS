"""Semantic-equivalence validator (central methodological requirement, §3, §7).

An event is eligible for the benchmark only if all four conditions parse back to the
identical normalized atomic-fact set. The validator reports exact violations:
missing facts, added facts, changed values/assignments, changed temporal roles, and
any event-label leakage into a single condition.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .evidence import EvidenceBundle, facts_key
from .views import CONDITION_ORDER, build_view

_LABEL_WORDS = {"overtake", "pit_stop", "pitstop", "position_loss", "position_gain",
                "retirement", "fastest_lap", "safety_car", "penalty", "collision", "spin"}


@dataclass
class EquivalenceResult:
    event_id: str
    ok: bool
    reference_facts: frozenset
    condition_facts: dict = field(default_factory=dict)
    violations: list = field(default_factory=list)

    def summary(self) -> str:
        return "OK" if self.ok else "; ".join(self.violations)


def validate_equivalence(bundle: EvidenceBundle, token_counter=None) -> EquivalenceResult:
    ref = bundle.facts_key()
    res = EquivalenceResult(bundle.event_id, True, ref)
    if not ref:
        res.ok = False
        res.violations.append("no atomic facts (unsupported event type)")
        return res
    for cid in CONDITION_ORDER:
        view = build_view(bundle, cid, token_counter)
        fk = facts_key(view.encoded_facts)
        res.condition_facts[cid] = fk
        missing = ref - fk
        extra = fk - ref
        if missing:
            res.ok = False
            res.violations.append(f"{cid} missing {sorted(missing)}")
        if extra:
            res.ok = False
            res.violations.append(f"{cid} extra {sorted(extra)}")
        # event-label leakage: a predicate/value naming the event type
        for (subj, pred, val, _role) in fk:
            if pred in _LABEL_WORDS or (isinstance(val, str) and val.lower() in _LABEL_WORDS):
                res.ok = False
                res.violations.append(f"{cid} leaks event label ({pred}={val})")
    return res
