"""Turn a new CBO registration into the profile the rest of the app reads."""
from __future__ import annotations

import json


_DEFAULT_FOCUS = 'rural livelihood, subsistence agriculture, youth'


def seed_cbo_signup(cbo, *, location: str, focus_areas: str, contact_name: str, contact_email: str = '') -> None:
    """Write every organisation field from the signup form onto the CBO and its profile.

    The account row already keeps the person's name, email, and password. The
    public profile is a separate record, and leaving it empty makes a new
    organisation look like the placeholder "rural livelihood" CBO.
    """
    place = str(location or '').strip()
    focus = str(focus_areas or '').strip()
    contact = str(contact_name or '').strip()
    email = str(contact_email or '').strip()

    cbo.location = place
    cbo.focus_areas = focus
    profile = _profile(cbo)
    profile['name'] = str(cbo.name or '').strip()
    profile['location'] = place
    profile['focus_areas'] = focus
    profile['org_type'] = str(cbo.org_type or 'Community-Based Organisation (CBO)').strip()
    if contact:
        profile['primary_contact'] = contact
    if email:
        profile['contact_email'] = email
    cbo.ai_profile_json = json.dumps(profile)


def _profile(cbo) -> dict:
    try:
        value = json.loads(getattr(cbo, 'ai_profile_json', '') or '{}')
    except (TypeError, ValueError):
        return {}
    if not isinstance(value, dict):
        return {}
    focus = str(value.get('focus_areas') or '').strip().lower()
    if focus == _DEFAULT_FOCUS:
        value = dict(value)
        value.pop('focus_areas', None)
    return value
