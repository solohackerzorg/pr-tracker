# Changelog

## 1.1.0

- New `--markdown` report export for weekly contributor updates, wikis and
  chat posts. It respects the status, queue and alerts filters, escapes
  pipes and newlines in PR titles, and includes follow-up drafts when
  combined with `--follow-ups`. `--json` and `--markdown` are mutually
  exclusive.
- New `--version` flag.
- Duplicate usernames are deduped case-insensitively in the CLI and the web
  demo, so `alice Alice @alice` fetches once and never double counts.
- Clearer GitHub API errors: rate limits (HTTP 403/429) say so and show the
  retry wait when GitHub provides one, HTTP 401 points at `GITHUB_TOKEN`,
  and malformed or non-JSON responses no longer crash with a traceback.
  Error messages never include the token.
- Malformed search results (missing repository, comments or dates) no
  longer crash the fetch; unusable entries are skipped.
- Web demo: strict username validation matching the CLI (no consecutive
  hyphens), duplicate PRs from shifting search pages removed, a failed
  merged-count lookup now shows `n/a` instead of a misleading 0, and
  accessibility fixes (live-region log, visible focus, reduced motion).

## 1.0.0 - PR Tracker Pro

- Maintainer response estimates: median first-response time per repository
  with the sample size shown, and an honest unknown when there is no data.
- Merge probability heuristic with the factors that moved the score. It is
  an estimate from visible signals, never a prediction or guarantee.
- Stale alerts: watch, stale and critical levels, plus a suggested
  follow-up date.
- Review queue: pull requests waiting on reviewers or a maintainer,
  quietest first.
- Contributor stats: open, merged, closed-unmerged, merge rate, repos,
  alerts, queue size and average merge probability.
- Follow-up draft generator for every status. Drafts are printed or copied
  for review, never posted automatically.
- Team view: several usernames in the CLI and the web demo.
- English only across the CLI, web demo and docs.
- Stylish logo, favicon and social preview identity.
