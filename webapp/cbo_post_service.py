"""Field posts a CBO publishes onto its profile and the funder marketplace feed.

A post is a caption, an optional photo, and operational facts. The facts come
from the form when the organisation fills them in, and from the caption when
it does not. Each fact is added to the profile section that already displays
that kind of number, and the post itself is the activity funders see.
"""
from __future__ import annotations

import json
import re
import uuid
from datetime import datetime

from flask import current_app, has_request_context
from sqlalchemy.orm import object_session

from .funder_alert_service import (
    _email_matching_funders,
    _insert_activity,
    _load_profile,
    _public_activity_card,
    attach_feed_engagement,
)
from .models import CBO, CBOActivity, db
from .narrative_profile_service import program_key

FOCUS_CHOICES = (
    'community',
    'healthcare',
    'education',
    'water',
    'livelihood',
    'agriculture',
    'tools',
    'environment',
)

_MONTHS = {
    'january': 1, 'february': 2, 'march': 3, 'april': 4, 'may': 5, 'june': 6,
    'july': 7, 'august': 8, 'september': 9, 'october': 10, 'november': 11, 'december': 12,
}

_PEOPLE_RE = re.compile(
    r'\b(\d[\d,]*)\s*\+?\s*(people|persons|farmers|students|patients|youth|widows|orphans|women|men|beneficiaries|participants|clients|residents)\b',
    re.I,
)
_HOUSEHOLD_RE = re.compile(r'\b(\d[\d,]*)\s*\+?\s*(households|families|homes)\b', re.I)
_MONEY_RE = re.compile(
    r'(?:(?:KES|KSH|KSh|Ksh)\s*([\d,]+(?:\.\d+)?)|([\d,]+(?:\.\d+)?)\s*(?:KES|KSH|Ksh|shillings))',
    re.I,
)
_PROGRAM_RE = re.compile(
    r'\b(?:for|during)\s+(?:the\s+|our\s+)?([a-z0-9]+(?:-[a-z0-9]+)?(?:\s+[a-z0-9]+(?:-[a-z0-9]+)?){0,4})\s+program\b',
    re.I,
)
_PROGRAM_BEFORE_RE = re.compile(
    r'\b([a-z0-9]+(?:-[a-z0-9]+)?(?:\s+[a-z0-9]+(?:-[a-z0-9]+)?){0,5})\s+program\b',
    re.I,
)
_PROGRAM_FILLER = {
    'a', 'an', 'the', 'our', 'its', 'their', 'this', 'my', 'of', 'for', 'during',
    'into', 'new', 'first', 'ever', 'first-ever', 'just', 'started',
}
_TOOLS_RE = re.compile(r'\b(\d[\d,]*)\s+(?:different\s+|assorted\s+)?tools\b', re.I)
_ISO_DATE_RE = re.compile(r'\b(20\d{2})-(\d{2})-(\d{2})\b')
_MONTH_DATE_RE = re.compile(
    r'\b(January|February|March|April|May|June|July|August|September|October|November|December)\s+(20\d{2})\b',
    re.I,
)
_SPENT_RE = re.compile(r'\b(spent|spend|spending|cost|costs|paid|bought|purchase|purchased)\b', re.I)
_RAISED_RE = re.compile(r'\b(raised|raise|grant|donation|donated|income|received)\b', re.I)


class PostInputError(ValueError):
    """The post form could not be read as a publishable update."""


