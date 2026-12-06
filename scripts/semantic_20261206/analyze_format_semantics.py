from pathlib import Path
from collections import Counter
import json,csv,hashlib
import numpy as np
import argparse
parser=argparse.ArgumentParser(description='Reproduce paired format-check semantic inference')
parser.add_argument('--input-dir',type=Path,required=True,help='Private format scoring records, new results and reused judgments')
parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args(); IN=args.input_dir.resolve(); OUT=args.out.resolve()
OUT.mkdir(parents=True,exist_ok=True)
records=[json.loads(l) for l in (IN/'format_records.jsonl').read_text().splitlines()]
new=json.loads((IN/'format_judgments/results.json').read_text())['judgments']
reused=json.loads((IN/'format_reused_judgments.json').read_text())
J={(e['id'],e['order']):e for e in new}
for e in reused:
 k=(e['scoring_id'],e['order']);assert k not in J;J[k]=e['judgment']
assert len(J)==720 and len(records)==360
I={(r['term_id'],r['cue_field'],r['arm']):r for r in records}
T=sorted({r['term_id'] for r in records});assert len(T)==60
for r in records:
 for order in ['AB','BA']:
  e=J[r['scoring_id'],order]
  assert e['status']=='ok' and e['prompt']['answer']==r['response_text']
  assert [a['id'] for a in e['prompt']['references']]==[r['field_a'] if a=='A' else r['field_b'] for a in order]
def v(r,order,metric):
 c=J[r['scoring_id'],order]['result']['choice']
 return int(c==r['cue_field']) if metric=='chose_target' else int(c=='multiple')
def write(name,rows):
 with (OUT/name).open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
arms=[]
for arm in ['original_C1','two_turn_C1','original_C2']:
 rs=[r for r in records if r['arm']==arm]
 conflicts=sum(J[r['scoring_id'],'AB']['result']['choice']!=J[r['scoring_id'],'BA']['result']['choice'] for r in rs)
 for order in ['AB','BA']:
  arms.append({'arm':arm,'order':order,'n':len(rs),'chosen':sum(v(r,order,'chose_target') for r in rs),'multiple':sum(v(r,order,'multiple') for r in rs),'choice_order_conflicts':conflicts})
comparisons=[];pairs=[]
for ci,(name,later,earlier) in enumerate([('format','two_turn_C1','original_C1'),('wording','original_C2','two_turn_C1')]):
 for oi,order in enumerate(['AB','BA']):
  for metric in ['chose_target','multiple']:
   for uncapped in [False,True]:
    term=[];n=up=down=0;av=[];bv=[]
    for t in T:
     ds=[]
     fields=sorted({r['cue_field'] for r in records if r['term_id']==t})
     for field in fields:
      a,b=I[t,field,later],I[t,field,earlier]
      if uncapped and (a['finish_reason']!='stop' or b['finish_reason']!='stop'):continue
      x,y=v(a,order,metric),v(b,order,metric);ds.append(x-y);n+=1;av.append(x);bv.append(y);up+=x>y;down+=x<y
      if metric=='chose_target' and not uncapped:pairs.append({'contrast':name,'order':order,'term_id':t,'field':field,'later_id':a['scoring_id'],'earlier_id':b['scoring_id'],'later':x,'earlier':y,'delta':x-y})
     if ds:term.append(float(np.mean(ds)))
    interval=[None,None]
    if metric=='chose_target':
     rng=np.random.default_rng(20261206+2*ci+oi+(100 if uncapped else 0))
     draws=np.array(term)[rng.integers(0,len(term),(10000,len(term)))].mean(axis=1)
     interval=np.quantile(draws,[.025,.975]).tolist()
    comparisons.append({'contrast':name,'order':order,'metric':metric,'exclude_capped':uncapped,'pairs':n,'terms':len(term),'earlier_rate':float(np.mean(bv)),'later_rate':float(np.mean(av)),'term_mean_delta':float(np.mean(term)),'ci_low':interval[0],'ci_high':interval[1],'zero_to_one':int(up),'one_to_zero':int(down)})
write('format_semantic_arms.csv',arms);write('format_semantic_comparisons.csv',comparisons);write('format_semantic_pairs.csv',pairs)
summary={'new_calls':len(new),'reused_calls':len(reused),'valid_calls':sum(e['status']=='ok' for e in J.values()),'plan_sha256':hashlib.sha256((Path(__file__).with_name('ANALYSIS_PLAN.md')).read_bytes()).hexdigest(),'arms':arms,'comparisons':comparisons}
(OUT/'format_semantic_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print('arms',arms)
for r in comparisons:
 if r['metric']=='chose_target':print(r)
