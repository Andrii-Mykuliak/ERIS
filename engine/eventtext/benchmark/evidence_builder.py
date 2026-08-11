"""Build an EvidenceBundle from a validated CanonicalRaceEvent.

The canonical event is the gold source; the bundle is the neutral evidence from which
the four conditions are rendered. Roles (actor/counterpart) are resolved here from the
facts and exposed as advisory surface info — they are NOT added as atomic facts.
Source records are generated from the atomic facts so the fragmented condition (C1)
covers exactly the same fact set as the others.
"""
from __future__ import annotations

from datetime import timedelta
from typing import Optional

from ..domain import CanonicalRaceEvent, ParticipantRef, RaceEventType
from .evidence import (
    AtomicFact, EvidenceBundle, EvidenceEntity, EvidenceMeasurement, EvidenceRecord,
    EvidenceRelation, ForbiddenClaim, GoldClaim, SourceReference, StateSnapshot,
)

RELATIONAL = {RaceEventType.OVERTAKE, RaceEventType.LEAD_CHANGE}

# predicate -> source record type (the fragmented C1 stream vocabulary)
_REC_TYPE = {
    "position": "POSITION", "tyre": "TYRE", "pit_lane_duration": "PITLANE", "lap_time": "LAP_TIME",
    "result": "STATUS", "state": "RC", "lap": "LAP", "turn": "TURN",
}


def _acr(ref: ParticipantRef) -> str:
    return ref.acronym or ref.name.split()[-1][:3].upper()


def _entity(ref: ParticipantRef, role_hint: Optional[str]) -> EvidenceEntity:
    return EvidenceEntity(_acr(ref), ref.name, role_hint)


def _snapshot(label, facts):
    vals = tuple(f for f in facts if f.temporal_role == label)
    return StateSnapshot(label, vals) if vals else None


