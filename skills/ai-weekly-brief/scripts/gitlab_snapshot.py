#!/usr/bin/env python3
"""Sample public AI projects on GitLab.com and emit reusable snapshot JSON."""

import argparse
from datetime import datetime, timedelta, timezone
from email.parser import HeaderParser
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlencode, urlsplit


API = "https://gitlab.com/api/v4/projects"
DEFAULT_SELECTORS = (("topic", "artificial-intelligence"), ("topic", "llm"), ("search", "ai agent"))
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_HEADER_BYTES = 256 * 1024


class HTTPStatusError(Exception):
    def __init__(self, status):
        self.status = status
        super().__init__(f"HTTP {status}")


def utc_now():
    return datetime.now(timezone.utc)


def timestamp(moment):
    return moment.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def utc_time(value):
    if not isinstance(value, str):
        raise ValueError("Missing timestamp")
    moment = datetime.fromisoformat(value.removesuffix("Z") + "+00:00" if value.endswith("Z") else value)
    if moment.tzinfo is None:
        raise ValueError("Timestamp must include a time zone")
    return moment.astimezone(timezone.utc)


def fetch_page(url, timeout, per_page):
    with TemporaryDirectory() as directory:
        headers_path = Path(directory) / "headers"
        body_path = Path(directory) / "body"
        result = subprocess.run(
            ["curl", "-q", "--silent", "--proto", "=https", "--max-redirs", "0",
             "--max-time", str(timeout), "--max-filesize", str(MAX_RESPONSE_BYTES),
             "--header", "Accept: application/json", "--user-agent", "ai-weekly-public-snapshot/1.0",
             "--dump-header", str(headers_path), "--output", str(body_path), "--write-out", "%{http_code}",
             "--", url],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=timeout + 1,
        )
        status = int(result.stdout or b"0")
        if status and status != 200:
            raise HTTPStatusError(status)
        if result.returncode:
            raise subprocess.CalledProcessError(result.returncode, "curl")
        if status != 200:
            raise ValueError("Missing HTTP status")
        with headers_path.open("rb") as headers_file:
            headers_raw = headers_file.read(MAX_HEADER_BYTES + 1)
        with body_path.open("rb") as body_file:
            body_raw = body_file.read(MAX_RESPONSE_BYTES + 1)
    if len(headers_raw) > MAX_HEADER_BYTES or len(body_raw) > MAX_RESPONSE_BYTES:
        raise ValueError("Response exceeds byte limit")
    projects = json.loads(body_raw)
    if not isinstance(projects, list) or len(projects) > per_page:
        raise ValueError("Expected a bounded list of projects")
    # The dump may begin with proxy or informational responses; count only the final page headers.
    blocks = re.split(r"\r?\n\r?\n", headers_raw.decode("iso-8859-1"))
    final_block = next((block for block in reversed(blocks) if block.startswith("HTTP/")), "")
    headers = HeaderParser().parsestr(final_block.partition("\n")[2])
    next_page = headers.get("X-Next-Page")
    links = ",".join(headers.get_all("Link", []))
    capped = bool(next_page or re.search(r'\brel\s*=\s*"?next(?:["\s;,]|$)', links))
    if next_page is None and len(projects) == per_page:
        capped = True
    return projects, capped


def project_counts(project):
    if not isinstance(project, dict) or type(project.get("id")) is not int or project["id"] <= 0:
        raise ValueError("Expected a positive GitLab project ID")
    for field in ("star_count", "forks_count"):
        if type(project.get(field)) is not int or project[field] < 0:
            raise ValueError(f"Missing or invalid {field}")
    return {field: project[field] for field in ("id", "star_count", "forks_count")}


def project_record(project, activity_window=None):
    result = project_counts(project)
    if project.get("visibility", "public") != "public" or project.get("archived") is True:
        raise ValueError("Expected a public non-archived project")
    url = project.get("web_url")
    parts = urlsplit(url) if isinstance(url, str) else None
    if parts is None or parts.scheme != "https" or parts.netloc != "gitlab.com" or not parts.path.strip("/"):
        raise ValueError("Expected a GitLab.com project URL")
    last_activity = utc_time(project.get("last_activity_at"))
    if activity_window and not activity_window[0] <= last_activity <= activity_window[1]:
        raise ValueError("Activity outside queried window")
    for field in ("name", "path_with_namespace", "description", "created_at", "topics"):
        if field in project:
            result[field] = project[field]
    return {**result, "web_url": url, "last_activity_at": timestamp(last_activity)}


def read_previous(path):
    previous = json.loads(path.read_text(encoding="utf-8"))
    if (not isinstance(previous, dict) or previous.get("schema_version") != 1
            or previous.get("api") != API or not isinstance(previous.get("projects"), list)):
        raise ValueError("Expected a previous GitLab.com snapshot from this tool")
    projects = {}
    for record in previous["projects"]:
        project = project_counts(record)
        project["observed_at"] = timestamp(utc_time(record.get("observed_at")))
        if project["id"] in projects:
            raise ValueError("Previous snapshot contains a duplicate project ID")
        projects[project["id"]] = project
    return previous, projects


