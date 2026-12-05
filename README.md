<h1 align="center">DataJevBench</h1>

<p align="center">
  <a href="README.md"><strong>English</strong></a> ·
  <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="benchmark/README.md"><img alt="500 tasks" src="https://img.shields.io/badge/tasks-500-2ea44f"></a>
  <a href="#what-is-measured"><img alt="6 subsets" src="https://img.shields.io/badge/subsets-6-8250df"></a>
  <a href="#results"><img alt="14 evaluated models" src="https://img.shields.io/badge/evaluated_models-14-0969da"></a>
  <a href="https://github.com/datajuicer"><img alt="DataJuicer Team" src="https://img.shields.io/badge/team-DataJuicer-0969da?logo=github"></a>
  <a href="https://github.com/datajuicer/data-juicer"><img alt="Supported by Data-Juicer" src="https://img.shields.io/badge/supported_by-Data--Juicer-e68a00?logo=github"></a>
  <a href="LICENSE"><img alt="Data license: MIT; source terms apply" src="https://img.shields.io/badge/data_license-MIT-blue"></a>
</p>

<p align="center">
  <strong>Evaluating decisions in data workflows.</strong><br>
  500 tasks · 6 subsets · English + Chinese · v0.5
</p>

<p align="center">
  <a href="docs/design.md">Design</a> ·
  <a href="#results">Results</a> ·
  <a href="#quick-start">Quick Start</a> ·
  <a href="docs/CONTRIBUTING.md">Contributing</a> ·
  <a href="#citation">Citation</a>
</p>

---

DataJevBench evaluates **decisions within data workflows**: which records to keep, which processing steps to choose, how to judge output quality, whether evidence supports an analysis, and what action to take next.

