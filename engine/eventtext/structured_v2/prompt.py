"""Frozen v2 interpretation prompt (event-interpretation-v2).

Identical template across all four conditions -- no condition/representation name, no
event-category hint, no worked example. The v2 typed schema is supplied identically across
conditions via the {schema} placeholder. The SHA-256 of the template (with placeholders) is
recorded with every run and frozen before evaluation.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import schema as S

PROMPT_VERSION = "event-interpretation-v2"
PROMPT_PATH = Path(__file__).resolve().parents[3] / "data/prompt.txt"


class InterpretationPromptV2:
    def __init__(self, template: str, version: str = PROMPT_VERSION):
        self.template = template
        self.version = version

    @classmethod
    def from_file(cls, path=None, version: str = PROMPT_VERSION) -> "InterpretationPromptV2":
        return cls(Path(path or PROMPT_PATH).read_text(encoding="utf-8").strip(), version)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.template.encode("utf-8")).hexdigest()

    def _schema_text(self) -> str:
        return json.dumps(S.schema(), separators=(",", ":"), sort_keys=True)

    def render(self, evidence_text: str) -> str:
        return self.template.replace("{schema}", self._schema_text()).replace("{evidence}", evidence_text)
