"""Synthetic coverage for label sampling, blind coding and capped-response retries."""
import copy
import csv
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from tests.test_full_run import response, control
from tokenify_analysis.full_run_io import normalize_records
from tokenify_analysis.validation_lucy import make_label_sample, verify_freeze, main
from tokenify_analysis.validation_checkpoint import checkpoint
from tokenify_analysis.cap_resamples import next_attempts


def population():
    rows=[]
    for i in range(160):
        rows.append(response(f't{i}',f't{i}',condition='C1',target='A',label='multiple' if i%8==0 else 'A',model='m1' if i%2 else 'm2'))
    for i in range(80):
        rows.append(control(f'e{i}',f'e{i}',f'a{i}','C0',i%2,20,reference_answer='Reference.',model='m1' if i%3 else 'm2'))
    return normalize_records(rows)


class LabelSamplingTests(unittest.TestCase):
    def test_cli_freezes_disjoint_blank_packets_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);source=root/'responses.jsonl'
            source.write_text(''.join(json.dumps(r)+'\n' for r in population()))
            exclusions=root/'exclusions.json';exclusions.write_text('{}')
            freeze=root/'freeze.json';freeze.write_text(json.dumps(dict(frame_ready=True,response_versions_frozen=True,
                expected_models=['m1','m2'],input_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                judge_prompt_sha256='a'*64,residual_cap_policy='include final versions')))
            output=root/'sample';args=['--input',str(source),'--exclude-manifest',str(exclusions),'--freeze-manifest',str(freeze),'--output-dir',str(output),'--n','100','--first-n','30']
            main(args)
            def read(name):
                with (output/'blinded'/name/'coder_1.csv').open() as stream:return list(csv.DictReader(stream))
            first,later=read('first_50'),read('remaining')
            self.assertEqual((len(first),len(later)),(30,70))
            self.assertFalse({r['sample_id'] for r in first}&{r['sample_id'] for r in later})
            self.assertTrue(all(r['human_meaning']=='' for r in first+later))
            with self.assertRaisesRegex(ValueError,'overwrite'):main(args)

    def test_repeatability_label_coverage_and_blinding(self):
        rows=population();got=make_label_sample(rows,n=100,first_n=30)
        self.assertEqual(got,make_label_sample(list(reversed(rows)),n=100,first_n=30))
        self.assertEqual(len(got['blind_rows']),100)
        first=got['private_key'][:30]
        self.assertEqual({(r['set'],r['predicted_label']) for r in first},{('terms','A'),('terms','multiple'),('expertqa','correct'),('expertqa','incorrect')})
        forbidden={'model','condition','predicted_label','judge_ab','judge_ba','target','group_id','batch','response_id'}
        for row in got['blind_rows']:
            self.assertFalse(forbidden&set(row))
            self.assertTrue(all(v=='' for k,v in row.items() if k.startswith('human_')))
        self.assertAlmostEqual(sum(r['design_weight'] for r in got['private_key']),240)
        self.assertTrue(all(r['inclusion_probability']*r['design_weight']==1 for r in got['private_key']))
        self.assertNotIn('development_responses',got['metadata'])

    def test_missing_judgments_block_and_conflicts_remain(self):
        rows=population();term=next(r for r in rows if r['set']=='terms');term['judge_ba']='B'
        got=make_label_sample(rows,n=100,first_n=30)
        self.assertIn('order_conflict',{r['predicted_label'] for r in got['private_key']})
        term['judge_ba']=None
        with self.assertRaisesRegex(ValueError,'Both reference-order'):make_label_sample(rows,n=100,first_n=30)
        rows=population();next(r for r in rows if r['set']=='expertqa')['correct']=None
        with self.assertRaisesRegex(ValueError,'correctness'):make_label_sample(rows,n=100,first_n=30)

    def test_prior_review_exclusions_and_insufficient_cells(self):
        rows=population()
        got=make_label_sample(rows,n=100,first_n=30,exclude_manifest={'term_ids':['t8'],'author_ids':['a1']})
        self.assertEqual(got['metadata']['development_manifest_excluded'],2)
        self.assertFalse(any(r['group_id'] in {'term:t8','author:a1'} for r in got['private_key']))
        with self.assertRaisesRegex(ValueError,'strata exceed'):make_label_sample(rows,n=3,first_n=2)

    def test_freeze_blocks_incomplete_model_frame_and_hash(self):
        rows=population();freeze=dict(frame_ready=True,response_versions_frozen=True,expected_models=['m1','m2'],input_sha256='hash',residual_cap_policy='include final attempts',judge_prompt_sha256='a'*64)
        verify_freeze(freeze,rows,'hash')
        for update in ({'frame_ready':False},{'expected_models':['m1']},{'input_sha256':'wrong'}):
            with self.assertRaises(ValueError):verify_freeze({**freeze,**update},rows,'hash')

    def test_checkpoint_blank_then_agreement_false_positive_and_precision(self):
        sample=make_label_sample(population(),n=100,first_n=30)
        blank=sample['blind_rows'][:30]
        result=checkpoint(sample['private_key'],blank,blank)
        self.assertFalse(result['complete']);self.assertEqual(len(result['missing_labels']),60)
        one=copy.deepcopy(blank);two=copy.deepcopy(blank);mapping={r['sample_id']:r for r in sample['private_key']}
        for a,b in zip(one,two):
            k=mapping[a['sample_id']]
            field='human_meaning' if k['set']=='terms' else 'human_correct'
            value='multiple' if k['set']=='terms' else str(k['judge_correct'])
            a[field]=b[field]=value
            for aux in ['human_asked_clarification']+(['human_mentioned_a','human_mentioned_b'] if k['set']=='terms' else []):a[aux]=b[aux]='No'
        result=checkpoint(sample['private_key'],one,two,half_width=.1)
        self.assertTrue(result['complete']);self.assertGreater(result['multiple_to_target_unique_responses'],0)
        one[0]['human_asked_clarification']=''
        partial=checkpoint(sample['private_key'],one,two)
        self.assertTrue(partial['core_labels_complete']);self.assertFalse(partial['complete'])
        self.assertEqual(result['human_agreement']['terms']['agreement'],1)
        self.assertTrue(all(r['iid_conservative_rounded_n']%50==0 for r in result['planning_inputs']))
        one[0]['sample_id']='wrong'
        with self.assertRaises(ValueError):checkpoint(sample['private_key'],one,two)


