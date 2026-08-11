"""Final compact benchmark DSL (condition C4).

One versioned notation with deterministic serialization + parsing. No external legend
in the prompt; no hidden event label (the model must infer the event type). Encodes
exactly the same atomic facts as the relational JSON (C3). Examples:

    actor=VER; counterpart=NOR; VER.pos=4>3; NOR.pos=3>4; lap=24
    actor=HAM; tyre=MEDIUM>HARD; pit_lane=24.7s; lap=24
    actor=NOR; lap_time=81.046s; NOR.pos=1; lap=48
"""
from __future__ import annotations

from .evidence import AtomicFact, EvidenceBundle

VERSION = "bench-dsl-1.1"  # v1.1: stop -> pit_lane (accurate pit-lane-duration semantics)


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def _collect(facts):
    d: dict[tuple, dict] = {}
    for f in facts:
        d.setdefault((f.subject, f.predicate), {})[f.temporal_role] = f.value
    return d


def render(bundle: EvidenceBundle) -> str:
    fa = _collect(bundle.atomic_facts)
    parts: list[str] = []
    if bundle.actor:
        parts.append(f"actor={bundle.actor}")
    if bundle.counterpart:
        parts.append(f"counterpart={bundle.counterpart}")
    subj_order = [s for s in (bundle.actor, bundle.counterpart) if s]
    others = sorted({s for (s, p) in fa if p == "position" and s not in subj_order})
    for subj in subj_order + others:
        d = fa.get((subj, "position"))
        if not d:
            continue
        if "before" in d and "after" in d:
            parts.append(f"{subj}.pos={_fmt(d['before'])}>{_fmt(d['after'])}")
        elif "at" in d:
            parts.append(f"{subj}.pos={_fmt(d['at'])}")
    d = fa.get((bundle.actor, "tyre"))
    if d and "before" in d and "after" in d:
        parts.append(f"tyre={d['before']}>{d['after']}")
    d = fa.get((bundle.actor, "lap_time"))
    if d and "at" in d:
        parts.append(f"lap_time={_fmt(d['at'])}s")
    d = fa.get((bundle.actor, "pit_lane_duration"))
    if d and "at" in d:
        parts.append(f"pit_lane={_fmt(d['at'])}s")
    d = fa.get((bundle.actor, "result"))
    if d and "at" in d:
        parts.append(f"result={d['at']}")
    d = fa.get(("race", "state"))
    if d and "at" in d:
        parts.append(f"state={d['at']}")
    d = fa.get(("race", "turn"))
    if d and "context" in d:
        parts.append(f"turn={_fmt(d['context'])}")
    d = fa.get(("race", "lap"))
    if d and "context" in d:
        parts.append(f"lap={_fmt(d['context'])}")
    return "; ".join(parts)


def parse(text: str) -> list[AtomicFact]:
    clauses = [c.strip() for c in text.split(";") if c.strip()]
    actor = None
    for c in clauses:
        if c.startswith("actor="):
            actor = c.split("=", 1)[1].strip()
    facts: list[AtomicFact] = []
    for c in clauses:
        if "=" not in c:
            continue
        key, val = (x.strip() for x in c.split("=", 1))
        if key in ("actor", "counterpart"):
            continue
        if key.endswith(".pos"):
            subj = key[:-4]
            if ">" in val:
                b, a = val.split(">")
                facts += [AtomicFact(subj, "position", int(b), "before"),
                          AtomicFact(subj, "position", int(a), "after")]
            else:
                facts.append(AtomicFact(subj, "position", int(val), "at"))
        elif key == "tyre":
            b, a = val.split(">")
            facts += [AtomicFact(actor, "tyre", b, "before"), AtomicFact(actor, "tyre", a, "after")]
        elif key == "lap_time":
            facts.append(AtomicFact(actor, "lap_time", float(val.rstrip("s")), "at"))
        elif key == "pit_lane":
            facts.append(AtomicFact(actor, "pit_lane_duration", float(val.rstrip("s")), "at"))
        elif key == "result":
            facts.append(AtomicFact(actor, "result", val, "at"))
        elif key == "state":
            facts.append(AtomicFact("race", "state", val, "at"))
        elif key == "turn":
            facts.append(AtomicFact("race", "turn", int(val), "context"))
        elif key == "lap":
            facts.append(AtomicFact("race", "lap", int(val), "context"))
    return facts
