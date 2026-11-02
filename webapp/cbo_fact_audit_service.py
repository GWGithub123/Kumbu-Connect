"""Cross-check facts a CBO uploaded against public web sources."""
from __future__ import annotations

import json
from datetime import datetime

from flask import current_app

from .google_search_service import (
    _gemini_grounded_response,
    _parse_loose_json,
    gemini_http_options,
    gemini_plain_response,
    search_google,
)
from .models import CBO, CBOActivity, db

BADGE_ORDER = ('bronze', 'silver', 'gold')
CHECK_STATUSES = {'supported', 'unverified', 'contradicted'}

AUDIT_PROMPT = """You are checking facts that a community-based organisation uploaded about itself.

Use web search. For each fact, decide whether public pages support it, say nothing about it, or contradict it.
Do not treat a namesake in another country as this organisation.

Return ONLY JSON:
{
  "summary": "one sentence",
  "checks": [
    {"id": "same id you were given", "status": "supported|unverified|contradicted", "note": "short reason", "source_title": "", "source_url": ""}
  ]
}

Rules:
- Return one check for every id you were given.
- supported means a public page states the same fact.
- contradicted means a public page states something that conflicts with it.
- unverified means you could not find either.
- source_url is a real page you found, or empty.
"""


def load_fact_audit(cbo: CBO) -> dict:
    try:
        payload = json.loads(getattr(cbo, 'fact_audit_json', '') or '{}')
    except (TypeError, ValueError, json.JSONDecodeError):
        payload = {}
    return payload if isinstance(payload, dict) else {}


def collect_self_reported_facts(cbo: CBO, limit: int = 8) -> list[dict]:
    """Facts the organisation put on its own profile or posts."""
    try:
        profile = json.loads(cbo.ai_profile_json or '{}')
    except (TypeError, ValueError, json.JSONDecodeError):
        profile = {}
    if not isinstance(profile, dict):
        profile = {}
    facts: list[dict] = []

    def add(fact_id: str, text: str) -> None:
        cleaned = ' '.join(str(text or '').split())
        if len(cleaned) < 12 or len(facts) >= limit:
            return
        if any(item['fact'].lower() == cleaned.lower() for item in facts):
            return
        facts.append({'id': fact_id, 'fact': cleaned[:400]})

    add('origin', profile.get('origin_story') or '')
    add('tagline', profile.get('tagline') or '')
    founded = profile.get('founded_year') or cbo.founded_year
    if founded:
        add('founded', f'{cbo.name} was founded in {founded}.')
    focus = profile.get('focus_areas') or cbo.focus_areas
    if focus:
        add('focus', f'{cbo.name} works on {focus}.')
    location = profile.get('location') or cbo.location
    if location:
        add('location', f'{cbo.name} works in {location}.')
    narrative = profile.get('narrative_profile') if isinstance(profile.get('narrative_profile'), dict) else {}
    for program in (narrative.get('program_overview') or [])[:3]:
        if isinstance(program, dict):
            name = str(program.get('name') or program.get('title') or '').strip()
            if name:
                add(f'program-{len(facts)}', f'{cbo.name} runs a program called {name}.')
    posts = (
        CBOActivity.query.filter_by(cbo_id=cbo.id, kind='post')
        .order_by(CBOActivity.created_at.desc())
        .limit(2)
        .all()
    )
    for post in posts:
        add(f'post-{post.id}', post.body or '')
    return facts


def audit_supports_boost(checks: list[dict], already_boosted: bool) -> bool:
    if already_boosted or not checks:
        return False
    contradicted = sum(1 for item in checks if item.get('status') == 'contradicted')
    supported = sum(1 for item in checks if item.get('status') == 'supported')
    return supported >= 1 and contradicted * 2 <= len(checks)


def raised_badge(current: str) -> str:
    badge = (current or 'bronze').strip().lower()
    if badge not in BADGE_ORDER:
        badge = 'bronze'
    index = BADGE_ORDER.index(badge)
    return BADGE_ORDER[min(index + 1, len(BADGE_ORDER) - 1)]