def parse_post(caption: str, fields: dict | None = None) -> dict:
    """Read operational facts from the form, then fill gaps from the caption."""
    fields = fields if isinstance(fields, dict) else {}
    text = re.sub(r'\s+', ' ', str(caption or '')).strip()
    if len(text) < 3:
        raise PostInputError('Add a caption for this post.')
    if len(text) > 2000:
        raise PostInputError('Keep the caption under 2,000 characters.')

    people = _optional_count(fields.get('people_reached'), 'People reached')
    households = _optional_count(fields.get('households'), 'Households')
    amount = _optional_amount(fields.get('amount'))
    program_name = _clean_name(fields.get('program_name'))
    place = _clean_name(fields.get('place'), limit=120)
    focus = str(fields.get('focus') or '').strip().lower()
    if focus and focus not in FOCUS_CHOICES:
        raise PostInputError('Choose a focus area from the list.')
    activity_date = _optional_date(fields.get('activity_date'))

    if people is None:
        people_match = _PEOPLE_RE.search(text)
        if people_match:
            people = _bounded_count(people_match.group(1))
    tools = _optional_count(fields.get('tools'), 'Tools')
    if households is None:
        household_match = _HOUSEHOLD_RE.search(text)
        if household_match:
            households = _bounded_count(household_match.group(1))
    if tools is None:
        tools_match = _TOOLS_RE.search(text)
        if tools_match:
            tools = _bounded_count(tools_match.group(1))
    if amount is None:
        money_match = _MONEY_RE.search(text)
        if money_match:
            amount = _bounded_amount(money_match.group(1) or money_match.group(2))
    if not program_name:
        program_name = _program_from_caption(text)
    if activity_date is None:
        activity_date = _date_from_caption(text) or datetime.utcnow().date()

    amount_kind = str(fields.get('amount_kind') or '').strip().lower()
    if amount_kind not in {'spent', 'raised'}:
        if _SPENT_RE.search(text):
            amount_kind = 'spent'
        elif _RAISED_RE.search(text):
            amount_kind = 'raised'
        else:
            amount_kind = 'spent' if amount else ''

    return {
        'caption': text,
        'people_reached': people or 0,
        'households': households or 0,
        'tools': tools or 0,
        'amount': amount or 0.0,
        'amount_kind': amount_kind if amount else '',
        'program_name': program_name,
        'place': place,
        'focus': focus,
        'activity_date': activity_date.isoformat(),
        'month': activity_date.strftime('%Y-%m'),
    }


def apply_post_to_profile(profile: dict, cbo, facts: dict, photo: dict | None = None) -> list[str]:
    """Add this post's facts to the profile sections that display them.

    Bookkeeping totals stay as they are. Field counts are recorded beside
    them, under labels that say they came from posts.
    """
    profile = profile if isinstance(profile, dict) else {}
    facts = facts if isinstance(facts, dict) else {}
    sections: list[str] = []
    excerpt = str(facts.get('caption') or '')[:180]
    place = str(facts.get('place') or '').strip()
    raw_data = excerpt
    if place:
        raw_data = f'{excerpt} Place: {place}.' if excerpt else f'Place: {place}.'

    people = int(facts.get('people_reached') or 0)
    households = int(facts.get('households') or 0)
    tools = int(facts.get('tools') or 0)
    amount = float(facts.get('amount') or 0)
    amount_kind = str(facts.get('amount_kind') or '')
    if people:
        people_total = _running_total(profile, 'people_reached', people)
        _upsert_impact(
            profile,
            fact='people_reached',
            icon='people',
            unit='people',
            description='People reached through field posts',
            total=people_total,
            raw_data=raw_data,
        )
        _upsert_metric(
            profile,
            label='People reached in field posts',
            total=people,
            unit='people',
            category='reach',
            context=_metric_context(facts),
        )
        _upsert_operational_card(profile, 'Reached in field posts', f'{people_total:,.0f}', excerpt)
        if 'Social Impact' not in sections:
            sections.append('Social Impact')
        sections.append('Organisation detail')
        if _operational_cards(profile):
            sections.append('Operational metrics')

    if households:
        _upsert_impact(
            profile,
            fact='households',
            icon='people',
            unit='households',
            description='Households served through field posts',
            total=_running_total(profile, 'households', households),
            raw_data=raw_data,
        )
        _upsert_metric(
            profile,
            label='Households served in field posts',
            total=households,
            unit='households',
            category='reach',
            context=_metric_context(facts),
        )
        if 'Social Impact' not in sections:
            sections.append('Social Impact')
        if 'Organisation detail' not in sections:
            sections.append('Organisation detail')

    if tools:
        tools_total = _running_total(profile, 'tools', tools)
        _upsert_impact(
            profile,
            fact='tools',
            icon='tools',
            unit='tools',
            description='Tools provided through field posts',
            total=tools_total,
            raw_data=raw_data,
        )
        _upsert_metric(
            profile,
            label='Tools provided in field posts',
            total=tools,
            unit='tools',
            category='capacity',
            context=_metric_context(facts),
        )
        _upsert_operational_card(profile, 'Tools in field posts', f'{tools_total:,.0f}', excerpt)
        if 'Social Impact' not in sections:
            sections.append('Social Impact')
        if 'Organisation detail' not in sections:
            sections.append('Organisation detail')
        if _operational_cards(profile) and 'Operational metrics' not in sections:
            sections.append('Operational metrics')

    if amount > 0 and amount_kind in {'spent', 'raised'}:
        fact = 'field_spent' if amount_kind == 'spent' else 'field_raised'
        total = _running_total(profile, fact, amount)
        verb = 'spent' if amount_kind == 'spent' else 'raised'
        _upsert_impact(
            profile,
            fact=fact,
            icon='money',
            unit=verb,
            description=f'Funds {verb} through field posts',
            total=total,
            raw_data=raw_data,
            money=True,
        )
        _upsert_metric(
            profile,
            label=f'Funds {verb} in field posts',
            total=amount,
            unit='KSh',
            category='finance',
            context=_metric_context(facts),
            money=True,
        )
        _record_financial_note(profile, amount_kind, total, excerpt)
        if 'Social Impact' not in sections:
            sections.append('Social Impact')
        if 'Organisation detail' not in sections:
            sections.append('Organisation detail')
        if profile.get('financial_data') or profile.get('financial_overview_cards'):
            sections.append('Financial overview')

    if _merge_growth(profile, cbo, facts):
        sections.append('Growth')
    if _apply_focus(profile, cbo, str(facts.get('focus') or '')):
        sections.append('Focus areas')
    if _attach_program(profile, facts, photo):
        sections.append('Programs')

    ordered = []
    for label in (
        'Social Impact',
        'Operational metrics',
        'Financial overview',
        'Organisation detail',
        'Programs',
        'Growth',
        'Focus areas',
    ):
        if label in sections and label not in ordered:
            ordered.append(label)
    return ordered


