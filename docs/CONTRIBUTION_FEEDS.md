# Consuming upstream feeds

Run `python -m scripts.contribution_feeds SOURCE` from the repository root with
`UPSTREAMRADAR_PAT` set to a read token. Each workflow owns separate files.
Treat missing feeds as empty until the first match.

* `radar` searches the current collector manifest's selected repositories for
  open bugs, help wanted and good first issues after the adaptive gate passes.
* `discovery` searches the top 20 registry entries plus a global bounty query.
  Each search reads up to 100 recently updated public issues.
* Merge `feeds/radar.json` and `feeds/discovery.json` by `issue_url`. Each JSON
  array retains up to 5,000 discoveries with `repo`, `issue_url`, `type`,
  `bounty` and first observed UTC `discovered_at`. Prefer bounty matches and the
  earliest timestamp. Recheck availability, payment terms and contribution
  policy before acting. These are historical leads, not confirmed payouts.
* `config/strict_ai_repositories.json` excludes owner/repo names case-insensitively
  on each refresh, including retained entries. Initial policy references are
  [Ghostty](https://github.com/ghostty-org/ghostty/blob/main/AI_POLICY.md)
  and [QEMU](https://www.qemu.org/docs/master/devel/llm-usage.html).
* `activity` reads successful fork history and public forks of the configured
  organization and GITHUB_REPOSITORY_OWNER. It checks up to 100 releases per
  upstream after fork creation, including prereleases. Publication checkpoints
  in `state/upstream_releases.json` survive history rotation. Read
  `feeds/releases.json` by repo and release_id. Failed requests log warnings
  and leave the affected checkpoint intact.
* The first activity run after Monday 00:00 UTC with evidence writes
  `reports/weekly/YYYY-MM-DD.md` for the preceding Monday through Sunday.
  Counts reflect committed radar runs and discoveries recorded during that week.
  Empty weeks are skipped.
