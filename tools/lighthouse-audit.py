#!/usr/bin/env python3
"""Lighthouse lab evidence: complete page coverage and same-runner baseline.

No public telemetry, no production requests. Mobile performance budgets use
three independent Lighthouse observations; accessibility checks remain strict.
"""
import argparse
from contextlib import contextmanager
import json
import math
from statistics import median
from pathlib import Path
import subprocess
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
ORIGIN = "http://127.0.0.1:18765"
GROUPS = {
    "mobile-core": ("/", "/projects/raschet/", "/raschet/", "/docs/", "/support/", "/contact/"),
    "mobile-resources": ("/about/", "/approach/", "/projects/", "/releases/", "/legal/", "/privacy/", "/status/", "/explore/"),
    "desktop-core": ("/", "/projects/raschet/", "/raschet/"),
}
CORE = {"/", "/projects/raschet/", "/raschet/", "/docs/", "/contact/"}
METRICS = ("first-contentful-paint", "largest-contentful-paint", "cumulative-layout-shift", "total-blocking-time", "speed-index")
PERFORMANCE_LIMITS = {"performance": .95, "largest-contentful-paint": 2500, "cumulative-layout-shift": .1}
PERFORMANCE_SAMPLES = 3


def performance_budget(samples):
    """Fail closed on invalid observations; use a fixed sample count to reduce noise."""
    if len(samples) != PERFORMANCE_SAMPLES:
        raise ValueError("Expected three independent performance samples")
    route = samples[0]["route"]
    if any(s["route"] != route for s in samples):
        raise ValueError("Mixed routes in performance samples")
    values = {}
    failures = []
    for key, limit in PERFORMANCE_LIMITS.items():
        readings = [s.get("scores" if key == "performance" else "metrics", {}).get(key) for s in samples]
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0 or (key == "performance" and v > 1) for v in readings):
            failures.append({"metric": key, "reason": "missing_or_invalid", "limit": limit})
            continue
        value = median(readings)
        values[key] = {"samples": readings, "median": value, "limit": limit}
        if (value < limit if key == "performance" else value > limit):
            failures.append({"metric": key, "median": value, "limit": limit})
    return {"route": route, "values": values, "failures": failures}

def compare_performance(baseline, candidate):
    """Report same-runner medians; deltas are candidate minus baseline, not field data."""
    before = performance_budget(baseline)
    after = performance_budget(candidate)
    if before["route"] != after["route"]:
        raise ValueError("Mixed comparison routes")
    metrics = {}
    for key in PERFORMANCE_LIMITS:
        left = before["values"].get(key, {}).get("median")
        right = after["values"].get(key, {}).get("median")
        metrics[key] = {"baseline":left, "candidate":right,
                        "delta":None if left is None or right is None else right-left}
    return {"route":before["route"], "metrics":metrics}


