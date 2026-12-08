import unittest
from retrieval_pipeline.analysis import compare
from retrieval_pipeline.investigation import compare_periods
from retrieval_pipeline.presentation import friendly_findings


class PresentationTests(unittest.TestCase):
    def test_clear_november_summary_and_card_evidence(self):
        display=friendly_findings(compare('2026-11'),[])
        self.assertEqual(display['headline'],'You spent ₹4,800.00 more than planned in November 2026.')
        cards={c['category']:c for c in display['cards']}
        self.assertEqual(cards['Dining']['over_budget'],'₹2,200.00')
        self.assertIn('all 3 earlier months',cards['Dining']['reasons'][1])
        self.assertIn('₹500.00 in refunds',' '.join(cards['Shopping']['reasons']))
        self.assertIn('Groceries saved ₹200.00',display['savings'])
        self.assertEqual(display['investigation'],[])

    def test_under_budget_month_does_not_claim_overspending(self):
        display=friendly_findings(compare('2026-06'),[])
        self.assertIn('less than planned',display['headline'])
        self.assertEqual(display['cards'],[])
        self.assertEqual(display['subheadline'],'Every category stayed within its budget.')

    def test_comparison_is_scoped_to_the_merchant_actually_investigated(self):
        result=compare_periods('2026-11','Dining',merchant='Moonbuks')
        display=friendly_findings(compare('2026-11'),[dict(tool='compare_periods',result=result)])
        sentence=display['investigation'][0]
        self.assertTrue(sentence.startswith('Moonbuks:'))
        self.assertIn('5 purchases',sentence)
        self.assertIn('2 in October',sentence)
