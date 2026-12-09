"""Grant calls matched to a CBO profile, and the funder-to-CBO funding network."""
from __future__ import annotations

import json
import os
import re
from collections import defaultdict
from datetime import date, datetime

from .funder_personalization_service import (
    infer_cbo_interest_tags,
    interest_choice_values,
    interest_label,
)
from .grant_form_parser import (
    GrantFormReadError,
    normalize_question,
    owned_form_storage,
    questions_from_post,
)
from .models import (
    CBO,
    FunderProfile,
    FundingAuditDocument,
    GrantApplication,
    GrantAward,
    GrantOpportunity,
    User,
    db,
)

INTERNAL_CBO_SLUGS = {'kumbu-internal-onboarding-source'}
CLOSING_SOON_DAYS = 14
MIN_ANSWER_LENGTH = 20

STANDARD_QUESTIONS = (
    ('summary', 'What will you do with this grant?', 'Describe the project or activities in a few sentences.', True),
    ('need', 'What need in your community does this address?', 'Who is affected and why it matters now.', True),
    ('reach', 'Who will benefit, and how many people?', 'For example: 120 girls in 4 schools in Kisumu West.', True),
    ('budget', 'How will you spend the money?', 'Main costs and roughly how much each one is.', True),
    ('timeline', 'When will the work happen?', 'Start date, key steps, and when it ends.', False),
    ('measure', 'How will you know it worked?', 'What you will count or check, and how you will report it.', True),
)

APPLICATION_STATUS_LABELS = {
    GrantApplication.STATUS_DRAFT: 'Draft',
    GrantApplication.STATUS_SUBMITTED: 'Submitted',
    GrantApplication.STATUS_REVIEWING: 'Under review',
    GrantApplication.STATUS_AWARDED: 'Awarded',
    GrantApplication.STATUS_DECLINED: 'Not selected',
}


class GrantInputError(ValueError):
    pass


def _as_list(raw) -> list:
    if isinstance(raw, list):
        return raw
    try:
        value = json.loads(raw or '[]')
    except (TypeError, ValueError):
        return []
    return value if isinstance(value, list) else []


def _safe_profile(cbo: CBO) -> dict:
    try:
        value = json.loads(cbo.ai_profile_json or '{}')
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def normalize_funder_name(name: str) -> str:
    text = re.sub(r'[^a-z0-9]+', ' ', str(name or '').lower()).strip()
    return re.sub(r'\b(the|inc|ltd|limited)\b', '', text).strip()


def initials_for(name: str) -> str:
    words = [word for word in re.split(r'\s+', str(name or '').strip()) if word and word[0].isalnum()]
    return ''.join(word[0] for word in words[:2]).upper() or 'F'


def format_money(amount: float | None, currency: str = 'KES') -> str:
    if amount is None:
        return ''
    value = float(amount)
    code = (currency or 'KES').upper()
    if value >= 1_000_000:
        text = f'{value / 1_000_000:.1f}'.rstrip('0').rstrip('.') + 'M'
    elif value >= 10_000:
        text = f'{value / 1_000:.0f}k'
    else:
        text = f'{value:,.0f}'
    return f'{code} {text}'


def format_amount_range(minimum: float | None, maximum: float | None, currency: str = 'KES') -> str:
    if minimum and maximum and minimum != maximum:
        return f'{format_money(minimum, currency)} to {format_money(maximum, currency).split(" ", 1)[1]}'
    if maximum:
        return f'Up to {format_money(maximum, currency)}'
    if minimum:
        return f'From {format_money(minimum, currency)}'
    return ''


def funder_display_name(user: User | None, fallback: str = '') -> str:
    if user is not None:
        profile = getattr(user, 'funder_profile', None)
        name = str(getattr(profile, 'organization_name', '') or '').strip()
        if name:
            return name
        display = str(user.display_name or '').strip()
        if display:
            return display
    return str(fallback or '').strip() or 'Funder'


def _parse_amount(raw) -> float | None:
    text = re.sub(r'[,\s]', '', str(raw or ''))
    if not text:
        return None
    try:
        value = float(text)
    except ValueError as exc:
        raise GrantInputError('Amounts must be numbers.') from exc
    if value < 0:
        raise GrantInputError('Amounts cannot be negative.')
    return value


def _parse_deadline(raw) -> date | None:
    text = str(raw or '').strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, '%Y-%m-%d').date()
    except ValueError as exc:
        raise GrantInputError('Enter the deadline as a date.') from exc


def _split_regions(raw) -> list[str]:
    items = raw if isinstance(raw, list) else re.split(r'[,;\n]', str(raw or ''))
    regions = []
    for item in items:
        text = str(item or '').strip()
        if text and text.lower() not in {region.lower() for region in regions}:
            regions.append(text[:80])
    return regions[:12]


def _clean_form_filename(raw) -> str:
    name = os.path.basename(str(raw or '')).replace('\x00', '').strip()
    return name[:180]


def save_grant_opportunity(funder_user: User, form: dict, grant: GrantOpportunity | None = None) -> GrantOpportunity:
    title = str(form.get('title') or '').strip()
    summary = str(form.get('summary') or '').strip()
    if len(title) < 4:
        raise GrantInputError('Give the grant a title.')
    if len(summary) < 20:
        raise GrantInputError('Describe what the grant funds in a sentence or two.')
    allowed = set(interest_choice_values())
    interests = [value for value in (form.get('interest_areas') or []) if value in allowed]
    amount_min = _parse_amount(form.get('amount_min'))
    amount_max = _parse_amount(form.get('amount_max'))
    if amount_min and amount_max and amount_min > amount_max:
        raise GrantInputError('The smallest award cannot be larger than the largest award.')
    url = str(form.get('application_url') or '').strip()
    if url and not re.match(r'^https?://', url, re.I):
        url = 'https://' + url

    grant = grant or GrantOpportunity(funder_user_id=funder_user.id, source='funder')
    grant.funder_name = funder_display_name(funder_user)
    grant.title = title[:255]
    grant.summary = summary[:4000]
    grant.eligibility = str(form.get('eligibility') or '').strip()[:2000]
    grant.interest_areas_json = json.dumps(interests)
    grant.regions_json = json.dumps(_split_regions(form.get('regions')))
    try:
        mode, questions = questions_from_post(form)
    except GrantFormReadError as exc:
        raise GrantInputError(str(exc)) from exc
    grant.application_mode = mode
    grant.questions_json = json.dumps(questions)
    if mode == 'uploaded':
        grant.form_filename = _clean_form_filename(form.get('form_filename'))
        stored = owned_form_storage(funder_user.id, form.get('form_storage_json'))
        if stored:
            grant.form_storage_json = json.dumps(stored)
    else:
        grant.form_filename = ''
        grant.form_storage_json = '{}'
    grant.amount_min = amount_min
    grant.amount_max = amount_max
    grant.currency = (str(form.get('currency') or 'KES').strip().upper() or 'KES')[:12]
    grant.deadline = _parse_deadline(form.get('deadline'))
    grant.application_url = url[:500]
    grant.updated_at = datetime.utcnow()
    db.session.add(grant)
    db.session.commit()
    return grant


