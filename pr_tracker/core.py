from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime, timezone

@dataclass
class PullRequest:
    repo: str
    number: int
    title: str
    url: str
    updated_at: datetime
    draft: bool = False
    comments: int = 0
    review_decision: str | None = None
    checks: str | None = None

    @property
    def age_days(self) -> int:
        updated = self.updated_at
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        return max(0, (datetime.now(timezone.utc) - updated).days)

    @property
    def status(self) -> str:
        if self.draft:
            return "draft"
        if self.review_decision == "CHANGES_REQUESTED":
            return "changes-requested"
        if self.checks in {"FAILURE", "ERROR"}:
            return "checks-failing"
        if self.review_decision == "APPROVED" and \
                self.checks not in {"PENDING", "EXPECTED"}:
            # Approved but CI still running is not ready to merge yet.
            return "ready"
        if self.age_days >= 7:
            return "stale"
        if self.comments == 0 and self.age_days >= 3:
            return "no-response"
        return "waiting"

def priority(pr: PullRequest) -> int:
    order = {"changes-requested":0,"checks-failing":1,"ready":2,"stale":3,"no-response":4,"waiting":5,"draft":6}
    return order[pr.status]

def sort_prs(prs):
    return sorted(prs, key=lambda p: (priority(p), -p.age_days))

def summary(prs):
    counts={}
    for pr in prs:
        counts[pr.status]=counts.get(pr.status,0)+1
    return counts
