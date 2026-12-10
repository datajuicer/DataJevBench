# WeMM-Decision-27B: maintainer evaluation

[Author artifacts](https://huggingface.co/datasets/Rover00/WeMM-Decision-27B-Eval-Results/tree/8f4c5b7b601155bb594fa10c4a3435e50de4faee/datajevbench) · 2026-12-10 · NVIDIA H20 · **422/500 (84.4%)** · 500 valid predictions, zero errors.

[Download/view predictions.json](predictions.json) contains the fixed [checkpoint](https://huggingface.co/tencent/WeMM-Decision-27B/tree/0c1a9f3bbeb78e5338bbfca719c0ffe97b79ff95), native inference settings, benchmark and run hashes, overall/subset scores, and all 500 predictions. Access to the model weights required approval at the time of evaluation.

Each prediction contains only `id`, `answer` and `probabilities`. Probability array positions follow the exact `labels` order for that ID in [benchmark/records.jsonl](../../../benchmark/records.jsonl); values are unchanged and not rounded. Task text, option names and reference answers are not duplicated. SHA256 and settings appear once at the outer level.

The author's submitted A800 result is also 422/500 (84.4%). Answers match on 498 tasks: the maintainer gained one correct answer in D1 (74/90 versus 73/90) and lost one in D2 (71/90 versus 72/90). All 500 model-visible input hashes, HTTP request hashes and token usages match. Probabilities differ; the published subset scores, ECE10 (0.05158512135880152) and Brier (0.21826684612782504) use the maintainer run. The submitted scores remain separate in the evidence.

The unmodified native runtime used BF16, FP32 readout, the repeat prompt and default Loop, temperature 1, batch 1, original candidate order and no truncation. The profile matches the submitted Transformers 5.16.1 environment, while the model package requirements specify 5.19.0. Actual chunk gated delta rule used the Torch reference implementation; causal convolution used its CUDA extension. The author's record identifies its model revision as `local` without a weight hash. Internal kernel identity was not established, and the review does not provide a controlled hardware speed comparison.

Use the frozen benchmark to reconstruct `{label: probability}` maps and the unchanged `datajevbench.contract_v05.score_predictions` function to recompute Accuracy, ECE10 and Brier. The existing evidence test in `python scripts/check_repo.py` checks all 500 tasks and six subsets. The compact file's SHA256 is in [releases/publication.json](../../../releases/publication.json). Cross-Python ECE/Brier differences below `1e-12` are numerical tolerance; counts and accuracy must match exactly.

Complete raw inference logs, environment details and submission comparisons remain in maintainer storage and can be provided separately. Compact evidence supports saved-prediction score recomputation; it does not independently verify HTTP receipts or training history. Historical entries are not backfilled.
