from __future__ import annotations
import argparse, json
from .core import sort_prs, summary
from .github import fetch

def main(argv=None):
    p=argparse.ArgumentParser(prog="pr-tracker",description="Find stale, blocked and ready GitHub pull requests.")
    p.add_argument("author",help="GitHub username")
    p.add_argument("--json",action="store_true",help="Output JSON")
    p.add_argument("--status",help="Only show one status, for example stale")
    args=p.parse_args(argv)
    prs=sort_prs(fetch(args.author))
    if args.status:
        prs=[x for x in prs if x.status==args.status]
    if args.json:
        print(json.dumps([{"repo":x.repo,"number":x.number,"title":x.title,"url":x.url,"status":x.status,"age_days":x.age_days,"comments":x.comments} for x in prs],indent=2))
        return 0
    print(f"Open PRs for {args.author}: {len(prs)}")
    print("Summary:", ", ".join(f"{k}={v}" for k,v in sorted(summary(prs).items())) or "none")
    for x in prs:
        print(f"[{x.status:17}] {x.repo}#{x.number} ({x.age_days}d) {x.title}\n  {x.url}")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
