"""Synthetic numeric cases only; no project coding labels are fixtures."""
from dataclasses import replace
import csv
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from tokenify_analysis.validation_50_audit import (
    CodingRow, HEADERS, MODEL, InputError, audit, safe_audit, completeness,
    nominal_agreement, parse_label, read_judge_csv, read_xlsx, validate_key,
)


def fixture(choices=('A', 'A', 'A', 'B')):
    rows = [CodingRow(f'VAL50-{i:03d}', (f'Question {i}', f'Reference A {i}', f'Reference B {i}', f'Synthetic answer {i}'),
                      (choice, i % 2, (i+1) % 2, i % 2)) for i,choice in enumerate(choices,1)]
    master = [replace(row, labels=(None,)*4) for row in rows]
    key = [dict(sample_id=row.sample_id, response_id=f'response-{i}', model=MODEL, set='terms', condition='C0',
                field_a='computer_science', field_b='statistics', response_text_sha256=hashlib.sha256(row.text[3].encode()).hexdigest(),
                stratum_N=20, stratum_n=len(rows), design_weight=20/len(rows), inclusion_probability=len(rows)/20)
           for i,row in enumerate(rows)]
    return rows, master, key


class AgreementTests(unittest.TestCase):
    def test_known_unweighted_kappa(self):
        result = nominal_agreement(['A','A','A','B'], ['A','A','B','B'])
        self.assertEqual(result['raw_agreement'], .75)
        self.assertEqual(result['chance_agreement'], .5)
        self.assertEqual(result['kappa'], .5)

    def test_known_unequal_weight_contingency(self):
        result = nominal_agreement(['A','A','A','B'], ['A','A','B','B'], [1,1,3,3])
        self.assertEqual(result['raw_agreement'], .625)
        self.assertEqual(result['chance_agreement'], .4375)
        self.assertAlmostEqual(result['kappa'], 1/3)
        cells = {(x['left'],x['right']):x['weight'] for x in result['contingency']}
        self.assertEqual(cells, {('A','A'):2, ('A','B'):3, ('B','A'):0, ('B','B'):3})

    def test_constant_margin_kappa_is_unavailable(self):
        result = nominal_agreement(['A']*4, ['A']*4)
        self.assertEqual(result['raw_agreement'], 1)
        self.assertIsNone(result['kappa'])

    def test_zero_weight_and_missing_labels_rejected(self):
        with self.assertRaises(InputError):nominal_agreement(['A','B'], ['A','B'], [1,0])
        with self.assertRaises(InputError):nominal_agreement(['A',None], ['A','B'])