def record_grant_award(funder_user: User, form: dict) -> GrantAward:
    cbo_id = form.get('cbo_id')
    cbo = db.session.get(CBO, int(cbo_id)) if str(cbo_id or '').isdigit() else None
    if cbo is None:
        raise GrantInputError('Choose the organisation you funded.')
    year_text = str(form.get('award_year') or '').strip()
    year = int(year_text) if year_text.isdigit() else None
    if year is not None and not 1990 <= year <= date.today().year + 1:
        raise GrantInputError('Enter the year the grant was made.')
    grant_id = form.get('grant_opportunity_id')
    grant = None
    if str(grant_id or '').isdigit():
        grant = GrantOpportunity.query.filter_by(id=int(grant_id), funder_user_id=funder_user.id).first()
    award = GrantAward(
        funder_user_id=funder_user.id,
        funder_name=funder_display_name(funder_user),
        cbo_id=cbo.id,
        grant_opportunity_id=grant.id if grant else None,
        amount=_parse_amount(form.get('amount')),
        currency=(str(form.get('currency') or 'KES').strip().upper() or 'KES')[:12],
        award_year=year,
        purpose=str(form.get('purpose') or (grant.title if grant else '')).strip()[:255],
        source='funder',
    )
    db.session.add(award)
    db.session.commit()
    return award


def grant_is_open(grant: GrantOpportunity, today: date | None = None) -> bool:
    today = today or date.today()
    if grant.status != GrantOpportunity.STATUS_OPEN:
        return False
    return grant.deadline is None or grant.deadline >= today


def serialize_grant(grant: GrantOpportunity, today: date | None = None) -> dict:
    today = today or date.today()
    interests = [item for item in _as_list(grant.interest_areas_json) if isinstance(item, str)]
    regions = [str(item) for item in _as_list(grant.regions_json) if str(item).strip()]
    funder_name = funder_display_name(grant.funder, grant.funder_name)
    days_left = (grant.deadline - today).days if grant.deadline else None
    if grant.deadline is None:
        deadline_label = 'Rolling deadline'
    elif days_left is not None and days_left < 0:
        deadline_label = f'Closed {grant.deadline.strftime("%b %-d, %Y")}'
    elif days_left == 0:
        deadline_label = 'Closes today'
    elif days_left is not None and days_left <= CLOSING_SOON_DAYS:
        deadline_label = f'Closes in {days_left} day{"s" if days_left != 1 else ""}'
    else:
        deadline_label = f'Closes {grant.deadline.strftime("%b %-d, %Y")}'
    return {
        'id': grant.id,
        'title': grant.title,
        'summary': grant.summary or '',
        'eligibility': grant.eligibility or '',
        'funder_name': funder_name,
        'funder_key': funder_key(grant.funder_user_id, funder_name),
        'funder_user_id': grant.funder_user_id,
        'funder_initials': initials_for(funder_name),
        'interest_areas': interests,
        'interest_labels': [interest_label(item) for item in interests],
        'regions': regions,
        'region_label': ', '.join(regions) if regions else 'Open across Kenya',
        'amount_label': format_amount_range(grant.amount_min, grant.amount_max, grant.currency),
        'currency': grant.currency or 'KES',
        'deadline': grant.deadline.isoformat() if grant.deadline else '',
        'deadline_label': deadline_label,
        'closing_soon': days_left is not None and 0 <= days_left <= CLOSING_SOON_DAYS,
        'is_open': grant_is_open(grant, today),
        'status': grant.status,
        'application_url': grant.application_url or '',
        'posted_label': grant.created_at.strftime('%b %-d, %Y') if grant.created_at else '',
        'question_labels': [question['label'] for question in application_questions(grant)],
        'from_file': (getattr(grant, 'application_mode', '') or '') == 'uploaded',
        'form_filename': getattr(grant, 'form_filename', '') or '',
    }


def _standard_question_dicts() -> list[dict]:
    return [
        {
            'key': key,
            'label': label,
            'hint': hint,
            'required': required,
            'type': 'long',
            'options': [],
            'min_length': MIN_ANSWER_LENGTH,
        }
        for key, label, hint, required in STANDARD_QUESTIONS
    ]


def _custom_question_dicts(grant: GrantOpportunity) -> list[dict]:
    stored = _as_list(getattr(grant, 'questions_json', '[]'))
    questions = []
    used = set()
    funder_name = funder_display_name(getattr(grant, 'funder', None), getattr(grant, 'funder_name', ''))
    for index, item in enumerate(stored, start=1):
        if isinstance(item, str):
            text = item.strip()
            if not text:
                continue
            key = f'funder_{index}'
            used.add(key)
            questions.append({
                'key': key,
                'label': text[:300],
                'hint': f'Asked by {funder_name}.',
                'required': True,
                'type': 'long',
                'options': [],
                'min_length': MIN_ANSWER_LENGTH,
            })
            continue
        field = normalize_question(item, used)
        if field:
            questions.append(field)
    return questions


def application_questions(grant: GrantOpportunity) -> list[dict]:
    custom = _custom_question_dicts(grant)
    if (getattr(grant, 'application_mode', None) or 'standard') == 'uploaded' and custom:
        return custom
    return _standard_question_dicts() + custom


def answer_is_complete(question: dict, answer: str) -> bool:
    if not question.get('required', True):
        return True
    return len(str(answer or '').strip()) >= int(question.get('min_length') or MIN_ANSWER_LENGTH)


