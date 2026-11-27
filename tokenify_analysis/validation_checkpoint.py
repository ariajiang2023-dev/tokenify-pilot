"""Summarize independent first-batch coding and export sample-size planning inputs."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
import math
from pathlib import Path
from statistics import NormalDist

from .full_run_io import LABELS


def agreement(a,b):
    n=len(a)
    if not n:return dict(n=0,agreement=None,kappa=None,contingency=[])
    counts=Counter(zip(a,b));ca=Counter(a);cb=Counter(b)
    observed=sum(x==y for x,y in zip(a,b))/n
    expected=sum(ca[k]*cb[k] for k in set(a)|set(b))/(n*n)
    z=NormalDist().inv_cdf(.975);denominator=1+z*z/n
    center=(observed+z*z/(2*n))/denominator
    radius=z*math.sqrt(observed*(1-observed)/n+z*z/(4*n*n))/denominator
    return dict(n=n,agreement=observed,kappa=None if expected==1 else (observed-expected)/(1-expected),
                agreement_wilson_95_descriptive=[max(0,center-radius),min(1,center+radius)],
                contingency=[dict(coder_1=x,coder_2=y,n=v) for (x,y),v in sorted(counts.items())])


def checkpoint(key, coder1, coder2, *, half_width=None, confidence=.95, rounding=50):
    if not 0<confidence<1 or rounding<1:raise ValueError('Invalid planning confidence or rounding')
    if half_width is not None and not 0<half_width<1:raise ValueError('half_width must be between 0 and 1')
    wanted={r['sample_id']:r for r in key if r['batch']=='first_50'}
    if not wanted:raise ValueError('No first-batch rows in private key')
    def bind(rows):
        result={r['sample_id']:r for r in rows}
        if len(result)!=len(rows) or set(result)!=set(wanted):raise ValueError('Coding rows must match the complete first-batch IDs exactly')
        return result
    c1,c2=bind(coder1),bind(coder2)
    pairs=defaultdict(lambda:[[],[]]); missing=[];list_errors=[];consensus_judge=defaultdict(lambda:[[],[]])
    auxiliary_missing=[];auxiliary_pairs=defaultdict(lambda:[[],[]])
    for sid, private in wanted.items():
        dataset=private['set'];field='human_meaning' if dataset=='terms' else 'human_correct'
        required=['human_asked_clarification']+(['human_mentioned_a','human_mentioned_b'] if dataset=='terms' else [])
        for aux in required:
            aux_values=[]
            for index,coder in enumerate((c1,c2),1):
                raw=str(coder[sid].get(aux,'')).strip().lower()
                if raw=='':auxiliary_missing.append(dict(sample_id=sid,coder=index,field=aux));aux_values.append(None)
                elif raw in {'true','false','yes','no','1','0'}:aux_values.append('yes' if raw in {'true','yes','1'} else 'no')
                else:raise ValueError(f'Invalid {aux} for {sid}; use Yes or No')
            if None not in aux_values:
                auxiliary_pairs[dataset+'_'+aux][0].append(aux_values[0]);auxiliary_pairs[dataset+'_'+aux][1].append(aux_values[1])
        values=[]
        for index,coder in enumerate((c1,c2),1):
            value=str(coder[sid].get(field,'')).strip()
            allowed=LABELS if dataset=='terms' else {'0','1'}
            if value=='':missing.append(dict(sample_id=sid,coder=index));values.append(None);continue
            if value not in allowed:raise ValueError(f'Invalid {field} for {sid}')
            values.append(value)
            if dataset=='terms' and value=='multiple' and private['target'] in {'A','B'}:
                for order in ('ab','ba'):
                    if private['judge_'+order]==private['target']:
                        list_errors.append(dict(sample_id=sid,coder=index,order=order))
        if None in values:continue
        pairs[dataset][0].append(values[0]);pairs[dataset][1].append(values[1])
        if values[0]==values[1]:
            if dataset=='terms':
                for order in ('ab','ba'):
                    consensus_judge['term_selected_meaning_'+order][0].append(values[0]);consensus_judge['term_selected_meaning_'+order][1].append(private['judge_'+order])
                    if private['target'] in {'A','B'}:
                        consensus_judge['cued_term_binary_target_'+order][0].append(str(int(values[0]==private['target'])))
                        consensus_judge['cued_term_binary_target_'+order][1].append(str(int(private['judge_'+order]==private['target'])))
            else:
                consensus_judge['expertqa'][0].append(values[0]);consensus_judge['expertqa'][1].append(str(private['judge_correct']))
    human={k:agreement(*v) for k,v in pairs.items()}
    planning=[]
    for dataset,stats in human.items():
        entry=dict(estimand='Coder-to-coder exact agreement on '+dataset,observed_agreement=stats['agreement'],completed_pairs=stats['n'],confidence=confidence,half_width=half_width)
        if half_width is not None:
            z=NormalDist().inv_cdf((1+confidence)/2)
            p=stats['agreement']
            raw=math.ceil(z*z*p*(1-p)/(half_width*half_width))
            conservative=math.ceil(z*z*.25/(half_width*half_width))
            entry.update(iid_plug_in_n=raw,iid_plug_in_rounded_n=max(rounding,math.ceil(raw/rounding)*rounding),
                         iid_conservative_n=conservative,iid_conservative_rounded_n=math.ceil(conservative/rounding)*rounding)
        planning.append(entry)
    return dict(first_batch_n=len(wanted),missing_labels=missing,core_labels_complete=not missing,
                missing_auxiliary_labels=auxiliary_missing,complete=not missing and not auxiliary_missing,
                auxiliary_agreement={k:agreement(*v) for k,v in auxiliary_pairs.items()},
                human_agreement=human,judge_vs_agreed_humans={k:agreement(*v) for k,v in consensus_judge.items()},
                multiple_to_target_false_positive_events=list_errors,
                multiple_to_target_unique_responses=len({r['sample_id'] for r in list_errors}),
                planning_inputs=planning,
                interpretation='Diagnostic first batch. Judge comparisons omit coder disagreements until adjudication. Do not treat this as final population validation.',
                judge_estimands='term_selected_meaning is multiclass choice agreement; cued_term_binary_target is target 0/1 on cued rows only and excludes C0. Neither is the pilot 54-judgment metric.',
                planning_note='Precision calculations, when requested, are IID proportion approximations, not a power calculation for kappa. Label stratification, unequal weights and repeated terms/authors require design-aware final uncertainty. Choose an estimand, desired precision or null/alternative, alpha and power before committing to a revised sample size.',
                strata=[dict(model=m,condition=c,set=s,predicted_label=l,n=n) for (m,c,s,l),n in sorted(Counter((r['model'],r['condition'],r['set'],r['predicted_label']) for r in wanted.values()).items())])


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('key','coder-1','coder-2','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--half-width',type=float);p.add_argument('--confidence',type=float,default=.95)
    a=p.parse_args(argv)
    def read(path):
        with path.open(newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
    result=checkpoint(read(a.key),read(a.coder_1),read(a.coder_2),half_width=a.half_width,confidence=a.confidence)
    a.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'complete':result['complete'],'output':str(a.output)}))


if __name__=='__main__':main()
