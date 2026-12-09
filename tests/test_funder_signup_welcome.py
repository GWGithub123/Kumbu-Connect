import json
import os
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlparse


class FunderSignupFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._db_file = tempfile.NamedTemporaryFile(suffix='.sqlite', delete=False)
        cls._db_file.close()
        from webapp.config import Config
        cls._config = (
            Config.SQLALCHEMY_DATABASE_URI,
            Config.SQLALCHEMY_ENGINE_OPTIONS,
            getattr(Config, 'PUBLIC_BASE_URL', ''),
        )
        Config.SQLALCHEMY_DATABASE_URI = 'sqlite:///' + cls._db_file.name
        Config.SQLALCHEMY_ENGINE_OPTIONS = {
            'connect_args': {'timeout': 30, 'check_same_thread': False},
        }
        Config.PUBLIC_BASE_URL = 'https://example.test'
        with patch('webapp.sms_onboarding.start_local_sms_inbound_bridge'):
            from webapp import create_app
            cls.app = create_app()
        cls.app.config['TESTING'] = True

    def setUp(self):
        self.client = self.app.test_client()

    @classmethod
    def tearDownClass(cls):
        from webapp.config import Config
        from webapp.models import db
        Config.SQLALCHEMY_DATABASE_URI = cls._config[0]
        Config.SQLALCHEMY_ENGINE_OPTIONS = cls._config[1]
        Config.PUBLIC_BASE_URL = cls._config[2]
        with cls.app.app_context():
            db.session.remove()
            db.engine.dispose()
        os.unlink(cls._db_file.name)

    def test_register_page_tells_funders_about_the_next_screen(self):
        response = self.client.get('/register')
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        self.assertIn('interests used to rank community organisations', page)
        self.assertIn('id="funderNext"', page)

    def test_a_new_funder_is_asked_for_the_full_profile(self):
        created = self.client.post('/register', data={
            'role': 'funder',
            'display_name': 'Amina Otieno',
            'email': 'amina@example.com',
            'password': 'secret1',
        })
        self.assertEqual(created.status_code, 302)
        self.assertEqual(urlparse(created.headers['Location']).path, '/funder/welcome')

        page = self.client.get('/funder/welcome')
        self.assertEqual(page.status_code, 200)
        body = page.get_data(as_text=True)
        self.assertIn('Tell us what you fund', body)
        self.assertIn('Organisation name', body)
        self.assertIn('Geographic focus', body)
        self.assertIn('Typical grant size', body)
        self.assertIn('Funding areas', body)
        self.assertIn('Agriculture &amp; food systems', body)
        self.assertIn('Priority populations', body)
        self.assertIn('Outcomes you care about', body)
        self.assertIn('Describe your interests', body)
        self.assertIn('Evidence you need to see', body)
        self.assertIn('Skip for now', body)

        self.client.get('/logout')
        signed_in = self.client.post('/login', data={
            'role': 'funder',
            'action': 'password',
            'email': 'amina@example.com',
            'password': 'secret1',
        })
        self.assertEqual(urlparse(signed_in.headers['Location']).path, '/marketplace')

        invalid = self.client.post('/funder/welcome', data={
            'organization_name': 'Lake Basin Fund',
            'contact_email': 'not-an-email',
            'interest_areas': 'agriculture',
        })
        self.assertEqual(invalid.status_code, 200)
        self.assertIn('valid preferred contact email', invalid.get_data(as_text=True))

        saved = self.client.post('/funder/welcome', data={
            'organization_name': 'Lake Basin Fund',
            'website': 'https://lakebasin.example',
            'country_region': 'Kenya, East Africa',
            'geographic_focus': 'Kisumu, Busia',
            'contact_email': 'grants@lakebasin.example',
            'grant_size_min': '50000',
            'grant_size_max': '500000',
            'grant_currency': 'kes',
            'interest_areas': ['agriculture', 'youth'],
            'interest_themes': 'smallholder irrigation in Western Kenya',
            'priority_populations': ['smallholder_farmers', 'youth'],
            'priority_outcomes': ['food_security', 'income'],
            'about_text': 'Local leadership and clean books',
            'evidence_needed': 'farmer reach and seasonal income',
        })
        self.assertEqual(saved.status_code, 302)
        self.assertEqual(urlparse(saved.headers['Location']).path, '/marketplace')

        from webapp.models import FunderProfile, User, db
        with self.app.app_context():
            user = User.query.filter_by(email='amina@example.com').one()
            profile = FunderProfile.query.filter_by(user_id=user.id).one()
            self.assertEqual(profile.organization_name, 'Lake Basin Fund')
            self.assertEqual(profile.country_region, 'Kenya, East Africa')
            self.assertEqual(profile.contact_email, 'grants@lakebasin.example')
            self.assertEqual(profile.grant_size_min, 50000)
            self.assertEqual(profile.grant_size_max, 500000)
            self.assertEqual(profile.grant_currency, 'KES')
            self.assertEqual(json.loads(profile.interest_areas_json), ['agriculture', 'youth'])
            self.assertEqual(json.loads(profile.geographic_focus_json), ['Kisumu', 'Busia'])
            brief = json.loads(profile.interest_brief_json)
            self.assertEqual(brief['themes'], 'smallholder irrigation in Western Kenya')
            self.assertEqual(brief['populations'], ['smallholder_farmers', 'youth'])
            self.assertEqual(brief['outcomes'], ['food_security', 'income'])
            self.assertEqual(brief['evidence_needed'], 'farmer reach and seasonal income')
            self.assertEqual(profile.about_text, 'Local leadership and clean books')
            db.session.remove()

    def test_a_new_cbo_still_opens_the_grant_welcome(self):
        created = self.client.post('/register', data={
            'role': 'cbo',
            'display_name': 'Jane Smith',
            'email': 'jane-cbo@example.com',
            'password': 'secret1',
            'cbo_name': 'Busia Tool Hub',
            'cbo_location': 'Otonglo, Kisumu County',
            'cbo_areas': "girls' education and youth farming",
        })
        self.assertEqual(created.status_code, 302)
        self.assertEqual(urlparse(created.headers['Location']).path, '/welcome')
