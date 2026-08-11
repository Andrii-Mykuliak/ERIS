"""Score one model output against its typed gold with the frozen semantic evaluator v2.2.

`_score` is the scoring contract: it maps one generation and its gold interpretation to the
six metrics and the slot-level counts behind them. The orchestration pools the corpus.
"""
from __future__ import annotations
import json, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from eventtext.structured_v2 import parser as P            # noqa: E402
from eventtext.structured_v2 import semantic_evaluator as SE  # noqa: E402

CONDS = ["C1", "C2", "C3", "C4"]


def _jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def _score(gold_interp, etype, model, condition, event_id, run_id, status, response):
    parsed = P.parse(run_id, event_id, condition, status, response or "")
    ev = SE.evaluate(gold_interp, parsed)
    return {"model": model, "condition": condition, "event_id": event_id, "event_type": etype,
            "strict_frozen_schema_valid": ev["strict_frozen_schema_valid"],
            "policy_consistent_typed_valid": ev["policy_consistent_typed_valid"],
            "normalization_applied": ev["normalization_applied"], "removed_paths": ev["removed_paths"],
            "event_type_correct": ev["event_type_correct"], "actor_correct": ev["actor_correct"],
            "counterpart_correct": ev["counterpart_correct"], "role_exact": ev["L2_role_exact"],
            "direct_supported": ev["direct_supported_slot_count"],
            "entailed_redundant": ev["entailed_redundant_slot_count"],
            "unsupported_extra": ev["unsupported_extra_slot_count"],
            "contradictory": ev["contradictory_slot_count"], "wrong_value": ev["wrong_value_slot_count"],
            "wrong_placement": ev["wrong_placement_slot_count"],
            "missing_required": ev["missing_required_slot_count"],
            "semantic_slot_precision": ev["semantic_slot_precision"],
            "semantic_slot_recall": ev["semantic_slot_recall"], "semantic_slot_f1": ev["semantic_slot_f1"],
            "semantic_complete_match": ev["L4a_semantic_complete_match"],
            "canonical_exact_match": ev["L4b_canonical_exact_match"],
            "semantic_consistency": ev["semantic_consistency"],
            "validation_errors_before": ev["validation_errors_before"],
            "validation_errors_after": ev["validation_errors_after"],
            "semantic_evaluator_version": ev["semantic_evaluator_version"]}

