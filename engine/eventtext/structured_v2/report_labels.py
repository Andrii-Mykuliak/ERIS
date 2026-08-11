"""Single source of truth for v2 metric labels and result-interpretation wording.

Every v2 report generator, console summary, and CSV display label should import from here so
the three evaluation concepts (schema validity / semantic recovery / canonical serialization)
are never conflated and are phrased consistently. Raw historical metric field names are NOT
renamed here (that would break reproducibility of on-disk artifacts); instead this module maps
them to their preferred display label and interpretation.

See docs/V2-METRIC-GLOSSARY.md and docs/V2-RESULT-INTERPRETATION-POLICY.md.
"""
from __future__ import annotations

# ---- canonical level labels ----
LEVELS = {
    "L1a": "schema validity",
    "L1b": "parseable typed structure",
    "L2": "event & participant-role accuracy",
    "L3": "entailment-aware semantic slot recovery",
    "L4a": "semantic complete match",
    "L4b": "canonical exact match",
}

LEVEL_DESCRIPTIONS = {
    "L1a": "output parses as JSON and satisfies the current JSON Schema, including every "
           "event-dependent structural constraint. A schema-invalid output is a schema-contract "
           "failure; it does NOT by itself mean the event meaning was not recovered.",
    "L1b": "output parses as JSON into a typed object (weaker than schema validity).",
    "L2": "event_type and participant roles (actor / counterpart) are correct.",
    "L3": "entailment-aware semantic slot recovery (precision/recall/F1); entailed redundant "
          "slots count as supported, not as false positives.",
    "L4a": "complete semantic recovery: all required event semantics present, nothing unsupported "
           "or contradictory added (deterministically entailed redundancy is allowed).",
    "L4b": "canonical exact match: the normalized output equals the preferred minimal gold "
           "serialization exactly. Failure here is not by itself a semantic failure.",
}

# ---- raw historical field -> (preferred display label, level key) ----
# The left-hand keys are preserved verbatim on disk for reproducibility; the right-hand values
# are what reports should DISPLAY.
FIELD_DISPLAY = {
    "schema_valid": ("schema validity (L1a)", "L1a"),
    "L1a_schema_valid": ("schema validity (L1a)", "L1a"),
    "L1b_parseable_typed": ("parseable typed structure (L1b)", "L1b"),
    "role_exact_match": ("event & role accuracy (L2)", "L2"),
    "L2_role_exact": ("event & role accuracy (L2)", "L2"),
    "semantic_slot_f1": ("semantic slot F1 (L3)", "L3"),
    "L3_semantic_slot_f1": ("semantic slot F1 (L3)", "L3"),
    "semantic_complete_match": ("semantic complete match (L4a)", "L4a"),
    "L4a_semantic_complete_match": ("semantic complete match (L4a)", "L4a"),
    # historical canonical-endpoint aliases -> canonical (L4b)
    "event_exact_match": ("canonical exact match (L4b)", "L4b"),
    "L4_event_exact_match": ("canonical exact match (L4b)", "L4b"),
    "canonical_exact_match": ("canonical exact match (L4b)", "L4b"),
    "L4b_canonical_exact_match": ("canonical exact match (L4b)", "L4b"),
}

# raw field name -> canonical alias (additive; the raw field is always preserved too)
HISTORICAL_ALIASES = {
    "event_exact_match": "canonical_exact_match",
    "L4_event_exact_match": "L4b_canonical_exact_match",
}


def display_label(field: str) -> str:
    return FIELD_DISPLAY.get(field, (field, ""))[0]


# ---- slot classification -> human wording (never 'hallucination' for entailed redundancy) ----
SLOT_CLASS_LABEL = {
    "direct": "directly supported",
    "entailed_redundant": "entailed redundant encoding",
    "contradictory": "contradictory",
    "wrong_value": "wrong value",
    "unsupported_extra": "unsupported extra",
    "wrong_placement": "malformed placement",
    "missing_required": "missing required",
}


def slot_class_label(cls: str) -> str:
    return SLOT_CLASS_LABEL.get(cls, cls)


