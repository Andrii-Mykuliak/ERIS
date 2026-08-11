"""Analysis: run the study's own scripts against a run directory.

Two mechanisms, both of which leave the original code untouched:

* scripts whose work happens inside `main()` are imported and their module-level path
  constants (`WS`, `ARMS`, `SRC`, `FIG`, `N`, ...) are re-pointed at the run directory;
* scripts that execute at import time are copied, byte-identical, into the run directory
  at the same depth, so their own `Path(__file__).parents[n]` root resolves there.
"""
from __future__ import annotations

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
from contextlib import redirect_stdout
from collections import Counter
from pathlib import Path
from typing import Any, Callable

from . import paths
from .config import Config

MODELS = ["1.7B", "4B", "8B"]
CONDS = ["C1", "C2", "C3", "C4"]
# The mid-p script writes into a paper/ directory; the kit files its output here instead.
MIDP_SENSITIVITY = "supplementary/mcnemar-midp-sensitivity.json"


def _jl(p: Path) -> list[dict]:
    return [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines() if line.strip()]


def _load(path: Path, name: str):
    paths.ensure_src_on_path()
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _step(name: str, fn: Callable[[], Any], echo: bool = True) -> dict[str, Any]:
    buf = io.StringIO()
    status, rc, error = "ok", 0, None
    try:
        with redirect_stdout(buf):
            result = fn()
        rc = result if isinstance(result, int) else 0
        if rc != 0:
            status = "nonzero"
    except SystemExit as e:                        # scripts signal a failed gate this way
        status, rc, error = "gate_failed", 1, str(e)
    except Exception as e:                         # noqa: BLE001 - reported, never swallowed silently
        status, rc, error = "error", 1, f"{type(e).__name__}: {e}"
    log = paths.scrub(buf.getvalue())
    error = paths.scrub(error) if error else error
    if echo:
        print(f"[{name}] {status}")
        for line in log.strip().splitlines():
            print("   ", line)
        if error:
            print("    error:", error.strip().splitlines()[0] if error.strip() else error)
    return {"step": name, "status": status, "returncode": rc, "error": error, "log": log}


def _all_ok(steps: list[dict[str, Any]]) -> bool:
    return all(s["status"] in ("ok", "skipped") for s in steps)


def _pool_size(per_output: Path) -> int:
    return len({r["event_id"] for r in _jl(per_output)})


def _copy_in(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def run_shadow_script(script: Path, run_dir: Path, rel: str, inputs: dict[str, Path],
                      echo: bool = True, label: str | None = None,
                      dirs: tuple[str, ...] = (),
                      env: dict[str, str] | None = None) -> dict[str, Any]:
    """Copy `script` to run_dir/<rel> and run it there, so its own root resolves to run_dir.

    `inputs` maps run-relative destinations to source files; `dirs` are run-relative output
    directories the script expects to exist.
    """
    label = label or script.name
    target = run_dir / rel
    _copy_in(script, target)
    for dest_rel, src in inputs.items():
        dest = run_dir / dest_rel
        if src.resolve() != dest.resolve():
            _copy_in(src, dest)
    for d in dirs:
        (run_dir / d).mkdir(parents=True, exist_ok=True)
    envv = {**os.environ, "PYTHONPATH": str(paths.SRC), "PYTHONDONTWRITEBYTECODE": "1",
            "MPLBACKEND": "Agg", **(env or {})}
    proc = subprocess.run([sys.executable, str(target)], cwd=run_dir, env=envv,
                          capture_output=True, text=True)
    status = "ok" if proc.returncode == 0 else "nonzero"
    out, err = paths.scrub(proc.stdout or ""), paths.scrub(proc.stderr or "")
    if echo:
        print(f"[{label}] {status}")
        for line in out.strip().splitlines()[-12:]:
            print("   ", line)
        if proc.returncode != 0:
            for line in err.strip().splitlines()[-6:]:
                print("    !", line)
    return {"step": label, "status": status, "returncode": proc.returncode,
            "error": err.strip() or None, "log": out,
            "script_sha_matches_repo": target.read_bytes() == script.read_bytes()}


# ------------------------------------------------------------------------- the corpus analysis

def _score_corpus(S, gold_rows: list[dict], gen_dirs: dict[str, Path],
                  out_dir: Path) -> dict[str, Any]:
    """Score every generation against its typed gold with the engine's scorer.

    An event enters the analysis only when all twelve model-representation cells are present, so
    the paired statistics downstream always see a complete design.
    """
    gold = {g["event_id"]: g["interpretation"] for g in gold_rows}
    etype = {g["event_id"]: g["interpretation"]["event_type"] for g in gold_rows}
    rows, seen = [], set()
    stats = {"duplicates": 0, "unknown_events": 0, "status_not_ok": 0, "empty_response": 0,
             "missing_arms": []}
    for model, gp in sorted(gen_dirs.items()):
        gp = Path(gp)
        if not gp.exists():
            stats["missing_arms"].append(model)
            continue
        for r in _jl(gp):
            eid, cond = r["event_id"], r["condition_id"]
            if eid not in gold:
                stats["unknown_events"] += 1
                continue
            key = (model, cond, eid)
            if key in seen:
                stats["duplicates"] += 1
                continue
            seen.add(key)
            if r.get("status") != "ok":
                stats["status_not_ok"] += 1
            if not (r.get("response") or "").strip():
                stats["empty_response"] += 1
            rows.append(S._score(gold[eid], etype[eid], model, cond, eid, r["run_id"],
                                 r["status"], r.get("response", "")))
    cells = Counter(r["event_id"] for r in rows)
    complete = {e for e, c in cells.items() if c == len(MODELS) * len(CONDS)}
    dropped = sorted(set(cells) - complete)
    rows = [r for r in rows if r["event_id"] in complete]
    rows.sort(key=lambda r: (MODELS.index(r["model"]), CONDS.index(r["condition"]), r["event_id"]))

    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / "per-output-scores.jsonl").open("w", encoding="utf-8") as fh:
        for rec in rows:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    coverage = {"outputs": len(rows), "events": len(complete),
                "events_dropped_incomplete": len(dropped), "dropped_event_ids": dropped[:20],
                **stats}
    (out_dir / "coverage.json").write_text(json.dumps(coverage, indent=2), encoding="utf-8")
    print(f"scored {len(rows)} outputs over {len(complete)} fully covered events "
          f"(dropped {len(dropped)} incomplete, duplicates {stats['duplicates']}, "
          f"non-ok {stats['status_not_ok']})")
    return coverage


