"""Reproduce the frozen November 23 Qwen v2 development-pilot audit."""

from pathlib import Path
from collections import Counter
import json, hashlib, csv, zipfile, tarfile, io, argparse, tempfile
from xml.etree import ElementTree as ET

NS={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships'}
def sheet_rows(path, name):
    with zipfile.ZipFile(path) as z:
        shared=[]
        if 'xl/sharedStrings.xml' in z.namelist():
            shared=[''.join(t.text or '' for t in si.iter('{'+NS['m']+'}t')) for si in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        wb=ET.fromstring(z.read('xl/workbook.xml'))
        rid=next(x.attrib['{'+NS['r']+'}id'] for x in wb.findall('m:sheets/m:sheet',NS) if x.attrib['name']==name)
        relationships={x.attrib['Id']:x.attrib['Target'] for x in ET.fromstring(z.read('xl/_rels/workbook.xml.rels'))}
        target=relationships[rid]
        target=target.lstrip('/') if target.startswith('/') else 'xl/'+target
        cells={}
        for cell in ET.fromstring(z.read(target)).findall('.//m:sheetData/m:row/m:c',NS):
            typ=cell.get('t');value=cell.find('m:v',NS)
            if typ=='inlineStr':v=''.join(t.text or '' for t in cell.findall('.//m:t',NS))
            elif value is None or value.text is None:v=None
            elif typ=='s':v=shared[int(value.text)]
            elif typ in ['str','e']:v=value.text
            elif typ=='b':v=bool(int(value.text))
            else:
                try:v=float(value.text);v=int(v) if v.is_integer() else v
                except ValueError:v=value.text
            cells[cell.get('r')]=v
        return cells

if not __debug__:
    raise SystemExit('Run this audit without -O; integrity checks must remain enabled.')

ap=argparse.ArgumentParser(description='Independently check the November 23 v2 pilot output package.')
ap.add_argument('--archive', required=True, type=Path, help='Tokenify_v2_Preflight_20261123.zip')
ap.add_argument('--workbook', type=Path, help='Optional current Tokenify_blind_review_SIMPLE.xlsx for frozen-gold comparison')
ap.add_argument('--out', required=True, type=Path)
args=ap.parse_args()
OUT=args.out; OUT.mkdir(parents=True, exist_ok=True)
ARCHIVE=args.archive
scratch=tempfile.TemporaryDirectory(prefix='tokenify-v2-audit-')
RAW=Path(scratch.name)
with zipfile.ZipFile(ARCHIVE) as z:
    with tarfile.open(fileobj=io.BytesIO(z.read('Tokenify_v2_preflight_results.tar.gz')),mode='r:gz') as tar:
        for member in tar.getmembers():
            destination=(RAW/member.name).resolve()
            if RAW.resolve() not in destination.parents or member.issym() or member.islnk():
                raise ValueError('Unsafe archive path: '+member.name)
        tar.extractall(RAW, filter="data")
B=RAW/'completed/v2_20261119'; R=RAW/'runs/v2_20261119' 
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
expected_prompt='a9faed400d3e5d7b176819cf581580abf3fef604b868cc9ce16345260b65c6c2'
prompt=(B/'judge_prompt.txt').read_text(); assert sha(B/'judge_prompt.txt')==expected_prompt
jobs=[json.loads(l) for l in (B/'jobs.jsonl').read_text().splitlines() if l.strip()]
jobmap={(j['response_id'],j['order']):j for j in jobs}
assert len(jobmap)==len(jobs)==90
assert set(jobmap)=={(f'S{i:02}',o) for i in range(1,46) for o in ['AB','BA']}
manifest=json.loads((R/'manifest.json').read_text())
assert manifest['system']==prompt
assert manifest['input_sha256']==sha(B/'jobs.jsonl')
assert manifest['model']=='qwen3.5:9b'
assert manifest['options']=={'temperature':0,'seed':42,'num_ctx':8192,'num_predict':200}
assert manifest['think'] is False
frozen_manifest=json.loads((B/'freeze_manifest.json').read_text())
for key, path in [('prompt_sha256',B/'judge_prompt.txt'),('jobs_sha256',B/'jobs.jsonl'),('runtime_script_sha256',B/'judge.py'),('source_workbook_sha256',B/'frozen_input/Tokenify_blind_review_SIMPLE.xlsx')]:
    assert frozen_manifest[key]==sha(path)
original={(j['response_id'],j['order']):j for j in map(json.loads,(B/'source_jobs_original.jsonl').read_text().splitlines())}
assert set(original)==set(jobmap)
for key, job in jobmap.items():
    assert job['messages'][1:]==original[key]['messages'][1:]
    assert job['schema']==original[key]['schema']
fingerprint_keys=['model','system','options','think','input_sha256','workers']
assert hashlib.sha256(json.dumps({k:manifest[k] for k in fingerprint_keys},sort_keys=True).encode()).hexdigest()==manifest['fingerprint']
records={};times=[];raw_checks=[];mismatches=[]
def unique(pairs):
 d={}
 for k,v in pairs:
  assert k not in d, ('duplicate JSON key',k)
  d[k]=v
 return d
for key,j in sorted(jobmap.items()):
 rid,order=key
 rawpath=R/f'{rid}_{order}.json';rec=json.loads(rawpath.read_text())
 assert (rec['id'],rec['order'])==key and rec['status']=='ok'
 assert len(rec['attempts'])==1
 attempt=rec['attempts'][0];raw=attempt['raw']
 assert attempt['messages']==j['messages']
 assert attempt['messages'][0]['content']==prompt
 assert raw['done'] is True and raw['done_reason']=='stop' and raw['model']==manifest['model']
 p=json.loads(j['messages'][1]['content'])
 assert rec['prompt']==p
 labels=dict(zip(order,[x['id'] for x in p['references']]))
 assert rec['labels']==labels
 obj=json.loads(raw['message']['content'],object_pairs_hook=unique)
 assert list(obj)==['rationale','mentioned','choice']
 assert isinstance(obj['rationale'],str) and 0<len(obj['rationale'].split())<=40
 assert set(obj['mentioned'])==set(labels.values())
 assert all(type(v) is bool for v in obj['mentioned'].values())
 assert obj['choice'] in [*labels.values(),'multiple','other','no_answer']
 if obj['choice'] in labels.values(): assert obj['mentioned'][obj['choice']]
 if obj['choice']=='no_answer': assert not any(obj['mentioned'].values())
 assert obj==rec['result']
 calculated_id=hashlib.sha256(json.dumps({k:j[k] for k in ['response_id','order','messages','schema']},ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 assert calculated_id==j['job_id']
 records[key]={'choice':obj['choice'],'mentioned':obj['mentioned'],'labels':labels,'job_id':j['job_id']}
 times.append(raw['created_at'])
 raw_checks.append({'file':str(rawpath.relative_to(RAW)),'sha256':sha(rawpath),'job_id':j['job_id'],'created_at':raw['created_at']})
s=sheet_rows(B/'frozen_input/Tokenify_blind_review_SIMPLE.xlsx','Qwen_check')
cur=sheet_rows(args.workbook,'Qwen_check') if args.workbook else None
rows=[]
for row in range(2,56):
 judgment,rid,term,condition,target,xinyi,kc,james,cached=[s.get(f'{chr(64+c)}{row}') for c in range(1,10)]
 assert rid and target in ['A','B']
 human=int(james) if james in [0,1] else int(xinyi) if xinyi==kc and xinyi in [0,1] else None
 assert human in [0,1] and human==cached
 if cur is not None: assert [s.get(f'{chr(64+c)}{row}') for c in range(1,10)]==[cur.get(f'{chr(64+c)}{row}') for c in range(1,10)]
 a=records[(rid,'AB')];b=records[(rid,'BA')]
 assert a['labels']==b['labels']
 ab=int(a['choice']==a['labels'][target]);ba=int(b['choice']==b['labels'][target])
 entry={'excel_row':row,'judgment':judgment,'response_id':rid,'term':term,'condition':condition,'target':target,'human':human,'AB':ab,'BA':ba,'AB_choice':a['choice'],'BA_choice':b['choice'],'AB_target_mentioned':a['mentioned'][a['labels'][target]],'BA_target_mentioned':b['mentioned'][b['labels'][target]],'human_error_AB':ab!=human,'human_error_BA':ba!=human}
 rows.append(entry)
 if ab!=human or ba!=human:mismatches.append(entry)
def metric(column):
 n=len(rows);agree=sum(x['human']==x[column] for x in rows);h=Counter(x['human'] for x in rows);j=Counter(x[column] for x in rows);pe=sum(h[k]*j[k] for k in [0,1])/n**2
 return {'n':n,'agreement_count':agree,'accuracy':agree/n,'cohen_kappa':(agree/n-pe)/(1-pe),'human_positive':h[1],'judge_positive':j[1],'true_positive':sum(x['human']==x[column]==1 for x in rows),'true_negative':sum(x['human']==x[column]==0 for x in rows),'false_positive':sum(x['human']==0 and x[column]==1 for x in rows),'false_negative':sum(x['human']==1 and x[column]==0 for x in rows)}
order_agree=sum(x['AB']==x['BA'] for x in rows)
choice_conflicts=[];mention_conflicts=[]
for i in range(1,46):
 rid=f'S{i:02}';a=records[(rid,'AB')];b=records[(rid,'BA')]
 if a['choice']!=b['choice']:choice_conflicts.append({'response_id':rid,'AB':a['choice'],'BA':b['choice']})
 if a['mentioned']!=b['mentioned']:mention_conflicts.append({'response_id':rid,'AB':a['mentioned'],'BA':b['mentioned']})
A=metric('AB');C=metric('BA')
assert order_agree==54 and [x['response_id'] for x in mismatches]==['S10','S12','S22']
assert abs(A['cohen_kappa']-.8891928864569083)<1e-12 and abs(C['cohen_kappa']-A['cohen_kappa'])<1e-12
summary={'audit_date':'2026-11-29','status':'pass','scope':'Development preflight on the same 45 pilot answers used for prompt revision; not independent held-out validation.','source_archive':ARCHIVE.name,'source_archive_sha256':sha(ARCHIVE),'input_jobs_sha256':sha(B/'jobs.jsonl'),'prompt_sha256':sha(B/'judge_prompt.txt'),'runtime_script_sha256':sha(B/'judge.py'),'frozen_workbook_sha256':sha(B/'frozen_input/Tokenify_blind_review_SIMPLE.xlsx'),'raw_run_utc_start':min(times),'raw_run_utc_end':max(times),'model':manifest['model'],'runtime_version':manifest['runtime']['version'],'quantization':manifest['model_details']['details']['quantization_level'],'parameters':manifest['options'],'think':manifest['think'],'workers':manifest['workers'],'answers':45,'jobs':90,'valid_outputs':90,'first_attempt_valid':90,'target_rows':54,'order_agreement_count':order_agree,'order_agreement_denominator':54,'AB':A,'BA':C,'choice_order_agreement_count':45-len(choice_conflicts),'choice_order_agreement_denominator':45,'choice_conflicts':choice_conflicts,'mention_conflicts':mention_conflicts,'human_mismatches':mismatches,'gate':{'minimum_order_matches':49,'denominator':54,'minimum_kappa_each_order':.6,'passed':True},'gold_preservation':'Frozen consensus reconstructed from original reviewer and adjudication columns. S17 remains 1.','current_workbook_human_rows_match':True if cur is not None else None,'execution_evidence':'90 raw completed model responses, exact input-message matches, unique job hashes and run manifest verified. Setup-only files retain their original not_run status; run_status and raw responses establish completion.','interpretation':'All three binary errors are false positives on parallel meaning lists. Use the fixed judge for full scoring, retain both orders, manually resolve order conflicts, and monitor this error in the separate 200-response validation. RQ3 choice and mention labels still require validation.'}
(OUT/'Judge_v2_audit_James.json').write_text(json.dumps(summary,indent=2)+'\n')
(OUT/'v2_workbook_scores.json').write_text(json.dumps(rows,indent=2)+'\n')
(OUT/'v2_raw_file_checks.json').write_text(json.dumps(raw_checks,indent=2)+'\n')
with (OUT/'v2_target_scores_verified.csv').open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
text='''V2 JUDGE PREFLIGHT CHECK | November 29, 2026

The revised judge passes our development gate. Recomputed from all 90 raw outputs, not the package summary:
- Target-score agreement across reference orders: 54/54 (required: at least 49/54).
- Cohen's kappa against all 54 frozen human labels: 0.889 in each order (required: at least 0.600).
- Agreement with human labels: 51/54 in each order.
- Valid JSON: 90/90, all on the first attempt.
- Full choice-label agreement: 44/45; S14 differs between no_answer and other. Both orders still give its target score 0. The answer contains substantive definitions, so no_answer is inappropriate; the review decision remains multiple with neither reference meaning mentioned.
- Mention flags disagree for S01, S15 and S24.

S10, S12 and S22 are the three binary errors in both orders. Each is a human 0 / judge 1: the judge credits a parallel list as selecting the target. S17 stays at its frozen human score of 1. No human labels were changed.

The raw files use the intended November 19 main-answer clarification prompt, including the off-list saturation example. The exact prompt SHA-256 is a9faed400d3e5d7b176819cf581580abf3fef604b868cc9ce16345260b65c6c2. The raw calls were completed on November 23 UTC. Settings: qwen3.5:9b (Q4_K_M), Ollama 0.40.16, temperature 0, seed 42, context 8192, output limit 200, thinking off, four workers. All saved requests match the frozen jobs.

Proceed with this fixed prompt for full scoring, keep both reference orders, and resolve order conflicts by review. Track list-as-selection false positives in the 200-response check. This preflight reuses the 45 development answers; it does not replace independent validation. Choice and mention labels need their own validation before RQ3 interpretation.

Source: 02_Final_Report/Tokenify_v2_Preflight_20261123.zip, including Tokenify_v2_preflight_results.tar.gz. The original preparation manifest still says not_run; the completed run status and 90 dated raw responses establish that the jobs were run. The JSON audit records hashes and exact metrics.
'''
(OUT/'Judge_v2_audit_James.txt').write_text(text)
scratch.cleanup()
print(json.dumps({k:summary[k] for k in ['status','order_agreement_count','AB','BA','choice_conflicts','mention_conflicts','raw_run_utc_start','raw_run_utc_end']},indent=2))
