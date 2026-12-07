"""Google Forms API service — create CBO intake forms and read responses."""
from __future__ import annotations

import os
import re
from io import BytesIO
from typing import Any

import google.auth
from flask import current_app
from google.auth.credentials import Credentials
from google.auth.exceptions import DefaultCredentialsError
from google.oauth2 import credentials as oauth2_credentials
from google.oauth2 import service_account
from google.auth.exceptions import RefreshError
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload

_FORMS_SCOPES = [
    'https://www.googleapis.com/auth/forms.body',
    'https://www.googleapis.com/auth/forms.responses.readonly',
]

_DRIVE_SCOPES = [
    *_FORMS_SCOPES,
    'https://www.googleapis.com/auth/drive.readonly',
]

GENERAL_IMAGE_UPLOAD_TITLE = 'General CBO Images'
BOOKKEEPING_UPLOAD_TITLE = 'Bookkeeping Document Images'
REGISTRATION_UPLOAD_TITLE = 'Registration certificate'
GOVERNANCE_UPLOAD_TITLE = 'Governance documents'
FINANCIAL_STATEMENT_UPLOAD_TITLE = 'Audited accounts or financial statement'
MONITORING_UPLOAD_TITLE = 'Monitoring and evaluation plan'
ANECDOTAL_STORY_TITLE = "Share one anecdotal story that captures your CBO's impact"
ADDITIONAL_TRACKING_FIELDS_TITLE = 'Additional operations and data collection to include in your bookkeeping workspace'

CACHED_INTAKE_UPLOAD_KINDS = frozenset({
    'general_image',
    'registration_document',
    'governance_document',
    'financial_statement',
    'monitoring_plan',
})

_UPLOAD_GUIDANCE_ITEMS: list[dict[str, str]] = [
    {
        'title': 'Supporting Uploads',
        'description': (
            'Google Forms API cannot create file-upload questions programmatically. '
            'Open the Edit Form link after creation and add File upload questions with these exact titles so '
            f'Kumbu Connect can sync them: "{GENERAL_IMAGE_UPLOAD_TITLE}", "{BOOKKEEPING_UPLOAD_TITLE}", '
            f'"{REGISTRATION_UPLOAD_TITLE}", "{GOVERNANCE_UPLOAD_TITLE}", "{FINANCIAL_STATEMENT_UPLOAD_TITLE}", '
            f'and "{MONITORING_UPLOAD_TITLE}".'
        ),
    },
    {
        'title': 'Add File Upload Question: General CBO Images',
        'description': (
            f'In the form editor, insert a File upload question titled exactly "{GENERAL_IMAGE_UPLOAD_TITLE}" '
            'to collect photos of the CBO, staff, tools, or activity on the ground.'
        ),
    },
    {
        'title': 'Add File Upload Question: Bookkeeping Document Images',
        'description': (
            f'In the form editor, insert a File upload question titled exactly "{BOOKKEEPING_UPLOAD_TITLE}" '
            'to collect ledger pages, receipts, cashbooks, and other bookkeeping records for digitization.'
        ),
    },
    {
        'title': 'Add File Upload Question: Registration certificate',
        'description': (
            f'In the form editor, insert a File upload question titled exactly "{REGISTRATION_UPLOAD_TITLE}" '
            'for a photo or PDF of the registration certificate or acknowledgement.'
        ),
    },
    {
        'title': 'Add File Upload Question: Governance documents',
        'description': (
            f'In the form editor, insert a File upload question titled exactly "{GOVERNANCE_UPLOAD_TITLE}" '
            'for the constitution, a signed declaration, or the board list.'
        ),
    },
    {
        'title': 'Add File Upload Question: Audited accounts or financial statement',
        'description': (
            f'In the form editor, insert a File upload question titled exactly "{FINANCIAL_STATEMENT_UPLOAD_TITLE}" '
            'for the latest audited accounts, review, or financial statement.'
        ),
    },
    {
        'title': 'Add File Upload Question: Monitoring and evaluation plan',
        'description': (
            f'In the form editor, insert a File upload question titled exactly "{MONITORING_UPLOAD_TITLE}" '
            'for a monitoring plan or a page that shows what the organisation tracks.'
        ),
    },
]

def _intake_field(**kwargs) -> dict[str, Any]:
    """Build one intake question.

    `depth` is `core` for the short path, or `detail` for the optional
    follow-ups. Required questions stay on the core path so a person is
    never blocked by a hidden field.
    """
    spec = {
        'field_type': 'short_text',
        'required': False,
        'choices': [],
        'section': 'baseline',
        'depth': 'detail',
        'help': '',
        'placeholder': '',
        'input_type': 'text',
        'input_mode': 'text',
        'wide': False,
        'summary_key': '',
        'summary_format': 'text',
        'covers': [],
    }
    spec.update(kwargs)
    if spec['field_type'] == 'long_text':
        spec['question_type'] = 'PARAGRAPH'
        spec['wide'] = True
    elif spec['field_type'] == 'choice':
        spec['question_type'] = 'CHOICE'
    else:
        spec['question_type'] = 'SHORT_ANSWER'
    return spec


