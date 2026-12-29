from __future__ import annotations

import json
import os
import re
import urllib.request
from datetime import datetime

from .core import PullRequest

# GitHub usernames: alphanumeric or single hyphens, never starting or ending
# with a hyphen, at most 39 characters. Validating before building the search
# query stops query injection such as "victim is:merged".
_USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9]|-(?=[A-Za-z0-9])){0,38}$")

# GitHub search returns at most 1,000 results; page through all of them
# instead of silently stopping at the first 100.
_MAX_PAGES = 10

QUERY = """
query($q:String!,$after:String){search(query:$q,type:ISSUE,first:100,after:$after){
 pageInfo{hasNextPage endCursor}
 nodes{... on PullRequest{
 number title url isDraft createdAt updatedAt additions deletions changedFiles
 mergeable author{login} comments{totalCount} reviewDecision
 repository{nameWithOwner}
 commentsList:comments(first:5){nodes{createdAt author{login}}}
 reviews(first:5){nodes{submittedAt author{login}}}
 commits(last:1){nodes{commit{statusCheckRollup{state}}}}
}}}}
"""

COUNT_QUERY = """
query($merged:String!,$closed:String!){
 merged:search(query:$merged,type:ISSUE,first:1){issueCount}
 closed:search(query:$closed,type:ISSUE,first:1){issueCount}
}
"""


def validate_username(author: str) -> str:
    author = (author or "").strip().lstrip("@")
    if not _USERNAME_RE.match(author):
        raise ValueError(
            f"invalid GitHub username: {author!r} "
            "(letters, numbers and single hyphens only)")
    return author


def _parse_dt(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _first_response(node, author):
    times = []
    for key, field in (("commentsList", "createdAt"), ("reviews", "submittedAt")):
        for item in ((node.get(key) or {}).get("nodes") or []):
            if not item:
                continue
            login = ((item.get("author") or {}).get("login") or "")
            if login.lower() == author.lower() or login.endswith("[bot]"):
                continue
            when = _parse_dt(item.get(field))
            if when:
                times.append(when)
    return min(times) if times else None


def _graphql(token, query, variables):
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body,
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json",
                 "User-Agent": "pr-tracker"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if data.get("errors"):
        raise RuntimeError(data["errors"][0]["message"])
    return data.get("data") or {}


def fetch_counts(author: str, token: str | None = None):
    """Merged and closed-unmerged totals for contributor stats."""
    author = validate_username(author)
    token = token or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("Set GITHUB_TOKEN.")
    data = _graphql(token, COUNT_QUERY, {
        "merged": f"is:pr is:merged author:{author}",
        "closed": f"is:pr is:closed is:unmerged author:{author}"})
    return {"merged": (data.get("merged") or {}).get("issueCount", 0),
            "closed_unmerged": (data.get("closed") or {}).get("issueCount", 0)}


def fetch(author: str, token: str | None = None):
    author = validate_username(author)
    token = token or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError(
            "Set GITHUB_TOKEN. Create a fine-grained token with public "
            "repository read access.")
    prs: list[PullRequest] = []
    seen: set[str] = set()
    after = None
    for _ in range(_MAX_PAGES):
        data = _graphql(token, QUERY,
                        {"q": f"is:pr is:open author:{author}", "after": after})
        search = data.get("search") or {}
        for n in search.get("nodes") or []:
            if not n or n.get("url") in seen:
                continue
            seen.add(n["url"])
            rollup = None
            nodes = ((n.get("commits") or {}).get("nodes")) or []
            if nodes and nodes[0]:
                commit = nodes[0].get("commit") or {}
                rollup = (commit.get("statusCheckRollup") or {}).get("state")
            prs.append(PullRequest(
                n["repository"]["nameWithOwner"], n["number"], n["title"],
                n["url"], _parse_dt(n["updatedAt"]),
                n["isDraft"], n["comments"]["totalCount"],
                n.get("reviewDecision"), rollup,
                author=((n.get("author") or {}).get("login") or author),
                created_at=_parse_dt(n.get("createdAt")),
                first_response_at=_first_response(n, author),
                additions=n.get("additions") or 0,
                deletions=n.get("deletions") or 0,
                changed_files=n.get("changedFiles") or 0,
                mergeable=n.get("mergeable")))
        page = search.get("pageInfo") or {}
        if not page.get("hasNextPage") or not page.get("endCursor"):
            break
        after = page["endCursor"]
    return prs
