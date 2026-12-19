import os
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from scripts import contribution_feeds as feeds

NOW = "2026-12-08T12:00:00+00:00"


class FeedTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(tmp.name)

    @patch.object(feeds, "request")
    def test_search_and_policy(self, api):
        issue = dict(repository_url="https://api.github.com/repos/a/b",
                     html_url="https://github.com/a/b/issues/1", labels=[dict(name="Bounty")])
        api.return_value = {"items": [issue, dict(issue, pull_request={})]}
        feeds.candidates("discovery", [], NOW, set())
        self.assertIn("label%3Abounty", api.call_args.args[0])
        path = Path("feeds/discovery.json")
        before = path.read_bytes()
        self.assertTrue(feeds.load_json(path, [])[0]["bounty"])
        feeds.candidates("discovery", ["a/b"], NOW.replace("12:00", "14:00"), set())
        self.assertEqual(before, path.read_bytes())
        issue["repository_url"] = "https://api.github.com/repos/A/B"
        feeds.candidates("discovery", [], NOW, {"a/b"})
        self.assertEqual([], feeds.load_json(path, None))

    @patch.object(feeds, "request", side_effect=TimeoutError)
    def test_failed_scan_preserves_pool(self, api):
        path = Path("feeds/radar.json")
        rows = [dict(repo="a/b", issue_url="u", discovered_at=NOW)]
        feeds.write_json(path, rows)
        feeds.candidates("radar", ["a/b"], NOW, set())
        self.assertEqual(rows, feeds.load_json(path, None))

    @patch.object(feeds, "public_forks", return_value=[("a/b", "2026-12-01T00:00:00Z")])
    @patch.object(feeds, "request")
    def test_release_and_report(self, api, forks):
        release = dict(id=1, tag_name="v1", published_at="2026-12-07T10:00:00Z",
                       html_url="https://github.com/a/b/releases/tag/v1")
        api.return_value = [release, dict(release, draft=True),
                            dict(release, published_at="2026-11-30T10:00:00Z")]
        feeds.releases(NOW)
        feeds.releases(NOW)
        self.assertEqual(len(feeds.load_json(feeds.EVENTS, [])), 1)
        feeds.write_json(Path("data/runs/2026-12-08/12.json"), dict(observed_at=NOW, changed=["a/b"]))
        for source in feeds.SOURCES:
            feeds.write_json(Path(f"feeds/{source}.json"), [
                dict(repo="a/b", discovered_at=NOW, issue_url="u/1", bounty=True, type="bounty")])
        feeds.weekly(date(2026, 12, 14), set())
        report = Path("reports/weekly/2026-12-07.md").read_text()
        self.assertIn("1 transitions", report)
        self.assertIn("1 bounty", report)
        self.assertIn(release["html_url"], report)
