"""Read-only numeric audit of the agreed 50-response SFT term sample."""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
from collections import defaultdict
from typing import Any

MODEL = 'allenai/Olmo-3-7B-Instruct-SFT'
CHOICES = ('A', 'B', 'multiple', 'other', 'no_answer')
FIELDS = ('human_meaning', 'human_mentioned_a', 'human_mentioned_b', 'human_asked_clarification')
JUDGE_FIELDS = ('choice', 'mentioned_a', 'mentioned_b', 'asked_clarification')
HEADERS = ('Sample ID', 'Question', 'Reference A', 'Reference B', 'Model response',
           'Human meaning', 'Mentioned A (1/0)', 'Mentioned B (1/0)',
           'Asked clarification (1/0)', 'Notes')


class InputError(ValueError):
    """An input cannot be joined to the trusted frozen sample."""


@dataclass(frozen=True)
class CodingRow:
    sample_id: str
    text: tuple[str, str, str, str]
    labels: tuple[Any, Any, Any, Any]


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_xlsx(path, *, read_labels=True):
    import openpyxl
    book = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        if book.sheetnames != ['Blind coding']:
            raise InputError('Expected exactly the agreed Blind coding worksheet')
        sheet = book['Blind coding']
        grid = iter(sheet.iter_rows(min_row=6, max_col=10, values_only=True))
        if tuple(next(grid, ())) != HEADERS:
            raise InputError('Coding headers do not match the agreed template')
        rows = []
        for values in grid:
            # Notes are never loaded into the audit result.
            if all(v is None or v == '' for v in values[:9]):
                continue
            sid, *text = values[:5]
            if not isinstance(sid, str) or not all(isinstance(t, str) for t in text):
                raise InputError('Sample IDs and source text must be strings')
            labels = tuple(values[5:9]) if read_labels else (None,) * 4
            rows.append(CodingRow(sid, tuple(text), labels))
        return rows
    finally:
        book.close()


def check_join(rows, master, name):
    ids = [r.sample_id for r in rows]
    expected = [r.sample_id for r in master]
    if len(ids) != len(set(ids)):
        raise InputError(f'{name}: duplicate sample ID')
    if set(ids) != set(expected):
        raise InputError(f'{name}: missing or unexpected sample IDs')
    if ids != expected:
        raise InputError(f'{name}: sample order differs from the frozen master')
    for row, original in zip(rows, master):
        if row.text != original.text:
            raise InputError(f'{name}: question, reference or response text differs at {row.sample_id}')


def validate_key(key, master, expected_count=50):
    if not isinstance(key, list) or len(key) != expected_count or len(master) != expected_count:
        raise InputError(f'Expected exactly {expected_count} frozen sample records')
    if any(not isinstance(row, dict) for row in key):
        raise InputError('Private key must contain record objects')
    mids = [r.sample_id for r in master]
    if len(mids) != len(set(mids)):
        raise InputError('Frozen master has duplicate sample IDs')
    kids = [r.get('sample_id') for r in key]
    if any(not isinstance(i, str) or not i for i in kids):
        raise InputError('Private-key sample IDs must be nonempty strings')
    if len(kids) != len(set(kids)) or kids != mids:
        raise InputError('Private-key IDs/order do not match the frozen master')
    response_ids = [r.get('response_id') for r in key]
    if any(not isinstance(i, str) or not i for i in response_ids) or len(set(response_ids)) != len(key):
        raise InputError('Private key needs unique nonempty response IDs')
    weights, strata = [], defaultdict(list)
    for row, original in zip(key, master):
        if row.get('model') != MODEL or row.get('set') != 'terms':
            raise InputError('This audit is restricted to the agreed Olmo SFT term sample')
        if row.get('condition') not in ('C0', 'C1', 'C2'):
            raise InputError('Unexpected condition in the independent term sample')
        if row.get('response_text_sha256') != hashlib.sha256(original.text[3].encode()).hexdigest():
            raise InputError('Private response-version hash differs from the master')
        N, n = row.get('stratum_N'), row.get('stratum_n')
        if type(N) is not int or type(n) is not int or not 1 <= n <= N:
            raise InputError('Invalid stratum population/sample counts')
        weight = N / n
        for field, expected in [('design_weight', weight), ('inclusion_probability', n / N)]:
            value = row.get(field)
            if type(value) not in (int, float) or not math.isfinite(value) or not math.isclose(value, expected, rel_tol=1e-10, abs_tol=1e-12):
                raise InputError(f'Private {field} disagrees with recorded N/n')
        fields = (row.get('field_a'), row.get('field_b'))
        if not all(isinstance(f, str) and f for f in fields) or fields[0] == fields[1]:
            raise InputError('Missing or invalid field-pair stratum')
        strata[(row['condition'], *fields)].append((N, n))
        weights.append(weight)
    for records in strata.values():
        if len(set(records)) != 1 or len(records) != records[0][1]:
            raise InputError('Private stratum counts disagree with the sampled records')
    return weights


