"""Notebook display helpers and the run report."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
from IPython.display import Markdown, display

from . import paths


def df(rows: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def fmt(value: Any, spec: str = ".2e") -> str:
    """Format a statistic that may legitimately be missing — a degenerate Cochran Q on a tiny
    pool yields Q = p = None, which must not break the notebook."""
    return "n/a" if value is None else format(value, spec)


def md(text: str) -> None:
    display(Markdown(text))


def show(rows: list[dict[str, Any]], caption: str | None = None, max_rows: int = 60) -> None:
    if caption:
        md(f"**{caption}**")
    if not rows:
        md("_no rows_")
        return
    display(df(rows).head(max_rows))


def show_csv(path: Path, caption: str | None = None, max_rows: int = 60) -> None:
    p = Path(path)
    if not p.exists():
        md(f"_missing: `{p}`_")
        return
    if caption:
        md(f"**{caption}** — `{_rel(p)}`")
    display(pd.read_csv(p).head(max_rows))


def show_images(directory: Path, pattern: str = "*.png", caption: str | None = None,
                width: int = 460) -> None:
    from IPython.display import Image
    files = sorted(Path(directory).glob(pattern)) if Path(directory).exists() else []
    if caption:
        md(f"**{caption}** — `{_rel(Path(directory))}`")
    if not files:
        md("_no images_")
        return
    for f in files:
        md(f"`{f.name}`")
        display(Image(filename=str(f), width=width))


def show_text(path: Path, caption: str | None = None, head: int = 40) -> None:
    p = Path(path)
    if not p.exists():
        md(f"_missing: `{p}`_")
        return
    if caption:
        md(f"**{caption}** — `{_rel(p)}`")
    lines = p.read_text(encoding="utf-8").splitlines()
    body = "\n".join(lines[:head]) + ("\n..." if len(lines) > head else "")
    display(Markdown(f"```\n{body}\n```"))


def _rel(p: Path) -> str:
    return paths.rel(p)


def steps_table(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{"step": s["step"], "status": s["status"], "rc": s["returncode"],
             "error": (s["error"] or "").splitlines()[0][:110] if s["error"] else ""}
            for s in steps]


def matrix_view(matrix_path: Path, metric: str = "semantic_complete") -> list[dict[str, Any]]:
    cells = json.loads(Path(matrix_path).read_text(encoding="utf-8"))["cells"]
    rows = []
    for model in ("1.7B", "4B", "8B"):
        row: dict[str, Any] = {"model": model}
        for cond in ("C1", "C2", "C3", "C4"):
            c = cells[f"{model}|{cond}"][metric]
            row[cond] = c.get("disp", c.get("mean"))
        rows.append(row)
    return rows


def artifact_inventory(run_dir: Path) -> list[dict[str, Any]]:
    rows = []
    for p in sorted(Path(run_dir).rglob("*")):
        if p.is_file():
            rows.append({"file": str(p.relative_to(run_dir)).replace("\\", "/"),
                         "kb": round(p.stat().st_size / 1024, 1)})
    return rows


def write_run_report(run_dir: Path, sections: dict[str, Any]) -> Path:
    """A single markdown summary of everything a run produced."""
    run_dir = Path(run_dir)
    lines = [f"# ERIS reproduction run — `{run_dir.name}`", "",
             f"Generated {datetime.now(timezone.utc).isoformat(timespec='seconds')} · "
             f"{paths.PROJECT}", ""]
    for title, payload in sections.items():
        lines += [f"## {title}", ""]
        if isinstance(payload, str):
            lines += [payload, ""]
        elif isinstance(payload, list) and payload and isinstance(payload[0], dict):
            cols = list(payload[0].keys())
            lines += ["| " + " | ".join(cols) + " |",
                      "| " + " | ".join("---" for _ in cols) + " |"]
            for row in payload:
                lines.append("| " + " | ".join(str(row.get(c, "")).replace("|", "\\|")
                                               for c in cols) + " |")
            lines.append("")
        else:
            lines += ["```json", json.dumps(payload, indent=2, default=str), "```", ""]
    files = artifact_inventory(run_dir)
    lines += ["## Artifacts", "", f"{len(files)} files under `{_rel(run_dir)}`.", ""]
    p = run_dir / "RUN-REPORT.md"
    p.write_text("\n".join(lines), encoding="utf-8")
    return p
