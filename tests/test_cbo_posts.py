import json
import unittest

from webapp.cbo_post_service import PostInputError, apply_post_to_profile, parse_post, publish_cbo_post
from webapp.funder_alert_service import _activity_media_records


class _Cbo:
    def __init__(self, growth='[]', classifications='["community"]'):
        self.name = 'KIWA'
        self.growth_metrics_json = growth
        self.classifications_json = classifications
        self.ai_profile_json = '{}'


CAPTION = (
    'Reached 42 farmers in Otonglo and spent KES 18,500 on seeds '
    'for the youth agriculture program.'
)


class ParsePostTests(unittest.TestCase):
    def test_caption_supplies_people_amount_and_program(self):
        facts = parse_post(CAPTION, {})
        self.assertEqual(facts['people_reached'], 42)
        self.assertEqual(facts['amount'], 18500)
        self.assertEqual(facts['amount_kind'], 'spent')
        self.assertEqual(facts['program_name'], 'Youth Agriculture')

    def test_form_values_override_the_caption(self):
        facts = parse_post(CAPTION, {
            'people_reached': '10',
            'households': '4',
            'amount': '1200',
            'amount_kind': 'raised',
            'program_name': 'Clinic day',
            'place': 'Otonglo',
            'focus': 'healthcare',
            'activity_date': '2026-10-02',
        })
        self.assertEqual(facts['people_reached'], 10)
        self.assertEqual(facts['households'], 4)
        self.assertEqual(facts['amount'], 1200)
        self.assertEqual(facts['amount_kind'], 'raised')
        self.assertEqual(facts['program_name'], 'Clinic day')
        self.assertEqual(facts['focus'], 'healthcare')
        self.assertEqual(facts['month'], '2026-10')

    def test_a_natural_caption_names_the_program_and_the_tools(self):
        facts = parse_post(
            'KIWA just started its first-ever youth farming program! '
            'We brought 12 people into the program and provided them with 27 different tools.',
            {},
        )
        self.assertEqual(facts['people_reached'], 12)
        self.assertEqual(facts['tools'], 27)
        self.assertEqual(facts['program_name'], 'Youth Farming')

    def test_households_and_raised_funds_are_read_from_the_caption(self):
        facts = parse_post('Raised KSh 12,000 for 8 households in October 2026.', {})
        self.assertEqual(facts['households'], 8)
        self.assertEqual(facts['people_reached'], 0)
        self.assertEqual(facts['amount'], 12000)
        self.assertEqual(facts['amount_kind'], 'raised')
        self.assertEqual(facts['month'], '2026-10')

    def test_a_caption_is_required(self):
        with self.assertRaises(PostInputError):
            parse_post('  ', {})

    def test_a_word_is_not_a_people_count(self):
        with self.assertRaises(PostInputError):
            parse_post('Clinic day in Otonglo.', {'people_reached': 'many'})


class ApplyPostTests(unittest.TestCase):
    def test_facts_land_in_impact_programs_and_growth_without_replacing_bookkeeping(self):
        cbo = _Cbo(growth=json.dumps([{'month': '2026-09', 'rentals': 4, 'revenue': 800, 'borrowers': 3}]))
        profile = {
            'financial_data': {'total_revenue': 'KSh 80,000'},
            'operational_metric_cards': [{'label': 'Services', 'value': '12'}],
            'narrative_profile': {'programs': []},
        }
        photo = {
            'id': 'photo-1',
            'filename': 'clinic.jpg',
            'stored_path': 'photos/clinic.jpg',
            'mime_type': 'image/jpeg',
            'storage_backend': 'local',
        }
        facts = parse_post(CAPTION, {'focus': 'agriculture', 'activity_date': '2026-10-02'})
        sections = apply_post_to_profile(profile, cbo, facts, photo)

        self.assertIn('Social Impact', sections)
        self.assertIn('Programs', sections)
        self.assertIn('Growth', sections)
        self.assertIn('Financial overview', sections)
        self.assertIn('Focus areas', sections)
        self.assertEqual(profile['financial_data']['total_revenue'], 'KSh 80,000')
        self.assertIn('18,500', profile['financial_data']['field_activity'])
        self.assertEqual(profile['quantified_impact'][0]['metric_value'], '42')
        self.assertEqual(profile['operational_metric_cards'][0]['value'], '12')
        self.assertEqual(profile['operational_metric_cards'][1]['label'], 'Reached in field posts')
        program = profile['narrative_profile']['programs'][0]
        self.assertEqual(program['name'], 'Youth Agriculture')
        self.assertEqual(profile['narrative_profile']['program_media']['youth-agriculture'][0]['id'], 'photo-1')
        growth = json.loads(cbo.growth_metrics_json)
        self.assertEqual(growth[0]['rentals'], 4)
        self.assertEqual(growth[1]['people_reached'], 42)
        self.assertEqual(growth[1]['field_spend'], 18500)
        self.assertNotIn('growth_charts', profile)
        self.assertIn('agriculture', json.loads(cbo.classifications_json))

        again = parse_post('Reached 10 farmers for the youth agriculture program.', {'activity_date': '2026-10-03'})
        apply_post_to_profile(profile, cbo, again, None)
        self.assertEqual(profile['quantified_impact'][0]['metric_value'], '52')
        self.assertEqual(len(profile['narrative_profile']['programs']), 1)

    def test_a_new_profile_gets_a_growth_chart_for_the_posted_count(self):
        cbo = _Cbo()
        profile = {}
        facts = parse_post('Reached 15 students during the homework program.', {'activity_date': '2026-04-01'})
        apply_post_to_profile(profile, cbo, facts, None)
        self.assertEqual(profile['growth_charts'][0]['field'], 'people_reached')
        self.assertNotIn('financial_data', profile)


class PublishPostTests(unittest.TestCase):
    def test_publishing_files_the_post_without_a_second_feed_item(self):
        from flask import Flask
        from webapp.funder_alert_service import register_funder_alert_listeners
        from webapp.models import CBO, CBOActivity, db

        app = Flask('cbo-post-test')
        app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite://'
        app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
        app.config['FUNDER_INTEREST_ALERTS'] = False
        db.init_app(app)
        with app.app_context():
            register_funder_alert_listeners()
            db.create_all()
            cbo = CBO(name='KIWA', slug='kiwa-posts', ai_profile_json='{}', classifications_json='["community"]')
            db.session.add(cbo)
            db.session.commit()
            result = publish_cbo_post(cbo, caption=CAPTION, fields={'focus': 'agriculture', 'activity_date': '2026-10-02'})
            self.assertEqual(result['activity'].kind, 'post')
            self.assertIn('Programs', result['sections'])
            saved = db.session.get(CBO, cbo.id)
            profile = json.loads(saved.ai_profile_json)
            self.assertEqual(profile['quantified_impact'][0]['metric_value'], '42')
            kinds = [row.kind for row in CBOActivity.query.filter_by(cbo_id=cbo.id).all()]
            self.assertEqual(kinds.count('post'), 1)
            self.assertNotIn('program', kinds)


class ActivityMediaTests(unittest.TestCase):
    def test_a_post_photo_is_kept_on_the_activity(self):
        class Row:
            media_json = json.dumps([{'id': 'clinic', 'filename': 'clinic.jpg'}])

        self.assertEqual(_activity_media_records(Row()), [{'id': 'clinic', 'alt': 'clinic.jpg'}])


if __name__ == '__main__':
    unittest.main()
