"""Fictional CBO profiles for the live marketplace.

Names, ledgers, and quotes are invented. Each profile is marked with the slug
prefix ``kc-sample-`` and ``record_origin`` so it can be filtered out later.
The marker is kept off the organisation name and tagline.
"""
from __future__ import annotations

import random
from datetime import date, timedelta

SAMPLE_SLUG_PREFIX = 'kc-sample-'
SAMPLE_ORIGIN = 'kumbu_sample_profile'
SAMPLE_NOTE = 'Kumbu sample record.'
SAMPLE_COUNT = 75

# Town centres, used only to place pins. No geocoding call is required.
PLACES = [
    ('Busia', 'Busia County', 0.4347, 34.1115),
    ('Malaba', 'Busia County', 0.6350, 34.2730),
    ('Funyula', 'Busia County', 0.2800, 34.0800),
    ('Nambale', 'Busia County', 0.4480, 34.2430),
    ('Bungoma', 'Bungoma County', 0.5695, 34.5606),
    ('Webuye', 'Bungoma County', 0.6170, 34.7670),
    ('Kimilili', 'Bungoma County', 0.7840, 34.7190),
    ('Chwele', 'Bungoma County', 0.7500, 34.5800),
    ('Kakamega', 'Kakamega County', 0.2827, 34.7519),
    ('Mumias', 'Kakamega County', 0.3350, 34.4860),
    ('Butere', 'Kakamega County', 0.2070, 34.4930),
    ('Malava', 'Kakamega County', 0.4470, 34.8500),
    ('Luanda', 'Vihiga County', 0.0300, 34.5900),
    ('Hamisi', 'Vihiga County', 0.0800, 34.8500),
    ('Vihiga', 'Vihiga County', 0.0810, 34.7220),
    ('Kisumu', 'Kisumu County', -0.0917, 34.7680),
    ('Ahero', 'Kisumu County', -0.1740, 34.9160),
    ('Maseno', 'Kisumu County', -0.0030, 34.6040),
    ('Muhoroni', 'Kisumu County', -0.1550, 35.1980),
    ('Siaya', 'Siaya County', 0.0610, 34.2880),
    ('Bondo', 'Siaya County', 0.0960, 34.2690),
    ('Ugunja', 'Siaya County', 0.1830, 34.2980),
    ('Yala', 'Siaya County', 0.1000, 34.5300),
    ('Kisii', 'Kisii County', -0.6817, 34.7667),
    ('Ogembo', 'Kisii County', -0.8010, 34.7260),
    ('Nyamira', 'Nyamira County', -0.5630, 34.9360),
    ('Keroka', 'Nyamira County', -0.7760, 34.9460),
    ('Homa Bay', 'Homa Bay County', -0.5270, 34.4570),
    ('Mbita', 'Homa Bay County', -0.4260, 34.2080),
    ('Oyugis', 'Homa Bay County', -0.5100, 34.7300),
    ('Migori', 'Migori County', -1.0630, 34.4730),
    ('Rongo', 'Migori County', -0.7590, 34.6000),
    ('Awendo', 'Migori County', -0.9050, 34.5300),
    ('Eldoret', 'Uasin Gishu County', 0.5140, 35.2700),
    ('Turbo', 'Uasin Gishu County', 0.6300, 35.0400),
    ('Burnt Forest', 'Uasin Gishu County', 0.2200, 35.4200),
    ('Kitale', 'Trans Nzoia County', 1.0160, 35.0060),
    ('Endebess', 'Trans Nzoia County', 1.0800, 34.8500),
    ('Kapsabet', 'Nandi County', 0.2030, 35.1050),
    ('Nandi Hills', 'Nandi County', 0.1030, 35.1800),
    ('Iten', 'Elgeyo Marakwet County', 0.6700, 35.5080),
    ('Kapcherop', 'Elgeyo Marakwet County', 0.9800, 35.2800),
    ('Kabarnet', 'Baringo County', 0.4910, 35.7430),
    ('Marigat', 'Baringo County', 0.4700, 35.9800),
    ('Nakuru', 'Nakuru County', -0.3030, 36.0800),
    ('Naivasha', 'Nakuru County', -0.7170, 36.4310),
    ('Molo', 'Nakuru County', -0.2480, 35.7370),
    ('Gilgil', 'Nakuru County', -0.5030, 36.3170),
    ('Kericho', 'Kericho County', -0.3680, 35.2860),
    ('Litein', 'Kericho County', -0.5820, 35.1900),
    ('Bomet', 'Bomet County', -0.7820, 35.3420),
    ('Sotik', 'Bomet County', -0.6900, 35.1100),
    ('Narok', 'Narok County', -1.0880, 35.8710),
    ('Kilgoris', 'Narok County', -1.0000, 34.8800),
    ('Kibera', 'Nairobi County', -1.3130, 36.7870),
    ('Kayole', 'Nairobi County', -1.2700, 36.9100),
    ('Kangemi', 'Nairobi County', -1.2670, 36.7480),
    ('Thika', 'Kiambu County', -1.0390, 37.0690),
    ('Limuru', 'Kiambu County', -1.1130, 36.6430),
    ('Kikuyu', 'Kiambu County', -1.2450, 36.6630),
    ('Machakos', 'Machakos County', -1.5170, 37.2630),
    ('Kangundo', 'Machakos County', -1.3000, 37.3500),
    ('Kitui', 'Kitui County', -1.3670, 38.0100),
    ('Mwingi', 'Kitui County', -0.9340, 38.0600),
    ('Embu', 'Embu County', -0.5380, 37.4500),
    ('Runyenjes', 'Embu County', -0.4300, 37.5600),
    ('Meru', 'Meru County', 0.0470, 37.6490),
    ('Maua', 'Meru County', 0.2340, 37.9400),
    ('Nanyuki', 'Laikipia County', 0.0160, 37.0740),
    ('Nyahururu', 'Laikipia County', 0.0380, 36.3640),
    ('Nyeri', 'Nyeri County', -0.4370, 36.9580),
    ('Karatina', 'Nyeri County', -0.4820, 37.1240),
    ("Murang'a", "Murang'a County", -0.7830, 37.0400),
    ('Garissa', 'Garissa County', -0.4530, 39.6460),
    ('Kilifi', 'Kilifi County', -3.6300, 39.8490),
]

FIRST_NAMES = [
    'Achieng', 'Wanjiku', 'Nafula', 'Chebet', 'Amina', 'Nyambura', 'Atieno', 'Wairimu',
    'Cherono', 'Mukami', 'Adhiambo', 'Njeri', 'Chepkemoi', 'Halima', 'Wambui', 'Akinyi',
    'Otieno', 'Kipchoge', 'Mwangi', 'Omondi', 'Kiptoo', 'Kamau', 'Ochieng', 'Mutiso',
    'Barasa', 'Kimani', 'Wafula', 'Korir', 'Odhiambo', 'Maina', 'Were', 'Langat',
]
LAST_NAMES = [
    'Achieng', 'Wanjala', 'Chebet', 'Omondi', 'Mwangi', 'Kiptoo', 'Njeri', 'Barasa',
    'Otieno', 'Cheruiyot', 'Mutua', 'Akinyi', 'Koech', 'Were', 'Kamau', 'Adhiambo',
    'Langat', 'Nafula', 'Oduor', 'Wairimu', 'Kiprop', 'Nyongesa', 'Chepkirui', 'Odongo',
]

TIER_PLAN = (
    ['gold'] * 18
    + ['silver'] * 27
    + ['empty'] * 10
    + ['thin'] * 10
    + ['short'] * 10
)


