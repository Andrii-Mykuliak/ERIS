**Principal typed-event reconstruction results by model arm and evidence representation on the 1000-event corpus. Percentages; slot F1 is the mean over events.**

| Model | Representation | Policy % | Roles % | Slot F1 | Complete % | Strict % | Exact % |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen3-1.7B | Fragmented records | 9.4 | 9.4 | 0.471 | 0.9 | 0.0 | 0.0 |
| Qwen3-1.7B | Grouped snapshots | 3.3 | 45.2 | 0.707 | 0.9 | 0.0 | 0.0 |
| Qwen3-1.7B | Relational JSON | 40.8 | 51.8 | 0.792 | 40.8 | 1.8 | 1.8 |
| Qwen3-1.7B | Compact DSL | 3.6 | 52.6 | 0.576 | 3.5 | 3.5 | 3.5 |
| Qwen3-4B | Fragmented records | 53.9 | 32.8 | 0.755 | 29.2 | 6.1 | 5.9 |
| Qwen3-4B | Grouped snapshots | 58.5 | 58.7 | 0.951 | 58.7 | 29.0 | 29.2 |
| Qwen3-4B | Relational JSON | 56.7 | 59.2 | 0.961 | 59.2 | 56.7 | 59.2 |
| Qwen3-4B | Compact DSL | 56.4 | 59.2 | 0.887 | 40.1 | 42.7 | 40.1 |
| Qwen3-8B | Fragmented records | 59.2 | 28.7 | 0.757 | 28.7 | 58.1 | 27.9 |
| Qwen3-8B | Grouped snapshots | 60.3 | 60.3 | 0.929 | 60.3 | 60.3 | 60.3 |
| Qwen3-8B | Relational JSON | 60.4 | 60.4 | 0.919 | 60.4 | 60.4 | 60.4 |
| Qwen3-8B | Compact DSL | 59.4 | 59.4 | 0.894 | 49.2 | 59.3 | 49.1 |
