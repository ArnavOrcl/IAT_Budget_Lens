"""Deterministic monthly cash-flow and savings-goal scenarios."""
from datetime import datetime, timedelta, timezone

from ingestion_pipeline.data import MONTHS
from retrieval_pipeline.analysis import compare
from retrieval_pipeline.optimization import opportunities


def current_month():
    return datetime.now(timezone(timedelta(hours=5, minutes=30))).strftime('%Y-%m')


def month_index(month):
    year, number = map(int, month.split('-'))
    return year * 12 + number - 1


def month_label(index):
    year, offset = divmod(index, 12)
    return f'{year:04d}-{offset + 1:02d}'


def goal_baseline(month, protected):
    months = [item for item in MONTHS if item <= month][-3:]
    reports = [compare(item) for item in months]
    expenses = sum(report['actual_paise'] for report in reports)
    baseline = (expenses + len(reports) - 1) // len(reports)
    spending = [dict(month=r['month'], actual_paise=r['actual_paise']) for r in reports]
    history = [{(c['category'], c['merchant']): c for c in opportunities(r).values()} for r in reports]
    options = {}
    for key, latest in opportunities(reports[-1]).items():
        name = latest['category'], latest['merchant']
        if name[0] in protected or any(name not in item for item in history):
            continue
        samples = [item[name] for item in history]
        count = min(len(item['expenses']) for item in samples)
        savings = []
        for size in range(1, count + 1):
            savings.append(min(min(item['net_paise'], sum(
                row['amount_paise'] for row in item['expenses'][:size]
            )) for item in samples))
        options[key] = dict(category=name[0], merchant=name[1], savings_by_count_paise=savings,
                            sample_transaction_ids=[r['id'] for r in latest['expenses'][:count]])
    return baseline, spending, options


def evaluate_goal(goal, options, cuts):
    seen, actions = set(), []
    for cut in cuts:
        key, count = cut['option_id'], cut['count']
        if key not in options or key in seen:
            raise ValueError(f'Use a distinct eligible option ID for each cut: {key}.')
        seen.add(key)
        option = options[key]
        if count > len(option['savings_by_count_paise']):
            raise ValueError(f'{key} has only {len(option["savings_by_count_paise"])} recurring expenses per month.')
        actions.append(dict(option_id=key, count=count, category=option['category'],
                            merchant=option['merchant'],
                            savings_paise=option['savings_by_count_paise'][count - 1],
                            transaction_ids=option['sample_transaction_ids'][:count]))

    savings = sum(action['savings_paise'] for action in actions)
    projected = goal['baseline_expenses_paise'] - savings
    capacity = max(0, goal['income_paise'] - goal['other_commitments_paise'] - projected)
    start, end = month_index(goal['first_month']), month_index(goal['deadline'])
    months = end - start + 1
    remaining = max(0, goal['target_paise'] - goal['saved_paise'])
    required = (remaining + months - 1) // months
    attainable = goal['saved_paise'] + capacity * months
    gap = max(0, goal['target_paise'] - attainable)
    later = month_label(start + (remaining + capacity - 1) // capacity - 1) if gap and capacity else None
    running = goal['saved_paise']
    roadmap = []
    for index in range(start, end + 1):
        contribution = min(required, capacity, max(0, goal['target_paise'] - running))
        running += contribution
        roadmap.append(dict(month=month_label(index), contribution_paise=contribution, balance_paise=running))
    return dict(status='GOAL_EVALUATED', target_met=gap == 0, monthly_savings_paise=savings,
                monthly_capacity_paise=capacity, monthly_required_paise=required,
                cashflow_deficit_paise=max(0, projected + goal['other_commitments_paise'] - goal['income_paise']),
                target_gap_paise=gap, attainable_paise=attainable, alternative_deadline=later,
                actions=actions, roadmap=roadmap)
