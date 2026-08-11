"""Deterministic non-LLM oracle for the v2 typed benchmark.

Reconstructs the typed v2 object from the C1-C4 evidence WITHOUT reading gold, model output,
external data, or event-id labels. It parses each condition with the frozen per-condition
parser (benchmark equivalence), derives event_type (R1) and actor/counterpart (R2) exactly as
the v1 evidence-sufficiency oracle, then lowers the recovered facts into a v2 object via the
same deterministic gold builder. If the evidence is information-sufficient the oracle must
reach L4b canonical exact match = True for every event x condition — that is the consistency gate.
"""
from __future__ import annotations

from eventtext.benchmark.views import CONDITIONS

from . import gold_builder as G

RACE = "race"
CONDS = ("C1", "C2", "C3", "C4")


def _facts(text, cond):
    parsed = CONDITIONS[cond].parse(text)
    return [(f.subject, f.predicate, f.value, f.temporal_role) for f in parsed]


def derive_event_type(facts):
    preds = {p for (_s, p, _v, _r) in facts}
    subs_pos = {s for (s, p, _v, _r) in facts if p == "position" and s != RACE}
    if any(s == RACE and p == "state" for (s, p, _v, _r) in facts):
        return "race_control"
    if "result" in preds:
        return "incident"
    if "lap_time" in preds:
        return "performance"
    if "tyre" in preds:
        return "pit_service"
    if len(subs_pos) >= 2:
        return "position_change"
    if len(subs_pos) == 1:
        return "pit_service"
    return None


def derive_roles(facts, event_type):
    subs = sorted({s for (s, _p, _v, _r) in facts if s != RACE})
    if not subs:
        return None, None, True
    if len(subs) == 1:
        return subs[0], None, True
    if event_type == "position_change" and len(subs) == 2:
        def improved(s):
            before = [v for (ss, p, v, r) in facts if ss == s and p == "position" and r == "before"]
            after = [v for (ss, p, v, r) in facts if ss == s and p == "position" and r == "after"]
            return bool(before) and bool(after) and after[0] < before[0]
        actors = [s for s in subs if improved(s)]
        if len(actors) == 1:
            return actors[0], next(s for s in subs if s != actors[0]), True
    return None, None, False


def predict(event_id, text, cond) -> dict:
    facts = _facts(text, cond)
    event_type = derive_event_type(facts)
    actor, counterpart, unique = derive_roles(facts, event_type)
    obj = G.build_v2(event_id, event_type, actor, counterpart, facts)
    return {"interpretation": obj, "roles_unique": unique, "event_type": event_type}
