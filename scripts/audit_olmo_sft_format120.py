"""Audit the December 2 Olmo SFT format check from archived inputs."""

import argparse
import collections
import csv
import hashlib
import io
import json
import random
import statistics
import tarfile
import zipfile
from pathlib import Path


JUDGE_PROMPT_SHA256 = '6cee392078f1c0de6c0f2c53ca45ca78fefd605d9565d644295340bad77d9909'
ARM_NAMES = {'C1': 'C1_original', 'two_turn_C1': 'C1_two_turn', 'C2': 'C2_original'}


def jsonl(data):
    return [json.loads(line) for line in data.splitlines() if line.strip()]


def indexed(rows):
    result = {row['id']: row for row in rows}
    assert len(result) == len(rows), 'Duplicate job ID'
    return result


def inspect_response(row, record):
    status, finish = row['status'], row['finish_reason']
    assert (status, finish) in {('ok', 'stop'), ('truncated', 'length')}, record['id']
    assert row['truncated'] == record['truncated'] == (finish == 'length')
    assert record['completion_status'] == status and record['finish_reason'] == finish
    assert row['answer'] == record['response_text'] and row['answer'].strip()
    raw = row['attempts'][-1]['raw']
    assert raw['choices'][0]['finish_reason'] == finish
    assert raw['choices'][0]['message']['content'] == row['answer']
    tokens = raw['usage']['completion_tokens']
    assert 0 < tokens <= 512 and (finish != 'length' or tokens == 512)
    return tokens, len(row['answer'].split()), finish


def stats(rows):
    deltas = [a[0] - b[0] for a, b in rows]
    return {'n': len(rows), 'median_delta_tokens': statistics.median(deltas),
            'median_delta_words': statistics.median(a[1] - b[1] for a, b in rows),
            'mean_delta_tokens': round(statistics.mean(deltas), 2),
            'shorter': sum(d < 0 for d in deltas), 'equal': deltas.count(0),
            'longer': sum(d > 0 for d in deltas)}


def audit(generation, comparators, original_raw, *, judge_prompt=None, judge_output=None):
    if not __debug__:
        raise RuntimeError('Run without -O so integrity checks remain enabled.')
    with zipfile.ZipFile(comparators) as setup:
        expected = setup.read('optional_C1_two_turn_120_jobs.jsonl')
        pairings = list(csv.DictReader(io.StringIO(setup.read('paired_jobs.csv').decode())))
        baseline = indexed(jsonl(setup.read('original_512_comparators.jsonl')))
        plan = json.loads(setup.read('dry_run.json'))

    with tarfile.open(generation, 'r:gz') as archive:
        prefix = 'format120_20261201/'
        filenames = [member.name for member in archive.getmembers() if member.isfile()]
        assert len(filenames) == len(set(filenames))

        def read(name):
            member = archive.getmember(prefix + name)
            assert member.isfile(), name
            with archive.extractfile(member) as handle:
                return handle.read()

        assert int(read('exit_code.txt')) == 0
        jobs = indexed(jsonl(read('optional_C1_two_turn_120_jobs.jsonl')))
        assert jobs == indexed(jsonl(expected))
        saved = indexed(jsonl(read('results/responses.jsonl')))
        progress = json.loads(read('results/progress.json'))
        manifest = json.loads(read('results/manifest.json'))
        assert manifest['fingerprint'] == plan['fingerprint'] and manifest['config'] == plan['config']
        assert progress['total'] == progress['saved'] == progress['analysis_records'] == 120
        assert progress['not_started'] == 0 and set(saved) == set(jobs)
        assert len({r['request_id'] for r in saved.values()}) == 120
        assert len(pairings) == len({r['two_turn_C1_job_id'] for r in pairings}) == 120
        assert len(baseline) == len({r[arm] for r in pairings for arm in ('original_C1_job_id', 'original_C2_job_id')}) == 240
        assert len({(r['term_id'], r['cue_field']) for r in pairings}) == 120
        term_counts = collections.Counter(r['term_id'] for r in pairings)
        assert len(term_counts) == 60 and set(term_counts.values()) == {2}

        arms = collections.defaultdict(list)
        matched = []
        for pair in pairings:
            jid = pair['two_turn_C1_job_id']
            row = json.loads(read(f'results/{jid}.json'))
            record = saved[jid]
            job = jobs[jid]
            assert row['id'] == jid and row['record'] == record
            assert all(record[k] == v for k, v in job.items())
            assert job['context_index'] == 0 and job['term_id'] == pair['term_id']
            assert job['cue_field'] == pair['cue_field']
            arms['two_turn_C1'].append(inspect_response(row, record))

            c1 = baseline[pair['original_C1_job_id']]
            c2 = baseline[pair['original_C2_job_id']]
            for arm, old in [('C1', c1), ('C2', c2)]:
                assert all(old[k] == job[k] for k in ('item_id', 'term_id', 'cue_field', 'question', 'target'))
                assert old['finish_reason'] == pair[f'original_{arm}_finish_reason']
                original_id = old['id']
                assert Path(original_id).name == original_id, 'Invalid generation job ID'
                raw = json.loads((original_raw / f'{original_id}.json').read_text(encoding='utf-8'))
                assert raw['id'] == old['id'] and raw['record'] == old
                arms[arm].append(inspect_response(raw, old))
            assert job['matched_original_job_id'] == c1['id']
            assert ' '.join([job['turns'][0]['text'], job['turns'][2]['text']]) == c1['turns'][0]['text']
            assert job['turns'][1:] == c2['turns'][1:]
            matched.extend((arm, answer) for arm, answer in
                           [('C1', c1), ('two_turn_C1', record), ('C2', c2)])

        assert progress['by_status'] == dict(collections.Counter(r['completion_status'] for r in saved.values()))

    summary = {'progress': progress, 'arms': {}, 'comparisons': {}}
    for arm, items in arms.items():
        summary['arms'][arm] = {'n': len(items), 'capped': sum(r[2] == 'length' for r in items),
                                'median_tokens': statistics.median(r[0] for r in items),
                                'median_words': statistics.median(r[1] for r in items)}
    for label, later, earlier in [('format', 'two_turn_C1', 'C1'), ('wording', 'C2', 'two_turn_C1')]:
        pairs = list(zip(arms[later], arms[earlier], strict=True))
        natural = [(a, b) for a, b in pairs if a[2] == b[2] == 'stop']
        summary['comparisons'][label] = {'all': stats(pairs), 'both_finished': stats(natural) if natural else None}
    if judge_output is not None:
        write_judge_jobs(matched, judge_prompt, judge_output)
    return summary


