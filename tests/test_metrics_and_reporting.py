"""Guards on v2 result-interpretation consistency.

These pin the report-generation vocabulary and the interpretation contract so labels stay
consistent across scripts and reports: entailed redundancy is never called a hallucination,
schema-invalid is never treated as automatically semantically wrong, L4a and L4b stay distinct,
the semantic re-evaluation is labelled post-hoc, the Ollama runtime asymmetry is recorded,
partial snapshots are provisional, sparse categories are flagged, non-significance is not
equivalence, raw historical fields survive, and every model is interpreted with the same rules.
"""
import json
from pathlib import Path

from eventtext.structured_v2 import evaluator as E
from eventtext.structured_v2 import parser as P
from eventtext.structured_v2 import report_labels as RL
from eventtext.structured_v2 import semantic_evaluator as SE

ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = ROOT / "README.md"
POLICY = ROOT / "README.md"
NOTES = ROOT / "README.md"

GOLD_PC = {"event_type": "position_change", "participants": {"actor": "HUL", "counterpart": "PER"},
           "context": {"lap": 1}, "actor": {"transitions": {"position": {"before": 16, "after": 15}}},
           "counterpart": {"transitions": {"position": {"before": 15, "after": 16}}}}


def _redundant_pred():
    pred = json.loads(json.dumps(GOLD_PC))
    pred["actor"]["observations"] = {"position": 15}          # == transitions.position.after
    return pred


# 1. entailed redundancy is never labelled a hallucination
def test_1_entailed_redundancy_not_hallucination():
    assert RL.slot_class_label("entailed_redundant") == "entailed redundant encoding"
    assert "hallucinat" not in RL.slot_class_label("entailed_redundant").lower()
    # the forbidden->preferred map redirects hallucination wording to entailed-redundant
    assert RL.FORBIDDEN_PHRASES["hallucinated observation"] == "entailed redundant encoding"


# 2. schema-invalid is not interpreted as automatically semantically wrong
def test_2_schema_invalid_can_be_semantically_complete():
    ev = SE.evaluate(GOLD_PC, P.parse("r", "e", "C1", "ok", json.dumps(_redundant_pred())))
    assert ev["L1a_schema_valid"] is False           # raw schema result preserved
    assert ev["L4a_semantic_complete_match"] == 1     # yet semantically complete
    assert "schema-contract failure" in RL.LEVEL_DESCRIPTIONS["L1a"] or \
           "does NOT by itself" in RL.LEVEL_DESCRIPTIONS["L1a"]


# 3. L4a and L4b are distinct concepts with distinct labels
def test_3_l4a_distinct_from_l4b():
    assert RL.LEVELS["L4a"] != RL.LEVELS["L4b"]
    assert RL.LEVELS["L4a"] == "semantic complete match"
    assert RL.LEVELS["L4b"] == "canonical exact match"
    ev = SE.evaluate(GOLD_PC, P.parse("r", "e", "C1", "ok", json.dumps(_redundant_pred())))
    assert ev["L4a_semantic_complete_match"] == 1 and ev["L4b_canonical_exact_match"] == 0


# 4. the semantic re-evaluation is labelled post-hoc / exploratory
def test_4_semantic_reeval_labelled_posthoc():
    assert "post-hoc" in RL.POSTHOC_LABEL.lower()
    assert "not a pre-registered" in RL.POSTHOC_LABEL.lower()
    for f in (POLICY, NOTES):
        assert "post-hoc" in f.read_text(encoding="utf-8").lower()


# 5. the Ollama runtime asymmetry is recorded
def test_5_runtime_asymmetry_recorded():
    note = RL.RUNTIME_ASYMMETRY_NOTE
    assert "0.32.3" in note and "0.32.5" in note
    assert "0.32.3" in POLICY.read_text(encoding="utf-8")


# 6. partial snapshots are labelled provisional
def test_6_partial_snapshot_provisional():
    assert "PROVISIONAL" in RL.provisional_note(300, 424)
    assert RL.provisional_note(424, 424) == ""       # complete run -> no provisional tag


# 7. sparse per-category samples are flagged
def test_7_sparse_category_warning():
    warn = RL.sparse_category_warning({"position_change": 240, "performance": 3, "incident": 4})
    assert "performance" in warn and "descriptive only" in warn
    assert RL.sparse_category_warning({"position_change": 240}) == ""


# 8. non-significance is not equivalence (stated in the caveats)
def test_8_non_significance_not_equivalence():
    joined = " ".join(RL.STATS_CAVEATS).lower()
    assert "not evidence of equivalence" in joined or "not equivalence" in joined
    assert "paired inferential unit" in joined       # the unit is stated


# 9. raw historical metric fields are preserved (with additive canonical alias)
def test_9_raw_historical_fields_preserved():
    ev = E.evaluate(GOLD_PC, P.parse("r", "e", "C1", "ok", json.dumps(GOLD_PC)))
    assert "L4_event_exact_match" in ev              # raw field still emitted
    assert ev["L4_event_exact_match"] == ev["L4b_canonical_exact_match"] == ev["canonical_exact_match"]
    assert RL.HISTORICAL_ALIASES["L4_event_exact_match"] == "L4b_canonical_exact_match"
    assert RL.display_label("L4_event_exact_match") == "canonical exact match (L4b)"


# 10. identical interpretation rules apply to every model (no per-model branching)
def test_10_uniform_rules_across_models():
    assert "uniform" in RL.UNIFORM_EVALUATION_NOTE.lower()
    src = (ROOT / "engine/eventtext/structured_v2/semantic_evaluator.py").read_text(encoding="utf-8")
    for tok in ("1.7b", "qwen", "if model", "model ==", "model_name"):
        assert tok not in src.lower()
    # same evaluator produces the same metric keys regardless of which model produced the output
    a = SE.evaluate(GOLD_PC, P.parse("r", "e", "C1", "ok", json.dumps(GOLD_PC)))
    b = SE.evaluate(GOLD_PC, P.parse("r", "e", "C1", "ok", json.dumps(_redundant_pred())))
    assert set(a) == set(b)


# glossary completeness: every required metric is defined
def test_glossary_defines_all_required_metrics():
    text = GLOSSARY.read_text(encoding="utf-8")
    for m in ("schema_valid", "role_exact", "semantic_slot_precision", "semantic_slot_recall",
              "semantic_slot_f1", "semantic_consistency", "semantic_complete_match",
              "canonical_exact_match", "entailed_redundant_slot_count", "unsupported_extra_slot_count",
              "contradictory_slot_count", "missing_required_slot_count"):
        assert m in text, m
