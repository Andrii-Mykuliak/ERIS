"""Task 7: extract the exact evidence for each candidate finding from the built artifacts."""
from __future__ import annotations

import json
from pathlib import Path

WS = None                     # set by the orchestration
MODELS = ["1.7B", "4B", "8B"]
CONDS = ["C1", "C2", "C3", "C4"]


def load(n):
    return json.loads((WS / n).read_text(encoding="utf-8"))


def main():
    M = load("c1-c4-result-matrix.json")["cells"]
    REP = load("c1-c4-representation-statistics.json")["models"]
    ARM = load("c1-c4-model-arm-statistics.json")["conditions"]

    def cell(m, c):
        return M[f"{m}|{c}"]

    def pw(stats_block, metric, pair):
        for r in stats_block["pairwise_mcnemar"][metric]:
            if r["pair"] == pair:
                return r
        return None

    out = {}

    # F1: representation-sensitive -> Cochran Q per model across C1-C4, all binary metrics
    out["F1_representation_sensitive"] = {
        m: {metric: {"Q": REP[m]["cochran_q"][metric]["Q"], "p": REP[m]["cochran_q"][metric]["p"],
                     "succ": REP[m]["cochran_q"][metric]["successes"]}
            for metric in ("policy_consistent_typed_valid", "role_exact", "semantic_complete_match")}
        for m in MODELS}

    # F2: C2/C3 strongest balance -> per model, complete/roles for each condition
    out["F2_c2c3_balance"] = {m: {c: {"policy": cell(m, c)["policy_valid"]["disp"],
                                      "roles": cell(m, c)["roles"]["disp"],
                                      "complete": cell(m, c)["semantic_complete"]["disp"]}
                                  for c in CONDS} for m in MODELS}

    # F3: C1 hardest for roles + complete -> C1 vs C2/C3 McNemar (roles, complete) per model
    out["F3_c1_hard"] = {m: {"roles_C1_vs_C2": pw(REP[m], "role_exact", "C1_vs_C2"),
                             "roles_C1_vs_C3": pw(REP[m], "role_exact", "C1_vs_C3"),
                             "complete_C1_vs_C2": pw(REP[m], "semantic_complete_match", "C1_vs_C2"),
                             "complete_C1_vs_C3": pw(REP[m], "semantic_complete_match", "C1_vs_C3")}
                         for m in MODELS}

    # F4: C4 compactness not superior -> C4 complete vs C2/C3 complete per model
    out["F4_c4_not_superior"] = {m: {"C4_complete": cell(m, "C4")["semantic_complete"]["disp"],
                                     "C2_complete": cell(m, "C2")["semantic_complete"]["disp"],
                                     "C3_complete": cell(m, "C3")["semantic_complete"]["disp"],
                                     "complete_C4_vs_C2": pw(REP[m], "semantic_complete_match", "C2_vs_C4"),
                                     "complete_C4_vs_C3": pw(REP[m], "semantic_complete_match", "C3_vs_C4"),
                                     "C4_roles": cell(m, "C4")["roles"]["disp"]}
                                 for m in MODELS}

    # F5: larger arms improve but do not eliminate sensitivity
    out["F5_arms_improve_not_eliminate"] = {
        "arm_improvement_per_condition": {
            c: {"complete_1.7B_vs_8B": pw(ARM[c], "semantic_complete_match", "1.7B_vs_8B"),
                "complete_4B_vs_8B": pw(ARM[c], "semantic_complete_match", "4B_vs_8B")}
            for c in CONDS},
        "sensitivity_persists_in_8B": {metric: REP["8B"]["cochran_q"][metric]
                                       for metric in ("role_exact", "semantic_complete_match")},
        "8B_C1_still_low": {"roles": cell("8B", "C1")["roles"]["disp"],
                            "complete": cell("8B", "C1")["semantic_complete"]["disp"]}}

    # F6: policy-valid and semantic-complete are distinct -> cells where they diverge
    div = []
    for m in MODELS:
        for c in CONDS:
            pv = cell(m, c)["policy_valid"]
            sc = cell(m, c)["semantic_complete"]
            if pv["num"] != sc["num"]:
                div.append({"model": m, "condition": c, "policy_valid": pv["disp"],
                            "semantic_complete": sc["disp"], "gap_events": pv["num"] - sc["num"]})
    out["F6_policy_vs_complete_distinct"] = {"divergent_cells": div,
        "note": "policy-consistent typed validity checks typed-contract conformance; semantic "
                "complete additionally requires all required content present and consistent."}

    (WS / "c1-c4-findings-evidence.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    print("F1 Cochran Q (semantic_complete) per model:",
          {m: (out["F1_representation_sensitive"][m]["semantic_complete_match"]["Q"],
               f"p={out['F1_representation_sensitive'][m]['semantic_complete_match']['p']:.1e}") for m in MODELS})
    print("\nF3 C1 vs C2 roles (per model): discordant + Holm p")
    for m in MODELS:
        r = out["F3_c1_hard"][m]["roles_C1_vs_C2"]
        print(f"  {m}: C1={r['rate_a']:.3f} C2={r['rate_b']:.3f} disc(a>b/b>a)={r['discordant_a_gt_b']}/{r['discordant_b_gt_a']} holm_p={r['holm_p']:.2e}")
    print("\nF4 C4 vs C3 complete (per model):")
    for m in MODELS:
        r = out["F4_c4_not_superior"][m]["complete_C4_vs_C3"]
        print(f"  {m}: C3={r['rate_b']:.3f} C4={r['rate_a']:.3f} disc={r['discordant_a_gt_b']}/{r['discordant_b_gt_a']} holm_p={r['holm_p']:.2e}")
    print("\nF6 divergent policy-vs-complete cells:", len(div))
    for d in div:
        print(f"  {d['model']} {d['condition']}: policy {d['policy_valid']} vs complete {d['semantic_complete']} (gap {d['gap_events']})")


if __name__ == "__main__":
    main()
