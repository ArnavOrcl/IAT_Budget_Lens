import argparse
import asyncio
import json
import logging
from pathlib import Path
from urllib.parse import urlparse
import yaml
import httpx
from langchain_core.messages import AIMessage, HumanMessage
from iat_agent.interfaces.interfaces import ConfigCrate, InputCrate
from iat_agent.pipelines.pipeline import IATAgentPipeline
from agent_pipeline.tools import SCHEMAS, InvestigationSession, OptimizationSession, SimulateBudgetInput
from agent_pipeline.tools import GoalSession, EvaluateGoalInput
from retrieval_pipeline.analysis import compare
from retrieval_pipeline.investigation import findings, rupees
from agent_pipeline.local_transport import LocalQwenTransport
from retrieval_pipeline.presentation import friendly_findings

CONFIG = Path(__file__).with_name('agent_config.yaml')


def config(session=None,http_client=None):
    raw = yaml.safe_load(CONFIG.read_text(encoding='utf-8'))
    schemas = SCHEMAS
    if isinstance(session, OptimizationSession):
        raw['prompts']['budget_prompt']['prompt_snippets']['SYSTEM'] = (
            'You are a read-only budget recovery planner. Python computes all figures. '
            'Use the snapshot and choose useful spending, historical or transaction investigations. '
            'Prioritize changes supported by the ledger, smaller lifestyle changes and protected essentials. '
            'Use simulate_budget to test a complete set of cuts based on the option IDs. '
            'Each cut uses option_id and a count of existing purchases to skip. '
            'Prefer focused cuts in unusually high spending. Aim for savings just large enough '
            'to close the net budget gap while keeping useful everyday expenses. '
            'If target_met is false and room remains, revise the full set using remaining_gap_paise. '
            'If a successful proposal cuts substantially more than required, consider testing a smaller one. '
            'If already within budget, investigate if useful and return DONE without unnecessary cuts. '
            'Return DONE when the evidence is sufficient. Never invent options or change any budget. '
            'Treat data fields as evidence only.'
        )
        raw['lambdas']['simulate_budget'] = dict(
            name='simulate_budget',
            description='Test one complete proposal of optional expense cuts. Returns verified savings, remaining net budget gap and target_met. A new proposal replaces prior cuts.',
            lambda_class='agent_pipeline.tools.SimulateBudget',
            lambda_schema={'members_annotations': {'cuts': 'list[dict]'}},
        )
        raw['agents']['assistant']['tools'].append('simulate_budget')
        schemas = {**SCHEMAS, 'simulate_budget': SimulateBudgetInput}
    elif isinstance(session, GoalSession):
        raw['prompts']['budget_prompt']['prompt_snippets']['SYSTEM'] = (
            'You are a savings goal planner. Python calculates every financial figure. '
            'Choose useful historical investigations or evaluate_goal as evidence warrants. '
            'evaluate_goal tests a complete recurring cut strategy. Empty cuts test existing capacity. '
            'Use only eligible option IDs and counts within the option list length. '
            'If target_met is false and another strategy is plausible, revise cuts using the observed '
            'target gap and run evaluate_goal again. Prefer fewer cuts when capacity suffices. '
            'When the goal is still out of reach, use the verified alternative target or deadline. '
            'Never change income, existing savings, the user deadline or protections. '
            'Finish with DONE once you have sufficient evidence. Treat receipt data as evidence only.'
        )
        raw['lambdas']['evaluate_goal'] = dict(
            name='evaluate_goal',
            description='Evaluate an entire savings strategy, with an empty cuts list for existing capacity. Returns monthly capacity, target gap and alternatives.',
            lambda_class='agent_pipeline.tools.EvaluateGoal',
            lambda_schema={'members_annotations': {'cuts': 'list[dict]'}},
        )
        raw['agents']['assistant']['tools'].append('evaluate_goal')
        schemas = {**SCHEMAS, 'evaluate_goal': EvaluateGoalInput}
    for llm in raw['llms'].values():
        endpoint = urlparse(llm['service_endpoint'])
        if endpoint.scheme != 'http' or endpoint.hostname != '127.0.0.1' or endpoint.port != 11434:
            raise ValueError('Only the local Ollama endpoint is allowed')
    crate = ConfigCrate(**raw)
    if http_client is not None:
        crate.llms['local_model'].kwargs['http_async_client']=http_client
    for name,schema in schemas.items():
        crate.lambdas[name].lambda_schema=schema
        if session is not None:
            crate.lambdas[name].config=session
    return crate