def _normalize_checks(submitted: list[dict], raw_checks) -> list[dict]:
    by_id = {}
    if isinstance(raw_checks, list):
        for item in raw_checks:
            if isinstance(item, dict) and str(item.get('id') or '').strip():
                by_id[str(item.get('id')).strip()] = item
    checks = []
    for fact in submitted:
        match = by_id.get(fact['id'], {})
        status = str(match.get('status') or 'unverified').strip().lower()
        if status not in CHECK_STATUSES:
            status = 'unverified'
        checks.append({
            'id': fact['id'],
            'fact': fact['fact'],
            'status': status,
            'note': ' '.join(str(match.get('note') or '').split())[:280],
            'source_title': ' '.join(str(match.get('source_title') or '').split())[:160],
            'source_url': str(match.get('source_url') or '').strip(),
        })
    return checks


def _audit_from_public_snippets(client, cbo: CBO, prompt: str):
    """Judge the same facts from pages already retrieved, when grounded search cannot connect."""
    query = ' '.join(part for part in (cbo.name, cbo.location or 'Kenya') if part)
    found = search_google(query, num_results=6)
    snippets = []
    for item in (found.get('items') or [])[:6]:
        if not isinstance(item, dict):
            continue
        snippets.append({
            'title': str(item.get('title') or '').strip(),
            'url': str(item.get('link') or '').strip(),
            'snippet': str(item.get('snippet') or '').strip(),
        })
    if not snippets:
        return None
    follow = (
        prompt
        + '\n\nPublic pages already retrieved. Judge only from these snippets. '
        + 'Use a snippet URL when it supports or contradicts a fact, and leave source_url empty otherwise.\n'
        + json.dumps(snippets)
    )
    return gemini_plain_response(client, follow)


def run_fact_audit(cbo: CBO) -> dict:
    """Search public pages for the CBO's own facts and store the result."""
    from .sample_profiles import is_sample_cbo

    previous = load_fact_audit(cbo)
    if is_sample_cbo(cbo):
        payload = {
            'status': 'empty',
            'summary': 'Sample profiles are not sent to public search.',
            'checks': [],
            'error': '',
            'boosted': bool(previous.get('boosted')),
        }
        cbo.fact_audit_json = json.dumps(payload)
        db.session.add(cbo)
        db.session.commit()
        return payload
    submitted = collect_self_reported_facts(cbo)
    if not submitted:
        payload = {
            'status': 'empty',
            'summary': 'Add a story, a program, or a post before running a fact check.',
            'checks': [],
            'error': '',
            'boosted': bool(previous.get('boosted')),
        }
        cbo.fact_audit_json = json.dumps(payload)
        db.session.add(cbo)
        db.session.commit()
        return payload

    api_key = (current_app.config.get('GEMINI_API_KEY') or '').strip()
    if not api_key:
        payload = {
            'status': 'error',
            'summary': '',
            'checks': [],
            'error': 'Fact check needs the search service, which is not configured.',
            'boosted': bool(previous.get('boosted')),
        }
        cbo.fact_audit_json = json.dumps(payload)
        db.session.add(cbo)
        db.session.commit()
        return payload

    from google import genai

    client = genai.Client(api_key=api_key, http_options=gemini_http_options())
    prompt = AUDIT_PROMPT + '\n\nOrganisation: ' + cbo.name + '\nPlace: ' + (cbo.location or 'Kenya') + '\nFacts:\n' + json.dumps(submitted)
    response = _gemini_grounded_response(client, prompt)
    if response is None:
        response = _audit_from_public_snippets(client, cbo, prompt)
    parsed = _parse_loose_json(getattr(response, 'text', '') or '') if response is not None else None
    if not isinstance(parsed, dict):
        payload = {
            'status': 'error',
            'summary': '',
            'checks': [],
            'error': 'The fact check could not reach the search service. Try again in a moment.',
            'boosted': bool(previous.get('boosted')),
        }
        cbo.fact_audit_json = json.dumps(payload)
        db.session.add(cbo)
        db.session.commit()
        return payload

    checks = _normalize_checks(submitted, parsed.get('checks'))
    already = bool(previous.get('boosted'))
    boost = audit_supports_boost(checks, already)
    before = (cbo.data_quality_badge or 'bronze').strip().lower() or 'bronze'
    after = raised_badge(before) if boost else before
    if boost:
        cbo.data_quality_badge = after
    payload = {
        'status': 'complete',
        'summary': ' '.join(str(parsed.get('summary') or '').split())[:400],
        'checks': checks,
        'error': '',
        'checked_at': datetime.utcnow().isoformat(),
        'badge_before': before,
        'badge_after': after,
        'boosted': already or boost,
    }
    cbo.fact_audit_json = json.dumps(payload)
    db.session.add(cbo)
    db.session.commit()
    return payload