class CapResampleTests(unittest.TestCase):
    jobs=[{'id':'a','turns':[{'role':'user','text':'Question'}]}]
    register={'rows':[{'id':'a','response_id':'old'}]}
    def attempt(self,n,truncated=True):
        return dict(id=f'a_resample_{n}',resample_of_job_id='a',resample_attempt=n,prior_response_id='old',response_id=f'new{n}',response_text='answer',truncated=truncated,finish_reason='length' if truncated else 'stop')
    def test_sequential_stop_and_exhaustion(self):
        got=next_attempts(self.jobs,self.register,[])
        self.assertEqual(got['jobs'][0]['id'],'a_resample_1')
        self.assertEqual(got['jobs'][0]['generation_job_id'],'a')
        got=next_attempts(self.jobs,self.register,[self.attempt(1)])
        self.assertEqual(got['jobs'][0]['resample_attempt'],2)
        got=next_attempts(self.jobs,self.register,[self.attempt(1),self.attempt(2,False)])
        self.assertFalse(got['jobs']);self.assertEqual(got['replacements'][0]['new_response_id'],'new2')
        got=next_attempts(self.jobs,self.register,[self.attempt(i) for i in (1,2,3)])
        self.assertEqual(len(got['exhausted']),1);self.assertFalse(got['jobs'])
        self.assertEqual(got['status'],'needs_residual_cap_decision')
    def test_bad_provenance_gaps_duplicates_and_post_success(self):
        bad={**self.attempt(1),'prior_response_id':'other'}
        for attempts in ([bad],[{**self.attempt(1,False),'response_text':None}],[self.attempt(2)],[self.attempt(1),self.attempt(1)],[self.attempt(1,False),self.attempt(2)]):
            with self.assertRaises(ValueError):next_attempts(self.jobs,self.register,attempts)


if __name__=='__main__':unittest.main()
