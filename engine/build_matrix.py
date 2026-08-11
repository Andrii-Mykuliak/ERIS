"""Task 3: 3x4 result matrix (main + audit) with exact numerators + proportions. CSV + JSON."""
from __future__ import annotations

import csv
import json
from pathlib import Path

WS = SCORES = None            # set by the orchestration
CONDS = ["C1", "C2", "C3", "C4"]
MODELS = ["1.7B", "4B", "8B"]
N = 106


def _jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def cell(rows, key_bin=None, key_mean=None):
    n = len(rows)
    if key_bin is not None:
        num = sum(1 for r in rows if r[key_bin])
        return {"n": n, "num": num, "prop": round(num / n, 6) if n else 0.0, "disp": f"{num}/{n} ({num / n:.3f})"}
    tot = sum(r[key_mean] for r in rows)
    return {"n": n, "sum": round(tot, 6), "mean": round(tot / n, 6) if n else 0.0, "disp": f"{tot / n:.3f}"}


def main():
    per = _jl(SCORES)
    grid = {}
    for m in MODELS:
        for c in CONDS:
            grid[(m, c)] = [r for r in per if r["model"] == m and r["condition"] == c]

    matrix = {"design": {"models": MODELS, "conditions": CONDS, "n_per_cell": N,
                         "evaluator": "structured-semantic-evaluator-v2.2"}, "cells": {}}
    main_rows, audit_rows = [], []
    for m in MODELS:
        for c in CONDS:
            rs = grid[(m, c)]
            pv = cell(rs, key_bin="policy_consistent_typed_valid")
            ro = cell(rs, key_bin="role_exact")
            sf = cell(rs, key_mean="semantic_slot_f1")
            sc = cell(rs, key_bin="semantic_complete_match")
            ce = cell(rs, key_bin="canonical_exact_match")
            st = cell(rs, key_bin="strict_frozen_schema_valid")
            norms = sum(1 for r in rs if r["normalization_applied"])
            matrix["cells"][f"{m}|{c}"] = {"policy_valid": pv, "roles": ro, "semantic_f1": sf,
                                           "semantic_complete": sc, "canonical_exact": ce,
                                           "strict_frozen": st, "normalizations_applied": norms}
            main_rows.append([m, c, N, pv["num"], pv["prop"], ro["num"], ro["prop"],
                              sf["mean"], sc["num"], sc["prop"]])
            audit_rows.append([m, c, N, st["num"], st["prop"], norms, ce["num"], ce["prop"]])

    with (WS / "c1-c4-main-results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["model", "condition", "n", "policy_valid_num", "policy_valid_prop",
                    "roles_num", "roles_prop", "semantic_f1_mean", "semantic_complete_num",
                    "semantic_complete_prop"])
        w.writerows(main_rows)
    with (WS / "c1-c4-audit-results.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["model", "condition", "n", "strict_frozen_num", "strict_frozen_prop",
                    "normalizations_applied", "canonical_exact_num", "canonical_exact_prop"])
        w.writerows(audit_rows)
    (WS / "c1-c4-result-matrix.json").write_text(json.dumps(matrix, indent=2), encoding="utf-8")

    print(f"{'model':5} {'cond':4} | {'policy-valid':>14} {'roles':>14} {'sem-F1':>7} {'complete':>14} | {'strict':>14}")
    for m in MODELS:
        for c in CONDS:
            x = matrix["cells"][f"{m}|{c}"]
            print(f"{m:5} {c:4} | {x['policy_valid']['disp']:>14} {x['roles']['disp']:>14} "
                  f"{x['semantic_f1']['mean']:>7.3f} {x['semantic_complete']['disp']:>14} | {x['strict_frozen']['disp']:>14}")


if __name__ == "__main__":
    main()
