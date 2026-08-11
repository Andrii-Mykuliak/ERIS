"""Evidence-layer domain model (immutable).

The AtomicFact set is the semantic backbone: two representations are equivalent iff
they parse back to the same normalized AtomicFact set. Roles (actor/counterpart) and
event labels are NOT atomic facts — they are derivable and are exposed only as
surface-explicitness treatments in some conditions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, Optional, Union

FactValue = Union[str, int, float, bool]
TemporalRole = Literal["before", "after", "at", "context"]


def _norm_value(v: FactValue) -> FactValue:
    if isinstance(v, bool):
        return v
    if isinstance(v, float):
        return round(v, 3)
    return v


@dataclass(frozen=True)
class AtomicFact:
    subject: str            # entity acronym (e.g. "VER") or "race" for global state
    predicate: str          # e.g. position | tyre | lap | lap_time | result | state | turn
    value: FactValue
    temporal_role: TemporalRole = "at"

    def normalized(self) -> "AtomicFact":
        return AtomicFact(self.subject, self.predicate, _norm_value(self.value), self.temporal_role)

    def as_tuple(self) -> tuple:
        n = self.normalized()
        return (n.subject, n.predicate, n.value, n.temporal_role)


def facts_key(facts) -> frozenset:
    """Order-independent canonical key for a collection of atomic facts."""
    return frozenset(f.normalized().as_tuple() for f in facts)


@dataclass(frozen=True)
class EvidenceRecord:
    timestamp: datetime
    record_type: str
    entity_id: Optional[str]
    field_name: str
    value: FactValue
    source_id: str


@dataclass(frozen=True)
class StateSnapshot:
    label: Literal["before", "after"]
    values: tuple[AtomicFact, ...]      # facts with temporal_role == label


@dataclass(frozen=True)
class EvidenceEntity:
    entity_id: str          # acronym
    full_name: str
    role_hint: Optional[str] = None     # advisory only; not an atomic fact


@dataclass(frozen=True)
class EvidenceRelation:
    kind: str               # e.g. "position_swap"
    a: str
    b: str


@dataclass(frozen=True)
class EvidenceMeasurement:
    name: str
    value: FactValue
    unit: Optional[str] = None


@dataclass(frozen=True)
class GoldClaim:
    key: str                # e.g. actor | counterpart | actor_position_before
    value: FactValue


@dataclass(frozen=True)
class ForbiddenClaim:
    key: str                # e.g. cause | location | penalty
    value: FactValue
    note: str = ""


@dataclass(frozen=True)
class SourceReference:
    source_id: str
    description: str = ""


@dataclass(frozen=True)
class EvidenceBundle:
    event_id: str
    session_id: str
    event_category: str
    is_relational: bool

    source_records: tuple[EvidenceRecord, ...]
    state_before: Optional[StateSnapshot]
    state_after: Optional[StateSnapshot]

    entities: tuple[EvidenceEntity, ...]
    relations: tuple[EvidenceRelation, ...]
    measurements: tuple[EvidenceMeasurement, ...]

    atomic_facts: tuple[AtomicFact, ...]
    gold_claims: tuple[GoldClaim, ...]
    forbidden_claims: tuple[ForbiddenClaim, ...]
    provenance: tuple[SourceReference, ...]

    # roles resolved from facts (advisory surface info for C3/C4; not atomic facts)
    actor: Optional[str] = None
    counterpart: Optional[str] = None
    context: dict = field(default_factory=dict)   # lap, total_laps, track (context facts mirror these)

    def facts_key(self) -> frozenset:
        return facts_key(self.atomic_facts)

    def entity_name(self, acr: str) -> str:
        for e in self.entities:
            if e.entity_id == acr:
                return e.full_name
        return acr
