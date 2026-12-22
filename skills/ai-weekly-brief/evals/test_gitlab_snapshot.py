from datetime import datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
from subprocess import CompletedProcess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit


script = Path(__file__).resolve().parents[1] / "scripts/gitlab_snapshot.py"
spec = spec_from_file_location("gitlab_snapshot", script)
snapshot = module_from_spec(spec)
spec.loader.exec_module(snapshot)

START = datetime(2026, 11, 14, 12, tzinfo=timezone.utc)
SELECTORS = [("topic", "llm")]


def project(project_id, stars, forks, activity, slug="demo"):
    return {
        "id": project_id, "star_count": stars, "forks_count": forks,
        "web_url": f"https://gitlab.com/sample/{slug}",
        "last_activity_at": activity, "visibility": "public", "archived": False,
    }


class GitLabSnapshotTests(unittest.TestCase):
    def sample(self, when, pages, **kwargs):
        with patch.object(snapshot, "utc_now", return_value=when), \
                patch.object(snapshot, "fetch_page", side_effect=pages):
            return snapshot.collect(SELECTORS, **kwargs)

    def test_star_sampling_does_not_require_recent_activity(self):
        old = project(1, 10, 2, "2026-10-01T08:00:00Z")
        recent = project(2, 2, 0, "2026-11-12T08:00:00Z")
        result = self.sample(START, [([old, recent], False), ([recent], False)])
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["started_at"], "2026-11-14T12:00:00Z")
        star_request, activity_request = (parse_qs(urlsplit(row["url"]).query) for row in result["requests"])
        self.assertNotIn("last_activity_after", star_request)
        self.assertNotIn("last_activity_before", star_request)
        self.assertEqual(activity_request["last_activity_after"], ["2026-11-07T12:00:00Z"])
        self.assertEqual(activity_request["last_activity_before"], ["2026-11-14T12:00:00Z"])
        self.assertEqual([row["request_ids"] for row in result["projects"]], [[1], [1, 2]])
        self.assertTrue(all(row["growth_status"] == "no_baseline" and row["growth"] is None
                            for row in result["projects"]))

    def test_previous_snapshot_uses_id_and_the_observed_interval(self):
        old = project(1, 10, 2, "2026-10-01T08:00:00Z")
        prior_sample = self.sample(START, [([old], False), ([], False)])
        with TemporaryDirectory() as directory:
            path = Path(directory) / "prior.json"
            path.write_text(json.dumps(prior_sample), encoding="utf-8")
            prior = snapshot.read_previous(path)
        changed = project(1, 13, 1, "2026-10-01T08:00:00Z", slug="renamed")
        untracked = project(3, 30, 4, "2026-11-18T08:00:00Z")
        for seconds, exact in ((604800, True), (604801, False)):
            with self.subTest(seconds=seconds):
                result = self.sample(START + timedelta(seconds=seconds),
                                     [([untracked, changed], False), ([untracked], False)], previous=prior)
                matched, new = result["projects"]
                self.assertEqual(matched["growth_status"], "compared")
                self.assertIn("renamed", matched["web_url"])
                self.assertEqual(matched["growth"]["start"], "2026-11-14T12:00:00Z")
                self.assertEqual(matched["growth"]["end"], matched["observed_at"])
                self.assertEqual(matched["growth"]["elapsed_seconds"], seconds)
                self.assertEqual(matched["growth"]["exact_seven_days"], exact)
                self.assertEqual(matched["growth"]["stars_net"], 3)
                self.assertEqual(matched["growth"]["forks_net"], -1)
                self.assertEqual(new["growth_status"], "not_observed_in_baseline")
                self.assertIsNone(new["growth"])

    def test_empty_and_capped_coverage_remain_distinct(self):
        empty = self.sample(START, [([], False), ([], False)])
        self.assertEqual(empty["status"], "empty")
        self.assertEqual([row["status"] for row in empty["requests"]], ["empty", "empty"])
        old = project(1, 10, 2, "2026-10-01T08:00:00Z")
        capped = self.sample(START, [([old], True), ([], False)])
        self.assertEqual(capped["status"], "partial")
        self.assertTrue(capped["requests"][0]["page_capped"])
        self.assertEqual(capped["requests"][0]["returned"], 1)

    def test_rate_limit_stops_further_requests_and_does_not_look_empty(self):
        with patch.object(snapshot.subprocess, "run", return_value=CompletedProcess("curl", 0, stdout=b"429")) as run:
            result = snapshot.collect(SELECTORS)
        run.assert_called_once()
        self.assertEqual(result["status"], "failed")
        self.assertEqual([row["status"] for row in result["requests"]], ["error", "not_attempted"])
        self.assertEqual(result["requests"][0]["http_status"], 429)

    def test_curl_uses_final_response_headers_and_bounds_the_request(self):
        old = project(1, 10, 2, "2026-10-01T08:00:00Z")
        for page_headers, capped in ((b"X-Next-Page: \r\n", False),
                                     (b'Link: <https://gitlab.com/api/v4/projects?page=2>; rel="next"\r\n', True)):
            with self.subTest(capped=capped):
                def run(argv, *, stdout, stderr, timeout):
                    self.assertEqual(argv[:2], ["curl", "-q"])
                    self.assertNotIn("--insecure", argv)
                    self.assertNotIn("-k", argv)
                    self.assertEqual(timeout, 7)
                    self.assertEqual(argv[argv.index("--max-time") + 1], "6")
                    self.assertEqual(argv[argv.index("--max-filesize") + 1], str(snapshot.MAX_RESPONSE_BYTES))
                    Path(argv[argv.index("--dump-header") + 1]).write_bytes(
                        b"HTTP/1.1 200 Connection established\r\nX-Next-Page: 99\r\n\r\n"
                        b"HTTP/2 200\r\n" + page_headers + b"\r\n"
                    )
                    Path(argv[argv.index("--output") + 1]).write_text(json.dumps([old]), encoding="utf-8")
                    return CompletedProcess(argv, 0, stdout=b"200")

                with patch.object(snapshot.subprocess, "run", side_effect=run):
                    self.assertEqual(snapshot.fetch_page(snapshot.API, 6, 1), ([old], capped))


if __name__ == "__main__":
    unittest.main()
