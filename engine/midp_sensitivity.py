"""SUPPLEMENTARY (secondary) robustness check: mid-p vs exact conditional McNemar for the reported
representation contrasts on semantic complete match. Does NOT alter the frozen primary analysis
(which uses the exact conditional test). Read-only over the finalized per-output file.

For each model arm, the six pairwise C1-C4 comparisons form one multiplicity family (as in the frozen
protocol); Holm is applied across those six for both the exact and the mid-p p-values. We then check
whether any significance decision (Holm-adjusted < 0.05) changes for the contrasts reported in Table VI
(C3 vs C1, C3 vs C4).
"""
from __future__ import annotations
import json
from itertools import combinations
from math import comb
from pathlib import Path
from scipy.stats import binomtest

ROOT = Path(__file__).resolve().parents[1]
PER = ROOT / "results/structure-benchmark-v2/csit-c1-c4-final-reporting/c1-c4-per-output-v2.2.jsonl"
MODELS = ["1.7B", "4B", "8B"]
CONDS = ["C1", "C2", "C3", "C4"]
METRIC = "semantic_complete_match"
REPORTED = {("C1", "C3"), ("C3", "C4")}  # unordered pairs shown in Table VI


def midp_two_sided(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    # exact two-sided lower tail mass P(X<=k), X~Binom(n,0.5); mid-p subtracts half the point mass at k
    cdf = sum(comb(n, i) for i in range(0, k + 1)) / (2 ** n)
    pk = comb(n, k) / (2 ** n)
    return min(1.0, 2.0 * (cdf - 0.5 * pk))


def holm(ps):
    m = len(ps)
    order = sorted(range(m), key=lambda i: ps[i])
    adj = [None] * m
    run = 0.0
    for rank, idx in enumerate(order):
        run = max(run, min(1.0, (m - rank) * ps[idx]))
        adj[idx] = run
    return adj


def main():
    per = [json.loads(l) for l in PER.read_text(encoding="utf-8").splitlines() if l.strip()]
    events = sorted({r["event_id"] for r in per})
    idx = {(r["model"], r["condition"], r["event_id"]): r for r in per}

    def vec(m, c):
        return [int(bool(idx[(m, c, e)][METRIC])) for e in events]

    out = {"metric": METRIC, "note": "Secondary robustness check; primary tables use the exact "
           "conditional McNemar test and are unchanged. Family = 6 pairwise C1-C4 comparisons per "
           "model arm; Holm across the six.", "models": {}, "decision_changes": []}
    alpha = 0.05
    for m in MODELS:
        pairs = list(combinations(CONDS, 2))
        exact, midp, disc = [], [], []
        for a, b in pairs:
            va, vb = vec(m, a), vec(m, b)
            bb = sum(1 for x, y in zip(va, vb) if x == 1 and y == 0)  # first-only (b)
            cc = sum(1 for x, y in zip(va, vb) if x == 0 and y == 1)  # second-only (c)
            n = bb + cc
            ep = float(binomtest(min(bb, cc), n, 0.5, alternative="two-sided").pvalue) if n else 1.0
            exact.append(ep); midp.append(midp_two_sided(bb, cc)); disc.append((bb, cc))
        eh, mh = holm(exact), holm(midp)
        rows = []
        for (a, b), (bb, cc), ep, mp, ehp, mhp in zip(pairs, disc, exact, midp, eh, mh):
            reported = frozenset((a, b)) in {frozenset(p) for p in REPORTED}
            edec, mdec = ehp < alpha, mhp < alpha
            rows.append({"pair": f"{a}_vs_{b}", "b": bb, "c": cc,
                         "exact_p": ep, "exact_holm": round(ehp, 6),
                         "midp_p": mp, "midp_holm": round(mhp, 6),
                         "exact_sig": edec, "midp_sig": mdec, "reported_in_TableVI": reported})
            if reported and edec != mdec:
                out["decision_changes"].append({"model": m, "pair": f"{a}_vs_{b}",
                                                "exact_sig": edec, "midp_sig": mdec})
        out["models"][m] = rows
    (ROOT / "paper/supplementary-mcnemar-midp-sensitivity.json").write_text(
        json.dumps(out, indent=2), encoding="utf-8")

    print("decision changes among reported contrasts:", len(out["decision_changes"]))
    for m in MODELS:
        for r in out["models"][m]:
            if r["reported_in_TableVI"]:
                print(f"  {m} {r['pair']}: b/c={r['b']}/{r['c']} exact_holm={r['exact_holm']:.2e} "
                      f"midp_holm={r['midp_holm']:.2e} sig(exact/midp)={r['exact_sig']}/{r['midp_sig']}")


if __name__ == "__main__":
    main()