def analyse(cfg: Config, gen_dirs: dict[str, Path]) -> dict[str, Any]:
    """Score the corpus, then every statistic and figure the engine derives from it."""
    ws = cfg.run_dir / paths.REL_ANALYSIS
    ws.mkdir(parents=True, exist_ok=True)
    steps = []

    S = _load(paths.SCORE_OUTPUT, "score_output")
    gold_rows = _jl(paths.GOLD)
    steps.append(_step("score every output against its typed gold",
                       lambda: _score_corpus(S, gold_rows, gen_dirs, ws)))

    per = ws / "per-output-scores.jsonl"
    if not per.exists():
        return {"workspace": str(ws), "steps": steps, "n_events": 0, "ok": False,
                "reason": "scoring produced no per-output file"}
    n = _pool_size(per)

    BM = _load(paths.ENGINE / "build_matrix.py", "build_matrix")
    BM.WS, BM.SCORES, BM.N = ws, per, n
    steps.append(_step("result matrix", BM.main))

    BS = _load(paths.ENGINE / "build_statistics.py", "build_statistics")
    BS.WS, BS.SCORES = ws, per
    steps.append(_step("statistics (Cochran Q, exact McNemar + Holm, paired bootstrap)", BS.main))

    BE = _load(paths.ENGINE / "build_event_types.py", "build_event_types")
    BE.WS, BE.SCORES = ws, per
    steps.append(_step("event-type breakdown", BE.main))

    AF = _load(paths.ENGINE / "assess_findings.py", "assess_findings")
    AF.WS = ws
    steps.append(_step("findings evidence", AF.main))

    BF = _load(paths.ENGINE / "build_figures.py", "condition_figures")
    BF.WS, BF.FIG, BF.N = ws, ws / "figures", n
    steps.append(_step("condition figures", BF.main))

    steps.append(_midp_sensitivity(cfg, ws))
    return {"workspace": str(ws), "steps": steps, "n_events": n, "ok": _all_ok(steps)}


def _relocate(src: Path, dst: Path) -> None:
    """Move a script's output to the kit's own layout and drop the emptied directory."""
    if not src.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(src), str(dst))
    for d in (src.parent, src.parent.parent):
        if d.is_dir() and not any(d.iterdir()):
            d.rmdir()


def _midp_sensitivity(cfg: Config, ws: Path) -> dict[str, Any]:
    """Supplementary mid-p versus exact conditional McNemar check on the reported contrasts."""
    MP = _load(paths.ENGINE / "midp_sensitivity.py", "midp_sensitivity")
    MP.PER = ws / "per-output-scores.jsonl"
    MP.ROOT = cfg.run_dir
    (cfg.run_dir / "paper").mkdir(parents=True, exist_ok=True)
    step = _step("mcnemar mid-p sensitivity (supplementary)", MP.main)
    _relocate(cfg.run_dir / "paper/supplementary-mcnemar-midp-sensitivity.json",
              cfg.run_dir / MIDP_SENSITIVITY)
    return step