def build_evidence(ev: CanonicalRaceEvent) -> EvidenceBundle:
    cat = ev.category.value
    is_rel = ev.event_type in RELATIONAL
    facts: list[AtomicFact] = []
    entities: list[EvidenceEntity] = []
    relations: list[EvidenceRelation] = []
    measurements: list[EvidenceMeasurement] = []
    gold: list[GoldClaim] = []
    forbidden: list[ForbiddenClaim] = []
    actor = counterpart = None

    if ev.lap is not None:
        facts.append(AtomicFact("race", "lap", ev.lap, "context"))
        gold.append(GoldClaim("lap", ev.lap))

    if is_rel and ev.actor and ev.rival and ev.position:
        actor, counterpart = _acr(ev.actor), _acr(ev.rival)
        entities += [_entity(ev.actor, "actor"), _entity(ev.rival, "counterpart")]
        relations.append(EvidenceRelation("position_swap", actor, counterpart))
        f_from, f_to = ev.position.from_position, ev.position.to_position
        facts += [
            AtomicFact(actor, "position", f_from, "before"),
            AtomicFact(actor, "position", f_to, "after"),
            AtomicFact(counterpart, "position", f_to, "before"),
            AtomicFact(counterpart, "position", f_from, "after"),
        ]
        gold += [
            GoldClaim("actor", actor), GoldClaim("counterpart", counterpart),
            GoldClaim("actor_position_before", f_from), GoldClaim("actor_position_after", f_to),
            GoldClaim("counterpart_position_before", f_to),
            GoldClaim("counterpart_position_after", f_from),
        ]
        forbidden += [
            ForbiddenClaim("cause", "collision", "no incident evidence"),
            ForbiddenClaim("cause", "pit_stop", "not a pit event"),
            ForbiddenClaim("location", "turn", "no turn/location in evidence"),
            ForbiddenClaim("penalty", "applied", "no penalty in evidence"),
        ]

    elif ev.event_type == RaceEventType.PIT_STOP and ev.actor:
        actor = _acr(ev.actor)
        entities.append(_entity(ev.actor, "actor"))
        gold.append(GoldClaim("actor", actor))
        if ev.tyres and ev.tyres.tyre_from and ev.tyres.tyre_to:
            tf, tt = ev.tyres.tyre_from.upper(), ev.tyres.tyre_to.upper()
            facts += [AtomicFact(actor, "tyre", tf, "before"), AtomicFact(actor, "tyre", tt, "after")]
            gold += [GoldClaim("tyre_before", tf), GoldClaim("tyre_after", tt)]
        p = ev.position
        if p and p.from_position is not None and p.to_position is not None and not p.retained:
            facts += [AtomicFact(actor, "position", p.from_position, "before"),
                      AtomicFact(actor, "position", p.to_position, "after")]
            gold += [GoldClaim("actor_position_before", p.from_position),
                     GoldClaim("actor_position_after", p.to_position)]
        elif p and p.retained and p.from_position is not None:
            facts.append(AtomicFact(actor, "position", p.from_position, "at"))
            gold.append(GoldClaim("position_at", p.from_position))
        if ev.stop_time_seconds is not None:
            # PIT DURATION EXCLUDED (FREEZE-AMENDMENT-v1.2, Policy C). Human review + source
            # audit showed OpenF1 pit_duration (== lane_duration) contains impossible values
            # (>1000 s) and stop_duration is only sparsely present, so the detector's
            # stop_duration-or-pit_duration value has mixed/unverifiable semantics across the
            # endpoint. Retained ONLY as provenance metadata; not an atomic fact / gold claim
            # and not numerically evaluated. Pit events remain eligible via tyre/position/lap.
            measurements.append(EvidenceMeasurement("pit_duration_raw_provenance",
                                                    float(ev.stop_time_seconds), "s"))
        forbidden += [ForbiddenClaim("cause", "collision"), ForbiddenClaim("counterpart", "present"),
                      ForbiddenClaim("location", "turn")]

    elif ev.event_type == RaceEventType.FASTEST_LAP and ev.actor:
        actor = _acr(ev.actor)
        entities.append(_entity(ev.actor, "actor"))
        facts.append(AtomicFact(actor, "lap_time", float(ev.lap_time_seconds), "at"))
        gold += [GoldClaim("actor", actor), GoldClaim("lap_time", round(float(ev.lap_time_seconds), 3))]
        if ev.position and ev.position.from_position is not None:
            facts.append(AtomicFact(actor, "position", ev.position.from_position, "at"))
            gold.append(GoldClaim("position_at", ev.position.from_position))
        forbidden += [ForbiddenClaim("cause", "overtake"), ForbiddenClaim("counterpart", "present"),
                      ForbiddenClaim("position_change", "true", "fastest lap is not a position change")]

    elif ev.event_type == RaceEventType.RETIREMENT and ev.actor:
        actor = _acr(ev.actor)
        entities.append(_entity(ev.actor, "actor"))
        facts.append(AtomicFact(actor, "result", "DNF", "at"))
        gold += [GoldClaim("actor", actor), GoldClaim("result", "DNF")]
        forbidden += [ForbiddenClaim("cause", "collision", "cause not in evidence"),
                      ForbiddenClaim("finishing_position", "present"),
                      ForbiddenClaim("counterpart", "present")]

    elif ev.event_type in (RaceEventType.SAFETY_CAR, RaceEventType.FLAG_CHANGE):
        st = (ev.race_control.state or ev.race_control.flag) if ev.race_control else None
        st = (st or "changed").lower()
        facts.append(AtomicFact("race", "state", st, "at"))
        gold.append(GoldClaim("state", st))
        if ev.turn is not None:
            facts.append(AtomicFact("race", "turn", ev.turn, "context"))
            gold.append(GoldClaim("turn", ev.turn))
        forbidden += [ForbiddenClaim("actor", "specific_driver"), ForbiddenClaim("penalty", "applied")]

    # --- generate source records from the atomic facts (C1 coverage) ---------
    after_ts = ev.event_timestamp
    before_ts = after_ts - timedelta(seconds=1)
    src = f"evt:{ev.event_id}"
    records: list[EvidenceRecord] = []
    for f in facts:
        ts = before_ts if f.temporal_role == "before" else after_ts
        subj = None if f.subject == "race" else f.subject
        records.append(EvidenceRecord(ts, _REC_TYPE.get(f.predicate, f.predicate.upper()),
                                      subj, f.predicate, f.value, src))
    records.sort(key=lambda r: (r.timestamp, r.record_type, str(r.entity_id or "")))

    return EvidenceBundle(
        event_id=ev.event_id, session_id=ev.session_id, event_category=cat, is_relational=is_rel,
        source_records=tuple(records),
        state_before=_snapshot("before", facts), state_after=_snapshot("after", facts),
        entities=tuple(entities), relations=tuple(relations), measurements=tuple(measurements),
        atomic_facts=tuple(facts), gold_claims=tuple(gold), forbidden_claims=tuple(forbidden),
        provenance=tuple(SourceReference(s) for s in ev.source_message_ids),
        actor=actor, counterpart=counterpart,
        context={"lap": ev.lap, "total_laps": ev.total_laps, "track": ev.track},
    )


SUPPORTED_TYPES = {
    RaceEventType.OVERTAKE, RaceEventType.LEAD_CHANGE, RaceEventType.PIT_STOP,
    RaceEventType.FASTEST_LAP, RaceEventType.RETIREMENT,
    RaceEventType.SAFETY_CAR, RaceEventType.FLAG_CHANGE,
}

# Material safety-car / flag transitions (eligible race-control states, FREEZE-AMENDMENT-v1.1)
_MATERIAL_RC_STATES = {"deployed", "ending", "red", "yellow"}


def benchmark_reject_reason(ev) -> "str | None":
    """Return a rejection code if the event is ineligible for the benchmark, else None.

    Race-control events must encode a MATERIAL state transition (§3). A single-observation
    flag with no defensible prior state is vacuous and is rejected. Genuine safety-car /
    red-flag transitions remain eligible.
    """
    if ev.event_type == RaceEventType.FLAG_CHANGE:
        return "missing_prior_race_control_state"       # single flag observation, no prior state
    if ev.event_type == RaceEventType.SAFETY_CAR:
        st = (ev.race_control.state if ev.race_control else None) or ""
        if st.lower() not in _MATERIAL_RC_STATES:
            return "vacuous_state_observation"
    return None