def is_sample_cbo(cbo) -> bool:
    """True for marketplace rows created as fictional sample organisations."""
    slug = str(getattr(cbo, 'slug', '') or '').strip().lower()
    if slug.startswith(SAMPLE_SLUG_PREFIX):
        return True
    raw = str(getattr(cbo, 'ai_profile_json', '') or '')
    return SAMPLE_ORIGIN in raw


def build_sample_cbos() -> list[dict]:
    """Return 75 sample organisations with ledgers that match the quality badges."""
    if len(PLACES) != SAMPLE_COUNT or len(TIER_PLAN) != SAMPLE_COUNT:
        raise RuntimeError('Sample catalogue must contain 75 places and 75 tiers.')

    from .gemini_service import compute_data_quality_badge, compute_growth_metrics

    tiers = [None] * SAMPLE_COUNT
    for index, tier in enumerate(TIER_PLAN):
        tiers[(index * 7) % SAMPLE_COUNT] = tier

    built = []
    for index, place in enumerate(PLACES):
        tier = tiers[index]
        archetype = ARCHETYPES[index % len(ARCHETYPES)]
        occurrence = index // len(ARCHETYPES)
        rng = random.Random(4100 + index)
        records = _records_for_tier(rng, tier, archetype)
        badge = compute_data_quality_badge(records)
        expected = {'gold': 'gold', 'silver': 'silver'}.get(tier, 'bronze')
        if badge != expected:
            raise RuntimeError(f'Sample {index} ({tier}) produced {badge}, expected {expected}.')
        growth = compute_growth_metrics(records)
        built.append(_assemble(index, place, archetype, occurrence, tier, records, growth, badge, rng))
    return built


def _records_for_tier(rng: random.Random, tier: str, archetype: dict) -> list[dict]:
    if tier == 'empty':
        return []
    if tier == 'gold':
        return _make_records(
            rng, archetype, count=240,
            start=date(2024, 6, 1), end=date(2026, 6, 1),
            fields=_GOLD_FIELDS, fee=(120, 900),
        )
    if tier == 'silver':
        return _make_records(
            rng, archetype, count=110,
            start=date(2025, 9, 1), end=date(2026, 4, 1),
            fields=_SILVER_FIELDS, fee=(80, 450),
        )
    if tier == 'thin':
        return _make_records(
            rng, archetype, count=20,
            start=date(2026, 6, 1), end=date(2026, 7, 20),
            fields=_THIN_FIELDS, fee=(50, 200),
        )
    return _make_records(
        rng, archetype, count=160,
        start=date(2026, 7, 1), end=date(2026, 8, 20),
        fields=_GOLD_FIELDS, fee=(100, 700),
    )


_GOLD_FIELDS = (
    'date_loaned', 'date_returned', 'tool_name', 'borrower_name',
    'condition_upon_return', 'time_loaned', 'time_returned',
    'damage_charged', 'return_notes', 'quantity',
)
_SILVER_FIELDS = (
    'date_loaned', 'date_returned', 'tool_name', 'borrower_name',
    'condition_upon_return', 'quantity', 'damage_charged',
)
_THIN_FIELDS = ('date_loaned', 'tool_name', 'borrower_name')


def _make_records(rng, archetype, *, count, start, end, fields, fee) -> list[dict]:
    span = max((end - start).days, 1)
    items = archetype['items']
    records = []
    for offset in range(count):
        loaned = start + timedelta(days=rng.randint(0, span))
        returned = loaned + timedelta(days=rng.randint(1, 10))
        person = f"{FIRST_NAMES[(offset + 5) % len(FIRST_NAMES)]} {LAST_NAMES[(offset * 2) % len(LAST_NAMES)]}"
        full = {
            'cbo_identifier': archetype['key'],
            'date_loaned': loaned.isoformat(),
            'date_returned': returned.isoformat(),
            'tool_name': items[offset % len(items)],
            'borrower_name': person,
            'borrower_signature': 'Signed',
            'condition_upon_return': rng.choice(('Good', 'Good', 'Excellent', 'Fair')),
            'time_loaned': '08:30',
            'time_returned': '16:10',
            'damage_charged': f"KSh {rng.randint(*fee)}",
            'return_notes': f"Recorded in {archetype['ledger_name']}.",
            'serial_number': f"SN-{offset:04d}",
            'quantity': str(rng.choice((1, 1, 1, 2))),
        }
        records.append({key: full[key] for key in ('cbo_identifier', *fields)})
    records[0]['date_loaned'] = start.isoformat()
    records[-1]['date_loaned'] = end.isoformat()
    if 'date_returned' in records[0]:
        records[0]['date_returned'] = (start + timedelta(days=2)).isoformat()
        records[-1]['date_returned'] = (end + timedelta(days=1)).isoformat()
    return records


def _assemble(index, place, archetype, occurrence, tier, records, growth, badge, rng) -> dict:
    locality, county, lat, lng = place
    address = f'{locality}, {county}, Kenya'
    # Spread pins that share a town centre without calling the geocoder.
    lat = round(lat + ((index % 5) - 2) * 0.012, 5)
    lng = round(lng + ((index % 3) - 1) * 0.015, 5)
    people = [
        f"{FIRST_NAMES[(index + slot) % len(FIRST_NAMES)]} {LAST_NAMES[(index * 3 + slot) % len(LAST_NAMES)]}"
        for slot in range(4)
    ]
    fees = _fee_total(records)
    participants = len({row.get('borrower_name') for row in records if row.get('borrower_name')})
    founded = {'gold': '2016', 'silver': '2019', 'short': '2022', 'thin': '2024', 'empty': ''}[tier]
    score = _score_for(tier, index)
    depth = {'gold': 'full', 'silver': 'partial', 'short': 'partial', 'thin': 'sparse', 'empty': 'bare'}[tier]
    note = archetype['local_notes'][occurrence]
    profile = _profile(
        archetype, locality, county, address, people, tier, depth, note,
        records=len(records), participants=participants, fees=fees, score=score, founded=founded,
    )
    slug = f"{SAMPLE_SLUG_PREFIX}{index + 1:02d}-{_slug(locality)}-{archetype['slug']}"
    feedback_n = {'gold': 8, 'silver': 4, 'short': 2, 'thin': 1, 'empty': 0}[tier]
    return {
        'tier': tier,
        'badge': badge,
        'records': records,
        'growth': growth,
        'feedback': _feedback(rng, archetype, locality, feedback_n, tier),
        'cbo': {
            'name': f"{locality} {archetype['name_tail']}",
            'slug': slug,
            'kobo_asset_id': None,
            'kobo_connection_active': False,
            'cbo_identifier': archetype['key'],
            'sms_keyword': f'kcsample{index + 1:02d}',
            'community_prompt': '',
            'community_feedback_enabled': False,
            'location': address,
            'street_address': address,
            'formatted_address': address,
            'latitude': lat,
            'longitude': lng,
            'geocode_query': address,
            'county_region': county,
            'org_type': archetype['org_type'],
            'founded_year': founded,
            'focus_areas': archetype['focus'],
            'chairperson': people[0] if depth != 'bare' else '',
            'program_director': people[1] if depth == 'full' or depth == 'partial' else '',
            'finance_lead': people[2] if depth == 'full' or (depth == 'partial' and tier != 'short') else '',
            'flagship_summary': profile.get('flagship_project', {}).get('summary', ''),
            'success_story': (profile.get('success_story') or {}).get('summary', ''),
            'join_us_text': profile.get('join_us', ''),
            'tool_inventory_total': len(archetype['items']) if archetype['key'] == 'tools' and records else None,
        },
        'profile': profile,
    }


