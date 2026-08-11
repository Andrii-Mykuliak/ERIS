"""Canonical event validation (requirements section 4.6 EVT-004, section 5.4).

Returns a list of validation flags. An empty list means the event is valid.
Contradictions carry an explicit flag rather than being silently dropped (P8).
"""
from __future__ import annotations

from ..domain import CanonicalRaceEvent, RaceEventType


def validate_event(ev: CanonicalRaceEvent) -> list[str]:
    flags: list[str] = []
    p = ev.position

    # Position-transition rules (section 5.4)
    if ev.event_type in (RaceEventType.OVERTAKE, RaceEventType.LEAD_CHANGE):
        if not p or p.from_position is None or p.to_position is None:
            flags.append("overtake_missing_positions")
        elif not (p.to_position < p.from_position):
            flags.append("overtake_without_gained_position")
        elif p.positions_gained != (p.from_position - p.to_position):
            flags.append("overtake_gain_mismatch")
        if ev.actor is None or ev.rival is None:
            flags.append("overtake_missing_participant")

    if ev.event_type == RaceEventType.PENALTY and ev.actor is None:
        flags.append("penalty_without_actor")

    if ev.event_type == RaceEventType.INVESTIGATION:
        st = ev.race_control.state if ev.race_control else None
        if st != "under_investigation":
            flags.append("investigation_state_not_marked")
        if ev.penalty_seconds is not None or (ev.outcome and ev.outcome.result):
            flags.append("investigation_serialized_as_confirmed")

    if ev.event_type == RaceEventType.RETIREMENT:
        if not (ev.outcome and ev.outcome.result == "DNF"):
            flags.append("retirement_without_dnf")
        if ev.outcome and ev.outcome.final_position is not None:
            flags.append("dnf_with_finishing_position")

    if p and p.from_position is not None and p.to_position is not None:
        if p.to_position > p.from_position and p.positions_lost != (p.to_position - p.from_position):
            flags.append("loss_mismatch")

    return flags
