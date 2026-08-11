"""Publication figures, rendered from a run's own artifacts.

Three figures, each accompanied by the exact CSV it was drawn from:

  figure1_complete_match  complete typed reconstruction rate by representation and model arm
  figure2_contrast_forest the six within-arm pairwise contrasts on complete match, per arm
  figure3_family_recovery content recovery (slot F1) versus complete reconstruction, per family

Every plotted value is read from the artifacts the analysis produced — the result matrix, the
representation statistics, and the per-output file — never transcribed from a document. No
statistic is computed here: the renderers only lay out numbers the study's own scripts derived.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from . import paths  # noqa: E402

MODELS = ["1.7B", "4B", "8B"]
MODEL_LABEL = {"1.7B": "Qwen3-1.7B", "4B": "Qwen3-4B", "8B": "Qwen3-8B"}
CONDS = ["C1", "C2", "C3", "C4"]
COND_LABEL = {"C1": "Fragmented\nrecords", "C2": "Grouped\nsnapshots",
              "C3": "Relational\nJSON", "C4": "Compact\nDSL"}
# Okabe-Ito: colour-blind safe, and the hatches keep the arms apart in grayscale.
ARM_COLOR = {"1.7B": "#0072B2", "4B": "#E69F00", "8B": "#009E73"}
ARM_HATCH = {"1.7B": "", "4B": "///", "8B": "..."}
# (x, y, label) plotted as x minus y, so a positive value favours the first-named representation.
# build_stats reports b - a for its pair key "a_vs_b", so the sign depends on which side x is on.
CONTRASTS = [("C2", "C1", "Grouped - Fragmented"), ("C3", "C1", "Relational - Fragmented"),
             ("C4", "C1", "Compact - Fragmented"), ("C3", "C2", "Relational - Grouped"),
             ("C4", "C2", "Compact - Grouped"), ("C3", "C4", "Relational - Compact")]
FAMILIES = [("position_change", "Position change"), ("pit_service", "Pit service"),
            ("incident", "Incident"), ("race_control", "Race control"),
            ("performance", "Performance")]
F1_COLOR, CM_COLOR, LINK_COLOR = "#0072B2", "#E69F00", "#9a9a9a"

RC = {"font.family": "serif", "font.size": 9, "axes.linewidth": 0.6, "pdf.fonttype": 42,
      "svg.fonttype": "none", "figure.dpi": 300, "savefig.dpi": 300}


def _jl(p: Path) -> list[dict]:
    return [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines() if line.strip()]


def _save(fig, out_dir: Path, stem: str) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for ext in ("png", "pdf", "svg"):
        p = out_dir / f"{stem}.{ext}"
        fig.savefig(p, bbox_inches="tight")
        written.append(p.name)
    plt.close(fig)
    return written


def _write_csv(out_dir: Path, stem: str, header: list[str], rows: list[list[Any]]) -> str:
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / f"{stem}-data.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(header)
        w.writerows(rows)
    return f"{stem}-data.csv"


def figure1_complete_match(source_dir: Path, out_dir: Path) -> dict[str, Any]:
    """Grouped columns: complete typed reconstruction rate per representation, one bar per arm."""
    matrix = json.loads((Path(source_dir) / "c1-c4-result-matrix.json").read_text(encoding="utf-8"))
    cells = matrix["cells"]
    n = matrix["design"]["n_per_cell"]
    stem = "figure1_complete_match"

    rows = [[MODEL_LABEL[m], c, cells[f"{m}|{c}"]["semantic_complete"]["num"], n,
             round(cells[f"{m}|{c}"]["semantic_complete"]["prop"] * 100, 1)]
            for m in MODELS for c in CONDS]
    csv_name = _write_csv(out_dir, stem, ["model", "condition", "complete_num", "n", "complete_pct"], rows)

    with plt.rc_context(RC):
        fig, ax = plt.subplots(figsize=(5.4, 3.0))
        width = 0.26
        for i, m in enumerate(MODELS):
            xs = [j + (i - 1) * width for j in range(len(CONDS))]
            ys = [cells[f"{m}|{c}"]["semantic_complete"]["prop"] * 100 for c in CONDS]
            ax.bar(xs, ys, width, label=MODEL_LABEL[m], color=ARM_COLOR[m], hatch=ARM_HATCH[m],
                   edgecolor="black", linewidth=0.5)
            for x, y in zip(xs, ys):
                ax.annotate(f"{y:.1f}", (x, y), textcoords="offset points", xytext=(0, 2),
                            ha="center", fontsize=6.5)
        ax.set_xticks(range(len(CONDS)))
        ax.set_xticklabels([COND_LABEL[c] for c in CONDS])
        ax.set_ylim(0, 100)
        ax.set_ylabel("Complete typed reconstruction (%)")
        ax.set_xlabel("Evidence representation")
        ax.grid(axis="y", color="#e6e6e6", lw=0.7)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.16), fontsize=8)
        fig.tight_layout()
        written = _save(fig, out_dir, stem)
    return {"figure": stem, "n_per_cell": n, "files": written + [csv_name], "rows": rows}


def figure2_contrast_forest(source_dir: Path, out_dir: Path) -> dict[str, Any]:
    """Forest of the six within-arm pairwise contrasts on complete match, for the three arms.

    Differences, discordant pairs and CIs come from the representation statistics the study's
    `build_stats.py` produced, re-oriented per contrast to X-minus-Y so that a positive value
    favours the first-named representation.
    """
    stats = json.loads((Path(source_dir) / "c1-c4-representation-statistics.json")
                       .read_text(encoding="utf-8"))
    stem = "figure2_contrast_forest"
    by_arm = {m: {r["pair"]: r for r in
                  stats["models"][m]["pairwise_mcnemar"]["semantic_complete_match"]}
              for m in MODELS}

    rows, plotted = [], []
    for m in MODELS:
        for x, y, label in CONTRASTS:
            pair = f"{x}_vs_{y}" if f"{x}_vs_{y}" in by_arm[m] else f"{y}_vs_{x}"
            r = by_arm[m][pair]
            sign = 1 if pair == f"{y}_vs_{x}" else -1      # diff_pp is (second - first) of the pair key
            diff = sign * r["diff_pp"]
            ci = sorted(v * 100 * sign for v in r["effect_ci95"])
            x_only = r["discordant_b_gt_a"] if sign == 1 else r["discordant_a_gt_b"]
            y_only = r["discordant_a_gt_b"] if sign == 1 else r["discordant_b_gt_a"]
            rows.append([MODEL_LABEL[m], label, pair, round(diff, 1), round(ci[0], 1),
                         round(ci[1], 1), x_only, y_only, r["holm_p"]])
            plotted.append({"model": m, "label": label, "diff": diff, "lo": ci[0], "hi": ci[1],
                            "holm": r["holm_p"]})
    csv_name = _write_csv(out_dir, stem,
                          ["model", "contrast", "pair_in_statistics", "diff_pp", "ci95_lo_pp",
                           "ci95_hi_pp", "first_only", "second_only", "holm_p"], rows)

    with plt.rc_context(RC):
        fig, ax = plt.subplots(figsize=(5.6, 5.2))
        y = len(plotted) - 1
        ticks, labels = [], []
        for m in MODELS:
            for rec in [p for p in plotted if p["model"] == m]:
                ax.plot([rec["lo"], rec["hi"]], [y, y], color=ARM_COLOR[m], lw=1.6,
                        solid_capstyle="round", zorder=2)
                ax.plot([rec["diff"]], [y], marker="o", ms=4.5, color=ARM_COLOR[m],
                        markeredgecolor="black", markeredgewidth=0.4, zorder=3)
                sig = "*" if rec["holm"] < 0.05 else ""
                ax.annotate(f"{rec['diff']:+.1f}{sig}", (rec["hi"], y), textcoords="offset points",
                            xytext=(4, 0), va="center", fontsize=6.5, color="#333333")
                ticks.append(y)
                labels.append(rec["label"])
                y -= 1
            y -= 0.6
        ax.axvline(0, color="#666666", lw=0.7, zorder=1)
        ax.set_yticks(ticks)
        ax.set_yticklabels(labels, fontsize=7.5)
        ax.set_xlabel("Difference in complete typed reconstruction (percentage points)")
        ax.grid(axis="x", color="#ececec", lw=0.7)
        ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        handles = [plt.Line2D([], [], color=ARM_COLOR[m], marker="o", ms=4.5, lw=1.6,
                              label=MODEL_LABEL[m]) for m in MODELS]
        ax.legend(handles=handles, frameon=False, ncol=3, loc="upper center",
                  bbox_to_anchor=(0.5, 1.07), fontsize=8)
        fig.tight_layout()
        written = _save(fig, out_dir, stem)
    return {"figure": stem, "n_events": stats["n_events"], "files": written + [csv_name],
            "rows": rows, "note": "* marks a Holm-adjusted McNemar p < 0.05 within the arm's "
                                  "family of six contrasts; significance is not read off the CIs"}


def figure3_family_recovery(per_output: Path, out_dir: Path) -> dict[str, Any]:
    """Dumbbell: content recovery (slot F1) versus complete reconstruction, by event family.

    Descriptive diagnostic. Pooled over the twelve model-representation conditions, so each event
    contributes twelve outputs; the unit is the event-output, not the event.
    """
    stem = "figure3_family_recovery"
    f1: dict[str, list[float]] = defaultdict(list)
    cm: dict[str, list[float]] = defaultdict(list)
    events: dict[str, set] = defaultdict(set)
    for r in _jl(per_output):
        k = r["event_type"]
        f1[k].append(r["semantic_slot_f1"])
        cm[k].append(1.0 if r["semantic_complete_match"] else 0.0)
        events[k].add(r["event_id"])

    data, rows = [], []
    for key, label in FAMILIES:
        if key not in f1:
            continue
        o = len(f1[key])
        v_f1 = sum(f1[key]) / o * 100
        v_cm = sum(cm[key]) / o * 100
        data.append((f"{label}\n(n = {len(events[key])})", v_f1, v_cm))
        rows.append([label, len(events[key]), o, round(v_f1, 1), round(v_cm, 1)])
    csv_name = _write_csv(out_dir, stem,
                          ["event_family", "events", "outputs", "slot_f1_pct", "complete_pct"], rows)

    with plt.rc_context(RC):
        fig, ax = plt.subplots(figsize=(5.1, 3.15))
        ys = list(range(len(data)))[::-1]
        for yi, (_, v_f1, v_cm) in zip(ys, data):
            ax.plot([v_cm, v_f1], [yi, yi], color=LINK_COLOR, lw=2.2, zorder=1,
                    solid_capstyle="round")
        ax.scatter([d[2] for d in data], ys, s=70, marker="s", color=CM_COLOR, edgecolor="black",
                   linewidth=0.5, zorder=3, label="Complete typed reconstruction")
        ax.scatter([d[1] for d in data], ys, s=70, marker="o", color=F1_COLOR, edgecolor="black",
                   linewidth=0.5, zorder=3, label="Content recovery (slot F1)")
        for yi, (_, v_f1, v_cm) in zip(ys, data):
            off, ha = ((-7, "right") if v_f1 > 92 else (7, "left"))
            ax.annotate(f"{v_f1:.0f}", (v_f1, yi), textcoords="offset points", xytext=(off, 0),
                        va="center", ha=ha, fontsize=8, color=F1_COLOR)
            if v_cm < 12:                                  # near-zero: label above, clear of the axis
                ax.annotate(f"{v_cm:.0f}", (v_cm, yi), textcoords="offset points", xytext=(0, 9),
                            va="bottom", ha="center", fontsize=8, color=CM_COLOR)
            else:
                ax.annotate(f"{v_cm:.0f}", (v_cm, yi), textcoords="offset points", xytext=(-7, 0),
                            va="center", ha="right", fontsize=8, color=CM_COLOR)
        ax.set_yticks(ys)
        ax.set_yticklabels([d[0] for d in data], fontsize=8.5)
        ax.set_xlim(-3, 100)
        ax.set_xticks(range(0, 101, 20))
        ax.set_xlabel("Percentage (%)")
        ax.grid(axis="x", color="#e6e6e6", lw=0.8, zorder=0)
        ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_bounds(0, 100)
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.01), ncol=2, frameon=False,
                  fontsize=8, handletextpad=0.3, columnspacing=1.2)
        fig.tight_layout()
        written = _save(fig, out_dir, stem)
    return {"figure": stem, "outputs": sum(len(v) for v in f1.values()),
            "files": written + [csv_name], "rows": rows}


def build_all(run_dir: Path) -> dict[str, Any]:
    """All three figures from the run's artifacts, into <run>/publication/figures/."""
    source = Path(run_dir) / paths.REL_ANALYSIS
    out_dir = Path(run_dir) / paths.REL_PUB / "figures"
    per_output = source / "per-output-scores.jsonl"
    built, skipped = [], []
    if (source / "c1-c4-result-matrix.json").exists():
        built.append(figure1_complete_match(source, out_dir))
    else:
        skipped.append("figure1_complete_match: no result matrix")
    if (source / "c1-c4-representation-statistics.json").exists():
        built.append(figure2_contrast_forest(source, out_dir))
    else:
        skipped.append("figure2_contrast_forest: no representation statistics")
    if per_output.exists():
        built.append(figure3_family_recovery(per_output, out_dir))
    else:
        skipped.append("figure3_family_recovery: no per-output scores")
    return {"out_dir": str(out_dir), "built": built, "skipped": skipped}
