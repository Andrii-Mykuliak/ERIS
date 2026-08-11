"""Where everything lives, named for what it is.

    ROOT/
      data/                 the corpus, the typed target, the prompt and schema, the
                            12,000 shipped generations, and the requests behind them
      engine/               the study's code, by stage: generate, score, stats, visuals
      pipeline/             this orchestration
      outputs/<run>/        what a run produces

A run directory is laid out the same way, so the engine's scripts can be pointed at it.
ASSETS.json records where each engine and data file came from, its original sha256, and the
diff of any path constant lifted so this layout could set it.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

PROJECT = "ERIS"
ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "engine"
DATA = ROOT / "data"
OUTPUTS = ROOT / "outputs"
SRC = ENGINE                      # `import eventtext` resolves to engine/eventtext

if not (ENGINE / "eventtext").is_dir():
    raise RuntimeError(f"the engine is missing from {ENGINE}; restore it with "
                       "python scripts/build_assets.py --source <study-repo>")

# the study's frozen contracts, as recorded in every run manifest
FROZEN_SHA = {"prompt": "f233cb0ddb8cd63bd9aa262e9aa90f610ca431e1b05c8bce78eb6f154c13e622",
              "schema": "d90c4765f8426cd495ad003877a3384be5fe9d21e908ee058979e0fe2d21fccd"}

# what the model is given
PROMPT = DATA / "prompt.txt"
SCHEMA = DATA / "schema.json"

# the corpus: one file, every canonical event with its four renderings
EVENTS = DATA / "events.jsonl"
CORPUS_INDEX = DATA / "corpus-index.jsonl"

# the typed target every output is scored against
GOLD = DATA / "typed-gold.jsonl"

# the engine: one flat directory
RUN_ARM = ENGINE / "run_arm.py"
SCORE_OUTPUT = ENGINE / "score_output.py"

# where a run writes, relative to its own directory
REL_ANALYSIS = "analysis"          # scores, result matrix, statistics, event types, findings
REL_PUB = "publication"            # the figures and tables this kit renders
REL_GEN = "model-outputs"          # generations, when this run produced them
REL_SUPP = "supplementary"

ARMS = ("1.7B", "4B", "8B")


def ensure_src_on_path() -> None:
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))


def shipped_generations(arm: str) -> Path:
    """The model outputs that ship with the repository, used by reuse mode (one file per arm)."""
    return DATA / f"model-outputs-{arm}.jsonl"


def run_dir(name: str) -> Path:
    return OUTPUTS / name


_TOP_LEVEL = ("data", "engine", "outputs", "pipeline", "analysis", "visuals",
              "publication", "supplementary", "model-outputs", "docs", "tests")
_SEPARATORS = re.compile(r"(?:" + "|".join(_TOP_LEVEL) + r")(?:\\{1,2}[\w.\-]+)+")


def rel(path) -> str:
    """Repository-relative, forward-slashed. Absolute paths never reach the reader."""
    p = Path(path)
    try:
        return p.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return p.as_posix()


def scrub(text: str) -> str:
    """Strip this checkout's location out of captured output.

    Scripts print whatever path object they were handed, so their logs would otherwise leak the
    absolute location of the clone. Longest form first, so no separator is left dangling; both
    native and escaped spellings are covered.
    """
    if not text:
        return text
    native, posix = str(ROOT), ROOT.as_posix()
    for base in (native.replace("\\", "\\\\"), native, posix):
        for form in (base + "\\\\", base + "\\", base + "/", base):
            text = text.replace(form, "")
    # what is left of a stripped path still carries Windows separators; normalise only inside
    # segments that start at a known top-level directory, so LaTeX like \midrule is untouched
    return _SEPARATORS.sub(lambda m: m.group(0).replace("\\\\", "/").replace("\\", "/"), text)
