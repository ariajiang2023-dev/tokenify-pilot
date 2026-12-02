# Tokenify: Discipline-Aware Adaptation in Language Models

A CS769 research project by Kaycie Barron, James Fu, and Xinyi Jiang. We
study how disciplinary cues affect which meaning a language model selects
for an ambiguous term and whether it preserves the core facts in unrelated
questions.

## Project status

- **Main generation:** Xinyi Jiang ran Olmo 3 7B Instruct SFT generation. The main batch has 3,042 retained responses.
- **Format check:** Xinyi Jiang ran the matched-format experiment. Response-length results are verified for 120 term-question and field-cue pairs. See the [results and reproduction commands](docs/format_check_20261202.md).
- **Human validation:** The first 50 Olmo SFT term responses have been drawn for blind coding. Target-meaning scores and independent agreement estimates await verification.

The repository includes sanitized pilot materials, analysis and audit tools,
and aggregate format-check results. The historical pilot human labels and
the current blind-coding materials are held in the team's project archive.

## Experiment provenance and contributions

- **Xinyi Jiang** developed the statistical analysis plan, prepared study inputs, ran the GPT pilot and the November 23 Qwen v2 judging batch, ran the Olmo SFT main generation and 120-pair format check, and prepared the archived outputs. Xinyi also drew the first 50 Olmo SFT term responses for blind coding.
- **Kaycie Barron** led the project and developed its framing, research questions, literature review, and proposal. Kaycie selected 20 terms and second-reviewed another 20, independently coded the pilot as the second reviewer, contributed to agreement analysis and review decisions, set up Google Cloud and Gemini, and drafted and revised the report and poster.
- **James Fu** contributed to experimental design, cue and term review, pilot adjudication, ExpertQA scoring, and validation planning. James integrated analysis and sampling code and independently audited archived judge and SFT outputs.

[The synthetic full-run example](data/examples/full_run_synthetic.jsonl) is a
software test fixture. The actual Olmo SFT outputs are in the team archive;
the [public format-check summary](docs/format_check_20261202.md) reports the
verified aggregate response-length results.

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

Use the fixed judge in both reference orders and review conflicts. The separate
200-response check, including choice and mention labels, is still pending.

## Prepare full-run analysis

The RQ1–RQ3 tools analyze the frozen Olmo SFT response versions and a matching
judgment export. Full-generation and judge outputs are held in the team archive.
Formal semantic results await scoring and verification. The [input contract and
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
have been drawn, stratified by cue condition and field pair, for independent
blind coding. The planned 200-response term validation and the full semantic
analysis await verified labels. ExpertQA factual scoring needs a separate
validation sample.

The [December 2 matched-format update](docs/format_check_20261202.md) records
the completed 120-case Olmo SFT check, its aggregate response-length results,
and commands to reproduce the audit, double-order scoring inputs, and blind sample. The [November 27 guide](docs/validation_nov27.md) describes the
earlier label-stratified plan and the capped-response follow-up.

ExpertQA and the pronunciation dictionary retain their source terms. Download
provenance and the dictionary's redistribution notice are kept under
`tokenify_analysis/_support`; this repository does not replace their licenses.
