"""Entailment-aware semantic evaluator tests (v2.1).

Covers the optional-observation entailment rule: a final-position observation matching a
correct transition's `after` is entailed-redundant (semantically correct, non-canonical); a
non-matching one is contradictory; an unsupported one stays unsupported; redundancy does not
lower semantic precision but may fail canonical exact match; a missing required transition
still fails semantic complete match; and the raw schema-validity result is untouched.
"""
import json
from pathlib import Path

from eventtext.structured_v2 import parser as P
from eventtext.structured_v2 import schema as S
from eventtext.structured_v2 import semantic_evaluator as SE

ROOT = Path(__file__).resolve().parents[1]

GOLD_PC = {"event_type": "position_change", "participants": {"actor": "HUL", "counterpart": "PER"},
           "context": {"lap": 1}, "actor": {"transitions": {"position": {"before": 16, "after": 15}}},
           "counterpart": {"transitions": {"position": {"before": 15, "after": 16}}}}


def _ev(gold, pred):
    return SE.evaluate(gold, P.parse("r", "e", "C1", "ok", json.dumps(pred)))


def test_1_matching_after_observation_is_entailed_redundant():
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": 15}          # == transitions.position.after
    ev = _ev(GOLD_PC, pred)
    assert ev["entailed_redundant_slot_count"] == 1
    assert ev["unsupported_extra_slot_count"] == 0
    assert ev["contradictory_slot_count"] == 0
    assert ev["semantic_consistency"] == 1
    assert ev["semantic_complete_match"] == 1


def test_2_conflicting_observation_is_contradictory():
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": 14}          # != after (15)
    ev = _ev(GOLD_PC, pred)
    assert ev["contradictory_slot_count"] == 1
    assert ev["entailed_redundant_slot_count"] == 0
    assert ev["semantic_consistency"] == 0
    assert ev["semantic_complete_match"] == 0


def test_3_unsupported_observation_stays_unsupported():
    # performance gold has no transition; an invented transition is NOT entailed by an observation
    gold = {"event_type": "performance", "participants": {"actor": "VER", "counterpart": None},
            "context": {"lap": 67}, "actor": {"observations": {"position": 1, "lap_time": 80.472}}}
    pred = json.loads(json.dumps(gold))
    pred["actor"]["transitions"] = {"position": {"before": 2, "after": 1}}
    ev = _ev(gold, pred)
    assert ev["unsupported_extra_slot_count"] == 2            # before + after both unsupported
    assert ev["entailed_redundant_slot_count"] == 0
    assert ev["semantic_consistency"] == 0


def test_4_entailed_redundancy_does_not_reduce_semantic_precision():
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": 15}
    ev = _ev(GOLD_PC, pred)
    assert ev["semantic_slot_precision"] == 1.0              # redundant slot counts as a TP
    assert ev["semantic_slot_f1"] == 1.0


def test_5_entailed_redundancy_may_still_fail_canonical_exact():
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": 15}
    ev = _ev(GOLD_PC, pred)
    assert ev["semantic_complete_match"] == 1
    assert ev["canonical_exact_match"] == 0                  # not the minimal serialization


def test_6_missing_required_transition_fails_semantic_complete():
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"] = {"observations": {"position": 15}}       # dropped the actor transition
    ev = _ev(GOLD_PC, pred)
    assert ev["missing_required_slot_count"] >= 2            # actor transition before+after gone
    assert ev["semantic_complete_match"] == 0
    # the surviving observation is still entailed-redundant, so consistency can remain 1
    assert ev["entailed_redundant_slot_count"] == 1


def test_7_raw_schema_validity_result_unchanged():
    # the redundant-observation output is schema-INVALID; the semantic layer must not rescue L1a
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": 15}
    parsed = P.parse("r", "e", "C1", "ok", json.dumps(pred))
    ev = SE.evaluate(GOLD_PC, parsed)
    assert parsed.schema_valid is False
    assert ev["L1a_schema_valid"] is False
    assert not S.is_schema_valid(pred)                       # schema itself unchanged
    # a truly canonical output is schema-valid and both layers agree
    ev2 = _ev(GOLD_PC, GOLD_PC)
    assert ev2["L1a_schema_valid"] is True and ev2["canonical_exact_match"] == 1


