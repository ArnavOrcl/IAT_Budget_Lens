"""Read-only spending scenarios calculated from a complete synthetic month."""
from collections import defaultdict


def opportunities(report):
    """Group optional expenses into choices with ledger-backed amounts."""
    groups = defaultdict(list)
    for category in report['categories']:
        name = category['category']
        if name in {'Housing', 'Groceries'}:
            continue
        for row in category['evidence']:
            if name == 'Transport' and row['merchant'] != 'GoCabby':
                continue
            groups[name, row['merchant']].append(row)

    choices = {}
    for (category, merchant), rows in sorted(groups.items()):
        expenses = sorted(
            (row for row in rows if row['kind'] == 'expense'),
            key=lambda row: (row['date'], row['id']), reverse=True,
        )
        net = sum(row['amount_paise'] for row in rows)
        if expenses and net > 0:
            choices[f'C{len(choices) + 1}'] = dict(
                category=category, merchant=merchant, expenses=expenses, net_paise=net,
            )
    return choices


def candidate_summary(choices):
    return {
        key: dict(merchant=choice['merchant'], category=choice['category'],
                  expense_amounts_paise=[row['amount_paise'] for row in choice['expenses']],
                  net_cap_paise=choice['net_paise'])
        for key, choice in choices.items()
    }


def simulate_budget(report, choices, cuts, protected_categories=()):
    reductions = defaultdict(int)
    actions = []
    seen = set()
    for cut in cuts:
        key, count = cut['option_id'], cut['count']
        if key not in choices or key in seen:
            raise ValueError(f'Use a distinct listed option ID for each cut: {key}.')
        seen.add(key)
        choice = choices[key]
        category = choice['category']
        if category in protected_categories:
            raise ValueError(f'{category} is protected for this run.')
        if count > len(choice['expenses']):
            raise ValueError(f'{key} has only {len(choice["expenses"])} eligible expenses.')
        rows = choice['expenses'][:count]
        savings = min(sum(row['amount_paise'] for row in rows), choice['net_paise'])
        reductions[category] += savings
        actions.append(dict(option_id=key, category=category, merchant=choice['merchant'],
                            count=count, savings_paise=savings,
                            transaction_ids=[row['id'] for row in rows]))

    categories = []
    for entry in report['categories']:
        name = entry['category']
        baseline = entry['actual_paise']
        budget = entry['budget_paise']
        savings = reductions[name]
        categories.append(dict(
            category=name, budget_paise=budget, actual_paise=baseline,
            proposed_paise=baseline-savings, savings_paise=savings,
            prior_months=entry['history']['prior_months'],
        ))
    total = sum(reductions.values())
    projected = report['actual_paise'] - total
    remaining = max(0, projected - report['budget_paise'])
    return dict(
        status='SIMULATED', target_met=remaining == 0,
        initial_gap_paise=max(0, report['net_deviation_paise']),
        remaining_gap_paise=remaining, savings_paise=total,
        projected_spending_paise=projected,
        category_overages_paise=sum(max(0, c['proposed_paise']-c['budget_paise']) for c in categories),
        categories=categories, actions=actions,
    )
