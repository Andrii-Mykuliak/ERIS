"""OpenF1 open-data adapter (requirements section 4.1).

Reads a cached OpenF1 session directory (read-only; DATA-003) and exposes:
  * the raw feed tables,
  * a SourceSessionManifest with per-file SHA-256 hashes (DATA-002),
  * a source-independent normalized TelemetryMessage stream (DATA-006).

OpenF1 data is CC-BY-4.0. Raw redistribution is permitted with attribution; the
DATA_STATEMENT records this (DATA-005).
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..domain import SourceSessionManifest, TelemetryMessage

ADAPTER_VERSION = "openf1-0.2.0"
LICENCE_NOTE = "OpenF1 API data, licensed CC-BY-4.0 (https://openf1.org). Attribution required."

FEEDS = [
    "session", "drivers", "laps", "pit", "stints", "intervals",
    "position", "race_control", "team_radio", "weather", "session_result", "overtakes",
]


def _parse_ts(value: Any) -> Optional[datetime]:
    if not value:
        return None
    s = str(value).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class OpenF1Adapter:
    def __init__(self, session_dir: str | Path):
        self.dir = Path(session_dir)
        if not self.dir.is_dir():
            raise FileNotFoundError(f"session dir not found: {self.dir}")
        # organized archive keeps message-source feeds under message_source/;
        # fall back to a flat legacy folder for backward compatibility.
        self.base = self.dir / "message_source" if (self.dir / "message_source").is_dir() else self.dir
        self._cache: dict[str, Any] = {}

    def _load(self, feed: str) -> Any:
        if feed not in self._cache:
            path = self.base / f"{feed}.json"
            self._cache[feed] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        return self._cache[feed]

    # --- raw feed accessors -------------------------------------------------
    @property
    def session(self) -> dict[str, Any]:
        return self._load("session")

    def feed(self, name: str) -> Any:
        return self._load(name)

    def drivers_by_number(self) -> dict[int, dict[str, Any]]:
        return {d["driver_number"]: d for d in self._load("drivers")}

    # --- manifest -----------------------------------------------------------
    def manifest(self) -> SourceSessionManifest:
        s = self.session
        hashes = {}
        for feed in FEEDS:
            p = self.base / f"{feed}.json"
            if p.exists():
                hashes[f"{feed}.json"] = _sha256(p)
        total_laps = None
        results = self._load("session_result")
        if results:
            total_laps = max((r.get("number_of_laps") or 0) for r in results) or None
        return SourceSessionManifest(
            source="OpenF1",
            session_id=str(s.get("session_key", self.dir.name)),
            retrieval=f"cached local directory: {self.dir.name}",
            licence_note=LICENCE_NOTE,
            date=s.get("date_start"),
            circuit=s.get("circuit_short_name") or s.get("location"),
            total_laps=total_laps,
            source_url=f"https://api.openf1.org/v1/?session_key={s.get('session_key')}",
            file_hashes=hashes,
            adapter_version=ADAPTER_VERSION,
        )

    # --- normalized message stream (DATA-006, SRC-001) ----------------------
    def messages(self) -> list[TelemetryMessage]:
        """Emit every dated row from every feed as a normalized message, ordered by
        event time with a stable secondary order on (feed, source sequence)."""
        sid = str(self.session.get("session_key", self.dir.name))
        rows: list[tuple[datetime, int, str, str, Optional[int], dict]] = []
        seq = 0
        dated_feeds = {
            "laps": ("date_start", "driver_number"),
            "pit": ("date", "driver_number"),
            "intervals": ("date", "driver_number"),
            "position": ("date", "driver_number"),
            "race_control": ("date", "driver_number"),
            "overtakes": ("date", "overtaking_driver_number"),
            "team_radio": ("date", "driver_number"),
            "weather": ("date", None),
        }
        for feed, (ts_key, drv_key) in dated_feeds.items():
            for row in self._load(feed):
                ts = _parse_ts(row.get(ts_key))
                if ts is None:
                    continue
                drv = row.get(drv_key) if drv_key else None
                rows.append((ts, seq, feed, ts_key, drv, row))
                seq += 1
        rows.sort(key=lambda r: (r[0], r[1]))
        out: list[TelemetryMessage] = []
        for i, (ts, s, feed, _ts_key, drv, row) in enumerate(rows):
            out.append(TelemetryMessage(
                id=f"{feed}:{s}",
                session_id=sid,
                event_timestamp=ts,
                type=feed,
                participant_id=drv,
                payload=row,
                source_sequence=i,
            ))
        return out


def load_session(session_dir: str | Path) -> OpenF1Adapter:
    return OpenF1Adapter(session_dir)
