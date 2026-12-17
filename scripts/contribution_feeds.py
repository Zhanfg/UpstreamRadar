"""Build GitHub contribution feeds and a digest of the last complete UTC week."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import os
from urllib.parse import urlencode

from scripts.discover_github import load_json, request, write_json

FEEDS = Path("feeds")
EVENTS = FEEDS / "releases.json"
SOURCES = ("radar", "discovery")


def read_api(path):
    try:
        return request(path)
    except (OSError, ValueError) as error:
        print(f"::warning::Feed lookup failed for {path}: {error}")
        return None


def search(query):
    params = urlencode(dict(q="is:public is:issue is:open " + query,
                            sort="updated", order="desc", per_page=100))
    return (read_api("/search/issues?" + params) or {}).get("items", [])


def candidates(source, repos, now, blocked):
    path = FEEDS / f"{source}.json"
    pool = {item["issue_url"]: item for item in load_json(path, [])
            if item["repo"].casefold() not in blocked}
    scopes = [f"repo:{repo}" for repo in repos if repo.casefold() not in blocked]
    queries = []
    # Stay below the search query length limit.
    while scopes:
        group = [scopes.pop(0)]
        while scopes and len(" ".join(group + [scopes[0]])) < 185:
            group.append(scopes.pop(0))
        queries.append(" ".join(group) + ' label:"good first issue","help wanted",bug')
    if source == "discovery":
        queries.append('label:bounty,"💰 bounty","bounty available"')
    for query in queries:
        for issue in search(query):
            repo = issue["repository_url"].split("/repos/")[-1]
            if repo.casefold() in blocked or "pull_request" in issue:
                continue
            url = issue["html_url"]
            labels = {label["name"].casefold() for label in issue["labels"]}
            bounty = bool(labels & {"bounty", "💰 bounty", "bounty available"})
            kind = "bounty" if bounty else next(
                (k for k in ("good first issue", "help wanted", "bug") if k in labels), "issue")
            pool[url] = dict(repo=repo, issue_url=url, type=kind, bounty=bounty,
                             discovered_at=pool.get(url, {}).get("discovered_at", now))
    rows = sorted(pool.values(), key=lambda row: row["discovered_at"], reverse=True)
    if rows or path.exists():
        write_json(path, rows[:5000])


def public_forks():
    config = load_json(Path("config/discovery.json"), {})
    org = config.get("destinations", {}).get("github_organization")
    for owner in filter(None, (org, os.getenv("GITHUB_REPOSITORY_OWNER"))):
        page = 1
        while True:
            repos = read_api(f"/users/{owner}/repos?type=owner&per_page=100&page={page}")
            if not repos:
                break
            for repo in repos:
                if repo["fork"] and not repo["private"]:
                    detail = read_api("/repos/" + repo["full_name"]) or {}
                    if detail.get("parent"):
                        yield detail["parent"]["full_name"], repo["created_at"]
            if len(repos) < 100:
                break
            page += 1


def releases(now):
    history = load_json(Path("state/forks_github.json"), [])
    state = Path("state/upstream_releases.json")
    known = load_json(state, {})
    for entry in history:
        if entry.get("status") == "forked":
            known.setdefault(entry["full_name"], entry["created_at"])
    for parent, created in public_forks():
        known.setdefault(parent, created)
    events = load_json(EVENTS, [])
    for repo, since in sorted(known.items()):
        items = read_api(f"/repos/{repo}/releases?per_page=100")
        if items is None:
            continue
        for item in items:
            published = item.get("published_at")
            if item.get("draft") or not published:
                continue
            if instant(published) <= instant(since):
                continue
            events.append(dict(repo=repo, type="release", release_id=item["id"],
                               tag=item["tag_name"], url=item["html_url"],
                               published_at=published, discovered_at=now))
            if instant(published) > instant(known[repo]):
                known[repo] = published
    if known:
        write_json(state, known)
    if events:
        write_json(EVENTS, events)


def instant(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def weekly(today, blocked):
    end = today - timedelta(days=today.weekday())
    start = end - timedelta(days=7)
    path = Path("reports/weekly") / f"{start}.md"
    if path.exists():
        return
    changes = Counter()
    scans = 0
    # Run directories use local dates, so inspect both adjacent days.
    for offset in range(-1, 8):
        folder = Path("data/runs") / str(start + timedelta(days=offset))
        for run in folder.glob("*.json"):
            summary = load_json(run, {})
            if start <= instant(summary["observed_at"]).astimezone(timezone.utc).date() < end:
                scans += 1
                changes.update(summary["changed"])
    issues = {}
    for source in SOURCES:
        for item in load_json(FEEDS / f"{source}.json", []):
            if item["repo"].casefold() in blocked:
                continue
            url = item["issue_url"]
            if url not in issues or item["discovered_at"] < issues[url]["discovered_at"]:
                issues[url] = item
    new = [i for i in issues.values() if str(start) <= i["discovered_at"][:10] < str(end)]
    events = [e for e in load_json(EVENTS, []) if str(start) <= e["discovered_at"][:10] < str(end)]
    if not (scans or new or events):
        return
    lines = [f"# Upstream week of {start} (UTC)", "",
             f"{scans} recorded runs, {sum(changes.values())} transitions across {len(changes)} repositories.",
             "", "## Most changed", ""]
    lines.extend(f"- [{r}](https://github.com/{r}) ({n})" for r, n in changes.most_common(10))
    lines += ["", f"## Releases detected ({len(events)})", ""]
    lines.extend(f"- [{e['repo']} release {e['release_id']}]({e['url']})" for e in events)
    lines += ["", f"## New issues ({len(new)}, {sum(i['bounty'] for i in new)} bounty)", ""]
    for item in sorted(new, key=lambda i: not i["bounty"])[:25]:
        lines.append(f"- [{item['repo']} #{item['issue_url'].split('/')[-1]}]({item['issue_url']}) — {item['type']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", choices=(*SOURCES, "activity"))
    source = parser.parse_args().source
    blocked = {r.casefold() for r in json.loads(Path("config/strict_ai_repositories.json").read_text())}
    now = datetime.now(timezone.utc).replace(microsecond=0)
    if source == "activity":
        releases(now.isoformat())
        weekly(now.date(), blocked)
        return
    if source == "radar":
        manifest = load_json(Path(".radar/manifest.json"), {})
        if not manifest.get("ran"):
            return
        repos = manifest["summary"]["selected"]
    else:
        repos = [r["full_name"] for r in load_json(Path("discovery/github_candidates.json"), [])[:20]]
    candidates(source, repos, now.isoformat(), blocked)


if __name__ == "__main__":
    main()