def parse_label(value, field):
    if value is None or (isinstance(value, str) and not value.strip()):
        return None, 'missing'
    if field == 0:
        if isinstance(value, str) and value.strip() in CHOICES:
            return value.strip(), 'valid'
    else:
        if type(value) in (int, float) and math.isfinite(value) and value in (0, 1):
            return str(int(value)), 'valid'
        if isinstance(value, str) and value.strip() in ('0', '1'):
            return value.strip(), 'valid'
    return None, 'invalid'


def completeness(rows):
    normalized, status_rows = [], []
    for row in rows:
        parsed = [parse_label(value, field) for field, value in enumerate(row.labels)]
        normalized.append(tuple(p[0] for p in parsed))
        status_rows.append(tuple(p[1] for p in parsed))
    summary = {'n_rows': len(rows), 'fully_coded_rows': sum(all(s == 'valid' for s in statuses) for statuses in status_rows), 'fields': {}}
    for i, field in enumerate(FIELDS):
        summary['fields'][field] = {status: sum(s[i] == status for s in status_rows) for status in ('valid', 'missing', 'invalid')}
    summary['complete'] = summary['fully_coded_rows'] == len(rows)
    return normalized, status_rows, summary


def nominal_agreement(left, right, weights=None):
    """Nominal Cohen kappa; optional case weights estimate the recorded population."""
    if len(left) != len(right) or not left:
        raise InputError('Agreement inputs need equal, nonempty lengths')
    weights = [1.0] * len(left) if weights is None else list(weights)
    if len(weights) != len(left) or any(type(w) not in (int, float) or not math.isfinite(w) or w <= 0 for w in weights):
        raise InputError('Agreement weights must be finite and positive')
    cells, margin_l, margin_r = defaultdict(float), defaultdict(float), defaultdict(float)
    for a, b, w in zip(left, right, weights):
        if a is None or b is None:
            raise InputError('Missing labels must not enter agreement calculations')
        cells[(a, b)] += w; margin_l[a] += w; margin_r[b] += w
    total = math.fsum(weights)
    categories = sorted(set(left) | set(right))
    observed = math.fsum(cells[(c, c)] for c in categories) / total
    expected = math.fsum(margin_l[c] * margin_r[c] for c in categories) / (total * total)
    denominator = 1 - expected
    available = len(left) >= 2 and not math.isclose(denominator, 0, abs_tol=1e-12)
    return {'n': len(left), 'total_case_weight': total, 'raw_agreement': observed,
            'chance_agreement': expected, 'kappa': (observed - expected) / denominator if available else None,
            'kappa_available': available, 'kappa_unavailable_reason': None if available else 'Too few records or constant matching margins',
            'contingency': [{'left': a, 'right': b, 'weight': cells[(a, b)]} for a in categories for b in categories]}


def compare_fields(left, right, weights):
    return {field: {'unweighted': nominal_agreement([r[i] for r in left], [r[i] for r in right]),
                    'inverse_probability_weighted': nominal_agreement([r[i] for r in left], [r[i] for r in right], weights)}
            for i, field in enumerate(FIELDS)}


