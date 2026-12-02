"""Reproduce the first 50 blind Olmo SFT term responses sampled on December 2."""

import argparse
import csv
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from random import Random


def load_rows(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def draw(source, manifest, reviews):
    if not __debug__:
        raise RuntimeError('Run without -O so integrity checks remain enabled.')
    rows = [r for r in load_rows(source) if r['set'] == 'terms']
    assert len(rows) == len({r['id'] for r in rows}) == len({r['response_id'] for r in rows}) == 1800
    assert all(r['approved'] and r['split'] == 'main' and r['response_phase'] == 'first'
               and r['repeat_index'] == 0 and r['model'] == 'allenai/Olmo-3-7B-Instruct-SFT' for r in rows)
    blocked = json.loads(manifest.read_text(encoding='utf-8'))
    reviewed_jobs = {r['job_id'] for r in load_rows(reviews)}
    pilot_ids = set(blocked['response_ids'])
    pilot_terms = {' '.join(name.casefold().split()) for name in blocked['term_names']}
    pilot_term_ids = set(blocked['term_ids'])
    exclusions = Counter()
    strata = defaultdict(list)
    for row in rows:
        if ' '.join(row['term'].casefold().split()) in pilot_terms or row['term_id'] in pilot_term_ids or row['response_id'] in pilot_ids:
            exclusions['frozen_pilot_manifest'] += 1
        elif row['id'] in reviewed_jobs:
            exclusions['previously_reviewed_job'] += 1
        elif row['truncated'] or row['finish_reason'] != 'stop' or row['completion_status'] != 'ok' or not row['response_text'].strip():
            exclusions['incomplete_generation'] += 1
        else:
            fields = tuple(sorted((row['field_a'], row['field_b'])))
            assert row['condition'] in {'C0', 'C1', 'C2'} and all(row[k].strip() for k in ('reference_a', 'reference_b', 'question'))
            strata[(row['condition'], *fields)].append(row)

    seed, n = 42, 50
    keys = sorted(strata)
    assert len(keys) == 18 and all(len(strata[key]) >= 2 for key in keys)
    remaining = n - 2 * len(keys)
    capacity = sum(len(strata[key]) - 2 for key in keys)
    quotas = {key: remaining * (len(strata[key]) - 2) for key in keys}
    allocation = {key: 2 + quotas[key] // capacity for key in keys}
    rng = Random(seed)
    ties = {key: rng.random() for key in keys}
    for key in sorted(keys, key=lambda k: (-(quotas[k] % capacity), ties[k]))[:n - sum(allocation.values())]:
        allocation[key] += 1
    selected = []
    for key in keys:
        selected.extend((key, row) for row in rng.sample(sorted(strata[key], key=lambda r: r['id']), allocation[key]))
    rng.shuffle(selected)

    blind, private = [], []
    for number, (key, row) in enumerate(selected, 1):
        sample_id = f'SFT50-{number:03d}'
        blind.append([sample_id, row['question'], row['reference_a'], row['reference_b'], row['response_text'],
                      None, None, None, None, None])
        private.append([sample_id, row['id'], row['response_id'], row['original_response_id'], row['request_id'],
                        row['item_id'], row['term_id'], row['condition'], key[1], key[2], row['cue_field'],
                        row['target'], len(strata[key]), allocation[key]])
    assert len(blind) == len(private) == len({r[1] for r in private}) == n
    assert len({tuple(r[7:10]) for r in private}) == 18
    data = dict(blind=blind, private=private,
                strata=[[k[0], k[1], k[2], len(strata[k]), allocation[k]] for k in keys],
                provenance=[['Seed', seed], ['Sample size', n], ['Eligible Olmo SFT term responses', capacity + 2 * len(keys)],
                            ['Sampling', 'Two per stratum, then proportional to remaining eligible rows by largest remainder. Seeded tie break and final shuffle.'],
                            ['Conditions', 'C0, C1 and C2 in the main generation run.'],
                            ['Excluded responses', json.dumps(dict(exclusions), sort_keys=True)],
                            ['Source file', str(source)], ['Source SHA-256', digest(source)],
                            ['Pilot exclusion SHA-256', digest(manifest)], ['Prior review SHA-256', digest(reviews)]])
    return data


BLIND_COLUMNS = (
    'sample_id', 'question', 'reference_a', 'reference_b', 'response_text',
    'human_meaning', 'human_mentioned_a', 'human_mentioned_b',
    'human_asked_clarification', 'human_notes',
)
PRIVATE_COLUMNS = (
    'sample_id', 'job_id', 'response_id', 'original_response_id', 'request_id',
    'item_id', 'term_id', 'condition', 'field_1', 'field_2', 'cue_field',
    'target', 'stratum_available', 'stratum_sampled',
)
STRATA_COLUMNS = ('condition', 'field_1', 'field_2', 'eligible', 'sampled')


def write_csv(path, headers, rows):
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--responses', type=Path, required=True, help='Selected main-run response versions')
    parser.add_argument('--exclusions', type=Path, required=True, help='Frozen development exclusion manifest')
    parser.add_argument('--reviews', type=Path, required=True, help='Prior human review JSONL')
    parser.add_argument('--output-dir', type=Path, required=True, help='New private output directory')
    args = parser.parse_args()
    sample = draw(args.responses, args.exclusions, args.reviews)
    args.output_dir.mkdir(parents=True, exist_ok=False, mode=0o700)
    blinded = args.output_dir / 'blinded'
    private = args.output_dir / 'private'
    blinded.mkdir()
    private.mkdir()
    write_csv(blinded / 'coding_sheet.csv', BLIND_COLUMNS, sample['blind'])
    write_csv(private / 'sample_key.csv', PRIVATE_COLUMNS, sample['private'])
    write_csv(private / 'allocation.csv', STRATA_COLUMNS, sample['strata'])
    (private / 'metadata.json').write_text(
        json.dumps(dict(sample['provenance']), ensure_ascii=False, indent=2) + '\n', encoding='utf-8'
    )
    print('Wrote 50 blind coding rows and a separate private sample key.')


if __name__ == '__main__':
    main()