def grant_profile_packet(cbo: CBO) -> dict:
    """Short, real facts from the organisation profile that a grant draft can use."""
    profile = _safe_profile(cbo)
    public = profile.get('public_sources') if isinstance(profile.get('public_sources'), dict) else {}
    summary = _plain_summary(getattr(cbo, 'flagship_summary', '') or profile.get('flagship_summary') or '')
    if not summary:
        summary = _clip_text(public.get('summary') or '', 500)
    story = _clip_text(getattr(cbo, 'success_story', '') or profile.get('success_story') or '', 500)
    impacts = []
    raw_impacts = profile.get('quantified_impact')
    if isinstance(raw_impacts, list):
        for item in raw_impacts[:5]:
            if isinstance(item, dict):
                text = ' '.join(str(item.get(key) or '') for key in ('value', 'label', 'metric', 'description')).strip()
                if text:
                    impacts.append(_clip_text(text, 140))
    try:
        stored_impact = json.loads(getattr(cbo, 'impact_json', '') or '{}')
    except (TypeError, ValueError):
        stored_impact = {}
    if isinstance(stored_impact, dict):
        for key, value in list(stored_impact.items())[:6]:
            if value and not isinstance(value, (dict, list)):
                impacts.append(_clip_text(f'{key}: {value}', 140))
    name = str(profile.get('name') or getattr(cbo, 'name', '') or '').strip()
    place = str(profile.get('location') or getattr(cbo, 'location', '') or getattr(cbo, 'county_region', '') or '').strip()
    focus = str(getattr(cbo, 'focus_areas', '') or '').strip()
    tagline = str(profile.get('tagline') or '').strip()
    founded = str(getattr(cbo, 'founded_year', '') or '').strip()
    leaders = [str(getattr(cbo, field, '') or '').strip() for field in ('chairperson', 'program_director', 'finance_lead')]
    leaders = [leader for leader in leaders if leader]
    sources = []

    def add(label: str, detail: str) -> None:
        text = _clip_text(detail, 180)
        if text:
            sources.append({'label': label, 'detail': text})

    def fact(field: str, value: str) -> dict | None:
        text = _clip_text(value, 160)
        if not text:
            return None
        return {'field': field, 'value': text}

    def facts(*pairs: tuple[str, str]) -> list[dict]:
        rows = []
        for field, value in pairs:
            row = fact(field, value)
            if row:
                rows.append(row)
        return rows

    impact_facts = []
    raw_impacts = profile.get('quantified_impact')
    if isinstance(raw_impacts, list):
        for item in raw_impacts[:5]:
            if not isinstance(item, dict):
                continue
            field = str(item.get('label') or item.get('metric') or 'Impact').strip() or 'Impact'
            value = ' '.join(str(item.get(key) or '') for key in ('value', 'description', 'metric')).strip()
            row = fact(field, value)
            if row:
                impact_facts.append(row)
    if isinstance(stored_impact, dict):
        for key, value in list(stored_impact.items())[:6]:
            if value and not isinstance(value, (dict, list)):
                row = fact(str(key).replace('_', ' ').strip().title() or 'Impact', str(value))
                if row:
                    impact_facts.append(row)
    impact_facts = impact_facts[:4]

    add('Organisation', ' · '.join(part for part in (name, place, _short_org_type(getattr(cbo, 'org_type', ''))) if part))
    add('Focus', focus)
    add('Programme', summary)
    add('Community story', story)
    add('Impact', '; '.join(impacts[:4]))
    add('Leadership', ', '.join(leaders))
    pulls = {
        'project': facts(
            ('Organisation name', name),
            ('Location', place),
            ('Focus areas', focus),
            ('Founded', founded),
        )[:4],
        'summary': facts(('Programme', summary), ('Community story', story), ('Focus areas', focus))[:3],
        'need': facts(('Focus areas', focus), ('Location', place), ('In their words', tagline))[:3],
        'reach': (impact_facts or facts(('Location', place), ('Focus areas', focus)))[:4],
        'budget': facts(('Finance lead', getattr(cbo, 'finance_lead', '')))[:2],
        'timeline': [],
        'measure': (impact_facts or facts(('Programme', summary)))[:3],
    }
    return {
        'name': name,
        'place': place,
        'focus': focus,
        'summary': summary,
        'story': story,
        'impacts': impacts[:6],
        'leaders': leaders,
        'sources': sources,
        'pulls': pulls,
    }


def suggested_grant_amount(grant: GrantOpportunity) -> float | None:
    low = float(grant.amount_min) if grant.amount_min else None
    high = float(grant.amount_max) if grant.amount_max else None
    if low and high:
        return round((low + high) / 2)
    return high or low


def _local_grant_draft(cbo: CBO, grant: GrantOpportunity, questions: list[dict], packet: dict) -> dict:
    started = prefill_answers(cbo)
    focus = packet.get('focus') or 'the work on our profile'
    place = packet.get('place') or 'our community'
    summary = packet.get('summary') or started.get('summary') or f'We will use this grant for {focus.rstrip(".").lower()} in {place}.'
    impacts = packet.get('impacts') or []
    answers = {
        'summary': summary,
        'need': started.get('need') or f'People in {place} need support with {focus.rstrip(".").lower()}.',
        'reach': started.get('reach') or ('; '.join(impacts) if impacts else f'The people we already work with in {place}.'),
        'budget': 'The grant will cover the main costs of this work, including materials, local transport, and the time of the people already leading it. We will keep a simple record of each cost.',
        'timeline': 'The work starts once the grant arrives and runs through the period this call allows. We will agree the dates with the funder before spending.',
        'measure': ('We will track ' + '; '.join(impacts[:2]) + ', and share that with the funder.') if impacts else 'We will count who took part and what changed, and share that with the funder.',
    }
    for question in questions:
        if answers.get(question['key']):
            continue
        if question.get('type', 'long') == 'long':
            answers[question['key']] = summary
        else:
            answers[question['key']] = ''
    title = packet.get('name') or getattr(cbo, 'name', '') or 'Our project'
    if packet.get('focus'):
        title = f'{packet["focus"].split(",")[0].strip()} in {place}' if place else packet['focus'].split(',')[0].strip()
    return {
        'project_title': _clip_text(title, 120),
        'amount_requested': suggested_grant_amount(grant),
        'answers': {question['key']: _clip_text(answers.get(question['key'], ''), 900) for question in questions},
    }