def publish_cbo_post(cbo: CBO, *, caption: str, fields: dict | None = None, photo: dict | None = None, author_user_id: int | None = None) -> dict:
    """Save the post, file its facts onto the profile, and notify matching funders."""
    facts = parse_post(caption, fields)
    profile = _load_profile(cbo.ai_profile_json)
    sections = apply_post_to_profile(profile, cbo, facts, photo)
    program = str(facts.get('program_name') or '').strip()
    title = f'{program} update from {cbo.name}' if program else f'Field update from {cbo.name}'
    session = object_session(cbo) or db.session
    session.info['funder_alert_skip_profile'] = True
    activity = None
    try:
        cbo.ai_profile_json = json.dumps(profile, default=str)
        session.add(cbo)
        activity = _insert_activity(cbo.id, {
            'kind': 'post',
            'title': title[:255],
            'body': facts['caption'],
            'source_key': f'post:{uuid.uuid4().hex}',
        }, alert_policy='send')
        if activity is None:
            raise PostInputError('This post could not be saved.')
        activity.author_user_id = author_user_id
        activity.media_json = json.dumps([photo], default=str) if photo else '[]'
        activity.operational_json = json.dumps({'facts': facts, 'sections': sections}, default=str)
        session.commit()
    except Exception:
        session.info.pop('funder_alert_skip_profile', None)
        session.rollback()
        raise
    else:
        session.info.pop('funder_alert_skip_profile', None)

    try:
        _email_matching_funders(activity)
        session.commit()
    except Exception:
        session.rollback()
        if has_request_context():
            current_app.logger.exception('Field post was saved but funder alerts could not be sent')
    return {'activity': activity, 'facts': facts, 'sections': sections}


def posts_for_profile(cbo: CBO, viewer=None) -> list[dict]:
    """Posts this organisation published, newest first, for the profile section."""
    rows = (
        CBOActivity.query
        .filter(CBOActivity.cbo_id == cbo.id, CBOActivity.kind == 'post')
        .order_by(CBOActivity.created_at.desc(), CBOActivity.id.desc())
        .limit(20)
        .all()
    )
    profile = _load_profile(getattr(cbo, 'ai_profile_json', '') or '')
    cards = []
    for row in rows:
        card = _public_activity_card(row, cbo, profile)
        card['body'] = re.sub(r'\s+', ' ', str(row.body or '')).strip()[:2000]
        cards.append(card)
    attach_feed_engagement(cards, viewer)
    return cards


