"""Deterministic v2 evaluator (structured-evaluator-v2).

Compares a parsed v2 prediction against the typed v2 gold object. No human labels, no LLM
judge. Qualification hierarchy:

    L1a schema validity : json_parse_valid AND schema_valid
    L2 roles            : event_type + participants.actor + participants.counterpart all correct
    L3 typed-slot P/R/F1: partial credit over flattened typed leaves (path, value)
    L4b canonical exact : predicted object structurally equals the preferred minimal gold
                          serialization (raw field `event_exact_match` / `L4_event_exact_match`,
                          displayed as "canonical exact match (L4b)"; see report_labels).

    This module is the raw schema + canonical baseline. Entailment-aware SEMANTIC recovery
    (L3 semantic / L4a semantic-complete) lives in `semantic_evaluator.py`; the two are never
    conflated. A schema-invalid output here is a schema-contract failure, not a semantic verdict.

`wrong_slots` localizes divergence by leaf path (missing / spurious / wrong_value). A parse
or schema failure forces every downstream metric to its failing value. The evaluator also
lowers both prediction and gold through the v2->AtomicFact converter to report v1-comparable
atomic-fact P/R/F1 (diagnostic only; never part of the v2 endpoints).
"""
from __future__ import annotations

from . import converter as C

EVALUATOR_VERSION = "structured-evaluator-v2"

_NUMERIC_INT = ("position", "lap")


def _leaf_key(path: str) -> str:
    # last path segment used to pick value normalization (position/lap/lap_time/tyre/result/...)
    seg = path.split(".")
    for token in reversed(seg):
        if token in ("position", "lap", "lap_time", "tyre", "result", "state"):
            return token
    return seg[-1]


def _norm(path: str, value) -> str:
    if value is None:
        return "null"
    key = _leaf_key(path)
    if key in _NUMERIC_INT:
        return str(int(value))
    if key == "lap_time":
        return format(float(value), ".6f")
    return str(value)


def flatten_slots(obj: dict) -> set:
    """Lossless set of (path, normalized_value) leaves. Two v2 objects are structurally equal
    iff their slot sets are equal."""
    slots = {("event_type", _norm("event_type", obj.get("event_type")))}
    part = obj.get("participants", {})
    slots.add(("participants.actor", _norm("participants.actor", part.get("actor"))))
    slots.add(("participants.counterpart", _norm("participants.counterpart", part.get("counterpart"))))
    if "context" in obj:
        slots.add(("context.lap", _norm("context.lap", obj["context"]["lap"])))
    for role in ("actor", "counterpart"):
        block = obj.get(role)
        if not block:
            continue
        for k, v in block.get("observations", {}).items():
            slots.add((f"{role}.observations.{k}", _norm(k, v)))
        for k, ba in block.get("transitions", {}).items():
            slots.add((f"{role}.transitions.{k}.before", _norm(k, ba.get("before"))))
            slots.add((f"{role}.transitions.{k}.after", _norm(k, ba.get("after"))))
    if "race" in obj:
        slots.add(("race.state", _norm("race.state", obj["race"]["state"])))
    return slots


def _prf(tp, fp, fn):
    precision = tp / (tp + fp) if (tp + fp) else (1.0 if fn == 0 else 0.0)
    recall = tp / (tp + fn) if (tp + fn) else (1.0 if fp == 0 else 0.0)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) else 0.0
    return round(precision, 6), round(recall, 6), round(f1, 6)


def _localize(gold_slots, pred_slots):
    gold_by = dict(gold_slots)
    pred_by = dict(pred_slots)
    missing, spurious, wrong = [], [], []
    for path in sorted(set(gold_by) | set(pred_by)):
        if path not in pred_by:
            missing.append(path)
        elif path not in gold_by:
            spurious.append(path)
        elif gold_by[path] != pred_by[path]:
            wrong.append(path)
    return {"missing": missing, "spurious": spurious, "wrong_value": wrong}


def evaluate(gold_obj: dict, parsed, gold_atomic=None) -> dict:
    rec = {"run_id": parsed.run_id, "event_id": parsed.event_id, "condition_id": parsed.condition_id,
           "event_type": gold_obj.get("event_type"),
           "is_relational": gold_obj.get("participants", {}).get("counterpart") is not None,
           "generation_completed": parsed.generation_completed,
           "response_nonempty": parsed.response_nonempty,
           "json_parse_valid": parsed.json_parse_valid, "schema_valid": parsed.schema_valid,
           "evaluator_version": EVALUATOR_VERSION}

    gold_slots = flatten_slots(gold_obj)
    gold_af = C.frozen_fact_set(gold_atomic) if gold_atomic is not None else C.atomic_fact_set(gold_obj)

    if not parsed.schema_valid:
        rec.update({"L1_syntactic": False, "event_type_correct": False, "actor_correct": False,
                    "counterpart_correct": False, "L2_role_exact": False,
                    "slot_tp": 0, "slot_fp": 0, "slot_fn": len(gold_slots),
                    "slot_precision": 0.0, "slot_recall": 0.0, "slot_f1": 0.0,
                    # raw historical field preserved; canonical aliases added (see report_labels)
                    "L4_event_exact_match": False, "L4b_canonical_exact_match": False,
                    "canonical_exact_match": False,
                    "atomic_fact_precision": 0.0, "atomic_fact_recall": 0.0, "atomic_fact_f1": 0.0,
                    "wrong_slots": {"missing": sorted(p for p, _ in gold_slots),
                                    "spurious": [], "wrong_value": []},
                    "schema_error_list": list(parsed.schema_error_list),
                    "parse_error": parsed.parse_error})
        return rec

    obj = parsed.obj
    pred_slots = flatten_slots(obj)
    part = obj.get("participants", {})
    gpart = gold_obj.get("participants", {})
    event_type_correct = obj.get("event_type") == gold_obj.get("event_type")
    actor_correct = part.get("actor") == gpart.get("actor")
    counterpart_correct = part.get("counterpart") == gpart.get("counterpart")
    role_exact = event_type_correct and actor_correct and counterpart_correct

    tp = len(pred_slots & gold_slots)
    fp = len(pred_slots - gold_slots)
    fn = len(gold_slots - pred_slots)
    p, r, f1 = _prf(tp, fp, fn)
    event_exact = pred_slots == gold_slots

    pred_af = C.atomic_fact_set(obj)
    atp = len(pred_af & gold_af)
    afp = len(pred_af - gold_af)
    afn = len(gold_af - pred_af)
    ap, ar, af1 = _prf(atp, afp, afn)

    rec.update({"L1_syntactic": True, "event_type_correct": event_type_correct,
                "actor_correct": actor_correct, "counterpart_correct": counterpart_correct,
                "L2_role_exact": role_exact,
                "slot_tp": tp, "slot_fp": fp, "slot_fn": fn,
                "slot_precision": p, "slot_recall": r, "slot_f1": f1,
                # raw historical field preserved; canonical aliases added (see report_labels)
                "L4_event_exact_match": event_exact, "L4b_canonical_exact_match": event_exact,
                "canonical_exact_match": event_exact,
                "atomic_fact_precision": ap, "atomic_fact_recall": ar, "atomic_fact_f1": af1,
                "wrong_slots": _localize(gold_slots, pred_slots),
                "schema_error_list": [], "parse_error": None})
    return rec
