"""The four benchmark conditions (evidence-view builders).

Each condition renders the SAME EvidenceBundle to text and parses that text back to
the same normalized AtomicFact set. No condition includes an event label; the model
must infer the event type from the evidence.

    C1 fragmented records    temporal order via timestamps, no grouping, no roles
    C2 grouped snapshots     explicit before/after grouping, roles implicit
    C3 relational JSON       explicit roles + relations + direction
    C4 compact DSL           same as C3, compact notation (benchmark_dsl)
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Callable, Optional

from .evidence import AtomicFact, EvidenceBundle
from . import benchmark_dsl

_INT_PREDS = {"position", "lap", "turn"}
_FLOAT_PREDS = {"pit_lane_duration", "lap_time"}
_PRED_OF_TYPE = {
    "POSITION": "position", "TYRE": "tyre", "PITLANE": "pit_lane_duration", "LAP_TIME": "lap_time",
    "STATUS": "result", "RC": "state", "LAP": "lap", "TURN": "turn",
}
_DRIVER_TYPES = {"POSITION", "TYRE", "PITLANE", "LAP_TIME", "STATUS"}


def _cast(pred: str, val):
    if pred in _INT_PREDS:
        return int(val)
    if pred in _FLOAT_PREDS:
        return float(str(val).rstrip("s"))
    return str(val)


def _fmt(v) -> str:
    return f"{v:g}" if isinstance(v, float) else str(v)


# --- C1: fragmented records -------------------------------------------------
def render_c1(b: EvidenceBundle) -> str:
    lines = []
    for r in b.source_records:
        subj = f" {r.entity_id}" if r.entity_id else ""
        lines.append(f"{r.timestamp:%H:%M:%S} {r.record_type}{subj} {_fmt(r.value)}")
    return "\n".join(lines)


def parse_c1(text: str) -> list[AtomicFact]:
    rows = []
    for line in text.splitlines():
        toks = line.split()
        if len(toks) < 3:
            continue
        t, rtype = toks[0], toks[1]
        pred = _PRED_OF_TYPE.get(rtype, rtype.lower())
        if rtype in _DRIVER_TYPES:
            subj, val = toks[2], " ".join(toks[3:])
        else:
            subj, val = "race", " ".join(toks[2:])
        rows.append((t, subj, pred, val))
    # infer before/after for transition predicates from timestamp multiplicity
    times: dict[tuple, set] = {}
    for t, subj, pred, _v in rows:
        if pred in ("position", "tyre"):
            times.setdefault((subj, pred), set()).add(t)
    facts = []
    for t, subj, pred, val in rows:
        v = _cast(pred, val)
        if pred in ("position", "tyre"):
            ts_set = sorted(times[(subj, pred)])
            role = "at" if len(ts_set) == 1 else ("before" if t == ts_set[0] else "after")
        elif pred in ("lap", "turn"):
            role = "context"
        else:
            role = "at"
        facts.append(AtomicFact(subj, pred, v, role))
    return facts


# --- C2: grouped before/after snapshots -------------------------------------
def _fact_line(f: AtomicFact) -> str:
    subj = "" if f.subject == "race" else f"{f.subject} "
    return f"{subj}{f.predicate}={_fmt(f.value)}"


def render_c2(b: EvidenceBundle) -> str:
    blocks = []
    if b.state_before:
        blocks.append("before:\n" + "\n".join(_fact_line(f) for f in b.state_before.values))
    if b.state_after:
        blocks.append("after:\n" + "\n".join(_fact_line(f) for f in b.state_after.values))
    at = [f for f in b.atomic_facts if f.temporal_role == "at"]
    if at:
        blocks.append("at:\n" + "\n".join(_fact_line(f) for f in at))
    ctx = [f for f in b.atomic_facts if f.temporal_role == "context"]
    if ctx:
        blocks.append("context:\n" + "\n".join(_fact_line(f) for f in ctx))
    return "\n\n".join(blocks)


def parse_c2(text: str) -> list[AtomicFact]:
    role = "context"
    facts = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.endswith(":") and line[:-1] in ("before", "after", "at", "context"):
            role = line[:-1]
            continue
        if "=" not in line:
            continue
        left, val = (x.strip() for x in line.split("=", 1))
        toks = left.split()
        if len(toks) == 2:
            subj, pred = toks
        else:
            subj, pred = "race", toks[0]
        facts.append(AtomicFact(subj, pred, _cast(pred, val), role))
    return facts


# --- C3: relational JSON ----------------------------------------------------
def render_c3(b: EvidenceBundle) -> str:
    fa = benchmark_dsl._collect(b.atomic_facts)
    obj: dict = {}
    if b.actor:
        obj["actor"] = b.actor
    if b.counterpart:
        obj["counterpart"] = b.counterpart
    role_of = {b.actor: "actor", b.counterpart: "counterpart"}
    for subj in [s for s in (b.actor, b.counterpart) if s]:
        d = fa.get((subj, "position"))
        if not d:
            continue
        key = f"{role_of[subj]}_position"
        if "before" in d and "after" in d:
            obj[key] = {"before": d["before"], "after": d["after"]}
        elif "at" in d:
            obj[key] = d["at"]
    # unary / non-participant positions
    for (subj, pred), d in fa.items():
        if pred == "position" and subj not in (b.actor, b.counterpart):
            obj.setdefault("positions", {})[subj] = (
                {"before": d["before"], "after": d["after"]} if "before" in d and "after" in d
                else d.get("at"))
    d = fa.get((b.actor, "tyre"))
    if d and "before" in d and "after" in d:
        obj["tyre"] = {"before": d["before"], "after": d["after"]}
    for pred, key in (("lap_time", "lap_time"), ("pit_lane_duration", "pit_lane_duration"),
                      ("result", "result")):
        d = fa.get((b.actor, pred))
        if d and "at" in d:
            obj[key] = d["at"]
    d = fa.get(("race", "state"))
    if d and "at" in d:
        obj["state"] = d["at"]
    d = fa.get(("race", "turn"))
    if d and "context" in d:
        obj["turn"] = d["context"]
    d = fa.get(("race", "lap"))
    if d and "context" in d:
        obj["lap"] = d["context"]
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)


def parse_c3(text: str) -> list[AtomicFact]:
    obj = json.loads(text)
    actor = obj.get("actor")
    counterpart = obj.get("counterpart")
    facts = []

    def pos_block(subj, block):
        if isinstance(block, dict):
            facts.append(AtomicFact(subj, "position", int(block["before"]), "before"))
            facts.append(AtomicFact(subj, "position", int(block["after"]), "after"))
        else:
            facts.append(AtomicFact(subj, "position", int(block), "at"))

    if "actor_position" in obj and actor:
        pos_block(actor, obj["actor_position"])
    if "counterpart_position" in obj and counterpart:
        pos_block(counterpart, obj["counterpart_position"])
    for subj, block in obj.get("positions", {}).items():
        pos_block(subj, block)
    if "tyre" in obj and actor:
        facts.append(AtomicFact(actor, "tyre", str(obj["tyre"]["before"]), "before"))
        facts.append(AtomicFact(actor, "tyre", str(obj["tyre"]["after"]), "after"))
    if "lap_time" in obj and actor:
        facts.append(AtomicFact(actor, "lap_time", float(obj["lap_time"]), "at"))
    if "pit_lane_duration" in obj and actor:
        facts.append(AtomicFact(actor, "pit_lane_duration", float(obj["pit_lane_duration"]), "at"))
    if "result" in obj and actor:
        facts.append(AtomicFact(actor, "result", str(obj["result"]), "at"))
    if "state" in obj:
        facts.append(AtomicFact("race", "state", str(obj["state"]), "at"))
    if "turn" in obj:
        facts.append(AtomicFact("race", "turn", int(obj["turn"]), "context"))
    if "lap" in obj:
        facts.append(AtomicFact("race", "lap", int(obj["lap"]), "context"))
    return facts


@dataclass(frozen=True)
class EvidenceView:
    event_id: str
    condition_id: str
    text: str
    encoded_facts: tuple[AtomicFact, ...]
    token_count: Optional[int]
    temporal_grouping_explicit: bool
    participant_roles_explicit: bool
    compact_notation: bool


@dataclass(frozen=True)
class _Condition:
    condition_id: str
    name: str
    render: Callable[[EvidenceBundle], str]
    parse: Callable[[str], list]
    temporal: bool
    roles: bool
    compact: bool


CONDITIONS: dict[str, _Condition] = {
    "C1": _Condition("C1", "fragmented", render_c1, parse_c1, False, False, False),
    "C2": _Condition("C2", "snapshots", render_c2, parse_c2, True, False, False),
    "C3": _Condition("C3", "relational_json", render_c3, parse_c3, True, True, False),
    "C4": _Condition("C4", "compact_dsl", benchmark_dsl.render, benchmark_dsl.parse, True, True, True),
}
CONDITION_ORDER = ["C1", "C2", "C3", "C4"]


def build_view(bundle: EvidenceBundle, condition_id: str, token_counter=None) -> EvidenceView:
    c = CONDITIONS[condition_id]
    text = c.render(bundle)
    facts = tuple(c.parse(text))
    tok = token_counter.count(text) if token_counter is not None else None
    return EvidenceView(bundle.event_id, condition_id, text, facts, tok,
                        c.temporal, c.roles, c.compact)