def _profile(archetype, locality, county, address, people, tier, depth, note, **facts) -> dict:
    records = facts['records']
    participants = facts['participants']
    fees = facts['fees']
    score = facts['score']
    founded = facts['founded']
    who = archetype['beneficiary']
    work = archetype['work_noun']
    profile = {
        'name': f"{locality} {archetype['name_tail']}",
        'tagline': archetype['tagline'].format(place=locality),
        'location': address,
        'address': address,
        'org_type': archetype['org_type'],
        'founded_year': founded,
        'focus_areas': archetype['focus'],
        'record_origin': SAMPLE_ORIGIN,
        'sample_note': SAMPLE_NOTE,
        'classifications': list(archetype['classifications']),
        'social_impact_score': score,
        'social_impact_score_rationale': _score_reason(tier, records, participants, county),
        'join_us': (
            f"Groups in {locality} can visit the {archetype['meeting']} or send a note through the committee. "
            f"{SAMPLE_NOTE}"
        ),
    }
    if depth == 'bare':
        profile['tagline'] = f"Community group in {locality}."
        profile['focus_areas'] = archetype['focus'].split(',')[0]
        return profile

    leaders = {
        'chairperson': people[0],
        'program_director': people[1] if depth != 'sparse' else '',
        'finance_lead': people[2] if depth == 'full' or tier == 'silver' else '',
    }
    profile['leadership'] = {key: value for key, value in leaders.items() if value}
    if depth == 'full':
        profile['governance_note'] = (
            f"An elected committee in {locality} meets monthly, keeps a cashbook, and files a short annual return. "
            f"{SAMPLE_NOTE}"
        )
    elif tier == 'silver':
        profile['governance_note'] = (
            f"The {locality} committee keeps handwritten minutes and a cashbook. A formal audit is still outstanding. "
            f"{SAMPLE_NOTE}"
        )
    else:
        profile['governance_note'] = f"Leadership details are incomplete. {SAMPLE_NOTE}"

    profile['flagship_project'] = {
        'title': archetype['flagship'].format(place=locality),
        'summary': (
            f"In {locality}, {archetype['flagship_body'].format(place=locality, county=county)} {note} "
            f"The sample ledger currently holds {records} {work} touching {participants} {who}."
        ),
        'stats': [
            {'label': work.title(), 'value': f'{records}'},
            {'label': who.title(), 'value': f'{participants}'},
        ] if records else [],
    }
    profile['success_story'] = {
        'title': f'A note from {locality}',
        'summary': archetype['story'].format(place=locality, who=who),
        'quote': archetype['quote'].format(place=locality),
        'attribution': f"Community member, {locality}",
    }
    profile['quantified_impact'] = _impact(archetype, depth, records, participants, fees, locality)
    profile['operational_metric_cards'] = _ops_cards(archetype, depth, records, participants)
    profile['financial_overview_cards'] = _finance_cards(depth, fees, tier)
    profile['financial_data'] = _finance_data(depth, fees, tier, locality, archetype)
    profile['operational_metrics'] = {
        'total_rentals': records,
        'unique_borrowers': participants,
        'tools_in_inventory': len(archetype['items']) if records else 0,
        'avg_rental_duration_days': 4 if records else 0,
        'on_time_return_rate': '86%' if depth == 'full' else ('70%' if records else ''),
        'most_popular_tool': archetype['items'][0] if records else '',
        'busiest_rental_period': 'March to June' if depth == 'full' else '',
        'maintenance_compliance': 'Good' if depth == 'full' else '',
    }
    profile['growth_charts'] = [
        {'field': 'rentals', 'label': work.title(), 'value_format': 'number'},
        {'field': 'borrowers', 'label': who.title(), 'value_format': 'number'},
        {'field': 'revenue', 'label': 'Fees recorded (KSh)', 'value_format': 'currency'},
        {'field': 'avg_duration', 'label': 'Average days', 'value_format': 'number'},
    ]
    if depth == 'full':
        profile['web_highlights'] = [
            f"{locality} recorded {records} {work} across the sample ledger.",
            note,
        ]
    elif depth == 'partial' and tier == 'silver':
        profile['web_highlights'] = [note]
    profile['narrative_profile'] = _narrative(
        archetype, locality, county, people, depth, tier, note, founded, records, participants, fees,
    )
    return profile


def _impact(archetype, depth, records, participants, fees, locality) -> list[dict]:
    if depth == 'sparse' and records == 0:
        return []
    if depth == 'sparse':
        return [{
            'icon_hint': archetype['icon'],
            'metric_value': str(records),
            'metric_unit': archetype['work_noun'],
            'description': f"Only a short run of records is on file for {locality}.",
        }]
    rows = [{
        'icon_hint': archetype['icon'],
        'metric_value': f'{participants}',
        'metric_unit': archetype['beneficiary'],
        'description': f"{archetype['beneficiary'].title()} named in the {locality} records.",
        'details': {
            'raw_data': f'{records} records',
            'methodology': 'Count of distinct names in the sample ledger.',
            'breakdown': [f'{records} {archetype["work_noun"]} on file.'],
        },
    }]
    if depth == 'full':
        rows.append({
            'icon_hint': 'money',
            'metric_value': f'{fees:,}',
            'metric_unit': 'KSh recorded',
            'description': 'Fees written down beside the sample records. This is not a bank balance.',
            'details': {
                'raw_data': 'Sum of amounts on the sample ledger lines.',
                'methodology': 'Added from the fee field on each record.',
                'breakdown': ['Figures stay inside the sample ledger and are not audited.'],
            },
        })
        rows.append({
            'icon_hint': 'chart-up',
            'metric_value': str(records),
            'metric_unit': archetype['work_noun'],
            'description': f"Activity lines kept for the {archetype['name_tail'].lower()} in {locality}.",
        })
    return rows


def _ops_cards(archetype, depth, records, participants) -> list[dict]:
    if depth == 'bare' or records == 0:
        return []
    cards = [
        {'field': 'total_rentals', 'label': archetype['work_noun'].title(), 'value': str(records), 'accent': True},
        {'field': 'unique_borrowers', 'label': archetype['beneficiary'].title(), 'value': str(participants), 'accent': False},
    ]
    if depth == 'full':
        cards.append({
            'field': 'tools_in_inventory',
            'label': 'Services tracked',
            'value': str(len(archetype['items'])),
            'accent': False,
        })
    return cards


def _finance_cards(depth, fees, tier) -> list[dict]:
    if depth in {'bare', 'sparse'} or fees <= 0:
        return []
    cards = [{
        'field': 'total_revenue',
        'label': 'Fees in the sample ledger',
        'value': f'KSh {fees:,}',
        'accent': True,
    }]
    if depth == 'full':
        budget = fees * 3
        cards.extend([
            {'field': 'maintenance_costs', 'label': 'Estimated yearly costs', 'value': f'KSh {budget:,}', 'accent': False},
            {'field': 'damage_fees_collected', 'label': 'Cash noted by the committee', 'value': f'KSh {max(fees // 5, 0):,}', 'accent': False},
        ])
    elif tier == 'silver':
        cards.append({
            'field': 'maintenance_costs',
            'label': 'Costs still being compiled',
            'value': 'Partial',
            'accent': False,
        })
    return cards


