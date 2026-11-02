"""Insert the fictional sample CBO catalogue.

The catalogue is built locally. Nothing in this script calls Gemini, Google
Maps, Kobo, or Twilio. Funder alert email is forced off before the app loads.

Usage against the live database, after Cloud SQL Auth Proxy is listening:

    FUNDER_INTEREST_ALERTS=false \\
    PUBLIC_BASE_URL=https://kumbu-connect-web-xtdoneq34a-ue.a.run.app \\
    DATABASE_URL='postgresql+psycopg://...' \\
    .venv/bin/python seed_sample_cbos.py --live
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta


def _require_live_database() -> None:
    url = os.environ.get('DATABASE_URL', '')
    if not url.startswith('postgresql'):
        raise SystemExit('Refusing to seed: DATABASE_URL is not a Postgres URL.')
    if 'kumbu' not in url and '127.0.0.1' not in url and 'localhost' not in url:
        raise SystemExit('Refusing to seed: DATABASE_URL does not look like the Kumbu database.')


def _silence_paid_side_effects() -> None:
    os.environ['FUNDER_INTEREST_ALERTS'] = 'false'
    os.environ['PUBLIC_BASE_URL'] = os.environ.get(
        'PUBLIC_BASE_URL',
        'https://kumbu-connect-web-xtdoneq34a-ue.a.run.app',
    )
    os.environ['ALLOW_GOOGLE_ADC_FALLBACK'] = 'false'


def _detach_alert_listeners() -> None:
    from sqlalchemy import event
    from sqlalchemy.orm import Session

    from webapp.funder_alert_service import (
        _capture_new_records,
        _capture_profile_changes,
        _dispatch_after_commit,
    )

    for name, func in (
        ('before_flush', _capture_profile_changes),
        ('after_flush', _capture_new_records),
        ('after_commit', _dispatch_after_commit),
    ):
        if event.contains(Session, name, func):
            event.remove(Session, name, func)


def _sample_ids():
    from webapp.models import CBO

    return [
        row.id
        for row in CBO.query.filter(CBO.slug.like('kc-sample-%')).all()
    ]


def _delete_existing_samples() -> int:
    from webapp.models import (
        BookkeepingDocument,
        CBO,
        CBOActivity,
        CBOActivityComment,
        CBOActivityLike,
        CBOContactMessage,
        CBOContactThread,
        CommunityFeedback,
        CommunitySubscriber,
        FundingAuditDocument,
        FunderInterestAlert,
        FunderPreferenceEvent,
        GoogleFormResponse,
        GoogleFormUpload,
        SavedCBO,
        SmsOnboardingSession,
        User,
        db,
    )

    ids = _sample_ids()
    if not ids:
        return 0
    attached_users = User.query.filter(User.cbo_id.in_(ids)).count()
    if attached_users:
        raise SystemExit(f'Refusing to replace sample CBOs: {attached_users} user accounts point at them.')

    activity_ids = [
        row.id for row in CBOActivity.query.filter(CBOActivity.cbo_id.in_(ids)).all()
    ]
    if activity_ids:
        CBOActivityComment.query.filter(CBOActivityComment.activity_id.in_(activity_ids)).delete(synchronize_session=False)
        CBOActivityLike.query.filter(CBOActivityLike.activity_id.in_(activity_ids)).delete(synchronize_session=False)
    FunderInterestAlert.query.filter(FunderInterestAlert.cbo_id.in_(ids)).delete(synchronize_session=False)
    CBOActivity.query.filter(CBOActivity.cbo_id.in_(ids)).delete(synchronize_session=False)
    CommunitySubscriber.query.filter(CommunitySubscriber.cbo_id.in_(ids)).update(
        {'active_feedback_id': None},
        synchronize_session=False,
    )
    CommunityFeedback.query.filter(CommunityFeedback.cbo_id.in_(ids)).delete(synchronize_session=False)
    CommunitySubscriber.query.filter(CommunitySubscriber.cbo_id.in_(ids)).delete(synchronize_session=False)
    thread_ids = [
        row.id for row in CBOContactThread.query.filter(CBOContactThread.cbo_id.in_(ids)).all()
    ]
    if thread_ids:
        CBOContactMessage.query.filter(CBOContactMessage.thread_id.in_(thread_ids)).delete(synchronize_session=False)
    CBOContactThread.query.filter(CBOContactThread.cbo_id.in_(ids)).delete(synchronize_session=False)
    SavedCBO.query.filter(SavedCBO.cbo_id.in_(ids)).delete(synchronize_session=False)
    FunderPreferenceEvent.query.filter(FunderPreferenceEvent.cbo_id.in_(ids)).delete(synchronize_session=False)
    GoogleFormUpload.query.filter(GoogleFormUpload.cbo_id.in_(ids)).delete(synchronize_session=False)
    GoogleFormResponse.query.filter(GoogleFormResponse.provisioned_cbo_id.in_(ids)).update(
        {'provisioned_cbo_id': None},
        synchronize_session=False,
    )
    BookkeepingDocument.query.filter(BookkeepingDocument.cbo_id.in_(ids)).delete(synchronize_session=False)
    FundingAuditDocument.query.filter(FundingAuditDocument.cbo_id.in_(ids)).delete(synchronize_session=False)
    SmsOnboardingSession.query.filter(SmsOnboardingSession.provisioned_cbo_id.in_(ids)).update(
        {'provisioned_cbo_id': None},
        synchronize_session=False,
    )
    SmsOnboardingSession.query.filter(SmsOnboardingSession.source_cbo_id.in_(ids)).update(
        {'source_cbo_id': None},
        synchronize_session=False,
    )
    deleted = CBO.query.filter(CBO.id.in_(ids)).delete(synchronize_session=False)
    db.session.commit()
    return deleted


def _insert(rows: list[dict]) -> None:
    from webapp.funder_alert_service import ensure_historical_highlights
    from webapp.models import CBO, CommunityFeedback, CommunitySubscriber, db

    created = []
    now = datetime.utcnow()
    for index, row in enumerate(rows):
        fields = dict(row['cbo'])
        profile = row['profile']
        cbo = CBO(
            **fields,
            impact_json=json.dumps(profile.get('quantified_impact') or []),
            raw_kobo_json=json.dumps(row['records']),
            ai_profile_json=json.dumps(profile),
            growth_metrics_json=json.dumps(row['growth']),
            classifications_json=json.dumps(profile.get('classifications') or []),
            data_quality_badge=row['badge'],
            social_impact_score=int(profile.get('social_impact_score') or 0),
            web_research_json=json.dumps({
                'status': 'ready',
                'summary': 'Public search was not run for this Kumbu sample record.',
                'claims': [],
                'sample_profile': True,
            }),
            web_research_refreshed_at=now,
            fact_audit_json=json.dumps({
                'status': 'empty',
                'summary': 'Sample profiles are not sent to public search.',
                'checks': [],
                'error': '',
                'boosted': False,
            }),
            bookkeeping_template_json='{}',
            bookkeeping_workspace_entries_json='[]',
            kobo_disconnected_at=now,
            created_at=now - timedelta(days=120 - index),
            updated_at=now - timedelta(days=30),
        )
        db.session.add(cbo)
        db.session.flush()
        for offset, note in enumerate(row['feedback']):
            subscriber = CommunitySubscriber(
                cbo_id=cbo.id,
                phone_number=f's{index + 1:02d}n{offset + 1}',
                status='active',
                signup_source='sample',
                signup_keyword=cbo.sms_keyword or '',
                conversation_state='sample_hold',
                last_checkin_sent_at=now,
            )
            db.session.add(subscriber)
            db.session.flush()
            feedback = CommunityFeedback(
                subscriber_id=subscriber.id,
                cbo_id=cbo.id,
                cycle_type='onboarding',
                delivery_channel='sample',
                questionnaire_version='v1',
                status='completed',
                rating=int(note['rating']),
                anecdote=note['anecdote'],
                raw_transcript='[]',
                completed_at=now - timedelta(days=20 + offset),
            )
            db.session.add(feedback)
        created.append(cbo)
        if (index + 1) % 15 == 0:
            db.session.commit()
            print(f'  saved {index + 1}/{len(rows)}')
    db.session.commit()
    profiles = {
        cbo.id: json.loads(cbo.ai_profile_json)
        for cbo in created
    }
    highlights = ensure_historical_highlights(created, profiles)
    print(f'  feed notes stored: {highlights}')


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--live', action='store_true', help='Required. Writes the sample catalogue to DATABASE_URL.')
    args = parser.parse_args()
    if not args.live:
        raise SystemExit('Pass --live to write the sample catalogue.')

    _silence_paid_side_effects()
    _require_live_database()

    from webapp.sample_profiles import build_sample_cbos

    print('Building 75 sample profiles locally...')
    rows = build_sample_cbos()
    from collections import Counter
    print('Badge mix:', dict(Counter(row['badge'] for row in rows)))

    from webapp import create_app

    app = create_app()
    with app.app_context():
        _detach_alert_listeners()
        if app.config.get('FUNDER_INTEREST_ALERTS', True):
            raise SystemExit('Refusing to seed while funder alert email is on.')
        removed = _delete_existing_samples()
        if removed:
            print(f'Replaced {removed} existing sample profiles.')
        _insert(rows)
        from webapp.models import CBO
        live = CBO.query.filter(CBO.slug.like('kc-sample-%')).count()
        print(f'Sample profiles now stored: {live}')


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
