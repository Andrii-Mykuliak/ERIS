"""Task 6: event-type breakdown. Descriptive only. Events are the independent unit WITHIN a
condition (position_change n=60, pit_service n=32, incident n=6, race_control n=5, performance n=3).
Sparse families (n<8) get counts + descriptive proportions only: no significance tests, zero cells
and wide-CI flags surfaced. Primary conclusions use the overall 106-event analysis, not this table.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

WS = SCORES = None            # set by the orchestration
MODELS = ["1.7B", "4B", "8B"]
CONDS = ["C1", "C2", "C3", "C4"]
SPARSE_MAX = 8
METRICS_BIN = ["policy_consistent_typed_valid", "role_exact", "semantic_complete_match", "canonical_exact_match"]


def _jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def main():
    per = _jl(SCORES)
    etypes = sorted({r["event_type"] for r in per})
    counts = {et: len({r["event_id"] for r in per if r["event_type"] == et}) for et in etypes}

    rows = []
    for m in MODELS:
        for c in CONDS:
            for et in etypes:
                cell = [r for r in per if r["model"] == m and r["condition"] == c and r["event_type"] == et]
                n = len(cell)
                sparse = counts[et] < SPARSE_MAX
                row = {"model": m, "condition": c, "event_type": et, "n_events": n,
                       "sparse": sparse}
                for mb in METRICS_BIN:
                    num = sum(1 for r in cell if r[mb])
                    row[f"{mb}_num"] = num
                    row[f"{mb}_prop"] = round(num / n, 6) if n else None
                    if n and num == 0:
                        row.setdefault("zero_cells", []).append(mb)
                row["semantic_f1_mean"] = round(sum(r["semantic_slot_f1"] for r in cell) / n, 6) if n else None
                rows.append(row)

    cols = ["model", "condition", "event_type", "n_events", "sparse"]
    for mb in METRICS_BIN:
        cols += [f"{mb}_num", f"{mb}_prop"]
    cols += ["semantic_f1_mean", "zero_cells"]
    with (WS / "c1-c4-event-type-results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(cols)
        for r in rows:
            w.writerow([r.get(k) if k != "zero_cells" else ";".join(r.get("zero_cells", [])) for k in cols])

    summary = {"event_type_independent_counts": counts,
               "sparse_families": {et: counts[et] for et in etypes if counts[et] < SPARSE_MAX},
               "dense_families": {et: counts[et] for et in etypes if counts[et] >= SPARSE_MAX},
               "policy": "Descriptive only. No significance testing per event type. For sparse "
                         "families (performance, race_control, incident) proportions are unstable "
                         "(wide CIs); do not claim event-type superiority. Primary conclusions use "
                         "the overall 106-event paired analysis.",
               "cells": rows}
    (WS / "c1-c4-event-type-results.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

    print("event-type independent counts:", counts)
    print("sparse (n<8):", {et: counts[et] for et in etypes if counts[et] < SPARSE_MAX})
    zero = sum(1 for r in rows if r.get("zero_cells"))
    print(f"cells with a zero metric: {zero}")


if __name__ == "__main__":
    main()
