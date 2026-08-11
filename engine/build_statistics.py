"""Task 4 (representation-level, per model across C1-C4) + Task 5 (model-arm, per condition across
1.7B/4B/8B). 106 held-out events are the paired independent units; the four representations of one
event are NOT independent. Exact McNemar + Holm, Cochran's Q, paired bootstrap CIs (seed 42, 10000).
Bootstrap distributions for the graded semantic-F1 comparisons are preserved.
"""
from __future__ import annotations

import json
from itertools import combinations
from pathlib import Path

import numpy as np
from scipy.stats import binomtest, chi2

WS = SCORES = None            # set by the orchestration
MODELS = ["1.7B", "4B", "8B"]
CONDS = ["C1", "C2", "C3", "C4"]
SEED, BOOT = 42, 10000
BINARY = ["policy_consistent_typed_valid", "role_exact", "semantic_complete_match", "canonical_exact_match"]
GRADED = "semantic_slot_f1"


def _jl(p):
    return [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def mcnemar(a, b):
    a = np.asarray(a, int); b = np.asarray(b, int)
    b01 = int(np.sum((a == 1) & (b == 0)))
    b10 = int(np.sum((a == 0) & (b == 1)))
    n = b01 + b10
    p = float(binomtest(min(b01, b10), n, 0.5, alternative="two-sided").pvalue) if n else 1.0
    return {"rate_a": round(float(a.mean()), 6), "rate_b": round(float(b.mean()), 6),
            "diff_pp": round((float(b.mean()) - float(a.mean())) * 100, 3),
            "discordant_a_gt_b": b01, "discordant_b_gt_a": b10, "discordant_total": n,
            "mcnemar_exact_p": p}


def holm(ps):
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adj = [None] * m; run = 0.0
    for rank, idx in enumerate(order):
        run = max(run, min(1.0, (m - rank) * ps[idx])); adj[idx] = run
    return adj


def boot_diff(a, b, keep=False):
    a = np.asarray(a, float); b = np.asarray(b, float); d = b - a
    rng = np.random.default_rng(SEED); n = len(d)
    idx = rng.integers(0, n, size=(BOOT, n))
    vals = d[idx].mean(axis=1)
    out = {"mean_a": round(float(a.mean()), 6), "mean_b": round(float(b.mean()), 6),
           "mean_diff": round(float(d.mean()), 6),
           "ci95": [round(float(np.percentile(vals, 2.5)), 6), round(float(np.percentile(vals, 97.5)), 6)],
           "ci90": [round(float(np.percentile(vals, 5)), 6), round(float(np.percentile(vals, 95)), 6)]}
    if keep:
        out["distribution"] = [round(float(v), 6) for v in vals]
    return out


def cochran_q(cols, labels):
    X = np.array(cols, int).T
    N, k = X.shape
    Gj = X.sum(axis=0); Li = X.sum(axis=1)
    denom = (k * Li.sum() - (Li ** 2).sum())
    if denom == 0:
        return {"Q": None, "df": k - 1, "p": None, "note": "degenerate (all rows equal)",
                "successes": {labels[i]: int(Gj[i]) for i in range(k)}}
    Q = (k - 1) * (k * (Gj ** 2).sum() - Gj.sum() ** 2) / denom
    return {"Q": round(float(Q), 4), "df": k - 1, "p": float(chi2.sf(Q, k - 1)),
            "successes": {labels[i]: int(Gj[i]) for i in range(k)}}


def main():
    per = _jl(SCORES)
    events = sorted({r["event_id"] for r in per})
    idx = {(r["model"], r["condition"], r["event_id"]): r for r in per}

    def vec(model, cond, metric, binary=True):
        return [int(bool(idx[(model, cond, e)][metric])) if binary else float(idx[(model, cond, e)][metric])
                for e in events]

    boot_store = {"seed": SEED, "n_boot": BOOT, "rng": "numpy default_rng(PCG64)",
                  "method": "paired percentile bootstrap over 106 events; resample events with "
                            "replacement; statistic = mean paired difference (b - a)",
                  "representation_semantic_f1": {}, "model_arm_semantic_f1": {}}

    # ---------- Task 4: representation-level (per model, C1-C4) ----------
    rep = {"design": "per model, C1-C4 compared on the same 106 paired events; the 4 representations "
                     "of one event are NOT independent", "n_events": len(events), "models": {}}
    for m in MODELS:
        block = {"cochran_q": {}, "pairwise_mcnemar": {}, "semantic_f1_pairwise": []}
        for metric in BINARY:
            block["cochran_q"][metric] = cochran_q([vec(m, c, metric) for c in CONDS], CONDS)
            res, ps = [], []
            for a, b in combinations(CONDS, 2):
                r = mcnemar(vec(m, a, metric), vec(m, b, metric))
                r["pair"] = f"{a}_vs_{b}"
                r["effect_ci95"] = boot_diff(vec(m, a, metric), vec(m, b, metric))["ci95"]
                res.append(r); ps.append(r["mcnemar_exact_p"])
            for r, h in zip(res, holm(ps)):
                r["holm_p"] = round(h, 6)
            block["pairwise_mcnemar"][metric] = res
        for a, b in combinations(CONDS, 2):
            bd = boot_diff(vec(m, a, GRADED, False), vec(m, b, GRADED, False), keep=True)
            boot_store["representation_semantic_f1"][f"{m}|{a}_vs_{b}"] = bd.pop("distribution")
            bd["pair"] = f"{a}_vs_{b}"
            block["semantic_f1_pairwise"].append(bd)
        rep["models"][m] = block

    # ---------- Task 5: model-arm (per condition, 1.7B/4B/8B) ----------
    arm = {"design": "per condition, model arms compared on the same 106 paired events",
           "runtime_asymmetry": "1.7B ran on a different host/runtime (Oracle ARM VM, Ollama 0.32.3) "
                                "than 4B/8B (local x86, Ollama 0.32.5). These are model-ARM comparisons; "
                                "latency/throughput are NOT compared and model size is NOT claimed to be "
                                "perfectly isolated from the runtime difference.",
           "n_events": len(events), "conditions": {}}
    for c in CONDS:
        block = {"cochran_q": {}, "pairwise_mcnemar": {}, "semantic_f1_pairwise": []}
        for metric in BINARY:
            block["cochran_q"][metric] = cochran_q([vec(m, c, metric) for m in MODELS], MODELS)
            res, ps = [], []
            for a, b in combinations(MODELS, 2):
                r = mcnemar(vec(a, c, metric), vec(b, c, metric))
                r["pair"] = f"{a}_vs_{b}"
                r["effect_ci95"] = boot_diff(vec(a, c, metric), vec(b, c, metric))["ci95"]
                res.append(r); ps.append(r["mcnemar_exact_p"])
            for r, h in zip(res, holm(ps)):
                r["holm_p"] = round(h, 6)
            block["pairwise_mcnemar"][metric] = res
        for a, b in combinations(MODELS, 2):
            bd = boot_diff(vec(a, c, GRADED, False), vec(b, c, GRADED, False), keep=True)
            boot_store["model_arm_semantic_f1"][f"{c}|{a}_vs_{b}"] = bd.pop("distribution")
            bd["pair"] = f"{a}_vs_{b}"
            block["semantic_f1_pairwise"].append(bd)
        arm["conditions"][c] = block

    (WS / "c1-c4-representation-statistics.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    (WS / "c1-c4-model-arm-statistics.json").write_text(json.dumps(arm, indent=2), encoding="utf-8")
    (WS / "c1-c4-bootstrap-results.json").write_text(json.dumps(boot_store), encoding="utf-8")

    print("Task 4/5 stats written.")
    for m in MODELS:
        q = rep["models"][m]["cochran_q"]["semantic_complete_match"]
        print(f"  [{m}] Cochran Q semantic_complete across C1-C4: Q={q['Q']} p={q['p']:.2e} succ={q['successes']}")
    for c in CONDS:
        q = arm["conditions"][c]["cochran_q"]["semantic_complete_match"]
        print(f"  [{c}] Cochran Q semantic_complete across arms: Q={q['Q']} p={q['p']:.2e} succ={q['successes']}")


if __name__ == "__main__":
    main()
