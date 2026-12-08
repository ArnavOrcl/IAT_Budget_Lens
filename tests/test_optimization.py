import json
import unittest
from unittest.mock import patch

import httpx

from agent_pipeline.local_transport import LocalQwenTransport
from agent_pipeline.optimize import optimize
from retrieval_pipeline.analysis import compare
from retrieval_pipeline.optimization import opportunities, simulate_budget


class SimulationTests(unittest.TestCase):
    def test_refund_cap_protection_and_ledger_reconciliation(self):
        report = compare('2026-11')
        choices = opportunities(report)
        option = next(key for key, value in choices.items() if value['merchant'] == 'Akazons')
        cuts = [dict(option_id=option, count=2)]
        result = simulate_budget(report, choices, cuts)

        self.assertEqual(result['savings_paise'], 300000)
        self.assertEqual(sum(c['proposed_paise'] for c in result['categories']),
                         result['projected_spending_paise'])
        self.assertEqual(result['projected_spending_paise'], report['actual_paise']-300000)
        self.assertEqual(compare('2026-11'), report)
        with self.assertRaisesRegex(ValueError, 'protected'):
            simulate_budget(report, choices, cuts, protected_categories=['Shopping'])
        with self.assertRaisesRegex(ValueError, 'distinct'):
            simulate_budget(report, choices, cuts * 2)


class NativeRecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_stream_carries_a_revised_plan_through_real_iat(self):
        from service_pipeline.app import app

        calls = []

        def native(request):
            prompt = json.loads(request.content)['prompt']
            calls.append(prompt)
            if len(calls) == 1:
                action = dict(tool='compare_periods', arguments={'category': 'Shopping'})
            elif len(calls) == 2:
                self.assertIn('"status":"COMPARED"', prompt)
                action = dict(tool='simulate_budget', arguments={'cuts': [{'option_id': 'C1', 'count': 1}]})
            elif len(calls) == 3:
                self.assertIn('"target_met":false', prompt)
                action = dict(tool='simulate_budget', arguments={'cuts': [{'option_id': 'C1', 'count': 29}]})
            elif len(calls) == 4:
                self.assertIn('Error invoking tool', prompt)
                action = dict(tool='simulate_budget', arguments={'cuts': [
                    {'option_id': 'C4', 'count': 1},
                    {'option_id': 'C1', 'count': 7},
                ]})
            else:
                self.assertIn('"target_met":true', prompt)
                action = dict(tool='DONE', arguments={})
            return httpx.Response(200, json=dict(done=True, response=json.dumps(action)))

        with patch('agent_pipeline.optimize.LocalQwenTransport',
                   lambda **kwargs: LocalQwenTransport(httpx.MockTransport(native), **kwargs)):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                         base_url='http://testserver') as client:
                response = await client.post('/optimize/stream', json={'month': '2026-11'})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.headers['content-type'].startswith('text/event-stream'))
        self.assertNotIn('content-encoding', response.headers)
        events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]

        result = events[-1]['data']
        self.assertEqual(result['status'], 'COMPLETE', result['error'])
        self.assertEqual(result['outcome'], 'TARGET_MET')
        self.assertEqual(result['plan']['receipt_id'], 'R3')
        self.assertEqual(len(calls), 5)
        self.assertTrue(any(event.get('node') == 'simulate_budget' and event['state'] == 'error'
                            for event in events if event['type'] == 'step'))
        simulations = [event for event in events if event.get('node') == 'simulate_budget'
                       and event['state'] == 'completed']
        self.assertEqual([event['receipt']['result']['target_met'] for event in simulations], [False, True])

    async def test_within_budget_model_can_finish_without_simulating(self):
        def native(request):
            self.assertIn('"net_budget_gap_paise": 0', json.loads(request.content)['prompt'])
            return httpx.Response(200, json=dict(done=True, response='{"tool":"DONE","arguments":{}}'))

        with patch('agent_pipeline.optimize.LocalQwenTransport',
                   lambda **kwargs: LocalQwenTransport(httpx.MockTransport(native), **kwargs)):
            result = await optimize('2026-06')

        self.assertEqual(result['status'], 'COMPLETE', result['error'])
        self.assertEqual(result['outcome'], 'WITHIN_BUDGET')
        self.assertIsNone(result['plan'])
