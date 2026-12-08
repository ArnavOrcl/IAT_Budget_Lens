"""Plain-language display contract built from calculated evidence, not model prose."""
from datetime import date
from retrieval_pipeline.investigation import rupees


def friendly_findings(report,receipts):
    month=date.fromisoformat(report['month']+'-01').strftime('%B %Y')
    delta=report['net_deviation_paise']
    headline=(f"You spent {rupees(delta)} more than planned in {month}." if delta>0 else
              f"You spent {rupees(-delta)} less than planned in {month}." if delta<0 else
              f"Your spending matched your budget in {month}.")
    over=[c for c in report['categories'] if c['deviation_paise']>0]
    subheadline=((' and '.join(c['category'] for c in over[:2]))+' '+('were the biggest budget overruns.' if len(over)>1 else 'was over budget.')) if over else 'Every category stayed within its budget.'
    cards=[]
    for c in over:
        h=c['history']; n=h['months_available']; k=h['overspent_months']
        reasons=[f"Planned {rupees(c['budget_paise'])}; spent {rupees(c['actual_paise'])}."]
        if n:
            recurring=f"Over budget in all {n} earlier months checked." if k==n else f"Over budget in {k} of {n} earlier months checked."
        else:
            recurring='No earlier months are available to compare.'
        reasons.append(recurring)
        increases=[m for m in c['merchants'] if (m['delta_vs_previous_paise'] or 0)>0]
        increases.sort(key=lambda m:-m['delta_vs_previous_paise'])
        if increases:
            m=increases[0]
            note=f"{m['merchant']} spending rose {rupees(m['delta_vs_previous_paise'])} from the previous month."
        else:
            note=recurring
        for m in c['merchants']:
            change=m['delta_vs_previous_paise']
            if change is not None and change!=0:
                reasons.append(f"{m['merchant']}: {rupees(abs(change))} {'more' if change>0 else 'less'} than the previous month.")
        refunds=-sum(t['amount_paise'] for t in c['evidence'] if t['kind']=='refund')
        if refunds:reasons.append(f"Includes {rupees(refunds)} in refunds, which reduced spending.")
        cards.append(dict(category=c['category'],over_budget=rupees(c['deviation_paise']),note=note,reasons=reasons,
                          expense_count=c['expense_count']))
    investigation=[]
    for receipt in receipts:
        r=receipt['result']
        if receipt['tool']=='compare_periods' and r.get('status')=='COMPARED':
            a,b=r['before'],r['after'];scope=r['merchant'] or r['category']
            baseline=date.fromisoformat(r['baseline_month']+'-01').strftime('%B')
            text=f"{scope}: {b['expense_count']} purchases this month, compared with {a['expense_count']} in {baseline}."
            if a['average_expense_paise'] is not None and b['average_expense_paise'] is not None:
                text+=f" Average purchase: {rupees(a['average_expense_paise'])} → {rupees(b['average_expense_paise'])}."
            investigation.append(text)
        elif receipt['tool']=='inspect_transactions' and r.get('status')=='INSPECTED':
            for t in r['transactions'][:2]:
                investigation.append(f"Checked {t['id']}: {rupees(abs(t['amount_paise']))} {'refund from' if t['kind']=='refund' else 'purchase at'} {t['merchant']}.")
        elif receipt['tool']=='query_spending' and r.get('status')=='FOUND' and r['category']!='All':
            investigation.append(f"{r['category']}: {rupees(r['totals']['net_paise'])} across {r['totals']['expense_count']} purchases in the selected results.")
    offsets=[c for c in report['categories'] if c['deviation_paise']<0]
    savings=('; '.join(c['category']+' saved '+rupees(-c['deviation_paise']) for c in offsets)+', reducing your overall spending.') if offsets else ''
    return dict(headline=headline,subheadline=subheadline,cards=cards,savings=savings,
                investigation=list(dict.fromkeys(investigation))[:4],
                note='Based on recorded transactions. These figures show spending patterns, not personal motives.')
