"""event-interpretation-v2 JSON Schema (Draft 2020-12).

One unified schema for all five event types, with per-event conditional constraints via
allOf + if/then. additionalProperties=false at every object level. `observations`,
`transitions`, and the per-participant data objects require minProperties>=1 (no empty
objects). Only `participants.actor` and `participants.counterpart` are always required and
may be null; every other field/object is absent when not applicable.

The schema is built programmatically here (so the conditionals are correct) and can be
emitted to schemas/event-interpretation-v2.schema.json via `python -m ...schema emit`.
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import jsonschema

SCHEMA_VERSION = "event-interpretation-v2"
SCHEMA_PATH = Path(__file__).resolve().parents[3] / "data/schema.json"
EVENT_TYPES = ["position_change", "pit_service", "incident", "performance", "race_control"]


def _ba(t):
    return {"type": "object", "additionalProperties": False, "required": ["before", "after"],
            "properties": {"before": {"type": t}, "after": {"type": t}}}


def _observations():
    return {"type": "object", "additionalProperties": False, "minProperties": 1,
            "properties": {"position": {"type": "integer"}, "lap_time": {"type": "number"},
                           "result": {"type": "string"}}}


def _transitions():
    return {"type": "object", "additionalProperties": False, "minProperties": 1,
            "properties": {"position": _ba("integer"), "tyre": _ba("string")}}


def _participant_data():
    return {"type": "object", "additionalProperties": False, "minProperties": 1,
            "properties": {"observations": _observations(), "transitions": _transitions()}}


def _cond(et, then):
    return {"if": {"required": ["event_type"], "properties": {"event_type": {"const": et}}}, "then": then}


def build_schema() -> dict:
    base = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": SCHEMA_VERSION,
        "description": "Explicit typed event interpretation. participants.actor/counterpart are "
                       "resolved roles; context.lap is global event context; observations hold "
                       "values at event time; transitions hold explicit before/after changes; "
                       "race.state is a race-control state. Structural objects are schema "
                       "components, not evidence entities.",
        "type": "object", "additionalProperties": False,
        "required": ["event_type", "participants"],
        "properties": {
            "event_type": {"type": "string", "enum": EVENT_TYPES},
            "participants": {"type": "object", "additionalProperties": False,
                             "required": ["actor", "counterpart"],
                             "properties": {"actor": {"type": ["string", "null"]},
                                            "counterpart": {"type": ["string", "null"]}}},
            "context": {"type": "object", "additionalProperties": False, "required": ["lap"],
                        "properties": {"lap": {"type": "integer"}}},
            "actor": _participant_data(),
            "counterpart": _participant_data(),
            "race": {"type": "object", "additionalProperties": False, "required": ["state"],
                     "properties": {"state": {"type": "string"}}},
        },
        "allOf": [
            # position_change: two drivers, position before/after each; no race/tyre/observations
            _cond("position_change", {
                "required": ["context", "actor", "counterpart"],
                "not": {"required": ["race"]},
                "properties": {
                    "participants": {"properties": {"actor": {"type": "string"},
                                                    "counterpart": {"type": "string"}}},
                    "actor": {"required": ["transitions"], "not": {"required": ["observations"]},
                              "properties": {"transitions": {"required": ["position"],
                                                             "not": {"required": ["tyre"]}}}},
                    "counterpart": {"required": ["transitions"], "not": {"required": ["observations"]},
                                    "properties": {"transitions": {"required": ["position"],
                                                                   "not": {"required": ["tyre"]}}}},
                }}),
            # pit_service: actor tyre transition + position (as static observation OR
            # before/after transition, exactly one form); counterpart null; no race
            _cond("pit_service", {
                "required": ["context", "actor"],
                "allOf": [{"not": {"required": ["race"]}}, {"not": {"required": ["counterpart"]}}],
                "properties": {
                    "participants": {"properties": {"actor": {"type": "string"},
                                                    "counterpart": {"type": "null"}}},
                    "actor": {"required": ["transitions"],
                              "properties": {
                                  "observations": {"required": ["position"],
                                                   "allOf": [{"not": {"required": ["lap_time"]}},
                                                             {"not": {"required": ["result"]}}]},
                                  "transitions": {"required": ["tyre"]}}},
                },
                "oneOf": [
                    {"properties": {"actor": {"required": ["observations"], "properties": {
                        "transitions": {"not": {"required": ["position"]}}}}}},
                    {"properties": {"actor": {"not": {"required": ["observations"]}, "properties": {
                        "transitions": {"required": ["position"]}}}}},
                ]}),
            # performance: actor position + lap_time observations; no transitions/result; counterpart null
            _cond("performance", {
                "required": ["context", "actor"],
                "allOf": [{"not": {"required": ["race"]}}, {"not": {"required": ["counterpart"]}}],
                "properties": {
                    "participants": {"properties": {"actor": {"type": "string"},
                                                    "counterpart": {"type": "null"}}},
                    "actor": {"required": ["observations"], "not": {"required": ["transitions"]},
                              "properties": {"observations": {"required": ["position", "lap_time"],
                                                              "not": {"required": ["result"]}}}},
                }}),
            # incident: actor result observation only; counterpart null; no transitions/race
            _cond("incident", {
                "required": ["context", "actor"],
                "allOf": [{"not": {"required": ["race"]}}, {"not": {"required": ["counterpart"]}}],
                "properties": {
                    "participants": {"properties": {"actor": {"type": "string"},
                                                    "counterpart": {"type": "null"}}},
                    "actor": {"required": ["observations"], "not": {"required": ["transitions"]},
                              "properties": {"observations": {"required": ["result"],
                                                              "allOf": [{"not": {"required": ["position"]}},
                                                                        {"not": {"required": ["lap_time"]}}]}}},
                }}),
            # race_control: race.state only; no actor/counterpart data
            _cond("race_control", {
                "required": ["context", "race"],
                "allOf": [{"not": {"required": ["actor"]}}, {"not": {"required": ["counterpart"]}}],
                "properties": {
                    "participants": {"properties": {"actor": {"type": "null"},
                                                    "counterpart": {"type": "null"}}},
                    "race": {"required": ["state"]}}}),
        ],
    }
    return base


@lru_cache(maxsize=1)
def schema() -> dict:
    if SCHEMA_PATH.exists():
        return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    return build_schema()


@lru_cache(maxsize=1)
def schema_sha256() -> str:
    return hashlib.sha256(json.dumps(schema(), sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def _validator():
    return jsonschema.Draft202012Validator(schema())


def schema_errors(obj) -> list:
    errs = sorted(_validator().iter_errors(obj),
                  key=lambda e: (list(e.absolute_path), e.validator, str(e.message)))
    return [f"{'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}" for e in errs]


def is_schema_valid(obj) -> bool:
    return _validator().is_valid(obj)


def emit():
    SCHEMA_PATH.parent.mkdir(parents=True, exist_ok=True)
    SCHEMA_PATH.write_text(json.dumps(build_schema(), indent=2) + "\n", encoding="utf-8")
    print("wrote", SCHEMA_PATH, "sha256", schema_sha256())


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "emit":
        emit()
