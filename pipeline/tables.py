"""Publication tables, built from a run's own artifacts.

  table1_race_provenance  the race sessions behind the corpus, with per-session event counts
  table2_family_composition  event-family composition of the corpus
  table3_interface_example   one real event under all four evidence representations
  table4_metric_definitions  what each of the six deterministic metrics checks
  table5_principal_results   the six metrics per model arm and representation

Counts and rates are read from the frozen corpus index, the frozen evidence dataset, and the
result matrix the analysis produced. Nothing is transcribed from a document. Every table is
written as CSV (and Markdown) next to the figures.
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from . import paths

MODELS = ["1.7B", "4B", "8B"]
MODEL_LABEL = {"1.7B": "Qwen3-1.7B", "4B": "Qwen3-4B", "8B": "Qwen3-8B"}
CONDS = ["C1", "C2", "C3", "C4"]
COND_LABEL = {"C1": "Fragmented records", "C2": "Grouped snapshots",
              "C3": "Relational JSON", "C4": "Compact DSL"}
FAMILY_LABEL = {"position_change": "Position change", "pit_service": "Pit service",
                "incident": "Incident", "race_control": "Race control",
                "performance": "Performance"}
FAMILY_ORDER = ["position_change", "pit_service", "incident", "race_control", "performance"]

# What each canonical family carries, from the typed schema's per-family conditionals
# (schemas/event-interpretation-v2.schema.json).
FAMILY_CONTENT = {
    "position_change": "two participants, before/after position",
    "pit_service": "actor, before/after tyre-compound change",
    "incident": "actor, result-status observation",
    "race_control": "race-wide control state, no participants",
    "performance": "actor, position and lap-time observations",
}

# What each evaluator decides, from src/eventtext/structured_v2/{evaluator,semantic_evaluator}.py.
METRIC_DEFINITIONS = [
    ("Strict schema", "strict_frozen",
     "the literal output satisfies the frozen JSON Schema (Draft 2020-12)"),
    ("Policy-valid", "policy_valid",
     "schema-valid after the one documented redundant-observation normalization"),
    ("Roles", "roles",
     "event family and the driver identity in each participant role are correct"),
    ("Slot F1", "semantic_f1",
     "typed leaf slots recovered (precision/recall F1; permitted redundancy credited)"),
    ("Complete match", "semantic_complete",
     "all required leaf slots present and consistent, none missing/unsupported/contradictory"),
    ("Canonical exact", "canonical_exact",
     "the parsed output's flattened leaf set equals the reference's exactly"),
]


def _jl(p: Path) -> list[dict]:
    return [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines() if line.strip()]


def _write(out_dir: Path, stem: str, header: list[str], rows: list[list[Any]],
           caption: str) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / f"{stem}.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    md = [f"**{caption}**", "", "| " + " | ".join(header) + " |",
          "| " + " | ".join("---" for _ in header) + " |"]
    md += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    (out_dir / f"{stem}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return {"table": stem, "caption": caption, "header": header, "rows": rows,
            "files": [f"{stem}.csv", f"{stem}.md"]}


def _index_rows(event_ids: set[str] | None = None) -> list[dict]:
    rows = _jl(paths.CORPUS_INDEX)
    return [r for r in rows if event_ids is None or r["event_id"] in event_ids]


def _pool_event_ids(run_dir: Path) -> set[str] | None:
    per = Path(run_dir) / paths.REL_ANALYSIS / "per-output-scores.jsonl"
    if not per.exists():
        return None
    return {r["event_id"] for r in _jl(per)}


def table1_race_provenance(out_dir: Path, event_ids: set[str] | None = None) -> dict[str, Any]:
    """One row per race session: season, race, OpenF1 session key, event count."""
    rows = _index_rows(event_ids)
    per = Counter((r["race"], int(r["session_key"])) for r in rows)
    table = []
    for (race, key), n in sorted(per.items(), key=lambda kv: (kv[0][0].split("_")[-1], kv[0][1])):
        name, season = race.rsplit("_", 1)
        table.append([season, name.replace("-", " "), key, n])
    seasons = Counter()
    races = Counter()
    for season, _name, _key, n in table:
        seasons[season] += n
        races[season] += 1
    caption = (f"Race sessions behind the corpus: {len(table)} sessions, {sum(seasons.values())} "
               "events, with the OpenF1 session key each event traces back to. Per-season totals: "
               + "; ".join(f"{s} — {seasons[s]} events over {races[s]} races" for s in sorted(seasons))
               + ".")
    out = _write(out_dir, "table1_race_provenance", ["Season", "Race", "Session key", "Events"],
                 table, caption)
    out["per_season"] = {s: {"events": seasons[s], "races": races[s]} for s in sorted(seasons)}
    return out


def table2_family_composition(out_dir: Path, event_ids: set[str] | None = None) -> dict[str, Any]:
    """Event-family composition, with the canonical content each family requires."""
    rows = _index_rows(event_ids)
    counts = Counter(r["category"] for r in rows)
    total = sum(counts.values())
    table = [[FAMILY_LABEL[f], FAMILY_CONTENT[f], counts[f],
              f"{counts[f] / total * 100:.1f}%"]
             for f in FAMILY_ORDER if counts.get(f)]
    caption = f"Event-family composition of the {total}-event corpus."
    out = _write(out_dir, "table2_family_composition",
                 ["Event family", "Canonical content", "Events (n)", "Share"], table, caption)
    out["total_events"] = total
    return out


def table3_interface_example(out_dir: Path, event_id: str | None = None) -> dict[str, Any]:
    """The four evidence representations of one real event, verbatim from the frozen dataset."""
    records = _jl(paths.EVENTS)
    chosen = None
    if event_id:
        chosen = next((r for r in records if r["event_id"] == event_id), None)
    if chosen is None:                                 # smallest two-participant example available
        candidates = [r for r in records if r["category"] == "position_change"]
        chosen = min(candidates, key=lambda r: len(r["C1"])) if candidates else records[0]
    table = [[COND_LABEL[c], chosen[c].replace("\n", " / ")] for c in CONDS]
    caption = (f"The same atomic facts under the four evidence representations "
               f"(event {chosen['event_id']}, {FAMILY_LABEL[chosen['category']].lower()}, "
               f"race {chosen.get('race', 'n/a')}). Text is verbatim from the frozen dataset; "
               "newlines are shown as ' / '.")
    out = _write(out_dir, "table3_interface_example",
                 ["Evidence representation", "Rendered evidence"], table, caption)
    out["event_id"] = chosen["event_id"]
    out["character_counts"] = {c: len(chosen[c]) for c in CONDS}
    return out


def table4_metric_definitions(out_dir: Path) -> dict[str, Any]:
    """The six deterministic metrics and what each one decides."""
    table = [[name, key, what] for name, key, what in METRIC_DEFINITIONS]
    caption = ("The six deterministic evaluation metrics. Two nestings hold by construction: "
               "strict schema compliance implies policy validity, and canonical exact match "
               "implies complete match.")
    return _write(out_dir, "table4_metric_definitions",
                  ["Metric", "Artifact key", "What it checks"], table, caption)


def table5_principal_results(source_dir: Path, out_dir: Path) -> dict[str, Any]:
    """The six metrics for every model arm and representation, from the result matrix."""
    matrix = json.loads((Path(source_dir) / "c1-c4-result-matrix.json").read_text(encoding="utf-8"))
    cells, n = matrix["cells"], matrix["design"]["n_per_cell"]
    table = []
    for m in MODELS:
        for c in CONDS:
            cell = cells[f"{m}|{c}"]
            table.append([MODEL_LABEL[m], COND_LABEL[c],
                          f"{cell['policy_valid']['prop'] * 100:.1f}",
                          f"{cell['roles']['prop'] * 100:.1f}",
                          f"{cell['semantic_f1']['mean']:.3f}",
                          f"{cell['semantic_complete']['prop'] * 100:.1f}",
                          f"{cell['strict_frozen']['prop'] * 100:.1f}",
                          f"{cell['canonical_exact']['prop'] * 100:.1f}"])
    caption = (f"Principal typed-event reconstruction results by model arm and evidence "
               f"representation on the {n}-event corpus. Percentages; slot F1 is the mean over "
               "events.")
    out = _write(out_dir, "table5_principal_results",
                 ["Model", "Representation", "Policy %", "Roles %", "Slot F1", "Complete %",
                  "Strict %", "Exact %"], table, caption)
    out["n_per_cell"] = n
    return out


def table6_family_recovery(run_dir: Path, out_dir: Path) -> dict[str, Any]:
    """Per-family content recovery and complete reconstruction — the numbers behind figure 3."""
    per = Path(run_dir) / paths.REL_ANALYSIS / "per-output-scores.jsonl"
    f1: dict[str, list[float]] = defaultdict(list)
    cm: dict[str, list[float]] = defaultdict(list)
    events: dict[str, set] = defaultdict(set)
    for r in _jl(per):
        k = r["event_type"]
        f1[k].append(r["semantic_slot_f1"])
        cm[k].append(1.0 if r["semantic_complete_match"] else 0.0)
        events[k].add(r["event_id"])
    table = []
    for fam in FAMILY_ORDER:
        if fam not in f1:
            continue
        o = len(f1[fam])
        table.append([FAMILY_LABEL[fam], len(events[fam]), o,
                      f"{sum(f1[fam]) / o * 100:.1f}", f"{sum(cm[fam]) / o * 100:.1f}"])
    caption = ("Content recovery versus complete typed reconstruction by event family, pooled over "
               "the twelve model-representation conditions (unit = event-output; each event "
               "contributes twelve outputs). Descriptive diagnostic, not an inferential comparison.")
    return _write(out_dir, "table6_family_recovery",
                  ["Event family", "Events", "Outputs", "Slot F1 %", "Complete %"], table, caption)


def build_all(run_dir: Path) -> dict[str, Any]:
    """Every table, into <run>/publication/tables/, scoped to the events this run actually covers."""
    run_dir = Path(run_dir)
    out_dir = run_dir / paths.REL_PUB / "tables"
    source = run_dir / paths.REL_ANALYSIS
    ids = _pool_event_ids(run_dir)
    built, skipped = [], []
    built.append(table1_race_provenance(out_dir, ids))
    built.append(table2_family_composition(out_dir, ids))
    built.append(table3_interface_example(out_dir))
    built.append(table4_metric_definitions(out_dir))
    if (source / "c1-c4-result-matrix.json").exists():
        built.append(table5_principal_results(source, out_dir))
    else:
        skipped.append("table5_principal_results: no result matrix")
    if (source / "per-output-scores.jsonl").exists():
        built.append(table6_family_recovery(run_dir, out_dir))
    else:
        skipped.append("table6_family_recovery: no per-output scores")
    return {"out_dir": str(out_dir), "built": built, "skipped": skipped}
