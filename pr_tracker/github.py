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
 number title url isDraft updatedAt comments{totalCount} reviewDecision
 repository{nameWithOwner}
 commits(last:1){nodes{commit{statusCheckRollup{state}}}}
}}}}
"""


def validate_username(author: str) -> str:
    author = (author or "").strip().lstrip("@")
    if not _USERNAME_RE.match(author):
        raise ValueError(
            f"invalid GitHub username: {author!r} "
            "(letters, numbers and single hyphens only)")
    return author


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
        body = json.dumps({
            "query": QUERY,
            "variables": {"q": f"is:pr is:open author:{author}",
                          "after": after},
        }).encode()
        req = urllib.request.Request(
            "https://api.github.com/graphql", data=body,
            headers={"Authorization": f"Bearer {token}",
                     "Content-Type": "application/json",
                     "User-Agent": "pr-tracker"})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = json.load(r)
        if data.get("errors"):
            raise RuntimeError(data["errors"][0]["message"])
        search = (data.get("data") or {}).get("search") or {}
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
                n["url"],
                datetime.fromisoformat(
                    n["updatedAt"].replace("Z", "+00:00")),
                n["isDraft"], n["comments"]["totalCount"],
                n.get("reviewDecision"), rollup))
        page = search.get("pageInfo") or {}
        if not page.get("hasNextPage") or not page.get("endCursor"):
            break
        after = page["endCursor"]
    return prs
