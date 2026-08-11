"""Entailment-aware v2 evaluation (structured-semantic-evaluator-v2.2).

This module is ADDITIVE. It does not modify the frozen v1 artifacts, the v2 schema/prompt/
gold, or the strict `evaluator.py` (which remains the raw-schema + canonical baseline). It
re-scores an already-parsed prediction against the typed gold under three clearly separated
concepts, applying one deterministic, logically-valid entailment rule.

Three layers (each a separate metric — never collapsed):

  1. Schema validity   — the existing JSON Schema result, used verbatim (`schema_valid`,
                         mirrored as `strict_frozen_schema_valid`). We never reinterpret a
                         schema-invalid output as schema-valid, and never mutate this field.
                         `policy_consistent_typed_valid` is the ADDITIVE intended-contract
                         metric: frozen-schema validity after removing ONLY an optional
                         observation whose same-field `transition.after` is present and exactly
                         type+value equal (no coercion). It credits the policy-§2 optional
                         observation without relaxing the schema. Provenance is preserved per
                         output (`normalization_applied`, `removed_paths`, and the schema
                         validation errors before/after normalization). Guarantees strict =>
                         policy-consistent; a contradictory, unsupported, string-"null", or
                         missing-required output stays invalid.
  2. Semantic          — is every returned value supported by evidence (== a gold slot) or
                         entailed by another correct returned slot? Redundancy is correct.
  3. Canonical         — does the normalized output equal the preferred minimal gold
                         serialization exactly? (the old `event_exact_match`, renamed.)

The single entailment rule (logically valid, unambiguous, position-only — the only field that
has both an observation and a transition form in the schema):

    <role>.transitions.position.after = X   entails   <role>.observations.position = X

A matching final-position observation is therefore ENTAILED-REDUNDANT (semantically correct,
non-canonical). A non-matching one is CONTRADICTORY. No entailment runs in the other direction
(an observation does NOT entail a transition: the `before` value is not recoverable), and no
entailment is invented for any other predicate.
"""
from __future__ import annotations

import copy

from eventtext.structured_v2 import schema as S

SEMANTIC_EVALUATOR_VERSION = "structured-semantic-evaluator-v2.2"

_NUMERIC_INT = ("position", "lap")
_ROLES = ("actor", "counterpart")


def _leaf_key(path):
    for token in reversed(path.split(".")):
        if token in ("position", "lap", "lap_time", "tyre", "result", "state"):
            return token
    return path.split(".")[-1]


def _norm(path, value):
    if value is None:
        return "null"
    key = _leaf_key(path)
    try:
        if key in _NUMERIC_INT:
            return str(int(value))
        if key == "lap_time":
            return format(float(value), ".6f")
    except (TypeError, ValueError):
        return f"<<{value!r}>>"          # non-numeric where numeric expected -> unmatchable token
    return str(value)


def _valid_paths():
    paths = {"event_type", "participants.actor", "participants.counterpart", "context.lap", "race.state"}
    for r in _ROLES:
        for o in ("position", "lap_time", "result"):
            paths.add(f"{r}.observations.{o}")
        for t in ("position", "tyre"):
            paths.add(f"{r}.transitions.{t}.before")
            paths.add(f"{r}.transitions.{t}.after")
    return paths


VALID_PATHS = _valid_paths()


def flatten(obj):
    """Defensive lossless (path -> normalized value) over an arbitrary parsed object. Unlike
    evaluator.flatten_slots it never raises on malformed (non-dict) blocks."""
    slots = {}
    if not isinstance(obj, dict):
        return slots
    slots["event_type"] = _norm("event_type", obj.get("event_type"))
    part = obj.get("participants")
    if isinstance(part, dict):
        slots["participants.actor"] = _norm("participants.actor", part.get("actor"))
        slots["participants.counterpart"] = _norm("participants.counterpart", part.get("counterpart"))
    ctx = obj.get("context")
    if isinstance(ctx, dict) and "lap" in ctx:
        slots["context.lap"] = _norm("context.lap", ctx.get("lap"))
    for role in _ROLES:
        block = obj.get(role)
        if not isinstance(block, dict):
            continue
        obs = block.get("observations")
        if isinstance(obs, dict):
            for k, v in obs.items():
                slots[f"{role}.observations.{k}"] = _norm(k, v)
        tr = block.get("transitions")
        if isinstance(tr, dict):
            for k, ba in tr.items():
                if isinstance(ba, dict):
                    slots[f"{role}.transitions.{k}.before"] = _norm(k, ba.get("before"))
                    slots[f"{role}.transitions.{k}.after"] = _norm(k, ba.get("after"))
    race = obj.get("race")
    if isinstance(race, dict) and "state" in race:
        slots["race.state"] = _norm("race.state", race.get("state"))
    return slots


