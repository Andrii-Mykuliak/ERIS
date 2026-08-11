"""Event detection + canonical build (requirements sections 4.4, 4.6).

Detects candidate events from the OpenF1 feeds, enriches them with reconstructed
state (positions, gaps, lap), builds immutable CanonicalRaceEvent objects with
provenance, and attaches validation flags. Missing data stays null — no invented
gaps/causes/tyres/consequences (EVT-003).
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Optional

from ..domain import (
    CanonicalRaceEvent, EventOutcome, ParticipantRef, PositionTransition,
    RaceControlState, RaceEventType, TyreTransition,
)
from ..domain.models import stable_hash
from ..opendata.openf1_adapter import OpenF1Adapter, _parse_ts
from ..replay.state_reducer import RaceStateReducer
from .validator import validate_event

_PENALTY_SECONDS = re.compile(r"(\d+)\s*SECOND", re.IGNORECASE)
_TURN = re.compile(r"TURN\s*(\d+)", re.IGNORECASE)


class EventDetector:
    def __init__(self, adapter: OpenF1Adapter):
        self.adapter = adapter
        self.reducer = RaceStateReducer(adapter)
        m = adapter.manifest()
        self.session_id = m.session_id
        self.track = m.circuit
        self.total_laps = m.total_laps
        self.drivers = adapter.drivers_by_number()

    # --- helpers ------------------------------------------------------------
    def _ref(self, number: Optional[int]) -> Optional[ParticipantRef]:
        if number is None:
            return None
        d = self.drivers.get(number, {})
        first, last = d.get("first_name"), d.get("last_name")
        name = f"{first} {last}" if first and last else (d.get("full_name") or f"Car {number}")
        return ParticipantRef(
            number=number,
            name=name,
            acronym=d.get("name_acronym"),
            team=d.get("team_name"),
        )

    def _finalize(self, ev: CanonicalRaceEvent) -> CanonicalRaceEvent:
        flags = validate_event(ev)
        return ev if not flags else CanonicalRaceEvent(**{**ev.__dict__, "validation_flags": tuple(flags)})

    def _mk_id(self, etype: RaceEventType, ts: datetime, *extra: str) -> str:
        return f"{etype.value[:3].upper()}-{stable_hash(etype.value, ts.isoformat(), *extra)}"

    # --- detectors ----------------------------------------------------------
    def detect_all(self) -> list[CanonicalRaceEvent]:
        events: list[CanonicalRaceEvent] = []
        events += self._overtakes()
        events += self._pit_stops()
        events += self._race_control()
        events += self._retirements()
        events += self._fastest_lap()
        events += self._race_result()
        events.sort(key=lambda e: e.event_timestamp)
        return events

    def _overtakes(self) -> list[CanonicalRaceEvent]:
        out = []
        for i, row in enumerate(self.adapter.feed("overtakes")):
            ts = _parse_ts(row.get("date"))
            a = row.get("overtaking_driver_number")
            r = row.get("overtaken_driver_number")
            pos = row.get("position")
            if ts is None or a is None or r is None or pos is None:
                continue
            to_pos = int(pos)
            from_pos = to_pos + 1
            gap, stale = self.reducer.interval_ahead_at(a, ts)
            # An on-track overtake gap is small; large/negative values are lapped-car
            # or pit-offset artifacts and must not be asserted as a pre-event gap (EVT-003).
            if gap is None or gap < 0 or gap > 30:
                gap, stale = None, True
            ev = CanonicalRaceEvent(
                event_id=self._mk_id(RaceEventType.OVERTAKE, ts, str(a), str(r)),
                session_id=self.session_id, event_type=RaceEventType.OVERTAKE,
                event_timestamp=ts, lap=self.reducer.lap_at(a, ts), total_laps=self.total_laps,
                track=self.track, actor=self._ref(a), rival=self._ref(r),
                position=PositionTransition(from_pos, to_pos, positions_gained=1),
                gap_before_seconds=(None if stale else gap),
                source_message_ids=(f"overtakes:{i}",),
                tags={"lead_change": "true"} if to_pos == 1 else {},
            )
            if ev.position.to_position == 1:
                ev = CanonicalRaceEvent(**{**ev.__dict__, "event_type": RaceEventType.LEAD_CHANGE})
            out.append(self._finalize(ev))
        return out

    def _pit_stops(self) -> list[CanonicalRaceEvent]:
        stints = self.adapter.feed("stints")
        out = []
        for i, row in enumerate(self.adapter.feed("pit")):
            ts = _parse_ts(row.get("date"))
            drv = row.get("driver_number")
            lap = row.get("lap_number")
            if ts is None or drv is None:
                continue
            stop = row.get("stop_duration")
            if stop is None:
                stop = row.get("pit_duration")
            tyre_from = tyre_to = None
            for s in stints:
                if s.get("driver_number") != drv:
                    continue
                if s.get("lap_end") == lap:
                    tyre_from = s.get("compound")
                if s.get("lap_start") == (lap + 1 if lap else None):
                    tyre_to = s.get("compound")
            p_before, _ = self.reducer.position_at(drv, ts)
            after_t = datetime.fromtimestamp(ts.timestamp() + 120, tz=timezone.utc)
            p_after, _ = self.reducer.position_at(drv, after_t)
            trans = None
            if p_before is not None and p_after is not None:
                if p_after == p_before:
                    trans = PositionTransition(p_before, p_after, retained=True)
                elif p_after > p_before:
                    trans = PositionTransition(p_before, p_after, positions_lost=p_after - p_before)
                else:
                    trans = PositionTransition(p_before, p_after, positions_gained=p_before - p_after)
            ev = CanonicalRaceEvent(
                event_id=self._mk_id(RaceEventType.PIT_STOP, ts, str(drv)),
                session_id=self.session_id, event_type=RaceEventType.PIT_STOP,
                event_timestamp=ts, lap=lap, total_laps=self.total_laps, track=self.track,
                actor=self._ref(drv), position=trans,
                stop_time_seconds=(float(stop) if isinstance(stop, (int, float)) else None),
                tyres=TyreTransition(tyre_from, tyre_to) if (tyre_from or tyre_to) else None,
                source_message_ids=(f"pit:{i}",),
            )
            out.append(self._finalize(ev))
        return out

    def _race_control(self) -> list[CanonicalRaceEvent]:
        out = []
        for i, row in enumerate(self.adapter.feed("race_control")):
            ts = _parse_ts(row.get("date"))
            if ts is None:
                continue
            msg = (row.get("message") or "").strip()
            up = msg.upper()
            cat = (row.get("category") or "").lower()
            drv = row.get("driver_number")
            lap = row.get("lap_number")
            turn = None
            mt = _TURN.search(msg)
            if mt:
                turn = int(mt.group(1))
            base = dict(session_id=self.session_id, event_timestamp=ts, lap=lap,
                        total_laps=self.total_laps, track=self.track, turn=turn,
                        source_message_ids=(f"race_control:{i}",), reason=msg)
            etype: Optional[RaceEventType] = None
            extra: dict = {}
            if cat == "safetycar" or "SAFETY CAR" in up or "VIRTUAL SAFETY" in up:
                etype = RaceEventType.SAFETY_CAR
                state = "deployed" if "DEPLOY" in up else ("ending" if "ENDING" in up or "IN THIS LAP" in up else "active")
                extra = dict(race_control=RaceControlState(state=state))
            elif "INVESTIGATION" in up or "NOTED" in up:
                etype = RaceEventType.INVESTIGATION
                extra = dict(actor=self._ref(drv), race_control=RaceControlState(state="under_investigation"))
            elif "PENALTY" in up:
                etype = RaceEventType.PENALTY
                pm = _PENALTY_SECONDS.search(msg)
                extra = dict(actor=self._ref(drv),
                             penalty_seconds=(float(pm.group(1)) if pm else None),
                             race_control=RaceControlState(state="announced"))
            elif cat == "flag" and row.get("flag"):
                etype = RaceEventType.FLAG_CHANGE
                extra = dict(race_control=RaceControlState(flag=row.get("flag")))
            if etype is None:
                continue
            ev = CanonicalRaceEvent(event_id=self._mk_id(etype, ts, str(drv), str(i)),
                                    event_type=etype, **base, **extra)
            out.append(self._finalize(ev))
        return out

    def _retirements(self) -> list[CanonicalRaceEvent]:
        out = []
        for i, row in enumerate(self.adapter.feed("session_result")):
            if not row.get("dnf"):
                continue
            drv = row.get("driver_number")
            laps_done = row.get("number_of_laps")
            ts = None
            starts = self.reducer._lap_starts.get(drv)
            if starts:
                ts = starts[-1][0]
            if ts is None:
                ts = _parse_ts(self.adapter.session.get("date_end"))
            if ts is None:
                continue
            ev = CanonicalRaceEvent(
                event_id=self._mk_id(RaceEventType.RETIREMENT, ts, str(drv)),
                session_id=self.session_id, event_type=RaceEventType.RETIREMENT,
                event_timestamp=ts, lap=laps_done, total_laps=self.total_laps, track=self.track,
                actor=self._ref(drv), outcome=EventOutcome(result="DNF"),
                source_message_ids=(f"session_result:{i}",),
            )
            out.append(self._finalize(ev))
        return out

    def _fastest_lap(self) -> list[CanonicalRaceEvent]:
        best = None
        for i, row in enumerate(self.adapter.feed("laps")):
            dur = row.get("lap_duration")
            if not isinstance(dur, (int, float)) or row.get("is_pit_out_lap"):
                continue
            if best is None or dur < best[0]:
                best = (dur, row, i)
        if best is None:
            return []
        dur, row, i = best
        start = _parse_ts(row.get("date_start"))
        ts = datetime.fromtimestamp(start.timestamp() + dur, tz=timezone.utc) if start else start
        drv = row.get("driver_number")
        pos, _ = self.reducer.position_at(drv, ts) if ts else (None, True)
        ev = CanonicalRaceEvent(
            event_id=self._mk_id(RaceEventType.FASTEST_LAP, ts, str(drv)),
            session_id=self.session_id, event_type=RaceEventType.FASTEST_LAP,
            event_timestamp=ts, lap=row.get("lap_number"), total_laps=self.total_laps, track=self.track,
            actor=self._ref(drv), lap_time_seconds=float(dur),
            position=PositionTransition(pos, pos, retained=True) if pos else None,
            source_message_ids=(f"laps:{i}",),
        )
        return [self._finalize(ev)]

    def _race_result(self) -> list[CanonicalRaceEvent]:
        results = self.adapter.feed("session_result")
        winner = next((r for r in results if r.get("position") == 1), None)
        if not winner:
            return []
        ts = _parse_ts(self.adapter.session.get("date_end"))
        if ts is None:
            return []
        runner_up = next((r for r in results if r.get("position") == 2), None)
        margin = runner_up.get("gap_to_leader") if runner_up else None
        ev = CanonicalRaceEvent(
            event_id=self._mk_id(RaceEventType.RACE_RESULT, ts, str(winner.get("driver_number"))),
            session_id=self.session_id, event_type=RaceEventType.RACE_RESULT,
            event_timestamp=ts, lap=winner.get("number_of_laps"), total_laps=self.total_laps,
            track=self.track, actor=self._ref(winner.get("driver_number")),
            outcome=EventOutcome(result="finished", final_position=1),
            margin_seconds=(float(margin) if isinstance(margin, (int, float)) else None),
            source_message_ids=("session_result:winner",),
        )
        return [self._finalize(ev)]
