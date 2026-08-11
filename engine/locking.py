"""Exclusive single-writer lock for the v1.3.1 primary run.

Acquisition claims ownership ATOMICALLY via os.open(O_CREAT | O_EXCL | O_WRONLY): the OS
guarantees exactly one creator when many processes race for the same path. A rename-based
claim is NOT used (a concurrent process could overwrite it). PID-aware stale handling:
a live-PID lock always blocks (even --force-stale); malformed metadata fails closed; a
dead-PID stale lock is removable only with explicit force_stale, and the re-claim is itself
an exclusive O_EXCL create so it stays single-winner.

Stdlib-only so the multiprocessing race test can import it without the heavy driver deps.
"""
from __future__ import annotations

import json
import os
import socket
import time
from pathlib import Path


def _pid_alive(pid) -> bool:
    import subprocess
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}"],
                             capture_output=True, text=True, timeout=15).stdout
        return str(int(pid)) in out
    except Exception:  # noqa: BLE001
        return True   # fail safe: assume alive rather than risk a concurrent writer


def read_lock_pid(lock_path):
    """Return (pid, malformed): pid int or None; malformed True if metadata is unusable."""
    p = Path(lock_path)
    if not p.exists():
        return None, False
    try:
        pid = json.loads(p.read_text(encoding="utf-8")).get("pid")
    except Exception:  # noqa: BLE001
        return None, True
    if not isinstance(pid, int):
        return None, True
    return pid, False


def _exclusive_create(p: Path) -> bool:
    """Atomic exclusive claim. Returns True iff THIS call created the lock file."""
    payload = json.dumps({"pid": os.getpid(), "host": socket.gethostname(),
                          "started_monotonic": time.monotonic()}).encode("utf-8")
    try:
        fd = os.open(str(p), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        return False
    try:
        os.write(fd, payload)
    finally:
        os.close(fd)
    return True


def acquire_lock(lock_path, force_stale=False, pid_check=_pid_alive):
    """Exclusively acquire the single-writer lock. Returns (ok: bool, reason: str).

    Exactly one racing process can win the O_EXCL create; every other process observes the
    existing lock and is routed through the PID-aware inspection below.
    """
    p = Path(lock_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if _exclusive_create(p):
        return True, "acquired"
    # the lock already exists -> inspect the owner
    pid, malformed = read_lock_pid(p)
    if malformed:
        return False, "malformed lock metadata; refusing (fail safe)"
    if pid is not None and pid_check(pid):
        return False, f"live writer pid={pid} holds the lock"
    if not force_stale:
        return False, f"stale lock (pid={pid}); pass force_stale to clear a stale lock"
    # dead-PID stale lock + explicit force: remove and RE-CLAIM exclusively (still single-winner)
    try:
        os.unlink(str(p))
    except FileNotFoundError:
        pass
    if _exclusive_create(p):
        return True, "acquired (cleared stale lock)"
    pid2, mal2 = read_lock_pid(p)
    if not mal2 and pid2 is not None and pid_check(pid2):
        return False, f"live writer pid={pid2} claimed the lock during reclaim"
    return False, "lost stale-lock reclaim race"


def release_lock(lock_path, owner_pid) -> bool:
    """Remove the lock ONLY if it is owned by owner_pid (owning-process release)."""
    pid, malformed = read_lock_pid(lock_path)
    if not malformed and pid == owner_pid:
        Path(lock_path).unlink(missing_ok=True)
        return True
    return False