# ---- forbidden -> preferred phrasing (used for prose audit and enforcement tests) ----
FORBIDDEN_PHRASES = {
    "hallucinated observation": "entailed redundant encoding",
    "hallucinated position": "entailed redundant encoding",
    "monotonic representation": "pronounced representation sensitivity",
    "monotonic scale": "pronounced representation sensitivity",
    "zero understanding": "no schema-valid canonical output (semantics may still be recovered)",
    "understands nothing": "produced no schema-valid canonical output",
    "capability floor": "observed rate (report with a confidence interval)",
    "model is the only variable": "model identity is the intended independent variable; a known "
                                  "Ollama runtime asymmetry also differs",
    "strict exact": "canonical exact match (L4b)",
    "full understanding": "complete semantic recovery (L4a)",
}

# ---- standing interpretation snippets ----
POSTHOC_LABEL = ("post-hoc exploratory semantic re-evaluation — introduced after inspecting "
                 "held-out failure patterns; NOT a pre-registered primary endpoint for the "
                 "current held-out run. Freeze it before any confirmatory replication.")

CANONICAL_ENDPOINT_NOTE = ("The canonical endpoint (L4b) and the original frozen evaluation "
                           "remain the pre-registered benchmark result.")

RUNTIME_ASYMMETRY_NOTE = ("Known runtime asymmetry: the 1.7B arm ran on Ollama 0.32.3 (VM); the "
                          "4B/8B arms on Ollama 0.32.5 (local). Data, prompt, schema, gold, "
                          "generation parameters, and evaluation logic were identical across arms "
                          "— model identity is the intended independent variable — but the Ollama "
                          "version difference is a known runtime asymmetry that may affect "
                          "constrained-generation behavior. No result is attributed to Ollama "
                          "unless separately tested.")

UNIFORM_EVALUATION_NOTE = ("The same evaluator is applied uniformly to every model; there are no "
                           "per-model evaluation rules.")

REPRESENTATION_WORDING = ("Pronounced representation sensitivity (not a strict monotonic scale). "
                          "Relational JSON (C3) currently performs best; grouped evidence (C2) and "
                          "compact DSL (C4) show intermediate behavior; fragmented records (C1) "
                          "induce more aggregation and redundant-encoding failures. Differences "
                          "are associated with — not proven to be caused by — explicit relational "
                          "labeling, before/after visibility, JSON familiarity, input/output field "
                          "alignment, and tokenization/DSL familiarity.")

C1_WORDING = ("C1 (fragmented records) often preserves the underlying event values but induces "
              "redundant state encoding: models may recover the correct position transition while "
              "also emitting the final position as an observation. This violates the preferred "
              "schema/canonical contract (L1a=0, L4b=0) but can remain semantically complete "
              "(L4a=1). It is not zero understanding.")

SMALL_MODEL_WORDING = ("The 1.7B model produced no schema-valid canonical outputs under the current "
                       "typed contract, but recovered complete event semantics in a non-zero "
                       "subset, concentrated in relational JSON. Its failures combine redundant "
                       "encoding with genuine structural and participant-binding defects.")

STATS_CAVEATS = [
    "Paired inferential unit = the canonical event (not the individual renderings), except where the "
    "analysis explicitly concerns event-condition pairs; representation comparisons stay paired by event.",
    "A non-significant test is not evidence of equivalence; report effect size, CI, paired "
    "denominator, and discordant counts.",
    "Rare event categories (small n) are descriptive only; performance (~n=3) cannot support a "
    "general per-category conclusion.",
    "A 0% rate is not a universal floor without an adequate sample size and a confidence interval.",
]


def provisional_note(n_done: int, n_total: int) -> str:
    if n_total and n_done < n_total:
        return (f"PROVISIONAL partial-run snapshot ({n_done}/{n_total} outputs). Not for final "
                "inferential conclusions.")
    return ""


def sparse_category_warning(counts_by_type: dict, threshold: int = 5) -> str:
    sparse = sorted(k for k, v in counts_by_type.items() if v < threshold)
    if not sparse:
        return ""
    detail = ", ".join(f"{k} (n={counts_by_type[k]})" for k in sparse)
    return (f"SPARSE-CATEGORY CAUTION: {detail} — descriptive only; too few events for a general "
            "per-category conclusion or a claimed universal floor.")


def is_forbidden(text: str) -> list:
    low = text.lower()
    return [p for p in FORBIDDEN_PHRASES if p in low]
