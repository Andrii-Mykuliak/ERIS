# ERIS — Event Representation Interface Study

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.21893393.svg)](https://doi.org/10.5281/zenodo.21893393)

**ERIS is a reproducible benchmark investigating how alternative representations of identical
structured event facts affect small language model interpretation. It compares flat, grouped,
relational, and compact exact interfaces using deterministic evaluation and statistical analysis.**

Two notebooks take this repository from a fresh clone to every number, table and figure of the
study — either from the 12,000 frozen model outputs that ship with it, or from **your own local
LLMs**.

Everything needed is in this one repository: the study's code, its frozen inputs, its model
outputs, and the test suite. Nothing is fetched, and **the two notebooks are the whole
interface** — there is no script to run by hand.

* [`01_data_generation.ipynb`](01_data_generation.ipynb) — environment, input integrity, test
  suite, LLM probing, generation, coverage.
* [`02_data_analysis.ipynb`](02_data_analysis.ipynb) — scoring, statistics, the publication figures
  and tables.
* [`config.yaml`](config.yaml) — the only file you edit. Your endpoints, your model tags.

Everything a run produces is written under `outputs/<run.name>/`. The frozen inputs are only ever
**read**, never modified.

A complete run is committed at [`outputs/reference/`](outputs/reference/) — its scores, statistics,
figures, tables and run report — so the results can be read without running anything. The default
`run.name` is `my-run`, so your own run lands beside it rather than over it.

---

## The pipeline, stage by stage

The study holds an event's *semantics* fixed and varies only its *serialization*. Each of the 1,000
canonical events in the corpus is rendered four ways — C1 fragmented records, C2 grouped snapshots,
C3 relational JSON, C4 compact DSL — and each rendering is interpreted independently into one frozen
typed schema by three Qwen3 arms (1.7B / 4B / 8B, `q4_K_M`, Ollama, temperature 0, seed 42,
`num_ctx` 4096, `num_predict` 512, schema-constrained). That is **12,000 model outputs**.

| # | Stage | What it turns into what | Reproduced |
|---|---|---|---|
| 1 | Acquisition | OpenF1 timing feeds → canonical events, atomic facts, four renderings | notebook 1 · optional: the 360 requests ship in `data/openf1-requests.json`, and replaying them rebuilds the corpus and checks it against its own checksums |
| 2 | Rendering integrity | each rendering vs the sha1 its renderer recorded | notebook 1 · 4,000 checksums, no network needed |
| 3 | Typed target | atomic facts → gold `EventInterpretation` | notebook 1 · rebuilt for all 1,000 and compared with the shipped gold |
| 4 | Generation | rendering + frozen prompt + schema → model output | notebook 1 · `replicate` mode; `reuse` takes the 12,000 shipped outputs |
| 5 | Scoring | output + gold → six deterministic metrics | notebook 2 |
| 6 | Statistics | Cochran's Q, exact McNemar + Holm, paired bootstrap, mid-p check | notebook 2 |
| 7 | Presentation | three figures, five tables, with the CSV behind each | notebook 2 |

Stage 1 needs ~190 MB of feeds, so the payloads do not ship — the requests that produced them do,
and the rebuild is one flag away. Stages 2 and 3 mean the corpus is never simply trusted: its
renderings are checked against their own checksums and its typed target is re-derived, both offline.

The paired unit throughout is the **canonical event**, never the individual rendering.

---

## Two modes

`run.mode` in `config.yaml`:

**`reuse`** (default) — no LLM needed. Analyses the 12,000 model outputs that ship with the
repository and produces the complete artifact set: scored per-output files, result matrices,
statistics, figures and tables.

**`replicate`** — your own models produce all 12,000 outputs, then the identical analysis runs over
them and produces the same artifact set from your numbers.

---

## Quick start (reuse, no LLM)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r reproduction\requirements.txt
.venv\Scripts\python.exe -m ipykernel install --user --name eris --display-name "Python (ERIS)"
.venv\Scripts\python.exe -m jupyter lab
```

Open `01_data_generation.ipynb`, pick the **Python (ERIS)** kernel, run all
cells, then do the same for `02_data_analysis.ipynb`. Nothing else to configure.

Cost, measured on a Windows 11 laptop: notebook 1 ~2.5 minutes (almost all of it the test suite),
notebook 2 ~2.5 minutes (re-scoring 12,000 outputs, both statistics passes with their 10,000-sample
bootstraps, all figures and tables). No GPU, no network.

---

## Plugging in your own LLMs (replicate)

1. Serve the models with [Ollama](https://ollama.com) and pull your tags:

   ```powershell
   ollama pull qwen3:1.7b-q4_K_M
   ollama pull qwen3:4b-q4_K_M
   ollama pull qwen3:8b-q4_K_M
   ```

2. Point `config.yaml` at them. Arms may share one endpoint or use three (the shipped outputs came
   from a run that reached the 1.7B arm on a remote host through an SSH local forward):

   ```yaml
   run:
     mode: replicate
     max_events: 2                  # smoke first; null for the real run

   llm:
     arms:
       "1.7B":
         enabled: true
         endpoint: http://localhost:11435      # e.g. an SSH-forwarded remote Ollama
         model: qwen3:1.7b-q4_K_M
       "4B":
         enabled: true
         endpoint: http://localhost:11434
         model: qwen3:4b-q4_K_M
       "8B":
         enabled: true
         endpoint: http://localhost:11434
         model: qwen3:8b-q4_K_M
   ```

3. Run notebook 1. It probes every endpoint, records the **digest of the weights you actually
   used** in the run manifest (`expected_model_digest: auto`), refuses to start if the frozen
   prompt or schema has changed, and verifies the typed gold round-trip before making a single
   call. Then run notebook 2.

`expected_model_digest` options: `auto` (resolve and record — use this), `strict` (require the exact
digest recorded for the shipped run, which only matches if you have the identical quantized blobs), or a
literal sha256.

**Do a smoke run first.** `max_events: 2` exercises the whole pipeline with 24 calls
(2 events × 4 representations × 3 arms). Expect, by design:

* coverage reported as *incomplete*;
* degenerate statistics — with two events a metric column is often constant, so Cochran's Q is
  `None`; the statistics step writes its JSON artifacts and then fails on its own summary `print`
  with a `TypeError`, and the findings step does the same. Both show as `status: error` in the
  steps table. That is degeneracy, not a broken kit; every later step still runs;
* the figures and tables are built, but from those two events — useful to prove the wiring, not to
  read as results.

Measured on this machine, a 48-call smoke run took ~35 minutes of generation (CPU-only) plus ~4
minutes of analysis.

Use a smoke run to prove the wiring — your endpoints, digests, prompt/schema gate, scoring — not
to produce results.

### Budget the real thing honestly

12,000 calls: 4,000 per arm. Each call sends the full JSON schema
plus one rendered evidence block and decodes up to 512 tokens under a schema constraint. Measured
on a CPU-only Ollama 0.32.5 with `num_thread: 2` (no GPU offload): **~30 s per call for the 1.7B
arm, ~40 s for 4B** — i.e. the full study is **days** of wall clock on CPU. On a GPU it is far
less. Generation is resumable — re-running notebook 1 skips every `run_id` already present in
`generations.jsonl`, so an interrupted run just continues. A resume pass is not instant: the runner
still does its excluded warm-up per arm and still re-counts prompt tokens for every rendering (one
`num_predict: 1` call each), so expect minutes of work even when nothing is regenerated.

To split the job across machines or sessions, enable a subset of arms (`enabled: false` on the
others) or a single split at a time; the analysis picks up whatever is present in the run
directory, and reports what is missing.

---

## Layout

```
.
  config.yaml               your settings (the only file to edit)
  requirements.txt
  01_data_generation.ipynb  the two notebooks are the whole interface
  02_data_analysis.ipynb

  data/events/              the corpus: 1,000 canonical events, atomic facts + four renderings
       gold/                the typed target every output is scored against
       prompt/              the frozen prompt and JSON schema
       model-outputs/       the 12,000 shipped generations, one file per arm
       openf1-requests.json the 360 requests the corpus was built from
  engine/                   the study's code: generate, score, stats, visuals, eventtext
  pipeline/                 orchestration: config, acquire, derive, preflight, generate,
                            analyze, figures, tables, report
  tests/  docs/
  outputs/<run.name>/       everything a run produces
  ASSETS.json               provenance of every engine and data file
```

A run directory mirrors the repository layout, so the original scripts can be pointed at it
without editing them:

```
outputs/my-run/
  environment.json                     python, platform, package versions, input hashes
  integrity-report.json                frozen-input presence + contract hashes
  derivation-report.json               renderings and typed target, re-derived
  test-report.json  test-results.xml  test-output.txt
  generation-report.json               plans, run results, coverage (replicate mode)
  configs/<arm>.yaml                   the materialized generation configs
  model-outputs/<arm>/                 generations.jsonl (replicate mode)
  analysis/                            per-output scores, result matrix, statistics,
                                       event types, findings, condition figures
  publication/figures/                 figures 1-3 (png/pdf/svg) + the CSV each was drawn from
  publication/tables/                  tables 1-5 (csv + md)
  supplementary/                       mid-p versus exact McNemar sensitivity check
  RUN-REPORT.md                        one-page summary of the run
```

---

## How the analysis reuses the study's code

No statistic and no evaluator is re-implemented here. The study's scripts live in `engine/` and are
executed as they are, imported with their module-level path constants (`WS`, `N`, `PER`, `GOLD`,
`EVENTS`) pointed at this repository and at the run directory.

`ASSETS.json` records the sha256 of every file under `engine/` and `data/` as packaged, and — for
the thirteen files whose path constants had to be lifted so this layout could set them — the hash
before that edit and the exact diff. Notebook 1 checks the whole repository against those hashes;
nothing else in any file is touched.

Generation goes through the study's arm runner untouched; only its record loader (to cut the corpus
short for smoke runs) and its per-call function (to print progress) are wrapped.

The publication figures and tables in `pipeline/figures.py` and `pipeline/tables.py` are this kit's
own rendering, because layout is the one part that is not reusable in place. They compute nothing:
every value is read from an artifact the analysis produced — the result matrix, the representation
statistics, the per-output scores — or from the corpus itself, and each output ships the CSV it was
drawn from so any number can be traced back.

---

## Expected outcomes

**Reuse mode.** Everything green: every analysis step `ok`, both tracks scored with full coverage
(1,272 and 12,000 outputs), the visual integrity report `PASS`, mid-p sensitivity 0 decision
changes, and the complete set of figures and tables written to `publication/`. Both notebooks were
executed exactly as shipped on Windows 11 / Python 3.11.15.

**Replicate mode.** The same artifact set, built from your own model outputs. Coverage is checked
per (arm, split) and again when the pool is assembled — an event enters the statistics only when all
twelve model-representation cells are present.

---

## Known and expected states

**The test suite is scoped to the reproduction path** — the typed schema and gold builder, the
parser, the semantic evaluator that scores every output, and the evidence model with its four
renderers. 49 tests, all passing. Superseded machinery is not in this repository, so neither are
its tests.

**The raw feeds are not in the repository.** ~190 MB of OpenF1 payloads for thirty sessions; what
ships is `data/openf1-requests.json`, the 360 requests that produced the corpus. Replaying them is
one flag in notebook 1, and the rebuild is checked against the corpus's own checksums. Everything
else — the corpus, the typed target, the 12,000 model outputs — is in `data/`.

**The shipped 1.7B outputs came from a different host** (Oracle ARM VM, Ollama 0.32.3) than the 4B/8B
arms (local x86, Ollama 0.32.5). These are model-arm comparisons, not latency comparisons, and
model size is not claimed to be perfectly isolated from that runtime difference. If you replicate
all three arms on one host you remove that asymmetry — a legitimate difference from the shipped
run, worth noting alongside your numbers.

**Smoke runs report incomplete coverage.** By design: `max_events` truncates the corpus, so the
coverage check flags the shortfall and the figures are built from that fraction. Use smoke runs to
validate wiring, not to produce results.

---

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `[STOP] model digest mismatch` | the tag in `llm.arms[].model` is not the model that is pulled, or `expected_model_digest: strict` against different weights. Re-run notebook 1 step 4 — it lists the tags each endpoint actually has. |
| `[STOP] prompt/schema sha mismatch` | `prompts/event-interpretation-v2.txt` or the v2 schema was edited. Restore them; they are the study's frozen contracts. |
| `[STOP] lock held` | a previous run left `run.lock`. Confirm no other run is active, then re-run step 8 with `force_stale=True`. |
| endpoint unreachable | wrong port, Ollama not running, or an SSH forward that has dropped. The probe table in step 4 shows the exact error per arm. |
| `ModuleNotFoundError: eventtext` | only happens outside the notebooks, which put `engine/` on the path themselves. Run `pytest tests` from the repository root with `PYTHONPATH=engine`. |
| notebook 2 reports missing generations | run notebook 1 first, or fix `run.name` — the two notebooks must use the same run. |
| a cell shows `status: nonzero` | the underlying script's own gate failed. Its stdout/stderr tail is printed inline and the full log is in `RUN-REPORT.md`. |

The two notebooks are the source of truth — edit them directly in Jupyter; nothing generates them.

To keep several configurations side by side, point the notebooks at another file with the
`ERIS_CONFIG` environment variable instead of editing `config.yaml`:

```powershell
$env:ERIS_CONFIG = "my-8b-only.yaml"
```

## Citing this work

Archived on Zenodo. Two DOIs are minted:

| DOI | Resolves to | Use it when |
|---|---|---|
| [`10.5281/zenodo.21893393`](https://doi.org/10.5281/zenodo.21893393) | the latest version | citing ERIS as software |
| [`10.5281/zenodo.21893394`](https://doi.org/10.5281/zenodo.21893394) | release `2026.08.11` | citing the exact snapshot you ran |

```
Mykuliak, A. (2026). ERIS: Event Representation Interface Study (Version 2026.08.11)
[Computer software]. Zenodo. https://doi.org/10.5281/zenodo.21893394
```

---

<!-- study-documentation:begin -->

*The sections below are the study's own documentation, copied in unedited.*

### Metric glossary

## v2 Benchmark — Metric Glossary

Single reference for every v2 metric. The source of truth for labels and interpretation
wording is `src/eventtext/structured_v2/report_labels.py`; the interpretation policy is
`docs/V2-RESULT-INTERPRETATION-POLICY.md`. Raw on-disk field names are preserved for
reproducibility; the "display label" column is what reports should show.

### The three concepts (never conflate)

| concept | level | question it answers |
|---|---|---|
| **schema validity** | L1a | does the output conform to the typed JSON-Schema contract, including event-dependent constraints? |
| **semantic recovery** | L3 / L4a | did the model recover the supported meaning of the event (entailment-aware)? |
| **canonical serialization** | L4b | did the model emit the exact preferred minimal gold form? |

A schema-invalid output (L1a=0) may still be semantically complete (L4a=1) and is then a
**schema/canonical mismatch**, not a semantic hallucination.

### Level labels

| level | label | meaning |
|---|---|---|
| **L1a** | schema validity | parses as JSON and satisfies the current JSON Schema incl. every event-dependent structural constraint. |
| **L1b** | parseable typed structure | parses as JSON into a typed object (weaker than L1a). |
| **L2** | event & participant-role accuracy | `event_type` and `participants.actor/counterpart` correct. |
| **L3** | entailment-aware semantic slot recovery | slot precision/recall/F1 with entailed redundant slots counted as supported. |
| **L4a** | semantic complete match | all required semantics present; nothing unsupported/contradictory added (entailed redundancy allowed). |
| **L4b** | canonical exact match | normalized output equals the preferred minimal gold serialization exactly. |

Report **observed rates** at each level. Do not say a model "passes L1–L4": no pass thresholds
were frozen.

### Metric definitions

| metric (raw field) | display label | definition |
|---|---|---|
| `schema_valid` / `L1a_schema_valid` | schema validity (L1a) | 1 iff JSON-parse **and** JSON-Schema-valid (all event-dependent constraints). Preserved verbatim; never silently reinterpreted as semantic correctness. |
| `role_exact_match` / `L2_role_exact` | event & role accuracy (L2) | 1 iff `event_type`, `participants.actor`, `participants.counterpart` all correct. |
| `semantic_slot_precision` | semantic precision (L3) | TP / (TP+FP), where TP = directly-supported + entailed-redundant slots; FP = unsupported-extra + contradictory + wrong-value. Redundancy does **not** lower precision. |
| `semantic_slot_recall` | semantic recall (L3) | TP / (TP+FN), FN = missing required gold slots. |
| `semantic_slot_f1` / `L3_semantic_slot_f1` | semantic slot F1 (L3) | harmonic mean of the above. |
| `semantic_consistency` | semantic consistency | 1 iff no returned slot is unsupported, contradictory, or wrong-value. |
| `semantic_complete_match` / `L4a_semantic_complete_match` | semantic complete match (L4a) | 1 iff all required gold semantics recovered **and** semantic_consistency=1 (entailed redundancy allowed). Main "did it recover the meaning?" metric. |
| `canonical_exact_match` / `L4b_canonical_exact_match` | canonical exact match (L4b) | 1 iff normalized output == preferred minimal gold serialization exactly (no extra optional/entailed fields). |
| `entailed_redundant_slot_count` | entailed-redundant slots | # returned slots that are logically entailed by a correct returned slot (e.g. `observations.position` == `transitions.position.after`). Supported, not hallucinated. |
| `unsupported_extra_slot_count` | unsupported-extra slots | # returned slots with no evidence support and no valid entailment (includes malformed placement). |
| `contradictory_slot_count` | contradictory slots | # returned slots that conflict with a correct returned slot (e.g. observation ≠ transition `after`). |
| `missing_required_slot_count` | missing-required slots | # gold slots absent from the output. |

### Historical aliases (raw field preserved)

| raw historical field (on disk) | canonical alias (added, additive) | display |
|---|---|---|
| `event_exact_match` | `canonical_exact_match` | canonical exact match (L4b) |
| `L4_event_exact_match` | `L4b_canonical_exact_match` | canonical exact match (L4b) |

`event_exact_match` / `L4_event_exact_match` are the original canonical-endpoint fields from
`evaluator.py`. They are **not renamed** on disk (reproducibility); reports display them as
"canonical exact match (L4b)". Do **not** print them as unqualified `exact_match`, "strict exact",
or "full understanding".

### The single deterministic entailment rule

`transitions.position.after = X` entails `observations.position = X`. A matching final-position
observation is an **entailed redundant encoding** (supported, consistent, redundant, non-canonical
when gold omits it). A non-matching one is **contradictory**. The rule is one-directional (an
observation does **not** entail a transition — the `before` value is not recoverable) and
position-only (the only field with both an observation and a transition form). No other
entailment is defined.

### Result-interpretation policy

## v2 Benchmark — Result Interpretation Policy

Binding wording rules for every v2 script, report, table, README, console summary, and
statistical output. Labels and snippets live in `src/eventtext/structured_v2/report_labels.py`;
definitions in `docs/V2-METRIC-GLOSSARY.md`.

### 1. Never conflate the three concepts

- **Schema validity (L1a)** — conforms to the typed JSON-Schema contract. A schema-invalid
  output is a **schema-contract failure / structurally non-conforming output / invalid under the
  preferred typed serialization contract**. It is NOT automatically semantically wrong,
  hallucinated, "unable to understand the event", or zero information recovery.
- **Semantic recovery (L3 / L4a)** — recovery of supported event information under the frozen
  entailment-aware rules. Entailed redundant slots are supported; unsupported, contradictory,
  missing, or wrong-value slots remain errors.
- **Canonical serialization (L4b)** — exact match to the preferred minimal gold form. L4b failure
  is not by itself a semantic failure.

### 2. Optional observations

`observations` is part of the unified schema; presence/absence is not automatically an error.
Classify by content:
- directly supported by evidence → **supported**;
- equal to a valid transition endpoint (`transitions.position.after`) → **entailed redundant**;
- inconsistent with the transition → **contradictory**;
- unsupported by evidence or entailment → **unsupported extra**.

When an event-specific schema branch rejects an otherwise-entailed observation:
- preserve `schema_valid = 0` and `canonical_exact_match = 0`;
- allow `semantic_complete_match = 1` when all required semantics are present and nothing
  unsupported/contradictory was added;
- describe it as a **schema/canonical mismatch, not a semantic hallucination**.

Never write "hallucinated observation" for `observations.position == transitions.position.after`;
write **entailed redundant encoding**.

### 3. C1 (fragmented records)

Do not describe the C1 schema floor as zero understanding. Use:

> C1 often preserves the underlying event values but induces redundant state encoding. Models may
> recover the correct position transition while also emitting the final position as an observation.
> This violates the preferred schema contract but can remain semantically complete.

Distinguish, with **complete automated counts** (never from hand-picked examples): correct
transition + entailed redundant observation; correct transition + contradictory observation;
missing transition; wrong transition; wrong event type; malformed participants; genuinely
unsupported extras. See `results/structure-benchmark-v2/re-evaluation-v2.1/c1-audit.csv`.

### 4. The 1.7B model

Do not say 1.7B "recovered nothing" / "cannot understand any event" / "0% schema validity proves a
total capability floor". Use:

> The 1.7B model produced no schema-valid canonical outputs under the current typed contract, but
> recovered complete event semantics in a non-zero subset, concentrated in relational JSON. Its
> failures combine redundant encoding with genuine structural and participant-binding defects.

Distinguish redundant-observation failures, malformed participant-field failures, and other genuine
semantic/structural failures.

### 5. Model comparison & runtime asymmetry

The same evaluator is applied uniformly to every model (no per-model rules). Model identity is the
intended independent variable, **but** record the runtime asymmetry:

- 1.7B: Ollama 0.32.3 (VM) · 4B/8B: Ollama 0.32.5 (local).

> The benchmark data, prompt, schema, gold, generation parameters, and evaluation logic were shared
> across arms. Model identity was the intended independent variable, while the Ollama version
> difference is a known runtime asymmetry that may affect constrained-generation behavior.

Do not attribute any result to Ollama unless separately tested. Do not use runtime-contaminated
concurrent measurements for efficiency claims.

### 6. Confirmatory vs exploratory status

- The canonical endpoint (L4b) and the original frozen evaluation are the **pre-registered primary
  benchmark result**.
- The entailment-aware semantic evaluation (L3/L4a) was introduced **after** inspecting held-out
  failure patterns. Label it everywhere as **post-hoc exploratory semantic re-evaluation — not a
  pre-registered primary endpoint for the current held-out run.**
- It is not arbitrary: it corrects the distinction between unsupported, contradictory, and logically
  entailed redundant information. For confirmatory use, the semantic evaluator must be **frozen
  before** a separate validation/replication run.

Never present L4a as if it had been frozen before held-out generation.

### 7. Statistical interpretation

- Non-significance ≠ equivalence.
- Report effect size, confidence interval, paired denominator, and discordant counts; flag wide
  intervals or intervals spanning materially different conclusions.
- Paired inferential unit = **106 held-out events**, not 424 independent outputs, unless the
  analysis explicitly concerns event-condition pairs. Representation comparisons stay paired by event.
- Rare categories with small n are descriptive only; performance (~n=3) cannot support a general
  per-category conclusion.
- Do not call a 0% result a universal floor without an adequate sample size and a confidence interval.
- Partial-run snapshots are **provisional** and must not drive final inferential conclusions.

### 8. Representation-effect wording

Do not describe C1–C4 as a monotonic scale. Use:

> Pronounced representation sensitivity. Relational JSON (C3) currently performs best; grouped
> evidence (C2) and compact DSL (C4) show intermediate behavior; fragmented records (C1) induce more
> aggregation and redundant-encoding failures.

Discuss contributing factors cautiously and only as **associated with** (not caused by): explicit
relational labeling, before/after visibility, JSON familiarity, input/output field alignment,
tokenization/DSL familiarity. Do not attribute the full C3 advantage to a single cause.

### 9. Forbidden → preferred phrasing (enforced by report_labels.FORBIDDEN_PHRASES)

| avoid | use |
|---|---|
| hallucinated observation / position | entailed redundant encoding |
| monotonic representation / scale | pronounced representation sensitivity |
| zero understanding / understands nothing | no schema-valid canonical output (semantics may still be recovered) |
| capability floor | observed rate (with a confidence interval) |
| model is the only variable | model identity is the intended independent variable; a known Ollama runtime asymmetry also differs |
| strict exact / event_exact_match (unqualified) | canonical exact match (L4b) |
| full understanding | complete semantic recovery (L4a) |

### Re-evaluation notes

## Re-Evaluation v2.1 — Interpretation Notes

How to read every artifact in this directory. Authoritative definitions:
`docs/V2-METRIC-GLOSSARY.md`; binding wording rules: `docs/V2-RESULT-INTERPRETATION-POLICY.md`;
shared labels: `src/eventtext/structured_v2/report_labels.py`.

### Status of this analysis

**Post-hoc, exploratory.** The entailment-aware semantic evaluation (L3 semantic / L4a) was
introduced *after* inspecting held-out failure patterns. It is **not** a pre-registered primary
endpoint for the current held-out run. The **canonical endpoint (L4b)** and the original frozen
evaluation remain the pre-registered benchmark result. For confirmatory use, freeze the semantic
evaluator before a separate validation/replication run. The semantic layer is not arbitrary: it
corrects the distinction between unsupported, contradictory, and logically entailed redundant
information.

### The three layers (never conflate)

- **L1a schema validity** — conforms to the typed JSON-Schema contract. Schema-invalid = a
  schema-contract failure / structurally non-conforming output, **not** automatically semantically
  wrong, hallucinated, or "zero understanding".
- **L3 / L4a semantic** — recovery of supported meaning under the frozen entailment rule
  (`transitions.position.after = X` ⊨ `observations.position = X`). Entailed redundant slots are
  supported; unsupported / contradictory / missing / wrong-value slots are errors.
- **L4b canonical** — exact match to the preferred minimal serialization. L4b failure is not by
  itself a semantic failure.

### Files

| file | what it is | how to read it |
|---|---|---|
| `<run>/per-output-evaluation.jsonl` | one entailment-aware record per output | `L1a_schema_valid` (raw contract), `L4a_semantic_complete_match` (meaning), `L4b_canonical_exact_match` (minimal form), plus slot counts and `c1_bucket`. |
| `summary-by-model.csv` | per-model rates | compare L1a vs L4a vs L4b — they answer different questions. |
| `summary-by-condition.csv` | per-condition rates | representation-sensitivity, not a monotonic scale. |
| `summary-by-event-type.csv` | per-type rates | rare categories (small n) are descriptive only. |
| `schema-vs-semantic-contingency.csv` | schema × semantic-complete 2×2 | `schema=False,semantic=True` = schema/canonical mismatch, semantically complete. |
| `redundancy-taxonomy.csv` | entailed-redundant vs contradictory vs unsupported counts | redundancy is supported, not hallucination. |
| `c1-audit.csv` | deterministic C1 taxonomy + denominators | use the counts; do not generalize from examples. |
| `canonical-vs-semantic.csv` | how much canonical scoring understated recovery | `flipped_fail_to_complete` = schema-invalid but semantically complete. |

### Key readings (subject to the caveats below)

- A large share of "canonical failures" are **schema/canonical mismatches that remain semantically
  complete** — chiefly a correct position transition plus an entailed-redundant final-position
  observation. Counted as semantic recovery, not hallucination.
- **1.7B is not a zero floor**: it produced no schema-valid canonical outputs but recovered complete
  semantics in a non-zero subset, concentrated in relational JSON (C3). Its failures combine
  redundant encoding with genuine structural and participant-binding defects.
- **Representation sensitivity is pronounced but not monotonic**; C3 currently best, C2/C4
  intermediate, C1 induces redundant-encoding failures. Contributing factors are discussed only as
  *associated with*, not caused.

### Caveats (binding)

- **Provisional** where a run is partial (see the report header); partial snapshots are not for final
  inferential conclusions.
- Paired inferential unit = **106 held-out events**, not 424 independent outputs (except analyses
  explicitly about event-condition pairs); representation comparisons stay paired by event.
- Non-significance ≠ equivalence; report effect size, CI, paired denominator, discordant counts.
- Rare categories (e.g. performance ~n=3) are descriptive only; a 0% rate is not a universal floor
  without an adequate sample and a CI.
- **Runtime asymmetry:** 1.7B on Ollama 0.32.3, 4B/8B on 0.32.5 — a known difference that may affect
  constrained generation; no result attributed to Ollama unless separately tested.
- The evaluator is applied **uniformly** to every model; there are no per-model rules.

### No model rerun

Every artifact here is a pure off-disk re-scoring of already-generated outputs. No model was
invoked; no schema, prompt, gold, evidence, model output, or generation config was modified.

### Data statement

## Data Statement

### Source data
- **Provider:** OpenF1 (https://openf1.org), public F1 timing/event API.
- **Licence:** CC-BY-4.0. Redistribution is permitted **with attribution**, so the
  cached raw session files under `data/` may be released with credit to OpenF1
  (DATA-005). Each session directory is documented by a `source-session.json`
  manifest with per-file SHA-256 hashes and retrieval parameters (DATA-002).
- **Sessions used (vertical slice):**
  - `2024_Monza_Race_9590` — 2024 Italian Grand Prix, Race, OpenF1 session_key 9590,
    2024-09-01, circuit Monza, 53 laps.
- **Feeds:** session, drivers, laps, pit, stints, intervals, position, race_control,
  team_radio, weather, session_result, overtakes.

### Derived data (author-created)
- **CanonicalRaceEvent** records are **author-created** interpretations built by
  deterministic rules from the raw feeds; they are not OpenF1 records (REP-006).
- Serialized representations, generated commentary, automatic evaluations, and
  annotations are author-created artifacts.
- The raw source files are treated as **immutable / read-only**; the pipeline only
  writes derived artifacts (DATA-003).

### Model
- `qwen3:1.7b-q4_K_M` served locally via Ollama. Weights are **not** committed
  (REP-003); the model name and (when available) digest are recorded in each
  experiment's `environment.json`.

### Redistribution decision
- OpenF1 CC-BY-4.0 permits raw redistribution with attribution. If a future session
  is added under a source whose licence does not clearly permit redistribution, the
  release will instead ship retrieval scripts, session identifiers, and checksums
  (DATA-005), not the raw files.

### Exclusions
- No proprietary/production telemetry, secrets, internal URLs, or personal data are
  part of this artifact (DATA-004, REP-004).

<!-- study-documentation:end -->
