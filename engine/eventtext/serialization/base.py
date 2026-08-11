"""Serializer interface + shared fact extraction (requirements section 4.7).

`ordered_facts` is the single source of the meaningful facts every representation
must encode, in a frozen order (SER-003). Each serializer renders exactly these
facts in its own syntax and adds nothing (SER-004). This makes semantic
equivalence testable: all four serializers consume the same fact list.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any, Optional

from ..domain import CanonicalRaceEvent, ParticipantRef, RaceEventType, SerializedEvent

# Frozen canonical field order shared by all serializers (matches Appendix A.3 examples).
FIELD_ORDER = [
    "event", "actor", "rival", "leader",
    "from_position", "to_position", "positions_gained", "positions_lost", "retained",
    "tyre_from", "tyre_to",
    "gap_before", "gap_after", "lap_time", "stop_time", "penalty", "margin",
    "cause", "state", "flag", "result", "final_position",
    "turn", "lap", "total_laps", "track", "method",
]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")


def fmt_seconds(x: float) -> str:
    return f"{x:g}s"


def ordered_facts(ev: CanonicalRaceEvent) -> list[tuple[str, Any]]:
    """Return present meaningful facts as (canonical_key, typed_value), frozen order."""
    f: dict[str, Any] = {"event": ev.event_type}
    if ev.actor:
        f["actor"] = ev.actor
    if ev.rival:
        f["rival"] = ev.rival
    if ev.leader:
        f["leader"] = ev.leader
    p = ev.position
    if p:
        if p.retained and p.from_position is not None:
            f["retained"] = True
            f["from_position"] = p.from_position
        else:
            if p.from_position is not None:
                f["from_position"] = p.from_position
            if p.to_position is not None and not (p.retained):
                f["to_position"] = p.to_position
            if p.positions_gained:
                f["positions_gained"] = p.positions_gained
            if p.positions_lost:
                f["positions_lost"] = p.positions_lost
    if ev.method:
        f["method"] = ev.method
    if ev.gap_before_seconds is not None:
        f["gap_before"] = ev.gap_before_seconds
    if ev.gap_after_seconds is not None:
        f["gap_after"] = ev.gap_after_seconds
    if ev.lap_time_seconds is not None:
        f["lap_time"] = ev.lap_time_seconds
    if ev.stop_time_seconds is not None:
        f["stop_time"] = ev.stop_time_seconds
    if ev.penalty_seconds is not None:
        f["penalty"] = ev.penalty_seconds
    if ev.margin_seconds is not None:
        f["margin"] = ev.margin_seconds
    if ev.tyres and ev.tyres.tyre_from:
        f["tyre_from"] = ev.tyres.tyre_from
    if ev.tyres and ev.tyres.tyre_to:
        f["tyre_to"] = ev.tyres.tyre_to
    if ev.reason:
        f["cause"] = ev.reason
    if ev.race_control and ev.race_control.state:
        f["state"] = ev.race_control.state
    if ev.race_control and ev.race_control.flag:
        f["flag"] = ev.race_control.flag
    if ev.outcome and ev.outcome.result:
        f["result"] = ev.outcome.result
    if ev.outcome and ev.outcome.final_position is not None:
        f["final_position"] = ev.outcome.final_position
    if ev.turn is not None:
        f["turn"] = ev.turn
    if ev.lap is not None:
        f["lap"] = ev.lap
    if ev.total_laps is not None:
        f["total_laps"] = ev.total_laps
    if ev.track:
        f["track"] = ev.track
    return [(k, f[k]) for k in FIELD_ORDER if k in f]


def name(ref: ParticipantRef) -> str:
    return ref.name


class IEventSerializer(ABC):
    """Shared serializer interface (SER-001). Stateless and deterministic (SER-005)."""
    representation_id: str = ""
    representation_version: str = ""

    @abstractmethod
    def render(self, ev: CanonicalRaceEvent) -> str:
        ...

    def serialize(self, ev: CanonicalRaceEvent, token_count: Optional[int] = None) -> SerializedEvent:
        return SerializedEvent.build(
            ev.event_id, self.representation_id, self.representation_version,
            self.render(ev), token_count,
        )


SERIALIZERS: dict[str, "IEventSerializer"] = {}


def register(cls):
    SERIALIZERS[cls.representation_id] = cls()
    return cls


def get_serializer(rep_id: str) -> "IEventSerializer":
    if rep_id not in SERIALIZERS:
        raise KeyError(f"unknown representation '{rep_id}'. known: {sorted(SERIALIZERS)}")
    return SERIALIZERS[rep_id]
