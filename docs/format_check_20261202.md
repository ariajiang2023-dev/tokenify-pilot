# Olmo SFT matched-format check

## Design and completed generation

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
verification. The [aggregate audit summary](../data/summary/olmo_sft_format_check_20261202.json)
records counts, caps and paired length statistics for both contrasts.

## Independent human validation

The first 50 responses were drawn from the frozen main Olmo SFT term batch
across 18 cue-condition × field-pair strata (14 C0, 18 C1, 18 C2). Two coders
will independently label the same shuffled responses. The planned target is
200 responses. A further 150 can be drawn with the same design if the rubric
and judge prompt stay fixed. If the first batch informs either revision, draw a
fresh independent sample. Report pre-adjudication human agreement, judge–human
agreement for each definition order, and the actual numerator and denominator
for parallel lists misclassified as a selected meaning. ExpertQA factual
scoring requires a separate validation procedure.

The team retains raw responses, judge inputs, and blind coding materials in
its project archive.
