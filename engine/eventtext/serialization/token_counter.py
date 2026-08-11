"""Actual target-tokenizer counts via Ollama raw mode (SER-006, DSL-011).

Uses /api/generate with raw=True, num_predict=1 to get an exact, template-free
prompt_eval_count for any string. Results are cached. If Ollama is unreachable the
counter returns None (callers must not silently substitute a character estimate).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Optional


class TokenCounter:
    def __init__(self, endpoint: str = "http://localhost:11434",
                 model: str = "qwen3:1.7b-q4_K_M", timeout: float = 30.0):
        self.endpoint = endpoint.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._cache: dict[str, Optional[int]] = {}
        self.available: Optional[bool] = None

    def count(self, text: str) -> Optional[int]:
        if text in self._cache:
            return self._cache[text]
        payload = {
            "model": self.model, "prompt": text, "raw": True, "stream": False,
            "think": False, "keep_alive": -1,
            "options": {"num_predict": 1, "num_thread": 2},
        }
        try:
            data = json.dumps(payload).encode()
            req = urllib.request.Request(
                f"{self.endpoint}/api/generate", data=data,
                headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                resp = json.loads(r.read())
            n = resp.get("prompt_eval_count")
            self.available = True
        except (urllib.error.URLError, OSError, ValueError):
            self.available = False
            n = None
        self._cache[text] = n
        return n
