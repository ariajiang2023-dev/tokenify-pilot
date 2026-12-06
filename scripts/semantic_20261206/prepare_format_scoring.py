from pathlib import Path
import json, csv, io, tarfile, zipfile, hashlib, copy, shutil

import argparse
parser=argparse.ArgumentParser(description='Prepare paired semantic jobs and verify exact reuse')
parser.add_argument('--workspace',type=Path,required=True)
parser.add_argument('--format-archive',type=Path,required=True)
parser.add_argument('--out',type=Path,required=True)
args=parser.parse_args(); ROOT=args.workspace.resolve(); OUT=args.out.resolve()
OUT.mkdir(parents=True,exist_ok=True)
shutil.copy2(Path(__file__).with_name('ANALYSIS_PLAN.md'),OUT/'ANALYSIS_PLAN.md')
RUN=ROOT/'outputs/Ollama_Tokenify_Full_Terms_AB_BA'
sha=lambda b:hashlib.sha256(b).hexdigest()
source={r['response_id']:r for l in (ROOT/'outputs/sft_review_update_20261115/responses_primary_extended.jsonl').read_text().splitlines() if (r:=json.loads(l))['set']=='terms'}
oldjobs=[json.loads(l) for l in (RUN/'judge_jobs_3600_AB_BA.jsonl').read_text().splitlines()]
templates={(source[j['response_id']]['term_id'],j['order']):j for j in oldjobs}
saved=json.loads((RUN/'judgments/results.json').read_text())
config=saved['config']
assert config['model']=='qwen3.5:9b-q4_K_M' and config['options']=={'temperature':0,'seed':42,'num_ctx':8192,'num_predict':200} and config['think'] is False
system=(RUN/'judge_prompt.txt').read_text()
assert config['system']==system
def key(prompt):return json.dumps(prompt,sort_keys=True,ensure_ascii=False)
lookup={(e['order'],key(e['prompt'])):e for e in saved['judgments'] if e['status']=='ok'}
with zipfile.ZipFile(ROOT/'outputs/Tokenify_120_Format_Check_20261201.zip') as z:
    baseline={r['id']:r for line in z.read('original_512_comparators.jsonl').splitlines() if (r:=json.loads(line))}
    pairs=list(csv.DictReader(io.StringIO(z.read('paired_jobs.csv').decode())))
archive=args.format_archive.resolve()
with tarfile.open(archive) as z:
    new={r['id']:r for line in z.extractfile('format120_20261201/results/responses.jsonl').read().splitlines() if (r:=json.loads(line))}
records=[];jobs=[];reused=[]
for pair in pairs:
    for arm,idkey in [('original_C1','original_C1_job_id'),('two_turn_C1','two_turn_C1_job_id'),('original_C2','original_C2_job_id')]:
        raw=(new if arm=='two_turn_C1' else baseline)[pair[idkey]]
        assert raw['term_id']==pair['term_id'] and raw['cue_field']==pair['cue_field'] and raw['context_index']==0
        rid=sha((raw['id']+'\n'+raw['response_text']).encode())
        r={**raw,'scoring_id':rid,'arm':arm,'answer_sha256':sha(raw['response_text'].encode())}
        records.append(r)
        for order in ['AB','BA']:
            j=copy.deepcopy(templates[raw['term_id'],order])
            p=json.loads(j['messages'][1]['content']);p['answer']=raw['response_text']
            assert p['term']==raw['term'] and j['messages'][0]['content']==system
            # Reference text comes from the frozen full-run scoring job for this same term.
            j['response_id']=rid;j['job_id']=sha((rid+order).encode());j['messages'][1]['content']=json.dumps(p,ensure_ascii=False)
            prior=lookup.get((order,key(p)))
            if prior:
                reused.append({'scoring_id':rid,'source_id':prior['id'],'order':order,'judgment':prior})
            else:jobs.append(j)
assert len(records)==360 and len({r['scoring_id'] for r in records})==360
assert len(jobs)+len(reused)==720
OUT.mkdir(exist_ok=True)
(OUT/'format_records.jsonl').write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in records))
(OUT/'format_new_jobs.jsonl').write_text(''.join(json.dumps(j,ensure_ascii=False)+'\n' for j in jobs))
(OUT/'format_reused_judgments.json').write_text(json.dumps(reused,ensure_ascii=False))
for name in ['judge_local_parallel2.py','judge_prompt.txt']:shutil.copy2(RUN/name,OUT/name)
manifest={'new_calls':len(jobs),'reused_calls':len(reused),'records':len(records),'plan_sha256':sha((OUT/'ANALYSIS_PLAN.md').read_bytes()),'archive_sha256':sha(archive.read_bytes()),'system_sha256':sha(system.encode()),'new_job_sha256':sha((OUT/'format_new_jobs.jsonl').read_bytes()),'reuse_rule':'exact answer and reference payload; identical frozen system/model/options/think; no resampling of valid old results'}
(OUT/'format_preparation_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps(manifest,indent=2))
