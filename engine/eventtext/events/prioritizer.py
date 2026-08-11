"""Deterministic rule-based event prioritizer (requirements sections 4.5, 6).

Supporting infrastructure only — NOT a learned saliency model (SEL-008). Produces
an auditable integer score with a stored breakdown so the end-to-end demo can pick
one event per cycle deterministically.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from ..domain import CanonicalRaceEvent, RaceEventType

BASE_SCORE: dict[RaceEventType, int] = {
    RaceEventType.RACE_RESULT: 100,
    RaceEventType.LEAD_CHANGE: 90,
    RaceEventType.SAFETY_CAR: 85,
    RaceEventType.FLAG_CHANGE: 85,
    RaceEventType.RETIREMENT: 80,
    RaceEventType.COLLISION: 80,
    RaceEventType.OVERTAKE: 70,
    RaceEventType.PENALTY: 65,
    RaceEventType.INVESTIGATION: 65,
    RaceEventType.PIT_STOP: 50,
    RaceEventType.FASTEST_LAP: 45,
    RaceEventType.SPIN: 30,
}


@dataclass
class ScoreBreakdown:
    event_id: str
    base: int
    modifiers: list[tuple[str, int]]
    final: int
    selected: bool = False
    reason: str = ""


def _affected_position(ev: CanonicalRaceEvent) -> Optional[int]:
    if ev.position and ev.position.to_position is not None:
        return ev.position.to_position
    if ev.outcome and ev.outcome.final_position is not None:
        return ev.outcome.final_position
    return None


def score_event(ev: CanonicalRaceEvent) -> ScoreBreakdown:
    base = BASE_SCORE.get(ev.event_type, 5)
    mods: list[tuple[str, int]] = []
    pos = _affected_position(ev)

    if ev.event_type in (RaceEventType.LEAD_CHANGE, RaceEventType.RACE_RESULT) or pos == 1:
        mods.append(("changes_p1_or_win", 20))
    if pos is not None and pos <= 3:
        mods.append(("top_three", 10))
    if ev.lap is not None and ev.total_laps and ev.lap >= 0.9 * ev.total_laps:
        mods.append(("final_10_percent", 10))
    if ev.gap_before_seconds is not None and ev.gap_before_seconds <= 0.5:
        mods.append(("close_gap", 5))
    if ev.tags.get("pit_cycle") == "true":
        mods.append(("pit_cycle_explains_change", -50))
    if ev.validation_flags:
        mods.append(("stale_or_invalid", -100))

    final = base + sum(m[1] for m in mods)
    return ScoreBreakdown(ev.event_id, base, mods, final)


class RuleBasedPrioritizer:
    """Selects at most one event per commentary cycle (SEL-002) with a cooldown (SEL-004)."""

    def __init__(self, cooldown_seconds: float = 30.0):
        self.cooldown_seconds = cooldown_seconds

    def rank(self, events: list[CanonicalRaceEvent]) -> list[ScoreBreakdown]:
        scored = [score_event(e) for e in events]
        order = {e.event_id: e.event_timestamp for e in events}
        scored.sort(key=lambda s: (-s.final, order[s.event_id].isoformat(), s.event_id))  # SEL-003 tie-break
        return scored

    def select_sequence(self, events: list[CanonicalRaceEvent]) -> list[ScoreBreakdown]:
        """One selection per chronological cycle with duplicate cooldown, for the demo."""
        by_id = {e.event_id: e for e in events}
        chosen: list[ScoreBreakdown] = []
        recent: dict[str, float] = {}
        for ev in sorted(events, key=lambda e: e.event_timestamp):
            sb = score_event(ev)
            key = self._dupe_key(ev)
            t = ev.event_timestamp.timestamp()
            if key in recent and (t - recent[key]) < self.cooldown_seconds:
                sb.modifiers.append(("recent_duplicate", -30))
                sb.final -= 30
                sb.selected = False
                sb.reason = "suppressed by cooldown"
                chosen.append(sb)
                continue
            recent[key] = t
            sb.selected = sb.final > 0
            sb.reason = "selected" if sb.selected else "score<=0"
            chosen.append(sb)
        return chosen

    @staticmethod
    def _dupe_key(ev: CanonicalRaceEvent) -> str:
        actor = ev.actor.number if ev.actor else "-"
        return f"{ev.event_type.value}:{actor}"
