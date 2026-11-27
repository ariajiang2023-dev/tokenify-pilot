"""Prepare the next capped-response retry; retain every attempt and stop at success."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def next_attempts(jobs, register, attempts, *, max_attempts=3):
    if max_attempts != 3:raise ValueError('The agreed plan permits at most three resamples')
    jobmap={j['id']:j for j in jobs}
    if len(jobmap)!=len(jobs):raise ValueError('Duplicate generation job IDs')
    capped={r['id']:r for r in register['rows']}
    history={key:{} for key in capped}
    for row in attempts:
        base=row.get('resample_of_job_id');index=row.get('resample_attempt')
        if base not in capped or type(index) is not int or not 1<=index<=3:raise ValueError('Unknown retry or attempt number')
        if index in history[base]:raise ValueError('Duplicate retry attempt')
        if row.get('prior_response_id')!=capped[base]['response_id']:raise ValueError('Retry does not match the frozen capped response')
        if row.get('id')!=f'{base}_resample_{index}':raise ValueError('Retry job ID mismatch')
        if not isinstance(row.get('response_id'),str) or not row['response_id'].strip() or not isinstance(row.get('response_text'),str):raise ValueError('A retry must contain a saved response with string text')
        finish=row.get('finish_reason')
        if finish not in {'stop','length','eos','eos_token'}:raise ValueError('Resolve unknown finish reasons before merging retries')
        if type(row.get('truncated')) is not bool or row['truncated']!=(finish=='length'):raise ValueError('Inconsistent cap metadata')
        history[base][index]=row
    pending=[];selected=[];exhausted=[]
    for base in sorted(capped):
        if base not in jobmap:raise ValueError('Capped job is absent from frozen generation jobs')
        done=history[base]
        if sorted(done)!=list(range(1,len(done)+1)):raise ValueError('Retry attempts must be consecutive')
        successful=[r for _,r in sorted(done.items()) if not r['truncated'] and str(r['response_text']).strip()]
        if successful:
            chosen=successful[0]
            if any(i>chosen['resample_attempt'] for i in done):raise ValueError('Attempts continued after success; inspect the run history')
            selected.append(dict(job_id=base,old_response_id=capped[base]['response_id'],new_response_id=chosen['response_id'],attempt=chosen['resample_attempt']))
        elif len(done)==3:
            exhausted.append(dict(job_id=base,latest_response_id=done[3]['response_id'],reason='Three resamples did not produce a nonempty, uncapped answer'))
        else:
            index=len(done)+1
            pending.append({**jobmap[base],'id':f'{base}_resample_{index}','resample_of_job_id':base,
                            'generation_job_id':base,'resample_attempt':index,'prior_response_id':capped[base]['response_id']})
    return dict(jobs=pending,replacements=selected,exhausted=exhausted,
                selection_rule='First nonempty, naturally finished retry; do not choose by semantic quality or judge score.',
                status='ready' if pending else ('needs_residual_cap_decision' if exhausted else 'complete'))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--jobs',type=Path,required=True);p.add_argument('--register',type=Path,required=True)
    p.add_argument('--attempts',type=Path,action='append',default=[]);p.add_argument('--output-dir',type=Path,required=True)
    a=p.parse_args(argv)
    if a.output_dir.exists() and any(a.output_dir.iterdir()):raise ValueError('Use a new output directory to preserve retry history')
    def lines(path):return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    attempts=[r for path in a.attempts for r in lines(path)]
    result=next_attempts(lines(a.jobs),json.loads(a.register.read_text()),attempts)
    a.output_dir.mkdir(parents=True,exist_ok=True)
    (a.output_dir/'next_jobs.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in result.pop('jobs')))
    result['source_hashes']={str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in [a.jobs,a.register,*a.attempts]}
    (a.output_dir/'retry_manifest.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
