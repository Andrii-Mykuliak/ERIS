"""JSON serializer — explicit general-purpose baseline (section 7.1, Appendix A.3)."""
from __future__ import annotations

import json

from ..domain import CanonicalRaceEvent, ParticipantRef
from .base import IEventSerializer, ordered_facts, register, slug

_JSON_KEY = {
    "gap_before": "gap_before_seconds", "gap_after": "gap_after_seconds",
    "lap_time": "lap_time_seconds", "stop_time": "stop_time_seconds",
    "penalty": "penalty_seconds", "margin": "margin_seconds",
}
_DURATION = {"gap_before", "gap_after", "lap_time", "stop_time", "penalty", "margin"}


@register
class JsonEventSerializer(IEventSerializer):
    representation_id = "json"
    representation_version = "1.0"

    def render(self, ev: CanonicalRaceEvent) -> str:
        obj: dict[str, object] = {}
        for key, value in ordered_facts(ev):
            jkey = _JSON_KEY.get(key, key)
            if key == "event":
                obj[jkey] = slug(value.value)
            elif isinstance(value, ParticipantRef):
                obj[jkey] = value.name
            elif key in _DURATION:
                obj[jkey] = round(float(value), 3)
            else:
                obj[jkey] = value
        return json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