Developed by the [**DataJuicer Team**](https://github.com/datajuicer), the benchmark compares models on shared task inputs and scoring rules to identify their strengths and limitations across data decisions. All [500 tasks and reference answers](benchmark/README.md) are openly available.

> [!NOTE]
> **Supported in part by [Data-Juicer](https://github.com/datajuicer/data-juicer).** Parts of the evaluation set are built using its data-processing operators and documentation, connecting benchmark decisions to practical data workflows.

## Why these decisions?

Data quality depends on choices throughout a workflow. Filtering determines which material enters a dataset. Processing plans determine how that material is transformed. Quality checks and evidence assessment determine which outputs are useful and which conclusions are supported. Workflow control connects these decisions to the next action.

These choices require a model to combine the available material with explicit rules, quality criteria and the current workflow state. The six subsets below cover decisions from data admission through output validation.

## What is measured?

[<img src="assets/task-atlas.png" width="800" height="560" alt="Six DataJevBench subsets with task counts, decisions and illustrative examples">](assets/task-atlas.png)

| Subset | Tasks | Share | Central question |
| --- | ---: | ---: | --- |
| D1 · Data filtering | 90 | 18% | Should this record or batch be admitted? |
| D2 · Processing plan selection | 90 | 18% | Which available operations satisfy the processing requirements? |
| D3 · Output quality assessment | 80 | 16% | How well does this output meet the quality rubric? |
| D4 · Information sufficiency | 100 | 20% | Does the available material determine the requested answer? |
| D5 · Evidence and privacy | 80 | 16% | Is a claim supported, and does a disclosure meet the privacy rules? |
| D6 · Workflow control | 60 | 12% | Which action fits the current workflow state? |

*The illustration and examples below show simplified scenarios for these six decision types.*

## Task format and coverage

Each task presents three elements:

| Element | Content |
| --- | --- |
| **State** | The material to reason over, such as records, documents, tables, operator descriptions or workflow status. |
| **Instruction** | The decision to make, together with the relevant rules or quality criteria. |
| **Candidates** | Named answer options or ordered rubric levels from which the model selects an answer. |

The task set contains **480 choice questions (96%) and 20 ordinal score questions (4%)**. Choice tasks include binary decisions, comparisons and selection among several actions or plans. Score tasks ask for a level on the supplied ordered rubric.

Instructions are **300 English (60%) and 200 Chinese (40%)**. Task materials span financial reports, scientific papers, descriptions and summaries, processing operators, and workflow states.

## Scoring

| Metric | What it describes |
| --- | --- |
| Accuracy ↑ | Correct answers divided by 500, with equal weight for each task. |
| D1–D6 Accuracy ↑ | Correct answers divided by the task count within each subset. |
| ECE10 ↓ | Agreement between confidence and observed accuracy across ten confidence bins. |
| Brier ↓ | Average sum of squared errors between predicted probabilities and the correct-answer indicator. |

The **overall score** summarizes performance across the full task distribution. **Subset scores** describe performance on individual capabilities, such as selecting a processing plan or checking evidence. Missing and invalid answers contribute zero to Accuracy. ECE10 and Brier are available when all 500 tasks have valid probability outputs.

v0.5 uses a probability-sum tolerance of **`1e-3`**. Accepted probabilities are scored as returned.

## Results

Results cover 500 tasks per model, using each model's recorded inference configuration and the v0.5 scorer. Models are ordered by **overall Accuracy**, with shared ranks for equal scores.

<!-- results:start -->

Evaluation snapshot: **2026-10-28**

| Rank | Model | Accuracy ↑ | Valid answers | ECE10 ↓ | Brier ↓ |
| ---: | --- | ---: | ---: | ---: | ---: |
| 1 | vLLM-SR d3-ultra | 83.4% | 500/500 | 0.0669 | 0.2405 |
| 2 | AutoTrust-JEV-27B v1.1 | 82.4% | 500/500 | 0.0465 | 0.2341 |
| 2 | GLiDE | 82.4% | 500/500 | 0.0309 | 0.2404 |
| 4 | vLLM-SR d3 (27B) | 81.6% | 500/500 | 0.0311 | 0.2477 |
| 5 | Mammoth-1 | 80.6% | 500/500 | 0.0483 | 0.2744 |
| 6 | Perplexity Decider v1.2 (27B) | 80.2% | 500/500 | 0.0431 | 0.2783 |
| 7 | StartLux Decision v1.1 27B Instant | 78.8% | 500/500 | 0.0442 | 0.2592 |
| 8 | Mercury Decide (Inception) | 78.4% | 500/500 | 0.1416 | 0.3600 |
| 9 | Jeffan-31B-1710 | 74.4% | 500/500 | 0.0827 | 0.3731 |
| 10 | Jev 1.14 | 73.8% | 476/500 | — | — |
| 11 | Cloudflare Clef (27B) | 73.6% | 500/500 | 0.0787 | 0.3670 |
| 12 | Microsoft Decision-1 | 72.6% | 500/500 | 0.0948 | 0.3797 |
| 13 | GPT-6 Luna Decisions | 71.2% | 500/500 | 0.1047 | 0.4162 |
| 14 | Strands Decider 26B-A4B (Gemma 4) | 60.6% | 500/500 | 0.0779 | 0.4873 |

<!-- results:end -->

Valid answers report coverage out of 500. A dash marks a calibration metric that requires complete probability coverage. The result snapshot also records D1–D6 scores, model settings, revisions and evidence hashes.

## Quick start

Python 3.10+ suffices for verification, HTTP evaluation and scoring. Models use their own inference environment. From the repository root:

```bash
python -m pip install -e .
python -m datajevbench doctor \
  --engine datajevbench.engines:create_http \
  --engine-options configs/systemone.example.json --model-id your-model
```

`doctor` checks configuration without calling a model. Tasks and reference answers are in `benchmark/records.jsonl`, with gold-free requests in `benchmark/inputs.jsonl`. Verify the included public data:

```bash
python -m datajevbench verify
```

Before inference, configure a model service and local JSON files using the [deployment guide](docs/deployment.md), then follow the [full run commands](docs/quickstart.md). HTTP uses `/v1/systemone`; a Python `module:factory` adapter is also supported. Use `--limit 2` for an initial diagnostic and a separate output directory for a full run.

Existing model implementations exposing `predict(state, questions)` can use the [predict bridge](docs/deployment.md#existing-model-implementations-with-predict), keeping model runtimes and their dependencies in the model environment.

A run saves `environment.json` and `results.jsonl`. Score an existing run with:

```bash
python -m datajevbench score --run runs/your-model-v05
```

Scoring writes `scores.json` without model calls. `run --resume` retries pending and failed tasks under matching assets and configuration, retaining all attempts.
The local `predict` adapter checks the saved run and source hashes before initializing its model. A fully completed run can resume without constructing the backend.
If a process is interrupted during the final result write, resuming discards an incomplete
last line and reports its byte count in `discarded_partial_result_bytes`. Earlier complete
attempts are retained. Invalid newline-terminated records still stop the run. Use one
writer per run directory.

## Contributing and reproduction

Open an **Issue** with the model/checkpoint, `scores.json`, inference settings and code revision when contributing results. For code changes, run:

```bash
PYTHONDONTWRITEBYTECODE=1 python scripts/check_repo.py
```

[results/leaderboard.json](results/leaderboard.json) is the single source for both README tables and the site. Historical per-task predictions are not bundled; checking snapshot consistency is not historical score replay. Existing scores retain their original source-data hashes; the public ID conversion did not rerun models. See [reproducibility](docs/reproducibility.md).

## Data and license

Benchmark data uses [MIT](LICENSE) for project-authored contributions; third-party source terms and attribution remain in the [source notices](releases/v0.5/source-notices.md). Repository-specific code, documentation and illustrations still need an owner-selected license; the data license does not automatically cover them. Attribution is retained in [NOTICE](docs/NOTICE). All 500 tasks and reference answers are included. [Data format](benchmark/README.md) documents the files and hash checks; [publication notes](docs/data-publication.md) record the original-to-public ID and metadata projection.

## Repository guide

- **Benchmark:** [Task design](docs/design.md) · [Data directory](benchmark/README.md) · [v0.5 metadata](docs/release.md)
- **Evaluation:** [Quick start](docs/quickstart.md) · [Model deployment](docs/deployment.md) · [Scoring protocol](docs/protocol.md)
- **Results and releases:** [Result data](results/leaderboard.json) · [Reproducibility](docs/reproducibility.md) · [Source manifest](releases/publication.json) · [Site preview](docs/CONTRIBUTING.md#site-and-illustration)

## Citation

```bibtex
@misc{datajevbench,
  title = {DataJevBench: Evaluating Decisions in Data Workflows},
  author = {{Data-Juicer Team}},
  year = {2026},
  url = {https://github.com/datajuicer/DataJevBench},
  note = {Benchmark v0.5}
}
```