_INTAKE_SECTIONS: list[dict[str, str]] = [
    {
        'id': 'about',
        'group': 'Baseline',
        'title': 'About you',
        'subtitle': 'Who is filling this in. This is the contact on the profile.',
        'detail_summary': 'Another phone number, and the best way to reach the organisation',
        'form_description': 'Who is submitting this form. Starred questions are enough to continue. Other questions can be left blank.',
    },
    {
        'id': 'baseline',
        'group': 'Baseline',
        'title': 'Baseline',
        'subtitle': 'Name, registration, and purpose. A short answer is enough.',
        'detail_summary': 'Registration number, who registered you, and the exact year',
        'form_description': 'Name, registration, how long you have operated, and a one-sentence mission. A short answer is enough.',
    },
    {
        'id': 'governance',
        'group': 'Governance',
        'title': 'Governance',
        'subtitle': 'Optional. One choice per question is enough.',
        'detail_summary': 'Terms of office, declarations, member numbers, and the board list',
        'form_description': 'How the organisation is run. Leave a question blank if you do not have that document yet. A photo of the document is enough.',
    },
    {
        'id': 'financial',
        'group': 'Financial',
        'title': 'Financial',
        'subtitle': 'The bank question is required. Everything else can be a rough number, in Kenyan shillings.',
        'detail_summary': 'Bank name, expenses, reserves, debt, and past grants',
        'form_description': 'Use Kenyan shillings. Approximate numbers are fine. Do not enter a full bank account number.',
    },
    {
        'id': 'program',
        'group': 'Program',
        'title': 'Program',
        'subtitle': 'Optional. One sentence or a single choice is enough.',
        'detail_summary': 'Project write-ups, what you measure, a story, and references',
        'form_description': 'What the organisation does, where, and how it knows the work is succeeding. Short answers are enough.',
    },
    {
        'id': 'signoff',
        'group': '',
        'title': 'Sign off',
        'subtitle': 'Confirm the answers are true.',
        'detail_summary': '',
        'form_description': 'Type your name and today\'s date to confirm the answers are accurate.',
    },
]


