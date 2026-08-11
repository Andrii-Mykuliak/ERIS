"""Event DSL v1 — the initial ambiguous notation kept as an ablation baseline
(section 7.1, Appendix A.3). Deliberately uses leak-prone forms: @TRACK, Lx/y,
bare P5 -> P4, quoted names, and ';' clause separators."""
from __future__ import annotations

from ..domain import CanonicalRaceEvent, ParticipantRef, RaceEventType
from .base import IEventSerializer, fmt_seconds, ordered_facts, register, slug

_DUR_CLAUSE = {
    "gap_before": "GAP_BEFORE", "gap_after": "GAP_AFTER", "lap_time": "LAP_TIME",
    "stop_time": "STOP", "penalty": "PENALTY", "margin": "MARGIN",
}


@register
class RaceDslV1Serializer(IEventSerializer):
    representation_id = "race-dsl-v1"
    representation_version = "1.0"

    def render(self, ev: CanonicalRaceEvent) -> str:
        facts = dict(ordered_facts(ev))
        code = slug(ev.event_type.value).upper()
        method = f"[{facts['method']}]" if "method" in facts else ""
        track = str(facts.get("track", "")).upper()
        header = f"{code}{method}"
        if track:
            header += f" @ {track}"
        if "lap" in facts:
            header += f" L{facts['lap']}/{facts.get('total_laps', '?')}"
        clauses: list[str] = []
        a = facts.get("actor")
        r = facts.get("rival")
        op = "×" if ev.event_type == RaceEventType.COLLISION else ">"
        if isinstance(a, ParticipantRef) and isinstance(r, ParticipantRef):
            clauses.append(f'ACTOR "{a.name}" {op} RIVAL "{r.name}"')
        else:
            if isinstance(a, ParticipantRef):
                clauses.append(f'ACTOR "{a.name}"')
            if isinstance(r, ParticipantRef):
                clauses.append(f'RIVAL "{r.name}"')
        if facts.get("retained"):
            clauses.append(f"POS P{facts['from_position']} =")
        elif "from_position" in facts and "to_position" in facts:
            clauses.append(f"POS P{facts['from_position']} -> P{facts['to_position']}")
        elif "from_position" in facts:
            clauses.append(f"POS P{facts['from_position']}")
        for key, label in _DUR_CLAUSE.items():
            if key in facts:
                clauses.append(f"{label} {fmt_seconds(float(facts[key]))}")
        if "tyre_from" in facts or "tyre_to" in facts:
            clauses.append(f"TYRE {facts.get('tyre_from','?')}->{facts.get('tyre_to','?')}")
        if "cause" in facts:
            clauses.append(f"CAUSE {facts['cause']}")
        if "state" in facts:
            clauses.append(f"STATE {facts['state']}")
        if "flag" in facts:
            clauses.append(f"FLAG {facts['flag']}")
        if "result" in facts:
            clauses.append(f"RESULT {facts['result']}")
        if "final_position" in facts:
            clauses.append(f"FINAL P{facts['final_position']}")
        if "turn" in facts:
            clauses.append(f"TURN {facts['turn']}")
        return header + ": " + "; ".join(clauses) + ";"
