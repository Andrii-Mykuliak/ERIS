"""Deterministic v2 gold builder from the frozen semantic source.

Reads ONLY the frozen dataset row (atomic_facts, category, gold_claims) — the same source
v1 gold uses — and lowers it into an explicit typed v2 event object. No manual gold edits,
no model output, no float rounding: numeric values pass through verbatim from the frozen
JSON. Gold is condition-independent (one bundle underlies C1-C4), exactly as in v1.

Round-trip contract: `converter.atomic_fact_set(build_v2(rec)) == frozen_fact_set(rec)` for
every frozen event. This is asserted in the consistency gate, never assumed.
"""
from __future__ import annotations

import hashlib
import json

RACE = "race"
OBSERVATION_PREDICATES = ("position", "lap_time", "result")
TRANSITION_PREDICATES = ("position", "tyre")


class GoldBuildError(ValueError):
    pass


def build_v2(event_id, event_type, actor, counterpart, atomic_facts) -> dict:
    obj = {"event_type": event_type,
           "participants": {"actor": actor, "counterpart": counterpart}}
    context_lap = None
    race_state = None
    blocks: dict = {}

    for row in atomic_facts:
        subject, predicate, value, role = tuple(row)
        if subject == RACE and predicate == "lap" and role == "context":
            context_lap = value
        elif subject == RACE and predicate == "state" and role == "at":
            race_state = value
        elif role == "at" and predicate in OBSERVATION_PREDICATES:
            blocks.setdefault(subject, {}).setdefault("observations", {})[predicate] = value
        elif role in ("before", "after") and predicate in TRANSITION_PREDICATES:
            blocks.setdefault(subject, {}).setdefault("transitions", {}) \
                .setdefault(predicate, {})[role] = value
        else:
            raise GoldBuildError(f"{event_id}: unmappable fact {(subject, predicate, value, role)}")

    if context_lap is not None:
        obj["context"] = {"lap": context_lap}
    for role_key, subject in (("actor", actor), ("counterpart", counterpart)):
        if subject is not None and subject in blocks:
            obj[role_key] = blocks[subject]
    if race_state is not None:
        obj["race"] = {"state": race_state}

    stray = set(blocks) - {actor, counterpart} - {None}
    if stray:
        raise GoldBuildError(f"{event_id}: facts for non-participant subjects {sorted(stray)}")
    return obj


def build_v2_from_record(rec: dict) -> dict:
    gc = {g["key"]: g["value"] for g in rec.get("gold_claims", [])}
    event_type = rec.get("category") or rec.get("event_category")
    return build_v2(rec["event_id"], event_type, gc.get("actor"), gc.get("counterpart"),
                    rec["atomic_facts"])


def gold_checksum(obj: dict) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def gold_record(rec: dict) -> dict:
    obj = build_v2_from_record(rec)
    return {"event_id": rec["event_id"], "category": rec["category"],
            "is_relational": rec.get("is_relational"),
            "interpretation": obj, "gold_checksum": gold_checksum(obj)}
