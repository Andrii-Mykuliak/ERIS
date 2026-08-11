"""EventText — open race data to grounded motorsport commentary (CSIT prototype).

Package layout mirrors the C# solution structure in requirements v0.2 section 16.1:

    domain/         core immutable models (section 5)
    opendata/       open-data adapter + session manifest (section 4.1)
    replay/         chronological replay + race-state reducer (section 4.2-4.3)
    events/         aggregation, detection, canonical build, validation, selection (4.4-4.6, 6)
    serialization/  JSON / token-compact / DSL v1 / DSL v3 serializers + parser (4.7, 7)
    llm/            frozen prompt builder + Ollama client (4.8, 8)
    evaluation/     automatic checks + leakage detector + experiment runner (4.9, 11)
    cli.py          headless CLI (12)
"""

__version__ = "0.2.0"
