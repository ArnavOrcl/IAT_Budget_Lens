import unittest
from copy import deepcopy
from ingestion_pipeline.data import synthetic_data, validate
from retrieval_pipeline.analysis import compare, history, transactions


class ArithmeticTests(unittest.TestCase):
    def test_known_november_totals(self):
        r = compare('2026-11')
        self.assertEqual(r['budget_paise'], 3150000)
        self.assertEqual(r['actual_paise'], 3630000)
        self.assertEqual(r['net_deviation_paise'], 480000)
        self.assertEqual(r['gross_overspend_paise'], 500000)
        self.assertEqual(r['underspend_offset_paise'], 20000)
        self.assertEqual(r['net_deviation_paise'], r['gross_overspend_paise']-r['underspend_offset_paise'])

    def test_refund_transfer_and_evidence(self):
        r = compare('2026-11')
        shopping = next(c for c in r['categories'] if c['category']=='Shopping')
        self.assertEqual(shopping['actual_paise'], 580000)
        self.assertTrue(any(t['kind']=='refund' for t in shopping['evidence']))
        self.assertFalse(any(t['kind']=='transfer' for c in r['categories'] for t in c['evidence']))
        for c in r['categories']:
            self.assertEqual(c['actual_paise'],sum(t['amount_paise'] for t in c['evidence']))

    def test_history_has_no_future_leakage(self):
        h = history('2026-11','Dining')
        self.assertEqual([r['month'] for r in h['prior_months']],['2026-08','2026-09','2026-10'])
        self.assertEqual(h['average_paise'],370000)
        self.assertEqual(h['overspent_months'],3)
        self.assertIsNone(history('2026-06','Dining')['average_paise'])

    def test_validation(self):
        rows=synthetic_data()
        with self.assertRaises(ValueError): validate(rows+[deepcopy(rows[0])])
        with self.assertRaises(ValueError): transactions('2026-12')
        with self.assertRaises(ValueError): history('2026-11','Unknown')
        rows[0]['amount_paise']=1.5
        with self.assertRaises(ValueError): validate(rows)


class ServiceTests(unittest.TestCase):
    def test_offline_routes_and_validation(self):
        from fastapi.testclient import TestClient
        from service_pipeline.app import app
        with TestClient(app) as client:
            self.assertEqual(client.get('/report/2026-11').status_code,200)
            self.assertEqual(client.get('/report/2026-12').status_code,422)
            self.assertEqual(client.get('/ui/').status_code,200)
            self.assertEqual(client.post('/chat',json={'month':'2026-11','message':' '}).status_code,422)
            self.assertEqual(client.post('/chat',json={'month':'2026-12'}).status_code,422)
            self.assertIn('/chat',client.get('/openapi.json').json()['paths'])

    def test_actual_iat_configuration(self):
        from agent_pipeline.run_agent import config
        c=config()
        self.assertEqual(set(c.lambdas),{'query_spending','compare_periods','inspect_transactions'})


if __name__=='__main__': unittest.main()
