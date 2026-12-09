import json
import unittest
import zipfile
from io import BytesIO

from webapp.grant_form_parser import parse_grant_form_text, read_grant_form_text
from webapp.grant_network_service import (
    application_questions,
    fit_label,
    format_amount_range,
    funder_key,
    normalize_funder_name,
    prefill_answers,
    region_matches,
    score_grant_for_cbo,
)


def _grant(interests=(), regions=(), key='n:lake basin fund', closing_soon=False):
    return {
        'interest_areas': list(interests),
        'regions': list(regions),
        'funder_key': key,
        'closing_soon': closing_soon,
    }


class RegionTests(unittest.TestCase):
    def test_county_suffix_is_ignored(self):
        self.assertTrue(region_matches(['Kisumu County'], 'otonglo, kisumu, kenya'))

    def test_a_region_must_be_a_whole_word(self):
        self.assertFalse(region_matches(['Busia'], 'abusiabad'))

    def test_other_regions_do_not_match(self):
        self.assertFalse(region_matches(['Nairobi', 'Mombasa'], 'kisumu county, kenya'))


class GrantFitTests(unittest.TestCase):
    def test_a_grant_limited_to_another_region_is_not_shown(self):
        fit = score_grant_for_cbo(_grant(['water'], ['Turkana']), ['water'], 'kisumu, kenya')
        self.assertFalse(fit['eligible'])

    def test_shared_work_and_region_make_a_strong_fit(self):
        fit = score_grant_for_cbo(_grant(['water', 'healthcare'], ['Kisumu']), ['water', 'healthcare'], 'kisumu, kenya')
        self.assertTrue(fit['eligible'])
        self.assertTrue(fit['is_match'])
        self.assertEqual(fit_label(fit['score']), 'Strong fit')
        self.assertIn('Matches your work in Water & sanitation and Health', fit['reasons'])

    def test_unrelated_work_is_eligible_but_not_a_match(self):
        fit = score_grant_for_cbo(_grant(['education']), ['agriculture'], 'kisumu')
        self.assertTrue(fit['eligible'])
        self.assertFalse(fit['is_match'])

    def test_a_grant_open_to_any_work_counts_as_a_match(self):
        fit = score_grant_for_cbo(_grant(), ['agriculture'], 'kisumu')
        self.assertTrue(fit['is_match'])

    def test_past_funding_raises_the_score(self):
        base = score_grant_for_cbo(_grant(['water']), ['water'], 'kisumu')
        funded = score_grant_for_cbo(_grant(['water']), ['water'], 'kisumu', already_funded_by={'n:lake basin fund'})
        peers = score_grant_for_cbo(_grant(['water']), ['water'], 'kisumu', funded_tags={'n:lake basin fund': ['water']})
        self.assertGreater(funded['score'], peers['score'])
        self.assertGreater(peers['score'], base['score'])


class FunderIdentityTests(unittest.TestCase):
    def test_platform_funders_key_on_user_id(self):
        self.assertEqual(funder_key(7, 'Anything'), 'u7')

    def test_outside_funders_key_on_a_normalised_name(self):
        self.assertEqual(funder_key(None, 'The Lake Basin Fund, Ltd.'), 'n:lake basin fund')
        self.assertEqual(normalize_funder_name('Maji-Safi Trust'), 'maji safi trust')


class AmountTests(unittest.TestCase):
    def test_ranges_read_naturally(self):
        self.assertEqual(format_amount_range(50_000, 500_000), 'KES 50k to 500k')
        self.assertEqual(format_amount_range(None, 1_200_000), 'Up to KES 1.2M')
        self.assertEqual(format_amount_range(None, None), '')


class _Grant:
    funder = None
    funder_name = 'Maji Safi Trust'

    def __init__(self, questions='[]'):
        self.questions_json = questions


class _Cbo:
    flagship_summary = ''
    focus_areas = 'Rural livelihood, youth'
    location = 'Otonglo, Kisumu'

    def __init__(self, profile='{}'):
        self.ai_profile_json = profile


