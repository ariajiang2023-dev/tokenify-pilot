# Exploratory follow-up plan, fixed before new computation

This plan is recorded after inspection of the main descriptive results and is not a preregistration. Preserve the frozen judge prompt, original complete-coverage analysis, source versions, and all outputs. Do not select among the following analyses based on favorable results.

## Full-term sensitivity analyses

Primary outcome: chosen target meaning. Secondary descriptive outcome: multiple distinct meanings. Include all 60 terms and weight terms equally. C0 assesses the same response against A and B, averaging both; C1/C2 assess the cued target. A single C0 label cannot choose both A and B.

Report every specification:
1. AB and BA separately, full coverage, including rates and C1-C0/C2-C0 differences.
2. Matched-cell exclusion: retain a target/context cell only when both its C0 response and its cued response have identical complete choice labels across orders. Average paired differences within term, then equally across retained terms. Report retained cells, unique response counts, and term counts for each contrast. This estimates a selected subset, not the full pool.
3. Observed-label sensitivity: for each conflicting response, allow either its observed AB or BA label. Optimize each contrast over whole-response labels, keeping both C0 target assessments tied to that label; keep order-consistent labels fixed. These are conditional judge-label ranges, not bounds on true meanings.
4. Conservative sensitivity: allow any canonical choice (A, B, multiple, other, no_answer) for a conflicting response, retaining the same whole-response constraint. Keep order-consistent labels fixed. Report alongside specification 3, not instead of it.

No additional significance tests are planned for these ranges. They do not account for errors shared across orders.

Conflict composition: report full AB-by-BA choice cross-tabulations, counts and rates by condition, the proportion of conflicts involving multiple, and the AB and BA multiple rates in all responses. Also report conflicts within the union of responses labeled multiple in either order and within its complement. The union is an order-derived grouping, not human ground truth.

## Format-check semantic scoring

Use the original 512-token responses from the verified format archive and matched comparator package: original C1, reformatted two-turn C1, original C2, each with 120 responses (60 bare terms x two target fields). Do not substitute a later extended rerun.

Reuse an existing judgment only if exact answer text, reference definitions and their order, judge prompt, model and inference parameters match. Record source response IDs and SHA256 hashes. Run both orders for unmatched texts using the existing frozen local Qwen configuration: qwen3.5:9b-q4_K_M, temperature 0, seed 42, num_ctx 8192, num_predict 200, think false, two workers. Preserve existing validation and at most three attempts for invalid outputs. Never retry based on agreement. Save each raw attempt. Leave model installed.

Primary outcome: indicator that choice equals cued reference field. Contrasts: two-turn C1 minus original C1; original C2 minus two-turn C1. Report AB and BA separately, paired rates, 0-to-1 and 1-to-0 changes, and response-level order conflicts for each arm. Average both field-level differences within term, then equally across 60 terms. Compute marginal percentile 95% CIs with 10,000 whole-term bootstrap draws, seeds 20261206 through 20261209 in format AB, format BA, wording AB, wording BA order. No new p values. These intervals are exploratory and assumption-dependent for the curated term set.

Secondary checks: report multiple rates and paired differences in each order; repeat chosen-target contrasts excluding any pair with a capped answer (expected 116 format pairs and 117 wording pairs), retaining all available fields within each term and reporting pair/term counts. Incomplete or invalid judgments are missing, never imputed. Report denominators and failures explicitly. Do not choose the more favorable reference order. These analyses concern judge labels, not independently verified meanings.

## Reporting and version control

Keep a compiled submission-ready manuscript before integrating follow-up results. Preserve the required Overleaf edit-link footnote, collaborator contributions, original labels, and AI-use disclosure. Main text remains within eight pages. Independent human validation and ExpertQA factual scoring remain incomplete unless separately verified.
