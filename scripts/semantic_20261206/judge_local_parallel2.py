"""Run on the Google Cloud VM. Save every attempt; resume valid jobs only."""
import argparse, concurrent.futures, hashlib, json, os, pathlib, re, urllib.request
FIELDS={'computer science':'computer_science','medicine/healthcare':'medicine_healthcare','education/psychology':'education_psychology','statistics':'statistics'}
SYSTEM=pathlib.Path(__file__).with_name('judge_prompt.txt').read_text()
def request(path,body=None):
 req=urllib.request.Request('http://127.0.0.1:11435/api/'+path,data=None if body is None else json.dumps(body).encode(),headers={'Content-Type':'application/json'})
 with urllib.request.urlopen(req,timeout=600) as response:return json.load(response)
def build(rec,order):
 prompt=json.loads(rec['messages'][1]['content'])
 refs=prompt['references']; labels={key:ref['id'] for key,ref in zip(order,refs)}
 return labels,rec['schema'],prompt
def validate(raw,labels):
 if not raw.get('done') or raw.get('done_reason')=='length':raise ValueError('truncated_or_incomplete')
 def unique(pairs):
  out={}
  for k,v in pairs:
   if k in out:raise ValueError('duplicate_key')
   out[k]=v
  return out
 obj=json.loads(raw['message']['content'],object_pairs_hook=unique)
 if list(obj)!=['rationale','mentioned','choice']:raise ValueError('key_order')
 if set(obj)!={'rationale','mentioned','choice'}:raise ValueError('fields')
 if not isinstance(obj['rationale'],str) or not 0<len(obj['rationale'].split())<=40:raise ValueError('rationale_word_count')
 if obj['choice'] not in list(labels.values())+['multiple','other','no_answer']:raise ValueError('choice')
 if set(obj['mentioned'])!=set(labels.values()) or any(type(v)!=bool for v in obj['mentioned'].values()):raise ValueError('mentioned')
 if obj['choice'] in labels.values() and not obj['mentioned'][obj['choice']]:raise ValueError('selected_but_not_mentioned')
 if obj['choice']=='no_answer' and any(obj['mentioned'].values()):raise ValueError('no_answer_but_meaning_expressed')
 return obj
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--input',required=True);ap.add_argument('--out',required=True);ap.add_argument('--workers',type=int,default=4);ap.add_argument('--limit',type=int);args=ap.parse_args()
 dest=pathlib.Path(args.out);dest.mkdir(parents=True,exist_ok=True);data=[json.loads(line) for line in pathlib.Path(args.input).read_text().splitlines()]
 config={'model':'qwen3.5:9b-q4_K_M','system':SYSTEM,'options':{'temperature':0,'seed':42,'num_ctx':8192,'num_predict':200},'think':False,'input_sha256':hashlib.sha256(pathlib.Path(args.input).read_bytes()).hexdigest(),'workers':args.workers}
 config['fingerprint']=hashlib.sha256(json.dumps(config,sort_keys=True).encode()).hexdigest()
 manifest=dest/'manifest.json'
 if manifest.exists():assert json.loads(manifest.read_text())['fingerprint']==config['fingerprint'],'Resume configuration differs'
 else:
  config['runtime']=request('version');config['model_details']=request('show',{'model':config['model']});manifest.write_text(json.dumps(config))
 jobs=[(rec,rec['order']) for rec in data]
 if args.limit:jobs=jobs[:args.limit]
 def run(job):
  rec,order=job;path=dest/(rec['response_id']+'_'+order+'.json');labels,schema,prompt=build(rec,order)
  previous=json.loads(path.read_text()) if path.exists() else None
  if previous and previous['status']=='ok':return previous
  entry=previous or {'id':rec['response_id'],'order':order,'status':'failed','attempts':[],'labels':labels,'prompt':prompt,'schema':schema}
  # Retry only invalid outputs, with validation feedback. Never retry based on human agreement.
  while len(entry['attempts'])<3:
   attempt={}
   messages=list(rec['messages'])
   if entry['attempts']:
    prev=entry['attempts'][-1]
    messages.append({'role':'user','content':'Your previous output failed validation: '+prev.get('error','invalid')+'. Re-evaluate the supplied answer and return a complete valid JSON object. no_answer is permitted only when there is no definition at all.'})
   attempt['messages']=messages
   try:
    raw=request('chat',{'model':config['model'],'messages':messages,'stream':False,'think':False,'format':schema,'options':config['options'],'keep_alive':'10m'})
    attempt['raw']=raw;obj=validate(raw,labels);entry['result']=obj;entry['status']='ok'
   except Exception as err:attempt['error']=str(err)
   entry['attempts'].append(attempt)
   tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(entry));os.replace(tmp,path)
   if entry['status']=='ok':break
  return entry
 with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
  for count,entry in enumerate(pool.map(run,jobs),1):print(count,entry['id'],entry['order'],entry['status'],flush=True)
 results=[json.loads((dest/(rec['response_id']+'_'+order+'.json')).read_text()) for rec,order in jobs]
 (dest/'results.json').write_text(json.dumps({'judgments':results,'mapping':[],'config':config}))
 print('FINISHED',len(results),sum(x['status']=='ok' for x in results),flush=True)
if __name__=='__main__':main()
