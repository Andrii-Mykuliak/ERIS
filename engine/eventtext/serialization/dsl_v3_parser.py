"""Deterministic Event DSL v3 parser (DSL-008, AC-06).

parse_dsl_v3 recovers a normalized fact dict from a v3 string; reference_facts
produces the comparable projection from a CanonicalRaceEvent. Equality of the two
is the round-trip / golden guarantee.
"""
from __future__ import annotations

from typing import Any

from ..domain import CanonicalRaceEvent, ParticipantRef
from .base import fmt_seconds, ordered_facts, slug
from .dsl_v3 import CODE_EVENT

_DUR_KEYS = {"gap_before", "gap_after", "lap_time", "stop", "penalty", "margin"}
_ANCHOR_TO_CANON = {
    "stop": "stop_time", "total": "total_laps", "final": "final_position",
}
_INT_KEYS = {"lap", "total_laps", "turn"}


def _is_anchor(tok: str) -> bool:
    return tok == "=" or tok.startswith(("↑", "↓")) or ":" in tok


def parse_dsl_v3(content: str) -> dict[str, Any]:
    toks = content.split()
    if not toks:
        return {}
    facts: dict[str, Any] = {}
    code = toks[0]
    if code in CODE_EVENT:
        facts["event"] = CODE_EVENT[code].value
    rest = toks[1:]

    idx = next((i for i, t in enumerate(rest) if _is_anchor(t)), len(rest))
    participant = rest[:idx]
    anchors = rest[idx:]

    if ">" in participant:
        j = participant.index(">")
        facts["actor"] = " ".join(participant[:j])
        facts["rival"] = " ".join(participant[j + 1:])
    elif "×" in participant:
        j = participant.index("×")
        facts["actor"] = " ".join(participant[:j])
        facts["rival"] = " ".join(participant[j + 1:])
    elif participant:
        facts["actor"] = " ".join(participant)

    i = 0
    while i < len(anchors):
        tok = anchors[i]
        if tok.startswith("from:P"):
            facts["from_position"] = int(tok[6:])
        elif tok.startswith("to:P"):
            facts["to_position"] = int(tok[4:])
        elif tok.startswith("pos:P"):
            facts["from_position"] = int(tok[5:])
            facts["retained"] = True
        elif tok.startswith("final:P"):
            facts["final_position"] = int(tok[7:])
        elif tok.startswith("↑"):
            facts["positions_gained"] = int(tok[1:])
        elif tok.startswith("↓"):
            facts["positions_lost"] = int(tok[1:])
        elif tok == "=":
            facts["retained"] = True
        elif ":" in tok:
            key, val = tok.split(":", 1)
            # greedily absorb trailing non-anchor tokens (multi-word names/tracks)
            while i + 1 < len(anchors) and not _is_anchor(anchors[i + 1]):
                val += " " + anchors[i + 1]
                i += 1
            canon = _ANCHOR_TO_CANON.get(key, key)
            if key in _DUR_KEYS:
                facts[canon] = round(float(val.rstrip("s")), 3)
            elif canon in _INT_KEYS:
                facts[canon] = int(val)
            else:
                facts[canon] = val
        i += 1
    return facts


def reference_facts(ev: CanonicalRaceEvent) -> dict[str, Any]:
    """Projection of the canonical event into the same normalized fact dict the
    parser produces, for round-trip equality checks."""
    out: dict[str, Any] = {}
    dur = {"gap_before", "gap_after", "lap_time", "stop_time", "penalty", "margin"}
    for key, value in ordered_facts(ev):
        if key == "event":
            out["event"] = value.value
        elif isinstance(value, ParticipantRef):
            out[key] = value.name
        elif key in dur:
            out[key] = round(float(fmt_seconds(float(value)).rstrip("s")), 3)
        elif key == "cause":
            out["cause"] = slug(value)
        elif key == "state":
            out["state"] = slug(value)
        elif key == "flag":
            out["flag"] = slug(value)
        else:
            out[key] = value
    return out
