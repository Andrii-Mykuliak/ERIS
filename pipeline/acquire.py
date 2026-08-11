"""Stage 1: the raw timing feeds, and rebuilding the corpus from them.

The corpus ships as canonical events with their four renderings, because the feeds behind it are
~190 MB. What ships instead is the exact set of requests that produced them — `data/openf1-requests.json`,
one entry per (session, endpoint), 30 sessions x 12 endpoints — so the acquisition is auditable
without the payloads, and replayable with them.

    download()            replay those requests into data/sessions/<race>/
    rebuild_and_verify()  feeds -> canonical events -> evidence -> the four renderings,
                          compared against the checksums the shipped corpus carries

A rebuilt rendering that differs from the shipped one is a real failure: the renderers are
deterministic, so identical feeds must produce identical text.
"""
from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from collections import defaultdict
from pathlib import Path
from typing import Any

from . import paths

BASE = "https://api.openf1.org/v1"
SESSIONS_DIR = paths.DATA / "sessions"
MANIFEST = paths.DATA / "openf1-requests.json"

# The feeds the study snapshots per session. Per-sample streams (car_data, location) are not
# fetched: the event detector does not read them, and they are enormous.
ENDPOINTS = ["session", "drivers", "laps", "pit", "stints", "intervals", "position",
             "race_control", "team_radio", "weather", "session_result", "overtakes"]
CONDS = ("C1", "C2", "C3", "C4")


def _jl(p: Path) -> list[dict]:
    return [json.loads(line) for line in Path(p).read_text(encoding="utf-8").splitlines()
            if line.strip()]


def sessions() -> list[dict[str, Any]]:
    """The race sessions behind the corpus, from the corpus index."""
    per: dict[tuple[str, int], int] = defaultdict(int)
    for row in _jl(paths.CORPUS_INDEX):
        per[(row["race"], int(row["session_key"]))] += 1
    out = []
    for (race, key), n in sorted(per.items(), key=lambda kv: kv[0][1]):
        name, year = race.rsplit("_", 1)
        out.append({"race": race, "year": int(year), "circuit": name, "session_key": key,
                    "events": n, "dir": race})
    return out


def build_request_manifest() -> dict[str, Any]:
    """Write the exact request set that produced the corpus."""
    entries = []
    for s in sessions():
        for ep in ENDPOINTS:
            entries.append({"session_key": s["session_key"], "race": s["race"], "endpoint": ep,
                            "url": f"{BASE}/{ep}?session_key={s['session_key']}",
                            "saves_to": f"data/sessions/{s['dir']}/{ep}.json"})
    doc = {"api": BASE, "sessions": len(sessions()), "endpoints": ENDPOINTS,
           "request_count": len(entries),
           "note": "GET each url, save the JSON body to saves_to. Requests are paced; OpenF1 "
                   "answers 429 when hit too fast. car_data and location are deliberately absent.",
           "requests": entries}
    MANIFEST.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return doc


def _get(url: str, timeout: float = 120.0, attempts: int = 6) -> Any:
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < attempts - 1:
                time.sleep(3 * (attempt + 1))
                continue
            raise


def download(only: list[int] | None = None, pace: float = 1.5,
             echo: bool = True) -> dict[str, Any]:
    """Replay the committed requests. Resumable: a feed already on disk is not refetched."""
    doc = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() \
        else build_request_manifest()
    reqs = [r for r in doc["requests"] if only is None or r["session_key"] in only]
    fetched = skipped = failed = 0
    problems = []
    for i, req in enumerate(reqs, 1):
        dst = paths.ROOT / req["saves_to"]
        if dst.is_file():
            skipped += 1
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        try:
            time.sleep(pace)
            body = _get(req["url"])
            dst.write_text(json.dumps(body, indent=2), encoding="utf-8")
            fetched += 1
        except Exception as e:                       # noqa: BLE001 - reported, not swallowed
            failed += 1
            problems.append({"url": req["url"], "error": f"{type(e).__name__}: {e}"})
        if echo and i % 24 == 0:
            print(f"    {i}/{len(reqs)} requests  fetched {fetched}  present {skipped}  "
                  f"failed {failed}", flush=True)
    return {"requests": len(reqs), "fetched": fetched, "already_present": skipped,
            "failed": failed, "problems": problems[:5], "ok": failed == 0}


def available_sessions() -> list[dict[str, Any]]:
    """Sessions whose feeds are on disk and complete enough to rebuild from."""
    out = []
    for s in sessions():
        d = SESSIONS_DIR / s["dir"]
        if d.is_dir() and all((d / f"{ep}.json").is_file() for ep in ENDPOINTS):
            out.append({**s, "path": d})
    return out


def rebuild_and_verify(only: list[int] | None = None, echo: bool = True) -> dict[str, Any]:
    """Feeds -> events -> renderings, checked against the checksums the corpus carries."""
    paths.ensure_src_on_path()
    from eventtext.benchmark.evidence_builder import (SUPPORTED_TYPES, benchmark_reject_reason,
                                                      build_evidence)
    from eventtext.benchmark.views import build_view
    from eventtext.events import EventDetector
    from eventtext.opendata import OpenF1Adapter

    corpus = _jl(paths.EVENTS)
    by_session: dict[int, dict[str, dict]] = defaultdict(dict)
    for rec in corpus:
        by_session[int(rec["session_key"])][rec["event_id"]] = rec

    per_session, missing_events, differing = [], [], []
    checked = identical = 0
    for s in available_sessions():
        if only is not None and s["session_key"] not in only:
            continue
        want = by_session.get(s["session_key"], {})
        detected = {}
        for ev in EventDetector(OpenF1Adapter(str(s["path"]))).detect_all():
            if ev.is_valid and ev.event_type in SUPPORTED_TYPES and not benchmark_reject_reason(ev):
                detected[ev.event_id] = ev
        found = 0
        for eid, rec in want.items():
            if eid not in detected:
                missing_events.append(eid)
                continue
            found += 1
            bundle = build_evidence(detected[eid])
            for cond in CONDS:
                text = build_view(bundle, cond, None).text
                checked += 1
                if hashlib.sha1(text.encode("utf-8")).hexdigest()[:16] == rec["condition_checksums"][cond]:
                    identical += 1
                else:
                    differing.append({"event_id": eid, "condition": cond})
        per_session.append({"race": s["race"], "session_key": s["session_key"],
                            "corpus_events": len(want), "re_detected": found,
                            "detected_total": len(detected)})
        if echo:
            print(f"    {s['race']:24} {found}/{len(want)} events re-detected from raw feeds",
                  flush=True)
    return {"sessions_rebuilt": len(per_session), "sessions_total": len(sessions()),
            "renderings_checked": checked, "identical": identical,
            "differing": len(differing), "events_not_redetected": len(missing_events),
            "examples": (differing + [{"event_id": e} for e in missing_events])[:5],
            "per_session": per_session,
            "ok": checked > 0 and not differing and not missing_events}


def status() -> dict[str, Any]:
    have = available_sessions()
    return {"sessions": len(sessions()), "feeds_present": len(have),
            "requests": len(sessions()) * len(ENDPOINTS),
            "manifest": paths.rel(MANIFEST), "manifest_present": MANIFEST.exists()}
