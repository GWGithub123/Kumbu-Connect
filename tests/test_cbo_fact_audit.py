import unittest

from webapp.cbo_fact_audit_service import audit_supports_boost, raised_badge
from webapp.cbo_web_research_service import public_source_rows


class FactAuditRuleTests(unittest.TestCase):
    def test_a_supported_check_raises_the_badge_once(self):
        checks = [{'status': 'supported'}, {'status': 'unverified'}]
        self.assertTrue(audit_supports_boost(checks, already_boosted=False))
        self.assertFalse(audit_supports_boost(checks, already_boosted=True))
        self.assertEqual(raised_badge('bronze'), 'silver')
        self.assertEqual(raised_badge('gold'), 'gold')

    def test_mostly_contradicted_facts_do_not_raise_the_badge(self):
        checks = [{'status': 'contradicted'}, {'status': 'contradicted'}, {'status': 'supported'}]
        self.assertFalse(audit_supports_boost(checks, already_boosted=False))


class PublicSourceRowTests(unittest.TestCase):
    def test_facts_group_under_their_source(self):
        rows = public_source_rows(
            [{'title': 'KIWA site', 'link': 'https://www.kisumuwestaid.org/about'}],
            [{
                'headline': 'Founded in 2015',
                'source_title': 'KIWA site',
                'source_url': 'https://www.kisumuwestaid.org/about',
            }],
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['domain'], 'kisumuwestaid.org')
        self.assertEqual(rows[0]['facts'], ['Founded in 2015'])
        collapsed = public_source_rows(
            [],
            [
                {'headline': 'Founded in 2015', 'source_url': 'https://kisumuwestaid.org/about', 'source_title': 'About'},
                {'headline': 'Registered in 2021', 'source_url': 'https://kisumuwestaid.org/news', 'source_title': 'News'},
            ],
        )
        self.assertEqual(len(collapsed), 1)
        self.assertEqual(collapsed[0]['facts'], ['Founded in 2015', 'Registered in 2021'])


if __name__ == '__main__':
    unittest.main()
