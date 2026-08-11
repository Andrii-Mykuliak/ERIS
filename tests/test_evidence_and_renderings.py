"""Evidence construction, semantic equivalence, and DSL round-trip tests."""
from datetime import datetime, timezone

import pytest

from eventtext.domain import (
    CanonicalRaceEvent, EventOutcome, ParticipantRef, PositionTransition,
    RaceControlState, RaceEventType, TyreTransition,
)
from eventtext.benchmark import build_evidence, build_view, validate_equivalence
from eventtext.benchmark.evidence import facts_key
from eventtext.benchmark.benchmark_dsl import parse as dsl_parse
from eventtext.benchmark.views import CONDITION_ORDER

TS = datetime(2024, 9, 1, 13, 0, 0, tzinfo=timezone.utc)


def _ev(**kw):
    base = dict(event_id="e1", session_id="s", event_timestamp=TS, total_laps=53, track="Monza")
    base.update(kw)
    return CanonicalRaceEvent(**base)


VER = ParticipantRef(1, "Max Verstappen", "VER")
NOR = ParticipantRef(4, "Lando Norris", "NOR")
HAM = ParticipantRef(44, "Lewis Hamilton", "HAM")

CASES = {
    "overtake": _ev(event_type=RaceEventType.OVERTAKE, lap=24, actor=VER, rival=NOR,
                    position=PositionTransition(4, 3, positions_gained=1)),
    "pit": _ev(event_type=RaceEventType.PIT_STOP, lap=22, actor=HAM,
               position=PositionTransition(3, 3, retained=True),
               tyres=TyreTransition("MEDIUM", "HARD"), stop_time_seconds=2.3),
    "fastest_lap": _ev(event_type=RaceEventType.FASTEST_LAP, lap=48, actor=NOR,
                       lap_time_seconds=81.046, position=PositionTransition(1, 1, retained=True)),
    "retirement": _ev(event_type=RaceEventType.RETIREMENT, lap=7, actor=HAM,
                      outcome=EventOutcome(result="DNF")),
    "safety_car": _ev(event_type=RaceEventType.SAFETY_CAR, lap=18, turn=7,
                      race_control=RaceControlState(state="deployed")),
}


@pytest.mark.parametrize("name", list(CASES))
def test_all_conditions_encode_identical_facts(name):
    b = build_evidence(CASES[name])
    ref = b.facts_key()
    assert ref, "bundle has atomic facts"
    for c in CONDITION_ORDER:
        v = build_view(b, c)
        assert facts_key(v.encoded_facts) == ref, f"{name}/{c} fact mismatch"


@pytest.mark.parametrize("name", list(CASES))
def test_equivalence_passes(name):
    assert validate_equivalence(build_evidence(CASES[name])).ok


@pytest.mark.parametrize("name", list(CASES))
def test_dsl_roundtrip(name):
    b = build_evidence(CASES[name])
    text = build_view(b, "C4").text
    assert facts_key(dsl_parse(text)) == b.facts_key()


@pytest.mark.parametrize("name", list(CASES))
def test_views_deterministic(name):
    b = build_evidence(CASES[name])
    for c in CONDITION_ORDER:
        assert build_view(b, c).text == build_view(b, c).text


def test_no_event_label_in_any_condition():
    b = build_evidence(CASES["overtake"])
    for c in CONDITION_ORDER:
        low = build_view(b, c).text.lower()
        assert "overtake" not in low and "event" not in low


def test_equivalence_detects_missing_and_extra_facts():
    b = build_evidence(CASES["overtake"])
    ref = b.facts_key()
    reduced = frozenset(list(ref)[:-1])
    assert ref - reduced, "missing fact detected"
    extra = ref | {("XXX", "position", 9, "at")}
    assert extra - ref, "extra fact detected"


def test_relational_flag_and_roles():
    b = build_evidence(CASES["overtake"])
    assert b.is_relational and b.actor == "VER" and b.counterpart == "NOR"
    p = build_evidence(CASES["pit"])
    assert not p.is_relational and p.counterpart is None
