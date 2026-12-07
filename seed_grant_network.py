"""Insert fictional grant calls and past grants so the CBO grants feed and funding network have data.

Every row is written with source='sample' and can be removed with --clear.
Nothing here calls an outside service.

    .venv/bin/python seed_grant_network.py          # add sample grants to the configured database
    .venv/bin/python seed_grant_network.py --clear  # remove them again
"""
from __future__ import annotations

import argparse
import json
import os
import random
from datetime import date, timedelta

SAMPLE_SOURCE = 'sample'

SAMPLE_FUNDERS = [
    {
        'name': 'Lake Basin Community Fund',
        'interests': ['agriculture', 'water', 'livelihood'],
        'calls': [
            {
                'title': 'Smallholder resilience grants 2027',
                'summary': 'One-year grants for farmer groups around Lake Victoria that share tools, improve storage, or open new market links for smallholders.',
                'eligibility': 'Community groups registered with the county, working with at least 20 farming households.',
                'regions': ['Kisumu', 'Siaya', 'Homa Bay', 'Busia', 'Kakamega'],
                'amount': (80_000, 600_000),
                'days': 45,
            },
        ],
    },
    {
        'name': 'Maji Safi Trust',
        'interests': ['water', 'healthcare'],
        'calls': [
            {
                'title': 'Community water point repair fund',
                'summary': 'Funds to repair boreholes and water kiosks, and to train local committees to collect fees and keep the water flowing.',
                'eligibility': 'Groups that already run or co-manage a water point.',
                'regions': [],
                'amount': (150_000, 1_200_000),
                'days': 10,
            },
        ],
    },
    {
        'name': 'Afya Mashinani Foundation',
        'interests': ['healthcare', 'women', 'youth'],
        'calls': [
            {
                'title': 'Adolescent health and menstrual dignity grants',
                'summary': 'Grants for school and community programs on sexual and reproductive health, menstrual products, and safe referral for survivors of gender-based violence.',
                'eligibility': 'Organisations with a trained health or counselling lead.',
                'regions': ['Kisumu', 'Nakuru', 'Mombasa', 'Vihiga'],
                'amount': (100_000, 800_000),
                'days': 60,
            },
            {
                'title': 'Local health supply innovation prize',
                'summary': 'Awards for groups that make, repair, or deliver medical supplies closer to rural clinics.',
                'eligibility': '',
                'regions': [],
                'amount': (250_000, 250_000),
                'days': 30,
            },
        ],
    },
    {
        'name': 'Elimu Bora Fund',
        'interests': ['education', 'youth'],
        'calls': [
            {
                'title': 'After-school learning circles',
                'summary': 'Support for homework clubs, reading circles, and digital literacy sessions for primary and secondary pupils.',
                'eligibility': 'Programs running at least two afternoons a week.',
                'regions': ['Nairobi', 'Kisumu', 'Kiambu'],
                'amount': (60_000, 400_000),
                'days': 75,
            },
        ],
    },
    {
        'name': 'Green Shoots Climate Fund',
        'interests': ['environment', 'agriculture'],
        'calls': [
            {
                'title': 'Climate-smart farming and tree cover',
                'summary': 'Grants for agroforestry, water harvesting, and drought-tolerant seed programs run by community groups.',
                'eligibility': 'Groups that can report acres planted or households trained.',
                'regions': [],
                'amount': (200_000, 1_500_000),
                'days': 90,
            },
        ],
    },
    {
        'name': 'Wanawake Rising Fund',
        'interests': ['women', 'livelihood'],
        'calls': [
            {
                'title': 'Women-led enterprise seed grants',
                'summary': 'Small seed grants for women-led savings groups and enterprises that want to grow household income.',
                'eligibility': 'Women-led groups with a savings or table-banking record.',
                'regions': [],
                'amount': (40_000, 250_000),
                'days': 21,
            },
        ],
    },
    {
        'name': 'Harambee Small Grants Circle',
        'interests': ['community'],
        'calls': [
            {
                'title': 'Open community small grants',
                'summary': 'Flexible small grants for any community-led project. Tell us what your community needs and how you will measure it.',
                'eligibility': 'Any registered CBO.',
                'regions': [],
                'amount': (20_000, 120_000),
                'days': 120,
            },
        ],
    },
]


def _clear(db, GrantAward, GrantOpportunity) -> tuple[int, int]:
    awards = GrantAward.query.filter_by(source=SAMPLE_SOURCE).delete()
    grants = GrantOpportunity.query.filter_by(source=SAMPLE_SOURCE).delete()
    db.session.commit()
    return awards, grants


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--clear', action='store_true', help='Remove sample grant calls and grants, then stop.')
    args = parser.parse_args()

    os.environ['FUNDER_INTEREST_ALERTS'] = 'false'
    from webapp import create_app
    from webapp.funder_personalization_service import infer_cbo_interest_tags
    from webapp.models import CBO, GrantAward, GrantOpportunity, db

    app = create_app()
    with app.app_context():
        removed = _clear(db, GrantAward, GrantOpportunity)
        if args.clear:
            print(f'Removed {removed[0]} sample grants and {removed[1]} sample grant calls.')
            return

        rng = random.Random(20261201)
        today = date.today()
        cbos = [cbo for cbo in CBO.query.all() if cbo.slug != 'kumbu-internal-onboarding-source']
        tags_by_cbo = {}
        for cbo in cbos:
            try:
                profile = json.loads(cbo.ai_profile_json or '{}')
            except ValueError:
                profile = {}
            tags_by_cbo[cbo.id] = infer_cbo_interest_tags(cbo, profile if isinstance(profile, dict) else {})

        call_count = 0
        award_count = 0
        for funder in SAMPLE_FUNDERS:
            for call in funder['calls']:
                db.session.add(GrantOpportunity(
                    funder_name=funder['name'],
                    title=call['title'],
                    summary=call['summary'],
                    eligibility=call['eligibility'],
                    interest_areas_json=json.dumps(funder['interests']),
                    regions_json=json.dumps(call['regions']),
                    amount_min=call['amount'][0],
                    amount_max=call['amount'][1],
                    currency='KES',
                    deadline=today + timedelta(days=call['days']),
                    source=SAMPLE_SOURCE,
                ))
                call_count += 1
            candidates = [cbo for cbo in cbos if set(tags_by_cbo[cbo.id]) & set(funder['interests'])]
            rng.shuffle(candidates)
            chosen = candidates[:max(3, min(8, round(len(candidates) * 0.4)))]
            low, high = funder['calls'][0]['amount']
            for cbo in chosen:
                for _ in range(rng.choice([1, 1, 2])):
                    db.session.add(GrantAward(
                        funder_name=funder['name'],
                        cbo_id=cbo.id,
                        amount=round(rng.uniform(low, high), -3),
                        currency='KES',
                        award_year=rng.choice([2023, 2024, 2025, 2026]),
                        purpose=funder['calls'][0]['title'],
                        source=SAMPLE_SOURCE,
                    ))
                    award_count += 1
        db.session.commit()
        print(f'Added {call_count} sample grant calls and {award_count} sample grants across {len(SAMPLE_FUNDERS)} funders.')


if __name__ == '__main__':
    main()
