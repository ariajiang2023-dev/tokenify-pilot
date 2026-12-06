from pathlib import Path
from collections import Counter,defaultdict
import json,csv,hashlib
import numpy as np

import argparse
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--workspace', type=Path, required=True, help='Extracted private project archive root')
parser.add_argument('--out', type=Path, required=True, help='New output directory')
args=parser.parse_args()
ROOT=args.workspace.resolve(); OUT=args.out.resolve()
OUT.mkdir(parents=True, exist_ok=True)

source=ROOT/'outputs/sft_review_update_20261115/responses_primary_extended.jsonl'
R={r['response_id']:r for l in source.read_text().splitlines() if (r:=json.loads(l))['set']=='terms'}
entries=json.loads((ROOT/'outputs/Ollama_Tokenify_Full_Terms_AB_BA/judgments/results.json').read_text())['judgments']
J={}
for e in entries:
 r=R[e['id']];assert e['status']=='ok' and e['prompt']['answer']==r['response_text']
 m={r['field_a']:'A',r['field_b']:'B'}
 J[e['id'],e['order']]=m.get(e['result']['choice'],e['result']['choice'])
assert len(J)==3600
T=sorted({r['term_id'] for r in R.values()});assert len(T)==60
I={(r['term_id'],r['context_index'],r['condition'],r['target']):rid for rid,r in R.items()}
def val(label,target):return int(label==target)
def write(name,rows):
 with (OUT/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
rates=[];contrasts=[]
for cond in ['C0','C1','C2']:
 for order in ['AB','BA']:
  term=[];multi=[]
  for t in T:
   a=[(rid,r) for rid,r in R.items() if r['term_id']==t and r['condition']==cond]
   term.append(np.mean([np.mean([val(J[rid,order],target) for target in ('AB' if cond=='C0' else [r['target']])]) for rid,r in a]))
   multi.append(np.mean([J[rid,order]=='multiple' for rid,r in a]))
  rates.append({'condition':cond,'order':order,'n_terms':60,'chose_target':float(np.mean(term)),'multiple':float(np.mean(multi))})
for cond in ['C1','C2']:
 for order in ['AB','BA']:
  cued=next(r for r in rates if r['condition']==cond and r['order']==order);base=next(r for r in rates if r['condition']=='C0' and r['order']==order)
  contrasts.append({'condition':cond,'specification':order,'terms':60,'target_context_pairs':720,'mean_delta':cued['chose_target']-base['chose_target'],'lower':None,'upper':None})
 termdiff=[];kept=[];baseids=set();cueids=set()
 for t in T:
  d=[]
  for context in range(6):
   b=I[t,context,'C0','both']
   for target in 'AB':
    c=I[t,context,cond,target]
    if J[b,'AB']==J[b,'BA'] and J[c,'AB']==J[c,'BA']:
     delta=val(J[c,'AB'],target)-val(J[b,'AB'],target);d.append(delta);baseids.add(b);cueids.add(c)
     kept.append({'contrast':cond+'-C0','term_id':t,'context':context,'target':target,'cued_id':c,'C0_id':b,'delta':delta})
  if d:termdiff.append({'term_id':t,'n_pairs':len(d),'delta':float(np.mean(d))})
 contrasts.append({'condition':cond,'specification':'matched_order_consistent_cells','terms':len(termdiff),'target_context_pairs':len(kept),'mean_delta':float(np.mean([v['delta'] for v in termdiff])),'lower':None,'upper':None})
 write(cond+'_retained_cells.csv',kept);write(cond+'_retained_terms.csv',termdiff)
 # Optimize over whole-response labels. Each C0 response contributes two linked target assessments.
 for mode in ['observed_AB_or_BA','any_canonical_label']:
  lo=hi=0.;w=1/(60*12)
  for rid,r in R.items():
   if r['condition'] not in ['C0',cond]:continue
   ab,ba=J[rid,'AB'],J[rid,'BA']
   choices={ab} if ab==ba else ({ab,ba} if mode=='observed_AB_or_BA' else {'A','B','multiple','other','no_answer'})
   # C0 selection of either A or B contributes -1/720, never -2/720.
   contributions=[-w*int(label in 'AB') if r['condition']=='C0' else w*val(label,r['target']) for label in choices]
   lo+=min(contributions);hi+=max(contributions)
  assert lo<=hi
  for order in ['AB','BA']:
   observed=next(v['mean_delta'] for v in contrasts if v['condition']==cond and v['specification']==order)
   assert lo-1e-12<=observed<=hi+1e-12
  contrasts.append({'condition':cond,'specification':mode,'terms':60,'target_context_pairs':720,'mean_delta':None,'lower':lo,'upper':hi})
composition=[];cross=[]
for cond in ['ALL','C0','C1','C2']:
 ids=[rid for rid,r in R.items() if cond=='ALL' or r['condition']==cond]
 conflicts=[rid for rid in ids if J[rid,'AB']!=J[rid,'BA']]
 union=[rid for rid in ids if 'multiple' in [J[rid,'AB'],J[rid,'BA']]]
 involving=[rid for rid in conflicts if rid in union]
 composition.append({'condition':cond,'n':len(ids),'conflicts':len(conflicts),'conflict_rate':len(conflicts)/len(ids),'multiple_AB':sum(J[r,'AB']=='multiple' for r in ids),'multiple_BA':sum(J[r,'BA']=='multiple' for r in ids),'multiple_union':len(union),'conflicts_involving_multiple':len(involving),'fraction_of_conflicts_involving_multiple':len(involving)/len(conflicts),'conflict_rate_within_multiple_union':len(involving)/len(union),'conflict_rate_outside_multiple_union':(len(conflicts)-len(involving))/(len(ids)-len(union))})
 for (a,b),n in sorted(Counter((J[r,'AB'],J[r,'BA']) for r in ids).items()):cross.append({'condition':cond,'AB':a,'BA':b,'n':n})
write('full_order_rates.csv',rates);write('sensitivity_contrasts.csv',contrasts);write('conflict_composition.csv',composition);write('choice_cross_tabs.csv',cross)
summary={'plan_sha256':hashlib.sha256((Path(__file__).with_name('ANALYSIS_PLAN.md')).read_bytes()).hexdigest(),'contrasts':contrasts,'conflict_composition':composition,'limitations':'Post hoc descriptions. Ranges keep order-consistent labels fixed and are not bounds on human-verified semantic effects. Matched exclusion selects a subset and averages paired cells within term.'}
(OUT/'sensitivity_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
for c in contrasts:print(c)
print('composition',composition)
