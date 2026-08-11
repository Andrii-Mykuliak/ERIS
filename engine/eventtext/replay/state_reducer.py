"""Race-state reducer (requirements section 4.3).

Builds per-driver timelines from the normalized feeds so events can be enriched
with the state that held *at the event's timestamp*: positions, gaps, current lap,
and tyre compound. Each lookup returns the last-known value at or before the query
time and reports staleness (STATE-003).
"""
from __future__ import annotations

import bisect
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from ..opendata.openf1_adapter import OpenF1Adapter, _parse_ts

STALE_AFTER = timedelta(seconds=30)  # critical values older than this are flagged stale (STATE-003)


@dataclass
class _Timeline:
    times: list[datetime]
    values: list[float]

    def at(self, t: datetime) -> tuple[Optional[float], bool]:
        if not self.times:
            return None, True
        i = bisect.bisect_right(self.times, t) - 1
        if i < 0:
            return None, True
        stale = (t - self.times[i]) > STALE_AFTER
        return self.values[i], stale


class RaceStateReducer:
    def __init__(self, adapter: OpenF1Adapter):
        self.adapter = adapter
        self.total_laps: Optional[int] = adapter.manifest().total_laps
        self._positions: dict[int, _Timeline] = {}
        self._interval: dict[int, _Timeline] = {}
        self._gap_leader: dict[int, _Timeline] = {}
        self._lap_starts: dict[int, list[tuple[datetime, int]]] = {}
        self._build()

    def _build(self) -> None:
        pos_raw: dict[int, list[tuple[datetime, float]]] = {}
        for row in self.adapter.feed("position"):
            ts = _parse_ts(row.get("date"))
            drv = row.get("driver_number")
            if ts and drv is not None and row.get("position") is not None:
                pos_raw.setdefault(drv, []).append((ts, float(row["position"])))
        self._positions = self._timelines(pos_raw)

        iv_raw: dict[int, list[tuple[datetime, float]]] = {}
        gl_raw: dict[int, list[tuple[datetime, float]]] = {}
        for row in self.adapter.feed("intervals"):
            ts = _parse_ts(row.get("date"))
            drv = row.get("driver_number")
            if not ts or drv is None:
                continue
            iv = row.get("interval")
            gl = row.get("gap_to_leader")
            if isinstance(iv, (int, float)):
                iv_raw.setdefault(drv, []).append((ts, float(iv)))
            if isinstance(gl, (int, float)):
                gl_raw.setdefault(drv, []).append((ts, float(gl)))
        self._interval = self._timelines(iv_raw)
        self._gap_leader = self._timelines(gl_raw)

        for row in self.adapter.feed("laps"):
            ts = _parse_ts(row.get("date_start"))
            drv = row.get("driver_number")
            ln = row.get("lap_number")
            if ts and drv is not None and ln is not None:
                self._lap_starts.setdefault(drv, []).append((ts, int(ln)))
        for drv in self._lap_starts:
            self._lap_starts[drv].sort()

    @staticmethod
    def _timelines(raw: dict[int, list[tuple[datetime, float]]]) -> dict[int, _Timeline]:
        out: dict[int, _Timeline] = {}
        for drv, pairs in raw.items():
            pairs.sort()
            out[drv] = _Timeline([p[0] for p in pairs], [p[1] for p in pairs])
        return out

    # --- lookups ------------------------------------------------------------
    def position_at(self, driver: int, t: datetime) -> tuple[Optional[int], bool]:
        tl = self._positions.get(driver)
        if not tl:
            return None, True
        v, stale = tl.at(t)
        return (int(v) if v is not None else None), stale

    def interval_ahead_at(self, driver: int, t: datetime) -> tuple[Optional[float], bool]:
        tl = self._interval.get(driver)
        return tl.at(t) if tl else (None, True)

    def gap_to_leader_at(self, driver: int, t: datetime) -> tuple[Optional[float], bool]:
        tl = self._gap_leader.get(driver)
        return tl.at(t) if tl else (None, True)

    def lap_at(self, driver: int, t: datetime) -> Optional[int]:
        laps = self._lap_starts.get(driver)
        if not laps:
            return None
        i = bisect.bisect_right([x[0] for x in laps], t) - 1
        return laps[i][1] if i >= 0 else laps[0][1]

    def race_lap_at(self, t: datetime) -> Optional[int]:
        """Approximate global race lap = max current lap across drivers."""
        vals = [self.lap_at(d, t) for d in self._lap_starts]
        vals = [v for v in vals if v is not None]
        return max(vals) if vals else None
