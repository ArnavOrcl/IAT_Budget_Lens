"""Bounded read-only investigations; all arithmetic stays in Python."""
from collections import defaultdict
from decimal import Decimal
from ingestion_pipeline.data import MONTHS, BUDGET
from retrieval_pipeline.analysis import transactions


def selection(month, category='', merchant='', min_amount_paise=0):
    if category and category not in BUDGET:
        raise ValueError('Unknown category')
    if type(min_amount_paise) is not int or min_amount_paise < 0:
        raise ValueError('Minimum amount must be nonnegative integer paise')
    return [r for r in transactions(month, category or None)
            if (not merchant or r['merchant'].casefold() == merchant.casefold())
            and abs(r['amount_paise']) >= min_amount_paise]


def metrics(rows):
    expenses = [r for r in rows if r['kind'] == 'expense']
    gross = sum(r['amount_paise'] for r in expenses)
    return dict(net_paise=sum(r['amount_paise'] for r in rows), expense_paise=gross,
                refund_paise=sum(r['amount_paise'] for r in rows if r['kind'] == 'refund'),
                expense_count=len(expenses), transaction_count=len(rows),
                average_expense_paise=int(round(Decimal(gross)/len(expenses))) if expenses else None)


def query_spending(month, category='', group_by='merchant', merchant='', min_amount_paise=0):
    if group_by not in {'category', 'merchant', 'week'}:
        raise ValueError('Unsupported grouping')
    rows = selection(month, category, merchant, min_amount_paise)
    groups = defaultdict(list)
    for r in rows:
        key = 'Week '+str((int(r['date'][-2:])-1)//7+1) if group_by == 'week' else r[group_by]
        groups[key].append(r)
    result = [dict(group=k, **metrics(v), sample_ids=[r['id'] for r in v[:2]]) for k,v in groups.items()]
    result.sort(key=lambda r: (-r['net_paise'],r['group']))
    return dict(status='FOUND', month=month, category=category or 'All', group_by=group_by,
                filters=dict(merchant=merchant,min_amount_paise=min_amount_paise), unit='paise',
                totals=metrics(rows), groups=result[:8], groups_total=len(result), truncated=len(result)>8)


def compare_periods(month, category='', baseline_month='', merchant=''):
    selection(month, category, merchant)
    prior = [m for m in MONTHS if m < month]
    baseline = baseline_month or (prior[-1] if prior else '')
    if not baseline:
        return dict(status='NO_BASELINE',month=month,category=category or 'All')
    if baseline not in prior:
        raise ValueError('Baseline must be an available month before the selected month')
    before = metrics(selection(baseline, category, merchant))
    after = metrics(selection(month, category, merchant))
    # Exact gross expense decomposition using the earlier mean; refund delta separate.
    n0,n1=before['expense_count'],after['expense_count']
    if n0:
        frequency=int(round(Decimal(before['expense_paise'])/n0*(n1-n0)))
        ticket=after['expense_paise']-before['expense_paise']-frequency
    else:
        frequency=ticket=None
    old=defaultdict(int); new=defaultdict(int)
    for r in selection(baseline,category,merchant): old[r['merchant']]+=r['amount_paise']
    for r in selection(month,category,merchant): new[r['merchant']]+=r['amount_paise']
    changes=sorted([dict(merchant=k,delta_paise=new[k]-old[k]) for k in set(old)|set(new)],key=lambda r:(-r['delta_paise'],r['merchant']))
    return dict(status='COMPARED',month=month,baseline_month=baseline,category=category or 'All',merchant=merchant,
                unit='paise',before=before,after=after,net_change_paise=after['net_paise']-before['net_paise'],
                frequency_effect_paise=frequency,average_size_effect_paise=ticket,
                refund_change_paise=after['refund_paise']-before['refund_paise'],merchant_changes=changes[:8],
                note='Accounting decomposition, not proof of personal motives. Means describe expenses only.')


def inspect_transactions(month, transaction_ids=None, category='', merchant='', order='largest',limit=5):
    if order not in {'largest','latest'} or type(limit) is not int or not 1<=limit<=8:
        raise ValueError('Invalid ordering or limit')
    rows=selection(month,category,merchant)
    if transaction_ids:
        if len(transaction_ids)>8 or len(set(transaction_ids))!=len(transaction_ids):
            raise ValueError('Supply up to eight unique transaction IDs')
        found={r['id'] for r in rows}
        if not set(transaction_ids)<=found:
            raise ValueError('Transaction IDs must belong to the selected month and filters')
        rows=[r for r in rows if r['id'] in transaction_ids]
    rows.sort(key=(lambda r:(-abs(r['amount_paise']),r['id'])) if order=='largest' else (lambda r:(r['date'],r['id'])),reverse=order=='latest')
    return dict(status='INSPECTED',month=month,category=category or 'All',unit='paise',
                matched_count=len(rows),returned_count=min(limit,len(rows)),truncated=len(rows)>limit,
                transactions=rows[:limit],note='Individual transactions are examples, not category overruns.')


def rupees(paise):
    return f'₹{Decimal(paise)/100:,.2f}'


def findings(report, receipts):
    """Evidence narration is generated from verified facts, never model arithmetic."""
    lines=[f"{report['month']}: spending {rupees(report['actual_paise'])} against budget {rupees(report['budget_paise'])}; net deviation {rupees(report['net_deviation_paise'])}.",
           f"Gross category overspend {rupees(report['gross_overspend_paise'])}, less underspend offsets {rupees(report['underspend_offset_paise'])}."]
    for c in report['categories']:
        if c['deviation_paise']>0:
            h=c['history']
            lines.append(f"{c['category']}: {rupees(c['deviation_paise'])} over budget; exceeded budget in {h['overspent_months']} of {h['months_available']} prior months available.")
    seen=set()
    for receipt in receipts:
        tool,result=receipt['tool'],receipt['result']
        if result.get('status') in {'ERROR','LIMIT_REACHED','DUPLICATE'}: continue
        if tool=='compare_periods' and result['status']=='COMPARED':
            a,b=result['before'],result['after']; label=result['category']
            lines.append(f"Investigation — {label}, {result['baseline_month']} → {result['month']}: net change {rupees(result['net_change_paise'])}; expense count {a['expense_count']} → {b['expense_count']}.")
            if a['average_expense_paise'] is not None and b['average_expense_paise'] is not None:
                lines.append(f"Average expense {rupees(a['average_expense_paise'])} → {rupees(b['average_expense_paise'])}. Frequency contribution {rupees(result['frequency_effect_paise'])}; average-size contribution {rupees(result['average_size_effect_paise'])}; refund change {rupees(result['refund_change_paise'])}.")
            for m in result['merchant_changes'][:2]: lines.append(f"{m['merchant']}: {rupees(m['delta_paise'])} change from that baseline.")
        elif tool=='query_spending':
            lines.append(f"Investigation — {result['category']} grouped by {result['group_by']}: {rupees(result['totals']['net_paise'])} net, {result['totals']['transaction_count']} transactions.")
            for g in result['groups'][:3]: lines.append(f"{g['group']}: {rupees(g['net_paise'])}; sample IDs {', '.join(g['sample_ids'])}.")
        elif tool=='inspect_transactions':
            for row in result['transactions']:
                if row['id'] not in seen:
                    lines.append(f"Evidence {row['id']} · {row['date']} · {row['merchant']} · {rupees(row['amount_paise'])} ({row['kind']}).")
                    seen.add(row['id'])
    lines.append('Observed contributors only; transactions do not establish personal motives. Individual examples are not the whole category overrun.')
    return '\n\n'.join(lines)
