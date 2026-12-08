import json
import unittest
from unittest.mock import patch

import httpx

from agent_pipeline.local_transport import LocalQwenTransport
from retrieval_pipeline.goal import current_month, evaluate_goal, goal_baseline, month_index, month_label


class GoalArithmeticTests(unittest.TestCase):
    def test_shortfall_alternatives_and_roadmap_reconcile(self):
        goal = dict(target_paise=100000, saved_paise=10000, income_paise=3100000,
                    baseline_expenses_paise=3070000, other_commitments_paise=5000,
                    first_month='2027-01', deadline='2027-03')
        plan = evaluate_goal(goal, {}, [])
        self.assertFalse(plan['target_met'])
        self.assertEqual(plan['monthly_capacity_paise'], 25000)
        self.assertEqual(plan['target_gap_paise'], 15000)
        self.assertEqual(plan['alternative_deadline'], '2027-04')
        self.assertEqual(plan['roadmap'][-1]['balance_paise'], plan['attainable_paise'])

    def test_only_recurring_unprotected_choices_are_available(self):
        _, history, options = goal_baseline('2026-11', ['Dining'])
        names = {item['merchant'] for item in options.values()}
        self.assertEqual([item['month'] for item in history], ['2026-09', '2026-10', '2026-11'])
        self.assertIn('GoCabby', names)
        self.assertNotIn('MetroHop', names)
        self.assertNotIn('DashDish', names)
        self.assertNotIn('VoltNest Appliances', names)


class GoalRouteTests(unittest.IsolatedAsyncioTestCase):
    def payload(self):
        return dict(month='2026-11', target_paise=50000,
                    deadline=month_label(month_index(current_month()) + 2))

    async def request_goal(self, payload):
        from service_pipeline.app import app

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url='http://testserver') as client:
            response = await client.post('/goal/stream', json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertNotIn('content-encoding', response.headers)
        return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith('data: ')]

    async def test_missing_income_requests_clarification_without_model_calls(self):
        with patch('agent_pipeline.plan_goal.LocalQwenTransport', side_effect=AssertionError('No model needed')):
            events = await self.request_goal(self.payload())
        self.assertEqual(events[-1]['data']['status'], 'CLARIFICATION')
        self.assertFalse(any(event.get('node') == 'qwen' for event in events))

    async def test_real_iat_revises_using_tool_feedback(self):
        calls = []

        def native(request):
            prompt = json.loads(request.content)['prompt']
            calls.append(prompt)
            if len(calls) == 1:
                action = dict(tool='evaluate_goal', arguments={'cuts': []})
            elif len(calls) == 2:
                self.assertIn('"target_gap_paise":50000', prompt)
                action = dict(tool='evaluate_goal', arguments={'cuts': [{'option_id': 'C1', 'count': 1}]})
            else:
                self.assertIn('"target_met":true', prompt)
                action = dict(tool='DONE', arguments={})
            return httpx.Response(200, json=dict(done=True, response=json.dumps(action)))

        baseline, *_ = goal_baseline('2026-11', [])
        with patch('agent_pipeline.plan_goal.LocalQwenTransport',
                   lambda **kwargs: LocalQwenTransport(httpx.MockTransport(native), **kwargs)):
            events = await self.request_goal(dict(self.payload(), income_paise=baseline))
        result = events[-1]['data']
        self.assertEqual(result['status'], 'COMPLETE', result['error'])
        self.assertEqual(result['outcome'], 'FEASIBLE')
        self.assertEqual(result['plan']['result']['roadmap'][-1]['balance_paise'], 50000)
        evaluations = [event for event in events if event.get('node') == 'evaluate_goal'
                       and event['state'] == 'completed']
        self.assertEqual([event['receipt']['result']['target_met'] for event in evaluations], [False, True])
