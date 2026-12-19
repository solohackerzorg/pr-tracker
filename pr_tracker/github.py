from __future__ import annotations
import json, os, urllib.request
from datetime import datetime
from .core import PullRequest

QUERY = """
query($q:String!){search(query:$q,type:ISSUE,first:100){nodes{... on PullRequest{
 number title url isDraft updatedAt comments{totalCount} reviewDecision
 repository{nameWithOwner}
 commits(last:1){nodes{commit{statusCheckRollup{state}}}}
}}}}
"""

def fetch(author: str, token: str | None = None):
    token = token or os.getenv("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("Set GITHUB_TOKEN. Create a fine-grained token with public repository read access.")
    body=json.dumps({"query":QUERY,"variables":{"q":f"is:pr is:open author:{author}"}}).encode()
    req=urllib.request.Request("https://api.github.com/graphql",data=body,headers={"Authorization":f"Bearer {token}","Content-Type":"application/json","User-Agent":"pr-tracker"})
    with urllib.request.urlopen(req,timeout=30) as r:
        data=json.load(r)
    if data.get("errors"):
        raise RuntimeError(data["errors"][0]["message"])
    prs=[]
    for n in data["data"]["search"]["nodes"]:
        rollup=None
        nodes=n.get("commits",{}).get("nodes",[])
        if nodes:
            rollup=(nodes[0]["commit"].get("statusCheckRollup") or {}).get("state")
        prs.append(PullRequest(n["repository"]["nameWithOwner"],n["number"],n["title"],n["url"],datetime.fromisoformat(n["updatedAt"].replace("Z","+00:00")),n["isDraft"],n["comments"]["totalCount"],n.get("reviewDecision"),rollup))
    return prs