def compare(project, baseline):
    if baseline is None:
        return "no_baseline", None
    prior = baseline.get(project["id"])
    if prior is None:
        return "not_observed_in_baseline", None
    interval = utc_time(project["observed_at"]) - utc_time(prior["observed_at"])
    if interval <= timedelta():
        return "non_increasing_time", None
    return "compared", {
        "start": prior["observed_at"], "end": project["observed_at"],
        "elapsed_seconds": interval.total_seconds(), "exact_seven_days": interval == timedelta(days=7),
        "previous_star_count": prior["star_count"], "previous_forks_count": prior["forks_count"],
        "stars_net": project["star_count"] - prior["star_count"],
        "forks_net": project["forks_count"] - prior["forks_count"],
    }


def collect(selectors, activity_days=7, per_page=25, timeout=6, previous=None):
    previous_snapshot, baseline = (None, None) if previous is None else previous
    started = utc_now()
    activity_until = started.replace(microsecond=0)
    activity_since = activity_until - timedelta(days=activity_days)
    projects, requests = {}, []
    stopped = None
    for selector, value in selectors:
        for order in ("star_count", "last_activity_at"):
            query = {"visibility": "public", "active": "true", selector: value,
                     "order_by": order, "sort": "desc", "per_page": per_page, "page": 1}
            window = None
            if order == "last_activity_at":
                window = (activity_since, activity_until)
                query.update(last_activity_after=timestamp(activity_since), last_activity_before=timestamp(activity_until))
            request = {"id": len(requests) + 1, "url": f"{API}?{urlencode(query)}", "order_by": order}
            requests.append(request)
            if stopped is not None:
                request.update(status="not_attempted", reason=stopped)
                continue
            try:
                page, capped = fetch_page(request["url"], timeout, per_page)
            except HTTPStatusError as error:
                request.update(status="error", http_status=error.status, observed_at=timestamp(utc_now()))
                if error.status in (401, 403, 429):
                    stopped = f"HTTP {error.status} stopped the remaining requests"
                continue
            except (OSError, subprocess.SubprocessError, ValueError) as error:
                request.update(status="error", error_type=type(error).__name__, observed_at=timestamp(utc_now()))
                if isinstance(error, subprocess.CalledProcessError):
                    request["curl_exit_code"] = error.returncode
                continue
            observed = timestamp(utc_now())
            rejected = 0
            for raw in page:
                try:
                    project = project_record(raw, window)
                except ValueError:
                    rejected += 1
                    continue
                project_id = project["id"]
                matches = projects.get(project_id, {}).get("request_ids", [])
                projects[project_id] = {**project, "observed_at": observed, "request_ids": matches + [request["id"]]}
            request.update(status="partial" if capped or rejected else "ok" if page else "empty",
                           observed_at=observed, returned=len(page), rejected=rejected, page_capped=capped)
    finished = utc_now()
    if not any("returned" in request for request in requests):
        status = "failed"
    elif any(request["status"] not in ("ok", "empty") for request in requests):
        status = "partial"
    else:
        status = "complete" if projects else "empty"
    records = sorted(projects.values(), key=lambda project: project["id"])
    for project in records:
        project["growth_status"], project["growth"] = compare(project, baseline)
    return {
        "schema_version": 1, "api": API, "scope": "bounded_public_project_sample", "status": status,
        "started_at": timestamp(started), "finished_at": timestamp(finished),
        "activity_since": timestamp(activity_since), "activity_until": timestamp(activity_until),
        "baseline": None if previous_snapshot is None else {
            key: previous_snapshot.get(key) for key in ("started_at", "finished_at", "status")
        },
        "requests": requests, "projects": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog="Requires curl on PATH.")
    parser.add_argument("--previous", type=Path, help="Earlier JSON snapshot; omit on the first run")
    parser.add_argument("--topic", action="append", default=[], help="Topic for discovery; repeatable")
    parser.add_argument("--search", action="append", default=[], help="Search term for discovery; repeatable")
    parser.add_argument("--activity-days", type=int, default=7, choices=range(1, 31), metavar="1-30")
    parser.add_argument("--per-page", type=int, default=25, choices=range(1, 51), metavar="1-50")
    parser.add_argument("--timeout", type=int, default=6, choices=range(1, 11), metavar="1-10")
    args = parser.parse_args()
    selectors = tuple(dict.fromkeys((key, term.strip()) for key in ("topic", "search") for term in getattr(args, key)))
    if len(selectors) > 4 or any(not 1 <= len(term) <= 80 for _, term in selectors):
        parser.error("Provide up to four topics/search terms, each 1-80 characters long")
    try:
        previous = read_previous(args.previous) if args.previous else None
    except (OSError, ValueError) as error:
        parser.error(str(error))
    snapshot = collect(selectors or DEFAULT_SELECTORS, args.activity_days, args.per_page, args.timeout, previous)
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))
    return 1 if snapshot["status"] == "failed" else 0


if __name__ == "__main__":
    raise SystemExit(main())