def _optional_count(value, label: str) -> int | None:
    text = str(value or '').strip().replace(',', '')
    if not text:
        return None
    if not re.fullmatch(r'\d+', text):
        raise PostInputError(f'{label} needs to be a whole number.')
    number = int(text)
    if number > 1_000_000:
        raise PostInputError(f'{label} looks too large to file on the profile.')
    return number


def _optional_amount(value) -> float | None:
    text = str(value or '').strip().replace(',', '').replace('KSh', '').replace('KES', '').strip()
    if not text:
        return None
    if not re.fullmatch(r'\d+(?:\.\d{1,2})?', text):
        raise PostInputError('Amount needs to be a number, in KSh.')
    amount = float(text)
    if amount > 1_000_000_000_000:
        raise PostInputError('Amount looks too large to file on the profile.')
    return amount


def _optional_date(value):
    text = str(value or '').strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, '%Y-%m-%d').date()
    except ValueError as exc:
        raise PostInputError('Activity date needs to be a real date.') from exc


def _bounded_count(raw) -> int:
    try:
        number = int(str(raw or '').replace(',', ''))
    except ValueError:
        return 0
    if number <= 0 or number > 1_000_000:
        return 0
    return number


def _bounded_amount(raw) -> float:
    try:
        amount = float(str(raw or '').replace(',', ''))
    except ValueError:
        return 0.0
    if amount <= 0 or amount > 1_000_000_000_000:
        return 0.0
    return amount


def _program_from_caption(text: str) -> str:
    named = _PROGRAM_RE.search(text)
    if named:
        cleaned = _clean_name(named.group(1))
        if cleaned:
            return _present_program_name(cleaned)
    for match in _PROGRAM_BEFORE_RE.finditer(text):
        words = match.group(1).split()
        while words and words[0].lower() in _PROGRAM_FILLER:
            words.pop(0)
        while words and words[-1].lower() in _PROGRAM_FILLER:
            words.pop()
        cleaned = _clean_name(' '.join(words))
        if cleaned and cleaned.lower() not in _PROGRAM_FILLER:
            return _present_program_name(cleaned)
    return ''


def _present_program_name(name: str) -> str:
    parts = []
    for part in name.split():
        parts.append(part[:1].upper() + part[1:] if part else part)
    return ' '.join(parts)


def _clean_name(value, limit: int = 80) -> str:
    text = re.sub(r'\s+', ' ', str(value or '')).strip(' .,-')
    text = re.sub(r'^(the|our)\s+', '', text, flags=re.I)
    return text[:limit].strip()


def _date_from_caption(text: str):
    iso = _ISO_DATE_RE.search(text)
    if iso:
        try:
            return datetime(int(iso.group(1)), int(iso.group(2)), int(iso.group(3))).date()
        except ValueError:
            return None
    named = _MONTH_DATE_RE.search(text)
    if not named:
        return None
    month = _MONTHS.get(named.group(1).lower())
    if not month:
        return None
    return datetime(int(named.group(2)), month, 1).date()


def _kes(amount: float) -> str:
    if abs(amount - round(amount)) < 0.01:
        return f'KSh {amount:,.0f}'
    return f'KSh {amount:,.2f}'


def _metric_context(facts: dict) -> str:
    when = str(facts.get('activity_date') or '')
    caption = str(facts.get('caption') or '')[:180]
    prefix = f'From a field post on {when}.' if when else 'From a field post.'
    return f'{prefix} {caption}'.strip()


def _impact_items(profile: dict) -> list:
    items = profile.get('quantified_impact')
    if not isinstance(items, list):
        items = []
        profile['quantified_impact'] = items
    return items


def _running_total(profile: dict, fact: str, delta: float) -> float:
    """Return the new cumulative total for a fact, storing the running sum on the profile."""
    totals = profile.get('field_post_totals')
    if not isinstance(totals, dict):
        totals = {}
    current = float(totals.get(fact) or 0)
    total = current + float(delta or 0)
    totals[fact] = total
    profile['field_post_totals'] = totals
    return total