def _finance_data(depth, fees, tier, locality, archetype) -> dict:
    if depth in {'bare', 'sparse'} or fees <= 0:
        return {}
    data = {
        'total_revenue': f'KSh {fees:,}',
        'operational_model': f"Members in {locality} contribute small fees for {archetype['work_noun']}.",
    }
    if depth == 'full':
        data['avg_rental_fee'] = f"KSh {max(fees // 240, 1):,}"
        data['maintenance_costs'] = f'KSh {fees * 3:,}'
        data['damage_fees_collected'] = f'KSh {max(fees // 5, 0):,}'
    elif tier == 'silver':
        data['maintenance_costs'] = 'Not fully itemised'
    return data


def _narrative(archetype, locality, county, people, depth, tier, note, founded, records, participants, fees) -> dict:
    programs = []
    program_count = 3 if depth == 'full' else (2 if tier == 'silver' else 1)
    for name, body, served in archetype['programs'][:program_count]:
        programs.append({
            'name': name.format(place=locality),
            'description': body.format(place=locality, county=county, note=note),
            'beneficiaries': served,
            'status': 'ongoing',
        })
    sections = []
    if depth != 'sparse':
        sections.append(_section('Identity', 'identity', [
            _statement('Where they work', f'{locality}, {county}.'),
            _statement('Started', founded or 'Year not on file'),
            _statement('How neighbours know them', note),
        ]))
        sections.append(_section('Mission', 'mission', [
            _statement('Mission', archetype['mission'].format(place=locality)),
            _statement('Vision', archetype['vision'].format(place=locality, county=county)),
        ]))
    if depth == 'full':
        sections.append(_section('Leadership', 'leadership', [
            _statement('Chair', people[0]),
            _statement('Programme lead', people[1]),
            _statement('Finance', people[2]),
            _statement('Community liaison', people[3]),
        ]))
        sections.append(_section('Partnerships', 'partners', [
            _list('Local links', archetype['partners']),
        ]))
        sections.append(_section('Finances', 'financials', [
            _statement('Sample ledger fees', f'KSh {fees:,} across {records} lines.'),
            _statement('What is missing', 'No bank statement or external audit is attached to this sample record.'),
        ]))
        sections.append(_section('Governance', 'governance', [
            _statement('Meetings', f'The committee sits once a month in {locality}.'),
            _statement('Records', f'{archetype["ledger_name"].title()} plus a paper minute book.'),
            _list('Rules they say they follow', ['Elected officers', 'Cash counted by two people', 'Annual member meeting']),
        ]))
    elif tier == 'silver':
        sections.append(_section('Finances', 'financials', [
            _statement('Sample ledger fees', f'KSh {fees:,}.'),
            _statement('Gap', 'Expense lines and the bank balance are not in the file yet.'),
        ]))
    if records and depth != 'sparse':
        sections.append(_section('Reach', 'impact', [
            _statement(archetype['beneficiary'].title(), str(participants)),
            _statement(archetype['work_noun'].title(), str(records)),
        ]))
    sections.append(_section('Difficulties', 'challenges', [
        _statement('Main pressure', archetype['challenge'].format(place=locality)),
    ]))
    if depth == 'full' or tier == 'silver':
        sections.append(_section('What they are asking for', 'strategy', [
            _list('Support that would help', archetype['needs']),
        ]))

    past = [{
        'when': founded or 'Recent',
        'title': f'Started in {locality}',
        'summary': archetype['origin'].format(place=locality),
        'detail': archetype['origin'].format(place=locality) + ' ' + note,
        'status': 'done',
    }]
    if depth == 'full':
        past.extend([
            {
                'when': '2022',
                'title': 'Opened a regular meeting point',
                'summary': f'Members in {locality} began meeting on a fixed day.',
                'detail': f'The {archetype["meeting"]} became the place where {archetype["work_noun"]} are written down.',
                'status': 'done',
            },
            {
                'when': '2024',
                'title': 'Started a written ledger',
                'summary': f'{records} lines now sit in the sample ledger.',
                'detail': 'Names, dates, and fees are kept so a funder can see the pace of the work.',
                'status': 'done',
            },
            {
                'when': '2025',
                'title': 'Asked members what changed',
                'summary': 'A few community notes were written beside the ledger.',
                'detail': archetype['story'].format(place=locality, who=archetype['beneficiary']),
                'status': 'done',
            },
        ])
    future = []
    if depth == 'full':
        future.append({
            'when': 'Next year',
            'title': archetype['next_step'].format(place=locality),
            'summary': archetype['needs'][0],
            'detail': archetype['needs'][0] + f' The committee in {locality} would keep the same ledger format.',
            'status': 'planned',
        })
    elif tier == 'silver':
        future.append({
            'when': 'This year',
            'title': 'Fill the missing books',
            'summary': 'Expense lines and a simple audit are still open.',
            'detail': f'The {locality} group can show activity, and the cost side is thinner.',
            'status': 'in_progress',
        })

    assessment = {}
    if depth == 'full' or tier == 'silver':
        base = 78 if depth == 'full' else 58
        assessment = {
            'strengths': [
                {'title': 'Local officers', 'detail': f'{people[0]} chairs the group in {locality}.'},
                {'title': 'Activity on paper', 'detail': f'{records} {archetype["work_noun"]} are written down.'},
            ],
            'risks': [
                {'title': 'Books are still local', 'detail': archetype['challenge'].format(place=locality), 'severity': 'medium' if depth == 'full' else 'high'},
            ],
            'capital_needs': [
                {'title': archetype['needs'][0], 'detail': archetype['needs'][-1]},
            ],
            'readiness': {
                'score': base,
                'rationale': _score_reason(tier, records, participants, county),
                'dimensions': [
                    {'name': 'governance', 'score': base - 4, 'rationale': 'Committee exists; paperwork depth follows the sample tier.'},
                    {'name': 'financial_management', 'score': base if depth == 'full' else base - 16, 'rationale': 'Fees are recorded. A full audit is not.'},
                    {'name': 'program_delivery', 'score': min(base + 4, 90), 'rationale': f'{archetype["work_noun"].title()} are the core activity.'},
                    {'name': 'evidence_of_impact', 'score': base - 6, 'rationale': 'Counts come from the sample ledger and a few member notes.'},
                    {'name': 'community_trust', 'score': base, 'rationale': 'Member notes are attached where the tier includes them.'},
                    {'name': 'growth_readiness', 'score': base - 8, 'rationale': archetype['needs'][0]},
                ],
            },
        }
    return {
        'summary': profile_summary(archetype, locality, records, participants),
        'headline': archetype['tagline'].format(place=locality),
        'programs': programs,
        'leadership': [
            {'name': people[slot], 'role': role, 'notes': f'Based in {locality}.'}
            for slot, role in enumerate(('Chair', 'Programme lead', 'Finance', 'Community liaison'))
            if depth == 'full' or (tier == 'silver' and slot < 2)
        ],
        'sections': sections,
        'journey': {'past': past, 'future': future},
        'assessment': assessment,
        'metrics': _narrative_metrics(archetype, records, participants, fees, depth),
    }


def profile_summary(archetype, locality, records, participants) -> str:
    if not records:
        return f"{locality} {archetype['name_tail']} is on the map with very little written down yet."
    return (
        f"{locality} {archetype['name_tail']} keeps {records} {archetype['work_noun']} "
        f"for {participants} {archetype['beneficiary']}."
    )