def list_as_choice(gold, predicted, weights):
    indices = [i for i, row in enumerate(gold) if row[0] == 'multiple']
    errors = [i for i in indices if predicted[i][0] in ('A', 'B', 'other')]
    reference_choices = [i for i in indices if predicted[i][0] in ('A', 'B')]
    denominator = math.fsum(weights[i] for i in indices)
    numerator = math.fsum(weights[i] for i in errors)
    return {'available': bool(indices), 'unavailable_reason': None if indices else 'No adjudicated multiple labels in this sample',
            'human_multiple_n': len(indices), 'list_as_choice_numerator': len(errors),
            'reference_choice_numerator_A_or_B': len(reference_choices),
            'reference_choice_unweighted_rate_among_human_multiple': len(reference_choices)/len(indices) if indices else None,
            'unweighted_rate_among_human_multiple': len(errors)/len(indices) if indices else None,
            'weighted_human_multiple_total': denominator, 'weighted_error_total': numerator,
            'inverse_probability_weighted_rate_among_human_multiple': numerator/denominator if denominator else None,
            'main_RQ1_false_target_available': False,
            'main_RQ1_false_target_reason': 'Selecting one meaning is not necessarily choosing the cued target. An explicit frozen target mapping is required; none is inferred.'}


def audit(coder_1, coder_2, key, master, *, adjudicated=None, judges=None, expected_count=50):
    weights = validate_key(key, master, expected_count)
    check_join(coder_1, master, 'coder_1'); check_join(coder_2, master, 'coder_2')
    one, statuses_1, completeness_1 = completeness(coder_1)
    two, statuses_2, completeness_2 = completeness(coder_2)
    complete_pair_n = sum(all(s == 'valid' for s in a+b) for a, b in zip(statuses_1, statuses_2))
    complete = complete_pair_n == expected_count
    result = {'schema_version': 1, 'scope': 'Agreed finalized Olmo SFT term sample identified by the private key; not ExpertQA or whole-study validation.',
              'sample_n': expected_count, 'source_text_and_order_verified': True,
              'labels_preserved': True, 'coder_1': completeness_1, 'coder_2': completeness_2,
              'fully_coded_by_both_n': complete_pair_n,
              'human_human': {'available': complete}, 'judge_human': {},
              'uncertainty': 'No confidence intervals or power/sample-size claims are computed.',
              'weighting': 'Inverse-probability case weights N/n, not ordinal category-distance weights. Population interpretation requires the recorded sampling design.'}
    if complete:
        result['human_human']['metrics'] = compare_fields(one, two, weights)
    else:
        result['human_human']['reason'] = 'Both original coders must complete all F:I labels for all 50 rows. Missing/invalid labels remain unavailable.'
    gold = None
    if adjudicated is not None:
        check_join(adjudicated, master, 'adjudicated')
        gold, _, gold_status = completeness(adjudicated)
        result['adjudicated'] = gold_status
        if not gold_status['complete']:gold = None
    for order, rows in (judges or {}).items():
        check_join(rows, master, 'judge_'+order)
        predicted, _, judge_status = completeness(rows)
        entry = {'available': False, 'prediction_completeness': judge_status}
        if not complete:entry['reason'] = 'Independent double coding is incomplete'
        elif gold is None:entry['reason'] = 'A complete separately adjudicated workbook is required; a single coder is never used as gold'
        elif not judge_status['complete']:entry['reason'] = 'Judge labels are missing or invalid'
        else:
            entry.update(available=True, metrics=compare_fields(gold, predicted, weights), list_as_choice=list_as_choice(gold, predicted, weights))
        result['judge_human'][order] = entry
    if not judges:
        result['judge_human'] = {'available': False, 'reason': 'Normalized per-order judge CSVs and a complete adjudicated workbook have not been supplied'}
    if not complete:result['status'] = 'unavailable_incomplete_coding'
    elif judges and any(not entry['available'] for entry in result['judge_human'].values()):result['status'] = 'unavailable_judge_comparison'
    else:result['status'] = 'human_coding_complete'
    return result


