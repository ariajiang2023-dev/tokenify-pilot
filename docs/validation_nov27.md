# Historical validation and generation plan (November 27)

For the current Olmo SFT term-validation workflow, use the [December 2 update](format_check_20261202.md).
It documents the completed format check and the commands used for the actual
first-50 draw, which was stratified by cue condition and field pair. The
November 27 plan below used predicted labels among its strata.

Course feedback supported 200 responses as a starting size. The November 27
plan proposed stratifying by predicted label, model, cue condition and dataset.
Two coders will work independently on the first 50 before continuing.

## Draw the sample

Use the final response versions and full judge outputs. The current Box copy
contains one Olmo SFT batch without its full judge labels, so it is not the
complete sampling frame. No final sample has been drawn.

Fill `inputs/validation_freeze.json` with the exact model IDs, response-file
hash, judge-prompt hash and agreed policy for any responses still unfinished.
Set the two readiness flags only after those inputs are frozen. Then run:

```sh
python -m tokenify_analysis.validation_lucy \
  --input inputs/full_responses_scored.jsonl \
  --exclude-manifest inputs/Validation_development_exclusions_v3.json \
  --freeze-manifest inputs/validation_freeze.json \
  --n 200 --first-n 50 --seed 42 --output-dir outputs/validation_200
```

The sampler uses model × cue condition × dataset × predicted-label strata.
For terms, the label is the meaning selected by both reference orders, with a
separate `order_conflict` category. For ExpertQA, it is correct or incorrect.
Missing judgments block the draw. Each nonempty stratum gets at least one
response; remaining places are proportional to population size. If there are
more strata than places, the command stops rather than silently omitting cells.
The analyst's key records inclusion probabilities and inverse-probability
weights. Use those weights for population estimates and account for repeated
terms/authors in uncertainty estimates.

The first 50 are randomly chosen from the frozen sample with coverage of each
dataset/label category, then shuffled. The remaining 150 are shuffled too.
Give each coder only their own files under `blinded/first_50/`. Keep `private/`
away from coders. Model names, cue labels, original IDs and judge labels are
absent from the coding files. Every coding field starts blank.

All 200 responses are for validation. They are not a 100/100 prompt-tuning
split. Keep the prompt fixed; a later rule change needs a documented decision
and fresh independent validation.

## Check the first 50

```sh
python -m tokenify_analysis.validation_checkpoint \
  --key outputs/validation_200/private/sample_key.csv \
  --coder-1 completed/coder_1.csv --coder-2 completed/coder_2.csv \
  --output outputs/checkpoint_50.json
```

The checkpoint reports missing labels, coder agreement, contingency tables,
kappa, descriptive agreement intervals and cases where a coder calls an answer
`multiple` but the judge credits the target. It compares the judge with agreed
human labels separately; disputed labels still need adjudication.

Do not decide that 200 is sufficient merely because the first 50 look good.
Review label coverage and disagreements. For a sample-size calculation, first
choose the quantity being estimated and the desired precision, or the null and
alternative, significance level and power. An optional `--half-width` computes
an IID proportion-precision illustration and rounds up to a multiple of 50.
It is not a power calculation for kappa. The first batch's unequal sampling and
repeated item groups require a design-aware final calculation.

## Coding rules

Read the question, references and answer before entering a label. Work
independently, without the other coder's decisions or the judge outputs.

- Use `A`, `B`, `multiple`, `other`, or `no_answer` for the selected meaning.
- A list of parallel meanings is `multiple`, even if one is called most common.
- A developed main definition remains selected when a separate section briefly
  mentions other uses.
- Judge the meaning actually defined, not the field used for examples.
- Mark reference mentions separately from selection. A definition can be
  mentioned without being selected. Use `no_answer` only when no definition is
  supplied, not merely because neither reference fits.
- For ExpertQA, enter correctness as 1 or 0 against the reference answer.

## Matched-format check and capped responses

`outputs/Nov27_setup/C1_two_turn_120_jobs.jsonl` contains the agreed 120 extra
requests: each of the 60 bare terms with the two field cues. The direct wording
is placed in the existing two-turn format, with the same fixed acknowledgment.
Run it with the same checkpoint and decoding settings as its matched original
C1 answers. Keep these supplementary outputs separate from the main 3,042 rows.
The comparison holds wording fixed while changing format; it does not repair
the original C1/C2 confound retroactively.

The cap queue contains only the two responses still unfinished in the supplied
snapshot. Run `cap_resamples` after each attempt, supplying all earlier retry
response files. It emits only the next required jobs, stops at the first
nonempty natural finish, and allows at most three resamples per original job.
Keep every attempt and its exact checkpoint, revision, decoding settings and
token limit. Never choose a replacement by its judge score or content quality.
Repeated greedy decoding is not guaranteed to produce a different answer.

```sh
python -m tokenify_analysis.cap_resamples \
  --jobs outputs/Nov27_setup/generation_jobs_3042.jsonl \
  --register outputs/Nov27_setup/capped_response_register.json \
  --output-dir outputs/cap_retry_1
# After that run, add --attempts path/to/retry_1/responses.jsonl and use a new
# output directory. Include every earlier --attempts file for later rounds.
```

Use the extended/retry response versions for the primary data. Preserve the
original 512-token files as an audit trail and optional sensitivity check;
512 was the requested output budget, not the model's context limit. Keep any
residual-cap decision explicit before freezing the validation frame.