def _upsert_impact(profile, *, fact, icon, unit, description, total, raw_data, money: bool = False) -> None:
    items = _impact_items(profile)
    found = next((item for item in items if isinstance(item, dict) and item.get('fact') == fact), None)
    display = _kes(total) if money else f'{total:,.0f}'
    payload = {
        'fact': fact,
        'icon_hint': icon,
        'metric_value': display,
        'metric_unit': unit,
        'description': description,
        'numeric_value': total,
        'details': {
            'raw_data': raw_data,
            'methodology': 'Added from field posts the organisation published on its profile.',
            'breakdown': [raw_data] if raw_data else [],
        },
    }
    if found is None:
        items.append(payload)
    else:
        found.update(payload)


def _upsert_metric(profile, *, label, total, unit, category, context, money: bool = False) -> None:
    narrative = profile.get('narrative_profile')
    if not isinstance(narrative, dict):
        narrative = {}
        profile['narrative_profile'] = narrative
    metrics = narrative.get('metrics')
    if not isinstance(metrics, list):
        metrics = []
    found = next((item for item in metrics if isinstance(item, dict) and item.get('label') == label), None)
    current = float(found.get('numeric_value') or 0) if found else 0
    combined = current + float(total or 0)
    display = _kes(combined) if money else f'{combined:,.0f}'
    payload = {
        'label': label,
        'value': display,
        'unit': '' if money else unit,
        'context': context,
        'numeric_value': combined,
        'category': category,
        'emphasis': 'headline' if category == 'reach' else 'standard',
    }
    if found is None:
        metrics.append(payload)
    else:
        found.update(payload)
    narrative['metrics'] = metrics


def _operational_cards(profile: dict) -> list:
    cards = profile.get('operational_metric_cards')
    return cards if isinstance(cards, list) else []


def _upsert_operational_card(profile, label: str, value: str, detail: str) -> None:
    cards = _operational_cards(profile)
    if not cards:
        return
    found = next((card for card in cards if isinstance(card, dict) and card.get('label') == label), None)
    payload = {'label': label, 'value': value, 'detail': detail, 'accent': True}
    if found is None:
        cards.append(payload)
    else:
        found.update(payload)
    profile['operational_metric_cards'] = cards


def _record_financial_note(profile, amount_kind: str, total: float, excerpt: str) -> None:
    if not (profile.get('financial_data') or profile.get('financial_overview_cards')):
        return
    financial = dict(profile.get('financial_data') or {})
    totals = dict(financial.get('field_post_totals') or {})
    totals[amount_kind] = total
    parts = []
    if float(totals.get('spent') or 0) > 0:
        parts.append(f"{_kes(float(totals['spent']))} spent")
    if float(totals.get('raised') or 0) > 0:
        parts.append(f"{_kes(float(totals['raised']))} raised")
    financial['field_post_totals'] = totals
    financial['field_activity'] = ' · '.join(parts)
    profile['financial_data'] = financial

    cards = profile.get('financial_overview_cards')
    if not isinstance(cards, list) or not cards:
        return
    label = 'Reported in field posts'
    found = next((card for card in cards if isinstance(card, dict) and card.get('label') == label), None)
    payload = {'label': label, 'value': financial['field_activity'], 'detail': excerpt}
    if found is None:
        cards.append(payload)
    else:
        found.update(payload)


def _merge_growth(profile: dict, cbo, facts: dict) -> bool:
    people = int(facts.get('people_reached') or 0)
    households = int(facts.get('households') or 0)
    tools = int(facts.get('tools') or 0)
    amount = float(facts.get('amount') or 0)
    if not people and not households and not tools and not amount:
        return False
    try:
        rows = json.loads(getattr(cbo, 'growth_metrics_json', '') or '[]')
    except (TypeError, ValueError):
        rows = []
    if not isinstance(rows, list):
        rows = []
    has_operational_series = any(
        isinstance(row, dict) and (row.get('rentals') or row.get('revenue') or row.get('borrowers'))
        for row in rows
    )
    month = str(facts.get('month') or datetime.utcnow().strftime('%Y-%m'))
    target = next((row for row in rows if isinstance(row, dict) and str(row.get('month') or '') == month), None)
    if target is None:
        target = {'month': month}
        rows.append(target)
    if people:
        target['people_reached'] = int(target.get('people_reached') or 0) + people
    if households:
        target['households'] = int(target.get('households') or 0) + households
    if tools:
        target['tools_provided'] = int(target.get('tools_provided') or 0) + tools
    kind = str(facts.get('amount_kind') or '')
    if amount and kind == 'spent':
        target['field_spend'] = float(target.get('field_spend') or 0) + amount
    elif amount and kind == 'raised':
        target['field_raised'] = float(target.get('field_raised') or 0) + amount
    rows.sort(key=lambda row: str((row or {}).get('month') or '') if isinstance(row, dict) else '')
    cbo.growth_metrics_json = json.dumps(rows, default=str)
    _ensure_growth_charts(profile, facts, has_operational_series)
    return True


