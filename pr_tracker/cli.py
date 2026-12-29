from __future__ import annotations
import argparse, json, sys, urllib.error
from .core import sort_prs, summary
from .github import fetch

def main(argv=None):
    p=argparse.ArgumentParser(prog="pr-tracker",description="Find stale, blocked and ready GitHub pull requests.")
    p.add_argument("author",help="GitHub username")
    p.add_argument("--json",action="store_true",help="Output JSON")
    p.add_argument("--status",choices=["changes-requested","checks-failing","ready","stale","no-response","waiting","draft"],help="Only show one status, for example stale")
    args=p.parse_args(argv)
    try:
        all_prs=sort_prs(fetch(args.author))
    except (ValueError, RuntimeError, urllib.error.URLError, TimeoutError) as exc:
        print(f"pr-tracker: {exc}",file=sys.stderr)
        return 2
    prs=[x for x in all_prs if x.status==args.status] if args.status else all_prs
    if args.json:
        print(json.dumps([{"repo":x.repo,"number":x.number,"title":x.title,"url":x.url,"status":x.status,"age_days":x.age_days,"comments":x.comments,"draft":x.draft,"review_decision":x.review_decision,"checks":x.checks} for x in prs],indent=2))
        return 0
    print(f"Open PRs for {args.author}: {len(all_prs)}" + (f" (showing {len(prs)} with status {args.status})" if args.status else ""))
    print("Summary:", ", ".join(f"{k}={v}" for k,v in sorted(summary(all_prs).items())) or "none")
    for x in prs:
        print(f"[{x.status:17}] {x.repo}#{x.number} ({x.age_days}d) {x.title}\n  {x.url}")
    return 0

if __name__=="__main__":
    raise SystemExit(main())
