import pytest

from services.ai.app.main import extract_issues
from services.common.schemas import ExtractionRequest


@pytest.mark.parametrize('body,categories', [
    ('质量很好，物流很快，穿着很舒适。', set()),
    ('做工不错，尺寸合适，拉链很顺畅。', set()),
    ('没有破损，没有色差，快递也不慢。', set()),
    ('质量很好，但是物流太慢了。', {'logistics'}),
    ('物流很快，但是质量不好。', {'quality'}),
    ('穿着很舒适，但是拉链卡住了。', {'quality'}),
    ('质量很好，后来发现质量很差。', {'quality'}),
    ('物流很快，但第二次发货太慢了。', {'logistics'}),
    ('质量不是很好。', {'quality'}),
    ('穿着不舒适。', {'usability'}),
    ('尺码不合适，太小了。', {'mismatch'}),
    ('我没有收到货。', {'logistics'}),
    ('送达太慢了。', {'logistics'}),
    ('拉链拉到一半就卡住，拉不上。', {'quality'}),
    ('物流很慢，质量很差，穿着不舒适。', {'quality', 'logistics', 'usability'}),
])
def test_positive_clauses_do_not_become_problems_or_hide_real_complaints(body, categories):
    result = extract_issues(ExtractionRequest(
        comment_id='chinese-test', product_id='test', body=body))
    assert {issue.category_id for issue in result.issues} == categories
    assert result.has_issue == ('yes' if categories else 'no')
    assert all(issue.evidence_text in body for issue in result.issues)
