import asyncio
import json
from contextlib import suppress
from pathlib import Path
from typing import Literal
from uuid import uuid4
from fastapi import HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import ConfigDict, Field, field_validator
from iat_service.iat_app import IATApp
from iat_service.router import IATRouter
from iat_service.models import IATRequest, IATResponse, IATServiceConfig, IATAppRouters, IATRouterArgs
from agent_pipeline.run_agent import explain
from agent_pipeline.optimize import optimize
from agent_pipeline.plan_goal import plan_goal
from retrieval_pipeline.analysis import compare
from retrieval_pipeline.goal import current_month, month_index
from ingestion_pipeline.data import MONTHS
from service_pipeline.execution_events import ExecutionEvents


class BudgetRequest(IATRequest):
    model_config = ConfigDict(alias_generator=None, extra='forbid')
    month: str = Field(pattern=r'^2026-(06|07|08|09|10|11)$')
    message: str = Field(default='Explain my budget deviation.', min_length=1, max_length=600)

    @field_validator('message')
    @classmethod
    def nonempty(cls, value):
        if not value.strip():
            raise ValueError('Message cannot be blank')
        return value.strip()


class BudgetResponse(IATResponse):
    model_config = ConfigDict(alias_generator=None)
    status: str
    request_id: str
    answer: str | None
    display: dict | None = None
    report: dict
    tools: list[dict]
    error: str | None
    explanation_label: str


class OptimizeRequest(IATRequest):
    model_config = ConfigDict(alias_generator=None, extra='forbid')
    month: str = Field(pattern=r'^2026-(06|07|08|09|10|11)$')
    protected_categories: set[Literal['Dining', 'Transport', 'Shopping', 'Subscriptions']] = Field(
        default_factory=set, max_length=4,
    )


class GoalRequest(OptimizeRequest):
    target_paise: int = Field(gt=0, le=10_000_000_000, strict=True)
    deadline: str = Field(pattern=r'^20[0-9]{2}-(0[1-9]|1[0-2])$')
    income_paise: int | None = Field(default=None, ge=0, le=10_000_000_000, strict=True)
    saved_paise: int = Field(default=0, ge=0, le=10_000_000_000, strict=True)
    other_commitments_paise: int = Field(default=0, ge=0, le=10_000_000_000, strict=True)

    @field_validator('deadline')
    @classmethod
    def future_month(cls, value):
        if not 1 <= month_index(value) - month_index(current_month()) <= 60:
            raise ValueError('Choose a deadline from next month through 60 months ahead.')
        return value


lock = asyncio.Lock()


class BudgetRouter(IATRouter):
    async def __call__(self, request: BudgetRequest) -> BudgetResponse:
        if lock.locked():
            raise HTTPException(429, 'Local model is busy. Retry after the current analysis.')
        async with lock:
            result = await explain(request.month, request.message)
        return BudgetResponse(request_id=uuid4().hex, **result)


config = IATServiceConfig(routers={'chat': IATAppRouters(label='chat', router_class=BudgetRouter,
    router_args=IATRouterArgs(path='/chat', methods=['POST'], response_model=BudgetResponse))})
iat_application = IATApp(config=config, router_args=list(config.routers.values()),
    middlewares=[], shutdown_hooks={}, health_checks_calls={})
app = iat_application.app
app.title = 'Synthetic Budget Deviation Investigator'


@app.post('/chat/stream')
async def stream_investigation(request: BudgetRequest):
    """SSE events and final BudgetResponse; exempt from SDK gzip buffering."""
    async def investigate(trace, request_id):
        result = await explain(request.month, request.message, on_event=trace.emit)
        return BudgetResponse(request_id=request_id, **result).model_dump(mode='json')

    return await stream_agent(investigate, action='explain')


@app.post('/optimize/stream')
async def stream_optimization(request: OptimizeRequest):
    async def investigate(trace, request_id):
        result = await optimize(request.month, sorted(request.protected_categories), on_event=trace.emit)
        return dict(request_id=request_id, **result)

    return await stream_agent(investigate, action='optimize')


@app.post('/goal/stream')
async def stream_goal(request: GoalRequest):
    async def investigate(trace, request_id):
        arguments = request.model_dump(exclude={'protected_categories'})
        result = await plan_goal(**arguments, protected_categories=sorted(request.protected_categories),
                                 on_event=trace.emit)
        return dict(request_id=request_id, **result)

    return await stream_agent(investigate, action='goal')


async def stream_agent(investigate, *, action):
    if lock.locked():
        raise HTTPException(429,'Local model is busy. Retry after the current analysis.')
    await lock.acquire()
    trace=ExecutionEvents()
    request_id=uuid4().hex

    async def work():
        trace.emit('request','completed',request_id=request_id,action=action)
        payload=await investigate(trace, request_id)
        trace.emit('response','completed',investigation_status=payload['status'])
        trace.result(payload)

    async def events():
        task=asyncio.create_task(work())
        try:
            while True:
                try:
                    event=await asyncio.wait_for(trace.queue.get(),timeout=10)
                except asyncio.TimeoutError:
                    if task.done():
                        error=task.exception()
                        yield 'data: '+json.dumps(dict(type='stream_error',message='Investigation stream ended unexpectedly.',error_type=type(error).__name__ if error else None))+'\n\n'
                        break
                    yield ': keep-alive\n\n'
                    continue
                yield 'data: '+json.dumps(event,ensure_ascii=True)+'\n\n'
                if event['type']=='result':break
        finally:
            trace.close()
            if not task.done():task.cancel()
            with suppress(asyncio.CancelledError,Exception):await task
            lock.release()
    return StreamingResponse(events(),media_type='text/event-stream',
                             headers={'Cache-Control':'no-cache, no-transform','X-Accel-Buffering':'no'})


@app.get('/report/{month}')
def report(month: str):
    try:
        return compare(month)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get('/months')
def months():
    return MONTHS


frontend = Path(__file__).resolve().parents[1] / 'frontend'


@app.get('/iat-working', include_in_schema=False)
def iat_working():
    return FileResponse(frontend / 'iat-working.html')


app.mount('/ui', StaticFiles(directory=frontend, html=True), name='ui')
