"""Native IAT budget recovery investigation and verified report assembly."""
import asyncio
import json
import logging
import os

import httpx
from iat_agent.interfaces.interfaces import InputCrate
from iat_agent.pipelines.pipeline import IATAgentPipeline
from langchain_core.messages import AIMessage, HumanMessage

from agent_pipeline.local_transport import LocalQwenTransport
from agent_pipeline.run_agent import config
from agent_pipeline.tools import OptimizationSession
from retrieval_pipeline.analysis import compare
from retrieval_pipeline.optimization import candidate_summary, opportunities


async def run_planner(session, transport, prompt):
    emit = session.on_event
    try:
        async with httpx.AsyncClient(transport=transport, trust_env=False) as client:
            emit('iat', 'started')
            pipeline = await IATAgentPipeline.instantiate(config(session, client))
            emit('iat', 'completed')
            logging.getLogger('iat-agent').setLevel(logging.WARNING)
            result = await asyncio.wait_for(pipeline.lowcode_pipeline_async(
                pipeline_input=InputCrate(pipeline_placeholders={'messages': [HumanMessage(content=prompt)]}),
                predefined_runtime_graph_label='budget_graph',
                framework_config={'recursion_limit': 4 * session.attempt_limit + 8},
            ), timeout=360)
        messages = result.output.get('messages', [])
        final = messages[-1] if messages else None
        if not isinstance(final, AIMessage) or final.tool_calls or final.invalid_tool_calls:
            raise ValueError('Planner did not return a terminal action.')
        if final.content not in ('DONE', 'LIMIT_REACHED'):
            raise ValueError('Planner returned an unexpected terminal action.')
        return ('agent_done' if final.content == 'DONE' else 'attempt_limit'), None
    except Exception as exc:
        logging.getLogger(__name__).exception('Local planning investigation failed')
        cause = exc.__cause__ or exc
        if isinstance(cause, (ValueError, httpx.HTTPStatusError)):
            error = str(cause)
        elif 'Timeout' in type(exc).__name__ or isinstance(cause, TimeoutError):
            error = 'Local planning timed out.'
        elif isinstance(cause, httpx.ConnectError):
            error = 'Cannot connect to local Ollama.'
        else:
            error = 'Local planning failed. Check the server log for details.'
        emit('iat', 'error', error_type=type(exc).__name__)
        return 'failed', error


async def optimize(month, protected_categories=(), on_event=None, *, attempt_limit=None):
    emit = on_event or (lambda *args, **kwargs: None)
    report = compare(month)
    choices = {key: value for key, value in opportunities(report).items()
               if report['net_deviation_paise'] > 0 and value['category'] not in protected_categories}
    if attempt_limit is None:
        attempt_limit = int(os.getenv('BUDGET_OPTIMIZE_TOOL_LIMIT', '6'))
    if not 1 <= attempt_limit <= 6:
        raise ValueError('BUDGET_OPTIMIZE_TOOL_LIMIT must be between 1 and 6.')
    session = OptimizationSession(report, choices, protected_categories, emit, attempt_limit=attempt_limit)
    transport = LocalQwenTransport(attempt_limit=attempt_limit, report_exhaustion=True)
    transport.on_event = emit
    snapshot = dict(
        month=month, unit='integer paise',
        net_budget_gap_paise=max(0, report['net_deviation_paise']),
        categories=[dict(category=c['category'], budget=c['budget_paise'], actual=c['actual_paise'],
                         prior_actuals={p['month']: p['actual_paise'] for p in c['history']['prior_months']})
                    for c in report['categories']],
        optional_cuts=candidate_summary(choices), protected_categories=protected_categories,
    )
    prompt = ('Optimize this sample budget. Expense amounts in each option are listed in the order skipped. '
              'Housing, groceries and regular transit are excluded.\n' + json.dumps(snapshot))
    termination, error = await run_planner(session, transport, prompt)

    emit('python', 'started')
    simulations = [r for r in session.receipts if r['result']['status'] == 'SIMULATED']
    best = min(simulations, key=lambda r: (
        r['result']['remaining_gap_paise'], r['result']['savings_paise'],
        r['result']['category_overages_paise'],
    ), default=None)
    if report['net_deviation_paise'] <= 0:
        outcome = 'WITHIN_BUDGET'
        best = None
    elif best is None:
        outcome = 'NO_VERIFIED_PLAN'
    elif best['result']['target_met']:
        outcome = 'TARGET_MET'
    else:
        outcome = 'GAP_REMAINS'
    rejected_proposal = (outcome == 'GAP_REMAINS' and
                         (transport.reported_rejections or
                          any(r['result']['status'] == 'ERROR' for r in session.receipts)))
    if rejected_proposal and not error:
        error = 'Some proposed cuts could not be validated. The report shows the best verified proposal.'
    status = ('COMPLETE' if termination == 'agent_done' and outcome != 'NO_VERIFIED_PLAN' and not rejected_proposal else
              'PARTIAL' if best else 'EVIDENCE_ONLY')
    emit('python', 'completed', investigation_status=status)
    return dict(status=status, outcome=outcome, month=month, termination=termination,
                budget_paise=report['budget_paise'], actual_paise=report['actual_paise'],
                initial_gap_paise=max(0, report['net_deviation_paise']),
                plan=best, simulations=len(simulations), tools=session.receipts, error=error,
                protected_categories=list(protected_categories),
                assumptions=[
                    'Scenarios replay a complete synthetic month. Actual budgets are unchanged.',
                    'Housing, groceries and regular transit are protected. Cuts assume no replacement costs.',
                    'Each option skips the latest matching expenses. Savings are capped at merchant spending after refunds.',
                    'The plan can include one-off purchases. Estimated savings apply to this scenario only.',
                ])
