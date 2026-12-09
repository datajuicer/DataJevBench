# VisionJEV-v0.2-9B: maintainer evaluation

[PR #1](https://github.com/datajuicer/DataJevBench/pull/1) · 2026-12-09 · NVIDIA H20 · **347/500 (69.4%)** · 500 valid predictions, zero errors.

[Download/view predictions.json](predictions.json): one compact file containing model and inference identity, benchmark hashes, overall/subset metrics, and all 500 predictions. The author's submitted result, 348/500 (69.6%) on A800, is recorded separately.

Each prediction contains only `id`, `answer` and `probabilities`. Probability array positions follow the exact `labels` order for that ID in [benchmark/records.jsonl](../../../benchmark/records.jsonl); no values are rounded. Task text, option names and reference answers are not duplicated. SHA256 and settings appear once at the outer level.

Use the frozen benchmark to reconstruct `{label: probability}` maps and the unchanged `datajevbench.contract_v05.score_predictions` function to recompute Accuracy, ECE10 and Brier. The compact file's SHA256 is in [releases/publication.json](../../../releases/publication.json). Cross-Python ECE/Brier differences below `1e-12` are numerical tolerance; counts and accuracy must match exactly.

Complete inference logs, environment details and the comparison with the submission are retained in maintainer storage and can be provided separately. This file verifies saved-prediction scores; it does not establish fresh model execution or independently verify HTTP receipts. Historical entries are not backfilled.
