"""Local Ollama client (requirements section 4.8, 8).

Frozen primary configuration (section 8.1). Captures full inference telemetry
(LLM-003). Errors are retained as explicit outcomes, never repaired (LLM-005/006).
The client never exposes Ollama publicly (NFR-007) — it only talks to the
configured local endpoint.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Optional

from ..domain import GenerationResult
from ..domain.models import stable_hash


@dataclass
class GenOptions:
    temperature: float = 0.0
    seed: int = 42
    num_ctx: int = 2048
    num_predict: int = 60
    num_thread: int = 2
    think: bool = False
    keep_alive: int = -1

    def as_options(self) -> dict[str, Any]:
        return {"temperature": self.temperature, "seed": self.seed,
                "num_ctx": self.num_ctx, "num_predict": self.num_predict,
                "num_thread": self.num_thread}


class OllamaClient:
    def __init__(self, endpoint: str = "http://localhost:11434",
                 model: str = "qwen3:1.7b-q4_K_M", options: Optional[GenOptions] = None,
                 timeout: float = 60.0):
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.options = options or GenOptions()
        self.timeout = timeout
        self._digest: Optional[str] = None

    def _post(self, path: str, payload: dict) -> dict:
        data = json.dumps(payload).encode()
        req = urllib.request.Request(f"{self.endpoint}{path}", data=data,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())

    def model_digest(self) -> Optional[str]:
        if self._digest is None:
            try:
                tags = self._post_get("/api/tags")
                for m in tags.get("models", []):
                    if m.get("name") == self.model or m.get("model") == self.model:
                        self._digest = m.get("digest")
                        break
            except (urllib.error.URLError, OSError, ValueError):
                self._digest = None
        return self._digest

    def _post_get(self, path: str) -> dict:
        req = urllib.request.Request(f"{self.endpoint}{path}")
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.loads(r.read())

    def warmup(self, runs: int = 1) -> None:
        for _ in range(runs):
            try:
                self.generate("warmup", "warmup", "warmup")
            except Exception:  # noqa: BLE001 - warmup failures are non-fatal
                return

    def generate(self, event_id: str, representation_id: str, serialized_event: str,
                 system_prompt: str) -> GenerationResult:
        run_id = stable_hash(event_id, representation_id, self.model, str(self.options.seed))
        payload = {
            "model": self.model, "think": self.options.think, "stream": False,
            "keep_alive": self.options.keep_alive,
            "messages": [{"role": "system", "content": system_prompt},
                         {"role": "user", "content": serialized_event}],
            "options": self.options.as_options(),
        }
        t0 = time.time()
        try:
            resp = self._post("/api/chat", payload)
            wall = time.time() - t0
            text = (resp.get("message", {}) or {}).get("content", "").strip()
            return GenerationResult(
                run_id=run_id, event_id=event_id, representation_id=representation_id,
                response=text, status="ok",
                total_duration_ns=resp.get("total_duration"),
                load_duration_ns=resp.get("load_duration"),
                prompt_eval_count=resp.get("prompt_eval_count"),
                prompt_eval_duration_ns=resp.get("prompt_eval_duration"),
                eval_count=resp.get("eval_count"),
                eval_duration_ns=resp.get("eval_duration"),
                done_reason=resp.get("done_reason"),
                wall_seconds=round(wall, 3), model=self.model,
                model_digest=self.model_digest(), options=self.options.as_options(),
                raw=resp,
            )
        except (urllib.error.URLError, OSError, ValueError) as e:
            return GenerationResult(
                run_id=run_id, event_id=event_id, representation_id=representation_id,
                response="", status=f"error:{type(e).__name__}",
                wall_seconds=round(time.time() - t0, 3), model=self.model,
                options=self.options.as_options(), raw={"error": str(e)},
            )