_INTAKE_FIELD_SPECS: list[dict[str, Any]] = [
    _intake_field(
        id='full_name',
        title='Your full name',
        required=True,
        section='about',
        depth='core',
        summary_key='submitter_name',
        covers=['contact'],
    ),
    _intake_field(
        id='whatsapp_phone_number',
        title='WhatsApp phone number',
        required=True,
        section='about',
        depth='core',
        help='Kumbu sends login details and updates to this number. Include the country code, for example +254.',
        placeholder='+2547...',
        input_type='tel',
        input_mode='tel',
        summary_key='whatsapp_number',
        covers=['contact'],
    ),
    _intake_field(
        id='email_address',
        title='Email address',
        section='about',
        depth='core',
        help='Optional. With an email, Kumbu can set up sign-in as soon as the form syncs.',
        placeholder='name@email.com',
        input_type='email',
        input_mode='email',
        summary_key='email_address',
        covers=['contact'],
    ),
    _intake_field(
        id='position_role',
        title='Your position / role in the CBO',
        required=True,
        section='about',
        depth='core',
        placeholder='Chairperson, treasurer, coordinator...',
        summary_key='submitter_role',
        covers=['contact'],
    ),
    _intake_field(
        id='preferred_contact',
        title='Best way to reach the organisation',
        field_type='choice',
        section='about',
        depth='detail',
        choices=['WhatsApp', 'Phone call', 'Email'],
        summary_key='preferred_contact',
        covers=['contact'],
    ),
    _intake_field(
        id='organisation_phone',
        title='Organisation phone, if it is different from your WhatsApp',
        section='about',
        depth='detail',
        placeholder='+2547...',
        input_type='tel',
        input_mode='tel',
        summary_key='organisation_phone',
        covers=['contact'],
    ),
    _intake_field(
        id='cbo_name',
        title='CBO Name',
        required=True,
        section='baseline',
        depth='core',
        help='Write the name exactly as it appears on the registration certificate.',
        summary_key='cbo_name',
        covers=['name'],
    ),
    _intake_field(
        id='registration_status',
        title='Registration status',
        field_type='choice',
        required=True,
        section='baseline',
        depth='core',
        help='Registered means you have a certificate or acknowledgement. In progress is fine.',
        choices=['Registered', 'Registration in progress', 'Not registered yet', 'Not sure'],
        summary_key='registration_status',
        covers=['registration'],
    ),
    _intake_field(
        id='years_operating',
        title='How long has the organisation been operating?',
        field_type='choice',
        required=True,
        section='baseline',
        depth='core',
        wide=True,
        help='A range is enough. Add the exact year under Add detail if you know it.',
        choices=['Less than 1 year', '1 to 3 years', '4 to 10 years', 'More than 10 years'],
        summary_key='years_operating',
        covers=['years_operating'],
    ),
    _intake_field(
        id='mission_statement',
        title='Mission in one sentence',
        required=True,
        section='baseline',
        depth='core',
        wide=True,
        help='One sentence is enough.',
        placeholder='We help farmers in Kakamega store and sell their harvest.',
        summary_key='mission_statement',
        covers=['mission'],
    ),
    _intake_field(
        id='cbo_office_address',
        title='CBO Office Address',
        required=True,
        section='baseline',
        depth='core',
        wide=True,
        placeholder='Village, ward, county',
        summary_key='office_address',
        covers=['contact'],
    ),
    _intake_field(
        id='registration_number',
        title='Registration number',
        section='baseline',
        depth='detail',
        help='Copy it from the certificate if you have one nearby.',
        placeholder='For example, SOC/12345',
        summary_key='registration_number',
        covers=['registration'],
    ),
    _intake_field(
        id='registration_body',
        title='Where is the organisation registered?',
        section='baseline',
        depth='detail',
        placeholder='Attorney General, or a county office',
        summary_key='registration_body',
        covers=['registration'],
    ),
    _intake_field(
        id='year_incorporated',
        title='Year Incorporated',
        section='baseline',
        depth='detail',
        help='The four-digit year on the certificate, if you know it. For example 2016.',
        placeholder='2016',
        input_mode='numeric',
        summary_key='founded_year',
        covers=['years_operating'],
    ),
    _intake_field(
        id='leadership_rule',
        title='How are leaders chosen?',
        field_type='choice',
        section='governance',
        depth='core',
        choices=['Elected by members', 'Appointed', 'Founder still leads', 'Not formalised yet'],
        summary_key='leadership_rule',
        covers=['leadership_rule'],
    ),
    _intake_field(
        id='constitution_status',
        title='Does the organisation have a written constitution?',
        field_type='choice',
        section='governance',
        depth='core',
        wide=True,
        choices=['Written constitution', 'Still a draft', 'No constitution yet'],
        summary_key='constitution_status',
        covers=['constitution'],
    ),
    _intake_field(
        id='org_structure',
        title='How is the organisation set up?',
        field_type='choice',
        section='governance',
        depth='core',
        choices=['Members elect officials', 'Board with staff', 'Informal committee', 'Other'],
        summary_key='org_structure',
        covers=['org_structure'],
    ),
    _intake_field(
        id='board_status',
        title='Does the organisation have a board or committee?',
        field_type='choice',
        section='governance',
        depth='core',
        wide=True,
        choices=['Board or committee', 'A few officials only', 'Not yet'],
        summary_key='board_status',
        covers=['board_list'],
    ),
    _intake_field(
        id='leadership_term',
        title='How long do leaders serve?',
        field_type='choice',
        section='governance',
        depth='detail',
        choices=['1 year', '2 to 3 years', 'More than 3 years', 'No fixed term'],
        summary_key='leadership_term',
        covers=['leadership_rule'],
    ),
    _intake_field(
        id='declaration_status',
        title='Do leaders sign a declaration?',
        field_type='choice',
        section='governance',
        depth='detail',
        help='A declaration is a signed statement, such as a conflict-of-interest or registration declaration.',
        choices=['Yes, leaders sign one', 'Not yet', 'Not sure'],
        summary_key='declaration_status',
        covers=['declaration'],
    ),
    _intake_field(
        id='member_count',
        title='About how many members does the organisation have?',
        field_type='choice',
        section='governance',
        depth='detail',
        wide=True,
        choices=['Under 20', '20 to 100', 'More than 100', 'Not sure'],
        summary_key='member_count',
        covers=['org_structure'],
    ),
    _intake_field(
        id='org_structure_notes',
        title='Anything else about how the organisation is organised',
        field_type='long_text',
        section='governance',
        depth='detail',
        placeholder='For example: members elect a committee, and the committee hires two field officers.',
        summary_key='org_structure_notes',
        covers=['org_structure'],
    ),
    _intake_field(
        id='board_list',
        title='Board or committee members',
        field_type='long_text',
        section='governance',
        depth='detail',
        help='One person per line: name, then role. A photo of the list is also fine, in the documents section.',
        placeholder='Amina Otieno, Chairperson',
        summary_key='board_list',
        covers=['board_list'],
    ),
    _intake_field(
        id='registered_bank_account',
        title='Do you have a registered bank account dedicated to CBO programs and activity?',
        field_type='choice',
        required=True,
        section='financial',
        depth='core',
        wide=True,
        help='Choose Yes only if the account belongs to the organisation and is used for its programmes. Do not type the account number.',
        choices=['Yes', 'No'],
        summary_key='dedicated_bank_account',
        covers=['bank_account'],
    ),
    _intake_field(
        id='full_cbo_budget',
        title='Full CBO budget (past year)',
        section='financial',
        depth='core',
        help='The amount the organisation planned to spend last year, in Kenyan shillings. A rough number is fine.',
        placeholder='500000',
        input_mode='decimal',
        summary_key='full_budget',
        summary_format='money',
        covers=['budget'],
    ),
    _intake_field(
        id='funds_handled_last_year',
        title='Amount the organisation handled last year',
        section='financial',
        depth='core',
        wide=True,
        help='Add grants, member fees, and other income together. This is the money that actually came in, which can differ from the budget.',
        placeholder='350000',
        input_mode='decimal',
        summary_key='funds_handled_last_year',
        summary_format='money',
        covers=['amount'],
    ),
    _intake_field(
        id='funding_history_status',
        title='Has the organisation received funding from outside its members?',
        field_type='choice',
        section='financial',
        depth='core',
        wide=True,
        choices=['Received a grant or donor funds', 'Local support only', 'No outside funding yet'],
        summary_key='funding_history_status',
        covers=['funding_history'],
    ),
    _intake_field(
        id='audit_status',
        title="What is the status of the organisation's accounts?",
        field_type='choice',
        section='financial',
        depth='core',
        wide=True,
        help='An audit is a formal check by an independent person. Records only is still useful.',
        choices=['Audited in the last 2 years', 'Reviewed, but not audited', 'Records only', 'No formal accounts yet'],
        summary_key='audit_status',
        covers=['audited_accounts'],
    ),
    _intake_field(
        id='bank_name',
        title='Financial Institution (Bank) Name',
        section='financial',
        depth='detail',
        summary_key='bank_name',
        covers=['bank_account'],
    ),
    _intake_field(
        id='account_name',
        title='Name on the bank account',
        section='financial',
        depth='detail',
        help='The name printed on the account. Do not type the account number.',
        summary_key='account_name',
        covers=['bank_account'],
    ),
    _intake_field(
        id='bank_contact_information',
        title='Financial Institution (Bank) Contact Information',
        section='financial',
        depth='detail',
        wide=True,
        placeholder='Branch, or a phone number for the branch',
        summary_key='bank_contact',
        covers=['bank_account'],
    ),
    _intake_field(
        id='total_cbo_expenses',
        title='Total CBO expenses (past year)',
        section='financial',
        depth='detail',
        placeholder='400000',
        input_mode='decimal',
        summary_key='total_expenses',
        summary_format='money',
        covers=['budget'],
    ),
    _intake_field(
        id='expense_distribution',
        title='Describe how expenses were distributed',
        field_type='long_text',
        section='financial',
        depth='detail',
        placeholder='For example: seeds 40%, transport 20%, meetings 15%, the rest on tools.',
        summary_key='expense_distribution',
        covers=['budget'],
    ),
    _intake_field(
        id='debt_liabilities',
        title='CBO debt / liabilities',
        section='financial',
        depth='detail',
        placeholder='0',
        input_mode='decimal',
        summary_key='debt_liabilities',
        summary_format='money',
        covers=['amount'],
    ),
    _intake_field(
        id='cash_reserves',
        title='Full CBO cash reserves',
        section='financial',
        depth='detail',
        placeholder='50000',
        input_mode='decimal',
        summary_key='cash_reserves',
        summary_format='money',
        covers=['amount'],
    ),
    _intake_field(
        id='grants_obtained',
        title='Describe past and present grants obtained (donor, amount, dates, purpose)',
        field_type='long_text',
        section='financial',
        depth='detail',
        placeholder='2024, County youth fund, KSh 150,000, for a grain store.',
        summary_key='grants',
        covers=['funding_history'],
    ),
    _intake_field(
        id='main_county',
        title='Main county',
        section='program',
        depth='core',
        placeholder='Kakamega',
        summary_key='main_county',
        covers=['location'],
    ),
    _intake_field(
        id='cbo_program_locations',
        title='CBO Program Locations',
        field_type='long_text',
        section='program',
        depth='core',
        help='List the villages, wards, or sub-counties where you run programmes.',
        placeholder='Shinyalu ward, Khayega, and the weekly market',
        summary_key='program_locations',
        covers=['location'],
    ),
    _intake_field(
        id='problem_statement',
        title='What problem is the organisation solving?',
        section='program',
        depth='core',
        wide=True,
        placeholder='Farmers lose crops because there is nowhere to store them.',
        summary_key='problem_statement',
        covers=['problem'],
    ),
    _intake_field(
        id='objectives',
        title='What is the organisation trying to achieve in the next year?',
        section='program',
        depth='core',
        wide=True,
        placeholder='Train 200 farmers and open one store this year.',
        summary_key='objectives',
        covers=['objectives'],
    ),
    _intake_field(
        id='past_projects_status',
        title='How many projects has the organisation completed?',
        field_type='choice',
        section='program',
        depth='core',
        wide=True,
        choices=['None yet', '1 or 2', '3 or more'],
        summary_key='past_projects_status',
        covers=['past_projects'],
    ),
    _intake_field(
        id='monitoring_status',
        title='How does the organisation track its results?',
        field_type='choice',
        section='program',
        depth='core',
        wide=True,
        choices=['Written monitoring plan', 'We track a few numbers', 'Not yet'],
        summary_key='monitoring_status',
        covers=['monitoring_plan'],
    ),
    _intake_field(
        id='past_projects',
        title='Past projects and results',
        field_type='long_text',
        section='program',
        depth='detail',
        placeholder='2023 grain store. 80 farmers used it in the first season.',
        summary_key='past_projects',
        covers=['past_projects'],
    ),
    _intake_field(
        id='milestones',
        title='Describe any milestones achieved in the past three years',
        field_type='long_text',
        section='program',
        depth='detail',
        summary_key='milestones',
        covers=['past_projects'],
    ),
    _intake_field(
        id='me_indicators',
        title='What does the organisation measure?',
        section='program',
        depth='detail',
        wide=True,
        placeholder='Farmers trained, kilograms stored, groups meeting each month',
        summary_key='me_indicators',
        covers=['monitoring_plan'],
    ),
    _intake_field(
        id='additional_tracking_fields',
        title=ADDITIONAL_TRACKING_FIELDS_TITLE,
        field_type='long_text',
        section='program',
        depth='detail',
        help='Anything else you track, such as members served or crops sold, so it can be added to the bookkeeping sheet.',
        summary_key='additional_tracking_fields',
        summary_format='list',
        covers=['monitoring_plan'],
    ),
    _intake_field(
        id='anecdotal_story',
        title=ANECDOTAL_STORY_TITLE,
        field_type='long_text',
        section='program',
        depth='detail',
        summary_key='anecdotal_story',
        covers=['past_projects'],
    ),
    _intake_field(
        id='references',
        title='Please list three references: name, contact information (WhatsApp / email), and relationship with the CBO',
        field_type='long_text',
        section='program',
        depth='detail',
        help='People outside the organisation who know the work, such as a chief, a partner, or a past donor.',
        summary_key='references',
        covers=['contact'],
    ),
    _intake_field(
        id='signature_and_date',
        title='Signature and Date',
        required=True,
        section='signoff',
        depth='core',
        wide=True,
        help="Type your full name and today's date. This confirms the answers are accurate.",
        placeholder='Amina Otieno, 6 Dec 2026',
        summary_key='signature_and_date',
        covers=[],
    ),
]