def _exact_equal(a, b):
    """Exact JSON type + value equality; no coercion, tolerance, or rounding. bool is guarded:
    a JSON boolean and a JSON number are distinct types even though bool subclasses int."""
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if type(a) is not type(b):
        return False
    return a == b


def _normalize_policy_consistent(obj):
    """Deep-copy of obj; remove an optional observation ONLY when the same-field transition
    exists and observation == transition.after with exactly matching JSON type and value.
    Returns (normalized_copy, sorted removed JSON paths)."""
    out = copy.deepcopy(obj)
    removed = []
    for role in _ROLES:
        block = out.get(role)
        if not isinstance(block, dict):
            continue
        obs, tr = block.get("observations"), block.get("transitions")
        if not isinstance(obs, dict) or not isinstance(tr, dict):
            continue
        for field in list(obs):
            t = tr.get(field)
            if isinstance(t, dict) and "after" in t and _exact_equal(obs[field], t["after"]):
                del obs[field]
                removed.append(f"{role}.observations.{field}")
        if not obs:
            block.pop("observations", None)
    return out, sorted(removed)


def policy_consistent_validity(parsed, obj):
    """Intended-contract typed validity: frozen-schema validity after removing only the exactly
    equal, same-type entailed-redundant observation(s). Never mutates parsed.schema_valid, and
    guarantees strict_frozen_schema_valid => policy_consistent_typed_valid. A contradictory,
    unsupported, string-\"null\", or missing-required output is not rescued."""
    strict = bool(parsed.schema_valid)
    if not parsed.json_parse_valid or not isinstance(obj, dict):
        return {"strict_frozen_schema_valid": strict, "policy_consistent_typed_valid": strict,
                "normalization_applied": False, "removed_paths": [],
                "validation_errors_before": None, "validation_errors_after": None}
    errs_before = S.schema_errors(obj)
    norm, removed = _normalize_policy_consistent(obj)
    applied = bool(removed)
    errs_after = S.schema_errors(norm) if applied else list(errs_before)
    pc = strict or (len(errs_after) == 0)
    return {"strict_frozen_schema_valid": strict, "policy_consistent_typed_valid": pc,
            "normalization_applied": applied, "removed_paths": removed,
            "validation_errors_before": errs_before, "validation_errors_after": errs_after}


def _entailment_map(gold_paths):
    """From gold, the observations entailed by a correct transition: role.observations.position
    is entailed by role.transitions.position.after."""
    ent = {}
    for p, v in gold_paths.items():
        if p.endswith("transitions.position.after"):
            role = p.split(".")[0]
            ent[f"{role}.observations.position"] = v
    return ent


def classify(gold_obj, pred_obj):
    """Deterministic per-slot classification of a prediction against gold, entailment-aware.
    Returns per-slot classes + counts. Categories:
      direct | entailed_redundant | contradictory | wrong_value | unsupported_extra |
      wrong_placement   (predicted); plus missing_required (gold)."""
    gold = flatten(gold_obj)
    pred = flatten(pred_obj)
    ent = _entailment_map(gold)
    per_slot = {}
    for p, v in pred.items():
        if gold.get(p) == v:
            per_slot[p] = "direct"
        elif p in ent:
            per_slot[p] = "entailed_redundant" if v == ent[p] else "contradictory"
        elif p in gold:
            per_slot[p] = "wrong_value"
        elif p not in VALID_PATHS:
            per_slot[p] = "wrong_placement"
        else:
            per_slot[p] = "unsupported_extra"
    missing = sorted(p for p in gold if p not in pred)

    c = {k: 0 for k in ("direct", "entailed_redundant", "contradictory", "wrong_value",
                        "unsupported_extra", "wrong_placement")}
    for cls in per_slot.values():
        c[cls] += 1
    return {"per_slot": per_slot, "missing": missing, "counts": c,
            "gold_paths": gold, "pred_paths": pred, "entailed": ent}


def _prf(tp, fp, fn):
    p = tp / (tp + fp) if (tp + fp) else (1.0 if fn == 0 else 0.0)
    r = tp / (tp + fn) if (tp + fn) else (1.0 if fp == 0 else 0.0)
    f = (2 * p * r / (p + r)) if (p + r) else 0.0
    return round(p, 6), round(r, 6), round(f, 6)


