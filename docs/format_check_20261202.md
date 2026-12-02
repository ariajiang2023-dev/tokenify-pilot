# Olmo SFT matched-format check

## Design and completed generation

The [generation templates and runtime settings](olmo_sft_generation.md) document
exactly what Olmo SFT received in each condition.

Xinyi Jiang ran the Olmo SFT matched-format experiment and prepared the verified
output archive. The original C1 and C2 comparators come from Xinyi's main SFT
generation batch at the original output cap.

The format check uses 60 bare ambiguous-term questions, each paired with its two
field cues. Original C1 places the explicit cue and question in one user turn.
Two-turn C1 preserves their wording and places the same assistant acknowledgment
used in C2 between the two user messages. Original C2 uses a coursework cue in
the same two-turn format. All three arms use a 512-token output cap. The newer
two-turn C1 batch contains 120 unique, nonempty outputs. The run exited with
code 0, with 117 natural stops and three outputs reaching the cap.

| Contrast (first minus second) | Pairs | Median paired difference in tokens | Shorter pairs | Pairs with two natural stops | Median difference among natural-stop pairs |
|---|---:|---:|---:|---:|---:|
| Two-turn C1 minus original C1 | 120 | −182.5 | 111 | 116 | −183 |
| Original C2 minus two-turn C1 | 120 | −14 | 76 | 117 | −13 |

These length results apply to the paired bare term questions and the Olmo 3 7B
Instruct SFT checkpoint. The format intervention combines the turn split and
assistant acknowledgment. Target-meaning selection awaits rubric scoring and
verification. The length audit reproduced these counts from the run archive
and paired comparator records. The [aggregate audit summary](../data/summary/olmo_sft_format_check_20261202.json)
records counts, caps and paired length statistics for both contrasts.

## Independent human validation

The first 50 responses were drawn from the frozen main Olmo SFT term batch
across 18 cue-condition × field-pair strata (14 C0, 18 C1, 18 C2). Two coders
(Kaycie Barron and James Fu) will independently label the same shuffled responses.
The planned target is 200 responses. An additional 150 are planned under the same
design if the rubric and judge prompt stay fixed. If the first batch informs
either revision, draw a fresh independent sample. The public script reproduces
the original 50 only; it does not draw the additional 150. Report pre-adjudication human agreement, judge–human
agreement for each definition order, and the actual numerator and denominator
for parallel lists misclassified as a selected meaning. ExpertQA factual
scoring requires a separate validation procedure.

The team retains raw responses, judge inputs, and blind coding materials in
its project archive.

## Reproduce the audit and the double-order scoring inputs

Use Python 3.12 and the team archive in Box. The format-check inputs and
archive path retain the December 1 setup date; the paired results were
completed and verified on December 2. The comparator ZIP contains the
original 512-token C1/C2 response records, pairing table and frozen run plan.
The raw directory must contain the original capped-at-512 per-job records, so
their API completion token counts can be checked against the saved responses.
Run without Python's `-O` option.

```sh
python scripts/audit_olmo_sft_format120.py \
  --generation inputs/Tokenify_Olmo_SFT_Format_Check_120_20261201.tar.gz \
  --comparators inputs/Tokenify_120_Format_Check_20261201.zip \
  --original-raw inputs/olmo_sft_original_512
```

The script verifies the archive and matched prompts, then prints the JSON
summary linked above. With the same arguments plus
`--judge-prompt prompts/qwen_review_clarified_v2.txt --judge-output outputs/format120_judge`,
it also reconstructs the 720 unscored jobs and the 360-row pairing key. The
[committed prompt](../prompts/qwen_review_clarified_v2.txt) is byte-identical
to the review-clarified v2 prompt in the team's format-check scoring package.
Its SHA-256 is checked before jobs are written. The separate November 23 raw-call
audit uses the [November 19 prompt](../prompts/qwen_preflight_20261119.txt)
saved with that earlier preflight run. The judge messages carry the
term, definitions and answer while condition and target labels are stored in
the separate pairing key. Preparing inputs makes no model calls.

## Reproduce the first 50 term responses

Use the same selected main-batch answer versions, development exclusion
manifest and prior review export used for the December 2 draw. This draw uses
the original `_v1` development exclusions together with the prior-review export.
The `_v3` exclusions belong to the earlier label-stratified workflow in the
[November 27 plan](validation_nov27.md).

```sh
python scripts/draw_olmo_sft_first50.py \
  --responses inputs/responses_primary_extended.jsonl \
  --exclusions inputs/Validation_development_exclusions_v1.json \
  --reviews inputs/human_review_annotations.jsonl \
  --output-dir outputs/validation_first50
```

The draw uses seed 42, two responses per nonempty stratum, and proportional
allocation of the remaining slots. It writes a blank coding CSV under
`blinded/` and the join key, allocation, and input hashes under `private/`.
Distribute only the blinded sheet. Import generated text columns as text when
opening the CSV in a spreadsheet. This script reproduces the first 50, with
the separate November 27 code retained for the earlier label-stratified plan.