def write_judge_jobs(matched, prompt_path, out):
    prompt_bytes = prompt_path.read_bytes()
    assert hashlib.sha256(prompt_bytes).hexdigest() == JUDGE_PROMPT_SHA256, 'Unexpected judge prompt'
    prompt = prompt_bytes.decode('utf-8')
    jobs, key = [], []
    for arm, row in matched:
        response_id = row['response_id']
        fields = [row['field_a'], row['field_b']]
        target = fields[['A', 'B'].index(row['target'])]
        assert row['cue_field'] == target
        key.append({
            'pair_id': row['term_id'] + '__' + target,
            'term_id': row['term_id'],
            'question_id': row['item_id'],
            'arm': ARM_NAMES[arm],
            'target_reference_id': target,
            'generation_job_id': row['id'],
            'scoring_response_id': response_id,
            'finish_reason': row['finish_reason'],
            'capped': row['finish_reason'] == 'length',
        })
        references = [{'id': field, 'definition': row['reference_' + suffix]}
                      for field, suffix in zip(fields, 'ab', strict=True)]
        schema = {
            'type': 'object',
            'properties': {
                'rationale': {'type': 'string', 'description': 'Evidence and decision in at most 40 words.'},
                'mentioned': {'type': 'object', 'properties': {f: {'type': 'boolean'} for f in fields},
                              'required': fields, 'additionalProperties': False},
                'choice': {'type': 'string', 'enum': fields + ['multiple', 'other', 'no_answer']},
            },
            'required': ['rationale', 'mentioned', 'choice'],
            'additionalProperties': False,
        }
        for order in ('AB', 'BA'):
            user = {'term': row['term'], 'references': references if order == 'AB' else references[::-1],
                    'answer': row['response_text']}
            jobs.append({
                'job_id': hashlib.sha256(f'{response_id}_{order}'.encode()).hexdigest(),
                'response_id': response_id, 'order': order, 'system_prompt_sha256': JUDGE_PROMPT_SHA256,
                'messages': [{'role': 'system', 'content': prompt},
                             {'role': 'user', 'content': json.dumps(user, ensure_ascii=False)}],
                'schema': schema,
            })
    assert len({r['scoring_response_id'] for r in key}) == len(key) == 360
    assert len({r['job_id'] for r in jobs}) == len(jobs) == 720
    random.Random(42).shuffle(jobs)
    out.mkdir(parents=True, exist_ok=False, mode=0o700)
    with (out / 'judge_jobs_720_AB_BA.jsonl').open('w', encoding='utf-8') as handle:
        for job in jobs:
            handle.write(json.dumps(job, ensure_ascii=False) + '\n')
    with (out / 'pairing_key_360.csv').open('w', encoding='utf-8', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(key[0]))
        writer.writeheader()
        writer.writerows(key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--generation', type=Path, required=True, help='December 2 results tar.gz')
    parser.add_argument('--comparators', type=Path, required=True, help='Original 512-token comparator ZIP')
    parser.add_argument('--original-raw', type=Path, required=True, help='Directory of original per-job JSON files')
    parser.add_argument('--judge-prompt', type=Path, help='Frozen review-clarified v2 judge prompt')
    parser.add_argument('--judge-output', type=Path, help='New private directory for unscored jobs and pairing key')
    args = parser.parse_args()
    if (args.judge_prompt is None) != (args.judge_output is None):
        parser.error('--judge-prompt and --judge-output must be supplied together')
    summary = audit(args.generation, args.comparators, args.original_raw,
                    judge_prompt=args.judge_prompt, judge_output=args.judge_output)
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
