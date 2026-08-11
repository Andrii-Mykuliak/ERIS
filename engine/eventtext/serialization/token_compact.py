"""Token-compact baseline — fields/values header + row (section 7.1, Appendix A.3)."""
from __future__ import annotations

from ..domain import CanonicalRaceEvent, ParticipantRef
from .base import IEventSerializer, fmt_seconds, ordered_facts, register, slug

_COMPACT_KEY = {
    "from_position": "from", "to_position": "to",
    "positions_gained": "gain", "positions_lost": "loss",
    "stop_time": "stop", "total_laps": "total", "final_position": "final",
}
_DURATION = {"gap_before", "gap_after", "lap_time", "stop_time", "penalty", "margin"}


@register
class TokenCompactSerializer(IEventSerializer):
    representation_id = "token-compact"
    representation_version = "1.0"

    def render(self, ev: CanonicalRaceEvent) -> str:
        keys: list[str] = []
        vals: list[str] = []
        for key, value in ordered_facts(ev):
            keys.append(_COMPACT_KEY.get(key, key))
            vals.append(self._val(key, value))
        # commas are the row delimiter; strip any from free-text values
        vals = [v.replace(",", " ").strip() for v in vals]
        return "fields:" + ",".join(keys) + "\nvalues:" + ",".join(vals)

    @staticmethod
    def _val(key: str, value) -> str:
        if key == "event":
            return slug(value.value)
        if isinstance(value, ParticipantRef):
            return value.name
        if key in _DURATION:
            return fmt_seconds(float(value))
        if key == "retained":
            return "yes"
        return str(value)
