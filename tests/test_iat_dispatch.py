"""Actual SDK graph/dispatch with mocked HTTP only; no local model needed."""
import json
import unittest
import logging
from unittest.mock import patch
import httpx
from agent_pipeline.local_transport import LocalQwenTransport


class NativeDispatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_direct_sdk_tool_wrapper(self):
        from iat_agent.lambdas.tools import IATTools
        from iat_agent.interfaces.pipeline import ChainType
        from agent_pipeline.run_agent import config
        from agent_pipeline.tools import InvestigationSession
        session=InvestigationSession('2026-11')
        crate=config(session)
        tools=await IATTools(ChainType.LANG_GRAPH_V2,logging.getLogger('offline-dispatch')).apply(crate.lambdas)
        receipt=json.loads(await tools['query_spending'].ainvoke({'category':'Dining'}))
        self.assertEqual(receipt['result']['status'],'FOUND')
        self.assertEqual(len(session.receipts),1)

    async def test_model_cannot_supply_fake_runtime_or_other_extra_fields(self):
        from agent_pipeline.tools import QueryInput
        from pydantic import ValidationError
        with self.assertRaises(ValidationError):QueryInput(category='Dining',runtime='fake')
        with self.assertRaises(ValidationError):QueryInput(category='Dining',execute='code')

    async def test_real_iat_executes_three_tools_and_stops(self):
        from agent_pipeline.run_agent import explain
        requests=[]
        events=[]
        actions=[dict(tool='query_spending',arguments={'category':'Dining'}),
                 dict(tool='compare_periods',arguments={'category':'Dining'}),
                 dict(tool='inspect_transactions',arguments={'transaction_ids':['TX-0148']})]
        def native(request):
            requests.append(json.loads(request.content))
            action=actions[min(len(requests)-1,2)]
            return httpx.Response(200,json=dict(done=True,done_reason='stop',response=json.dumps(action)))
        def expose_error(error,*args,**kwargs):
            raise error
        with patch('agent_pipeline.run_agent.LocalQwenTransport',lambda:LocalQwenTransport(httpx.MockTransport(native))),patch('langgraph.prebuilt.tool_node._handle_tool_error',side_effect=expose_error):
            result=await explain('2026-11','Investigate Dining changes and inspect the evidence',on_event=lambda node,state,**data:events.append(dict(node=node,state=state,**data)))
        diagnostic=str(result['error'])+'\n'+(requests[-1]['prompt'][-4000:] if requests else 'No adapter requests')
        self.assertEqual(result['status'],'COMPLETE',diagnostic)
        self.assertEqual([r['tool'] for r in result['tools']],['query_spending','compare_periods','inspect_transactions'],diagnostic)
        self.assertEqual(len(requests),3)
        finished=[e for e in events if e['state']=='completed' and 'receipt' in e]
        self.assertEqual([e['node'] for e in finished],['query_spending','compare_periods','inspect_transactions'])
        self.assertEqual([e['receipt']['receipt_id'] for e in finished],['R1','R2','R3'])
        self.assertEqual(events[-1]['node'],'python')