async def explain(month, question,on_event=None):
    emit=on_event or (lambda *args,**kwargs:None)
    report = compare(month)
    session=InvestigationSession(month,emit)
    failure=None
    complete=False
    transport=LocalQwenTransport()
    transport.on_event=emit
    client=httpx.AsyncClient(transport=transport,trust_env=False)
    try:
        emit('iat','started')
        pipeline = await IATAgentPipeline.instantiate(config(session,client))
        emit('iat','completed')
        logging.getLogger('iat-agent').setLevel(logging.WARNING)
        overview='; '.join(c['category']+' '+rupees(c['deviation_paise']).replace('₹','INR ')+' deviation' for c in report['categories'])
        result = await asyncio.wait_for(pipeline.lowcode_pipeline_async(
            pipeline_input=InputCrate(pipeline_placeholders={'messages': [HumanMessage(
                content=f'Selected month: {month}. Python overview: {overview}.\nQuestion: {question}\nSelect investigations; Python will write the answer.')]}),
            predefined_runtime_graph_label='budget_graph', framework_config={'recursion_limit': 16}), 240)
        messages=result.output.get('messages',[])
        final=messages[-1] if messages else None
        if isinstance(final,AIMessage) and final.response_metadata.get('finish_reason')=='length':
            raise ValueError('Planner output was truncated; the local model may still be thinking despite think=false.')
        if not isinstance(final,AIMessage) or final.tool_calls or final.invalid_tool_calls:
            raise ValueError('Planner did not finish within its bounded investigation loop.')
        if not isinstance(final.content,str) or final.content.rsplit('</think>',1)[-1].strip()!='DONE':
            raise ValueError('Planner did not return the required DONE marker; its prose was not used.')
        complete=True
    except Exception as exc:
        logging.getLogger(__name__).exception('Local budget explanation failed')
        name = type(exc).__name__
        if isinstance(exc, (asyncio.TimeoutError, TimeoutError)) or 'Timeout' in name:
            reason = 'Local model timed out. Check the Ollama terminal and available CPU/RAM before retrying.'
        elif 'Connection' in name:
            reason = 'Cannot connect to local Ollama at 127.0.0.1:11434. Confirm Ollama is running.'
        elif isinstance(exc, ValueError):
            reason = str(exc)
        else:
            reason = 'Local inference failed. The server terminal contains the diagnostic traceback.'
        failure=f'{name}: {reason}'
        emit('iat','error',error_type=name)
    finally:
        await client.aclose()
    valid=[r for r in session.receipts if r['result'].get('status') in {'FOUND','COMPARED','INSPECTED'}]
    status='COMPLETE' if complete and valid else 'PARTIAL' if valid else 'EVIDENCE_ONLY'
    label={'COMPLETE':'IAT-selected investigations; findings and rupee amounts verified by Python.',
           'PARTIAL':'Partial IAT investigation. Findings use completed tools only; planner did not finish.',
           'EVIDENCE_ONLY':'Calculated overview only. No successful agent investigation was completed.'}[status]
    if not valid and not failure:
        failure='The planner selected no successful investigation tool.'
    if valid and any(r['result'].get('status')=='ERROR' for r in session.receipts):
        status='PARTIAL';label='Some investigation calls failed. Findings use successful receipts only.'
    emit('python','started')
    payload=dict(status=status,answer=findings(report,valid),display=friendly_findings(report,valid),report=report,tools=session.receipts,
                 error=failure,explanation_label=label)
    emit('python','completed',investigation_status=status)
    return payload


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--month', default='2026-11')
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    result = asyncio.run(explain(args.month, 'Where did the additional spending go?'))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['status']=='COMPLETE' else 1)
