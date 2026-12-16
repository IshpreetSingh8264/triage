#!/usr/bin/env python3
"""Run root-cause scenarios against the live demo stack and score the RCA engine.

Usage: python3 evals/run_evals.py [--base http://localhost:8090] [--only name]
Needs the compose stack up (docker compose up -d).
"""
import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.request

SCENARIOS = "evals/scenarios.json"


def call(base, method, path, body=None, timeout=20):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        base + path,
        data=data,
        method=method,
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read())


def wait_for(fn, timeout, interval=1.0):
    started = time.time()
    while time.time() - started < timeout:
        value = fn()
        if value:
            return value
        time.sleep(interval)
    return None


def scenario_faults(scenario):
    if scenario.get("faults"):
        return scenario["faults"]
    return [scenario["fault"]] if scenario.get("fault") else []


def run_scenario(base, scenario):
    faults = scenario_faults(scenario)
    for service in call(base, "GET", "/api/faults"):
        call(base, "DELETE", f"/api/faults/{service}")
    for incident in call(base, "GET", "/api/incidents"):
        if incident["status"] == "open":
            call(base, "PATCH", f"/api/incidents/{incident['id']}", {"status": "resolved"})
    time.sleep(2)

    injected_at = time.time()
    for fault in faults:
        call(base, "POST", "/api/faults", fault)

    incident = wait_for(
        lambda: next(
            (
                item
                for item in call(base, "GET", "/api/incidents")
                if item["last_seen"] >= injected_at - 2
            ),
            None,
        ),
        90,
    )
    if not incident:
        for fault in faults:
            call(base, "DELETE", f"/api/faults/{fault['service']}")
        return {"name": scenario["name"], "ok": False, "error": "no incident detected"}

    session = call(base, "POST", f"/api/incidents/{incident['id']}/session")
    diagnose_started = time.time()
    call(base, "POST", f"/api/sessions/{session['id']}/diagnose")

    def find_diagnosis():
        detail = call(base, "GET", f"/api/sessions/{session['id']}")
        for message in reversed(detail["messages"]):
            if message["kind"] == "diagnosis":
                return message["data"]
        return None

    diagnosis = wait_for(find_diagnosis, 240)
    diagnose_seconds = time.time() - diagnose_started
    for fault in faults:
        call(base, "DELETE", f"/api/faults/{fault['service']}")
    call(base, "PATCH", f"/api/incidents/{incident['id']}", {"status": "resolved"})
    time.sleep(8)

    if not diagnosis:
        return {"name": scenario["name"], "ok": False, "error": "no diagnosis produced"}

    got = diagnosis["root_cause_service"]
    if scenario.get("expect_root_any"):
        root_ok = got in scenario["expect_root_any"]
        expected_root = "|".join(scenario["expect_root_any"])
    else:
        root_ok = got == scenario.get("expect_root")
        expected_root = scenario.get("expect_root")

    blast = sorted(diagnosis.get("blast_radius", {}).get("affected_services", []) or [])
    blast_ok = True
    if scenario.get("expect_blast"):
        blast_ok = blast == sorted(scenario["expect_blast"])
    if scenario.get("expect_blast_contains"):
        blast_ok = blast_ok and set(scenario["expect_blast_contains"]).issubset(set(blast))

    users = diagnosis.get("blast_radius", {}).get("affected_users_pct")
    users_ok = True
    if "expect_users_pct" in scenario:
        users_ok = users == scenario["expect_users_pct"]
    if "expect_users_pct_any" in scenario:
        users_ok = users in scenario["expect_users_pct_any"]

    loudest_ok = True
    loudest = (diagnosis.get("loudest") or {}).get("service")
    if scenario.get("expect_loudest_not_root"):
        loudest_ok = loudest != got

    return {
        "name": scenario["name"],
        "ok": root_ok and blast_ok and users_ok and loudest_ok,
        "root_ok": root_ok,
        "blast_ok": blast_ok,
        "users_ok": users_ok,
        "loudest_ok": loudest_ok,
        "expected": expected_root,
        "got": got,
        "loudest": loudest,
        "users": users,
        "blast": blast,
        "time_since_failure": diagnosis.get("time_since_failure_s"),
        "diagnose_seconds": round(diagnose_seconds, 2),
    }


def mark(flag):
    return "ok" if flag else "FAIL"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:8090")
    parser.add_argument("--only")
    args = parser.parse_args()

    with open(SCENARIOS) as fh:
        scenarios = json.load(fh)
    if args.only:
        scenarios = [s for s in scenarios if s["name"] == args.only]

    results = []
    for scenario in scenarios:
        print(f"running {scenario['name']} ...", flush=True)
        try:
            result = run_scenario(args.base, scenario)
        except urllib.error.URLError as error:
            print(f"  cannot reach backend: {error}")
            sys.exit(1)
        results.append(result)
        if result.get("ok"):
            print(
                f"  PASS  root={result['got']}  blast={result['blast']}  "
                f"users={result['users']}%  loudest={result['loudest']}  "
                f"t+{result.get('time_since_failure')}s after failure  "
                f"({result['diagnose_seconds']}s to compute)",
                flush=True,
            )
        else:
            print(
                f"  FAIL  expected={result.get('expected')} got={result.get('got')} "
                f"blast={result.get('blast')} users={result.get('users')} "
                f"loudest={result.get('loudest')} error={result.get('error')}",
                flush=True,
            )

    print()
    header = f"{'scenario':<22} {'root':<5} {'blast':<6} {'users':<6} {'loudest':<8} {'t+fail':>8} {'compute':>8}"
    print(header)
    print("-" * len(header))
    for result in results:
        if result.get("error"):
            print(f"{result['name']:<22} ERROR: {result['error']}")
            continue
        print(
            f"{result['name']:<22} {mark(result['root_ok']):<5} {mark(result['blast_ok']):<6} "
            f"{mark(result['users_ok']):<6} {mark(result['loudest_ok']):<8} "
            f"{(str(result.get('time_since_failure')) + 's'):>8} {str(result['diagnose_seconds']) + 's':>8}"
        )

    passed = sum(1 for result in results if result.get("ok"))
    print(f"\naccuracy: {passed}/{len(results)}")
    times = [r["diagnose_seconds"] for r in results if r.get("diagnose_seconds")]
    since = [r["time_since_failure"] for r in results if r.get("time_since_failure") is not None]
    if times:
        print(f"median compute time: {statistics.median(times):.2f}s")
    if since:
        print(f"median time from failure to diagnosis: {statistics.median(since):.1f}s")


if __name__ == "__main__":
    main()
