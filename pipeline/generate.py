"""Generation: materialize per-arm run configs and drive the original arm_v2 runner.

No generation logic is re-implemented here. `results/structure-benchmark-v2/_exec/arm_v2.py`
is imported unmodified and pointed at a run directory; only its record loader (for smoke
runs) and its `_generate` call (for progress reporting) are wrapped.
"""
from __future__ import annotations

import importlib.util
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

import yaml

from . import env, paths
from .config import Config

CONDS = ("C1", "C2", "C3", "C4")


def _load_module(path: Path, name: str):
    """Load an engine module and point the constants its layout no longer implies."""
    paths.ensure_src_on_path()
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.ROOT = paths.ROOT
    ev = getattr(mod, "evidence", None)
    if ev is not None:
        ev.EVENTS = paths.EVENTS
    return mod


def materialize_configs(cfg: Config, probes: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """One YAML per arm, in the shape the arm runner expects, pointed at the run directory."""
    cfg_dir = cfg.run_dir / "configs"
    cfg_dir.mkdir(parents=True, exist_ok=True)
    plans = []
    for arm, expected in cfg.planned_generations():
        digest = env.resolve_digest(arm, probes.get(arm.name, {}))
        out_dir = cfg.run_dir / paths.REL_GEN / arm.name
        doc = {
            "experiment_id": f"reproduction-{cfg.name}-{arm.name.replace('.', '_').lower()}",
            "arm": arm.name, "split": "corpus", "lock_name": "run.lock",
            "prompt": "prompts/event-interpretation-v2.txt",
            "schema": "schemas/event-interpretation-v2.schema.json",
            "output_mode": arm.output_mode, "num_predict": arm.num_predict,
            "expected_prompt_sha256": paths.FROZEN_SHA["prompt"],
            "expected_schema_sha256": paths.FROZEN_SHA["schema"],
            "expected_model_digest": digest,
            "llm": {"endpoint": arm.endpoint, "model": arm.model, "temperature": arm.temperature,
                    "seed": arm.seed, "num_ctx": arm.num_ctx, "num_thread": arm.num_thread,
                    "keep_alive": arm.keep_alive, "timeout": arm.timeout},
            "output": paths.rel(out_dir),
        }
        p = cfg_dir / f"{arm.name.replace('.', '_').lower()}.yaml"
        p.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True), encoding="utf-8")
        plans.append({"arm": arm.name, "config": p, "output_dir": out_dir,
                      "expected_outputs": expected, "digest_policy": arm.expected_model_digest,
                      "expected_model_digest": digest,
                      "digest_resolved": digest is not None})
    return plans


def _patch_records(mod, max_events: int | None):
    if max_events is None:
        return
    original = mod._records
    mod._records = lambda cfg: original(cfg)[:max_events]


def _patch_progress(mod, total: int, every: int, label: str):
    original = mod._generate
    state = {"n": 0, "errors": 0, "t0": time.time()}

    def wrapped(client, cfg, full_prompt, run_id, schema):
        result = original(client, cfg, full_prompt, run_id, schema)
        state["n"] += 1
        if result.get("status") != "ok":
            state["errors"] += 1
        if state["n"] % every == 0 or state["n"] == total:
            done = state["n"]
            rate = done / max(time.time() - state["t0"], 1e-9)
            eta = (total - done) / rate if rate else float("inf")
            print(f"    [{label}] {done}/{total} calls  {rate*60:.1f}/min  "
                  f"eta {eta/60:.1f} min  errors {state['errors']}", flush=True)
        return result

    mod._generate = wrapped
    return state


def plan(plan_row: dict[str, Any], max_events: int | None = None) -> dict[str, Any]:
    """Gold round-trip + schema validation for the arm's event set. No LLM calls."""
    mod = _load_module(paths.RUN_ARM, f"run_arm_plan_{plan_row['arm']}")
    _patch_records(mod, max_events)
    rc = mod.cmd_plan(mod._cfg(str(plan_row["config"])))
    doc = json.loads((plan_row["output_dir"] / "dev-plan.json").read_text(encoding="utf-8"))
    return {"arm": plan_row["arm"], "returncode": rc, "events": doc["events"], "expected_pairs": doc["expected_pairs"],
            "gold_verified": doc["gold_verified"], "errors": doc["errors"],
            "prompt_sha256": doc["prompt_sha256"], "schema_sha256": doc["schema_sha256"]}