def _narrative_metrics(archetype, records, participants, fees, depth) -> list[dict]:
    if not records or depth == 'sparse':
        return []
    metrics = [
        {'label': archetype['work_noun'].title(), 'value': str(records), 'unit': 'records', 'context': 'Sample ledger', 'numeric_value': records, 'category': 'reach', 'emphasis': 'headline'},
        {'label': archetype['beneficiary'].title(), 'value': str(participants), 'unit': 'people', 'context': 'Distinct names', 'numeric_value': participants, 'category': 'reach', 'emphasis': 'standard'},
    ]
    if fees and depth == 'full':
        metrics.append({
            'label': 'Fees recorded', 'value': f'{fees:,}', 'unit': 'KSh',
            'context': 'Sum of sample ledger fees', 'numeric_value': fees,
            'category': 'finance', 'emphasis': 'standard',
        })
    return metrics


def _feedback(rng, archetype, locality, count, tier) -> list[dict]:
    if count <= 0:
        return []
    low, high = {'gold': (7, 10), 'silver': (6, 9), 'short': (5, 8), 'thin': (4, 7)}[tier]
    notes = [
        f"The {archetype['work_noun']} in {locality} reached our household when we needed them.",
        f"I know the people who run this group. They explained the fee before I agreed.",
        f"We waited longer than I hoped, but the {archetype['items'][0].lower()} still helped.",
        f"My neighbour was turned away once because the records were not ready.",
        f"The meeting in {locality} is easy to find and the officers stay after to answer questions.",
        f"I would send another family there. They wrote my name down and followed up.",
    ]
    rows = []
    for offset in range(count):
        rows.append({
            'rating': rng.randint(low, high),
            'anecdote': notes[offset % len(notes)],
        })
    return rows


def _fee_total(records) -> int:
    total = 0
    for row in records:
        raw = str(row.get('damage_charged') or '')
        digits = ''.join(ch if ch.isdigit() else ' ' for ch in raw).split()
        if digits:
            total += int(digits[0])
    return total


def _score_for(tier: str, index: int) -> int:
    low, high = {
        'gold': (68, 88),
        'silver': (44, 66),
        'short': (36, 56),
        'thin': (24, 40),
        'empty': (15, 29),
    }[tier]
    return low + (index % (high - low + 1))


def _score_reason(tier, records, participants, county) -> str:
    if tier == 'empty':
        return f'Almost no operating history is on file, so the score stays low. The group is placed in {county} only.'
    if tier == 'thin':
        return f'Only {records} recent lines and {participants} names are on file. That is enough to see the work exists, not enough to judge it.'
    if tier == 'short':
        return f'{records} lines are on file, but they cover a short calendar stretch, so the history is still thin.'
    if tier == 'silver':
        return f'{records} lines name {participants} people and cover several months. Costs, audits, and older history are still missing.'
    return f'{records} lines over about two years name {participants} people, with fees, officers, and a short story attached. It is still a sample file, not an audit.'


def _section(title, role, fields) -> dict:
    return {'title': title, 'role': role, 'emphasis': 'standard', 'takeaway': '', 'fields': fields}


def _statement(label, value) -> dict:
    return {'label': label, 'kind': 'statement', 'value': value, 'confidence': 0.9}


def _list(label, items) -> dict:
    return {'label': label, 'kind': 'list', 'items': items, 'confidence': 0.85}


def _slug(value: str) -> str:
    cleaned = ''.join(ch.lower() if ch.isalnum() else '-' for ch in value)
    while '--' in cleaned:
        cleaned = cleaned.replace('--', '-')
    return cleaned.strip('-')


def _arch(
    key, slug, name_tail, org_type, classifications, focus, tagline, beneficiary, work_noun,
    icon, items, meeting, ledger_name, flagship, flagship_body, mission, vision, origin,
    story, quote, challenge, next_step, partners, needs, programs, local_notes,
) -> dict:
    return {
        'key': key, 'slug': slug, 'name_tail': name_tail, 'org_type': org_type,
        'classifications': classifications, 'focus': focus, 'tagline': tagline,
        'beneficiary': beneficiary, 'work_noun': work_noun, 'icon': icon, 'items': items,
        'meeting': meeting, 'ledger_name': ledger_name, 'flagship': flagship,
        'flagship_body': flagship_body, 'mission': mission, 'vision': vision,
        'origin': origin, 'story': story, 'quote': quote, 'challenge': challenge,
        'next_step': next_step, 'partners': partners, 'needs': needs,
        'programs': programs, 'local_notes': local_notes,
    }