_INTAKE_UPLOAD_SPECS: list[dict[str, Any]] = [
    {
        'id': 'registration_certificate',
        'title': REGISTRATION_UPLOAD_TITLE,
        'field_type': 'file_upload',
        'kind': 'registration_document',
        'group': 'Baseline',
        'accept': 'image/*,.pdf',
        'multiple': True,
        'description': 'A photo or PDF of the registration certificate. Optional.',
        'covers': ['registration'],
    },
    {
        'id': 'governance_documents',
        'title': GOVERNANCE_UPLOAD_TITLE,
        'field_type': 'file_upload',
        'kind': 'governance_document',
        'group': 'Governance',
        'accept': 'image/*,.pdf',
        'multiple': True,
        'description': 'Constitution, signed declaration, or board list. A photo of the page is enough.',
        'covers': ['constitution', 'declaration', 'board_list', 'org_structure'],
    },
    {
        'id': 'audited_accounts',
        'title': FINANCIAL_STATEMENT_UPLOAD_TITLE,
        'field_type': 'file_upload',
        'kind': 'financial_statement',
        'group': 'Financial',
        'accept': 'image/*,.pdf',
        'multiple': True,
        'description': 'Latest audited accounts, review, budget, or financial statement.',
        'covers': ['audited_accounts', 'budget'],
    },
    {
        'id': 'monitoring_plan',
        'title': MONITORING_UPLOAD_TITLE,
        'field_type': 'file_upload',
        'kind': 'monitoring_plan',
        'group': 'Program',
        'accept': 'image/*,.pdf',
        'multiple': True,
        'description': 'A monitoring plan, or one page that shows the numbers you track.',
        'covers': ['monitoring_plan'],
    },
    {
        'id': 'general_cbo_images',
        'title': GENERAL_IMAGE_UPLOAD_TITLE,
        'field_type': 'file_upload',
        'kind': 'general_image',
        'group': 'Program',
        'accept': 'image/*',
        'multiple': True,
        'description': 'Photos of the organisation, staff, tools, or activity on the ground.',
        'covers': [],
    },
    {
        'id': 'bookkeeping_document_images',
        'title': BOOKKEEPING_UPLOAD_TITLE,
        'field_type': 'file_upload',
        'kind': 'bookkeeping_document',
        'group': 'Financial',
        'accept': 'image/*,.pdf',
        'multiple': True,
        'description': 'Ledger pages, receipts, and cashbooks. Kumbu reads these into the bookkeeping sheet.',
        'covers': ['audited_accounts'],
    },
]

