"""Exploratory inference for the verified 120 format pairs (60 term clusters).

Primary estimand: mean paired token difference, averaging both fields within term.
The reported pairwise median is a different estimand; its CI resamples whole terms.
No rubric labels are used in this length analysis.
"""
from pathlib import Path
import csv
import hashlib
import json
import shutil
import numpy as np
from scipy import stats
import scipy

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
SOURCE = ROOT / 'data/summary/semantic_20261206/paired_length.csv'
SEED = 42
B = 10000
PERMUTATIONS = 99999


def holm(pvalues):
    p = np.asarray(pvalues, dtype=float)
    order = np.argsort(p)
    adjusted = np.empty(len(p))
    adjusted[order] = np.minimum(1, np.maximum.accumulate(
        p[order] * (len(p) - np.arange(len(p)))))
    return adjusted.tolist()


def median_cluster_ci(values, seed):
    rng = np.random.default_rng(seed)
    distribution = []
    for _ in range(B // 500):
        indices = rng.integers(0, len(values), size=(500, len(values)))
        draw = values[indices].reshape(500, -1)
        distribution.extend(np.nanmedian(draw, axis=1).tolist())
    return np.quantile(distribution, [.025, .975]).tolist()


def main():
    import argparse
    global SOURCE, OUT
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=SOURCE)
    parser.add_argument('--out', type=Path, required=True)
    args=parser.parse_args(); SOURCE=args.input.resolve(); OUT=args.out.resolve()
    OUT.mkdir(parents=True,exist_ok=True)
    rows = list(csv.DictReader(SOURCE.open()))
    terms = sorted({r['term_id'] for r in rows})
    assert len(rows) == 120 and len(terms) == 60
    assert len({(r['term_id'], r['cue_field']) for r in rows}) == 120
    ordered = [sorted([r for r in rows if r['term_id'] == t],
                      key=lambda r: r['cue_field']) for t in terms]
    assert all(len(r) == 2 for r in ordered)
    results = []
    term_rows = []
    for index, (name, later, earlier) in enumerate([
            ('format', 'c1_two_turn', 'c1_original'),
            ('wording', 'c2_original', 'c1_two_turn')]):
        delta = np.array([[int(r[later+'_tokens']) - int(r[earlier+'_tokens'])
                           for r in group] for group in ordered], dtype=float)
        natural = np.array([[r[later+'_finish_reason'] == r[earlier+'_finish_reason'] == 'stop'
                             for r in group] for group in ordered])
        term_means = delta.mean(axis=1)
        assert np.isclose(term_means.mean(), delta.mean())
        test = stats.ttest_1samp(term_means, popmean=0)
        ci = test.confidence_interval(confidence_level=.95)
        permutation = stats.permutation_test(
            (term_means,), lambda x, axis: np.mean(x, axis=axis),
            permutation_type='samples', alternative='two-sided',
            n_resamples=PERMUTATIONS, batch=1000, vectorized=True,
            rng=np.random.default_rng(SEED + index))
        # Verify the one-sample difference test equals a paired test on arm means.
        a = np.array([[int(r[later+'_tokens']) for r in g] for g in ordered]).mean(axis=1)
        b = np.array([[int(r[earlier+'_tokens']) for r in g] for g in ordered]).mean(axis=1)
        paired = stats.ttest_rel(a, b)
        assert np.isclose(test.statistic, paired.statistic)
        assert np.isclose(test.pvalue, paired.pvalue, atol=0)
        result = {
            'contrast': name, 'direction': later+' minus '+earlier,
            'n_pairs': 120, 'n_terms': 60,
            'mean_delta_tokens': float(delta.mean()),
            'mean_ci95_t': [float(ci.low), float(ci.high)],
            'median_pair_delta_tokens': float(np.median(delta)),
            'median_ci95_term_bootstrap': median_cluster_ci(delta, SEED + index),
            'shorter_pairs': int(np.sum(delta < 0)),
            'tied_pairs': int(np.sum(delta == 0)),
            'longer_pairs': int(np.sum(delta > 0)),
            't': float(test.statistic), 'df': 59, 'p_t_two_sided': float(test.pvalue),
            'p_sign_flip_two_sided': float(permutation.pvalue),
            'natural_stop_sensitivity': {
                'n_pairs': int(natural.sum()),
                'n_terms': int(np.any(natural, axis=1).sum()),
                'median_pair_delta_tokens': float(np.median(delta[natural])),
                'median_ci95_term_bootstrap': median_cluster_ci(
                    np.where(natural, delta, np.nan), SEED + 100 + index),
                'mean_pair_delta_tokens': float(delta[natural].mean()),
            },
        }
        assert result['median_pair_delta_tokens'] == [-182.5, -14][index]
        assert result['natural_stop_sensitivity']['n_pairs'] == [116, 117][index]
        results.append(result)
        for t, ds in zip(terms, delta, strict=True):
            term_rows.append({'contrast': name, 'term_id': t,
                              'field_1_delta': ds[0], 'field_2_delta': ds[1],
                              'term_mean_delta': float(ds.mean())})
    for key, adjusted_key in [('p_t_two_sided', 'p_t_holm_two_contrasts'),
                              ('p_sign_flip_two_sided', 'p_sign_flip_holm_two_contrasts')]:
        for row, adjusted in zip(results, holm([r[key] for r in results]), strict=True):
            row[adjusted_key] = adjusted
    metadata = {
        'analysis_status': 'exploratory; specified after descriptive results were inspected',
        'source_sha256': hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        'seed': SEED, 'bootstrap_replicates': B, 'sign_flip_resamples': PERMUTATIONS,
        'numpy_version': np.__version__, 'scipy_version': scipy.__version__,
        'mean_test_unit': '60 term means, retaining both paired field contrasts per term',
        'median_ci_unit': 'resample 60 terms with replacement, retaining all available fields',
        'multiplicity': 'Holm across the two primary format/wording contrasts, separately per test method',
        'limitations': 'Conditional on curated terms and the fixed checkpoint/templates. One deterministic generation per prompt. Sign flipping assumes exchangeable contrast signs under the null; no randomized assignment or population-sampling claim. Format also changes the acknowledgment. Length is not semantic accuracy.',
    }
    (OUT/'format_inference.json').write_text(json.dumps({'metadata': metadata, 'comparisons': results}, indent=2)+'\n')
    with (OUT/'term_length_differences.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(term_rows[0])); writer.writeheader(); writer.writerows(term_rows)
    shutil.copyfile(SOURCE, OUT/'paired_length.csv')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
