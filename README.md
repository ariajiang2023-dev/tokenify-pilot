# Tokenify: Discipline-Aware Adaptation in Language Models

A CS769 research project by Kaycie Barron, James Fu, and Xinyi Jiang. We
study how disciplinary cues affect which meaning a language model selects
for an ambiguous term and whether it preserves the core facts in unrelated
questions.

## Research questions

1. **RQ1 · Warranted adaptation.** Does a disciplinary cue make the model select the target meaning of an ambiguous term?
2. **RQ2 · Factual invariance.** Does a disciplinary cue change correctness or explanation style on ExpertQA questions whose core answer should stay stable?
3. **RQ3 · No-cue behavior.** Without a cue, does the model select one meaning, list alternatives, ask for clarification, or give another type of answer? Which field's meaning does it select when it chooses one?

The [prompt conditions](docs/olmo_sft_generation.md#chat-messages) are **C0** (no cue),
**C1** (explicit matching field), **C2** (coursework cue in a separate turn), and
**C3** (explicit mismatched field, ExpertQA only).

## Project status

**December 6 update:** Full term semantic scoring and format-check semantic scoring
are complete. See the [analysis release](docs/semantic_analysis_20261206.md) for
actual execution scripts, source hashes, sensitivity analyses and paired 95%
intervals. Older dated workflow descriptions below describe their original stage.

- **Main generation:** Xinyi Jiang ran Olmo 3 7B Instruct SFT. The main batch retains **3,042 of 3,050 responses**. It includes 1,800 term responses (60 terms × six question variants × five requests) and 1,242 responses across 389 ExpertQA controls (389 C0, 232 C1, 232 C2, and 389 C3). Eight ExpertQA responses were excluded.
- **Format check:** Holding C1 wording fixed and switching to the two-turn format, including the assistant acknowledgment, shortened **111 of 120 pairs**. The median paired difference was **−182.5 tokens** (−183 among the 116 pairs where both responses stopped naturally). Xinyi Jiang ran the check. The [archive audit](scripts/audit_olmo_sft_format120.py) verifies the inputs and reproduces the [published length summary](docs/format_check_20261202.md).
- **Semantic scoring:** Completed 3,600 valid judgments for 1,800 term responses (3,500 new evaluations plus 100 reused first-50 judgments), and 240 additional judgments for the reformatted answers.
- **Human validation:** Both first-50 sheets were submitted and adjudicated. One sheet began with AI-drafted labels reviewed by a team member, so these form an exploratory reference, not independent blind validation. The planned 200-response independent review and ExpertQA factual scoring remain incomplete.

## Experiment provenance and contributions

- **Xinyi Jiang** developed the statistical analysis plan, prepared study inputs, ran the GPT pilot and the November 23 Qwen v2 judging batch, ran the Olmo SFT main generation and 120-pair format check, and prepared the archived outputs. Xinyi also drew the first 50 Olmo SFT term responses for blind coding. The December 6 release records Xinyi's full-scale two-order scoring, format semantic scoring, full-pool conflict sensitivity analyses and paired uncertainty estimates. Codex assisted with execution and analysis code; the release identifies its dependency on the existing team analysis.
- **Kaycie Barron** led the project and developed its framing, research questions, literature review, and proposal. Kaycie selected 20 terms and second-reviewed another 20, independently coded the pilot as the second reviewer, contributed to agreement analysis and review decisions, set up Google Cloud and Gemini, and drafted and revised the report and poster.
- **James Fu** implemented and integrated the shared [Python pipeline for RQ1–RQ3](docs/full_run_analysis.md). The pipeline matches responses to judge records by ID, computes paired contrasts and response length and readability metrics, and estimates uncertainty with term- and author-clustered bootstraps. He built stratified validation sampling and capped-response retry tools that preserve original job IDs, and prepared the replacement first-50 coding packet with separate source mappings and sampling weights. He wrote the [raw Qwen v2 audit](scripts/audit_raw_v2.py) to verify saved requests and prompt and job hashes and reproduce agreement metrics from archived outputs. He added automated tests for the analysis, sampling, and audit tools, including checks for first-50 label completeness and agreement denominators. He also contributed to experiment design, cue and term review, ExpertQA rubric review, and pilot adjudication.

[The synthetic full-run example](data/examples/full_run_synthetic.jsonl) is a
software test fixture. The actual Olmo SFT outputs are in the team archive;
the [public format-check summary](docs/format_check_20261202.md) reports the
verified aggregate response-length results.

## Reproducibility

- **From the public repository:** Run the historical pilot audit, use the synthetic input to test the full-run analysis, and inspect the format-check summary, scripts, and prompt versions.
- **With the team archive in Box:** Recompute the paired length statistics from source jobs, rebuild both definition orders for all 720 scoring jobs, reproduce the first 50 blind responses, and run the archived Qwen audits. The raw main outputs, blind-coding sheets, and private keys are stored there.

## Judge versions and evidence

| Version | Role and evidence |
|---|---|
| November 1 Qwen pilot | Historical development audit. Target scores agreed across orders on 43/54 judgments. |
| Run 3 | Development rerun using field-name labels. See the [package audit](#audit-a-field-identifier-judge-rerun). |
| Run 4 | Development rerun with the student cue withheld. See the [Run 4 settings](#audit-a-field-identifier-judge-rerun). |
| [November 19 preflight prompt](prompts/qwen_preflight_20261119.txt), executed November 23 | 54/54 **binary target-score agreement between the two definition orders**. Each order matched the human labels on 51/54 judgments (κ = 0.8892). Full choice labels agreed between orders on 44/45 responses. These are development-pilot estimates. |
| [Review-clarified v2](prompts/qwen_review_clarified_v2.txt) | Prompt used to prepare 720 unscored jobs for the 120-pair format check. It explicitly labels parallel lists of distinct definitions as `multiple`. This was an earlier prepared job version. The completed December 6 analysis instead used the frozen November 19 prompt; see the release provenance. |

The first 50 are a blind human-coding sample from the main Olmo SFT term data.
The sampling draw did not use Qwen labels. The first-50 exploratory comparison used the frozen November 19 prompt, hash
`a9faed400d3e5d7b176819cf581580abf3fef604b868cc9ce16345260b65c6c2`.
These labels do not count toward the independent 200-response review.

## Start here

Use Python 3.12 for the full toolset. From the repository root:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python scripts/prepare_resources.py
python -m unittest discover -s tests -v
python -m unittest tests.integration_resources -v
python -m tokenify_pilot audit
```

Resource setup downloads the pinned ExpertQA release and CMU pronunciation
dictionary from their official repositories and checks their hashes. Subsequent
analysis runs offline. Resource setup makes no model calls.
Portable tests need neither Box inputs nor downloaded caches. The separate
resource checks verify the actual dictionary measurements and ExpertQA matches.

The historical audit needs only Python's standard library (Python 3.10+):

```sh
python run.py audit
```

Expected historical audit: **45 requests, 45 responses, 90 Claude judgments;
74 valid and 16 invalid**. Invalid formatting remains invalid rather than
becoming a score of zero.

## Files

| Location | Contents |
|---|---|
| `tokenify_pilot/` | Historical generation, job export, and Claude validation |
| `tokenify_analysis/` | Workbook statistics, Qwen audit, and ExpertQA reference review |
| `data/pilot_v1/` | Original sanitized requests, responses, judgments, cues, and selection indices |
| `prompts/rubric_v1.txt` | Unchanged historical evaluator instructions |
| [Olmo SFT generation templates and settings](docs/olmo_sft_generation.md) | C0–C3, two-turn C1, and the archived generation settings |
| [November 19 Qwen preflight prompt](prompts/qwen_preflight_20261119.txt) | Exact prompt executed in the November 23 preflight |
| [`prompts/qwen_review_clarified_v2.txt`](prompts/qwen_review_clarified_v2.txt) | Frozen Qwen prompt for the 120-pair format-check scoring jobs |
| `scripts/prepare_resources.py` | Explicit download and verification of public analysis resources |
| `tests/` | Portable tests and a separate workbook-integration suite |
| `docs/historical_pilot.rst` | Historical generation settings, provider commands, and provenance |

`inputs/`, `outputs/`, `runs/`, downloaded caches, environments, and credentials
are excluded from Git. `FILE_SHA256.json` records hashes of the published files.

## Analyze the Box workbooks

Place current copies of these three files in a local `inputs/` directory:

- `Tokenify_analysis_plan.xlsx`
- `Tokenify_blind_review_SIMPLE.xlsx`
- `Qwen_pilot_run_records.zip` (from Box's `03_Qwen_judge_pilot` folder)

Then run:

```sh
python -m unittest tests.integration_workbooks -v
python -m tokenify_analysis.metrics
python -m tokenify_analysis.judge_audit
python -m tokenify_analysis.expertqa_reference_prep
```

Outputs go to `outputs/metrics`, `outputs/judge_audit`, and `outputs/expertqa`.
Each command supports `--help` for explicit input and output paths. Scripts read
the workbooks without changing them. The integration tests require the Box
inputs; the default portable suite does not.

The November 4 workbook snapshot contains **45 term answers and 30 ExpertQA
answers**. Statistics describe those workbook transcriptions. Suspected page
numbers and truncated question cells are retained and flagged. Flesch–Kincaid
grade uses textstat 0.7.13 in English without rounding; ARI is secondary.

The ExpertQA review matches nine questions to the pinned expert-revised answers,
retains released author IDs, and reads recorded labels and notes directly from
the workbook. Earlier pilot recommendations remain distinct from those labels.
The source-match guards reject changed prompts or responses rather than reusing
an old annotation.

The archived November 1 Qwen run has **43/54 target-order agreement (79.6%)**.
It fails the planned 90% threshold. Agreement on the filtered order-consistent
subset does not validate the judge. Use the package audit below for revised
runs that identify meanings by field name.

## Audit a field-identifier judge rerun

Keep the original input workbook that matches the run's recorded SHA-256 hash.
The current central workbook may contain newer J/K scores; it can be checked
separately without changing the frozen source.

```sh
python -m tokenify_analysis.run_package_audit \
  --package inputs/Qwen_run3_results_package.zip \
  --workbook inputs/Tokenify_blind_review_run3_input.xlsx \
  --score-workbook inputs/Tokenify_blind_review_SIMPLE.xlsx \
  --output-dir outputs/run3_audit
```

The command also accepts the extracted package directory. It verifies all 45
answers and 90 literal JSON outputs, both reference orders, source text,
normalized field identities, all 54 target scores, and the original human-label
sources. Declared summary statistics are checked against recomputed values.
Completed-run metadata must include the model, typed generation settings, job
counts, and valid input/script/source-workbook hashes. The source-workbook hash
may be recorded in the summary or run status. Missing provenance is rejected;
contradictory claims block the acceptance gate. J/K must contain literal scores,
and retries must follow a recorded invalid output or request failure.
It checks the packaged score workbook when present. `--score-workbook` is
optional when auditing the raw package alone.

Outputs are an audit JSON, target-score CSV, and normalized-judgment CSV. Full
choice-order agreement and target-score agreement are reported separately.
The numerical rule requires 49/54 matching target scores and, conservatively,
both all-row kappas at least 0.6. The filtered-subset kappa is descriptive only.
Raw rerun files and human-label workbooks stay in Box, outside Git.

For Run 4, add `--withhold-student-context` and use its frozen input workbook.
This explicitly requires the context to be absent from every call payload;
answer and reference matching remains exact. If the package includes the
original `jobs.jsonl`, its input hash, complete job identities, messages, and
schemas are checked against the saved calls. A packaged Run 4 score workbook
is also verified. Numerical acceptance on a tuned pilot does not replace the
later independent full-output validation.

## Verify the November 23 v2 raw calls

Xinyi Jiang ran the November 23 Qwen v2 judging batch with the [frozen November 19 prompt](prompts/qwen_preflight_20261119.txt). James Fu's November 29 audit independently reproduced **90/90 valid outputs**,
**54/54 target-score agreement across definition orders**, and **Cohen's kappa
0.8891928864569083 in each order** against all 54 frozen human target labels.
It checked the individual raw responses, exact saved requests, prompt and job
hashes, and run settings. All three binary errors are false positives on parallel
meaning lists. Full choice-label agreement is 44/45; mention flags differ on
three answers. These are development-pilot results, not held-out validation.

With Python 3.12, download the original package from Box and run:

```sh
python scripts/audit_raw_v2.py \
  --archive inputs/Tokenify_v2_Preflight_20261123.zip \
  --workbook inputs/Tokenify_blind_review_SIMPLE.xlsx \
  --out outputs/v2_raw_audit
```

This standard-library script reads the source files without modifying them and
makes no model calls. The workbook argument is optional; when supplied, it also
checks that the current human-label columns still match the frozen run input.
Outputs include an audit JSON, exact target-score CSV, raw-file checksums, and
a short interpretation. The script is deliberately pinned to the executed
November 19 prompt and November 23 run rather than treating any new prompt as
already validated. Run normally, without Python's `-O` option, so its integrity
checks remain active. Raw responses and reviewer workbooks stay in Box.

The separate 200-response validation check, including choice and mention labels,
is pending. Use the [version table](#judge-versions-and-evidence) to identify
which conclusions are supported by the November 23 preflight.

## Prepare full-run analysis

The RQ1–RQ3 tools analyze the frozen Olmo SFT response versions and a matching
judgment export. Full-generation and judge outputs are held in the team archive.
Term semantic scoring is complete as of December 6; independent validation remains incomplete. The [input contract and
commands](docs/full_run_analysis.md) describe how these files preserve response
IDs, term/context identities, reference orders, ExpertQA author IDs, and
first/repeated-run metadata.

```sh
python -m tokenify_analysis.full_run --input inputs/full_responses.jsonl \
  --judgments inputs/full_judgments.jsonl --compute-text-metrics \
  --output-dir outputs/full_analysis --bootstrap 10000 --seed 42
```

Check the pilot rerun without changing the workbook:

```sh
python -m tokenify_analysis.rerun_check \
  --workbook inputs/Tokenify_blind_review_SIMPLE.xlsx \
  --archive inputs/Qwen_pilot_run_records.zip --output-dir outputs/rerun_check
```

Optional `--run-id` and `--prompt-sha256` record operator-supplied metadata;
they do not verify the raw run. The package reports when current workbook
columns still match the archived run.

## Historical generation and judging

Xinyi Jiang ran the original GPT pilot generation. Kaycie Barron provided a
second, blinded human coding pass, and James Fu contributed adjudication.

Export the original judge jobs without an API call:

```sh
python -m tokenify_pilot export-judge --out runs/judge_jobs.jsonl
```

Generation and legacy judging preview their configuration by default. Live calls
require `--execute` and an API key set in your local environment. Keep keys out
of files committed to Git. The original `python run.py ...` commands still work.
See [the historical pilot guide](docs/historical_pilot.rst) for provider commands
and archived settings. The historical cues and rubric are not the revised full-run
protocol.

## Independent validation

The main analysis uses Olmo 3 7B Instruct SFT. The first 50 term responses
were drawn by cue condition and field pair, and both sheets were submitted.
One sheet used AI-drafted labels followed by human review. The adjudicated
labels are an exploratory reference. Original sheet agreement was 35/50
(kappa 0.58); judge-reference agreement was 35/50 in AB and 31/50 in BA
(kappa approximately 0.61 and 0.51). Fresh independent coding of 200 responses
remains planned. Full term scoring is complete; ExpertQA factual scoring and
its separate validation remain incomplete.

The team agreed to use replacement v2 on December 3 after the original packet
was checked against the saved reviewed-term exclusions. The agreed packet keeps
14 C0, 18 C1, and 18 C2 responses across 18 condition-by-field-pair strata, drawn
with seed 42 from 1,679 eligible finalized SFT term responses. Its source key,
selection probabilities, and design weights stay in the team archive. Do not
mix coding sheets from the original packet and replacement v2.

The [original-sheet checker](docs/validation_50_audit.md) checks the frozen
packet, coding completeness, and denominators before calculating agreement.
Missing human labels remain unavailable; they are never filled from the judge
or treated as zero. Keep both original coder sheets before adjudication. Judge
comparisons use a separately supplied adjudicated sheet and report each
reference order independently.

The [December 2 matched-format update](docs/format_check_20261202.md) records
the completed 120-case Olmo SFT check, its aggregate response-length results,
and commands to reproduce the audit, double-order scoring inputs, and blind sample. The [November 27 guide](docs/validation_nov27.md) describes the
earlier label-stratified plan and the capped-response follow-up.

ExpertQA and the pronunciation dictionary retain their source terms. Download
provenance and the dictionary's redistribution notice are kept under
`tokenify_analysis/_support`; this repository does not replace their licenses.

