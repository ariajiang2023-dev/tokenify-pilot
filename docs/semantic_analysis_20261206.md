# Semantic scoring and follow-up analyses — December 6, 2026

This release publishes the scripts and numeric results used in the December 6
manuscript revision. It does not rerun the generators.

## Contributions and provenance

Xinyi Jiang completed full-term scoring, additional format semantic scoring,
full-sample conflict sensitivity analyses, paired intervals, and manuscript
integration. Codex assisted with execution and analysis code. The integration
script calls the archived `tokenify_analysis.full_run` and `full_run_io` modules
previously contributed by James Fu. The later audit reconstructs the scores
and checks them against that analysis. Earlier team work is not reassigned.

The [provenance record](../data/summary/semantic_20261206/provenance.json) records
source hashes, original script locations and hashes, publication hashes,
execution settings, and reuse counts. The scoring driver is byte-identical to
the executed script. The other scripts add explicit input/output path arguments;
their computation, seeds, filters, and assertions are retained.

## Results and interpretation

- Full terms: 1,800 responses, 60 terms, 3,600 valid AB/BA judgments, including
  100 reused first-50 judgments and 3,500 new evaluations. First-50 and full-scale
  runtime records both use Ollama 0.40.21; 0.40.16 was the earlier pilot runtime.
  Reuse does not independently replicate the first-50 judgments.
- Choice labels conflict for 323/1,800 responses (17.9%). Responses labeled
  `multiple` in either order conflict in 112/280 cases, versus 211/1,520 elsewhere.
- Full-pool C1 minus C0 target-label rates differ by 48.3–49.7 percentage points;
  C2 minus C0 differs by 33.6–35.3 points across reference orders. Sensitivity
  ranges vary whole-response labels only for conflicts, keeping both C0 target
  assessments linked. They do not cover errors shared across orders.
- Complete-coverage filtering retains 4–6 terms per comparison. All six post hoc
  Holm-adjusted p-values exceed .05. This small selected subset has little power;
  the result is not evidence of no effect.
- Format semantics: 240 new judgments and 480 exact reuses cover three arms
  of 120 responses in both orders. C1 target counts fall from 81 to 73 in AB
  and 82 to 72 in BA after reformatting. C2 counts are 55 and 57.

| Contrast (later minus earlier) | Order | Change (percentage points) | Marginal 95% interval |
|---|---|---:|---:|
| Two-turn C1 minus original C1 | AB | −6.7 | [−15.0, 0.8] |
| Two-turn C1 minus original C1 | BA | −8.3 | [−16.7, 0.0] |
| Original C2 minus two-turn C1 | AB | −15.0 | [−23.3, −6.7] |
| Original C2 minus two-turn C1 | BA | −12.5 | [−20.8, −4.2] |

Intervals resample 60 whole terms 10,000 times. Tables also include uncapped
checks (116 format pairs; 117 wording pairs), transitions and `multiple` labels.
The format contrast changes both turn splitting and acknowledgment, and its
semantic intervals include or touch zero. The within-format wording difference
is larger. These are judge labels without independent validation.

The first-50 reference is exploratory because one sheet began with AI-drafted
labels reviewed by a team member. Independent 200-response validation and
ExpertQA factual scoring remain incomplete. The follow-up plan was recorded
after inspection of descriptive results, not preregistered.

## Reproduction

The release environment is pinned in `scripts/semantic_20261206/requirements.txt`
(NumPy 2.5.5, SciPy 1.18.1); it does not change the older analysis environment.
Run without `python -O` to preserve assertions. Use fresh output
directories. These analysis commands make no model calls.

Public numeric input (contains no response text):

```sh
python scripts/semantic_20261206/analyze_format.py \
  --input data/summary/semantic_20261206/paired_length.csv \
  --out /tmp/tokenify-format-length
```

For semantic verification, set `WORKSPACE` to the extracted private project
archive, preserving these paths:

```text
outputs/sft_review_update_20261115/responses_primary_extended.jsonl
outputs/Ollama_Tokenify_Full_Terms_AB_BA/judge_jobs_3600_AB_BA.jsonl
outputs/Ollama_Tokenify_Full_Terms_AB_BA/judgments/{results,manifest}.json
outputs/Ollama_Tokenify_Full_Terms_AB_BA/completed_analysis/primary_rq1_comparisons.csv
outputs/final_run_20261113/analysis_integration/tokenify_analysis/
output/semantic_followup_20261206/format_records.jsonl
output/semantic_followup_20261206/format_reused_judgments.json
output/semantic_followup_20261206/format_judgments/results.json
```

```sh
python scripts/semantic_20261206/summarize_full_terms.py \
  --workspace "$WORKSPACE" --out /tmp/tokenify-team-analysis
python scripts/semantic_20261206/audit_full_terms.py \
  --workspace "$WORKSPACE" --out /tmp/tokenify-term-audit
python scripts/semantic_20261206/analyze_sensitivity.py \
  --workspace "$WORKSPACE" --out /tmp/tokenify-sensitivity
python scripts/semantic_20261206/analyze_format_semantics.py \
  --input-dir "$WORKSPACE/output/semantic_followup_20261206" \
  --out /tmp/tokenify-format-semantics
```

Job preparation additionally needs `outputs/Tokenify_120_Format_Check_20261201.zip`,
the raw format-generation tarball, and the executed driver/prompt in the full-run
directory. It makes no model calls and must yield 240 new jobs and 480 reuses:

```sh
python scripts/semantic_20261206/prepare_format_scoring.py \
  --workspace "$WORKSPACE" --format-archive "$FORMAT_ARCHIVE" \
  --out /tmp/tokenify-format-jobs
```

Only the following explicit scoring command makes model calls. It requires the
frozen Qwen model in Ollama on localhost port 11435:

```sh
python scripts/semantic_20261206/judge_local_parallel2.py \
  --input /tmp/tokenify-format-jobs/format_new_jobs.jsonl \
  --out /tmp/tokenify-format-new-judgments --workers 2
```

The driver saves attempts and retries invalid outputs, never low agreement.
Full-term scoring used the same driver with the archived 3,600-job input,
recorded configuration, and 100 valid prior judgments. Saved analyses can be
reproduced without making any model calls.

## Public artifacts

`data/summary/semantic_20261206/` includes aggregate rates, ranges, cross-tabs,
format arm counts and contrasts, length inference and complete-coverage audits.
Raw responses, reviewer sheets and source keys remain in the team archive.
The exact executed prompt accompanies the driver, SHA-256
`a9faed400d3e5d7b176819cf581580abf3fef604b868cc9ce16345260b65c6c2`.
The earlier review-clarified v2 prompt remains a preparation artifact; it was not
the prompt used for these completed scores.
