"""Deterministic v2 <-> v1-AtomicFact bridge (evaluator-internal only).

`to_atomic_facts` lowers an explicit typed v2 object into the frozen v1 AtomicFact tuple
form [(subject, predicate, value, temporal_role), ...]. This is the ONLY place v2 touches
the v1 ontology; the model never produces AtomicFacts. Equivalence is defined as SET
equality against the frozen atomic_facts (order is not significant; the frozen rows are
unique). The mapping is total and lossless for every schema-valid v2 object.

    context.lap                         -> ("race", "lap",   v, "context")
    <role>.observations.position        -> (<subject>, "position",  v, "at")
    <role>.observations.lap_time        -> (<subject>, "lap_time",  v, "at")
    <role>.observations.result          -> (<subject>, "result",    v, "at")
    <role>.transitions.position.b/a     -> (<subject>, "position",  v, "before"/"after")
    <role>.transitions.tyre.b/a         -> (<subject>, "tyre",      v, "before"/"after")
    race.state                          -> ("race", "state", v, "at")
"""
from __future__ import annotations

RACE = "race"


def to_atomic_facts(obj: dict) -> list:
    facts = []
    if "context" in obj:
        facts.append((RACE, "lap", obj["context"]["lap"], "context"))
    for role_key in ("actor", "counterpart"):
        subject = obj["participants"][role_key]
        block = obj.get(role_key)
        if not block:
            continue
        for predicate, value in block.get("observations", {}).items():
            facts.append((subject, predicate, value, "at"))
        for predicate, ba in block.get("transitions", {}).items():
            facts.append((subject, predicate, ba["before"], "before"))
            facts.append((subject, predicate, ba["after"], "after"))
    if "race" in obj:
        facts.append((RACE, "state", obj["race"]["state"], "at"))
    return facts


def atomic_fact_set(obj: dict) -> frozenset:
    """Set of (subject, predicate, str(value), role) — value stringified so 67 and 67.0 or
    Decimal/float never diverge across the v2/v1 boundary (matches v1 normalizer intent)."""
    return frozenset((s, p, _norm_value(p, v), r) for (s, p, v, r) in to_atomic_facts(obj))


def _norm_value(predicate: str, value):
    if predicate in ("position", "lap"):
        return str(int(value))
    if predicate == "lap_time":
        return format(float(value), ".6f")
    return str(value)


def frozen_fact_set(atomic_facts) -> frozenset:
    return frozenset((s, p, _norm_value(p, v), r) for (s, p, v, r) in (tuple(t) for t in atomic_facts))