def safe_audit(*args, **kwargs):
    try:return audit(*args, **kwargs)
    except InputError as error:return {'schema_version': 1, 'status': 'unavailable_input_error', 'available': False, 'reason': str(error)}


def read_judge_csv(path, master):
    with Path(path).open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != ['sample_id', *JUDGE_FIELDS]:
            raise InputError('Judge CSV must use exactly sample_id,choice,mentioned_a,mentioned_b,asked_clarification')
        predictions = list(reader)
    if len(predictions) != len(master):
        raise InputError('Judge CSV has missing or extra rows')
    by_id = {r.sample_id: r for r in master}
    rows = []
    for r in predictions:
        if r.get(None) or r['sample_id'] not in by_id:
            raise InputError('Malformed judge CSV or unexpected sample ID')
        rows.append(CodingRow(r['sample_id'], by_id[r['sample_id']].text, tuple(r[k] for k in JUDGE_FIELDS)))
    check_join(rows, master, 'judge CSV')
    return rows


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--coder-1', type=Path, required=True)
    parser.add_argument('--coder-2', type=Path, required=True)
    parser.add_argument('--master', type=Path, required=True)
    parser.add_argument('--master-sha256')
    parser.add_argument('--sample-key', type=Path, required=True)
    parser.add_argument('--adjudicated', type=Path)
    parser.add_argument('--judge-ab', type=Path)
    parser.add_argument('--judge-ba', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    input_paths = {'coder_1': args.coder_1, 'coder_2': args.coder_2, 'master': args.master, 'sample_key': args.sample_key}
    input_paths.update({k: p for k, p in [('adjudicated', args.adjudicated), ('judge_AB', args.judge_ab), ('judge_BA', args.judge_ba)] if p})
    try:
        if args.coder_1.resolve() == args.coder_2.resolve():
            raise InputError('Supply two distinct original coder workbooks')
        if args.adjudicated and args.adjudicated.resolve() in {args.coder_1.resolve(), args.coder_2.resolve()}:
            raise InputError('Adjudication must be a separate consensus workbook, not either original coder file')
        if args.out.resolve() in {p.resolve() for p in input_paths.values()}:
            raise InputError('Output must not overwrite an input')
        if args.out.exists():raise InputError('Output already exists; use a new audit filename')
        input_hashes = {name: sha256(p) for name, p in input_paths.items()}
        if args.master_sha256 and input_hashes['master'] != args.master_sha256:
            raise InputError('Frozen-master SHA-256 mismatch')
        master = read_xlsx(args.master, read_labels=False)
        one, two = read_xlsx(args.coder_1), read_xlsx(args.coder_2)
        key = json.loads(args.sample_key.read_text())
        judges = {order: read_judge_csv(p, master) for order, p in [('AB', args.judge_ab), ('BA', args.judge_ba)] if p}
        gold = read_xlsx(args.adjudicated) if args.adjudicated else None
        result = safe_audit(one, two, key, master, adjudicated=gold, judges=judges)
        result['input_sha256'] = input_hashes
        result['inputs_unchanged_after_read'] = all(sha256(p) == input_hashes[n] for n,p in input_paths.items())
        if not result['inputs_unchanged_after_read']:raise InputError('An input changed while the audit was reading it')
    except (InputError, OSError, ValueError, KeyError, TypeError) as error:
        result = {'schema_version': 1, 'status': 'unavailable_input_error', 'available': False, 'reason': str(error)}
    # Never print individual coding values, responses, notes, or private keys.
    if args.out.resolve() in {p.resolve() for p in input_paths.values()}:
        print(json.dumps(result, indent=2));return 2
    if args.out.exists():
        print(json.dumps(result, indent=2));return 2
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    print(json.dumps({'status': result['status'], 'output': str(args.out)}, indent=2))
    return 0 if result['status'] == 'human_coding_complete' else 2


if __name__ == '__main__':
    raise SystemExit(main())
