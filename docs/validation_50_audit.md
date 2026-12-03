# Independent coding audit for the agreed 50-response sample

This tool reads the two original coding workbooks without changing them. It
joins every sample ID, question, reference and full response to the trusted
agreed v2 master, checks the private sample key and response hashes, and reports
numeric agreement only. It does not generate, suggest, replace or impute labels.

The scope is the agreed final-version Olmo SFT **term** sample. It does not
validate ExpertQA, other models or the full study. The frozen master and private
key are trusted inputs: retain their approved package and hashes. The tool
checks their consistency, not the underlying corpus-exclusion process again.

## Human coding

Use Python 3.12 or later and the repository's pinned openpyxl dependency.
Keep original coder files separate. Both coders must complete all four fields
F:I on all 50 rows: meaning, mentioned A, mentioned B and asked clarification.
Notes are optional and are never included in the report. Blank or invalid
labels remain unavailable. A missing row, wrong order, changed source text,
duplicate ID, changed response version or inconsistent N/n key fails the audit.

```sh
python -m tokenify_analysis.validation_50_audit \
  --master inputs/Tokenify_Blind_Coding_50_v2.xlsx \
  --master-sha256 412d6222c65cd39e98596408039c5ebe9dd061a06d9e5be11bb264e7198a5c12 \
  --sample-key private/sample_key.json \
  --coder-1 private/James_original.xlsx \
  --coder-2 private/Kaycie_original.xlsx \
  --out private/audit_50.json
```

The optional master hash strengthens version checking. Results contain input
hashes, completion counts and aggregate statistics. Individual labels, notes,
source answers and private key records are not printed or exported. Inputs are
hashed again after reading. Existing outputs are not overwritten.

For complete double coding, each field receives unweighted raw agreement and
nominal Cohen's kappa, plus inverse-probability **case-weighted** estimates using
N/n from the approved condition-by-field-pair key. These are not ordinal
category-distance weights. Constant matching margins make kappa undefined;
agreement can still be 1. Missing labels are never turned into zero.

No confidence intervals, power calculation or sample-size adequacy claim is
implemented. No reliability threshold is declared passed automatically. Unequal
sampling weights estimate only the population represented by the recorded key.

## Judge comparison after adjudication

Supply a separate, genuinely adjudicated workbook with the same source rows.
Neither original coder is used alone as the gold standard. Independent double
coding must be complete before a judge comparison is reported.

```sh
python -m tokenify_analysis.validation_50_audit \
  --master inputs/Tokenify_Blind_Coding_50_v2.xlsx \
  --sample-key private/sample_key.json \
  --coder-1 private/James_original.xlsx \
  --coder-2 private/Kaycie_original.xlsx \
  --adjudicated private/adjudicated.xlsx \
  --judge-ab private/judge_AB_normalized.csv \
  --judge-ba private/judge_BA_normalized.csv \
  --out private/audit_50_with_judge.json
```

Each judge CSV must contain exactly these columns, all 50 IDs in master order:

```text
sample_id,choice,mentioned_a,mentioned_b,asked_clarification
```

Choices are A, B, multiple, other or no_answer. Flags are 0/1. **A/B always refer
to the fixed reference columns in the master**, not first/second presentation
position. Normalize each reference order explicitly before calling the tool.
The tool does not infer a label mapping, verify raw judge prompt provenance or
turn missing fields into predictions. Keep that provenance audit separate.

Each supplied order is compared with adjudicated labels independently. A
list-as-choice error is human gold `multiple` with judge A, B or `other` (one
meaning selected); its numerator, human-multiple denominator and unweighted/IPW
rates are reported. A separate A/B numerator identifies reference-meaning
selections. With no gold `multiple` records, the rate is unavailable. This is not
automatically an RQ1 false target: the selected A/B meaning may not be the cued
target. That calculation needs a separate explicit frozen target mapping.

Exit code 0 means the requested complete-label comparisons could be computed,
not that the judge passed validation. Exit code 2 means an input, coding or
requested judge comparison is unavailable. The JSON records the specific reason.

## Verification

```sh
python -m unittest tests.test_validation_50_audit -v
```

Tests use only tiny synthetic records and a mocked read-only workbook reader.
They cover known kappa values, unequal case weights, incomplete coding,
undefined kappa, invalid labels, missing/duplicate/reordered rows, wrong text
and response hashes, strict judge CSVs, and the separate-adjudication requirement.
No real human coding values are test fixtures or expected answers.