@contextmanager
def preview(root):
    process = subprocess.Popen(["python3", str(root/"tests/serve-preview.py")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            if process.poll() is not None:
                raise RuntimeError("Preview exited before readiness")
            try:
                with urlopen(ORIGIN+"/healthz", timeout=1) as response:
                    if response.status == 200 and response.read().strip() == b"ok":
                        break
            except OSError:
                time.sleep(.25)
        else:
            raise RuntimeError("Preview did not become ready")
        yield
    finally:
        process.terminate()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

def scan(route, desktop, output, full):
    name = route.strip("/").replace("/", "-") or "home"
    report = output/(name+".json")
    categories = "performance,accessibility,best-practices,seo" if full else "accessibility,seo"
    command = ["lighthouse", ORIGIN+route, "--quiet", "--output=json",
               "--output-path="+str(report), "--only-categories="+categories,
               "--chrome-flags=--headless --no-sandbox --disable-dev-shm-usage"]
    if desktop:
        command.append("--preset=desktop")
    subprocess.run(command, check=True, timeout=180)
    data = json.loads(report.read_text(encoding="utf-8"))
    if data.get("runtimeError"):
        raise RuntimeError(f"Lighthouse runtime error on {route}: {data['runtimeError']}")
    if not data.get("categories") or "accessibility" not in data["categories"]:
        raise RuntimeError(f"Missing accessibility report: {route}")
    if data.get("requestedUrl") != ORIGIN+route:
        raise RuntimeError("Unexpected report URL")
    audits = data["audits"]
    failures = []
    for ref in data["categories"]["accessibility"]["auditRefs"]:
        item = audits[ref["id"]]
        score = item.get("score")
        if score is not None and score < 1:
            failures.append({"id":ref["id"], "title":item.get("title"),
                             "nodes": [node.get("node",{}).get("selector") for node in item.get("details",{}).get("items",[]) if isinstance(node,dict)]})
    shift_sources = [{"selector":item.get("node",{}).get("selector"), "score":item.get("score"),
                      "causes":[sub.get("cause") for sub in item.get("subItems",{}).get("items",[]) if sub.get("cause")]}
                     for item in audits.get("layout-shifts",{}).get("details",{}).get("items",[]) if isinstance(item,dict)]
    blocking = audits.get("render-blocking-insight", {}).get("details", {}).get("items", [])
    lcp_nodes = [item.get("selector") for item in audits.get("lcp-breakdown-insight", {}).get("details", {}).get("items", []) if item.get("type") == "node"]
    requests = audits.get("network-requests", {}).get("details", {}).get("items", [])
    summary = {"route":route, "lighthouse_version":data["lighthouseVersion"],
               "lcp_nodes":lcp_nodes,
               "render_blocking_resources":[{"url":item.get("url"), "bytes":item.get("totalBytes"), "estimated_wasted_ms":item.get("wastedMs")} for item in blocking],
               "network":{"request_count":len(requests), "transferred_bytes":sum(item.get("transferSize", 0) for item in requests)} if requests else None,
               "layout_shift_sources":shift_sources,
               "scores":{k:v.get("score") for k,v in data["categories"].items()},
               "metrics":{k:audits[k].get("numericValue") for k in METRICS if k in audits},
               "accessibility_findings":failures}
    print(json.dumps(summary,ensure_ascii=False),flush=True)
    return summary

def run(root, routes, desktop, output):
    output.mkdir(parents=True,exist_ok=True)
    with preview(root):
        return [scan(route,desktop,output,route in CORE) for route in routes]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--group",choices=GROUPS,required=True)
    parser.add_argument("--baseline",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True,exist_ok=True)
    desktop = args.group.startswith("desktop")
    routes = GROUPS[args.group]
    baseline_routes = [r for r in routes if r in CORE]
    baseline = run(args.baseline.resolve(),baseline_routes,desktop,output/"baseline") if baseline_routes else []
    candidate = run(ROOT,routes,desktop,output/"candidate")
    extra_samples = []
    baseline_extra_samples = []
    comparisons = []
    budgets = []
    if args.group == "mobile-core":
        targets = [r for r in routes if r in CORE]
        for i in range(2, PERFORMANCE_SAMPLES+1):
            baseline_extra_samples.append(run(args.baseline.resolve(), targets, desktop, output/f"baseline-repeat-{i}"))
            extra_samples.append(run(ROOT, targets, desktop, output/f"candidate-repeat-{i}"))
        for entry in candidate:
            if entry["route"] in targets:
                samples = [entry] + [next(s for s in batch if s["route"] == entry["route"]) for batch in extra_samples]
                budget = performance_budget(samples)
                budgets.append(budget)
                print(json.dumps({"performance_budget":budget},ensure_ascii=False),flush=True)
                prior_samples = [next(s for s in batch if s["route"] == entry["route"]) for batch in [baseline]+baseline_extra_samples]
                comparison = compare_performance(prior_samples, samples)
                comparisons.append(comparison)
                print(json.dumps({"performance_comparison":comparison},ensure_ascii=False),flush=True)
    all_candidate_samples = candidate + [entry for batch in extra_samples for entry in batch]
    previous = {r["route"]:r for r in baseline}
    regressions = []
    for entry in all_candidate_samples:
        if entry["route"] in previous:
            before = {v["id"] for v in previous[entry["route"]]["accessibility_findings"]}
            added = [v for v in entry["accessibility_findings"] if v["id"] not in before]
            if added:
                regressions.append({"route":entry["route"],"new_findings":added})
    report = {"scope":"Lighthouse local Chromium laboratory; no field INP or real-user Core Web Vitals",
              "group":args.group,"baseline":baseline,"candidate":candidate,
              "accessibility_regressions":regressions,
              "performance_budgets":budgets, "performance_repeat_samples":extra_samples,
              "baseline_repeat_samples":baseline_extra_samples, "performance_comparisons":comparisons,
              "review_required":any(r["accessibility_findings"] for r in all_candidate_samples),
              "manual_checks_required":["screen reader","keyboard interaction beyond automated smoke","200% text enlargement","real device verification"]}
    (output/"summary.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if regressions:
        raise SystemExit("FAIL: new automated accessibility findings on baseline-matched routes")
    if report["review_required"]:
        raise SystemExit("FAIL: automated accessibility findings remain; inspect summary.json")
    if any(b["failures"] for b in budgets):
        raise SystemExit("FAIL: mobile performance budget; inspect summary.json and layout shift sources")
    print("PASS: automated accessibility checks and applicable performance budgets; manual checks still required",flush=True)

if __name__ == "__main__":
    main()
