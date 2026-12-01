"""Read-only, bounded public Ventry HTTPS observations. No caller-supplied URLs."""
import argparse
import json
import re
import ssl
import sys
import time
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request, build_opener

MAX_BYTES = 2 * 1024 * 1024
TIMEOUT = 10
TARGETS = (
    ("site_health", "https://ventrylab.top/healthz", 200, "health"),
    ("site_revision", "https://ventrylab.top/version.json", 200, "revision"),
    ("license_public_root", "https://license.ventrylab.top/", 404, "status"),
    ("engineering_dashboard", "https://lolokeksu09.github.io/ventry-engineering-architecture/", 200, "dashboard"),
    ("engineering_snapshot", "https://lolokeksu09.github.io/ventry-engineering-architecture/github-snapshot.json", 200, "snapshot"),
    ("site_home", "https://ventrylab.top/", 200, "home"),
    ("site_demo", "https://ventrylab.top/raschet/", 200, "demo"),
)
SITE_TARGETS = tuple(t for t in TARGETS if not t[0].startswith("engineering_"))
ATTEMPTS = 3
RETRY_DELAY = 5
SHA = re.compile(r"[0-9a-f]{40}")
UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def interpret(kind, body):
    if kind == "health":
        if body.strip() != b"ok":
            raise ValueError("unexpected health body")
        return {"health": "ok"}
    if kind in ("home", "demo"):
        marker = {"home": "<title>Ventry", "demo": 'id="book-title"'}[kind]
        if marker not in body.decode("utf-8"):
            raise ValueError("unexpected page")
        return {"page_marker": True}
    if kind == "dashboard":
        if "Эффективность CI" not in body.decode("utf-8"):
            raise ValueError("CI panel marker missing")
        return {"ci_panel_marker": True}
    value = json.loads(body)
    if not isinstance(value, dict):
        raise ValueError("expected object")
    if kind == "revision":
        commit = value.get("commit")
        if not isinstance(commit, str) or not SHA.fullmatch(commit):
            raise ValueError("invalid revision")
        return {"commit": commit}
    if kind == "snapshot":
        collected = value.get("collected_at")
        summary = value.get("summary")
        if not isinstance(collected, str) or not UTC.fullmatch(collected):
            raise ValueError("invalid collection time")
        datetime.strptime(collected, "%Y-%m-%dT%H:%M:%SZ")
        keys = ("total", "available", "archived", "unverified")
        if not isinstance(summary, dict) or any(type(summary.get(k)) is not int or not 0 <= summary[k] <= 200 for k in keys):
            raise ValueError("invalid summary")
        if summary["total"] != sum(summary[k] for k in keys[1:]):
            raise ValueError("inconsistent summary")
        return {"collected_at": collected, **{k: summary[k] for k in keys}}
    raise ValueError("unknown parser")

def observe(target, opener):
    name, url, expected, kind = target
    row = {"target": name, "url": url, "expected_status": expected, "result": "FAIL"}
    req = Request(url, method="GET", headers={"User-Agent": "Ventry-Public-HTTPS-Check/1", "Accept-Encoding": "identity"})
    try:
        try:
            response = opener.open(req, timeout=TIMEOUT)
        except HTTPError as exc:
            response = exc
        with response:
            row["http_status"] = response.code
            if response.code != expected:
                row["error"] = "unexpected_status"
                return row
            if kind != "status":
                body = response.read(MAX_BYTES + 1)
                if len(body) > MAX_BYTES:
                    row["error"] = "response_too_large"
                    return row
                row.update(interpret(kind, body))
            row["result"] = "PASS"
    except (URLError, OSError, TimeoutError, ValueError, UnicodeError):
        # Do not log raw response content, exceptions, headers or credentials.
        row["error"] = "transport_or_content_invalid"
    return row

def observe_with_retry(targets, opener, *, probe=observe, pause=time.sleep):
    # Retry only failed endpoints; a recovered response is explicitly distinguishable
    # from a first-attempt success. Keep original order and never log raw content.
    rows = [None] * len(targets)
    pending = list(range(len(targets)))
    for attempt in range(1, ATTEMPTS + 1):
        for index in pending:
            row = probe(targets[index], opener)
            row["attempts"] = attempt
            rows[index] = row
        pending = [index for index in pending if rows[index]["result"] != "PASS"]
        if not pending or attempt == ATTEMPTS:
            break
        pause(RETRY_DELAY)
    return rows

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-only", action="store_true", help="fixed site and license-root checks only")
    args = parser.parse_args()
    opener = build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(context=ssl.create_default_context()))
    rows = observe_with_retry(SITE_TARGETS if args.site_only else TARGETS, opener)
    report = {"observed_at": datetime.now(timezone.utc).isoformat(), "checks": rows}
    print(json.dumps(report, ensure_ascii=False))
    good = sum(r["result"] == "PASS" for r in rows)
    print(f"VENTRY_PUBLIC_HTTPS={good}/{len(rows)}")
    return 0 if good == len(rows) else 1

if __name__ == "__main__":
    sys.exit(main())