class AuditTests(unittest.TestCase):
    def test_complete_double_coding(self):
        one,master,key = fixture()
        two,_,_ = fixture(('A','A','B','B'))
        report = audit(one,two,key,master,expected_count=4)
        self.assertEqual(report['fully_coded_by_both_n'],4)
        self.assertEqual(report['human_human']['metrics']['human_meaning']['unweighted']['kappa'],.5)
        self.assertFalse(report['judge_human']['available'])

    def test_blank_coder_keeps_metrics_unavailable(self):
        one,master,key = fixture()
        report = audit(one,master,key,master,expected_count=4)
        self.assertEqual(report['fully_coded_by_both_n'],0)
        self.assertEqual(report['status'],'unavailable_incomplete_coding')
        self.assertNotIn('metrics',report['human_human'])

    def test_missing_row_is_unavailable_not_zero(self):
        one,master,key = fixture()
        report = safe_audit(one[:-1],one,key,master,expected_count=4)
        self.assertEqual(report['status'],'unavailable_input_error')
        self.assertFalse(report['available'])

    def test_invalid_choice_and_flag_are_not_imputed(self):
        one,master,key = fixture()
        bad = [replace(one[0],labels=('not-a-label',1,0,2)),*one[1:]]
        report = audit(one,bad,key,master,expected_count=4)
        self.assertFalse(report['human_human']['available'])
        self.assertEqual(report['coder_2']['fields']['human_meaning']['invalid'],1)
        self.assertEqual(report['coder_2']['fields']['human_asked_clarification']['invalid'],1)

    def test_all_four_fields_required(self):
        one,master,key = fixture()
        bad = [replace(one[0],labels=('A',1,None,0)),*one[1:]]
        report = audit(one,bad,key,master,expected_count=4)
        self.assertEqual(report['fully_coded_by_both_n'],3)
        self.assertNotIn('metrics',report['human_human'])

    def test_duplicate_id_wrong_text_and_wrong_order_rejected(self):
        one,master,key = fixture()
        variants = [[one[0],one[0],*one[2:]], [replace(one[0],text=('Changed',*one[0].text[1:])),*one[1:]], list(reversed(one))]
        for rows in variants:
            with self.subTest(rows=rows):
                report = safe_audit(rows,one,key,master,expected_count=4)
                self.assertEqual(report['status'],'unavailable_input_error')

    def test_wrong_response_version_hash_rejected(self):
        one,master,key = fixture()
        key[0]['response_text_sha256']='0'*64
        report = safe_audit(one,one,key,master,expected_count=4)
        self.assertEqual(report['status'],'unavailable_input_error')

    def test_private_weights_and_scope_checked(self):
        one,master,key=fixture()
        for field,value in [('design_weight',1),('inclusion_probability',0),('model','different-model'),('set','expertqa')]:
            bad=[dict(row) for row in key];bad[0][field]=value
            with self.subTest(field=field),self.assertRaises(InputError):validate_key(bad,master,4)

    def test_single_coder_is_never_gold(self):
        one,master,key=fixture()
        report=audit(one,one,key,master,judges={'AB':one},expected_count=4)
        self.assertFalse(report['judge_human']['AB']['available'])
        self.assertIn('adjudicated',report['judge_human']['AB']['reason'])

    def test_judge_per_order_and_list_as_choice(self):
        gold,master,key=fixture(('multiple','multiple','A','B'))
        ab=[replace(gold[0],labels=('A',*gold[0].labels[1:])),*gold[1:]]
        report=audit(gold,gold,key,master,adjudicated=gold,judges={'AB':ab,'BA':gold},expected_count=4)
        self.assertTrue(report['judge_human']['AB']['available'])
        errors=report['judge_human']['AB']['list_as_choice']
        self.assertEqual(errors['human_multiple_n'],2)
        self.assertEqual(errors['list_as_choice_numerator'],1)
        self.assertEqual(errors['unweighted_rate_among_human_multiple'],.5)
        self.assertFalse(errors['main_RQ1_false_target_available'])
        self.assertEqual(report['judge_human']['BA']['metrics']['human_meaning']['unweighted']['kappa'],1)

    def test_incomplete_judge_and_adjudication_are_unavailable(self):
        one,master,key=fixture()
        report=audit(one,one,key,master,adjudicated=master,judges={'AB':one},expected_count=4)
        self.assertFalse(report['judge_human']['AB']['available'])
        bad=[replace(one[0],labels=(None,*one[0].labels[1:])),*one[1:]]
        report=audit(one,one,key,master,adjudicated=one,judges={'AB':bad},expected_count=4)
        self.assertFalse(report['judge_human']['AB']['available'])

    def test_other_meaning_is_list_as_choice_but_not_reference_choice(self):
        gold,master,key=fixture(('multiple','multiple','A','B'))
        predicted=[replace(gold[0],labels=('other',*gold[0].labels[1:])),*gold[1:]]
        report=audit(gold,gold,key,master,adjudicated=gold,judges={'AB':predicted},expected_count=4)
        errors=report['judge_human']['AB']['list_as_choice']
        self.assertEqual(errors['list_as_choice_numerator'],1)
        self.assertEqual(errors['reference_choice_numerator_A_or_B'],0)

    def test_no_multiple_denominator_is_unavailable(self):
        gold,master,key=fixture()
        report=audit(gold,gold,key,master,adjudicated=gold,judges={'AB':gold},expected_count=4)
        errors=report['judge_human']['AB']['list_as_choice']
        self.assertFalse(errors['available'])
        self.assertIsNone(errors['unweighted_rate_among_human_multiple'])

    def test_boolean_and_fraction_flags_are_invalid(self):
        self.assertEqual(parse_label(False,1)[1],'invalid')
        self.assertEqual(parse_label(.5,1)[1],'invalid')
        self.assertEqual(parse_label('0',1),('0','valid'))


class ReaderTests(unittest.TestCase):
    def test_xlsx_reader_is_read_only_and_omits_notes(self):
        rows,_,_=fixture()
        grid=[HEADERS]+[(r.sample_id,*r.text,*r.labels,'Never export this note') for r in rows]
        sheet=MagicMock();sheet.iter_rows.return_value=iter(grid)
        book=MagicMock();book.sheetnames=['Blind coding'];book.__getitem__.return_value=sheet
        with patch('openpyxl.load_workbook',return_value=book) as load:
            result=read_xlsx(Path('synthetic.xlsx'))
        load.assert_called_once_with(Path('synthetic.xlsx'),read_only=True,data_only=False)
        self.assertEqual(result,rows);book.close.assert_called_once()

    def test_normalized_csv_strict_joins_and_order(self):
        rows,master,_=fixture()
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'judge.csv'
            def write(records):
                with path.open('w',newline='') as f:
                    writer=csv.writer(f);writer.writerow(['sample_id','choice','mentioned_a','mentioned_b','asked_clarification']);writer.writerows(records)
            data=[(r.sample_id,*r.labels) for r in rows]
            write(data);self.assertEqual(len(read_judge_csv(path,master)),4)
            for bad in [list(reversed(data)),[data[0],data[0],*data[2:]],data[:-1]]:
                write(bad)
                with self.assertRaises(InputError):read_judge_csv(path,master)


if __name__=='__main__':unittest.main()
