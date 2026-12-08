"""Small per-request event queue; tool callbacks may originate on SDK threads."""
import asyncio
from threading import Lock
from time import perf_counter
from datetime import datetime,timezone


class ExecutionEvents:
    def __init__(self):
        self.loop=asyncio.get_running_loop()
        self.queue=asyncio.Queue()
        self.lock=Lock()
        self.sequence=0
        self.completions=0
        self.started=perf_counter()
        self.closed=False

    def emit(self,node,state,**details):
        with self.lock:
            if self.closed:return
            self.sequence+=1
            if state=='completed':self.completions+=1
            event=dict(type='step',sequence=self.sequence,node=node,state=state,
                       elapsed_seconds=round(perf_counter()-self.started,3),
                       timestamp=datetime.now(timezone.utc).isoformat(),**details)
            if state=='completed':event['completion_number']=self.completions
            self.loop.call_soon_threadsafe(self.queue.put_nowait,event)

    def result(self,payload):
        with self.lock:
            if not self.closed:
                self.loop.call_soon_threadsafe(self.queue.put_nowait,dict(type='result',data=payload))

    def close(self):
        with self.lock:self.closed=True
