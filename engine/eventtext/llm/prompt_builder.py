"""Frozen prompt builder (requirements section 4.8, 8, Appendix B).

The system instruction is frozen, versioned, and identical for all four
representations (LLM-001, P2). No per-format legend is added (LLM-002).
"""
from __future__ import annotations

from pathlib import Path

PROMPT_VERSION = "generation-v1"

FROZEN_PROMPT_V1 = (
    "You generate one short factual English event description from structured input.\n"
    "Rules:\n"
    "- Write exactly one complete English sentence.\n"
    "- Use no more than 25 words.\n"
    "- Use only facts explicitly represented in the input.\n"
    "- Preserve participant roles, position direction, numerical values, causes, and event state exactly.\n"
    "- Do not add evaluations, intensity, motives, predictions, consequences, race significance, or background knowledge.\n"
    "- Do not infer that a fastest lap, penalty, pit stop, safety car, or result changes position unless the input states it.\n"
    "- Output only ordinary natural-language narration.\n"
    "- Never reproduce, quote, explain, or expose the input representation.\n"
    "- Never output JSON, field names, schema labels, event codes, key=value fragments, arrows, DSL operators, or metadata.\n"
    "- Return plain text only."
)


class PromptBuilder:
    def __init__(self, system_prompt: str = FROZEN_PROMPT_V1, version: str = PROMPT_VERSION):
        self.system_prompt = system_prompt
        self.version = version

    @classmethod
    def from_file(cls, path: str | Path, version: str = PROMPT_VERSION) -> "PromptBuilder":
        return cls(Path(path).read_text(encoding="utf-8").strip(), version)

    def messages(self, serialized_event: str) -> list[dict[str, str]]:
        return [
            {"role": "system", "content": self.system_prompt},
            {"role": "user", "content": serialized_event},
        ]
