"""Reproducible synthetic ledger with fictional merchant brands.

Names are illustrative, not actual purchases or business affiliations.
No personal or bank data is loaded.
"""
from datetime import date
from collections import Counter

BUDGET = {'Housing': 1500000, 'Groceries': 600000, 'Dining': 300000,
          'Transport': 250000, 'Shopping': 400000, 'Subscriptions': 100000}
MONTHS = [f'2026-{m:02}' for m in range(6, 12)]


def synthetic_data():
    rows = []
    def add(month, category, merchant, amounts, kind='expense'):
        for i, amount in enumerate(amounts):
            rows.append(dict(id=f'TX-{len(rows)+1:04}', date=f'{month}-{i % 28 + 1:02}',
                             category=category, merchant=merchant, amount_paise=amount, kind=kind))
    for n, month in enumerate(MONTHS):
        add(month, 'Housing', 'HavenNest Rentals', [1500000])
        add(month, 'Groceries', 'Grocerly Market', [130000 + n*3000]*4)
        add(month, 'Dining', 'DashDish', [30000]* (14 if n == 5 else 8+n))
        add(month, 'Dining', 'Moonbuks', [20000]* (5 if n == 5 else 2))
        add(month, 'Transport', 'MetroHop', [40000]*4)
        add(month, 'Transport', 'GoCabby', [35000]* (5 if n == 5 else 2))
        add(month, 'Shopping', 'Akazons', [180000, 170000])
        if n == 5:
            add(month, 'Shopping', 'VoltNest Appliances', [280000])
            add(month, 'Shopping', 'Akazons', [-50000], 'refund')
        add(month, 'Subscriptions', 'Flickora', [40000])
        add(month, 'Subscriptions', 'FitOrbit', [45000])
        if n >= 3:
            add(month, 'Subscriptions', 'MelodyPlus', [30000])
        # Transfers are excluded, not counted as spending.
        add(month, 'Housing', 'PocketVault Transfer', [200000], 'transfer')
    validate(rows)
    return rows


def validate(rows):
    ids = Counter(r['id'] for r in rows)
    if any(v != 1 for v in ids.values()):
        raise ValueError('Duplicate transaction ID')
    for r in rows:
        date.fromisoformat(r['date'])
        if r['category'] not in BUDGET or type(r['amount_paise']) is not int:
            raise ValueError('Invalid category or non-integer amount')
        if r['kind'] not in {'expense', 'refund', 'transfer'}:
            raise ValueError('Unsupported transaction type')
        if (r['kind'] == 'expense' and r['amount_paise'] <= 0) or (r['kind'] == 'refund' and r['amount_paise'] >= 0):
            raise ValueError('Invalid expense/refund sign')


if __name__ == '__main__':
    import json
    print(json.dumps({'synthetic': True, 'transactions': len(synthetic_data()), 'months': MONTHS}))