def run(plan_row: dict[str, Any], max_events: int | None = None, progress_every: int = 25,
        force_stale: bool = False) -> dict[str, Any]:
    """Run one arm over the corpus. Resumable: run_ids already in generations.jsonl are skipped."""
    label = plan_row["arm"]
    mod = _load_module(paths.RUN_ARM, f"run_arm_run_{plan_row['arm']}")
    _patch_records(mod, max_events)
    state = _patch_progress(mod, plan_row["expected_outputs"], progress_every, label)
    t0 = time.time()
    print(f"  -> {label}: up to {plan_row['expected_outputs']} calls to {plan_row['config'].name}", flush=True)
    rc = mod.cmd_run(mod._cfg(str(plan_row["config"])), force_stale=force_stale)
    elapsed = time.time() - t0
    result = {"arm": plan_row["arm"], "returncode": rc,
              "calls_made": state["n"], "errors": state["errors"],
              "elapsed_seconds": round(elapsed, 1), "output_dir": paths.rel(plan_row["output_dir"])}
    if rc != 0:
        result["hint"] = ("digest mismatch -> check llm.arms[].model and expected_model_digest; "
                          "lock held -> pass force_stale=True after confirming no other run is active")
    return result


def coverage(generations: Path, expected_events: int) -> dict[str, Any]:
    """Row-level coverage of one generations file: per-condition counts, duplicates, errors."""
    gp = Path(generations)
    if not gp.exists():
        return {"file": paths.rel(gp), "exists": False}
    rows = [json.loads(line) for line in gp.read_text(encoding="utf-8").splitlines() if line.strip()]
    seen: Counter = Counter((r["condition_id"], r["event_id"]) for r in rows)
    per_cond = Counter(r["condition_id"] for r in rows)
    return {"file": paths.rel(gp), "exists": True, "rows": len(rows),
            "expected": expected_events * 4,
            "events": len({r["event_id"] for r in rows}),
            "per_condition": {c: per_cond.get(c, 0) for c in CONDS},
            "duplicates": sum(v - 1 for v in seen.values() if v > 1),
            "status_not_ok": sum(1 for r in rows if r.get("status") != "ok"),
            "empty_response": sum(1 for r in rows if not (r.get("response") or "").strip()),
            "complete": len(rows) == expected_events * 4
                        and all(per_cond.get(c, 0) == expected_events for c in CONDS)
                        and not any(v > 1 for v in seen.values())}


def write_report(cfg: Config, plans: list[dict[str, Any]], plan_results: list[dict[str, Any]],
                 run_results: list[dict[str, Any]], coverages: list[dict[str, Any]]) -> Path:
    doc = {"config": cfg.summary(),
           "plans": [{**p, "config": paths.rel(p["config"]), "output_dir": paths.rel(p["output_dir"])}
                     for p in plans],
           "plan_results": plan_results, "run_results": run_results, "coverage": coverages,
           "all_complete": bool(coverages) and all(c.get("complete") for c in coverages)}
    p = cfg.run_dir / "generation-report.json"
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return p


def resolve_generation_dirs(cfg: Config) -> dict[str, Path]:
    """Where the analysis reads generations from: this run (replicate) or the repository (reuse)."""
    return {arm: (cfg.run_dir / paths.REL_GEN / arm / "generations.jsonl"
                  if cfg.mode == "replicate" else paths.shipped_generations(arm))
            for arm in paths.ARMS}


def describe_cost(cfg: Config) -> list[dict[str, Any]]:
    """Planned call counts per arm — the honest size of a replicate run."""
    return [{"arm": arm.name, "model": arm.model, "endpoint": arm.endpoint,
             "events": expected // 4, "llm_calls": expected}
            for arm, expected in cfg.planned_generations()]
