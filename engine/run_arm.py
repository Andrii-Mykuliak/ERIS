"""Independent v2 per-model DEVELOPMENT arm (arm-agnostic; config-parameterised).

    arm_v2.py plan <config>   verify the dev plan (22 events x 4 = 88 pairs, views==frozen
                              checksums, gold round-trips + schema-valid) and write a plan file.
                              NO LLM generation.
    arm_v2.py run  <config>   O_EXCL-locked v2 generation via the frozen Ollama client with an
                              excluded warm-up. Distinct lock path + output dir per model, so
                              arms run concurrently without a shared writer.

Uses the v2 modules (schema/prompt/gold_builder) + the shared v2 evidence loader. Resume-safe:
completed run_ids are skipped; only 'ok' non-empty rows are kept on resume.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import yaml

from eventtext.domain.models import dumps, stable_hash
from eventtext.llm import GenOptions, OllamaClient
from eventtext.serialization import TokenCounter
from eventtext.structured_v2 import gold_builder as G
from eventtext.structured_v2 import schema as S
from eventtext.structured_v2.prompt import InterpretationPromptV2

ROOT = Path(__file__).resolve().parents[3]
EXEC = Path(__file__).resolve().parent
CONDS = ["C1", "C2", "C3", "C4"]

_lk = importlib.util.spec_from_file_location(
    "locking", Path(__file__).with_name("locking.py"))
locking = importlib.util.module_from_spec(_lk); _lk.loader.exec_module(locking)
_ev = importlib.util.spec_from_file_location("v2evidence", EXEC / "load_events.py")
evidence = importlib.util.module_from_spec(_ev); _ev.loader.exec_module(evidence)


def _cfg(path):
    c = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    c["_path"] = path
    return c


def _sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _records(cfg):
    return evidence.load_conditions(cfg.get("split", "development"))


def cmd_plan(cfg):
    out = ROOT / cfg["output"]; out.mkdir(parents=True, exist_ok=True)
    recs = _records(cfg)
    errors = []
    gold_ok = 0
    from eventtext.structured_v2 import converter as C
    for rec in recs:
        obj = G.build_v2_from_record(rec)
        if not S.is_schema_valid(obj):
            errors.append(f"gold invalid {rec['event_id']}")
        elif C.atomic_fact_set(obj) != C.frozen_fact_set(rec["atomic_facts"]):
            errors.append(f"gold round-trip mismatch {rec['event_id']}")
        else:
            gold_ok += 1
    prompt = InterpretationPromptV2.from_file()
    plan = {"arm": cfg.get("arm"), "experiment_id": cfg["experiment_id"], "split": cfg.get("split", "development"),
            "model": cfg["llm"]["model"], "model_digest_expected": cfg["expected_model_digest"],
            "events": len(recs), "expected_pairs": len(recs) * 4, "conditions": CONDS,
            "gold_verified": gold_ok, "prompt_sha256": prompt.sha256, "schema_sha256": S.schema_sha256(),
            "num_predict": cfg["num_predict"], "output_mode": cfg["output_mode"],
            "temperature": cfg["llm"]["temperature"], "seed": cfg["llm"]["seed"],
            "num_ctx": cfg["llm"]["num_ctx"], "config_sha256": _sha_file(cfg["_path"]), "errors": errors}
    (out / "dev-plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    print("[plan]", json.dumps({k: plan[k] for k in ("arm", "events", "expected_pairs", "gold_verified", "errors")}))
    return 0 if not errors else 2


def _post(client, path, payload, timeout):
    req = urllib.request.Request(client.endpoint + path, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _ok_ids(gp):
    done = set()
    if gp.exists():
        for line in gp.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("status") == "ok" and (r.get("response") or "").strip():
                    done.add(r["run_id"])
    return done


def _consolidate_ok(gp):
    if not gp.exists():
        return
    keep = [l for l in gp.read_text(encoding="utf-8").splitlines()
            if l.strip() and json.loads(l).get("status") == "ok" and (json.loads(l).get("response") or "").strip()]
    gp.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")


def cmd_run(cfg, force_stale=False):
    out = ROOT / cfg["output"]; out.mkdir(parents=True, exist_ok=True)
    recs = _records(cfg)
    ep, model = cfg["llm"]["endpoint"], cfg["llm"]["model"]
    opts = GenOptions(temperature=cfg["llm"]["temperature"], seed=cfg["llm"]["seed"],
                      num_ctx=cfg["llm"]["num_ctx"], num_predict=cfg["num_predict"],
                      num_thread=cfg["llm"].get("num_thread", 2), keep_alive=cfg["llm"].get("keep_alive", -1))
    client = OllamaClient(ep, model, opts, timeout=cfg["llm"].get("timeout", 300))
    if client.model_digest() != cfg["expected_model_digest"]:
        print("[STOP] model digest mismatch"); return 2
    prompt = InterpretationPromptV2.from_file()
    if prompt.sha256 != cfg["expected_prompt_sha256"] or S.schema_sha256() != cfg["expected_schema_sha256"]:
        print("[STOP] prompt/schema sha mismatch"); return 2

    lock = out / cfg.get("lock_name", "run.lock")
    ok, reason = locking.acquire_lock(lock, force_stale=force_stale)
    if not ok:
        print(f"[STOP] {reason}"); return 2
    gp = out / "generations.jsonl"
    try:
        for _ in range(2):                                  # excluded warm-up (not recorded)
            try:
                _post(client, "/api/chat", {"model": model, "stream": False, "think": False, "keep_alive": -1,
                      "messages": [{"role": "user", "content": "warmup"}],
                      "options": {"temperature": 0, "seed": 42, "num_ctx": 2048, "num_predict": 4}},
                      cfg["llm"].get("timeout", 300))
            except Exception:  # noqa: BLE001
                pass
        _consolidate_ok(gp)
        done = _ok_ids(gp)
        counter = TokenCounter(ep, model)
        manifest = {"experiment_id": cfg["experiment_id"], "arm": cfg.get("arm"), "split": cfg.get("split"),
                    "events": len(recs), "conditions": CONDS, "planned_generations": len(recs) * 4,
                    "prompt_version": prompt.version, "prompt_sha256": prompt.sha256,
                    "schema_version": S.SCHEMA_VERSION, "schema_sha256": S.schema_sha256(),
                    "evaluator_version": "structured-evaluator-v2", "model": model,
                    "model_digest": client.model_digest(), "output_mode": cfg["output_mode"],
                    "num_predict": cfg["num_predict"],
                    "options": {**opts.as_options(), "num_predict": cfg["num_predict"]}}
        (out / "run-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

        gd = (out / "gold-interpretations-v2.jsonl").open("w", encoding="utf-8")
        ci = (out / "condition-inputs.jsonl").open("w", encoding="utf-8")
        gf = gp.open("a", encoding="utf-8")
        completed = failed = skipped = 0
        try:
            for i, rec in enumerate(recs):
                gd.write(dumps(G.gold_record(rec)) + "\n")
                order = CONDS[i % 4:] + CONDS[:i % 4]
                for cond in order:
                    text = rec[cond]
                    tok = counter.count(prompt.render(text)) if hasattr(counter, "count") else None
                    ci.write(dumps({"event_id": rec["event_id"], "condition_id": cond, "text": text,
                                    "token_count": tok}) + "\n")
                    run_id = stable_hash(cfg["experiment_id"], rec["event_id"], cond)
                    if run_id in done:
                        skipped += 1
                        continue
                    gen = _generate(client, cfg, prompt.render(text), run_id, S.schema())
                    gf.write(dumps({**gen, "event_id": rec["event_id"], "condition_id": cond,
                                    "category": rec["category"], "token_count": tok,
                                    "output_mode": cfg["output_mode"]}) + "\n")
                    for fh in (gd, ci, gf):
                        fh.flush()
                    completed += 1 if gen["status"] == "ok" else 0
                    failed += 0 if gen["status"] == "ok" else 1
        finally:
            for fh in (gd, ci, gf):
                fh.close()
        (out / "completed-lock.json").write_text(
            json.dumps({"pid": os.getpid(), "host": socket.gethostname()}), encoding="utf-8")
        print("[run]", json.dumps({"planned": len(recs) * 4, "completed": completed,
                                    "failed": failed, "skipped": skipped, "output": str(out)}))
        return 0
    finally:
        locking.release_lock(lock, os.getpid())


def _generate(client, cfg, full_prompt, run_id, schema):
    payload = {"model": client.model, "think": False, "stream": False,
               "keep_alive": client.options.keep_alive,
               "messages": [{"role": "user", "content": full_prompt}],
               "options": {**client.options.as_options(), "num_predict": cfg["num_predict"]}}
    if cfg["output_mode"] == "json_schema":
        payload["format"] = schema
    t0 = time.time()
    try:
        resp = client._post("/api/chat", payload)
        text = (resp.get("message", {}) or {}).get("content", "").strip()
        return {"run_id": run_id, "response": text, "status": "ok", "done_reason": resp.get("done_reason"),
                "prompt_eval_count": resp.get("prompt_eval_count"), "eval_count": resp.get("eval_count"),
                "total_duration_ns": resp.get("total_duration"), "wall_seconds": round(time.time() - t0, 3)}
    except (urllib.error.URLError, OSError, ValueError) as e:
        return {"run_id": run_id, "response": "", "status": f"error:{type(e).__name__}",
                "done_reason": None, "wall_seconds": round(time.time() - t0, 3)}


def main():
    if len(sys.argv) < 3:
        print("usage: arm_v2.py plan|run <config.yaml>"); return 2
    cmd, cfg = sys.argv[1], _cfg(sys.argv[2])
    if cmd == "plan":
        return cmd_plan(cfg)
    if cmd == "run":
        return cmd_run(cfg, force_stale="--force-stale" in sys.argv)
    print("unknown command", cmd); return 2


if __name__ == "__main__":
    raise SystemExit(main())
