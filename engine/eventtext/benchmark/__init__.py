"""Controlled structural-explicitness benchmark (extends EventText).

Turns a validated CanonicalRaceEvent into an EvidenceBundle, then renders four
semantically equivalent conditions (C1 fragmented records, C2 grouped snapshots,
C3 relational JSON, C4 compact DSL) that encode the identical set of normalized
atomic facts. The stream architecture is the instrument, not the variable.
"""
from .evidence import (  # noqa: F401
    AtomicFact, EvidenceBundle, EvidenceRecord, EvidenceEntity, EvidenceRelation,
    EvidenceMeasurement, StateSnapshot, GoldClaim, ForbiddenClaim, SourceReference,
    facts_key,
)
from .evidence_builder import build_evidence  # noqa: F401
from .views import build_view, CONDITIONS, EvidenceView  # noqa: F401
from .equivalence import validate_equivalence, EquivalenceResult  # noqa: F401
