import asyncio
import json
import unittest
from unittest.mock import patch, AsyncMock
from types import SimpleNamespace
from langchain_core.messages import AIMessage
from retrieval_pipeline.investigation import query_spending,compare_periods,inspect_transactions,findings
from retrieval_pipeline.analysis import compare
from agent_pipeline.tools import InvestigationSession


class InvestigationTests(unittest.TestCase):
    def test_filtered_grouping_refunds_and_transfers(self):
        result=query_spending('2026-11','Shopping')
        self.assertEqual(result['totals']['net_paise'],580000)
        self.assertEqual(result['totals']['refund_paise'],-50000)
        self.assertEqual(result['totals']['expense_count'],3)
        self.assertEqual(sum(g['net_paise'] for g in result['groups']),580000)
        self.assertEqual(query_spending('2026-11','Housing')['totals']['net_paise'],1500000)
        weeks=query_spending('2026-11','Dining',group_by='week')
        self.assertEqual(sum(g['net_paise'] for g in weeks['groups']),520000)

    def test_frequency_and_size_reconcile(self):
        result=compare_periods('2026-11','Dining')
        self.assertEqual(result['baseline_month'],'2026-10')
        self.assertEqual(result['before']['expense_count'],14)
        self.assertEqual(result['after']['expense_count'],19)
        self.assertLess(result['after']['average_expense_paise'],result['before']['average_expense_paise'])
        self.assertEqual(result['frequency_effect_paise']+result['average_size_effect_paise']+result['refund_change_paise'],result['net_change_paise'])
        shopping=compare_periods('2026-11','Shopping')
        self.assertEqual(shopping['frequency_effect_paise']+shopping['average_size_effect_paise']+shopping['refund_change_paise'],230000)

    def test_baseline_and_id_boundaries(self):
        self.assertEqual(compare_periods('2026-06')['status'],'NO_BASELINE')
        with self.assertRaises(ValueError):compare_periods('2026-10',baseline_month='2026-11')
        with self.assertRaises(ValueError):inspect_transactions('2026-11',['TX-0001'])
        with self.assertRaises(ValueError):query_spending('2026-11',group_by='sql')
        row=inspect_transactions('2026-11',['TX-0178'])['transactions'][0]
        self.assertEqual(row['merchant'],'VoltNest Appliances')
        self.assertEqual(row['amount_paise'],280000)

    def test_session_limit_dedup_and_validation(self):
        session=InvestigationSession('2026-11')
        a=dict(category='Dining')
        self.assertEqual(json.loads(session.execute('compare_periods',a))['result']['status'],'COMPARED')
        self.assertEqual(json.loads(session.execute('compare_periods',a))['status'],'DUPLICATE')
        session.execute('query_spending',dict(category='Unknown'))
        session.execute('inspect_transactions',dict(category='Shopping'))
        self.assertEqual(len(session.receipts),3)
        self.assertEqual(json.loads(session.execute('query_spending',{}))['status'],'LIMIT_REACHED')
        self.assertEqual(session.receipts[1]['result']['status'],'ERROR')

    def test_python_findings_units_and_history(self):
        report=compare('2026-11')
        receipt=dict(tool='inspect_transactions',result=inspect_transactions('2026-11',['TX-0178']))
        answer=findings(report,[receipt])
        self.assertIn('₹4,800.00',answer)
        self.assertIn('3 of 3 prior months',answer)
        self.assertIn('TX-0178',answer)
        self.assertNotIn('paise',answer)


class RecoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_model_unavailable_is_not_agent_success(self):
        from agent_pipeline.run_agent import explain
        with patch('agent_pipeline.run_agent.IATAgentPipeline.instantiate',new=AsyncMock(side_effect=RuntimeError('offline fixture'))):
            result=await explain('2026-11','Explain Dining')
        self.assertEqual(result['status'],'EVIDENCE_ONLY')
        self.assertIn('₹4,800.00',result['answer'])
        self.assertEqual(result['tools'],[])

    async def test_tool_evidence_survives_later_model_failure(self):
        from agent_pipeline.run_agent import explain
        async def build(crate):
            session=crate.lambdas['compare_periods'].config
            async def run(**kwargs):
                session.execute('compare_periods',dict(category='Dining'))
                raise asyncio.TimeoutError()
            return SimpleNamespace(lowcode_pipeline_async=run)
        with patch('agent_pipeline.run_agent.IATAgentPipeline.instantiate',side_effect=build):
            result=await explain('2026-11','Why Dining?')
        self.assertEqual(result['status'],'PARTIAL')
        self.assertEqual(len(result['tools']),1)
        self.assertIn('expense count 14 → 19',result['answer'])

    async def test_success_uses_python_not_model_numerical_claims(self):
        from agent_pipeline.run_agent import explain
        async def build(crate):
            async def run(**kwargs):
                crate.lambdas['query_spending'].config.execute('query_spending',dict(category='Dining'))
                return SimpleNamespace(output={'messages':[AIMessage(content='DONE')]})
            return SimpleNamespace(lowcode_pipeline_async=run)
        with patch('agent_pipeline.run_agent.IATAgentPipeline.instantiate',side_effect=build):
            result=await explain('2026-11','Where did Dining spend go?')
        self.assertEqual(result['status'],'COMPLETE')
        self.assertIn('DashDish',result['answer'])