def _gemini_grant_draft(packet: dict, grant: GrantOpportunity, questions: list[dict]) -> dict | None:
    from flask import current_app
    from google import genai

    from .google_search_service import gemini_http_options, gemini_plain_response

    api_key = (current_app.config.get('GEMINI_API_KEY') or '').strip()
    if not api_key or not packet.get('sources'):
        return None
    question_lines = '\n'.join(f'- {item["key"]}: {item["label"]}' for item in questions)
    low = format_money(grant.amount_min, grant.currency) if grant.amount_min else 'no minimum'
    high = format_money(grant.amount_max, grant.currency) if grant.amount_max else 'no maximum'
    prompt = f"""Write a grant application draft for this organisation. Use only the facts below. Do not invent people reached, money already raised, partners, or dates that are not in the facts. If a number is missing, describe the work without making one up.

Organisation facts:
{json.dumps(packet, ensure_ascii=False)}

Grant:
- Title: {grant.title}
- Funder: {funder_display_name(grant.funder, grant.funder_name)}
- Summary: {_clip_text(grant.summary or '', 500)}
- Who can apply: {_clip_text(grant.eligibility or '', 300)}
- Award range: {low} to {high}
- Currency: {grant.currency or 'KES'}

Questions:
{question_lines}

Return JSON only:
{{
  "project_title": "short project name",
  "amount_requested": 0,
  "answers": {{"question key": "2 to 5 sentences in the organisation's voice"}}
}}

amount_requested is a number inside the award range. Write as "we". Do not say the text was generated."""
    client = genai.Client(api_key=api_key, http_options=gemini_http_options())
    response = gemini_plain_response(client, prompt)
    text = str(getattr(response, 'text', '') or '')
    start = text.find('{')
    end = text.rfind('}')
    if start < 0 or end <= start:
        return None
    try:
        parsed = json.loads(text[start:end + 1])
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, dict):
        return None
    answers = parsed.get('answers') if isinstance(parsed.get('answers'), dict) else {}
    amount = parsed.get('amount_requested')
    try:
        amount = float(amount) if amount not in (None, '') else None
    except (TypeError, ValueError):
        amount = None
    if amount and grant.amount_max and amount > float(grant.amount_max):
        amount = float(grant.amount_max)
    if amount and grant.amount_min and amount < float(grant.amount_min):
        amount = float(grant.amount_min)
    cleaned = {}
    for question in questions:
        value = _clip_text(answers.get(question['key']) or '', 1200)
        if len(value) >= 40:
            cleaned[question['key']] = value
    if not cleaned and not parsed.get('project_title'):
        return None
    return {
        'project_title': _clip_text(parsed.get('project_title') or '', 120),
        'amount_requested': amount,
        'answers': cleaned,
    }


def grant_draft_fallback(cbo: CBO, grant: GrantOpportunity) -> dict:
    """Profile facts and a local draft, without calling Gemini."""
    questions = application_questions(grant)
    packet = grant_profile_packet(cbo)
    local = _local_grant_draft(cbo, grant, questions, packet)
    local['sources'] = packet['sources']
    local['pulls'] = packet.get('pulls') or {}
    local['writer'] = 'profile'
    return local


def draft_grant_application(cbo: CBO, grant: GrantOpportunity) -> dict:
    """Draft each application answer from the profile. Gemini writes it when it is available."""
    questions = application_questions(grant)
    packet = grant_profile_packet(cbo)
    local = _local_grant_draft(cbo, grant, questions, packet)
    drafted = _gemini_grant_draft(packet, grant, questions)
    if drafted:
        answers = dict(local['answers'])
        answers.update(drafted.get('answers') or {})
        local = {
            'project_title': drafted.get('project_title') or local['project_title'],
            'amount_requested': drafted.get('amount_requested') or local['amount_requested'],
            'answers': answers,
            'writer': 'gemini',
        }
    else:
        local['writer'] = 'profile'
    local['sources'] = packet['sources']
    local['pulls'] = packet.get('pulls') or {}
    return local


def prefill_answers(cbo: CBO) -> dict:
    profile = _safe_profile(cbo)
    impacts = []
    for item in (profile.get('quantified_impact') or [])[:3]:
        if isinstance(item, dict):
            text = ' '.join(str(item.get(key) or '') for key in ('value', 'label', 'metric')).strip()
            if text:
                impacts.append(text)
    public = profile.get('public_sources') if isinstance(profile.get('public_sources'), dict) else {}
    summary = str(profile.get('flagship_summary') or cbo.flagship_summary or public.get('summary') or '').strip()
    need = str(profile.get('tagline') or '').strip()
    focus = str(cbo.focus_areas or '').strip().rstrip('.')
    if not need and focus:
        place = str(cbo.location or '').strip()
        need = f'We work on {focus.lower()}' + (f' in {place}' if place else '') + '.'
    return {
        'summary': summary[:4000],
        'need': need,
        'reach': '; '.join(impacts),
    }


def get_or_start_application(grant: GrantOpportunity, cbo: CBO, user: User) -> GrantApplication:
    application = GrantApplication.query.filter_by(grant_opportunity_id=grant.id, cbo_id=cbo.id).first()
    if application is not None:
        return application
    leader = str(cbo.chairperson or cbo.program_director or '').strip()
    return GrantApplication(
        grant_opportunity_id=grant.id,
        cbo_id=cbo.id,
        author_user_id=user.id,
        status=GrantApplication.STATUS_DRAFT,
        currency=grant.currency or 'KES',
        answers_json=json.dumps(prefill_answers(cbo)),
        contact_name=leader or str(user.display_name or '').strip(),
        contact_email=str(user.email or '').strip(),
    )


def application_answers(application: GrantApplication) -> dict:
    try:
        value = json.loads(application.answers_json or '{}')
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def application_is_editable(application: GrantApplication) -> bool:
    return application.status == GrantApplication.STATUS_DRAFT