class ApplicationFormTests(unittest.TestCase):
    def test_funder_questions_follow_the_standard_ones(self):
        questions = application_questions(_Grant('["How will you keep it running?", ""]'))
        self.assertEqual(questions[0]['key'], 'summary')
        self.assertEqual(questions[-1]['key'], 'funder_1')
        self.assertEqual(questions[-1]['label'], 'How will you keep it running?')
        self.assertTrue(questions[-1]['required'])
        self.assertEqual(sum(1 for q in questions if q['key'].startswith('funder_')), 1)

    def test_an_uploaded_form_replaces_the_standard_questions(self):
        grant = _Grant(json.dumps([{
            'key': 'field_legal_name',
            'label': 'Legal name of your organisation',
            'type': 'short',
            'required': True,
            'hint': '',
            'options': [],
        }]))
        grant.application_mode = 'uploaded'
        questions = application_questions(grant)
        self.assertEqual([item['key'] for item in questions], ['field_legal_name'])
        self.assertEqual(questions[0]['type'], 'short')
        self.assertEqual(questions[0]['min_length'], 2)

    def test_answers_start_from_the_public_profile(self):
        answers = prefill_answers(_Cbo('{"public_sources": {"summary": "KIWA supports widows and orphans."}}'))
        self.assertEqual(answers['summary'], 'KIWA supports widows and orphans.')
        self.assertEqual(answers['need'], 'We work on rural livelihood, youth in Otonglo, Kisumu.')


WATER_FORM = """Lake Basin Water Fund
Community water points 2027

Small grants for community groups that build or repair water points and train local committees to run them.

Award size: KES 50,000 to 500,000
Deadline: 30 June 2027
Regions: Kisumu, Siaya
Who can apply: Registered CBOs with at least one year of activity.

Application questions
1. What is the legal name of your organisation?
2. In which county will the water point be built?
3. How many people will use it each day?
4. Have you received a grant from us before? Yes / No
5. Which type of water point are you proposing? Borehole / Spring protection / Rain tank
6. Describe how the community will keep the water point running after the grant ends.
"""


class GrantFormParseTests(unittest.TestCase):
    def test_a_written_form_becomes_application_fields(self):
        parsed = parse_grant_form_text(WATER_FORM, 'community-water-points.docx')
        self.assertEqual(parsed['title'], 'Community water points 2027')
        self.assertIn('community groups', parsed['summary'].lower())
        self.assertEqual(parsed['amount_min'], 50000)
        self.assertEqual(parsed['amount_max'], 500000)
        self.assertEqual(parsed['currency'], 'KES')
        self.assertEqual(parsed['deadline'], '2027-06-30')
        self.assertEqual(parsed['regions'], ['Kisumu', 'Siaya'])
        self.assertIn('Registered CBOs', parsed['eligibility'])
        self.assertIn('water', parsed['interest_areas'])
        kinds = {field['label']: field['type'] for field in parsed['fields']}
        self.assertEqual(kinds['What is the legal name of your organisation?'], 'short')
        self.assertEqual(kinds['How many people will use it each day?'], 'number')
        self.assertEqual(kinds['Have you received a grant from us before?'], 'yesno')
        choice = next(field for field in parsed['fields'] if field['type'] == 'choice')
        self.assertEqual(choice['options'], ['Borehole', 'Spring protection', 'Rain tank'])
        self.assertTrue(any(field['type'] == 'long' and 'keep the water point' in field['label'] for field in parsed['fields']))

    def test_a_word_file_is_read_as_text(self):
        xml = (
            '<?xml version="1.0"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
            '<w:p><w:r><w:t>Community water points 2027</w:t></w:r></w:p>'
            '<w:p><w:r><w:t>1. What is the legal name of your organisation?</w:t></w:r></w:p>'
            '</w:body></w:document>'
        )
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('word/document.xml', xml)
        text, images = read_grant_form_text('call.docx', buffer.getvalue())
        self.assertEqual(images, [])
        parsed = parse_grant_form_text(text, 'call.docx')
        self.assertEqual(parsed['title'], 'Community water points 2027')
        self.assertEqual(parsed['fields'][0]['label'], 'What is the legal name of your organisation?')


if __name__ == '__main__':
    unittest.main()
