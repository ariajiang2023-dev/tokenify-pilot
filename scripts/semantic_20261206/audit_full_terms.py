"""Independent reconstruction of term scores and six-test Holm adjustment."""
from pathlib import Path
from collections import defaultdict, Counter
import csv, json, hashlib
import numpy as np
from scipy import stats
from analyze_format import holm

import argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--workspace', type=Path, required=True, help='Extracted private project archive root')
parser.add_argument('--out', type=Path, required=True, help='New output directory')
args=parser.parse_args()
ROOT=args.workspace.resolve(); OUT=args.out.resolve()
OUT.mkdir(parents=True, exist_ok=True)

RUN=ROOT/'outputs/Ollama_Tokenify_Full_Terms_AB_BA'
source=ROOT/'outputs/sft_review_update_20261115/responses_primary_extended.jsonl'
records={r['response_id']: r for line in source.read_text().splitlines()
         if (r:=json.loads(line))['set']=='terms'}
entries=json.loads((RUN/'judgments/results.json').read_text())['judgments']
assert len(entries)==3600 and len(records)==1800
judges={}
for e in entries:
    key=(e['id'],e['order']);assert key not in judges and e['status']=='ok'
    r=records[e['id']];assert e['prompt']['answer']==r['response_text']
    fields={'A':r['field_a'],'B':r['field_b']}
    assert [v['id'] for v in e['prompt']['references']]==[fields[t] for t in e['order']]
    mapping={v:k for k,v in fields.items()}
    obj=e['result'];judges[key]=(mapping.get(obj['choice'],obj['choice']),{mapping[k]:v for k,v in obj['mentioned'].items()})
assert set(judges)=={(rid,o) for rid in records for o in ['AB','BA']}
metrics=['chose_target','mentioned_target','listed_several']
cells=defaultdict(dict);separate=defaultdict(list);conflicts=[]
for rid,r in records.items():
    ab,ba=judges[rid,'AB'],judges[rid,'BA']
    if ab[0]!=ba[0]:conflicts.append({'response_id':rid,'term_id':r['term_id'],'condition':r['condition'],'AB':ab[0],'BA':ba[0]})
    for target in ('AB' if r['condition']=='C0' else [r['target']]):
        for metric in metrics:
            def value(j):
                return int(j[0]==target) if metric=='chose_target' else int(j[0]=='multiple') if metric=='listed_several' else int(j[1][target])
            a,b=value(ab),value(ba)
            for order,v in [('AB',a),('BA',b)]:separate[r['term_id'],r['condition'],metric,order].append(v)
            # Preserve the frozen complete-choice-agreement gate, including for mention flags.
            v=a if ab[0]==ba[0] and a==b else None
            key=(r['term_id'],r['condition'],metric)
            cell=(target,r['context_index']);assert cell not in cells[key]
            cells[key][cell]=v
required={(t,c) for t in 'AB' for c in range(6)}
complete={k:float(np.mean(list(v.values()))) for k,v in cells.items() if set(v)==required and None not in v.values()}
terms=sorted({r['term_id'] for r in records.values()});assert len(terms)==60
team=list(csv.DictReader((RUN/'completed_analysis/primary_rq1_comparisons.csv').open()))
computed=[]
for metric in metrics:
    for condition in ['C1','C2']:
        eligible=[t for t in terms if (t,'C0',metric) in complete and (t,condition,metric) in complete]
        delta=np.array([complete[t,condition,metric]-complete[t,'C0',metric] for t in eligible])
        test=stats.ttest_1samp(delta,0);ci=test.confidence_interval()
        prior=next(r for r in team if r['metric']==metric and r['condition']==condition)
        assert len(eligible)==int(prior['n_terms'])
        assert np.isclose(delta.mean(),float(prior['mean_difference']))
        assert np.isclose(test.pvalue,float(prior['p_value_two_sided']))
        computed.append({'condition':condition,'metric':metric,'n_terms':len(eligible),'mean_delta':float(delta.mean()),'ci95_low':float(ci.low),'ci95_high':float(ci.high),'t':float(test.statistic),'df':len(eligible)-1,'p_raw':float(test.pvalue),'included_terms':eligible})
for r,p in zip(computed,holm([r['p_raw'] for r in computed])):r['p_holm_six_tests']=p
for name,rows in [('rq1_inference_audited.csv',computed),('order_conflicts.csv',conflicts)]:
    with (OUT/name).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
per_order=[]
for order in ['AB','BA']:
    for condition in ['C0','C1','C2']:
        for metric in metrics:
            values=[float(np.mean(separate[t,condition,metric,order])) for t in terms]
            assert all(len(separate[t,condition,metric,order])==12 for t in terms)
            per_order.append({'order':order,'condition':condition,'metric':metric,'n_terms':60,'rate':float(np.mean(values))})
with (OUT/'rq1_per_order_descriptive.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(per_order[0]));w.writeheader();w.writerows(per_order)
summary={'calls':3600,'valid_calls':3600,'unique_responses':1800,'order_choice_conflicts':len(conflicts),'conflicts_by_condition':dict(Counter(r['condition'] for r in conflicts)),
 'order_choice_agreement':(1800-len(conflicts))/1800,'comparisons':computed,
 'multiplicity':'Holm across all six RQ1 contrasts (two cue conditions x three metrics), added after descriptive analysis; keep the original unadjusted results.',
 'limitation':'Complete-case estimates retain only 4-6 of 60 terms. Missingness depends on judge disagreement, so these are selected-subset diagnostics, not full-pool estimates. Independent human validation remains incomplete.',
 'clarification':'No separate clarification flags were scored; zero-valued asks/no_answer rows in team output are structural placeholders, not evidence of absence. Report their combined category only.',
 'results_sha256':hashlib.sha256((RUN/'judgments/results.json').read_bytes()).hexdigest()}
(OUT/'full_terms_audit.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps({k:v for k,v in summary.items() if k not in ['comparisons']},indent=2))
for r in computed: print(r['condition'],r['metric'],r['n_terms'],round(r['mean_delta'],4),round(r['p_holm_six_tests'],4))