# ── CBO intake form question definitions ──────────────────────────────────────
# Each entry: (title, question_type, required, choices)
# question_type: 'SHORT_ANSWER' | 'PARAGRAPH' | 'CHOICE'
_INTAKE_QUESTIONS: list[tuple[str, str, bool, list[str]]] = [
    (
        str(field_spec['title']),
        str(field_spec['question_type']),
        bool(field_spec.get('required')),
        list(field_spec.get('choices') or []),
    )
    for field_spec in _INTAKE_FIELD_SPECS
]


def get_intake_form_schema() -> dict[str, Any]:
    return {
        'title': 'CBO Intake Form',
        'sections': [dict(section) for section in _INTAKE_SECTIONS],
        'fields': [dict(field_spec) for field_spec in _INTAKE_FIELD_SPECS],
        'upload_fields': [dict(upload_spec) for upload_spec in _INTAKE_UPLOAD_SPECS],
        'guidance_items': [dict(item) for item in _UPLOAD_GUIDANCE_ITEMS],
    }


def _normalize_question_title(value: str) -> str:
    return re.sub(r'[^a-z0-9]+', ' ', str(value or '').lower()).strip()


def upload_kind_for_question_title(question_title: str) -> str:
    """Classify an intake file upload so supporting documents are stored, not parsed as ledgers."""
    normalized = _normalize_question_title(question_title)
    for spec in _INTAKE_UPLOAD_SPECS:
        if _normalize_question_title(spec.get('title') or '') == normalized and normalized:
            return str(spec.get('kind') or 'other')
    if 'general' in normalized and 'cbo' in normalized and 'image' in normalized:
        return 'general_image'
    if 'bookkeeping' in normalized:
        return 'bookkeeping_document'
    if 'registration' in normalized:
        return 'registration_document'
    if 'governance' in normalized or 'constitution' in normalized:
        return 'governance_document'
    if 'audit' in normalized or 'financial statement' in normalized:
        return 'financial_statement'
    if 'monitoring' in normalized:
        return 'monitoring_plan'
    return 'other'


def _question_item_for_field(field: dict[str, Any]) -> dict[str, Any]:
    return _make_question_item(
        str(field.get('title') or ''),
        str(field.get('question_type') or 'SHORT_ANSWER'),
        bool(field.get('required')),
        list(field.get('choices') or []),
        description=str(field.get('help') or ''),
    )


def _intake_form_create_items() -> list[dict[str, Any]]:
    sections = {section['id']: section for section in _INTAKE_SECTIONS}
    items = []
    started = set()
    for field in _INTAKE_FIELD_SPECS:
        section_id = str(field.get('section') or '')
        section = sections.get(section_id)
        if section and section_id not in started:
            started.add(section_id)
            items.append(_make_text_item(
                section['title'],
                section.get('form_description') or section.get('subtitle') or '',
            ))
        items.append(_question_item_for_field(field))
    return items


def _default_adc_path() -> str:
    return os.path.expanduser('~/.config/gcloud/application_default_credentials.json')


def _token_path() -> str:
    return (current_app.config.get('GOOGLE_OAUTH_TOKEN_JSON') or '').strip()


def _load_authorized_user_file(file_path: str, scopes: list[str]) -> Credentials:
    return oauth2_credentials.Credentials.from_authorized_user_file(
        file_path,
        scopes=scopes,
    )


