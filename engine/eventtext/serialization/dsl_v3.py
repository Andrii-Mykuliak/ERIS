"""Event DSL v3 — proposed error-driven notation (section 7.3-7.5).

Design rules honoured:
  DSL-001 actor-first `A > B`;  DSL-002 `A × B` only for collisions;
  DSL-003 direction as from:/to: + ↑N/↓N (no bare P4→P7);
  DSL-004 retained = `pos:Pn =`;  DSL-005 textual anchors, no @ or Lx/y;
  DSL-006 one operator = one meaning;  DSL-007 full names.
Frozen field order shared with the other serializers (SER-003).
"""
from __future__ import annotations

from ..domain import CanonicalRaceEvent, ParticipantRef, RaceEventType
from .base import IEventSerializer, fmt_seconds, ordered_facts, register, slug

EVENT_CODE = {
    RaceEventType.OVERTAKE: "OVT", RaceEventType.LEAD_CHANGE: "LEAD",
    RaceEventType.PIT_STOP: "PIT", RaceEventType.PENALTY: "PEN",
    RaceEventType.INVESTIGATION: "INV", RaceEventType.SPIN: "SPIN",
    RaceEventType.COLLISION: "COL", RaceEventType.RETIREMENT: "RET",
    RaceEventType.SAFETY_CAR: "SC", RaceEventType.FLAG_CHANGE: "FLAG",
    RaceEventType.FASTEST_LAP: "FL", RaceEventType.RACE_RESULT: "RESULT",
}
CODE_EVENT = {v: k for k, v in EVENT_CODE.items()}

_DUR_ANCHOR = {
    "gap_before": "gap_before", "gap_after": "gap_after", "lap_time": "lap_time",
    "stop_time": "stop", "penalty": "penalty", "margin": "margin",
}


@register
class RaceDslV3Serializer(IEventSerializer):
    representation_id = "race-dsl-v3"
    representation_version = "3.0"

    def render(self, ev: CanonicalRaceEvent) -> str:
        facts = dict(ordered_facts(ev))
        parts: list[str] = [EVENT_CODE[ev.event_type]]
        a = facts.get("actor")
        r = facts.get("rival")
        if isinstance(a, ParticipantRef) and isinstance(r, ParticipantRef):
            op = "×" if ev.event_type == RaceEventType.COLLISION else ">"
            parts.append(f"{a.name} {op} {r.name}")
        elif isinstance(a, ParticipantRef):
            parts.append(a.name)
        # position clause
        if facts.get("retained"):
            parts.append(f"pos:P{facts['from_position']} =")
        elif "from_position" in facts and "to_position" in facts:
            arrow = f"↑{facts['positions_gained']}" if facts.get("positions_gained") \
                else f"↓{facts.get('positions_lost', 0)}"
            parts.append(f"from:P{facts['from_position']} to:P{facts['to_position']} {arrow}")
        elif "from_position" in facts:
            parts.append(f"from:P{facts['from_position']}")
        # scalar / state anchors (frozen order; method emitted last to match A.3)
        if "tyre_from" in facts:
            parts.append(f"tyre_from:{facts['tyre_from']}")
        if "tyre_to" in facts:
            parts.append(f"tyre_to:{facts['tyre_to']}")
        for key, anchor in _DUR_ANCHOR.items():
            if key in facts:
                parts.append(f"{anchor}:{fmt_seconds(float(facts[key]))}")
        if "cause" in facts:
            parts.append(f"cause:{slug(facts['cause'])}")
        if "state" in facts:
            parts.append(f"state:{slug(facts['state'])}")
        if "flag" in facts:
            parts.append(f"flag:{slug(facts['flag'])}")
        if "result" in facts:
            parts.append(f"result:{facts['result']}")
        if "final_position" in facts:
            parts.append(f"final:P{facts['final_position']}")
        if "turn" in facts:
            parts.append(f"turn:{facts['turn']}")
        if isinstance(facts.get("leader"), ParticipantRef):
            parts.append(f"leader:{facts['leader'].name}")
        if "lap" in facts:
            parts.append(f"lap:{facts['lap']}")
        if "total_laps" in facts:
            parts.append(f"total:{facts['total_laps']}")
        if "track" in facts:
            parts.append(f"track:{facts['track']}")
        if "method" in facts:
            parts.append(f"method:{facts['method']}")
        return " ".join(parts)