def save_application(application: GrantApplication, grant: GrantOpportunity, form: dict, user: User, *, submit: bool) -> GrantApplication:
    if not application_is_editable(application):
        raise GrantInputError('This application has already been sent. Withdraw it first to make changes.')
    if submit and not grant_is_open(grant):
        raise GrantInputError('This grant is no longer taking applications.')
    questions = application_questions(grant)
    answers = {question['key']: str(form.get(f'answer_{question["key"]}') or '').strip()[:4000] for question in questions}
    application.answers_json = json.dumps(answers)
    application.project_title = str(form.get('project_title') or '').strip()[:255]
    application.amount_requested = _parse_amount(form.get('amount_requested'))
    application.currency = grant.currency or 'KES'
    application.contact_name = str(form.get('contact_name') or '').strip()[:255]
    application.contact_phone = str(form.get('contact_phone') or '').strip()[:64]
    application.contact_email = str(form.get('contact_email') or '').strip()[:255]
    application.author_user_id = user.id

    db.session.add(application)
    if submit:
        db.session.commit()
        missing = [
            question['label'] for question in questions
            if not answer_is_complete(question, answers.get(question['key'], ''))
        ]
        if len(application.project_title) < 4:
            missing.insert(0, 'Project name')
        if not application.amount_requested:
            missing.insert(1 if missing else 0, 'Amount requested')
        if not (application.contact_phone or application.contact_email):
            missing.append('A phone number or email for the funder to reach you')
        if missing:
            raise GrantInputError('Before sending, please complete: ' + '; '.join(missing) + '.')
        if grant.amount_max and application.amount_requested > grant.amount_max:
            raise GrantInputError(f'This grant gives at most {format_money(grant.amount_max, grant.currency)}. Lower the amount you are asking for.')
        if grant.amount_min and application.amount_requested < grant.amount_min:
            raise GrantInputError(f'This grant gives at least {format_money(grant.amount_min, grant.currency)}.')
        application.status = GrantApplication.STATUS_SUBMITTED
        application.submitted_at = datetime.utcnow()
    db.session.commit()
    return application


def withdraw_application(application: GrantApplication) -> None:
    if application.status != GrantApplication.STATUS_SUBMITTED:
        raise GrantInputError('Only an application the funder has not started reviewing can be withdrawn.')
    application.status = GrantApplication.STATUS_DRAFT
    application.submitted_at = None
    db.session.commit()


def decide_application(application: GrantApplication, decision: str, note: str = '') -> GrantAward | None:
    allowed = {GrantApplication.STATUS_REVIEWING, GrantApplication.STATUS_AWARDED, GrantApplication.STATUS_DECLINED}
    if decision not in allowed:
        raise GrantInputError('Choose a decision.')
    if application.status == GrantApplication.STATUS_DRAFT:
        raise GrantInputError('This application has not been submitted.')
    application.status = decision
    application.funder_note = str(note or '').strip()[:2000]
    application.decided_at = datetime.utcnow() if decision != GrantApplication.STATUS_REVIEWING else None
    award = None
    if decision == GrantApplication.STATUS_AWARDED:
        grant = application.grant_opportunity
        award = GrantAward.query.filter_by(
            grant_opportunity_id=grant.id, cbo_id=application.cbo_id, source='application',
        ).first()
        if award is None:
            award = GrantAward(
                funder_user_id=grant.funder_user_id,
                funder_name=funder_display_name(grant.funder, grant.funder_name),
                cbo_id=application.cbo_id,
                grant_opportunity_id=grant.id,
                amount=application.amount_requested,
                currency=application.currency or grant.currency or 'KES',
                award_year=date.today().year,
                purpose=application.project_title or grant.title,
                source='application',
            )
            db.session.add(award)
    db.session.commit()
    return award


def serialize_application(application: GrantApplication) -> dict:
    grant = application.grant_opportunity
    answers = application_answers(application)
    try:
        attachment = json.loads(application.attachment_storage_json or '{}')
    except (TypeError, ValueError):
        attachment = {}
    return {
        'id': application.id,
        'status': application.status,
        'status_label': APPLICATION_STATUS_LABELS.get(application.status, application.status.title()),
        'editable': application_is_editable(application),
        'project_title': application.project_title or '',
        'amount_requested': application.amount_requested,
        'amount_label': format_money(application.amount_requested, application.currency) if application.amount_requested else '',
        'answers': answers,
        'qa': [
            {'label': question['label'], 'answer': answers.get(question['key'], '')}
            for question in application_questions(grant)
        ],
        'contact_name': application.contact_name or '',
        'contact_phone': application.contact_phone or '',
        'contact_email': application.contact_email or '',
        'has_attachment': bool(attachment.get('stored_path') or attachment.get('storage_object_path')),
        'attachment_filename': application.attachment_filename or '',
        'funder_note': application.funder_note or '',
        'cbo_name': application.cbo.name if application.cbo else '',
        'cbo_slug': application.cbo.slug if application.cbo else '',
        'submitted_label': application.submitted_at.strftime('%b %-d, %Y') if application.submitted_at else '',
        'updated_label': application.updated_at.strftime('%b %-d, %Y') if application.updated_at else '',
    }


def list_cbo_applications(cbo: CBO) -> list[dict]:
    applications = (
        GrantApplication.query.filter_by(cbo_id=cbo.id)
        .order_by(
            GrantApplication.submitted_at.is_(None),
            GrantApplication.submitted_at.desc(),
            GrantApplication.updated_at.desc(),
        )
        .all()
    )
    rows = []
    for application in applications:
        grant = application.grant_opportunity
        if grant is None:
            continue
        item = serialize_application(application)
        packed = serialize_grant(grant)
        item.update(
            grant_id=grant.id,
            grant_title=grant.title,
            funder_name=packed['funder_name'],
            funder_initials=packed['funder_initials'],
            deadline_label=packed['deadline_label'],
            closing_soon=packed['closing_soon'],
            grant_open=packed['is_open'],
            answered_count=sum(1 for row in item['qa'] if str(row['answer'] or '').strip()),
            question_count=len(item['qa']),
        )
        rows.append(item)
    return rows


def application_statuses_for(cbo: CBO) -> dict[int, dict]:
    return {
        application.grant_opportunity_id: {
            'status': application.status,
            'status_label': APPLICATION_STATUS_LABELS.get(application.status, application.status),
        }
        for application in GrantApplication.query.filter_by(cbo_id=cbo.id).all()
    }


def funder_key(user_id: int | None, name: str) -> str:
    if user_id:
        return f'u{user_id}'
    return 'n:' + (normalize_funder_name(name) or 'unknown')


def _cbo_place_blob(cbo: CBO, profile: dict) -> str:
    return ' '.join(
        str(part or '') for part in (
            profile.get('location'),
            profile.get('county_region'),
            cbo.location,
            cbo.county_region,
            cbo.formatted_address,
        )
    ).lower()


def region_matches(regions: list[str], place_blob: str) -> bool:
    for region in regions:
        term = re.sub(r'\b(county|kenya)\b', '', region.lower()).strip(' ,')
        if term and re.search(r'\b' + re.escape(term) + r'\b', place_blob):
            return True
    return False


