import unittest

from webapp.google_forms_service import (
    _intake_form_create_items,
    get_intake_form_schema,
    upload_kind_for_question_title,
)


DOSSIER_LABELS = {
    'name',
    'registration',
    'years_operating',
    'contact',
    'mission',
    'leadership_rule',
    'declaration',
    'constitution',
    'org_structure',
    'board_list',
    'budget',
    'amount',
    'bank_account',
    'funding_history',
    'audited_accounts',
    'objectives',
    'problem',
    'past_projects',
    'monitoring_plan',
    'location',
}

LEGACY_TITLES = {
    'Your full name',
    'WhatsApp phone number',
    'Email address',
    'Your position / role in the CBO',
    'CBO Name',
    'Year Incorporated',
    'CBO Office Address',
    'CBO Program Locations',
    'Financial Institution (Bank) Name',
    'Do you have a registered bank account dedicated to CBO programs and activity?',
    'Full CBO budget (past year)',
    'Describe past and present grants obtained (donor, amount, dates, purpose)',
    'Signature and Date',
}


class IntakeSchemaTests(unittest.TestCase):
    def test_every_dossier_label_has_a_question_or_upload(self):
        schema = get_intake_form_schema()
        covered = set()
        for field in schema['fields'] + schema['upload_fields']:
            covered.update(field.get('covers') or [])
        self.assertEqual(covered & DOSSIER_LABELS, DOSSIER_LABELS)

    def test_required_questions_stay_on_the_short_path(self):
        schema = get_intake_form_schema()
        required = [field for field in schema['fields'] if field.get('required')]
        self.assertTrue(required)
        for field in required:
            self.assertEqual(field.get('depth'), 'core', field['id'])
        required_ids = {field['id'] for field in required}
        self.assertIn('mission_statement', required_ids)
        self.assertIn('registration_status', required_ids)
        self.assertIn('years_operating', required_ids)
        self.assertNotIn('year_incorporated', required_ids)

    def test_legacy_question_titles_are_unchanged(self):
        titles = {field['title'] for field in get_intake_form_schema()['fields']}
        self.assertTrue(LEGACY_TITLES <= titles)

    def test_sections_follow_the_four_headings(self):
        groups = [section['group'] for section in get_intake_form_schema()['sections'] if section.get('group')]
        self.assertEqual(groups, ['Baseline', 'Baseline', 'Governance', 'Financial', 'Program'])

    def test_new_google_form_starts_with_section_headings(self):
        titles = [item['title'] for item in _intake_form_create_items()]
        self.assertEqual(titles[0], 'About you')
        self.assertIn('Baseline', titles)
        self.assertIn('Governance', titles)
        self.assertIn('Financial', titles)
        self.assertIn('Program', titles)
        self.assertLess(titles.index('Baseline'), titles.index('Registration status'))

    def test_supporting_documents_are_not_treated_as_ledgers(self):
        self.assertEqual(upload_kind_for_question_title('Registration certificate'), 'registration_document')
        self.assertEqual(upload_kind_for_question_title('Governance documents'), 'governance_document')
        self.assertEqual(
            upload_kind_for_question_title('Audited accounts or financial statement'),
            'financial_statement',
        )
        self.assertEqual(upload_kind_for_question_title('Bookkeeping Document Images'), 'bookkeeping_document')
        self.assertEqual(upload_kind_for_question_title('General CBO Images'), 'general_image')


if __name__ == '__main__':
    unittest.main()