def test_8_no_frozen_artifacts_modified():
    # schema/prompt/gold shas match the frozen values; v2 schema still rejects the redundant obs
    assert S.schema_sha256() == "d90c4765f8426cd495ad003877a3384be5fe9d21e908ee058979e0fe2d21fccd"
    from eventtext.structured_v2.prompt import InterpretationPromptV2
    assert InterpretationPromptV2.from_file().sha256 == \
        "f233cb0ddb8cd63bd9aa262e9aa90f610ca431e1b05c8bce78eb6f154c13e622"
    import hashlib
    gold = (ROOT / "data/typed-gold.jsonl").read_bytes()
    assert hashlib.sha256(gold).hexdigest().startswith("6d622d3cf8e4b2b4")
    # evaluator.py (canonical baseline) is untouched: its version string is unchanged
    from eventtext.structured_v2.evaluator import EVALUATOR_VERSION
    assert EVALUATOR_VERSION == "structured-evaluator-v2"


# pit_service gold (real): counterpart is JSON null -> used for the string-"null" invariant
GOLD_PS = {"actor": {"observations": {"position": 9}, "transitions": {"tyre": {"after": "MEDIUM", "before": "HARD"}}},
           "context": {"lap": 37}, "event_type": "pit_service",
           "participants": {"actor": "RUS", "counterpart": None}}


def test_9_entailed_redundant_obs_passes_policy_consistent_typed_valid():
    # schema-invalid because of the redundant obs, but valid once the exactly-equal obs is removed
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": 15}          # == transitions.position.after
    ev = _ev(GOLD_PC, pred)
    assert ev["L1a_schema_valid"] is False                    # strict/frozen unchanged
    assert ev["strict_frozen_schema_valid"] is False
    assert ev["policy_consistent_typed_valid"] is True        # optional obs credited
    assert ev["normalization_applied"] is True
    assert ev["removed_paths"] == ["actor.observations.position"]
    assert ev["validation_errors_before"]                     # non-empty before
    assert ev["validation_errors_after"] == []                # clean after


def test_10_contradictory_obs_stays_invalid():
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": 14}          # != after (15): not removed
    ev = _ev(GOLD_PC, pred)
    assert ev["policy_consistent_typed_valid"] is False
    assert ev["normalization_applied"] is False
    assert ev["removed_paths"] == []


def test_11_strict_valid_implies_policy_consistent():
    ev = _ev(GOLD_PC, GOLD_PC)
    assert ev["strict_frozen_schema_valid"] is True
    assert ev["policy_consistent_typed_valid"] is True        # invariant: strict => policy-consistent
    assert ev["normalization_applied"] is False


def test_12_unsupported_and_missing_stay_invalid():
    # missing a required transition: removal cannot make it schema-valid
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"] = {"observations": {"position": 15}}        # no transition at all
    ev = _ev(GOLD_PC, pred)
    assert ev["policy_consistent_typed_valid"] is False
    # a non-position (unsupported) observation is forbidden and is NOT an entailed field
    pred2 = json.loads(json.dumps(GOLD_PC))
    pred2["actor"]["observations"] = {"lap_time": 80.472}
    ev2 = _ev(GOLD_PC, pred2)
    assert ev2["policy_consistent_typed_valid"] is False
    assert ev2["removed_paths"] == []


def test_13_string_null_stays_invalid():
    # pit_service counterpart must be JSON null; the string "null" is a genuine primitive error
    pred = json.loads(json.dumps(GOLD_PS))
    pred["participants"]["counterpart"] = "null"
    ev = _ev(GOLD_PS, pred)
    assert ev["L1a_schema_valid"] is False
    assert ev["policy_consistent_typed_valid"] is False       # not rescued


def test_14_type_mismatch_observation_not_removed():
    # obs.position as a STRING "15" vs transition.after INT 15: types differ -> exact_equal False
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": "15"}        # string, not int
    ev = _ev(GOLD_PC, pred)
    assert ev["normalization_applied"] is False               # no coercion: not removed
    assert ev["policy_consistent_typed_valid"] is False


def test_15_policy_consistent_never_mutates_frozen_schema_valid():
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": 15}
    parsed = P.parse("r", "e", "C1", "ok", json.dumps(pred))
    before = parsed.schema_valid
    SE.evaluate(GOLD_PC, parsed)
    assert parsed.schema_valid is before                      # untouched
    assert parsed.schema_valid is False