def _ensure_growth_charts(profile: dict, facts: dict, has_operational_series: bool) -> None:
    specs = []
    if int(facts.get('people_reached') or 0):
        specs.append(('people_reached', 'People reached', 'number', '14,116,144'))
    if int(facts.get('tools') or 0):
        specs.append(('tools_provided', 'Tools provided', 'number', '15,118,110'))
    if float(facts.get('amount') or 0) and facts.get('amount_kind') == 'spent':
        specs.append(('field_spend', 'Field spend (KSh)', 'currency', '180,83,9'))
    elif float(facts.get('amount') or 0) and facts.get('amount_kind') == 'raised':
        specs.append(('field_raised', 'Funds raised (KSh)', 'currency', '22,163,74'))
    if not specs:
        return
    charts = profile.get('growth_charts')
    charts = [dict(item) for item in charts if isinstance(item, dict)] if isinstance(charts, list) else []
    if not charts and has_operational_series:
        return
    for field, label, value_format, color in specs:
        if any(item.get('field') == field for item in charts):
            continue
        if len(charts) >= 4:
            break
        charts.append({
            'field': field,
            'label': label,
            'value_format': value_format,
            'color': color,
        })
    if charts:
        profile['growth_charts'] = charts


def _apply_focus(profile: dict, cbo, focus: str) -> bool:
    if focus not in FOCUS_CHOICES:
        return False
    try:
        current = json.loads(getattr(cbo, 'classifications_json', '') or '[]')
    except (TypeError, ValueError):
        current = []
    if not isinstance(current, list):
        current = []
    lowered = {str(item).strip().lower() for item in current}
    added = focus not in lowered
    if added:
        current.append(focus)
        cbo.classifications_json = json.dumps(current)
    classes = profile.get('classifications')
    if isinstance(classes, list) and focus not in classes:
        profile['classifications'] = list(classes) + [focus]
    return added


def _attach_program(profile: dict, facts: dict, photo: dict | None) -> bool:
    name = str(facts.get('program_name') or '').strip()
    if not name and not photo:
        return False
    if not name:
        return False
    narrative = profile.get('narrative_profile')
    if not isinstance(narrative, dict):
        narrative = {}
        profile['narrative_profile'] = narrative
    programs = narrative.get('programs')
    if not isinstance(programs, list):
        programs = []
    key = program_key(name)
    existing = next(
        (
            program for program in programs
            if isinstance(program, dict) and program_key(program.get('key') or program.get('name') or '') == key
        ),
        None,
    )
    beneficiaries = ''
    if int(facts.get('people_reached') or 0):
        beneficiaries = f"{int(facts['people_reached']):,} people"
    elif int(facts.get('households') or 0):
        beneficiaries = f"{int(facts['households']):,} households"
    changed = existing is None
    if existing is None:
        programs.append({
            'key': key,
            'name': name,
            'description': '',
            'beneficiaries': beneficiaries,
            'status': 'ongoing',
            'source': 'manual',
        })
    elif beneficiaries and not str(existing.get('beneficiaries') or '').strip():
        existing['beneficiaries'] = beneficiaries
        changed = True
    narrative['programs'] = programs
    if photo and str(photo.get('id') or '').strip() and str(photo.get('stored_path') or '').strip():
        media = narrative.get('program_media')
        if not isinstance(media, dict):
            media = {}
        photos = list(media.get(key) or [])
        if not any(isinstance(item, dict) and item.get('id') == photo.get('id') for item in photos):
            photos.append(photo)
            changed = True
        media[key] = photos[-16:]
        narrative['program_media'] = media
    return changed