def score_grant_for_cbo(
    grant: dict,
    cbo_tags: list[str],
    place_blob: str,
    *,
    funded_tags: dict[str, list[str]] | None = None,
    already_funded_by: set[str] | None = None,
) -> dict:
    """Fit between one serialized grant and a CBO. Regions are a hard filter; interests rank."""
    regions = grant.get('regions') or []
    in_region = region_matches(regions, place_blob) if regions else True
    if not in_region:
        return {'eligible': False, 'score': 0, 'overlap': [], 'reasons': []}

    interests = grant.get('interest_areas') or []
    overlap = [item for item in interests if item in cbo_tags]
    key = grant.get('funder_key') or ''
    peer_tag_hits = [tag for tag in (funded_tags or {}).get(key, []) if tag in cbo_tags]
    funded_before = key in (already_funded_by or set())

    score = 0
    reasons = []
    if overlap:
        score += 45 + 15 * (len(overlap) - 1)
        reasons.append('Matches your work in ' + ' and '.join(interest_label(item) for item in overlap[:3]))
    elif not interests:
        score += 15
        reasons.append('Open to any kind of community work')
    if regions:
        score += 20
        reasons.append('Open to organisations in ' + ', '.join(regions[:3]))
    if funded_before:
        score += 15
        reasons.append('This funder has supported your organisation before')
    elif peer_tag_hits:
        score += 10
        reasons.append('This funder backs organisations doing similar work')
    if grant.get('closing_soon'):
        score += 2
    return {
        'eligible': True,
        'score': score,
        'overlap': overlap,
        'is_match': bool(overlap) or not interests,
        'reasons': reasons,
    }


def fit_label(score: int) -> str:
    if score >= 70:
        return 'Strong fit'
    if score >= 45:
        return 'Good fit'
    return 'Possible fit'


def build_cbo_grant_feed(cbo: CBO, today: date | None = None) -> dict:
    today = today or date.today()
    profile = _safe_profile(cbo)
    cbo_tags = infer_cbo_interest_tags(cbo, profile)
    place_blob = _cbo_place_blob(cbo, profile)
    links = collect_funding_links()
    funded_tags = _tags_funded_by(links)
    already = {link['funder_key'] for link in links if link['cbo_id'] == cbo.id}
    statuses = application_statuses_for(cbo)

    matched, other = [], []
    open_grants = [grant for grant in GrantOpportunity.query.order_by(GrantOpportunity.deadline.asc()).all() if grant_is_open(grant, today)]
    for grant in open_grants:
        item = serialize_grant(grant, today)
        fit = score_grant_for_cbo(item, cbo_tags, place_blob, funded_tags=funded_tags, already_funded_by=already)
        if not fit['eligible']:
            continue
        item.update(
            fit_score=fit['score'],
            fit_label=fit_label(fit['score']),
            fit_reasons=fit['reasons'],
            application=statuses.get(grant.id),
        )
        (matched if fit['is_match'] else other).append(item)
    matched.sort(key=lambda item: (-item['fit_score'], item['deadline'] or '9999'))
    other.sort(key=lambda item: item['deadline'] or '9999')
    return {
        'matched': matched,
        'other': other,
        'cbo_tags': cbo_tags,
        'cbo_tag_labels': [interest_label(tag) for tag in cbo_tags if tag in set(interest_choice_values())],
        'open_count': len(open_grants),
    }


_WELCOME_STOPWORDS = {
    'and', 'the', 'for', 'with', 'from', 'that', 'this', 'your', 'into', 'over',
    'area', 'areas', 'operation', 'operations', 'community', 'based',
}


def rank_welcome_grants(
    grants: list[dict],
    cbo_tags: list[str],
    place_blob: str,
    focus_text: str = '',
    limit: int = 3,
) -> list[dict]:
    """Pick the open calls closest to a new CBO's location and areas of operation.

    A region limit is a strong signal here, not a reason to hide the call. A
    brand-new organisation should still see three grants, with the closest ones first.
    """
    focus_terms = [
        term for term in re.split(r'[^a-z0-9]+', str(focus_text or '').lower())
        if len(term) >= 4 and term not in _WELCOME_STOPWORDS
    ]
    ranked = []
    for grant in grants:
        regions = grant.get('regions') or []
        in_region = region_matches(regions, place_blob) if regions else False
        interests = grant.get('interest_areas') or []
        overlap = [item for item in interests if item in cbo_tags]
        blob = ' '.join([
            str(grant.get('title') or ''),
            str(grant.get('summary') or ''),
            str(grant.get('eligibility') or ''),
            ' '.join(grant.get('interest_labels') or []),
        ]).lower()
        word_hits = [term for term in focus_terms if re.search(r'\b' + re.escape(term), blob)]

        score = 0
        reasons = []
        if in_region:
            score += 60
            reasons.append('Open to organisations in ' + ', '.join(regions[:3]))
        elif not regions:
            score += 18
            reasons.append('Open to organisations anywhere in Kenya')
        if overlap:
            score += 40 + 12 * (len(overlap) - 1)
            reasons.append('Matches your work in ' + ' and '.join(interest_label(item) for item in overlap[:3]))
        elif not interests:
            score += 10
            reasons.append('Open to any kind of community work')
        if word_hits:
            score += min(24, 6 * len(word_hits))
            if not overlap:
                reasons.append('Mentions ' + ' and '.join(word_hits[:3]))
        item = dict(grant)
        item['fit_score'] = score
        item['fit_reasons'] = reasons
        item['welcome_match'] = bool(in_region or overlap or word_hits)
        ranked.append(item)
    ranked.sort(key=lambda item: (-item['fit_score'], item.get('deadline') or '9999', item.get('title') or ''))
    return ranked[:limit]


def welcome_grants_for_cbo(cbo: CBO, limit: int = 3, today: date | None = None) -> list[dict]:
    today = today or date.today()
    profile = _safe_profile(cbo)
    tags = infer_cbo_interest_tags(cbo, profile)
    place = _cbo_place_blob(cbo, profile)
    focus = str(profile.get('focus_areas') or cbo.focus_areas or '')
    open_grants = [
        serialize_grant(grant, today)
        for grant in GrantOpportunity.query.order_by(GrantOpportunity.deadline.asc()).all()
        if grant_is_open(grant, today)
    ]
    return rank_welcome_grants(open_grants, tags, place, focus, limit=limit)


