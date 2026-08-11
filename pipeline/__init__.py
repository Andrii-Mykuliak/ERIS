"""Orchestration for the ERIS reproduction.

    from pipeline import config, acquire, derive, env, preflight, generate, analyze, figures, tables, report
    cfg = config.load()

Everything a run produces goes to outputs/<run.name>/; data/ and engine/ are only ever read.
"""
from . import (acquire, analyze, assets, config, derive, env, figures, generate,  # noqa: F401
               paths, preflight, report, tables)

__all__ = ["acquire", "analyze", "assets", "config", "derive", "env", "figures",
           "generate", "paths", "preflight", "report", "tables"]
