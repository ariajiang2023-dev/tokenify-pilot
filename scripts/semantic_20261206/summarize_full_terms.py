"""Join completed two-order term scores and run the team's RQ1/RQ3 analysis."""
import argparse
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import statistics
import sys
from collections import Counter

# The archived integration snapshot is required to reproduce the executed analysis.
# Parse paths separately so the original --check-inputs interface remains available.
paths=argparse.ArgumentParser(add_help=False)
paths.add_argument('--workspace',type=Path,required=True)
paths.add_argument('--out',type=Path,required=True)
location,remaining=paths.parse_known_args()
sys.argv=[sys.argv[0],*remaining]
OUTPUTS=location.workspace.resolve()/'outputs'
RUN=OUTPUTS/'Ollama_Tokenify_Full_Terms_AB_BA'
SOURCE=OUTPUTS/'sft_review_update_20261115/responses_primary_extended.jsonl'
TEAM_ANALYSIS=OUTPUTS/'final_run_20261113/analysis_integration'
sys.path.insert(0, str(TEAM_ANALYSIS))
from tokenify_analysis import full_run, full_run_io


def digest(data):
    return hashlib.sha256(data).hexdigest()


def paired_test_without_scipy(baseline, cued):
    """Two-sided Student t tail via the angular transform and Simpson's rule."""
    differences = [b - a for a, b in zip(baseline, cued, strict=True)]
    n = len(differences)
    if n < 2:
        return None, None, 'fewer_than_two_terms'
    mean = statistics.mean(differences)
    variance = statistics.variance(differences)
    if variance == 0:
        return ((0.0, 1.0, 'identical_zero_differences') if mean == 0 else
                (None, 0.0, 'constant_nonzero_difference_t_infinite'))
    t = mean / math.sqrt(variance / n)
    steps = 4096
    upper = math.pi / 2

    def integral(lower):
        h = (upper - lower) / steps
        integrand = lambda v: math.cos(v) ** (n - 2)
        middle = math.fsum((4 if i % 2 else 2) * integrand(lower + i * h)
                           for i in range(1, steps))
        return h * (integrand(lower) + middle + integrand(upper)) / 3

    p = integral(math.atan(abs(t) / math.sqrt(n - 1))) / integral(0)
    return t, p, 'available_student_t_numerical_integral'


def expected_inputs(records, path):
    jobs = {}
    for line in path.read_bytes().splitlines():
        job = json.loads(line)
        rid, order = job['response_id'], job['order']
        assert order in {'AB', 'BA'} and (rid, order) not in jobs
        source = records[rid]
        message = json.loads(job['messages'][1]['content'])
        expected = [{'id': source['field_a'], 'definition': source['reference_a']},
                    {'id': source['field_b'], 'definition': source['reference_b']}]
        assert message['term'] == source['term'] and message['answer'] == source['response_text']
        assert message['references'] == (expected if order == 'AB' else expected[::-1])
        jobs[rid, order] = message
    assert set(jobs) == {(rid, order) for rid in records for order in ('AB', 'BA')}
    return jobs


def normalize_judgments(entries, records, jobs, complete):
    converted, seen = [], set()
    status_counts = Counter()
    for entry in entries:
        rid, order = entry['id'], entry['order']
        key = rid, order
        assert key in jobs and key not in seen and entry['prompt'] == jobs[key]
        seen.add(key)
        status = entry['status']
        assert status in {'ok', 'failed'}
        status_counts[order, status] += 1
        if status == 'failed':
            continue
        row = records[rid]
        selection = entry['result']
        mapping = {row['field_a']: 'A', row['field_b']: 'B'}
        assert set(selection['mentioned']) == set(mapping)
        assert all(type(x) is bool for x in selection['mentioned'].values())
        choice = mapping.get(selection['choice'], selection['choice'])
        assert choice in full_run_io.LABELS
        converted.append({'response_id': rid, 'order': order, 'selected': choice,
                          'mentioned': {mapping[k]: v for k, v in selection['mentioned'].items()}})
    if complete:
        assert seen == set(jobs), 'Do not summarize an unfinished run'
    return converted, status_counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check-inputs', action='store_true', help='Validate setup and current checkpoint files without generating results')
    args = parser.parse_args()
    raw = RUN / 'judgments'
    source_bytes = SOURCE.read_bytes()
    records = {r['response_id']: r for line in source_bytes.splitlines()
               if (r := json.loads(line))['set'] == 'terms'}
    assert len(records) == 1800
    assert Counter(r['condition'] for r in records.values()) == {'C0': 360, 'C1': 720, 'C2': 720}
    jobs_path = RUN / 'judge_jobs_3600_AB_BA.jsonl'
    jobs = expected_inputs(records, jobs_path)
    if args.check_inputs:
        entries = [json.loads(p.read_text()) for p in sorted(raw.glob('*_??.json'))]
        judgments, statuses = normalize_judgments(entries, records, jobs, complete=False)
        full_run_io.join_judgments(list(records.values()), judgments)
        print(json.dumps({'checked_expected_pairs': len(jobs), 'checked_current_calls': len(entries),
                          'status_counts': {f'{o}_{s}': n for (o, s), n in statuses.items()}}))
        return

    result_path = raw / 'results.json'
    run = json.loads(result_path.read_text())
    manifest = json.loads((raw / 'manifest.json').read_text())
    # A resumed scorer reconstructs its configuration without copying the
    # runtime/model metadata captured only when the manifest was first written.
    # Verify every execution setting and its fingerprint; allow only those two
    # metadata fields to be absent from results.json.
    config = run['config']
    assert all(manifest[k] == v for k, v in config.items())
    assert set(manifest) - set(config) <= {'runtime', 'model_details'}
    settings = {k: v for k, v in config.items()
                if k not in {'fingerprint', 'runtime', 'model_details'}}
    assert digest(json.dumps(settings, sort_keys=True).encode()) == manifest['fingerprint']
    assert manifest['input_sha256'] == digest(jobs_path.read_bytes())
    assert digest(manifest['system'].encode()) == 'a9faed400d3e5d7b176819cf581580abf3fef604b868cc9ce16345260b65c6c2'
    judgments, statuses = normalize_judgments(run['judgments'], records, jobs, complete=True)
    rows = full_run_io.join_judgments(list(records.values()), judgments)
    if importlib.util.find_spec('scipy') is None:
        full_run._paired_test = paired_test_without_scipy
    metadata = {'status_counts': {f'{o}_{s}': n for (o, s), n in statuses.items()},
                'source_sha256': digest(source_bytes),
                'judge_results_sha256': digest(result_path.read_bytes()),
                'interpretation': 'Full term-score analysis; independent human validation remains separate.',
                'clarification_status': 'No explicit clarification labels supplied; combined with no answer.'}
    uncapped = [r for r in rows if not r.get('truncated') and r.get('finish_reason') != 'length']
    output = location.out.resolve()
    output.mkdir(parents=True,exist_ok=True)
    for name, selected in [('primary', rows), ('without_capped', uncapped)]:
        computed = full_run.analyze(selected)
        for key, values in computed.items():
            if key == 'coverage':
                (output / f'{name}_coverage.json').write_text(json.dumps(values, indent=2)+'\n')
            elif key.startswith(('rq1_', 'rq3')) or key == 'rq3':
                full_run._write_csv(output / f'{name}_{key}.csv', values)
    (output / 'analysis_metadata.json').write_text(json.dumps(metadata, indent=2)+'\n')
    print(output)


if __name__ == '__main__':
    main()
