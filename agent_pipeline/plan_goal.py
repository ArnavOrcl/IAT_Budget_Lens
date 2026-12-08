"""Goal investigations using local Qwen and the shared native ReAct graph."""
import json
import os

from agent_pipeline.local_transport import LocalQwenTransport
from agent_pipeline.optimize import run_planner
from agent_pipeline.tools import GoalSession
from retrieval_pipeline.goal import current_month, goal_baseline, month_index, month_label


async def plan_goal(month, target_paise, deadline, income_paise=None, saved_paise=0,
                    other_commitments_paise=0, protected_categories=(), on_event=None):
    emit = on_event or (lambda *args, **kwargs: None)
    if income_paise is None and saved_paise < target_paise:
        return dict(status='CLARIFICATION', outcome='MISSING_INCOME', tools=[], plan=None, error=None,
                    clarification='Enter monthly take-home income to estimate savings capacity. The ledger contains spending only.')
    if saved_paise >= target_paise:
        return dict(status='COMPLETE', outcome='ALREADY_FUNDED', tools=[], plan=None, error=None)

    baseline, history, options = goal_baseline(month, protected_categories)
    goal = dict(target_paise=target_paise, deadline=deadline, income_paise=income_paise,
                saved_paise=saved_paise, other_commitments_paise=other_commitments_paise,
                first_month=month_label(month_index(current_month()) + 1),
                baseline_expenses_paise=baseline)
    limit = int(os.getenv('BUDGET_GOAL_TOOL_LIMIT', '6'))
    if not 1 <= limit <= 6:
        raise ValueError('BUDGET_GOAL_TOOL_LIMIT must be between 1 and 6.')
    session = GoalSession(month, goal, options, emit, attempt_limit=limit)
    transport = LocalQwenTransport(attempt_limit=limit, report_exhaustion=True)
    transport.on_event = emit
    snapshot = dict(goal=goal, unit='integer paise', history=history,
                    protected_categories=protected_categories, eligible_recurring_cuts=options)
    termination, error = await run_planner(session, transport, json.dumps(snapshot))

    emit('python', 'started')
    evaluations = [r for r in session.receipts if r['result']['status'] == 'GOAL_EVALUATED']
    best = min(evaluations, key=lambda r: (r['result']['target_gap_paise'],
               r['result']['cashflow_deficit_paise'], r['result']['monthly_savings_paise']), default=None)
    outcome = 'NO_VERIFIED_PLAN' if best is None else 'FEASIBLE' if best['result']['target_met'] else 'GAP_REMAINS'
    status = 'EVIDENCE_ONLY' if best is None else 'COMPLETE' if termination == 'agent_done' else 'PARTIAL'
    emit('python', 'completed', investigation_status=status)
    return dict(status=status, outcome=outcome, termination=termination, goal=goal, history=history,
                plan=best, evaluations=len(evaluations), tools=session.receipts, error=error,
                protected_categories=list(protected_categories))