def _get_credentials(scopes: list[str] | None = None) -> Credentials:
    scopes = scopes or _FORMS_SCOPES
    authorized_user_path = (current_app.config.get('GOOGLE_AUTHORIZED_USER_JSON') or '').strip()
    oauth_client_secret_json = (current_app.config.get('GOOGLE_OAUTH_CLIENT_SECRET_JSON') or '').strip()
    oauth_client_id = (current_app.config.get('GOOGLE_OAUTH_CLIENT_ID') or '').strip()
    oauth_client_secret = (current_app.config.get('GOOGLE_OAUTH_CLIENT_SECRET') or '').strip()
    oauth_is_configured = bool(
        authorized_user_path
        or oauth_client_secret_json
        or oauth_client_id
        or oauth_client_secret
    )

    if authorized_user_path:
        if not os.path.exists(authorized_user_path):
            raise RuntimeError(
                'GOOGLE_AUTHORIZED_USER_JSON is set, but the file does not exist. '
                'Point it to an authorized-user OAuth JSON for the Gmail account that should own the forms.'
            )
        return _load_authorized_user_file(authorized_user_path, scopes)

    token_path = _token_path()
    if token_path and os.path.exists(token_path):
        return _load_authorized_user_file(token_path, scopes)

    if current_app.config.get('ALLOW_GOOGLE_ADC_FALLBACK'):
        try:
            credentials, _ = google.auth.default(scopes=scopes)
            if credentials is not None:
                return credentials
        except DefaultCredentialsError:
            pass

    if oauth_is_configured:
        raise RuntimeError(
            'Google Forms is configured to use Gmail OAuth, but no user token has been saved yet. '
            'Run python authorize_google_forms.py after setting a valid desktop OAuth client JSON or '
            'correct GOOGLE_OAUTH_CLIENT_ID/GOOGLE_OAUTH_CLIENT_SECRET values. The current OAuth setup '
            'has not produced a saved token file at GOOGLE_OAUTH_TOKEN_JSON.'
        )

    sa_path = current_app.config.get('FIREBASE_SERVICE_ACCOUNT_JSON', '')
    if not sa_path or not os.path.exists(sa_path):
        raise RuntimeError(
            'No Google user OAuth credential is available, and FIREBASE_SERVICE_ACCOUNT_JSON is not set '
            'or the file does not exist. Configure GOOGLE_AUTHORIZED_USER_JSON or run '
            'gcloud auth application-default login for the Gmail account that should own the forms.'
        )
    return service_account.Credentials.from_service_account_file(sa_path, scopes=scopes)


def google_forms_enabled() -> bool:
    authorized_user_path = (current_app.config.get('GOOGLE_AUTHORIZED_USER_JSON') or '').strip()
    token_path = _token_path()
    sa_path = current_app.config.get('FIREBASE_SERVICE_ACCOUNT_JSON', '')
    return bool(
        (authorized_user_path and os.path.exists(authorized_user_path))
        or (token_path and os.path.exists(token_path))
        or (current_app.config.get('ALLOW_GOOGLE_ADC_FALLBACK') and os.path.exists(_default_adc_path()))
        or (sa_path and os.path.exists(sa_path))
    )


def google_forms_user_oauth_ready() -> bool:
    client_secret_path = (current_app.config.get('GOOGLE_OAUTH_CLIENT_SECRET_JSON') or '').strip()
    return bool(client_secret_path and os.path.exists(client_secret_path))


def expected_upload_question_titles() -> dict[str, str]:
    return {
        'general_image': GENERAL_IMAGE_UPLOAD_TITLE,
        'bookkeeping_document': BOOKKEEPING_UPLOAD_TITLE,
        'registration_document': REGISTRATION_UPLOAD_TITLE,
        'governance_document': GOVERNANCE_UPLOAD_TITLE,
        'financial_statement': FINANCIAL_STATEMENT_UPLOAD_TITLE,
        'monitoring_plan': MONITORING_UPLOAD_TITLE,
    }


def _build_service():
    creds = _get_credentials(_FORMS_SCOPES)
    return build('forms', 'v1', credentials=creds, cache_discovery=False)


def _build_drive_service():
    creds = _get_credentials(_DRIVE_SCOPES)
    return build('drive', 'v3', credentials=creds, cache_discovery=False)


def _refresh_error_message(context: str, needs_drive_access: bool = False) -> str:
    if needs_drive_access:
        return (
            f'{context} failed because the saved Google OAuth token does not include the required Google Drive access. '
            'Rerun authorize_google_forms.py with the same Gmail account that owns the form, then sync again.'
        )
    return (
        f'{context} failed because the saved Google OAuth token is no longer valid for the requested Google Forms scopes. '
        'Rerun authorize_google_forms.py with the same Gmail account that owns the form, then retry.'
    )


def _make_question_item(title: str, q_type: str, required: bool, choices: list[str], description: str = '') -> dict[str, Any]:
    if q_type == 'SHORT_ANSWER':
        question = {
            'required': required,
            'textQuestion': {'paragraph': False},
        }
    elif q_type == 'PARAGRAPH':
        question = {
            'required': required,
            'textQuestion': {'paragraph': True},
        }
    elif q_type == 'CHOICE':
        question = {
            'required': required,
            'choiceQuestion': {
                'type': 'RADIO',
                'options': [{'value': choice} for choice in choices],
            },
        }
    else:
        question = {'required': required, 'textQuestion': {'paragraph': False}}

    item = {
        'title': title,
        'questionItem': {'question': question},
    }
    if description:
        item['description'] = description
    return item


def _make_text_item(title: str, description: str) -> dict[str, Any]:
    return {
        'title': title,
        'description': description,
        'textItem': {},
    }


