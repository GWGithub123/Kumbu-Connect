import unittest
from collections import Counter

from webapp.gemini_service import compute_data_quality_badge
from webapp.sample_profiles import SAMPLE_COUNT, SAMPLE_NOTE, SAMPLE_ORIGIN, SAMPLE_SLUG_PREFIX, build_sample_cbos


class SampleProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = build_sample_cbos()

    def test_catalogue_size_and_markers(self):
        self.assertEqual(len(self.rows), SAMPLE_COUNT)
        slugs = [row['cbo']['slug'] for row in self.rows]
        names = [row['cbo']['name'] for row in self.rows]
        keywords = [row['cbo']['sms_keyword'] for row in self.rows]
        self.assertEqual(len(set(slugs)), SAMPLE_COUNT)
        self.assertEqual(len(set(names)), SAMPLE_COUNT)
        self.assertEqual(len(set(keywords)), SAMPLE_COUNT)
        for row in self.rows:
            cbo = row['cbo']
            profile = row['profile']
            self.assertTrue(cbo['slug'].startswith(SAMPLE_SLUG_PREFIX))
            self.assertNotIn('sample', cbo['name'].lower())
            self.assertNotIn('test', cbo['name'].lower())
            self.assertEqual(profile['record_origin'], SAMPLE_ORIGIN)
            self.assertIn(SAMPLE_NOTE, profile['join_us'])
            self.assertFalse(cbo['kobo_connection_active'])
            self.assertIsNone(cbo['kobo_asset_id'])
            self.assertFalse(cbo['community_feedback_enabled'])
            self.assertIn('Kenya', cbo['geocode_query'])
            self.assertEqual(cbo['geocode_query'], profile['address'])
            self.assertIsNotNone(cbo['latitude'])
            self.assertIsNotNone(cbo['longitude'])

    def test_badges_match_the_live_rating_rules(self):
        counts = Counter(row['badge'] for row in self.rows)
        self.assertEqual(counts['gold'], 18)
        self.assertEqual(counts['silver'], 27)
        self.assertEqual(counts['bronze'], 30)
        for row in self.rows:
            self.assertEqual(row['badge'], compute_data_quality_badge(row['records']))
            self.assertEqual(row['badge'], {'gold': 'gold', 'silver': 'silver'}.get(row['tier'], 'bronze'))

    def test_depth_follows_the_badge_tier(self):
        by_tier = {}
        for row in self.rows:
            by_tier.setdefault(row['tier'], row)
        gold = by_tier['gold']['profile']
        empty = by_tier['empty']['profile']
        self.assertGreaterEqual(len(gold['narrative_profile']['programs']), 3)
        self.assertGreaterEqual(len(gold['quantified_impact']), 3)
        self.assertTrue(gold['financial_overview_cards'])
        self.assertNotIn('narrative_profile', empty)
        self.assertFalse(empty.get('financial_overview_cards'))
        self.assertEqual(by_tier['empty']['records'], [])
        self.assertGreaterEqual(len(by_tier['gold']['records']), 200)
        self.assertGreaterEqual(len(by_tier['silver']['records']), 80)
        self.assertLess(len(by_tier['silver']['records']), 200)
        self.assertGreaterEqual(len(by_tier['short']['records']), 80)
        self.assertTrue(by_tier['gold']['feedback'])
        self.assertFalse(by_tier['empty']['feedback'])
