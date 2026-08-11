"""Core immutable domain models (requirements v0.2, section 5).

These are the Python mapping of the C# `CanonicalRaceEvent` contract in section 5.2.
The CanonicalRaceEvent is frozen (immutable) before serialization/generation (ARCH-002).
No model carries a ready-made natural-language sentence (EVT-006).
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from typing import Any, Optional


class RaceEventType(str, Enum):
    """Fine-grained event type (section 5.3)."""
    OVERTAKE = "Overtake"
    LEAD_CHANGE = "LeadChange"
    PIT_STOP = "PitStop"
    PENALTY = "Penalty"
    INVESTIGATION = "Investigation"
    SPIN = "Spin"
    COLLISION = "Collision"
    RETIREMENT = "Retirement"
    SAFETY_CAR = "SafetyCar"
    FLAG_CHANGE = "FlagChange"
    FASTEST_LAP = "FastestLap"
    RACE_RESULT = "RaceResult"


class EventCategory(str, Enum):
    """Evaluation category — the axis used for per-category metrics (section 5.3, 11.5)."""
    POSITION_CHANGE = "position_change"
    PIT_SERVICE = "pit_service"
    ADMINISTRATIVE = "administrative"
    INCIDENT = "incident"
    RACE_CONTROL = "race_control"
    PERFORMANCE = "performance"


CATEGORY_OF: dict[RaceEventType, EventCategory] = {
    RaceEventType.OVERTAKE: EventCategory.POSITION_CHANGE,
    RaceEventType.LEAD_CHANGE: EventCategory.POSITION_CHANGE,
    RaceEventType.PIT_STOP: EventCategory.PIT_SERVICE,
    RaceEventType.PENALTY: EventCategory.ADMINISTRATIVE,
    RaceEventType.INVESTIGATION: EventCategory.ADMINISTRATIVE,
    RaceEventType.SPIN: EventCategory.INCIDENT,
    RaceEventType.COLLISION: EventCategory.INCIDENT,
    RaceEventType.RETIREMENT: EventCategory.INCIDENT,
    RaceEventType.SAFETY_CAR: EventCategory.RACE_CONTROL,
    RaceEventType.FLAG_CHANGE: EventCategory.RACE_CONTROL,
    RaceEventType.FASTEST_LAP: EventCategory.PERFORMANCE,
    RaceEventType.RACE_RESULT: EventCategory.PERFORMANCE,
}


@dataclass(frozen=True)
class ParticipantRef:
    number: int
    name: str          # full name, used verbatim in the primary experiment (DSL-007)
    acronym: Optional[str] = None
    team: Optional[str] = None


@dataclass(frozen=True)
class PositionTransition:
    """Direction decomposed into explicit fields, never a bare ambiguous string (EVT-002)."""
    from_position: Optional[int] = None
    to_position: Optional[int] = None
    positions_gained: Optional[int] = None
    positions_lost: Optional[int] = None
    retained: bool = False


@dataclass(frozen=True)
class EventOutcome:
    result: Optional[str] = None        # e.g. "DNF", "finished"
    final_position: Optional[int] = None


@dataclass(frozen=True)
class RaceControlState:
    state: Optional[str] = None         # deployed | ending | announced | under_investigation
    flag: Optional[str] = None


@dataclass(frozen=True)
class TyreTransition:
    tyre_from: Optional[str] = None
    tyre_to: Optional[str] = None


@dataclass(frozen=True)
class SourceSessionManifest:
    """Documents one open-data session (DATA-002)."""
    source: str
    session_id: str
    retrieval: str
    licence_note: str
    date: Optional[str] = None
    circuit: Optional[str] = None
    total_laps: Optional[int] = None
    source_url: Optional[str] = None
    file_hashes: dict[str, str] = field(default_factory=dict)
    adapter_version: str = "openf1-0.2.0"


@dataclass(frozen=True)
class TelemetryMessage:
    """One normalized chronological message (section 5.1)."""
    id: str
    session_id: str
    event_timestamp: datetime
    type: str
    participant_id: Optional[int]
    payload: dict[str, Any]
    source_sequence: int
    replay_timestamp: Optional[datetime] = None


@dataclass
class RaceStateSnapshot:
    """Current reconstructed race state (mutable; updated by the reducer)."""
    lap: Optional[int] = None
    session_status: str = "running"
    positions: dict[int, int] = field(default_factory=dict)          # driver -> position
    gap_to_leader: dict[int, float] = field(default_factory=dict)
    interval_ahead: dict[int, float] = field(default_factory=dict)
    pit_state: dict[int, str] = field(default_factory=dict)
    tyre: dict[int, str] = field(default_factory=dict)
    retired: set[int] = field(default_factory=set)
    flags: list[str] = field(default_factory=list)
    last_activity: dict[int, datetime] = field(default_factory=dict)


@dataclass(frozen=True)
class CandidateEvent:
    event_type: RaceEventType
    event_timestamp: datetime
    roles: dict[str, ParticipantRef]
    payload: dict[str, Any]
    evidence: list[str]                 # source message ids (EVDET-004)
    validation_flags: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class CanonicalRaceEvent:
    """Single validated factual event used in experiments (section 5.2). Immutable."""
    event_id: str
    session_id: str
    event_type: RaceEventType
    event_timestamp: datetime
    lap: Optional[int] = None
    total_laps: Optional[int] = None
    track: Optional[str] = None
    turn: Optional[int] = None
    actor: Optional[ParticipantRef] = None
    rival: Optional[ParticipantRef] = None
    leader: Optional[ParticipantRef] = None
    position: Optional[PositionTransition] = None
    outcome: Optional[EventOutcome] = None
    race_control: Optional[RaceControlState] = None
    gap_before_seconds: Optional[float] = None
    gap_after_seconds: Optional[float] = None
    lap_time_seconds: Optional[float] = None
    stop_time_seconds: Optional[float] = None
    margin_seconds: Optional[float] = None
    penalty_seconds: Optional[float] = None
    method: Optional[str] = None
    reason: Optional[str] = None
    tyres: Optional[TyreTransition] = None
    source_message_ids: tuple[str, ...] = ()
    validation_flags: tuple[str, ...] = ()
    tags: dict[str, str] = field(default_factory=dict)

    @property
    def category(self) -> EventCategory:
        return CATEGORY_OF[self.event_type]

    @property
    def is_valid(self) -> bool:
        return not self.validation_flags

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["event_type"] = self.event_type.value
        d["category"] = self.category.value
        d["event_timestamp"] = self.event_timestamp.isoformat()
        return d


@dataclass(frozen=True)
class SerializedEvent:
    """A canonical event in one representation (SER-001)."""
    event_id: str
    representation_id: str
    representation_version: str
    content: str
    char_count: int
    event_token_count: Optional[int] = None

    @staticmethod
    def build(event_id: str, rep_id: str, rep_version: str, content: str,
              token_count: Optional[int] = None) -> "SerializedEvent":
        return SerializedEvent(event_id, rep_id, rep_version, content, len(content), token_count)


@dataclass(frozen=True)
class GenerationResult:
    run_id: str
    event_id: str
    representation_id: str
    response: str
    status: str
    total_duration_ns: Optional[int] = None
    load_duration_ns: Optional[int] = None
    prompt_eval_count: Optional[int] = None
    prompt_eval_duration_ns: Optional[int] = None
    eval_count: Optional[int] = None
    eval_duration_ns: Optional[int] = None
    done_reason: Optional[str] = None
    wall_seconds: Optional[float] = None
    model: Optional[str] = None
    model_digest: Optional[str] = None
    options: dict[str, Any] = field(default_factory=dict)
    raw: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class EvaluationRecord:
    run_id: str
    event_id: str
    representation_id: str
    # compliance axis
    one_sentence: bool = False
    within_word_limit: bool = False
    complete_output: bool = False
    natural_language_only: bool = False
    representation_leakage: bool = False
    compliant: bool = False
    word_count: int = 0
    # faithfulness axis (rule-checkable subset; final grounding is human-annotated)
    names_present: bool = False
    numbers_present: bool = False
    forbidden_vocab: bool = False
    leakage_matches: tuple[str, ...] = ()
    notes: str = ""


def stable_hash(*parts: str) -> str:
    h = hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()
    return h[:16]


def json_default(o: Any) -> Any:
    if isinstance(o, datetime):
        return o.isoformat()
    if isinstance(o, Enum):
        return o.value
    if isinstance(o, set):
        return sorted(o)
    if hasattr(o, "to_dict"):
        return o.to_dict()
    if hasattr(o, "__dataclass_fields__"):
        return asdict(o)
    raise TypeError(f"not serializable: {type(o)}")


def dumps(obj: Any) -> str:
    return json.dumps(obj, default=json_default, ensure_ascii=False)
