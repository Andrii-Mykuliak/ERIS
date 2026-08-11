"""Strict v2 output parser (mirrors the frozen v1 parser discipline).

Distinguishes generation_completed / response_nonempty / json_parse_valid / schema_valid.
It does NOT strip fences or prose, extract a JSON substring, repair quotes/enums, or add/drop
fields. Duplicate JSON keys are a parse failure (no silent last-wins). Raw output is retained.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Optional

from . import schema as S


class _DuplicateKey(ValueError):
    pass


def _no_dup_keys(pairs):
    seen = {}
    for k, v in pairs:
        if k in seen:
            raise _DuplicateKey(f"duplicate key: {k}")
        seen[k] = v
    return seen


@dataclass(frozen=True)
class ParsedV2:
    run_id: str
    event_id: str
    condition_id: str
    raw_response: str
    generation_completed: bool
    response_nonempty: bool
    json_parse_valid: bool
    schema_valid: bool
    parse_error: Optional[str] = None
    schema_error_list: tuple = ()
    obj: Optional[dict] = field(default=None)

    def to_dict(self) -> dict:
        return {"run_id": self.run_id, "event_id": self.event_id, "condition_id": self.condition_id,
                "generation_completed": self.generation_completed,
                "response_nonempty": self.response_nonempty,
                "json_parse_valid": self.json_parse_valid, "schema_valid": self.schema_valid,
                "parse_error": self.parse_error, "schema_error_list": list(self.schema_error_list)}


def parse(run_id: str, event_id: str, condition_id: str, status: str, response: str) -> ParsedV2:
    generation_completed = status == "ok"
    raw = response if response is not None else ""
    nonempty = bool(raw.strip())

    def fail(json_valid, parse_err, schema_errs, obj=None):
        return ParsedV2(run_id, event_id, condition_id, raw, generation_completed, nonempty,
                        json_valid, False, parse_err, tuple(schema_errs), obj)

    if not generation_completed or not nonempty:
        return fail(False, None if generation_completed else f"transport:{status}", [])

    try:
        obj = json.loads(raw, object_pairs_hook=_no_dup_keys)
    except _DuplicateKey as e:
        return fail(False, str(e), [])
    except (json.JSONDecodeError, ValueError) as e:
        return fail(False, f"json:{e}", [])

    errs = S.schema_errors(obj)
    if errs:
        return fail(True, None, errs, obj if isinstance(obj, dict) else None)

    return ParsedV2(run_id, event_id, condition_id, raw, True, True, True, True, None, (), obj)