def grant_application_document(cbo: CBO, grant: GrantOpportunity, application: GrantApplication) -> str:
    """The finished application as prose, so the narrative parser can read it."""
    answers = application_answers(application)
    lines = [
        f'Grant application for {grant.title}',
        f'Funder: {funder_display_name(grant.funder, grant.funder_name)}',
        f'Organisation: {cbo.name}',
        f'Location: {cbo.location or ""}',
        f'Areas of operation: {cbo.focus_areas or ""}',
        f'Project: {application.project_title or ""}',
        f'Amount requested: {format_money(application.amount_requested, application.currency) if application.amount_requested else ""}',
        f'Contact: {application.contact_name or ""}',
    ]
    for question in application_questions(grant):
        answer = str(answers.get(question['key']) or '').strip()
        if answer:
            lines.append(f'{question["label"]}\n{answer}')
    return '\n\n'.join(line for line in lines if str(line).strip())


def search_grants(cbo: CBO, query: str, today: date | None = None) -> list[dict]:
    terms = [term for term in re.split(r'\W+', query.lower()) if len(term) > 2]
    if not terms:
        return []
    feed = build_cbo_grant_feed(cbo, today)
    results = []
    for item in feed['matched'] + feed['other']:
        blob = ' '.join([
            item['title'], item['summary'], item['eligibility'], item['funder_name'],
            item['region_label'], ' '.join(item['interest_labels']),
        ]).lower()
        hits = sum(1 for term in terms if term in blob)
        if hits:
            results.append((hits, item))
    results.sort(key=lambda pair: (-pair[0], -pair[1].get('fit_score', 0)))
    return [item for _hits, item in results]


def _platform_funder_names() -> dict[str, int]:
    names = {}
    for profile in FunderProfile.query.all():
        key = normalize_funder_name(profile.organization_name)
        if key and key not in names:
            names[key] = profile.user_id
    return names


def collect_funding_links() -> list[dict]:
    """One row per funder-to-CBO gift, from recorded awards and funding documents a CBO uploaded."""
    platform_names = _platform_funder_names()
    rows = []
    for award in GrantAward.query.all():
        name = funder_display_name(award.funder, award.funder_name)
        rows.append({
            'funder_key': funder_key(award.funder_user_id, name),
            'funder_name': name,
            'funder_user_id': award.funder_user_id,
            'cbo_id': award.cbo_id,
            'amount': award.amount,
            'currency': award.currency or 'KES',
            'year': award.award_year,
            'purpose': str(award.purpose or '').strip(),
            'source': award.source,
        })
    for document in FundingAuditDocument.query.filter(FundingAuditDocument.verification_status != 'flagged').all():
        name = str(document.declared_funder_name or document.extracted_funder_name or '').strip()
        if not name:
            continue
        user_id = platform_names.get(normalize_funder_name(name))
        year = None
        match = re.match(r'(\d{4})', str(document.document_date or document.declared_period_start or ''))
        if match:
            year = int(match.group(1))
        rows.append({
            'funder_key': funder_key(user_id, name),
            'funder_name': name,
            'funder_user_id': user_id,
            'cbo_id': document.cbo_id,
            'amount': document.declared_funding_amount or None,
            'currency': document.currency or 'KES',
            'year': year,
            'source': 'document',
        })
    return rows


def _tags_funded_by(links: list[dict]) -> dict[str, list[str]]:
    cbo_ids = {link['cbo_id'] for link in links}
    tags_by_cbo = {}
    for cbo in CBO.query.filter(CBO.id.in_(cbo_ids)).all() if cbo_ids else []:
        tags_by_cbo[cbo.id] = infer_cbo_interest_tags(cbo, _safe_profile(cbo))
    funded = defaultdict(list)
    for link in links:
        for tag in tags_by_cbo.get(link['cbo_id'], []):
            if tag not in funded[link['funder_key']]:
                funded[link['funder_key']].append(tag)
    return dict(funded)


def _totals_label(totals: dict[str, float]) -> str:
    return ' · '.join(format_money(amount, code) for code, amount in sorted(totals.items(), key=lambda pair: -pair[1]) if amount)


def _sizing_total(totals: dict[str, float]) -> float:
    """One number for drawing node size. Prefer shillings when that is what was recorded."""
    if not totals:
        return 0.0
    if totals.get('KES'):
        return float(totals['KES'])
    return float(max(totals.values()))


def _clip_text(value, limit: int = 180) -> str:
    text = re.sub(r'\s+', ' ', str(value or '')).strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + '…'


def _plain_summary(value) -> str:
    """A short programme line. Some profiles store that as JSON with a title and summary."""
    text = str(value or '').strip()
    if text.startswith('{'):
        try:
            parsed = json.loads(text)
        except (TypeError, ValueError):
            parsed = None
        if isinstance(parsed, dict):
            title = str(parsed.get('title') or '').strip()
            summary = str(parsed.get('summary') or '').strip()
            text = '. '.join(part for part in (title, summary) if part)
    return _clip_text(text, 220)


def _short_org_type(value: str) -> str:
    text = str(value or '').strip()
    if not text or text.lower().startswith('community-based'):
        return 'CBO'
    if len(text) > 42:
        return text[:40].rstrip() + '…'
    return text


def _cbo_focus_labels(cbo: CBO, profile: dict) -> list[str]:
    labels = [interest_label(tag) for tag in infer_cbo_interest_tags(cbo, profile)[:4]]
    if labels:
        return labels
    return [part.strip() for part in str(cbo.focus_areas or '').split(',') if part.strip()][:3]


