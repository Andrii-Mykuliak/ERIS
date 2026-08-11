"""Task 8: at most two paper-facing figures (IEEE two-column). No C5. Exact underlying values to CSV;
PDF + SVG (publication) + PNG (preview). Figure 1: representation sensitivity (semantic complete match
by condition, one line per model arm). Figure 2: compact model x condition heatmap of policy-consistent
typed validity."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

WS = FIG = None               # set by the orchestration
MODELS = ["1.7B", "4B", "8B"]
CONDS = ["C1", "C2", "C3", "C4"]
N = 106
MARK = {"1.7B": "o", "4B": "s", "8B": "^"}


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    M = json.loads((WS / "c1-c4-result-matrix.json").read_text(encoding="utf-8"))["cells"]

    def prop(m, c, key):
        return M[f"{m}|{c}"][key]["prop"]

    def num(m, c, key):
        return M[f"{m}|{c}"][key]["num"]

    # ---- Figure 1 source CSV ----
    with (FIG / "figure1-representation-sensitivity-data.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["model", "condition", "semantic_complete_num", "n", "semantic_complete_prop"])
        for m in MODELS:
            for c in CONDS:
                w.writerow([m, c, num(m, c, "semantic_complete"), N, prop(m, c, "semantic_complete")])

    # ---- Figure 1: line plot ----
    fig, ax = plt.subplots(figsize=(3.5, 2.6))
    x = np.arange(len(CONDS))
    for m in MODELS:
        y = [prop(m, c, "semantic_complete") for c in CONDS]
        ax.plot(x, y, marker=MARK[m], linewidth=1.5, markersize=5, label=f"Qwen3 {m}")
    ax.set_xticks(x); ax.set_xticklabels(CONDS)
    ax.set_xlabel("Representation"); ax.set_ylabel("Semantic complete match")
    ax.set_ylim(-0.03, 1.0); ax.grid(True, alpha=0.3, linewidth=0.5)
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.tight_layout(pad=0.3)
    for ext in ("pdf", "svg", "png"):
        fig.savefig(FIG / f"figure1-representation-sensitivity.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)

    # ---- Figure 2 source CSV + heatmap of policy-consistent typed validity ----
    with (FIG / "figure2-policy-valid-heatmap-data.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh); w.writerow(["model", "condition", "policy_valid_num", "n", "policy_valid_prop"])
        for m in MODELS:
            for c in CONDS:
                w.writerow([m, c, num(m, c, "policy_valid"), N, prop(m, c, "policy_valid")])

    grid = np.array([[prop(m, c, "policy_valid") for c in CONDS] for m in MODELS])
    fig, ax = plt.subplots(figsize=(3.4, 2.3))
    im = ax.imshow(grid, cmap="viridis", vmin=0, vmax=1, aspect="auto")
    ax.set_xticks(range(len(CONDS))); ax.set_xticklabels(CONDS)
    ax.set_yticks(range(len(MODELS))); ax.set_yticklabels([f"Qwen3 {m}" for m in MODELS])
    for i in range(len(MODELS)):
        for j in range(len(CONDS)):
            v = grid[i, j]
            ax.text(j, i, f"{num(MODELS[i], CONDS[j], 'policy_valid')}/{N}",
                    ha="center", va="center", fontsize=7, color="white" if v < 0.6 else "black")
    ax.set_xlabel("Representation")
    cb = fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    cb.set_label("Policy-consistent typed validity", fontsize=7); cb.ax.tick_params(labelsize=7)
    fig.tight_layout(pad=0.3)
    for ext in ("pdf", "svg", "png"):
        fig.savefig(FIG / f"figure2-policy-valid-heatmap.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)

    print("figures written to", FIG)
    for p in sorted(FIG.iterdir()):
        print("  ", p.name)


if __name__ == "__main__":
    main()
