"""Load and validate reproduction/config.yaml."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from . import paths

MODES = ("reuse", "replicate")
ARMS = ("1.7B", "4B", "8B")
CORPUS_EVENTS = 1000


@dataclass
class Arm:
    name: str
    enabled: bool
    endpoint: str
    model: str
    published_digest: str | None
    expected_model_digest: str
    temperature: float
    seed: int
    num_ctx: int
    num_predict: int
    num_thread: int
    keep_alive: int
    timeout: int
    output_mode: str


@dataclass
class Config:
    path: Path
    raw: dict[str, Any]
    name: str
    mode: str
    max_events: int | None
    arms: dict[str, Arm]
    tests_enabled: bool
    known_failures: list[str]
    warnings: list[str] = field(default_factory=list)

    @property
    def run_dir(self) -> Path:
        return paths.run_dir(self.name)

    @property
    def enabled_arms(self) -> list[Arm]:
        return [a for a in self.arms.values() if a.enabled]

    @property
    def events(self) -> int:
        """How many corpus events a run covers — all of them unless capped for a smoke run."""
        return min(CORPUS_EVENTS, self.max_events) if self.max_events else CORPUS_EVENTS

    def planned_generations(self) -> list[tuple[Arm, int]]:
        """(arm, expected_output_count) for every run replicate mode will perform."""
        return [(arm, self.events * 4) for arm in self.enabled_arms]

    def summary(self) -> dict[str, Any]:
        return {"run": self.name, "mode": self.mode, "run_dir": paths.rel(self.run_dir),
                "corpus_events": self.events,
                "arms": {a.name: {"endpoint": a.endpoint, "model": a.model} for a in self.enabled_arms},
                "tests": self.tests_enabled,
                "planned_llm_calls": sum(n for _, n in self.planned_generations())
                                     if self.mode == "replicate" else 0}


def load(path: str | Path | None = None) -> Config:
    p = Path(path) if path else paths.ROOT / "config.yaml"
    raw = yaml.safe_load(p.read_text(encoding="utf-8"))
    run, llm = raw.get("run", {}), raw.get("llm", {})
    tests = raw.get("tests", {})
    defaults = llm.get("defaults", {})
    warnings: list[str] = []

    mode = run.get("mode", "reuse")
    if mode not in MODES:
        raise ValueError(f"run.mode must be one of {MODES}, got {mode!r}")

    arms: dict[str, Arm] = {}
    for name in ARMS:
        spec = (llm.get("arms") or {}).get(name) or {}
        merged = {**defaults, **spec}
        enabled = bool(merged.get("enabled", False))
        if enabled and not merged.get("model"):
            raise ValueError(f"llm.arms['{name}'].model is required when the arm is enabled")
        arms[name] = Arm(
            name=name, enabled=enabled, endpoint=str(merged.get("endpoint", "")).rstrip("/"),
            model=merged.get("model", ""), published_digest=merged.get("published_digest"),
            expected_model_digest=str(merged.get("expected_model_digest", "auto")),
            temperature=float(merged.get("temperature", 0.0)), seed=int(merged.get("seed", 42)),
            num_ctx=int(merged.get("num_ctx", 4096)), num_predict=int(merged.get("num_predict", 512)),
            num_thread=int(merged.get("num_thread", 2)), keep_alive=int(merged.get("keep_alive", -1)),
            timeout=int(merged.get("timeout", 300)), output_mode=merged.get("output_mode", "json_schema"))

    cfg = Config(
        path=p, raw=raw, name=str(run.get("name", "my-run")), mode=mode,
        max_events=run.get("max_events"), arms=arms,
        tests_enabled=bool(tests.get("enabled", True)),
        known_failures=list(tests.get("known_state_dependent_failures") or []),
        warnings=warnings)

    if cfg.mode == "replicate":
        if not cfg.enabled_arms:
            warnings.append("replicate mode with no enabled arms — nothing will be generated")
        if len(cfg.enabled_arms) < 3:
            warnings.append("all three arms are required for the paired model-arm statistics")
        for a in cfg.enabled_arms:
            if a.expected_model_digest == "strict" and not a.published_digest:
                raise ValueError(f"arm {a.name}: expected_model_digest 'strict' but no published_digest is known")
    if cfg.max_events is not None:
        warnings.append(f"smoke run: only the first {cfg.max_events} corpus events — coverage will "
                        "report incomplete, and the figures and tables will be built from that "
                        "fraction")
    return cfg
