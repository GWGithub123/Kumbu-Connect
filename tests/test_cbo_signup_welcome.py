import json
import unittest

from webapp.cbo_signup import seed_cbo_signup
from webapp.grant_network_service import grant_application_document, rank_welcome_grants


class _Cbo:
    def __init__(self):
        self.name = 'Busia Community Tool Hub'
        self.location = ''
        self.focus_areas = 'Rural livelihood, subsistence agriculture, youth'
        self.org_type = 'Community-Based Organisation (CBO)'
        self.ai_profile_json = '{}'


class _Grant:
    def __init__(self):
        self.title = 'Youth tools'
        self.funder_name = 'Lake Basin Fund'
        self.funder = None


class _Application:
    def __init__(self):
        self.project_title = 'Tool circles'
        self.amount_requested = 250000
        self.currency = 'KES'
        self.contact_name = 'Jane Smith'
        self.answers_json = json.dumps({
            'summary': 'Lend tools to youth farmers in Otonglo and teach them how to repair what they borrow.',
            'reach': '120 young farmers in Kisumu West.',
        })


class SignupProfileTests(unittest.TestCase):
    def test_signup_fields_replace_the_placeholder_profile(self):
        cbo = _Cbo()
        seed_cbo_signup(
            cbo,
            location='Otonglo, Kisumu County',
            focus_areas="girls' education, clean water, and youth farming",
            contact_name='Jane Smith',
            contact_email='jane@example.com',
        )
        profile = json.loads(cbo.ai_profile_json)
        self.assertEqual(cbo.location, 'Otonglo, Kisumu County')
        self.assertEqual(cbo.focus_areas, "girls' education, clean water, and youth farming")
        self.assertEqual(profile['name'], 'Busia Community Tool Hub')
        self.assertEqual(profile['location'], 'Otonglo, Kisumu County')
        self.assertEqual(profile['focus_areas'], cbo.focus_areas)
        self.assertEqual(profile['primary_contact'], 'Jane Smith')
        self.assertEqual(profile['contact_email'], 'jane@example.com')
        self.assertNotIn('rural livelihood', profile['focus_areas'].lower())


class WelcomeGrantTests(unittest.TestCase):
    def test_location_and_focus_outrank_a_distant_call(self):
        grants = [
            {
                'id': 1,
                'title': 'Turkana clinic support',
                'summary': 'Health posts in Turkana.',
                'eligibility': '',
                'regions': ['Turkana'],
                'interest_areas': ['healthcare'],
                'interest_labels': ['Health'],
                'deadline': '2026-12-01',
            },
            {
                'id': 2,
                'title': 'Kisumu youth farming tools',
                'summary': 'Tools and training for young farmers.',
                'eligibility': 'CBOs in Kisumu County.',
                'regions': ['Kisumu County'],
                'interest_areas': ['agriculture', 'youth'],
                'interest_labels': ['Agriculture & food systems', 'Youth'],
                'deadline': '2026-11-01',
            },
            {
                'id': 3,
                'title': 'Open community fund',
                'summary': 'Any community organisation in Kenya.',
                'eligibility': '',
                'regions': [],
                'interest_areas': [],
                'interest_labels': [],
                'deadline': '2026-10-01',
            },
        ]
        ranked = rank_welcome_grants(
            grants,
            ['agriculture', 'youth', 'water', 'education'],
            'otonglo, kisumu county, kenya',
            "girls' education, clean water, and youth farming",
            limit=3,
        )
        self.assertEqual([item['id'] for item in ranked], [2, 3, 1])
        self.assertTrue(ranked[0]['welcome_match'])
        self.assertIn('Kisumu', ranked[0]['fit_reasons'][0])
        self.assertFalse(ranked[-1]['welcome_match'])


class ApplicationDocumentTests(unittest.TestCase):
    def test_the_parser_receives_the_answers(self):
        text = grant_application_document(_Cbo(), _Grant(), _Application())
        self.assertIn('Tool circles', text)
        self.assertIn('120 young farmers', text)
        self.assertIn('What will you do with this grant?', text)
