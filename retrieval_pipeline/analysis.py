"""Exact historical retrieval and auditable arithmetic, independent of the LLM."""
from collections import defaultdict
from ingestion_pipeline.data import BUDGET, MONTHS, synthetic_data


def transactions(month, category=None):
    if month not in MONTHS:
        raise ValueError('Choose a complete synthetic month: ' + ', '.join(MONTHS))
    if category is not None and category not in BUDGET:
        raise ValueError('Unknown category')
    return [r for r in synthetic_data() if r['date'].startswith(month)
            and r['kind'] != 'transfer' and (category is None or r['category'] == category)]


def history(month, category):
    transactions(month, category)
    prior = [m for m in MONTHS if m < month][-3:]
    totals = [{'month': m, 'actual_paise': sum(r['amount_paise'] for r in transactions(m, category)),
               'expense_count': sum(r['kind'] == 'expense' for r in transactions(m, category))} for m in prior]
    return {'category': category, 'prior_months': totals, 'months_available': len(prior),
            'average_paise': round(sum(t['actual_paise'] for t in totals)/len(totals)) if totals else None,
            'overspent_months': sum(t['actual_paise'] > BUDGET[category] for t in totals)}


def compare(month):
    rows = transactions(month)
    categories = []
    for category, budget in BUDGET.items():
        selected = [r for r in rows if r['category'] == category]
        actual = sum(r['amount_paise'] for r in selected)
        merchants = defaultdict(int)
        for r in selected:
            merchants[r['merchant']] += r['amount_paise']
        hist = history(month, category)
        previous = hist['prior_months'][-1]['month'] if hist['prior_months'] else None
        prior_merchants = defaultdict(int)
        for r in transactions(previous, category) if previous else []:
            prior_merchants[r['merchant']] += r['amount_paise']
        categories.append(dict(category=category, budget_paise=budget, actual_paise=actual,
            deviation_paise=actual-budget, history=hist,
            delta_vs_average_paise=actual-hist['average_paise'] if hist['average_paise'] is not None else None,
            merchants=[dict(merchant=k, net_paise=v, delta_vs_previous_paise=v-prior_merchants[k] if previous else None)
                       for k,v in sorted(merchants.items(), key=lambda kv: -kv[1])],
            expense_count=sum(r['kind']=='expense' for r in selected),
            evidence=selected))
    categories.sort(key=lambda c: -c['deviation_paise'])
    gross = sum(max(0,c['deviation_paise']) for c in categories)
    for c in categories:
        c['share_of_gross_overspend_pct'] = round(100*max(0,c['deviation_paise'])/gross,1) if gross else 0
    return dict(month=month, currency='INR', synthetic=True, complete_month=True,
                budget_paise=sum(BUDGET.values()), actual_paise=sum(r['amount_paise'] for r in rows),
                net_deviation_paise=sum(c['deviation_paise'] for c in categories),
                gross_overspend_paise=gross, underspend_offset_paise=sum(max(0,-c['deviation_paise']) for c in categories),
                categories=categories,
                limitations=['Synthetic complete months only; fixed budget across months.',
                    'Refunds reduce spending in their posting month; transfers excluded.',
                    'Merchant deltas describe where money went, not personal motives.',
                    'Three prior months is a short baseline, not proof of seasonality.'])
