"""event-interpretation-v2: explicit typed event schema (new benchmark version).

v2 removes the v1 contradiction (the prompt said "use only facts explicitly supported by
the evidence" while the v1 gold required implicit AtomicFact entities like subject="race"
and temporal_role="context"). In v2 the model produces an explicit typed event structure;
AtomicFacts are only generated internally by a deterministic converter for v1 diagnostics.

This package is entirely separate from `eventtext.structured_interpretation` (v1); it does
not import from, modify, or share mutable state with any frozen v1 artifact.
"""
from __future__ import annotations