ARCHETYPES = [
    _arch(
        'tools', 'tool-library', 'Community Tool Library', 'Community-Based Organisation (CBO)',
        ['tools', 'agriculture', 'livelihood'],
        'Farm tool sharing, smallholder planting, youth apprentices',
        'Shared farm tools for smallholders around {place}',
        'farmers', 'tool loans', 'tools',
        ['Knapsack sprayer', 'Ox plough', 'Maize sheller', 'Wheelbarrow', 'Jembe set', 'Tarpaulin'],
        'tool store', 'tool loan book',
        '{place} shared tool store',
        'farmers borrow ploughs, sprayers, and shellers instead of hiring them from town.',
        'Keep planting and harvest tools within walking distance of {place} farms.',
        'A store in {place} that a farmer can trust in the week the rains start.',
        'Neighbours in {place} pooled a few tools after one bad hiring season.',
        'A farmer in {place} planted on time because the plough was at the store, not in town.',
        'I planted the day the rain came because the plough was here.',
        'Tools come back with worn handles, and spare parts are hard to keep in {place}.',
        'Add a second sprayer set for {place}',
        ['Ward agricultural officer', 'Local youth workshop'],
        ['Replace worn plough shares and spray nozzles.', 'A lockable store shelf and a simple deposit box.'],
        [
            ('{place} planting loans', 'Ploughs and jembes go out at the start of the rains. {note}', 'Smallholder households'),
            ('Harvest tools', 'Shellers and tarpaulins rotate during maize harvest around {place}.', 'Farming households'),
            ('Youth repair hour', 'Apprentices in {county} fix handles before the next loan.', 'Young repair apprentices'),
        ],
        [
            'The store sits beside the chief\'s camp and opens on market morning.',
            'Most borrowers walk from the surrounding sub-locations.',
            'Women\'s groups book the sheller as a block.',
            'The youth workshop next door cuts replacement handles.',
            'Loans spike in the fortnight after the first heavy rain.',
        ],
    ),
    _arch(
        'agriculture', 'seed-bank', 'Seed and Soil Group', 'Community-Based Organisation (CBO)',
        ['agriculture', 'livelihood'],
        'Seed saving, soil fertility, kitchen gardens',
        'Saved seed and soil advice for {place} gardens',
        'farmers', 'seed distributions', 'farm',
        ['Sorghum seed', 'Bean seed', 'Compost training', 'Kitchen-garden kit', 'Soil test'],
        'seed store', 'seed distribution book',
        '{place} seed bank',
        'farmers draw saved seed and a short soil lesson before planting.',
        'Keep locally saved seed available in {place} when shop seed is late or costly.',
        'Households in {place} plant from seed they helped grow.',
        'A few farmers in {place} started saving sorghum after shop seed failed twice.',
        'A household in {place} ate from a kitchen garden through the dry weeks.',
        'The beans from our own seed came up more evenly than the packet I bought last year.',
        'Storage pests and a short rainy season still wipe out part of the saved seed in {place}.',
        'Line the {place} seed store against pests',
        ['County agriculture desk', 'Nearby primary school garden'],
        ['Metal seed tins and a drying rack.', 'A second demonstration garden for new members.'],
        [
            ('{place} seed draw', 'Members take a measured tin of saved seed and return grain after harvest. {note}', 'Member households'),
            ('Soil circles', 'Small groups learn composting on one shared plot in {county}.', 'Garden groups'),
            ('School plot', 'Pupils keep a bed that supplies the seed lesson.', 'Pupils and parents'),
        ],
        [
            'Seed is drawn the week the agricultural officer announces planting.',
            'The drying rack is behind the social hall.',
            'Bean seed moves fastest.',
            'New members spend one season learning before they draw a full tin.',
            'Returns are checked against the name in the book.',
        ],
    ),
    _arch(
        'agriculture', 'dairy-circle', 'Dairy Circle', 'Community-Based Organisation (CBO)',
        ['agriculture', 'livelihood'],
        'Household dairy, milk collection, fodder',
        'A small dairy circle for households around {place}',
        'farmers', 'milk collections', 'farm',
        ['Morning milk collection', 'Fodder demo', 'Acaricide guidance', 'Calf care visit'],
        'collection shade', 'milk collection book',
        '{place} morning milk stop',
        'households bring morning milk to one shade and take fodder advice home.',
        'Give {place} households a fair, nearby place to sell morning milk.',
        'A collection stop in {place} that still knows each cow by the household.',
        'Households in {place} were walking their milk to a buyer who set the price alone.',
        'One household in {place} kept a calf healthy through the dry month because the visit came on time.',
        'They wrote the litres down while I watched, and I was paid from that page.',
        'The shade in {place} has no cooler, so late milk is turned away.',
        'Add a cooler crate for the {place} stop',
        ['Local milk trader', 'Animal health assistant'],
        ['A cooler crate and evening collection twice a week.', 'Fodder seed for the dry months.'],
        [
            ('Morning collection', 'Litres are written against the household name before the can leaves {place}. {note}', 'Dairy households'),
            ('Fodder plots', 'Members try a small fodder bed beside the homestead.', 'Dairy households'),
            ('Calf checks', 'The animal health assistant walks a short list each month.', 'Households with calves'),
        ],
        [
            'Collection starts just after dawn.',
            'The book stays in a locked tin at the shade.',
            'Two people read the scale.',
            'Market day shifts the collection a little earlier.',
            'Dry months cut the litres more than the number of households.',
        ],
    ),
    _arch(
        'healthcare', 'dispensary-support', 'Dispensary Support Group', 'Community-Based Organisation (CBO)',
        ['healthcare', 'community'],
        'Community dispensary support, referrals, health talks',
        'Volunteer support around the {place} dispensary',
        'patients', 'patient visits', 'people',
        ['Triage support', 'Referral escort', 'Health talk', 'Follow-up visit'],
        'dispensary yard', 'visit book',
        '{place} dispensary companions',
        'volunteers help patients through triage, referrals, and a follow-up visit.',
        'Make the {place} dispensary easier to use for people who would otherwise wait alone.',
        'No patient in {place} has to navigate a referral without a name they know.',
        'Volunteers in {place} began walking with patients who were being sent on to the sub-county hospital.',
        'A caregiver in {place} said the escort meant they actually reached the referral that week.',
        'I would have gone home if someone had not walked with me to the next clinic.',
        'Volunteers in {place} have no transport budget when the referral is far.',
        'A small transport float for {place} referrals',
        ['Dispensary in-charge', 'Community health unit'],
        ['Fare for referrals that cannot wait.', 'Printed referral slips and a locked visit book.'],
        [
            ('Triage yard', 'Volunteers help the queue and note who still needs a clinician in {place}. {note}', 'Outpatients'),
            ('Referral walks', 'A companion goes with patients sent onward.', 'Patients given a referral'),
            ('Health talks', 'Short talks sit beside the waiting bench.', 'Caregivers and patients'),
        ],
        [
            'The visit book never leaves the dispensary office.',
            'Market mornings are the busiest.',
            'Follow-up visits favour households that missed a return date.',
            'Talks are in the language used in the queue.',
            'The in-charge reviews the book on Fridays.',
        ],
    ),
    _arch(
        'healthcare', 'maternal-circle', 'Maternal Health Circle', 'Community-Based Organisation (CBO)',
        ['healthcare', 'community'],
        'Antenatal companionship, mother groups, referral',
        'Mother-to-mother support for clinics around {place}',
        'mothers', 'accompaniment visits', 'people',
        ['Antenatal accompaniment', 'Mother group', 'Danger-sign visit', 'Newborn check-in'],
        'clinic bench', 'mother visit book',
        '{place} mother companions',
        'experienced mothers accompany newer ones to clinic and visit once after birth.',
        'Help women in {place} complete antenatal visits and know when to go back.',
        'Every new mother in {place} has another woman she can send for.',
        'Women in {place} started pairing up after several births happened before the clinic visit.',
        'A young mother in {place} finished the visit schedule because someone came to her house the day before.',
        'She came the evening before clinic and we walked in together.',
        'Night referrals from {place} still depend on whatever vehicle is awake.',
        'A night-referral arrangement for {place}',
        ['Facility midwife', 'Community health volunteers'],
        ['Airtime and night fare for danger-sign referrals.', 'A small kit for the mother-group meetings.'],
        [
            ('Clinic companions', 'A circle member walks with a woman to the {place} clinic day. {note}', 'Pregnant women'),
            ('House visits', 'One visit after birth checks feeding and danger signs.', 'New mothers'),
            ('Group afternoon', 'Mothers meet and repeat the signs that should not wait.', 'Women of childbearing age'),
        ],
        [
            'Clinic day is the anchor of the week.',
            'The midwife knows the circle members by name.',
            'Visits stay inside the sub-location.',
            'Younger mothers are paired with someone who has delivered at the facility.',
            'The book notes missed visits without sharing them in the group.',
        ],
    ),
    _arch(
        'water', 'water-point', 'Water Point Committee', 'Community-Based Organisation (CBO)',
        ['water', 'community'],
        'Borehole care, household water, hygiene',
        'A community water point looked after in {place}',
        'households', 'water collections', 'people',
        ['Jerrycan fill', 'Tap repair', 'Hygiene talk', 'Committee collection'],
        'water point', 'water point book',
        '{place} water point',
        'households draw water and pay a small fee that stays with the caretaker committee.',
        'Keep a working water point in {place} and a committee that can pay for the next repair.',
        'The {place} tap is still running in the dry month.',
        'The {place} tap failed so often that households put a caretaker rota on paper.',
        'A household in {place} stopped the long walk after the committee replaced the worn tap.',
        'We know who to call when the tap sticks, and they come with the spanner.',
        'The pump in {place} needs parts that the weekly fees cannot yet cover.',
        'A spare-parts tin for the {place} pump',
        ['Area water officer', 'Nearby school'],
        ['Pump spares and a locked fee tin.', 'A second hygiene talk each school term.'],
        [
            ('Daily draw', 'Households fill jerrycans and the fee is written down at {place}. {note}', 'Households using the point'),
            ('Repair rota', 'Two trained caretakers hold the tools.', 'Caretaker households'),
            ('Hygiene hour', 'A short talk follows the busiest collection time.', 'Children and caregivers'),
        ],
        [
            'The fee tin is counted by two people.',
            'School children draw water in the afternoon window.',
            'The driest weeks are when the queue is longest.',
            'Repairs are written on the same page as the fees.',
            'The point closes one morning a month for cleaning.',
        ],
    ),
    _arch(
        'education', 'learning-circle', 'After-School Learning Circle', 'Community-Based Organisation (CBO)',
        ['education', 'community'],
        'After-school study, reading, exam practice',
        'After-school study for pupils around {place}',
        'pupils', 'study sessions', 'people',
        ['Reading hour', 'Homework table', 'Exam practice', 'Parent check-in'],
        'classroom after hours', 'attendance book',
        '{place} after-school hour',
        'pupils stay for a supervised hour of reading and homework.',
        'Give pupils in {place} a quiet hour and an adult who notices when they stop coming.',
        'The classroom in {place} stays useful after the bell.',
        'Parents in {place} asked for a supervised hour because older children were watching younger ones instead of reading.',
        'A pupil in {place} started finishing homework that used to come back blank.',
        'My child now reads the page out loud at home, which did not happen before.',
        'The {place} circle has books, but not enough lamps when the room goes dark.',
        'Lamps and a small book set for {place}',
        ['Head teacher', 'Parent association'],
        ['Solar lamps and graded readers.', 'A stipend for the two volunteer tutors.'],
        [
            ('Reading hour', 'Pupils read aloud and the tutor notes who attended in {place}. {note}', 'Primary pupils'),
            ('Homework table', 'The day\'s classwork is finished before they walk home.', 'Primary pupils'),
            ('Parent Friday', 'Once a month a parent sits in and hears what the child read.', 'Parents'),
        ],
        [
            'The hour starts when the day pupils leave.',
            'Attendance is a name, not just a headcount.',
            'Exam term adds a second afternoon.',
            'Books stay in a trunk in the staff room.',
            'Tutors are former pupils from the same school.',
        ],
    ),
    _arch(
        'education', 'skills-bench', 'Youth Skills Bench', 'Community-Based Organisation (CBO)',
        ['education', 'livelihood'],
        'Youth trades, apprenticeships, small repair work',
        'A practical skills bench for youth in {place}',
        'apprentices', 'workshop sessions', 'tools',
        ['Bicycle repair', 'Phone charging repair', 'Tailoring practice', 'Tool safety'],
        'youth workshop', 'apprentice book',
        '{place} youth bench',
        'young people practise a trade and log each session with a mentor.',
        'Help youth in {place} leave with a trade they have actually practised.',
        'A bench in {place} where a young person is known by the work they finished.',
        'Mentors in {place} opened the bench after several young people left for town with no skill to sell.',
        'An apprentice in {place} now repairs bicycles on market day under the mentor\'s name.',
        'I can show the pages of sessions, not only say that I am learning.',
        'The {place} bench shares too few working tools among the apprentices.',
        'A second tool kit for the {place} bench',
        ['Local artisan', 'Youth officer'],
        ['Hand tools that stay at the bench.', 'A small float for materials apprentices currently buy themselves.'],
        [
            ('Mentor sessions', 'Each session in {place} is signed by the apprentice and the mentor. {note}', 'Youth apprentices'),
            ('Market practice', 'Repairs done on market day are written as practice, not as a shop.', 'Advanced apprentices'),
            ('Safety morning', 'New apprentices start with tool safety before they touch a job.', 'New apprentices'),
        ],
        [
            'The bench is behind the market sheds.',
            'Mentors are working artisans, not visitors.',
            'Sessions are shorter during planting.',
            'Finished practice pieces are labelled with the date.',
            'Girls and boys share the tailoring bench on different afternoons.',
        ],
    ),
    _arch(
        'livelihood', 'table-banking', 'Women\'s Table Banking', 'Community-Based Organisation (CBO)',
        ['livelihood', 'community'],
        'Table banking, small enterprise, women\'s groups',
        'Table banking for women meeting in {place}',
        'members', 'savings meetings', 'money',
        ['Weekly savings', 'Small loan', 'Enterprise visit', 'Share-out'],
        'meeting room', 'savings book',
        '{place} women\'s table',
        'members save weekly, take small loans, and write every shilling in the book.',
        'Give women in {place} a savings table they control themselves.',
        'A {place} table where the book and the cashbox agree.',
        'Women in {place} were tired of a merry-go-round that left no written record.',
        'A trader in {place} restocked from a loan that was written against her own savings.',
        'I can see my shares. Nobody has to remember them for me.',
        'The {place} cashbox is still kept in a member\'s house.',
        'A lockable box kept at a neutral room in {place}',
        ['Social services assistant', 'Local market committee'],
        ['A cashbox and a second book for loans.', 'A short enterprise visit fund for members who fall behind.'],
        [
            ('Weekly table', 'Savings are counted aloud and written in {place} before anyone leaves. {note}', 'Women members'),
            ('Small loans', 'Loans stay inside what the table has saved.', 'Borrowing members'),
            ('Share-out', 'Once a year the book is read in full before cash moves.', 'All members'),
        ],
        [
            'Meetings are on a weekday afternoon.',
            'Two members must sign a loan.',
            'The book uses one line per person per week.',
            'New members watch for a month before they borrow.',
            'Share-out is announced a month ahead.',
        ],
    ),
    _arch(
        'environment', 'tree-nursery', 'Tree and Soil Nursery', 'Community-Based Organisation (CBO)',
        ['environment', 'agriculture'],
        'Tree seedlings, soil cover, school planting',
        'Seedlings and soil cover grown in {place}',
        'households', 'seedling issues', 'farm',
        ['Tree seedling', 'Napier grass split', 'School planting', 'Survival check'],
        'nursery', 'seedling book',
        '{place} seedling nursery',
        'households collect seedlings and someone checks later whether they survived.',
        'Put trees and soil cover back on farms around {place}, and write down what survives.',
        'A nursery in {place} that can say which seedlings are still standing.',
        'Farmers in {place} started the nursery after a hillside season washed their topsoil.',
        'A household in {place} still has the trees that were checked three months later.',
        'They came back to look at the trees. That is why I watered them.',
        'Dry spells in {place} kill seedlings that leave the nursery too early.',
        'Shade netting and watering cans for {place}',
        ['Forest scout', 'Primary school'],
        ['Shade net and cans.', 'A survival-check fare so the follow-up actually happens.'],
        [
            ('Seedling day', 'Households in {place} take a counted bundle and sign the book. {note}', 'Farming households'),
            ('Survival walk', 'A later visit records what is still alive.', 'Households that took seedlings'),
            ('School line', 'Pupils plant a line they can see from the classroom.', 'Pupils'),
        ],
        [
            'The nursery is fenced with local offcuts.',
            'Issue day follows the rains, not the calendar alone.',
            'Survival checks are the page funders usually never see.',
            'The school line is labelled by class.',
            'Napier splits move faster than the trees.',
        ],
    ),
    _arch(
        'community', 'inclusion-circle', 'Inclusion Circle', 'Community-Based Organisation (CBO)',
        ['community', 'healthcare'],
        'Disability inclusion, caregiver support, access',
        'Practical support for disabled neighbours in {place}',
        'households', 'support visits', 'people',
        ['Home visit', 'Assistive-device check', 'Caregiver meeting', 'Clinic access help'],
        'community room', 'visit book',
        '{place} inclusion visits',
        'volunteers visit households and help with clinic access and simple device checks.',
        'Make ordinary services in {place} usable for disabled people and their caregivers.',
        'A household in {place} is not left to manage alone.',
        'Caregivers in {place} began meeting after several children stopped attending school for lack of a way there.',
        'A caregiver in {place} got a child back to the clinic because someone arranged the trip.',
        'They did not speak about us in a meeting we were not in. They came to the house.',
        'The {place} circle has more households asking for visits than it can reach in a month.',
        'Transport for the {place} visit round',
        ['County disability officer', 'Local clinic'],
        ['Fare for the visit round.', 'A small repair fund for assistive devices already in use.'],
        [
            ('House visits', 'A volunteer records the visit in {place} and what was agreed. {note}', 'Households with a disabled member'),
            ('Device checks', 'Existing devices are looked at before anyone talks about a new one.', 'Device users'),
            ('Caregiver afternoon', 'Caregivers compare what actually worked that month.', 'Caregivers'),
        ],
        [
            'Visits are booked, not dropped in unannounced.',
            'The book uses household names the family has agreed to.',
            'Clinic days are planned around the facility\'s quieter hours.',
            'The circle refuses to publish photographs.',
            'New volunteers shadow twice before they visit alone.',
        ],
    ),
    _arch(
        'livelihood', 'landing-site', 'Landing Site Cooperative', 'Community-Based Organisation (CBO)',
        ['livelihood', 'community'],
        'Small-scale fishing, landing records, cold boxes',
        'A landing-site group for fishers at {place}',
        'fishers', 'landing records', 'people',
        ['Catch landing', 'Shared cold box', 'Net mending', 'Market tally'],
        'landing shade', 'landing book',
        '{place} landing book',
        'crews write the catch as it comes off the boat and share a cold box.',
        'Help {place} crews sell from a written catch instead of a guess at the market.',
        'A landing book in {place} that the crew and the buyer both watched being written.',
        'Crews at {place} were losing the morning price because nobody could show what had landed.',
        'A crew at {place} argued less with the buyer once the tally was on the page.',
        'The buyer read the same numbers I did. That was new.',
        'The cold box in {place} is shared, and it is not cold enough by midday.',
        'Ice and a better box for the {place} landing',
        ['Beach management unit', 'Market trader'],
        ['Ice and box repair.', 'Twine and needles for the net-mending hour.'],
        [
            ('Dawn landing', 'Catch is tallied at {place} before it is boxed. {note}', 'Fishing crews'),
            ('Cold box rota', 'Crews take turns on the shared box and note the hours.', 'Crews using the box'),
            ('Net hour', 'Torn nets are mended on the day the lake or sea is too rough.', 'Crew members'),
        ],
        [
            'The book stays at the shade, not on the boat.',
            'Two people call the weight.',
            'Rough-weather days become net days.',
            'The buyer is not allowed to write the page.',
            'New crews watch a week before their catch is tallied in the group book.',
        ],
    ),
    _arch(
        'environment', 'clean-cooking', 'Clean Cooking Group', 'Community-Based Organisation (CBO)',
        ['environment', 'community'],
        'Clean cooking, stove care, fuel saving',
        'Household cookstoves looked after in {place}',
        'households', 'stove follow-ups', 'people',
        ['Stove install check', 'Fuel-use visit', 'Repair', 'Demonstration cook'],
        'demonstration kitchen', 'stove book',
        '{place} stove follow-up',
        'households get a follow-up visit after a stove is installed, and repairs are written down.',
        'Help {place} households keep a stove in use, not only delivered.',
        'A {place} kitchen where the stove is still the one they cook on.',
        'Households in {place} had received stoves before that sat unused after the first crack.',
        'A household in {place} is still cooking on the stove because someone came back when it cracked.',
        'The first stove broke and nobody returned. This time they did.',
        'Spare liners for the {place} stoves take weeks to arrive.',
        'A liner stock for {place}',
        ['Public health volunteer', 'Local metalworker'],
        ['Spare liners and a metalworker\'s time.', 'A demonstration kitchen that is not someone\'s only room.'],
        [
            ('Install checks', 'A visit in {place} confirms the stove is installed where they actually cook. {note}', 'Households with a stove'),
            ('Repair list', 'Cracks and missing liners are written before the part is ordered.', 'Households needing repair'),
            ('Demo cook', 'Neighbours watch a meal cooked on the stove they are unsure about.', 'Neighbouring households'),
        ],
        [
            'Follow-up is part of the work, not an extra.',
            'The book notes stoves that are present but unused.',
            'The metalworker is from the same market.',
            'Demos use food the household already has.',
            'Visits avoid meal-preparation hours.',
        ],
    ),
    _arch(
        'education', 'early-years', 'Early Years Circle', 'Community-Based Organisation (CBO)',
        ['education', 'community'],
        'Early childhood, caregiver learning, play',
        'Early learning and caregiver support in {place}',
        'children', 'session attendances', 'people',
        ['Play session', 'Caregiver lesson', 'Meal check', 'School-readiness visit'],
        'early years room', 'attendance book',
        '{place} early years room',
        'young children come for a play session and caregivers stay for a short lesson.',
        'Give young children in {place} a safe room and caregivers a reason to stay.',
        'A room in {place} that is ready before primary school starts.',
        'Caregivers in {place} were keeping small children beside market stalls all morning.',
        'A child in {place} now walks into the room and finds a seat with their name on the register.',
        'I stay for the lesson. Before, I left the child with a neighbour and hoped.',
        'The {place} room is borrowed, and the owners sometimes need it back on short notice.',
        'A dependable room for the {place} circle',
        ['ECD teacher', 'Chief\'s office'],
        ['Mats, cups, and a locked cupboard.', 'A small stipend for the two caregivers who open the room.'],
        [
            ('Morning play', 'Children are marked present in {place} and the session has a plan. {note}', 'Children under six'),
            ('Caregiver corner', 'Adults stay for a short lesson instead of leaving.', 'Caregivers'),
            ('Ready for school', 'Older children practise the routines primary school will expect.', 'Children about to start school'),
        ],
        [
            'The register is a name, not a tally mark.',
            'Sessions stop during the heaviest market weeks only if the room is taken.',
            'Food, when there is any, is written separately from attendance.',
            'Caregivers rotate who leads the song.',
            'The ECD teacher visits once a month and signs the book.',
        ],
    ),
    _arch(
        'healthcare', 'nutrition-round', 'Nutrition and Outreach Round', 'Community-Based Organisation (CBO)',
        ['healthcare', 'community'],
        'Nutrition screening, outreach, household follow-up',
        'Nutrition outreach for households around {place}',
        'children', 'screening visits', 'people',
        ['MUAC screening', 'Household follow-up', 'Caregiver talk', 'Referral'],
        'outreach post', 'screening book',
        '{place} nutrition round',
        'children are screened at a regular post and some households get a follow-up.',
        'Find children around {place} who need a feeding follow-up before the clinic does.',
        'A round in {place} that returns to the same households.',
        'Volunteers in {place} started the round because clinic days were missing the children who do not travel.',
        'A caregiver in {place} went to clinic because the screening visit explained the number, not only the colour.',
        'They showed me the number and came back the next week.',
        'Referral slips from {place} are not always honoured the same week at the facility.',
        'A closer link with the {place} facility',
        ['Nutritionist', 'Community health unit'],
        ['Screening tapes and a locked book.', 'Fare for follow-ups beyond the first ring of households.'],
        [
            ('Screening post', 'Children are measured at {place} and the result is written against the household. {note}', 'Young children'),
            ('Return visits', 'Households below the line get a second visit.', 'Households needing follow-up'),
            ('Caregiver talk', 'The talk uses food people already cook.', 'Caregivers'),
        ],
        [
            'The same volunteer covers the same path each round.',
            'Results are not called out in the queue.',
            'The book is reviewed with the nutritionist.',
            'Market-day posts see more children and less time per child.',
            'Follow-up prefers walking distance before any fare is spent.',
        ],
    ),
]
