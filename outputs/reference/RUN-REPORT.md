# ERIS reproduction run — `reference`

Generated 2026-08-11T18:35:55+00:00 · ERIS

## Configuration

| setting | value |
| --- | --- |
| run | reference |
| mode | reuse |
| run_dir | outputs/reference |
| corpus_events | 1000 |
| arms | {'1.7B': {'endpoint': 'http://localhost:11434', 'model': 'qwen3:1.7b-q4_K_M'}, '4B': {'endpoint': 'http://localhost:11434', 'model': 'qwen3:4b-q4_K_M'}, '8B': {'endpoint': 'http://localhost:11434', 'model': 'qwen3:8b-q4_K_M'}} |
| tests | True |
| planned_llm_calls | 0 |

## Analysis

| step | status | rc | error |
| --- | --- | --- | --- |
| score every output against its typed gold | ok | 0 |  |
| result matrix | ok | 0 |  |
| statistics (Cochran Q, exact McNemar + Holm, paired bootstrap) | ok | 0 |  |
| event-type breakdown | ok | 0 |  |
| findings evidence | ok | 0 |  |
| condition figures | ok | 0 |  |
| mcnemar mid-p sensitivity (supplementary) | ok | 0 |  |

## Figures

| figure |
| --- |
| figure1_complete_match |
| figure2_contrast_forest |
| figure3_family_recovery |

## Tables

| table | rows |
| --- | --- |
| table1_race_provenance | 30 |
| table2_family_composition | 5 |
| table3_interface_example | 4 |
| table4_metric_definitions | 6 |
| table5_principal_results | 12 |
| table6_family_recovery | 5 |

## Artifacts

51 files under `outputs/reference`.
