**The six deterministic evaluation metrics. Two nestings hold by construction: strict schema compliance implies policy validity, and canonical exact match implies complete match.**

| Metric | Artifact key | What it checks |
| --- | --- | --- |
| Strict schema | strict_frozen | the literal output satisfies the frozen JSON Schema (Draft 2020-12) |
| Policy-valid | policy_valid | schema-valid after the one documented redundant-observation normalization |
| Roles | roles | event family and the driver identity in each participant role are correct |
| Slot F1 | semantic_f1 | typed leaf slots recovered (precision/recall F1; permitted redundancy credited) |
| Complete match | semantic_complete | all required leaf slots present and consistent, none missing/unsupported/contradictory |
| Canonical exact | canonical_exact | the parsed output's flattened leaf set equals the reference's exactly |