def _question_kind(question: dict[str, Any]) -> str:
    if question.get('fileUploadQuestion') is not None:
        return 'file_upload'
    if question.get('choiceQuestion') is not None:
        return 'choice'
    if question.get('textQuestion') is not None:
        return 'paragraph' if question.get('textQuestion', {}).get('paragraph') else 'short_answer'
    if question.get('scaleQuestion') is not None:
        return 'scale'
    if question.get('dateQuestion') is not None:
        return 'date'
    if question.get('timeQuestion') is not None:
        return 'time'
    return 'unknown'


def _question_map(form_meta: dict[str, Any]) -> dict[str, dict[str, Any]]:
    mapping: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(form_meta.get('items') or []):
        q_item = item.get('questionItem') or {}
        question = q_item.get('question') or {}
        question_id = question.get('questionId', '')
        if not question_id:
            continue
        mapping[question_id] = {
            'title': item.get('title', question_id),
            'description': item.get('description', ''),
            'kind': _question_kind(question),
            'required': bool(question.get('required')),
            'index': index,
        }
    return mapping


def ensure_intake_form_upload_guidance(form_id: str) -> None:
    try:
        service = _build_service()
        form_meta = service.forms().get(formId=form_id).execute()
    except RefreshError as exc:
        raise RuntimeError(_refresh_error_message(f'Failed to inspect Google Form {form_id}')) from exc
    except HttpError as exc:
        raise RuntimeError(f'Failed to inspect Google Form {form_id}: {exc}') from exc

    existing_titles = {str(item.get('title', '')).strip() for item in (form_meta.get('items') or [])}
    next_index = len(form_meta.get('items') or [])
    requests_payload = []
    for guidance in _UPLOAD_GUIDANCE_ITEMS:
        if guidance['title'] in existing_titles:
            continue
        requests_payload.append({
            'createItem': {
                'item': _make_text_item(guidance['title'], guidance['description']),
                'location': {'index': next_index},
            }
        })
        next_index += 1

    if not requests_payload:
        return

    try:
        service.forms().batchUpdate(
            formId=form_id,
            body={'requests': requests_payload},
        ).execute()
    except RefreshError as exc:
        raise RuntimeError(_refresh_error_message(f'Failed to add upload guidance to Google Form {form_id}')) from exc
    except HttpError as exc:
        raise RuntimeError(f'Failed to add upload guidance to Google Form {form_id}: {exc}') from exc


def ensure_intake_form_questions(form_id: str) -> None:
    """Append intake questions that an older Google Form does not have yet.

    Existing questions stay where they are so answers already collected keep
    their question ids. New questions are added at the end.
    """
    try:
        service = _build_service()
        form_meta = service.forms().get(formId=form_id).execute()
    except RefreshError as exc:
        raise RuntimeError(_refresh_error_message(f'Failed to inspect Google Form {form_id}')) from exc
    except HttpError as exc:
        raise RuntimeError(f'Failed to inspect Google Form {form_id}: {exc}') from exc

    existing_titles = {str(item.get('title') or '').strip() for item in (form_meta.get('items') or [])}
    missing = [
        field for field in _INTAKE_FIELD_SPECS
        if str(field.get('title') or '').strip() and str(field.get('title') or '').strip() not in existing_titles
    ]
    if not missing:
        return

    next_index = len(form_meta.get('items') or [])
    requests_payload = []
    intro_title = 'More profile details'
    if intro_title not in existing_titles:
        requests_payload.append({
            'createItem': {
                'item': _make_text_item(
                    intro_title,
                    'Optional questions for baseline, governance, financial, and programme facts. '
                    'Leave a question blank if you do not have the answer yet.',
                ),
                'location': {'index': next_index},
            }
        })
        next_index += 1

    for field in missing:
        requests_payload.append({
            'createItem': {
                'item': _question_item_for_field(field),
                'location': {'index': next_index},
            }
        })
        next_index += 1

    try:
        service.forms().batchUpdate(
            formId=form_id,
            body={'requests': requests_payload},
        ).execute()
    except RefreshError as exc:
        raise RuntimeError(_refresh_error_message(f'Failed to add questions to Google Form {form_id}')) from exc
    except HttpError as exc:
        raise RuntimeError(f'Failed to add questions to Google Form {form_id}: {exc}') from exc


def create_cbo_intake_form(cbo_name: str) -> dict[str, str]:
    """Create a new CBO intake Google Form.

    Returns a dict with keys: form_id, edit_url, responder_url.
    Raises RuntimeError on failure.
    """
    form_body = {
        'info': {
            'title': f'{cbo_name} — CBO Intake Form',
            'documentTitle': f'{cbo_name} CBO Intake',
        }
    }
    try:
        service = _build_service()
    except RefreshError as exc:
        raise RuntimeError(_refresh_error_message('Failed to create Google Form')) from exc

    try:
        created = service.forms().create(body=form_body).execute()
    except RefreshError as exc:
        raise RuntimeError(_refresh_error_message('Failed to create Google Form')) from exc
    except HttpError as exc:
        raise RuntimeError(f'Failed to create Google Form: {exc}') from exc

    form_id = created['formId']

    requests_payload = []
    for index, item in enumerate(_intake_form_create_items()):
        requests_payload.append({
            'createItem': {
                'item': item,
                'location': {'index': index},
            }
        })

    try:
        service.forms().batchUpdate(
            formId=form_id,
            body={'requests': requests_payload},
        ).execute()
        ensure_intake_form_upload_guidance(form_id)
    except RefreshError as exc:
        raise RuntimeError(_refresh_error_message(f'Failed to add questions to Google Form {form_id}')) from exc
    except HttpError as exc:
        raise RuntimeError(f'Failed to add questions to Google Form {form_id}: {exc}') from exc

    return {
        'form_id': form_id,
        'edit_url': f'https://docs.google.com/forms/d/{form_id}/edit',
        'responder_url': f'https://docs.google.com/forms/d/{form_id}/viewform',
    }


