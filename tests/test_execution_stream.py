import asyncio
import json
import unittest
from unittest.mock import patch
from service_pipeline.execution_events import ExecutionEvents


class EventTests(unittest.IsolatedAsyncioTestCase):
    async def test_thread_events_are_ordered_and_only_completions_get_numbers(self):
        trace=ExecutionEvents()
        trace.emit('qwen','started')
        await asyncio.to_thread(trace.emit,'query_spending','completed',receipt={'receipt_id':'R1'})
        trace.emit('qwen','error')
        events=[await asyncio.wait_for(trace.queue.get(),1) for _ in range(3)]
        self.assertEqual([e['sequence'] for e in events],[1,2,3])
        self.assertNotIn('completion_number',events[0])
        self.assertEqual(events[1]['completion_number'],1)
        self.assertNotIn('completion_number',events[2])
        trace.close();trace.emit('response','completed')
        self.assertTrue(trace.queue.empty())


class StreamTests(unittest.IsolatedAsyncioTestCase):
    def fixture(self):
        return dict(status='COMPLETE',answer='Verified findings',display={},report={},tools=[],error=None,explanation_label='Test')

    async def test_events_are_readable_before_investigation_finishes(self):
        from service_pipeline.app import stream_investigation,BudgetRequest,lock
        release=asyncio.Event()
        async def investigate(month,question,on_event=None):
            on_event('qwen','started')
            await release.wait()
            on_event('qwen','completed')
            return self.fixture()
        with patch('service_pipeline.app.explain',side_effect=investigate):
            response=await stream_investigation(BudgetRequest(month='2026-11'))
            iterator=response.body_iterator
            first=json.loads((await anext(iterator)).removeprefix('data: ').strip());second=json.loads((await anext(iterator)).removeprefix('data: ').strip())
            self.assertEqual(first['node'],'request')
            self.assertEqual(second['state'],'started')
            self.assertTrue(lock.locked())
            self.assertFalse(release.is_set())
            release.set()
            remaining=[json.loads(line.removeprefix('data: ').strip()) async for line in iterator]
        self.assertEqual(remaining[-1]['type'],'result')
        self.assertEqual(remaining[-1]['data']['status'],'COMPLETE')
        self.assertEqual(remaining[-2]['node'],'response')
        self.assertFalse(lock.locked())

    async def test_full_app_flushes_events_before_completion_even_with_gzip_accepted(self):
        """Regression: body_iterator tests alone miss middleware compression buffers."""
        from service_pipeline.app import app,lock
        release=asyncio.Event();received=asyncio.Event();sent=[];body_sent=False
        async def investigate(month,question,on_event=None):
            on_event('qwen','started')
            await release.wait()
            on_event('qwen','completed')
            return self.fixture()
        scope=dict(type='http',asgi={'version':'3.0','spec_version':'2.4'},http_version='1.1',
                   method='POST',scheme='http',path='/chat/stream',raw_path=b'/chat/stream',
                   query_string=b'',root_path='',server=('127.0.0.1',8012),client=('127.0.0.1',12345),
                   headers=[(b'host',b'127.0.0.1:8012'),(b'content-type',b'application/json'),(b'accept-encoding',b'gzip')])
        async def receive():
            nonlocal body_sent
            if not body_sent:
                body_sent=True
                return dict(type='http.request',body=b'{"month":"2026-11"}',more_body=False)
            await asyncio.Event().wait()
        async def send(message):
            sent.append(message)
            if message['type']=='http.response.body' and b'"node": "qwen"' in message.get('body',b''):
                received.set()
        with patch('service_pipeline.app.explain',side_effect=investigate):
            task=asyncio.create_task(app(scope,receive,send))
            try:
                await asyncio.wait_for(received.wait(),3)
                self.assertFalse(task.done())
                self.assertFalse(release.is_set())
                headers=dict(next(m['headers'] for m in sent if m['type']=='http.response.start'))
                self.assertNotIn(b'content-encoding',headers)
                self.assertTrue(headers[b'content-type'].startswith(b'text/event-stream'))
                early=b''.join(m.get('body',b'') for m in sent)
                self.assertIn(b'data:',early)
                self.assertNotIn(b'"type": "result"',early)
            finally:
                release.set()
                await asyncio.wait_for(task,3)
        self.assertFalse(lock.locked())

    async def test_disconnected_stream_cancels_work_and_releases_lock(self):
        from service_pipeline.app import stream_investigation,BudgetRequest,lock
        cancelled=asyncio.Event()
        async def investigate(month,question,on_event=None):
            try:await asyncio.Event().wait()
            finally:cancelled.set()
        with patch('service_pipeline.app.explain',side_effect=investigate):
            response=await stream_investigation(BudgetRequest(month='2026-11'))
            await anext(response.body_iterator)
            await response.body_iterator.aclose()
        self.assertTrue(cancelled.is_set())
        self.assertFalse(lock.locked())
