from datetime import datetime, timedelta, timezone
from pr_tracker.core import PullRequest, sort_prs, summary

def make(days=0, **kw):
    return PullRequest("a/b",1,"Fix","https://example.com",datetime.now(timezone.utc)-timedelta(days=days),**kw)

def test_statuses():
    assert make(8).status=="stale"
    assert make(3).status=="no-response"
    assert make(review_decision="CHANGES_REQUESTED").status=="changes-requested"
    assert make(checks="FAILURE").status=="checks-failing"
    assert make(review_decision="APPROVED").status=="ready"
    assert make(draft=True).status=="draft"

def test_sort_and_summary():
    prs=[make(8),make(review_decision="CHANGES_REQUESTED")]
    assert sort_prs(prs)[0].status=="changes-requested"
    assert summary(prs)=={"stale":1,"changes-requested":1}