def get_form_response_bundle(form_id: str) -> dict[str, Any]:
    try:
        service = _build_service()
        form_meta = service.forms().get(formId=form_id).execute()
    except RefreshError as exc:
        raise RuntimeError(_refresh_error_message(f'Failed to fetch form metadata for {form_id}')) from exc
    except HttpError as exc:
        raise RuntimeError(f'Failed to fetch form metadata for {form_id}: {exc}') from exc

    responses: list[dict[str, Any]] = []
    page_token = None
    try:
        while True:
            payload = service.forms().responses().list(
                formId=form_id,
                pageToken=page_token,
            ).execute()
            responses.extend(payload.get('responses') or [])
            page_token = payload.get('nextPageToken')
            if not page_token:
                break
    except RefreshError as exc:
        raise RuntimeError(_refresh_error_message(f'Failed to fetch responses for form {form_id}')) from exc
    except HttpError as exc:
        raise RuntimeError(f'Failed to fetch responses for form {form_id}: {exc}') from exc

    question_map = _question_map(form_meta)
    ordered_questions = sorted(question_map.items(), key=lambda item: item[1]['index'])
    structured_responses = []

    for response in responses:
        answers_by_id = response.get('answers') or {}
        structured_answers = []
        file_uploads = []

        for question_id, meta in ordered_questions:
            answer_obj = answers_by_id.get(question_id)
            if not answer_obj:
                continue

            text_answers = answer_obj.get('textAnswers', {}).get('answers', [])
            if text_answers:
                values = [str(answer.get('value', '')).strip() for answer in text_answers if str(answer.get('value', '')).strip()]
                structured_answers.append({
                    'question_id': question_id,
                    'title': meta['title'],
                    'kind': meta['kind'],
                    'answer_type': 'text',
                    'values': values,
                })
                continue

            uploaded_files = answer_obj.get('fileUploadAnswers', {}).get('answers', [])
            if uploaded_files:
                files = []
                for uploaded in uploaded_files:
                    file_info = {
                        'file_id': uploaded.get('fileId', ''),
                        'file_name': uploaded.get('fileName', ''),
                        'mime_type': uploaded.get('mimeType', ''),
                    }
                    files.append(file_info)
                    file_uploads.append({
                        'question_id': question_id,
                        'question_title': meta['title'],
                        **file_info,
                    })

                structured_answers.append({
                    'question_id': question_id,
                    'title': meta['title'],
                    'kind': meta['kind'],
                    'answer_type': 'file_upload',
                    'files': files,
                })

        structured_responses.append({
            'response_id': response.get('responseId', ''),
            'create_time': response.get('createTime', ''),
            'submitted_at': response.get('lastSubmittedTime', ''),
            'respondent_email': response.get('respondentEmail', ''),
            'answers': structured_answers,
            'file_uploads': file_uploads,
            'raw_response': response,
        })

    structured_responses.sort(key=lambda item: item.get('submitted_at') or item.get('create_time') or '', reverse=True)
    return {
        'form_id': form_id,
        'form_title': (form_meta.get('info') or {}).get('title', ''),
        'questions': [
            {
                'question_id': question_id,
                **meta,
            }
            for question_id, meta in ordered_questions
        ],
        'responses': structured_responses,
    }


def download_drive_file(file_id: str) -> dict[str, Any]:
    try:
        drive_service = _build_drive_service()
        metadata = drive_service.files().get(
            fileId=file_id,
            fields='id,name,mimeType,webViewLink,thumbnailLink',
        ).execute()
        request = drive_service.files().get_media(fileId=file_id)
        output = BytesIO()
        downloader = MediaIoBaseDownload(output, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
    except RefreshError as exc:
        raise RuntimeError(
            _refresh_error_message(
                f'Failed to download Google Drive file {file_id}',
                needs_drive_access=True,
            )
        ) from exc
    except HttpError as exc:
        raise RuntimeError(
            f'Failed to download Google Drive file {file_id}. '
            'If this is a permissions error, rerun authorize_google_forms.py with the same Gmail account that owns the form so the saved token includes Google Drive read access.'
        ) from exc

    return {
        'file_id': metadata.get('id', file_id),
        'file_name': metadata.get('name', ''),
        'mime_type': metadata.get('mimeType', 'application/octet-stream'),
        'web_view_link': metadata.get('webViewLink', ''),
        'thumbnail_link': metadata.get('thumbnailLink', ''),
        'bytes': output.getvalue(),
    }


def get_form_responses(form_id: str) -> list[dict[str, Any]]:
    """Return all submitted responses for a form as a list of flat dicts."""
    bundle = get_form_response_bundle(form_id)
    results = []
    for response in bundle.get('responses') or []:
        row: dict[str, Any] = {
            'response_id': response.get('response_id', ''),
            'submitted_at': response.get('submitted_at', ''),
            'respondent_email': response.get('respondent_email', ''),
        }
        for answer in response.get('answers') or []:
            if answer.get('answer_type') == 'text':
                row[answer.get('title', '')] = ', '.join(answer.get('values') or [])
            elif answer.get('answer_type') == 'file_upload':
                row[answer.get('title', '')] = ', '.join(
                    file_entry.get('file_name', '') for file_entry in (answer.get('files') or []) if file_entry.get('file_name')
                )
        results.append(row)
    return results
