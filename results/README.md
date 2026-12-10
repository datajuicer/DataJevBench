# Evaluation evidence

The [leaderboard](leaderboard.json) is the published score snapshot. New maintainer reviews have an evidence directory linked below. Historical entries without bundled predictions remain unchanged; their hashes alone do not make them replayable.

| Model | Review | Maintainer result | Submitted result | Per-task results |
| --- | --- | --- | --- | --- |
| VisionJEV-v0.2-9B | [H20, 2026-12-09](evidence/visionjev-v0.2-9b-h20-20261209/README.md), [PR #1](https://github.com/datajuicer/DataJevBench/pull/1) | 347/500, **69.4%** | 348/500, 69.6% | [500 predictions](evidence/visionjev-v0.2-9b-h20-20261209/predictions.json) |
| WeMM-Decision-27B | [H20, 2026-12-10](evidence/wemm-decision-27b-h20-20261210/README.md), [author artifacts](https://huggingface.co/datasets/Rover00/WeMM-Decision-27B-Eval-Results/tree/8f4c5b7b601155bb594fa10c4a3435e50de4faee/datajevbench) | 422/500, **84.4%** | 422/500, 84.4% | [500 predictions](evidence/wemm-decision-27b-h20-20261210/predictions.json) |

The maintainer results above are included in the leaderboard. Submitted scores are retained separately for provenance; equal overall accuracy does not imply identical per-task answers or probabilities. Submission discussion and closure are handled separately.