def evaluate(gold_obj, parsed):
    """Entailment-aware evaluation of a ParsedV2 against the typed gold. Semantic layers are
    computed on the parsed JSON object REGARDLESS of schema validity (schema validity is
    reported verbatim, never used to zero the semantic metrics). If JSON did not parse, the
    semantic layers are 0."""
    rec = {"run_id": parsed.run_id, "event_id": parsed.event_id, "condition_id": parsed.condition_id,
           "event_type_gold": gold_obj.get("event_type"),
           "is_relational": (gold_obj.get("participants") or {}).get("counterpart") is not None,
           "semantic_evaluator_version": SEMANTIC_EVALUATOR_VERSION,
           # ---- layer 1: schema validity, verbatim ----
           "L1a_schema_valid": bool(parsed.schema_valid),
           "json_parse_valid": bool(parsed.json_parse_valid)}

    obj = parsed.obj if isinstance(parsed.obj, dict) else None
    rec["L1b_parseable_typed"] = bool(parsed.json_parse_valid and obj is not None)
    rec.update(policy_consistent_validity(parsed, obj))

    if obj is None:
        rec.update({"event_type_correct": False, "actor_correct": False, "counterpart_correct": False,
                    "L2_role_exact": False,
                    "direct_supported_slot_count": 0, "entailed_supported_slot_count": 0,
                    "entailed_redundant_slot_count": 0, "unsupported_extra_slot_count": 0,
                    "contradictory_slot_count": 0, "wrong_value_slot_count": 0,
                    "wrong_placement_slot_count": 0, "missing_required_slot_count": len(flatten(gold_obj)),
                    "semantic_slot_precision": 0.0, "semantic_slot_recall": 0.0, "semantic_slot_f1": 0.0,
                    "semantic_consistency": 0, "semantic_complete_match": 0, "canonical_exact_match": 0,
                    "L3_semantic_slot_f1": 0.0, "L4a_semantic_complete_match": 0, "L4b_canonical_exact_match": 0})
        return rec

    cl = classify(gold_obj, parsed.obj)
    c = cl["counts"]
    gold_paths, pred_paths = cl["gold_paths"], cl["pred_paths"]

    gpart = (gold_obj.get("participants") or {})
    ppart = (parsed.obj.get("participants") or {}) if isinstance(parsed.obj.get("participants"), dict) else {}
    event_type_correct = parsed.obj.get("event_type") == gold_obj.get("event_type")
    actor_correct = ppart.get("actor") == gpart.get("actor")
    counterpart_correct = ppart.get("counterpart") == gpart.get("counterpart")
    role_exact = event_type_correct and actor_correct and counterpart_correct

    direct = c["direct"]
    entailed = c["entailed_redundant"]
    unsupported = c["unsupported_extra"] + c["wrong_placement"]
    contradictory = c["contradictory"]
    wrong_value = c["wrong_value"]
    missing = len(cl["missing"])

    # entailment-aware slot P/R/F1: redundancy counts as a true positive (does not lower precision)
    tp = direct + entailed
    fp = unsupported + contradictory + wrong_value
    fn = missing
    p, r, f1 = _prf(tp, fp, fn)

    semantic_consistency = int(unsupported == 0 and contradictory == 0 and wrong_value == 0)
    semantic_complete = int(missing == 0 and semantic_consistency == 1)
    canonical_exact = int(set(pred_paths.items()) == set(gold_paths.items()))

    rec.update({
        "event_type_correct": event_type_correct, "actor_correct": actor_correct,
        "counterpart_correct": counterpart_correct, "L2_role_exact": role_exact,
        "direct_supported_slot_count": direct, "entailed_supported_slot_count": entailed,
        "entailed_redundant_slot_count": entailed, "unsupported_extra_slot_count": unsupported,
        "contradictory_slot_count": contradictory, "wrong_value_slot_count": wrong_value,
        "wrong_placement_slot_count": c["wrong_placement"], "missing_required_slot_count": missing,
        "semantic_slot_precision": p, "semantic_slot_recall": r, "semantic_slot_f1": f1,
        "semantic_consistency": semantic_consistency, "semantic_complete_match": semantic_complete,
        "canonical_exact_match": canonical_exact,
        # ---- named reporting layers ----
        "L3_semantic_slot_f1": f1, "L4a_semantic_complete_match": semantic_complete,
        "L4b_canonical_exact_match": canonical_exact,
    })
    return rec
