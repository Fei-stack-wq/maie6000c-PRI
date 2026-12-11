"""Regressions for legacy repair and restored-batch review operations."""
import os
import uuid

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import StaticPool

from services.common.db import Base
from services.common.models import AnalysisRun, Comment, CommentIssue, IngestionBatch, Issue, utcnow


@pytest.fixture(params=['sqlite', 'postgresql'])
def engine(request):
    if request.param == 'sqlite':
        instance = create_engine('sqlite://', connect_args={'check_same_thread': False},
                                 poolclass=StaticPool)
        Base.metadata.create_all(instance)
        yield instance
        instance.dispose()
        return
    url = os.getenv('WORKER_TEST_DATABASE_URL')
    if not url:
        pytest.skip('WORKER_TEST_DATABASE_URL required for PostgreSQL regression')
    parsed = make_url(url)
    assert parsed.get_backend_name() == 'postgresql' and parsed.database.endswith('_test')
    schema = 'regression_' + uuid.uuid4().hex
    admin = create_engine(url)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    instance = create_engine(url, connect_args={'options': f'-csearch_path={schema}'})
    Base.metadata.create_all(instance)
    try:
        yield instance
    finally:
        instance.dispose()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


@pytest.mark.parametrize('archived_target', [False, True])
def test_legacy_repair_deduplicates_memberships_without_losing_history(
    new_job, session_factory, archived_target,
):
    from scripts.regroup_legacy import repair

    _, comment_id, batch_id = new_job(body='The shoes are too big.')
    _, other_id, _ = new_job(body='These shoes are too big.', batch_id=batch_id)
    with session_factory() as db:
        db.get(IngestionBatch, batch_id).grouping_policy_version = 0
        comments = [db.get(Comment, key) for key in [comment_id, other_id]]
        runs = []
        for comment in comments:
            run = AnalysisRun(comment_id=comment.id, input_hash=comment.content_hash,
                              status='succeeded', model_version='test', prompt_version='test',
                              output_json={'issues': [dict(category_id=cat, description='too big',
                                                         evidence_text=comment.body)
                                                      for cat in ['quality', 'other']]})
            db.add(run)
            db.flush()
            runs.append(run)
        groups = []
        for category in ['quality', 'other']:
            group = Issue(batch_id=batch_id, platform=comments[0].platform,
                          shop_id=comments[0].shop_id, product_id=comments[0].product_id,
                          category_id=category, title='too big')
            db.add(group)
            db.flush()
            groups.append(group)
        target_link = CommentIssue(comment_id=comment_id, issue_id=groups[0].id,
                                   analysis_run_id=runs[0].id, evidence_text=comments[0].body,
                                   superseded_at=utcnow() if archived_target else None)
        source_link = CommentIssue(comment_id=comment_id, issue_id=groups[1].id,
                                   analysis_run_id=runs[0].id, evidence_text=comments[0].body)
        db.add_all([target_link, source_link])
        if archived_target:
            db.add(CommentIssue(comment_id=other_id, issue_id=groups[0].id,
                                analysis_run_id=runs[1].id, evidence_text=comments[1].body))
        db.commit()
        repair(db)
        current = list(db.scalars(select(CommentIssue).where(
            CommentIssue.comment_id == comment_id, CommentIssue.superseded_at.is_(None))))
        assert len(current) == 1
        assert current[0].issue_id == groups[0].id
        assert groups[0].category_id == 'mismatch'
        assert source_link.superseded_at is not None
        assert db.get(CommentIssue, source_link.id) is not None
        assert groups[1].merged_into_id == groups[0].id
        assert db.query(AnalysisRun).count() == 2
        assert db.get(IngestionBatch, batch_id).grouping_policy_version == 2
        assert repair(db) == 0


@pytest.mark.parametrize('operation', ['follow_up', 'split'])
def test_restored_group_with_hidden_cancelled_member_remains_operable(
    client, issue_candidate, issue_payload, new_job, session_factory, operation,
    structure_payload, review_candidate,
):
    import hashlib
    from services.common.models import Job

    original, _ = issue_candidate()
    batch_id, issue_id = original['comment']['batch_id'], original['issue']['id']
    second = review_candidate()
    assert second['issue']['id'] == issue_id
    job_id, comment_id, _ = new_job(body='售后没有回复', batch_id=batch_id)
    with session_factory() as db:
        comment = db.get(Comment, comment_id)
        comment.analysis_status = 'failed'
        db.get(Job, job_id).status = 'failed'
        hidden_link = CommentIssue(comment_id=comment_id, issue_id=issue_id, origin='human',
            status='accepted', evidence_text=comment.body, evidence_start=0,
            evidence_end=len(comment.body), evidence_verified=True,
            evidence_body_hash=hashlib.sha256(comment.body.encode()).hexdigest())
        db.add(hidden_link)
        db.commit()
        hidden_id = hidden_link.id
    url = f'/review-issues/{issue_id}'
    item = client.get(url).json()
    assert client.post(f'/issues/{issue_id}/actions', json=issue_payload(item)).status_code == 200
    assert client.post(f'/review-batches/{batch_id}/trash').status_code == 200
    assert client.post(f'/review-batches/{batch_id}/restore').status_code == 200
    fresh = client.get(url).json()
    if operation == 'follow_up':
        for _ in range(2):
            fresh = client.get(url).json()
            response = client.post(f'/issues/{issue_id}/actions',
                                   json=issue_payload(fresh, 'follow_up'))
            assert response.status_code == 200, response.text
    else:
        response = client.post(f'/issues/{issue_id}/split',
            json=structure_payload(fresh, ids=[original['link']['id']]))
        assert response.status_code == 200, response.text
    with session_factory() as db:
        assert db.get(Comment, comment_id).analysis_status == 'cancelled'
        assert db.get(CommentIssue, hidden_id).origin == 'human'
        assert db.get(CommentIssue, hidden_id).status == 'accepted'
    visible = client.get('/comments', params={'batch_id': batch_id}).json()
    assert comment_id not in [row['id'] for row in visible]