def build_funding_network(
    focus_cbo: CBO | None = None,
    profile_url_for=None,
    today: date | None = None,
    viewer_funder: str = '',
) -> dict:
    """Nodes and links for the funding web. Funders with open calls appear even before they fund anyone."""
    today = today or date.today()
    links = collect_funding_links()
    open_by_funder = defaultdict(int)
    open_funders = {}
    open_calls = defaultdict(list)
    for grant in GrantOpportunity.query.all():
        if not grant_is_open(grant, today):
            continue
        name = funder_display_name(grant.funder, grant.funder_name)
        key = funder_key(grant.funder_user_id, name)
        open_by_funder[key] += 1
        open_funders.setdefault(key, name)
        if len(open_calls[key]) < 4:
            packed = serialize_grant(grant, today)
            open_calls[key].append({
                'title': packed['title'],
                'amount_label': packed['amount_label'],
                'deadline_label': packed['deadline_label'],
                'interests': packed['interest_labels'][:3],
                'region': packed['region_label'],
            })

    pairs = {}
    funder_names = {}
    for link in links:
        pair_key = (link['funder_key'], link['cbo_id'])
        pair = pairs.setdefault(pair_key, {'totals': defaultdict(float), 'count': 0, 'years': set(), 'purpose': ''})
        if link['amount']:
            pair['totals'][link['currency']] += float(link['amount'])
        pair['count'] += 1
        if link['year']:
            pair['years'].add(link['year'])
        purpose = str(link.get('purpose') or '').strip()
        if purpose and not pair['purpose']:
            pair['purpose'] = purpose[:140]
        funder_names.setdefault(link['funder_key'], link['funder_name'])
    for key, name in open_funders.items():
        funder_names.setdefault(key, name)

    cbo_ids = {cbo_id for _key, cbo_id in pairs}
    if focus_cbo is not None:
        cbo_ids.add(focus_cbo.id)
    cbos = {
        cbo.id: cbo
        for cbo in (CBO.query.filter(CBO.id.in_(cbo_ids)).all() if cbo_ids else [])
        if cbo.slug not in INTERNAL_CBO_SLUGS
    }

    funder_totals = defaultdict(lambda: defaultdict(float))
    funder_cbos = defaultdict(set)
    cbo_totals = defaultdict(lambda: defaultdict(float))
    cbo_funders = defaultdict(set)
    link_rows = []
    max_amount = 0.0
    for (key, cbo_id), pair in pairs.items():
        if cbo_id not in cbos:
            continue
        for code, amount in pair['totals'].items():
            funder_totals[key][code] += amount
            cbo_totals[cbo_id][code] += amount
            max_amount = max(max_amount, amount)
        funder_cbos[key].add(cbo_id)
        cbo_funders[cbo_id].add(key)
        years = sorted(pair['years'])
        link_rows.append({
            'source': key,
            'target': f'c{cbo_id}',
            'amount': max(pair['totals'].values()) if pair['totals'] else 0,
            'amount_label': _totals_label(pair['totals']),
            'grants': pair['count'],
            'years': f'{years[0]}' if len(years) == 1 else (f'{years[0]} to {years[-1]}' if years else ''),
            'purpose': pair['purpose'],
        })
    for row in link_rows:
        row['weight'] = round(row['amount'] / max_amount, 3) if max_amount else 0.3

    profiles = {cbo_id: _safe_profile(cbo) for cbo_id, cbo in cbos.items()}
    focus_by_cbo = {cbo_id: _cbo_focus_labels(cbo, profiles[cbo_id]) for cbo_id, cbo in cbos.items()}
    grantees_of = defaultdict(list)
    backers_of = defaultdict(list)
    for row in link_rows:
        cbo_id = int(str(row['target'])[1:])
        cbo = cbos.get(cbo_id)
        if cbo is None:
            continue
        profile = profiles[cbo_id]
        gift = {
            'amount': row['amount'],
            'amount_label': row['amount_label'],
            'years': row['years'],
            'grants': row['grants'],
            'purpose': row.get('purpose') or '',
        }
        grantees_of[row['source']].append({
            'id': row['target'],
            'name': profile.get('name') or cbo.name,
            'place': profile.get('location') or cbo.location or cbo.county_region or '',
            'focus': focus_by_cbo.get(cbo_id, [])[:3],
            **gift,
        })
        backers_of[cbo_id].append({
            'id': row['source'],
            'name': funder_names.get(row['source'], 'Funder'),
            **gift,
        })
    for bucket in (grantees_of, backers_of):
        for items in bucket.values():
            items.sort(key=lambda item: -float(item.get('amount') or 0))

    my_funders = cbo_funders.get(focus_cbo.id, set()) if focus_cbo else set()
    peers = set()
    for key in my_funders:
        peers |= funder_cbos.get(key, set())
    if focus_cbo is not None:
        peers.discard(focus_cbo.id)

    nodes = []
    for key, name in funder_names.items():
        if not funder_cbos.get(key) and not open_by_funder.get(key):
            continue
        areas = []
        for grantee in grantees_of.get(key, []):
            for label in grantee.get('focus') or []:
                if label not in areas:
                    areas.append(label)
        nodes.append({
            'id': key,
            'type': 'funder',
            'name': name,
            'initials': initials_for(name),
            'total_label': _totals_label(funder_totals.get(key, {})),
            'total': _sizing_total(funder_totals.get(key, {})),
            'connections': len(funder_cbos.get(key, set())),
            'open_grants': open_by_funder.get(key, 0),
            'focus': areas[:4],
            'grantees': grantees_of.get(key, []),
            'calls': open_calls.get(key, []),
            'is_mine': key in my_funders,
            'is_viewer': bool(viewer_funder) and key == viewer_funder,
        })
    my_grantees = funder_cbos.get(viewer_funder, set()) if viewer_funder else set()
    for cbo_id, cbo in cbos.items():
        profile = profiles.get(cbo_id) or _safe_profile(cbo)
        name = profile.get('name') or cbo.name
        badge = str(cbo.data_quality_badge or '').lower()
        nodes.append({
            'id': f'c{cbo_id}',
            'type': 'cbo',
            'name': name,
            'initials': initials_for(name),
            'place': profile.get('location') or cbo.location or cbo.county_region or '',
            'profile_url': profile_url_for(cbo) if profile_url_for else '',
            'total_label': _totals_label(cbo_totals.get(cbo_id, {})),
            'total': _sizing_total(cbo_totals.get(cbo_id, {})),
            'connections': len(cbo_funders.get(cbo_id, set())),
            'focus': focus_by_cbo.get(cbo_id, []),
            'org_type': _short_org_type(cbo.org_type),
            'badge': badge if badge in {'bronze', 'silver', 'gold'} else '',
            'score': int(cbo.social_impact_score or 0),
            'summary': _plain_summary(cbo.flagship_summary or profile.get('flagship_summary') or ''),
            'funders': backers_of.get(cbo_id, []),
            'slug': cbo.slug,
            'lat': cbo.latitude,
            'lng': cbo.longitude,
            'is_self': bool(focus_cbo and cbo_id == focus_cbo.id),
            'is_peer': cbo_id in peers,
            'is_grantee': cbo_id in my_grantees,
        })

    kes_total = sum(totals.get('KES', 0.0) for totals in funder_totals.values())
    funder_count = sum(1 for node in nodes if node['type'] == 'funder')
    cbo_count = sum(1 for node in nodes if node['type'] == 'cbo' and node['connections'])
    return {
        'nodes': nodes,
        'links': link_rows,
        'stats': {
            'funders': funder_count,
            'cbos': cbo_count,
            'kes_total_label': format_money(kes_total, 'KES') if kes_total else '',
            'my_funders': len(my_funders),
            'peers': len(peers),
            'my_grantees': len(my_grantees),
        },
    }
