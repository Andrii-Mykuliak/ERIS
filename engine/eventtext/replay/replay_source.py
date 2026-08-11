"""Chronological replay source (requirements section 4.2).

Emits normalized messages in source event-time order (SRC-001) in one of three
modes: original-time, accelerated (configurable speed), or immediate batch (SRC-002).
Deterministic: same files + config -> same ordered stream (SRC-005).
"""
from __future__ import annotations

import time
from enum import Enum
from typing import Iterator, Optional

from ..domain import TelemetryMessage
from ..opendata.openf1_adapter import OpenF1Adapter


class ReplayMode(str, Enum):
    ORIGINAL = "original"
    ACCELERATED = "accelerated"
    BATCH = "batch"


class ChronologicalReplaySource:
    def __init__(self, adapter: OpenF1Adapter, mode: ReplayMode = ReplayMode.BATCH, speed: float = 10.0):
        self.adapter = adapter
        self.mode = mode
        self.speed = max(speed, 0.001)
        self._messages: Optional[list[TelemetryMessage]] = None

    def messages(self) -> list[TelemetryMessage]:
        if self._messages is None:
            self._messages = self.adapter.messages()
        return self._messages

    def stream(self, start_offset: int = 0) -> Iterator[TelemetryMessage]:
        msgs = self.messages()[start_offset:]
        if self.mode is ReplayMode.BATCH or not msgs:
            yield from msgs
            return
        base = msgs[0].event_timestamp
        wall0 = time.monotonic()
        for m in msgs:
            if self.mode is ReplayMode.ACCELERATED:
                target = (m.event_timestamp - base).total_seconds() / self.speed
                sleep = target - (time.monotonic() - wall0)
                if sleep > 0:
                    time.sleep(min(sleep, 2.0))  # cap to keep demos responsive
            yield m
