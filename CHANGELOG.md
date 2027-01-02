# Changelog

## 1.3.0

- New `--repo` filter: `--repo owner/repo` shows only pull requests in
  that repository, repeat it for several repositories, or pass a bare
  repo name to match any owner. Matching is case-insensitive and it
  combines with `--status`, `--queue`, `--alerts`, `--json`,
  `--markdown` and `--csv`. Summary counts still cover all open pull
  requests, like the other filters.
- Bidi spoofing fixed: Unicode direction overrides, isolates, line
  separators and stray BOM characters in titles, repo names and API
  messages are stripped before printing, exporting or rendering in the
  web demo, so external text cannot visually reorder a line.
- CSV formula guard widened: a leading BOM can no longer hide a formula
  character, and cells starting with `|` (a DDE command in some
  spreadsheet apps) are neutralised like `=`, `+`, `-` and `@`.
- Follow-up drafts no longer ping people named in a PR title: `@` in the
  title is neutralised in the CLI draft, the Markdown report and the web
  demo copy button. Markdown drafts also escape heading, quote, list
  and emphasis characters, so a multi-line title cannot inject report
  structure.
- Malformed API numbers cannot crash or corrupt the fetch: `Infinity`
  and `NaN` values coerce to 0, negative counts clamp to 0, an oversized
  API response is rejected cleanly instead of exhausting memory, and a
  pagination cursor that stops advancing ends the fetch instead of
  refetching the same page.
- A suggested follow-up date is never in the past; an overdue follow-up
  is due today.
- Web demo: PR numbers and comment counts from the API are coerced and
  escaped before rendering, an unknown merged total shows `n/a` in the
  merged group instead of the literal text `null`, recently merged PRs
  are no longer hidden when there are no open PRs, a missing
  `total_count` no longer truncates the scan at the first page, and long
  repository names wrap on small screens.
- `--follow-ups` combined with `--csv` now warns on stderr instead of
  being silently ignored; stdout stays pure CSV.

## 1.2.0

- New `--csv` export for spreadsheets and weekly tracking. It respects the
  status, queue and alerts filters, uses proper CSV quoting, and guards
  against spreadsheet formula injection: cells starting with `=`, `+`, `-`
  or `@` (a crafted PR title, repo or author) are prefixed with a single
  quote so they open as text, never as a formula. `--csv`, `--json` and
  `--markdown` are mutually exclusive.
- Approved pull requests with merge conflicts are no longer classified as
  `ready`. They get their own `conflicting` status (filter with
  `--status conflicting`), leave the review queue, raise a stale alert,
  and their follow-up draft talks about rebasing instead of merging.
- Terminal escape injection fixed: ANSI/OSC escape sequences and control
  characters in PR titles, repo names, URLs, authors and API error
  messages are stripped before printing, so a crafted title cannot spoof
  or recolour your terminal.
- Markdown export hardening: backslashes are escaped before pipes, HTML
  in titles is escaped, follow-up drafts are escaped, and only http(s)
  URLs become links with link-breaking characters percent-encoded.
- Malformed API payloads no longer crash the fetch: non-object nodes,
  string numbers and counts, and wrong-typed fields are coerced or
  skipped.
- Web demo: only https github.com URLs become clickable links (no
  `javascript:` hrefs), invalid dates no longer show `NaNd`, bot and
  author approvals no longer count towards `ready`, and a missing merged
  total shows as unknown instead of 0. Honest-limits copy now notes that
  merge conflicts are CLI-only.
- `--stats` is no longer fetched (and wasted) under `--markdown` or
  `--csv`, and piping output into `head` exits quietly instead of
  dumping a BrokenPipeError traceback.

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
