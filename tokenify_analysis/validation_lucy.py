"""Label-stratified, blinded validation with an initial 50-response checkpoint."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import random

from .full_run_io import LABELS, load_records
from .validation_sample import _allocate, _csv, eligible_records


def predicted_label(row):
    if row['set'] == 'terms':
        a, b = row.get('judge_ab'), row.get('judge_ba')
        if a not in LABELS or b not in LABELS:
            raise ValueError('Both reference-order labels are required before label-stratified sampling')
        return a if a == b else 'order_conflict'
    value = row.get('correct')
    if type(value) is not int or value not in (0, 1):
        raise ValueError('ExpertQA judge correctness is required before label-stratified sampling')
    return 'correct' if value else 'incorrect'


def make_label_sample(records, *, n=200, first_n=50, seed=42, exclude_manifest=None):
    rows, before = eligible_records(records, exclude_manifest)
    if not 2 <= first_n <= n <= len(rows):
        raise ValueError('Require 2 <= first_n <= n <= eligible population')
    if any(r['set'] == 'expertqa' and not str(r.get('reference_answer') or '').strip() for r in rows):
        raise ValueError('ExpertQA reference answers are required')
    strata = defaultdict(list)
    for row in rows:
        strata[(row['model'], row['condition'], row['set'], predicted_label(row))].append(row)
    if len(strata) > n:
        raise ValueError(f'{len(strata)} nonempty model/cue/dataset/label strata exceed n={n}; agree a larger sample or explicit coarser design')
    allocation = _allocate(strata, n)
    rng = random.Random(seed)
    selected, stratum_for = [], {}
    for key in sorted(strata):
        chosen = rng.sample(sorted(strata[key], key=lambda r: r['response_id']), allocation[key])
        selected.extend(chosen)
        stratum_for.update({r['response_id']: key for r in chosen})
    # Select the checkpoint from the already frozen sample by dataset/label.
    # It is a diagnostic pilot, not a second convenience sample from new data.
    batches = defaultdict(list)
    for row in selected:
        batches[(row['set'], predicted_label(row))].append(row)
    first_allocation = _allocate(batches, first_n)
    first_ids = set()
    for key in sorted(batches):
        first_ids.update(r['response_id'] for r in rng.sample(sorted(batches[key], key=lambda r: r['response_id']), first_allocation[key]))
    first = [r for r in selected if r['response_id'] in first_ids]
    later = [r for r in selected if r['response_id'] not in first_ids]
    rng.shuffle(first)
    rng.shuffle(later)
    blind, private = [], []
    for i, row in enumerate(first + later):
        key = stratum_for[row['response_id']]
        sid = hashlib.sha256(f'tokenify-label-validation:{seed}:{row["response_id"]}'.encode()).hexdigest()[:20]
        blind.append(dict(sample_id=sid, question=row['question'], reference_a=row.get('reference_a') or '',
                          reference_b=row.get('reference_b') or '', reference_answer=row.get('reference_answer') or '',
                          response_text=row['response_text'], human_meaning='', human_correct='',
                          human_mentioned_a='', human_mentioned_b='', human_asked_clarification='', human_notes=''))
        population, count = len(strata[key]), allocation[key]
        private.append(dict(sample_id=sid, response_id=row['response_id'], model=key[0], condition=key[1],
                            set=key[2], predicted_label=key[3], judge_ab=row.get('judge_ab') or '',
                            judge_ba=row.get('judge_ba') or '', judge_correct=row.get('correct') if row['set']=='expertqa' else '',
                            target=row.get('target') or '', item_id=row['item_id'],
                            group_id=('term:'+row['term_id'] if row['set']=='terms' else 'author:'+row['author_id']),
                            batch='first_50' if i < first_n else 'remaining', stratum_available=population,
                            stratum_sampled=count, inclusion_probability=count/population, design_weight=population/count))
    metadata = dict(schema_version=1, seed=seed, n=n, first_batch_n=first_n, eligible=len(rows),
                    eligible_before_development_exclusions=before, development_manifest_excluded=before-len(rows),
                    strata=[dict(model=k[0],condition=k[1],set=k[2],predicted_label=k[3],available=len(strata[k]),sampled=allocation[k]) for k in sorted(strata)],
                    first_batch_allocation=[dict(set=k[0],predicted_label=k[1],sampled=first_allocation[k]) for k in sorted(batches)],
                    split='All 200 are validation; no tuning/held-out split.',
                    estimator='Use design weights for population estimates; retain term/author clusters for uncertainty.',
                    checkpoint='First-batch summaries are diagnostic; do not interpret them as a population-representative accuracy estimate.',
                    rule='Freeze the judge before coding. If rules change, document the change and obtain a new independent validation sample.')
    return dict(blind_rows=blind, private_key=private, metadata=metadata)


def verify_freeze(freeze, records, input_hash):
    if freeze.get('frame_ready') is not True or freeze.get('response_versions_frozen') is not True:
        raise ValueError('Full study frame and response versions must be frozen before drawing')
    models = freeze.get('expected_models')
    if not isinstance(models,list) or not models or len(models)!=len(set(models)) or any(not isinstance(m,str) or not m.strip() for m in models):
        raise ValueError('Declare every exact model ID in expected_models')
    if set(models) != {r['model'] for r in records}:
        raise ValueError('Input models do not match the complete frozen model list')
    if freeze.get('input_sha256') != input_hash:
        raise ValueError('Input hash does not match the frozen frame')
    if not isinstance(freeze.get('residual_cap_policy'),str) or not freeze['residual_cap_policy'].strip():
        raise ValueError('Declare the residual cap policy')
    if not isinstance(freeze.get('judge_prompt_sha256'),str) or len(freeze['judge_prompt_sha256'])!=64:
        raise ValueError('Declare the frozen judge prompt hash')


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--exclude-manifest',type=Path,required=True)
    p.add_argument('--freeze-manifest',type=Path,required=True)
    p.add_argument('--output-dir',type=Path,required=True)
    p.add_argument('--n',type=int,default=200);p.add_argument('--first-n',type=int,default=50);p.add_argument('--seed',type=int,default=42)
    a=p.parse_args(argv)
    if a.output_dir.exists() and any(a.output_dir.iterdir()):raise ValueError('Do not overwrite a frozen sample')
    records=load_records(a.input); input_hash=hashlib.sha256(a.input.read_bytes()).hexdigest()
    verify_freeze(json.loads(a.freeze_manifest.read_text()),records,input_hash)
    result=make_label_sample(records,n=a.n,first_n=a.first_n,seed=a.seed,exclude_manifest=json.loads(a.exclude_manifest.read_text()))
    for name, rows in [('first_50',result['blind_rows'][:a.first_n]),('remaining',result['blind_rows'][a.first_n:])]:
        if not rows:continue
        folder=a.output_dir/'blinded'/name;folder.mkdir(parents=True)
        for coder in ('coder_1','coder_2','adjudicator'):_csv(folder/(coder+'.csv'),rows)
    private=a.output_dir/'private';private.mkdir()
    _csv(private/'sample_key.csv',result['private_key'])
    result['metadata'].update(input_sha256=input_hash,exclusion_sha256=hashlib.sha256(a.exclude_manifest.read_bytes()).hexdigest(),freeze_manifest_sha256=hashlib.sha256(a.freeze_manifest.read_bytes()).hexdigest())
    (private/'sample_metadata.json').write_text(json.dumps(result['metadata'],indent=2)+'\n')
    print(json.dumps({'n':a.n,'first_batch':a.first_n,'output':str(a.output_dir)}))


if __name__=='__main__':main()
